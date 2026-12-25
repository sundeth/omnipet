"""READY while its sound has not started yet (owner, 2026-11-08: "when I
enter the training for the first time there are a few frames with only the
background then the ready animation plays").

The mixer can start the READY sound a few frames late (most the first time).
READY does not advance before the sound has begun -- its beats are the
sound's -- but it is drawn, held at its first moment, instead of nothing;
when the sound starts, READY starts from its beginning.

And READY keeps time with the beeps however the minigame starts: from the
menu, the tile's press starts it inside the scene's update, so the screen is
drawn once before the minigame's first update; READY started then took the
frames' default length (2 s) and ran twice as fast as its sound's beeps
(owner, 2026-11-08: "the ready phase is not longer in sync with the beeps").
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, HERE)

import minigame_driver as md  # noqa: E402


@unittest.skipUnless(md.has_modules("DMC"), "modules folder not present")
class ReadyHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        from models.game_pet import GamePet
        self.env.reset(seed=7)
        sleep = mock.patch.object(GamePet, "should_sleep", return_value=False)
        sleep.start()
        self.addCleanup(sleep.stop)

    def test_ready_is_drawn_and_held_until_its_sound_starts(self):
        env = self.env
        md.make_party(env, ["DMC"])
        run = md.MinigameRun(env, "dummy")
        mode = run.mode
        self.assertEqual(mode.phase, "alert")
        # The sound was asked for but the mixer has not started it yet
        mode._ready_sound_triggered = True
        mode._ready_sound_started = False
        mode._ready_sound_fallback = False
        sound = env.rg.game_sound
        sprite = mode.animated_sprite
        ready = sprite.banners["ready"]
        drawn = []
        real_draw = ready.draw

        def record(player, surface, t):
            drawn.append(t)
            return real_draw(player, surface, t)
        with mock.patch.object(ready, "draw", side_effect=record):
            with mock.patch.object(sound, "is_playing", return_value=False):
                env.frames(run.game, 12)
                self.assertEqual(mode.phase, "alert")
                self.assertTrue(sprite.is_animation_playing(), "READY is drawn while the sound starts")
                self.assertIs(sprite._banner, ready)
                self.assertGreaterEqual(len(drawn), 10, "READY drawn on every frame")
                self.assertTrue(all(t <= 0 for t in drawn), "READY held at its first moment")
                # The READY screen, not the scene behind it: its background's top
                self.assertEqual(tuple(env.rg.render_surface.get_at((5, 1)))[:3], (12, 14, 30))
            # The sound starts: READY runs from its beginning
            drawn.clear()
            with mock.patch.object(sound, "is_playing", return_value=True):
                env.frames(run.game, 6)
                self.assertTrue(mode._ready_sound_started)
                self.assertTrue(drawn and 0 < drawn[-1] < 0.4, drawn)

    def test_ready_started_from_the_menu_keeps_time_with_its_sound(self):
        env = self.env
        md.make_party(env, ["DMX"] if md.has_modules("DMX") else ["DMC"])
        key = "excite" if md.has_modules("DMX") else "dummy"
        env.gg.configuration.sound_volume = 0
        game = env.game("training")
        env.frames(game, 3)
        scene = game.scene
        grid = scene.grid
        grid.go_to(next(i for i, c in enumerate(grid.cards) if c.key == key))
        env.frames(game, 2)
        env.press(game, "A")
        for _ in range(40):
            env.frames(game, 1)
            if scene.mode is not None:
                break
        self.assertIsNotNone(scene.mode, "the tile's press started the minigame")
        env.frames(game, 3)
        from utils.sound_beats import ready_beats
        sound = env.rg.game_sound.get_duration("training_ready")
        self.assertGreater(sound, 0)
        self.assertEqual(scene.mode.animated_sprite.beats, ready_beats(sound))


if __name__ == "__main__":
    unittest.main()
