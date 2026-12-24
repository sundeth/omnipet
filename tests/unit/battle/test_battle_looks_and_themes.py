"""A hit's look from the attack sprite's colours, and a battle's theme from
its device (owner, 2026-11-11).

    battle.attack_fx.look_of(sprite)   red and orange fire, yellow thunder,
                                       green nature, cyan and blue water,
                                       violet dark, grey a blast; white,
                                       pink and the black dot sprites the
                                       classic spark
    battle.battle_theme.theme_for(m)   the device's banner set and sounds,
                                       the DMX's for a module with none
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))

import pygame

from battle import attack_fx
from battle.attack_fx import AttackFX, Look, look_of, share_look
from battle.battle_theme import MODULE_THEMES, THEMES, theme_for
from ui import fx_settings

REPO_ROOT = Path(__file__).resolve().parents[3]


def blob(color, size=24, rim=None):
    sprite = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.circle(sprite, color, (size // 2, size // 2), size // 2 - 2)
    pygame.draw.circle(sprite, rim or (0, 0, 0), (size // 2, size // 2), size // 2 - 2, 1)
    return sprite


class Display(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        cls.screen = pygame.display.set_mode((240, 240))


class LookCase(Display):
    def test_the_colour_ranges(self):
        for name, color, kind in (("red", (230, 40, 30), "fire"), ("orange", (250, 150, 30), "fire"),
                                  ("yellow", (250, 230, 60), "thunder"), ("green", (60, 200, 80), "nature"),
                                  ("cyan", (80, 220, 240), "water"), ("blue", (50, 90, 230), "water"),
                                  ("violet", (140, 60, 220), "dark"), ("grey", (150, 150, 150), "blast"),
                                  ("white", (250, 250, 250), "spark"), ("pink", (250, 120, 200), "spark"),
                                  ("black", (0, 0, 0), "spark")):
            with self.subTest(colour=name):
                self.assertEqual(look_of(blob(color)).kind, kind)

    def test_a_look_carries_the_sprites_own_colours_brightest_first(self):
        look = look_of(blob((230, 40, 30)))
        self.assertEqual(len(look.colors), 3)
        self.assertGreater(look.colors[0][0], look.colors[0][2])          # red, not blue
        sums = [sum(c) for c in look.colors]
        self.assertEqual(sums, sorted(sums, reverse=True))

    def test_a_sprite_is_read_once(self):
        sprite = blob((60, 200, 80))
        self.assertIs(look_of(sprite), look_of(sprite))
        self.assertIsNone(look_of(None))

    def test_a_picture_made_from_a_sprite_keeps_its_look(self):
        """A critical's gold rim would read as thunder on a small blue shot."""
        sprite = blob((50, 90, 230), size=12)
        rimmed = blob((50, 90, 230), size=12, rim=(255, 214, 96))
        share_look(sprite, rimmed)
        self.assertEqual(look_of(rimmed).kind, "water")
        self.assertIs(look_of(rimmed), look_of(sprite))

    def test_an_override_names_the_look_of_a_file(self):
        with mock.patch.dict(attack_fx.LOOK_OVERRIDES, {"77": "dark"}):
            self.assertEqual(look_of(blob((230, 40, 30)), "77").kind, "dark")

    @unittest.skipUnless((REPO_ROOT / "assets" / "atk").is_dir(), "assets/atk not present")
    def test_the_games_own_sprites_spread_over_the_looks(self):
        """The colour ranges are worth having only if they tell the game's
        sprites apart: no look takes more than half of the colour ones."""
        kinds = {}
        for path in sorted((REPO_ROOT / "assets" / "atk").glob("*.png")):
            if path.stem.endswith("_dot"):
                continue
            kind = look_of(pygame.image.load(str(path)).convert_alpha(), path.stem).kind
            kinds[kind] = kinds.get(kind, 0) + 1
        total = sum(kinds.values())
        self.assertGreaterEqual(len(kinds), 5, kinds)
        self.assertLess(max(kinds.values()), total / 2, kinds)


