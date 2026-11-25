#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Real device events reach every scene as the actions they stand for (UI-01).

The crawlers drive the game with action tuples ("UP", "LCLICK"), which assumes
the input layer turns every device into them. This pass checks that layer:
it feeds real pygame events, as the devices and the GamePi's GPIO thread post
them, through ``VirtualPetGame.handle_event`` on every scene and records the
actions handed to the scene (``dispatch_input``):

    keyboard   KEYDOWN: an arrow, Page Up (L), Left Shift (R)
    gpio       GPIO_PRESS_EVENT / GPIO_RELEASE_EVENT (pins 5 UP, 23 L)
    button     JOYBUTTONDOWN / UP (button 0: A)
    hat        JOYHATMOTION: a D-pad reported as a hat (UP, then RIGHT)
    stick      JOYAXISMOTION on the left stick (UP)
    trigger    JOYAXISMOTION on a trigger mapped as R ("axis:5+")
    click      MOUSEMOTION, MOUSEBUTTONDOWN / UP, button 1 (LCLICK)
    rclick     MOUSEBUTTONDOWN / UP, button 3 (RCLICK)
    wheel      MOUSEWHEEL (SCROLL)
    drag       a mouse drag (DRAG_START ... DRAG_END)
    tap        FINGERDOWN / UP (LCLICK)
    swipe      FINGERDOWN / MOTION / UP (DRAG_START ... DRAG_END)

and again as on Android (``IS_ANDROID``: the hat, the buttons and the touch
events; the mouse and the axes are left to touch and the accelerometer
there). Each family must reach the scene with its actions, each exactly once
(a D-pad press that came twice, or never, is a finding). The 1.0 game lost
every hat press (vpet passed on only the stick's).

    python -B tests/release/raw_input_pass.py [--res 240x240] [--scene game ...] [--json PATH]

Exit 1 when a family does not arrive as expected. tests/game/ui/
test_raw_device_events.py runs it on every scene.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "support"))
sys.path.insert(0, HERE)

#: A pad's instance id no real pad has (its map is set by the pass)
TEST_PAD = 97


