"""The press's wait (ui.press.WAIT): an action comes when its press ends.

The suite runs with the wait off (tests press and look at once:
harness.Env(press_wait=None)); these cases turn it on and check that the
action waits for the 0.2 s press and then comes, by tap and by key.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "support"))
from harness import Env  # noqa: E402

#: updates past the press's 0.2 s (the game's FRAME_RATE a second)
SPARE = 4


class PressWait(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = Env("240x240", press_wait=True)

    def setUp(self):
        self.env.reset()
        from ui import press
        from core import constants
        self.press = press
        press.WAIT = True
        self.after = int(round(0.2 * constants.FRAME_RATE)) + SPARE

    def tearDown(self):
        self.press.WAIT = self.env.press_wait

    def _training(self):
        game = self.env.game("training")
        self.env.frames(game, 10)                    # the grid has arrived
        return game

    def test_the_harness_turns_it_on_when_asked(self):
        self.assertTrue(self.env.press_wait)
        self.assertTrue(self.press.WAIT)

    def test_a_tapped_exit_waits_for_its_press_then_leaves(self):
        game = self._training()
        scene = game.scene
        self.env.tap(game, scene.exit_button.rect.center)
        self.env.frames(game, 1)
        self.assertIs(game.scene, scene, "the action came before its press ended")
        self.env.frames(game, self.after)
        self.assertIsNot(game.scene, scene, "the action never came after the press")

    def test_without_the_wait_the_tap_acts_at_once(self):
        self.press.WAIT = False
        game = self._training()
        scene = game.scene
        self.env.tap(game, scene.exit_button.rect.center)
        self.env.frames(game, 1)
        self.assertIsNot(game.scene, scene)

    def test_a_key_on_the_focused_exit_waits_too(self):
        game = self._training()
        scene = game.scene
        scene.ui_manager.set_focused_component(scene.exit_button)
        self.env.press(game, "A")
        self.env.frames(game, 1)
        self.assertIs(game.scene, scene)
        self.env.frames(game, self.after)
        self.assertIsNot(game.scene, scene)


if __name__ == "__main__":
    unittest.main()