class HitCase(Display):
    def play(self, look, power, flashy=True):
        fx = AttackFX()
        with mock.patch.object(fx_settings, "_config", return_value=flashy), \
                mock.patch("battle.attack_fx.flashy", return_value=flashy):
            fx.hit(120, 120, power, look, shake=False)
            most = len(fx.particles)
            drawn = bool(fx.flashes)
            for _ in range(30):
                fx._step()
                for flash in fx.flashes:
                    x, y, age, kind, strength = flash[:5]
                    if kind in attack_fx.LOOK_STEPS:
                        fx._look_picture(kind, age, strength, 1, flash[5])
            return fx, most, drawn

    def test_every_look_plays_and_ends(self):
        colors = ((255, 200, 100), (220, 90, 40), (120, 30, 20))
        for kind in attack_fx.LOOKS:
            for power in (1, 2, 3):
                with self.subTest(look=kind, power=power):
                    fx, most, drawn = self.play(Look(kind, colors), power)
                    self.assertTrue(drawn)
                    self.assertGreater(most, 0)
                    self.assertFalse(fx.busy())

    def test_nothing_is_thrown_with_flashy_effects_off(self):
        fx, most, drawn = self.play(Look("fire"), 3, flashy=False)
        self.assertEqual(most, 0)
        self.assertFalse(drawn)

    def test_a_look_with_no_shake_leaves_the_camera_alone(self):
        fx, _most, _drawn = self.play(Look("water"), 3)
        self.assertEqual(fx.offset, (0, 0))

    def test_a_battle_throws_fewer_particles(self):
        colors = ((255, 200, 100), (220, 90, 40), (120, 30, 20))
        with mock.patch("battle.attack_fx.flashy", return_value=True):
            full, light = AttackFX(), AttackFX()
            light.density = 0.6
            full.hit(0, 0, 2, Look("fire", colors), shake=False)
            light.hit(0, 0, 2, Look("fire", colors), shake=False)
        self.assertLess(len(light.particles), len(full.particles))

    def test_no_look_is_the_classic_hit(self):
        with mock.patch("battle.attack_fx.flashy", return_value=True):
            fx = AttackFX()
            fx.hit(0, 0, 1)
        self.assertEqual(sorted(f[3] for f in fx.flashes), ["burst", "ring"])


class ThemeCase(unittest.TestCase):
    def test_a_device_has_its_own_theme(self):
        for module, banners in (("DMM", "dmm"), ("IC", "ic"), ("TWIN", "twin"), ("DMC", "dmc"),
                                ("DM20", "dm20_oem"), ("PENC", "penc"), ("PENZ", "penz"),
                                ("PENOG", "penog"), ("DMGZ", "dmgz"), ("VBE", "vbe"), ("DMX", "dmx")):
            with self.subTest(module=module):
                self.assertEqual(theme_for(module).banners, banners)

    def test_modules_of_one_line_share_it(self):
        for module, theme in (("DMXW", "DMX"), ("DMVR", "DM20"), ("DMOG", "DMC"), ("DMH", "DMC"),
                              ("PENGZ", "PENC"), ("D-3", "PENC"), ("PEN20", "PENOG"), ("VB", "VBE"),
                              ("XWM", "DMM")):
            with self.subTest(module=module):
                self.assertEqual(theme_for(module).name, theme)

    def test_no_device_is_the_dmx(self):
        for module in (None, "", "ACCEL", "PENX", "SOMETHING"):
            with self.subTest(module=module):
                self.assertEqual(theme_for(module).name, "DMX")

    def test_device_sounds(self):
        self.assertEqual(theme_for("DMM").sound("shot"), "dmm_shot")
        self.assertEqual(theme_for("DMM").sound("win"), "dmm_happy")
        self.assertEqual(theme_for("IC").sound("crit"), "ic_crit")
        self.assertEqual(theme_for("TWIN").sound("ready"), "twin_ready")
        # No sound of its own: the game's (None)
        self.assertIsNone(theme_for("DMC").sound("shot"))
        self.assertIsNone(theme_for("DMX").sound("win"))

    def test_every_theme_names_a_banner_set_and_sounds_that_exist(self):
        from models.game_sound import GameSound
        from ui.components.minigame_banners import load_set
        source = (REPO_ROOT / "src" / "models" / "game_sound.py").read_text(encoding="utf-8")
        for name, data in THEMES.items():
            with self.subTest(theme=name):
                self.assertIsNotNone(load_set(data["banners"]))
                self.assertIn("ready", load_set(data["banners"]))
                for what in ("ready", "shot", "crit", "win", "lose"):
                    if what in data:
                        self.assertIn(f'"{data[what]}"', source)
        for module, theme in MODULE_THEMES.items():
            self.assertIn(theme, THEMES, module)
        self.assertTrue(GameSound)


if __name__ == "__main__":
    unittest.main()
