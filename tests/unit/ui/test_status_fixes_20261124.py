"""The owner's Status, Inventory and Library findings of 2026-11-24.

    hearts     a stomach shown as a number (the iC) fills the hearts again past
               the last, a round a colour: red, yellow, blue, green
    words      the description bar's lines and the longer texts give no values
    icons      every Status field has an 8x8 icon (no text tag left but EXP)
    strip      the wheel and a drag along the strip scroll the pets
    USE        bigger at a unit of 1 (240, 320x240), its tap reaching round it
    settings   "Evolution Music" with OFF takes two lines: its arrow no longer
               covers the label
"""

import os
import sys
import unittest
from types import SimpleNamespace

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
pygame.display.set_mode((240, 240))

from core import pet_stats  # noqa: E402
from ui import hearts  # noqa: E402


class LayeredHearts(unittest.TestCase):
    def test_up_to_four_it_is_the_plain_meter(self):
        for value in range(5):
            self.assertEqual(pet_stats.layered_heart_fill(value, 4, 1), pet_stats.heart_fill(value, 4, 1))

    def test_past_four_the_hearts_fill_again_from_the_first(self):
        self.assertEqual(pet_stats.layered_heart_fill(5, 4, 1), ["full+1", "full", "full", "full"])
        self.assertEqual(pet_stats.layered_heart_fill(8, 4, 1), ["full+1"] * 4)
        self.assertEqual(pet_stats.layered_heart_fill(9, 4, 1), ["full+2", "full+1", "full+1", "full+1"])
        self.assertEqual(pet_stats.layered_heart_fill(15, 4, 1), ["full+3"] * 3 + ["full+2"])

    def test_other_meters_are_untouched(self):
        self.assertEqual(pet_stats.layered_heart_fill(9, 4, 4), pet_stats.heart_fill(9, 4, 4))

    def test_a_round_is_a_colour_of_the_same_shading(self):
        red = pygame.Surface((2, 1), pygame.SRCALPHA)
        red.set_at((0, 0), (214, 12, 58, 255))
        red.set_at((1, 0), (120, 120, 120, 255))          # a grey stays
        self.assertEqual(hearts.split("full+2"), ("full", 2))
        self.assertEqual(hearts.split("half"), ("half", 0))
        self.assertIs(hearts.layered(red, 0), red)
        yellow = hearts.layered(red, 1)
        c = yellow.get_at((0, 0))
        self.assertGreater(c.g, 150)
        self.assertGreater(c.r, 150)
        self.assertLess(c.b, 60)
        self.assertEqual(tuple(yellow.get_at((1, 0))), (120, 120, 120, 255))
        self.assertGreater(hearts.layered(red, 2).get_at((0, 0)).b, 150)       # blue


class StatusWords(unittest.TestCase):
    def test_no_line_gives_a_value(self):
        from ui import status_fields
        pet = SimpleNamespace(
            name="Agumon", module="NONE", stage=3, attribute="Va", version=1, age=3, weight=21, hunger=3, strength=2,
            effort=5, dp=3, energy=4, stomach=4, level=4, experience=40, battles=12, win=7, totalBattles=40,
            totalWin=20, mistakes=2, sleep_disturbances=3, overfeed=1, injury_total=2, sick_total=1, virus=7,
            trophies=12, vital_values=340, reliability=12, star=0, preview_evolution=lambda: None)
        stats = ["Age", "Weight", "Hunger", "Strength", "Effort", "DP", "Battles", "Win Rate", "Total Win Rate",
                 "Level", "Trophies", "Vital Values", "Sleep Disturbances", "Overfeed", "Injuries", "Sicknesses",
                 "Virus", "Mistakes/Condition Hearts"]
        module = SimpleNamespace(visible_stats=stats, care_fixed_4_hearts=True, strength_max=0,
                                 use_condition_hearts=False, load_event_extras=lambda: {})
        orig = status_fields.get_module
        status_fields.get_module = lambda name: module
        try:
            care = status_fields._care(pet, module, stats)
            battle = status_fields._battle(pet, [s for s in stats if s != "Power"])
            record = status_fields._record(pet, module, stats, None)
        finally:
            status_fields.get_module = orig
        for row in care + battle + record:
            with self.subTest(row=row["key"]):
                self.assertFalse(any(ch.isdigit() for ch in row["desc"]), row["desc"])
                self.assertFalse(any(ch.isdigit() for ch in row["more"]), row["more"])


class StatusIcons(unittest.TestCase):
    def test_every_field_has_its_icon(self):
        from ui.components import status_board
        from utils.asset_utils import asset_snake
        for key, name in status_board.ICONS.items():
            with self.subTest(key=key):
                path = os.path.join(REPO_ROOT, status_board.ICON_FOLDER, asset_snake(name) + ".png")
                self.assertTrue(os.path.exists(path), path)
                self.assertEqual(pygame.image.load(path).get_size(), (8, 8) if key != "bar" else (32, 8))
        for key in ("disturb", "overfeed", "virus", "evo", "sleeps", "wakes", "poop", "feed", "level"):
            self.assertIn(key, status_board.ICONS)


class SettingsRows(unittest.TestCase):
    def test_a_row_too_long_for_its_value_takes_two_lines(self):
        from scenes.library_views.settings import SettingsPane
        pane = SettingsPane.__new__(SettingsPane)
        w = 232 - SettingsPane.COL - 3
        evo = {"label": "Evolution Music", "type": "toggle", "get": lambda: "ON"}
        battle = {"label": "Battle Music", "type": "toggle", "get": lambda: "OFF"}
        action = {"label": "Notification Settings", "type": "action"}
        self.assertTrue(pane._tall(evo, w))
        self.assertFalse(pane._tall(battle, w))
        self.assertFalse(pane._tall(action, w))


if __name__ == "__main__":
    unittest.main()