def families(pygame, im, w, h):
    """(name, events, expected actions in order, Android too) per family."""
    E = pygame.event.Event
    centre, left, right = (w // 2, h // 2), (w // 4, h // 2), (3 * w // 4, h // 2)

    def finger(kind, pos, dx=0.0):
        return E(kind, touch_id=1, finger_id=0, x=pos[0] / w, y=pos[1] / h, dx=dx, dy=0.0, pressure=1.0)

    def hat(value):
        return E(pygame.JOYHATMOTION, instance_id=0, joy=0, hat=0, value=value)

    def axis(n, value, pad=0):
        return E(pygame.JOYAXISMOTION, instance_id=pad, joy=pad, axis=n, value=value)

    def key(k):
        return E(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0)

    def mouse(kind, pos, button=1):
        return E(kind, pos=pos, button=button, touch=False, window=None)

    def motion(pos, buttons=(0, 0, 0)):
        return E(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=buttons, touch=False, window=None)

    return [
        ("keyboard", [key(pygame.K_UP), key(pygame.K_PAGEUP), key(pygame.K_LSHIFT)], ["UP", "L", "R"], False),
        ("gpio", [E(im.GPIO_PRESS_EVENT, action="UP", gpio_pin=5), E(im.GPIO_RELEASE_EVENT, action="UP", gpio_pin=5),
                  E(im.GPIO_PRESS_EVENT, action="L", gpio_pin=23), E(im.GPIO_RELEASE_EVENT, action="L", gpio_pin=23)],
         ["UP", "L"], False),
        ("hat", [hat((0, 1)), hat((0, 0)), hat((1, 0)), hat((0, 0))], ["UP", "RIGHT"], True),
        ("stick", [axis(1, -0.9), axis(1, 0.0)], ["UP"], False),
        ("trigger", [axis(5, -1.0, TEST_PAD), axis(5, 1.0, TEST_PAD), axis(5, -1.0, TEST_PAD)], ["R"], False),
        ("button", [E(pygame.JOYBUTTONDOWN, instance_id=0, joy=0, button=0),
                    E(pygame.JOYBUTTONUP, instance_id=0, joy=0, button=0)], ["A"], True),
        ("wheel", [E(pygame.MOUSEWHEEL, x=0, y=-1, flipped=False, precise_x=0.0, precise_y=-1.0, touch=False,
                     window=None)], ["SCROLL"], False),
        ("drag", [motion(left), mouse(pygame.MOUSEBUTTONDOWN, left), motion(centre, (1, 0, 0)),
                  motion(right, (1, 0, 0)), mouse(pygame.MOUSEBUTTONUP, right)],
         ["MOUSE_MOTION", "DRAG_START", "DRAG_MOTION", "DRAG_END"], False),
        ("swipe", [finger(pygame.FINGERDOWN, left), finger(pygame.FINGERMOTION, right, 0.5),
                   finger(pygame.FINGERUP, right)], ["DRAG_START", "DRAG_END"], True),
        # last: a click, a tap and a right click may open another scene
        ("rclick", [mouse(pygame.MOUSEBUTTONDOWN, centre, 3), mouse(pygame.MOUSEBUTTONUP, centre, 3)],
         ["RCLICK"], False),
        ("click", [motion(centre), mouse(pygame.MOUSEBUTTONDOWN, centre), mouse(pygame.MOUSEBUTTONUP, centre)],
         ["MOUSE_MOTION", "LCLICK"], False),
        ("tap", [finger(pygame.FINGERDOWN, centre), finger(pygame.FINGERUP, centre)], ["LCLICK"], True),
    ]


def _clean_input(gi):
    """The input manager as after a still moment: nothing held, no drag."""
    gi.mouse_dragging = False
    gi.mouse_drag_start = None
    gi.is_touching = False
    gi.touch_start_pos = None
    gi.joystick_just_pressed.clear()
    gi.joystick_active_inputs.clear()
    gi.active_gpio_inputs.clear()
    for jid in list(gi.hat_state):
        gi.hat_state[jid] = (0, 0)
    gi.axis_state.clear()


def check_scene(env, name, android=False):
    """Feed every family to scene *name* (a fresh game each); returns the
    findings: dicts with family, expected, got."""
    import pygame
    from harness import quiet
    from input import input_manager as im
    from scene_sweep import prepare_scene
    rg = env.rg
    gi = rg.game_input
    findings = []
    for family, events, expected, on_android in families(pygame, im, env.w, env.h):
        if android and not on_android:
            continue
        env.reset(input_mode=rg.KEYBOARD_MODE)
        with quiet():
            prepare_scene(name)
            game = env.game(name)
        env.frames(game, 2)
        if getattr(game.scene, "phase", None) in ("input_detect", "input_mapping", "input_complete"):
            continue            # setup's mapping takes the raw events itself
        _clean_input(gi)
        gi.mouse_enabled, gi.mouse_detection_done = True, True
        gi.display_width, gi.display_height = env.w, env.h
        gi.joystick_button_maps[TEST_PAD] = {im.axis_key(5, "+"): "R"}
        got = []
        real = game.dispatch_input

        def spy(event, real=real):
            if isinstance(event, tuple):
                got.append(event[0])
            return real(event)
        game.dispatch_input = spy
        was_android = rg.IS_ANDROID
        try:
            rg.IS_ANDROID = android
            for event in events:
                with quiet():
                    game.handle_event(event)
        except Exception as exc:
            findings.append({"scene": name, "family": family, "android": android, "expected": expected,
                             "got": got, "error": f"{type(exc).__name__}: {exc}"})
            continue
        finally:
            rg.IS_ANDROID = was_android
            gi.joystick_button_maps.pop(TEST_PAD, None)
            _clean_input(gi)
        # DRAG_MOTION may come several times; every other action once, in order
        seen = [a for i, a in enumerate(got) if not (a == "DRAG_MOTION" and i and got[i - 1] == "DRAG_MOTION")]
        if seen != expected:
            findings.append({"scene": name, "family": family, "android": android, "expected": expected,
                             "got": got})
    return findings


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--res", default="240x240")
    ap.add_argument("--scene", action="append", help="repeatable; default every scene of scene_sweep.ALL_SCENES (the live states too)")
    ap.add_argument("--json")
    args = ap.parse_args()
    from harness import Env
    from scene_sweep import ALL_SCENES
    env = Env(args.res)
    names = args.scene or list(ALL_SCENES)
    findings = []
    for name in names:
        for android in (False, True):
            found = check_scene(env, name, android)
            findings += found
            print(f"{name:12} {'android' if android else 'desktop':8} "
                  + ("ok" if not found else "; ".join(f"{f['family']}: {f['got']} (want {f['expected']})"
                                                      + (f" {f['error']}" if f.get("error") else "")
                                                      for f in found)))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(findings, fh, indent=1)
    print(f"{len(findings)} families did not arrive as expected")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
