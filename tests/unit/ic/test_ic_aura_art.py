"""The Aura round a Digimon (utils.aura_art, 2026-12-02).

The owner: the Aura is one picture, "its the same effect the aura item does
for ic 10x and 20x", ripped from his Burst recording "(its just an outline)"
and drawn coloured in game: round the Burst's Aura in battle, and round the
iCs wearing the Aura item in battle and on the main screen.
assets/pet/aura.png is 24 x 24 dots, the Digimon's 16 x 16 box at (4, 8).
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

import pygame  # noqa: E402
import models.game_pet  # noqa: E402,F401  (the game's import order)
from utils import accessory_utils, aura_art  # noqa: E402

ASSET = os.path.join(ROOT, aura_art.AURA_PATH)
KEY = (255, 0, 255)


def setUpModule():
    pygame.init()


def dots():
    """The asset's dots: a set of (col, row)."""
    mask = pygame.mask.from_surface(pygame.image.load(ASSET), 127)
    w, h = mask.get_size()
    return {(x, y) for x in range(w) for y in range(h) if mask.get_at((x, y))}


def ink(surface):
    """(col, row) -> colour of every keyed-in pixel."""
    w, h = surface.get_size()
    key = surface.get_colorkey()[:3]
    out = {}
    for y in range(h):
        for x in range(w):
            c = tuple(surface.get_at((x, y)))[:3]
            if c != key:
                out[(x, y)] = c
    return out


