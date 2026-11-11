"""The minigames' two motion settings (owner, 2026-11-08): Display >
Animated BGs (the backgrounds' slight motion; off: the same background,
still) and Gameplay > Flashy Effects (off: "more in line with the old ones (no
particles, static ready/count sprites)").
"""

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)
os.chdir(REPO_ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))

from core import game_globals, runtime_globals  # noqa: E402
from models.game_configuration import GameConfiguration  # noqa: E402

runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
runtime_globals.UI_SCALE = 1


class FakeManager:
    ui_scale = 1
    theme = "GREEN"

    def load_sprite_integer_scaling(self, *args, **kwargs):
        return pygame.Surface((240, 240))


class FxSettings(unittest.TestCase):
    def setUp(self):
        config = game_globals.configuration
        saved = (config.flashy_animations, config.animated_backgrounds)
        self.addCleanup(lambda: (setattr(config, "flashy_animations", saved[0]),
                                 setattr(config, "animated_backgrounds", saved[1])))
        self.clock = [0]
        patch = mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: self.clock[0])
        patch.start()
        self.addCleanup(patch.stop)

    def set(self, flashy=True, animated=True):
        game_globals.configuration.flashy_animations = flashy
        game_globals.configuration.animated_backgrounds = animated

    def test_both_default_on_and_are_saved(self):
        config = GameConfiguration()
        self.assertTrue(config.flashy_animations)
        self.assertTrue(config.animated_backgrounds)
        data = config.to_dict()
        self.assertIn("flashy_animations", data)
        self.assertIn("animated_backgrounds", data)
        loaded = GameConfiguration()
        loaded.from_dict(dict(data, flashy_animations=False, animated_backgrounds=False))
        self.assertFalse(loaded.flashy_animations)
        self.assertFalse(loaded.animated_backgrounds)

    def test_the_settings_menu_has_both_toggles(self):
        from scenes import scene_settingsmenu
        keys = [option["key"] for section in scene_settingsmenu._get_sections().values()
                for option in section.get("options", [])]
        self.assertIn("animated_backgrounds", keys)
        self.assertIn("flashy_animations", keys)

    def test_without_flashy_effects_attack_fx_spawns_nothing(self):
        from battle.attack_fx import AttackFX
        self.set(flashy=False)
        fx = AttackFX()
        fx.launch(10, 10, 3)
        fx.hit(50, 50, 3)
        fx.sparkle(20, 20)
        fx.explode(30, 30, 2)
        fx.shatter(40, 40, [(200, 100, 50)])
        fx.smoke(60, 60)
        fx.shake(5, 10)
        self.assertFalse(fx.busy())
        self.set(flashy=True)
        fx.hit(50, 50, 3)
        self.assertTrue(fx.busy())

    def test_without_flashy_effects_a_banner_stands_still(self):
        from ui.components.minigame_banners import MinigameBanners
        self.set(flashy=False)
        player = MinigameBanners(FakeManager(), "dm20_oem")
        player.play_ready(4.0)
        frames = []
        for t in (100, 1100, 3300):
            self.clock[0] = t
            frame = pygame.Surface((240, 240))
            player.draw(frame)
            frames.append(pygame.image.tostring(frame, "RGB"))
        self.assertEqual(frames[0], frames[1])
        self.assertEqual(frames[1], frames[2])

    def test_without_flashy_effects_the_impact_is_the_old_two_pictures(self):
        from ui.components.minigame_banners import DEFAULT_IMPACT, MinigameBanners
        player = MinigameBanners(FakeManager(), "dm20_oem")
        self.set(flashy=False)
        player.play_impact(2.0)
        self.assertIsNone(player._banner)
        self.assertEqual(len(player.sprites), 2)
        self.set(flashy=True)
        player.play_impact(2.0)
        self.assertIs(player._banner, DEFAULT_IMPACT)


class SceneStrategy(unittest.TestCase):
    """Owner, 2026-11-08: the ALL / NEED strategy is each scene's own."""

    def test_training_and_the_inventory_keep_their_own(self):
        from utils.pet_utils import scene_strategy, set_scene_strategy
        with mock.patch.dict(runtime_globals.strategy_by_scene, {}, clear=True):
            set_scene_strategy("training", 1)
            self.assertEqual(scene_strategy("training"), 1)
            self.assertEqual(scene_strategy("inventory"), 0)
            set_scene_strategy("inventory", 1)
            set_scene_strategy("training", 0)
            self.assertEqual((scene_strategy("training"), scene_strategy("inventory")), (0, 1))

    def test_the_training_picks_its_pets_by_its_own(self):
        from types import SimpleNamespace
        from utils import pet_utils
        fit = SimpleNamespace(can_train=lambda: True)
        with mock.patch.dict(runtime_globals.strategy_by_scene, {"inventory": 1}, clear=True),                 mock.patch.object(pet_utils, "needs_training", return_value=False):
            self.assertEqual(pet_utils.training_targets([fit]), [fit], "the inventory's NEED is not the training's")
            runtime_globals.strategy_by_scene["training"] = 1
            self.assertEqual(pet_utils.training_targets([fit]), [])


if __name__ == "__main__":
    unittest.main()
