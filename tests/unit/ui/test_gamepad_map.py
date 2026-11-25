"""A gamepad's default map follows its own layout; keyboard L; saved maps load.

The default joystick map numbers buttons as SDL does a PlayStation pad; an
Xbox-style pad numbers them otherwise (RB and Start gave nothing, LB was
SELECT, Back was START). While the player has not remapped the pad, the
input manager builds its map from SDL's GameController mapping of that pad
(input_manager.joystick_map_from_sdl): face buttons by place, the shoulders
and the triggers L / R, a hat D-pad left to the hat. A trigger is an axis:
mapped as "axis:<n>+" it presses past the middle and releases near rest.
The keyboard gets L (Page Up), and a map saved before it gains it when the
key is free.
"""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pygame  # noqa: E402

from core import runtime_globals  # noqa: E402
from input import input_manager as im  # noqa: E402
from models.game_configuration import GameConfiguration  # noqa: E402

#: SDL's mapping strings (gamecontrollerdb) of an XInput pad and of a PS4 pad
#: through SDL's HIDAPI driver
XINPUT = ("03000000de280000ff11000000000000,Xbox 360 Controller,a:b0,b:b1,back:b6,dpdown:h0.4,dpleft:h0.8,"
          "dpright:h0.2,dpup:h0.1,guide:b10,leftshoulder:b4,leftstick:b8,lefttrigger:a2,leftx:a0,lefty:a1,"
          "rightshoulder:b5,rightstick:b9,righttrigger:a5,rightx:a3,righty:a4,start:b7,x:b2,y:b3,")
PS4 = ("030000004c050000c405000000000000,PS4 Controller,a:b0,b:b1,back:b4,dpdown:b12,dpleft:b13,dpright:b14,"
       "dpup:b11,guide:b5,leftshoulder:b9,leftstick:b7,lefttrigger:a4,leftx:a0,lefty:a1,rightshoulder:b10,"
       "rightstick:b8,righttrigger:a5,rightx:a2,righty:a3,start:b6,x:b2,y:b3,touchpad:b15,")


class SdlLayout(unittest.TestCase):
    def test_an_xbox_pad_gets_its_own_buttons(self):
        m = im.joystick_map_from_sdl(XINPUT)
        self.assertEqual(m[0], "A")
        self.assertEqual(m[1], "B")
        self.assertEqual(m[2], "Y")          # left face button, as on the GamePi / a PlayStation pad
        self.assertEqual(m[3], "X")
        self.assertEqual(m[4], "L")          # LB (was SELECT)
        self.assertEqual(m[5], "R")          # RB (was nothing)
        self.assertEqual(m[6], "SELECT")     # Back (was START)
        self.assertEqual(m[7], "START")      # Start (was nothing)
        self.assertEqual(m["axis:2+"], "L")
        self.assertEqual(m["axis:5+"], "R")
        self.assertNotIn("UP", m.values())   # the hat gives the directions

    def test_a_playstation_pad_keeps_the_default_numbering(self):
        m = im.joystick_map_from_sdl(PS4)
        for button, action in GameConfiguration.DEFAULT_JOYSTICK_MAP.items():
            if button != 15:
                self.assertEqual(m.get(button), action, f"button {button}")

    def test_the_dict_pygame_gives_reads_the_same(self):
        as_dict = dict(p.split(":", 1) for p in XINPUT.split(",")[2:] if p)
        self.assertEqual(im.joystick_map_from_sdl(as_dict), im.joystick_map_from_sdl(XINPUT))

    def test_inverted_and_half_axes(self):
        m = im.joystick_map_from_sdl({"a": "b0", "b": "b1", "lefttrigger": "-a3", "righttrigger": "a4~",
                                      "dpup": "-a7", "dpdown": "+a7"})
        self.assertEqual(m["axis:3-"], "L")
        self.assertEqual(m["axis:4-"], "R")
        self.assertEqual(m["axis:7-"], "UP")
        self.assertEqual(m["axis:7+"], "DOWN")

    def test_no_face_buttons_no_map(self):
        self.assertIsNone(im.joystick_map_from_sdl({"leftx": "a0"}))
        self.assertIsNone(im.joystick_map_from_sdl(None))