class Picture(unittest.TestCase):

    def setUp(self):
        aura_art.reset()
        self.addCleanup(aura_art.reset)

    def test_the_asset_is_the_filmed_outline(self):
        picture = pygame.image.load(ASSET)
        self.assertEqual(picture.get_size(), (24, 24))
        on = dots()
        self.assertTrue(on)
        # Black dots on transparent, as the device draws them
        for x, y in on:
            self.assertEqual(tuple(picture.get_at((x, y)))[:3], (0, 0, 0))
        # The Digimon's box (cols 4-19, rows 8-23) stays clear but for the
        # sides curving in at its feet (the last three rows)
        inside = {(x, y) for x, y in on if 4 <= x <= 19 and 8 <= y <= 20}
        self.assertFalse(inside)
        # Tongues over the box, and a side on each hand down to its feet
        self.assertTrue(any(y < 5 for _x, y in on))
        for y in range(5, 24):
            self.assertTrue(any(x < 5 for x, yy in on if yy == y), y)
            self.assertTrue(any(x > 18 for x, yy in on if yy == y), y)

    def test_its_size_follows_the_sprite(self):
        for size in (32, 48, 64, 80):
            art = aura_art.picture(size, size, phase=0)
            self.assertEqual(art.get_size(), (size * 3 // 2, size * 3 // 2))
            self.assertEqual(aura_art.offset(size, size), (-size // 4, -size // 2))

    def test_each_dot_is_solid(self):
        art = aura_art.picture(48, 48, phase=0)
        lit = ink(art)
        for x, y in dots():
            for dx in range(3):
                for dy in range(3):
                    self.assertIn((3 * x + dx, 3 * y + dy), lit)
        self.assertEqual(len(lit), 9 * len(dots()))

    def test_it_is_keyed_not_alpha(self):
        art = aura_art.picture(48, 48, phase=0)
        self.assertIsNotNone(art.get_colorkey())
        self.assertFalse(art.get_flags() & pygame.SRCALPHA)

    def test_fire_colours_by_row(self):
        lit = ink(aura_art.picture(16, 16, phase=0))
        self.assertEqual({lit[p] for p in lit if p[1] < 3}, {aura_art.tone(0)})
        self.assertEqual({lit[p] for p in lit if p[1] >= 12}, {aura_art.tone(23)})
        for c in lit.values():
            self.assertNotEqual(c, (255, 255, 255))

    def test_flipped_is_the_mirror(self):
        plain = ink(aura_art.picture(16, 16, phase=0))
        flipped = ink(aura_art.picture(16, 16, flipped=True, phase=0))
        self.assertEqual(set(flipped), {(23 - x, y) for x, y in plain})

    def test_no_art_draws_nothing(self):
        surface = pygame.Surface((80, 80))
        surface.fill((10, 20, 30))
        aura_art.draw(surface, (16, 16), (20, 30), phase=0, path=os.path.join(ROOT, "no", "such.png"))
        self.assertEqual(ink_count(surface, (10, 20, 30)), 0)


def ink_count(surface, ground):
    w, h = surface.get_size()
    return sum(1 for x in range(w) for y in range(h) if tuple(surface.get_at((x, y)))[:3] != ground)


class Flicker(unittest.TestCase):
    """Still with Flashy Effects off; on, only the tongues trade colours,
    no faster than 0.2 s a state (the flash rule)."""

    def test_flashy_off_is_still(self):
        with patch("ui.fx_settings.flashy", return_value=False):
            phases = set()
            for t in range(0, 4000, 50):
                with patch("utils.aura_art.time.monotonic", return_value=t / 1000):
                    phases.add(aura_art.phase_now())
        self.assertEqual(phases, {0})

    def test_flashy_on_trades_the_tongues_slowly(self):
        self.assertGreaterEqual(aura_art.FLICKER_S, 0.2)
        with patch("ui.fx_settings.flashy", return_value=True):
            seen = []
            for t in range(0, 2000, 50):
                with patch("utils.aura_art.time.monotonic", return_value=t / 1000):
                    seen.append(aura_art.phase_now())
        self.assertEqual(set(seen), {0, 1})
        runs, run = [], 1
        for a, b in zip(seen, seen[1:]):
            if a == b:
                run += 1
            else:
                runs.append(run)
                run = 1
        self.assertTrue(all(r * 50 >= 200 for r in runs), runs)
        a = ink(aura_art.picture(16, 16, phase=0))
        b = ink(aura_art.picture(16, 16, phase=1))
        changed = {p for p in a if a[p] != b[p]}
        self.assertTrue(changed)
        self.assertTrue(all(y < 6 for _x, y in changed), "only the tongues change")


class Pet(SimpleNamespace):
    __hash__ = object.__hash__


class Wearing(unittest.TestCase):
    """The Aura item on the main screen and in battle."""

    AURA = SimpleNamespace(id="aura", status="aura", min_stage=6)
    AFRO = SimpleNamespace(id="afro", status="head", min_stage=0)

    def wearer(self, item, stage=6):
        p = patch.object(accessory_utils, "_item", side_effect=lambda i: item if i else None)
        p.start()
        self.addCleanup(p.stop)
        return Pet(accessory=item.id if item else None, stage=stage, state="", direction=0)

    def test_the_main_screen_draws_it_behind(self):
        pet = self.wearer(self.AURA)
        with patch.object(aura_art, "draw") as draw:
            accessory_utils.draw_behind(pygame.Surface((10, 10)), pet, pygame.Surface((48, 48)), (5, 7))
        draw.assert_called_once()
        self.assertEqual(draw.call_args.args[1:], ((48, 48), (5, 7)))

    def test_too_young_or_another_item_draws_none(self):
        for item, stage in ((self.AURA, 5), (self.AFRO, 6)):
            pet = self.wearer(item, stage)
            with patch.object(aura_art, "draw") as draw:
                accessory_utils.draw_behind(pygame.Surface((10, 10)), pet, pygame.Surface((48, 48)), (0, 0))
            draw.assert_not_called()

    def test_battle_wraps_air_signal_auras_and_aura_items(self):
        from battle.battle_encounter import BattleEncounter
        plain = Pet(accessory=None, stage=6, state="")
        air = Pet(accessory=None, stage=6, state="")
        wearer = self.wearer(self.AURA)
        encounter = SimpleNamespace(aura_pets={air})
        has = BattleEncounter._has_aura
        self.assertTrue(has(encounter, air))
        self.assertTrue(has(encounter, SimpleNamespace(pet=air)), "a battle wrapper's pet")
        self.assertTrue(has(encounter, wearer))
        self.assertFalse(has(encounter, plain))
        self.assertFalse(has(SimpleNamespace(aura_pets=set()), plain))


if __name__ == "__main__":
    unittest.main()
