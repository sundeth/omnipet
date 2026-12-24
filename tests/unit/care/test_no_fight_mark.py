"""The mark under a Digimon that sits battles out (owner, 2026-12-18: "when
all pets fight is off, show an icon under the dinkies, maybe a sword with an
x over"): ui.no_fight_mark.

A pet of a non-combat module (the DinoKun) carries it while the Settings'
All Pets Fight is off, never an egg, never a pet of a fighting module; the
picture is one per scale, integer multiples of its 12 x 12. It shows only
where a battle picks its fighters (owner, 2026-12-19): the LOCAL/link
picker's cell and the Adventure trail's party, not the main screen.
"""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT / 'src', ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import pygame  # noqa: E402
from core import game_globals, runtime_globals  # noqa: E402,F401
from ui import no_fight_mark  # noqa: E402
# (imported before setUp swaps the configuration: they read it at import)
from scenes.battle_views.adventure_trail_view import AdventureTrailView  # noqa: E402
from scenes.battle_views.link_common import PickStrip  # noqa: E402

KUN = SimpleNamespace(non_combat=True)
DMC = SimpleNamespace(non_combat=False)


def pet(module, stage=2):
    return SimpleNamespace(module=module, stage=stage)


class NoFightMarkTest(unittest.TestCase):
    def setUp(self):
        pygame.init()
        modules = {"DINOKUN": KUN, "DMC": DMC}
        self.patch = patch("utils.module_utils.get_module", lambda name: modules.get(name))
        self.patch.start()
        self.config = getattr(game_globals, "configuration", None)
        game_globals.configuration = SimpleNamespace(non_combat_battles=False)

    def tearDown(self):
        self.patch.stop()
        game_globals.configuration = self.config

    def test_a_dinokun_carries_it_while_all_pets_fight_is_off(self):
        self.assertTrue(no_fight_mark.shows(pet("DINOKUN")))
        self.assertTrue(no_fight_mark.shows(pet("DINOKUN", stage=1)), "a Baby never fights: the mark says so")

    def test_not_with_all_pets_fight_on(self):
        game_globals.configuration.non_combat_battles = True
        self.assertFalse(no_fight_mark.shows(pet("DINOKUN")))

    def test_never_an_egg_nor_a_fighting_module(self):
        self.assertFalse(no_fight_mark.shows(pet("DINOKUN", stage=0)))
        self.assertFalse(no_fight_mark.shows(pet("DMC")))

    def test_one_picture_a_scale(self):
        one = no_fight_mark.picture(1)
        self.assertEqual(one.get_size(), (12, 12))
        self.assertEqual(no_fight_mark.picture(3).get_size(), (36, 36))
        self.assertIs(no_fight_mark.picture(3), no_fight_mark.picture(3))
        corners = [one.get_at((1, 1)), one.get_at((10, 1)), one.get_at((1, 10)), one.get_at((10, 10))]
        self.assertTrue(all(c[:3] == no_fight_mark.CROSS for c in corners), "the cross runs corner to corner")


    def test_not_on_the_main_screen(self):
        source = (ROOT / "src" / "scenes" / "scene_maingame.py").read_text(encoding="utf-8")
        self.assertNotIn("no_fight_mark", source)

    def test_the_adventure_party_shows_it_under_the_pet(self):
        dino = SimpleNamespace(module="DINOKUN", stage=2, state="idle", name="Gaokun")
        self.assertEqual(AdventureTrailView._meter(dino), ("badge", no_fight_mark.picture(1)))

    def test_the_link_picker_marks_the_cell_corner(self):
        canvas = pygame.Surface((60, 60), pygame.SRCALPHA)
        strip = SimpleNamespace(_marked={1})
        PickStrip._mark(strip, canvas, 0, 30, 30, 32, 0)
        self.assertEqual(canvas.get_bounding_rect().size, (0, 0), "an unmarked pet's cell stays as it was")
        PickStrip._mark(strip, canvas, 1, 30, 30, 32, 0)
        box = canvas.get_bounding_rect()
        self.assertEqual(box.size, (12, 12))
        self.assertEqual(box.bottomright, (30 + 16 + 3, 30 + 16 + 3), "at the sprite box's lower right")


if __name__ == "__main__":
    unittest.main()