class PadInput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((240, 240))

    def setUp(self):
        self.manager = runtime_globals.game_input
        for name in ("joystick_button_maps", "joystick_indexes", "default_joystick_button_map", "axis_state"):
            value = getattr(self.manager, name)
            self.addCleanup(setattr, self.manager, name, value)
            setattr(self.manager, name, type(value)(value))
        for name in ("INPUT_MODE", "GAMEPAD_INPUT", "IS_ANDROID"):
            self.addCleanup(setattr, runtime_globals, name, getattr(runtime_globals, name))
        self.manager.get_just_pressed_joystick()
        self.manager.joystick_active_inputs.clear()

    def axis(self, jid, axis, value):
        self.manager.process_event(pygame.event.Event(pygame.JOYAXISMOTION, instance_id=jid, joy=jid,
                                                      axis=axis, value=value))
        return self.manager.get_just_pressed_joystick()

    def test_a_trigger_presses_past_the_middle_once(self):
        self.manager.joystick_button_maps[5] = {"axis:5+": "R"}
        self.assertEqual(self.axis(5, 5, -1.0), [])
        self.assertEqual(self.axis(5, 5, 0.2), [])
        self.assertEqual(self.axis(5, 5, 0.8), ["R"])
        self.assertEqual(self.axis(5, 5, 1.0), [])
        self.assertEqual(self.axis(5, 5, 0.4), [])      # not released yet
        self.assertEqual(self.axis(5, 5, -1.0), [])
        self.assertEqual(self.axis(5, 5, 0.9), ["R"])

    def test_a_trigger_at_rest_is_no_input(self):
        runtime_globals.INPUT_MODE = runtime_globals.MOUSE_MODE
        self.manager.joystick_button_maps[5] = {"axis:5+": "R"}
        self.axis(5, 5, -1.0)
        self.axis(5, 2, -1.0)               # an unmapped axis at rest
        self.assertEqual(runtime_globals.INPUT_MODE, runtime_globals.MOUSE_MODE)

    def test_the_players_own_map_wins_over_the_pads_layout(self):
        self.manager.joystick_indexes[7] = 0
        self.manager.default_joystick_button_map = {0: "B", 1: "A"}
        self.assertEqual(self.manager.map_for_joystick(7), {0: "B", 1: "A"})

    def test_buttons_are_returned_not_queued(self):
        event = self.manager.process_event(pygame.event.Event(pygame.JOYBUTTONDOWN, instance_id=3, joy=3, button=0))
        self.assertEqual(event, ("A", None))
        self.assertEqual(self.manager.get_just_pressed_joystick(), [])
        self.manager.process_event(pygame.event.Event(pygame.JOYBUTTONUP, instance_id=3, joy=3, button=0))

    def test_a_pad_asks_for_the_on_screen_keyboard_a_keyboard_does_not(self):
        runtime_globals.IS_ANDROID = False
        self.manager.process_event(pygame.event.Event(pygame.JOYHATMOTION, instance_id=0, joy=0, hat=0, value=(1, 0)))
        self.manager.process_event(pygame.event.Event(pygame.JOYHATMOTION, instance_id=0, joy=0, hat=0, value=(0, 0)))
        self.manager.get_just_pressed_joystick()
        self.assertEqual(runtime_globals.INPUT_MODE, runtime_globals.KEYBOARD_MODE)
        self.assertTrue(runtime_globals.use_virtual_keyboard())
        self.manager.process_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, mod=0, unicode="a", scancode=0))
        self.assertFalse(runtime_globals.use_virtual_keyboard())


class KeyboardMap(unittest.TestCase):
    def test_l_has_a_key_that_types_nothing(self):
        key = GameConfiguration.DEFAULT_KEYBOARD_MAP["L"]
        self.assertEqual(key, "K_PAGEUP")
        keys = [k for a, k in GameConfiguration.DEFAULT_KEYBOARD_MAP.items()]
        self.assertEqual(len(keys), len(set(keys)), "two actions on one key")

    def test_a_map_saved_without_l_gains_it_when_page_up_is_free(self):
        old = {a: k for a, k in GameConfiguration.DEFAULT_KEYBOARD_MAP.items() if a != "L"}
        config = GameConfiguration()
        config.from_dict({"keyboard_map": dict(old)})
        self.assertEqual(config.keyboard_map["L"], "K_PAGEUP")

    def test_a_players_page_up_is_kept(self):
        mine = {a: k for a, k in GameConfiguration.DEFAULT_KEYBOARD_MAP.items() if a != "L"}
        mine["A"] = "K_PAGEUP"
        config = GameConfiguration()
        config.from_dict({"keyboard_map": dict(mine)})
        self.assertNotIn("L", config.keyboard_map)
        self.assertEqual(config.keyboard_map["A"], "K_PAGEUP")

    def test_an_unknown_key_name_is_left_out(self):
        config = GameConfiguration()
        config.keyboard_map = dict(config.keyboard_map, L="K_PAGE_UP")
        mapped = config.get_keyboard_pygame_map()
        self.assertNotIn("L", mapped.values())

    def test_a_saved_trigger_key_loads(self):
        config = GameConfiguration()
        config.from_dict({"joystick_map": {"0": "A", "axis:5+": "R"}})
        self.assertEqual(config.joystick_map, {0: "A", "axis:5+": "R"})


if __name__ == "__main__":
    unittest.main()
