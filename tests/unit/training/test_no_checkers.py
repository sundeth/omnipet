"""No checkered patterns in the minigames (owner, 2026-11-11, round 14:
"Excite/PENZ - just realized were using checkered patterns on the result
screen, fix that, we should be using the excellent/great/good/bad text and
motifs, no checkered patterns anywhere").

A checker shows as 2x2 cells of two colours crossed (a b / b a), side by
side: a dithered row of a band makes a run of them as long as the row, a
dithered patch runs in both directions. A picture's stepped edges, letters'
corners and stars make cells here and there, one or two in a run. Every READY
and result banner, the backdrops and the pets' shadow are checked.
"""
import importlib
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "src"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import numpy as np  # noqa: E402
import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((240, 240))
from core import runtime_globals  # noqa: E402

#: The longest run of checker cells allowed, along a row or a column (a
#: dithered row across 240 pixels runs 239)
MOST = 6
SETS = ("dmx", "penz", "penog", "dm20_oem", "dmc", "dmm", "penc", "twin", "vbe", "dmgz", "ic")


def checker_cells(surface):
    """The longest run of 2x2 checker cells side by side, across or down."""
    a = pygame.surfarray.array3d(surface).astype(np.int32)
    c = a[..., 0] * 65536 + a[..., 1] * 256 + a[..., 2]
    p, q, r, s = c[:-1, :-1], c[1:, :-1], c[:-1, 1:], c[1:, 1:]
    cells = (p == s) & (q == r) & (p != q)
    longest = 0
    for lines in (cells, cells.T):
        for line in lines:
            run = 0
            for on in line:
                run = run + 1 if on else 0
                longest = max(longest, run)
    return longest


class _Manager:
    ui_scale = 1

    def load_sprite_integer_scaling(self, *a, **k):
        return pygame.Surface((8, 8))


class NoCheckers(unittest.TestCase):

    def setUp(self):
        self._saved = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, runtime_globals.UI_SCALE)
        runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
        runtime_globals.UI_SCALE = 1

    def tearDown(self):
        runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, runtime_globals.UI_SCALE = self._saved

    def test_excite_and_count_match_z_share_word_banners(self):
        """The results are words on a band in the devices' letters, EXCELLENT
        with its rails: the same banners in both minigames."""
        from ui.banners import dmx, penz
        from ui.components.minigame_banners import Banner
        for name in ("bad", "good", "great", "excellent", "megahit"):
            self.assertIs(dmx.SET[name], penz.SET[name], name)
            self.assertIsInstance(dmx.SET[name], Banner, name)
        self.assertTrue(dmx.SET["excellent"].brackets)
        self.assertFalse(hasattr(dmx, "DotBanner"))

    def test_no_banner_is_checkered(self):
        from ui.components.minigame_banners import MinigameBanners
        for set_name in SETS:
            player = MinigameBanners(_Manager(), set_name)
            for name, banner in importlib.import_module("ui.banners." + set_name).SET.items():
                for t in (0.3, 1.3):
                    surface = pygame.Surface((240, 240))
                    banner.draw(player, surface, t)
                    self.assertLess(checker_cells(surface), MOST, (set_name, name, t))

    def test_no_backdrop_is_checkered(self):
        from training import dm20_dmgz_backdrops, dmc_backdrops, twin_backdrop
        from ui.minigames.count_bar import paint_backdrop
        for module in (dm20_dmgz_backdrops, dmc_backdrops, twin_backdrop):
            for value in vars(module).values():
                if (isinstance(value, type) and issubclass(value, dm20_dmgz_backdrops.PixelBackdrop)
                        and value is not dm20_dmgz_backdrops.PixelBackdrop and value.paint
                        is not dm20_dmgz_backdrops.PixelBackdrop.paint):
                    canvas = pygame.Surface((240, 240))
                    value().paint(canvas, 240, 240)
                    self.assertLess(checker_cells(canvas), MOST, value.__name__)
        canvas = pygame.Surface((240, 240))
        paint_backdrop(canvas, 0, 0)
        self.assertLess(checker_cells(canvas), MOST, "count bar")

    def test_the_pets_shadow_is_solid_and_half_dark(self):
        from battle.attack_fx import SHADOW_ALPHA, AttackFX
        picture = AttackFX()._shadow(24, 1)
        self.assertEqual(picture.get_alpha(), SHADOW_ALPHA)
        w, h = picture.get_size()
        key = picture.get_colorkey()
        middle = [picture.get_at((x, h // 2))[:3] for x in range(w)]
        inside = [c for c in middle if tuple(c) != tuple(key[:3])]
        self.assertGreater(len(inside), w // 2)
        self.assertEqual(len({tuple(c) for c in inside}), 1)


if __name__ == "__main__":
    unittest.main()
