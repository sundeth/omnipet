"""Real device events reach the scenes as their actions, once each (UI-01).

The crawlers press actions ("UP", "LCLICK"); this feeds the events the
devices post (keys, GPIO, joystick buttons, a D-pad hat, the stick, a
trigger, mouse clicks, the wheel, drags, taps and swipes) through
VirtualPetGame.handle_event on every scene, on the desktop and as on Android
(tests/release/raw_input_pass.py). In 1.0 a D-pad reported as a hat moved
nothing anywhere: the game loop passed on only the stick's directions.

Also: a gamepad-only player types with the on-screen keyboard (login), and
the setup's mapping takes a D-pad hat as the directions and a trigger as a
button instead of asking for buttons 11-14 such pads do not have.
"""
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "release"))
MODULES = os.path.join(REPO_ROOT, "modules")


@unittest.skipUnless(os.path.isdir(MODULES), "modules folder not present")
class RawDeviceEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def test_every_device_family_reaches_every_scene_once(self):
        from raw_input_pass import check_scene
        from scene_sweep import ALL_SCENES
        for name in ALL_SCENES:
            for android in (False, True):
                with self.subTest(scene=name, android=android):
                    found = check_scene(self.env, name, android)
                    self.assertEqual(found, [], f"{name}: " + "; ".join(
                        f"{f['family']} gave {f['got']}, want {f['expected']} {f.get('error', '')}" for f in found))

    def test_a_held_hat_presses_once_and_a_diagonal_adds_the_new_direction(self):
        pg, env = self.env.pygame, self.env
        env.reset(input_mode=env.rg.KEYBOARD_MODE)
        game = env.game("game")
        env.frames(game, 2)
        got = []
        real = game.dispatch_input
        game.dispatch_input = lambda e: (got.append(e[0]), real(e))[1]
        from harness import quiet
        for value in ((0, 1), (0, 1), (1, 1), (0, 0)):
            with quiet():
                game.handle_event(pg.event.Event(pg.JOYHATMOTION, instance_id=0, joy=0, hat=0, value=value))
        self.assertEqual(got, ["UP", "RIGHT"])

    def test_a_gamepad_types_with_the_on_screen_keyboard(self):
        pg, env, rg = self.env.pygame, self.env, self.env.rg
        from harness import quiet
        env.reset(input_mode=rg.MOUSE_MODE)
        game = env.game("login")
        env.frames(game, 2)
        with quiet():
            game.scene._open_tab(0)
        field = next(x for x in (game.scene.inp_nickname, game.scene.inp_email) if x is not None)
        with quiet():
            game.scene.ui_manager.set_focused_component(field)
        button = pg.event.Event(pg.JOYBUTTONDOWN, instance_id=0, joy=0, button=0)
        release = pg.event.Event(pg.JOYBUTTONUP, instance_id=0, joy=0, button=0)
        with quiet():
            game.handle_event(button)
            game.handle_event(release)
        env.frames(game, 2)
        self.assertEqual(rg.INPUT_MODE, rg.KEYBOARD_MODE)
        self.assertTrue(rg.use_virtual_keyboard(), "a gamepad in keyboard mode needs the on-screen keyboard")
        with quiet():
            game.handle_event(button)
            game.handle_event(release)
        env.frames(game, 2)
        self.assertTrue(field.text, "A from the gamepad typed nothing on the on-screen keyboard")
        # a real keyboard typing hides it again
        with quiet():
            game.handle_event(pg.event.Event(pg.TEXTINPUT, text="x"))
        self.assertFalse(rg.use_virtual_keyboard())

    def _setup_detecting(self):
        env = self.env
        env.reset(input_mode=env.rg.KEYBOARD_MODE)
        game = env.game("setup")
        env.frames(game, 2)
        from harness import quiet
        with quiet():
            game.scene.start_input_detect()
        return game

    def test_setup_takes_a_hat_as_the_directions(self):
        pg = self.env.pygame
        from harness import quiet
        game = self._setup_detecting()
        scene = game.scene
        with quiet():
            game.handle_event(pg.event.Event(pg.JOYHATMOTION, instance_id=0, joy=0, hat=0, value=(0, 1)))
        self.assertEqual(scene.detected_input_type, "joystick")
        self.assertEqual(scene.phase, "input_mapping")
        self.assertEqual(scene.INPUT_BUTTONS[scene.current_button_index], "A")
        self.assertFalse({11, 12, 13, 14} & set(scene.temp_joystick_map),
                         "a hat pad was given D-pad buttons it does not have")

    def test_setup_maps_a_trigger_and_the_hat_when_asked_for_a_direction(self):
        pg = self.env.pygame
        from harness import quiet
        game = self._setup_detecting()
        scene = game.scene
        ev = pg.event.Event
        with quiet():
            game.handle_event(ev(pg.JOYBUTTONDOWN, instance_id=0, joy=0, button=0))   # detected
            game.handle_event(ev(pg.JOYBUTTONDOWN, instance_id=0, joy=0, button=0))   # UP on a button
            game.handle_event(ev(pg.JOYHATMOTION, instance_id=0, joy=0, hat=0, value=(0, -1)))  # DOWN: the hat
        self.assertEqual(scene.INPUT_BUTTONS[scene.current_button_index], "A")
        for button in (0, 1, 2, 3):                                     # A B X Y
            with quiet():
                game.handle_event(ev(pg.JOYBUTTONDOWN, instance_id=0, joy=0, button=button))
        self.assertEqual(scene.INPUT_BUTTONS[scene.current_button_index], "L")
        with quiet():
            game.handle_event(ev(pg.JOYAXISMOTION, instance_id=0, joy=0, axis=4, value=-1.0))   # at rest
            game.handle_event(ev(pg.JOYAXISMOTION, instance_id=0, joy=0, axis=4, value=1.0))    # pulled
            game.handle_event(ev(pg.JOYAXISMOTION, instance_id=0, joy=0, axis=4, value=0.9))    # still held
        self.assertEqual(scene.temp_joystick_map.get("axis:4+"), "L")
        self.assertEqual(scene.INPUT_BUTTONS[scene.current_button_index], "R")

    def test_setup_maps_page_up_by_its_pygame_name(self):
        pg = self.env.pygame
        from harness import quiet
        game = self._setup_detecting()
        scene = game.scene
        with quiet():
            game.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_q, mod=0, unicode="q", scancode=0))   # detected
            game.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_PAGEUP, mod=0, unicode="", scancode=0))
        self.assertEqual(scene.temp_keyboard_map.get("UP"), "K_PAGEUP")


if __name__ == "__main__":
    unittest.main()
