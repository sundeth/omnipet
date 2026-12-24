"""The `_kun` sprite format (utils.kun_format; the DinoKun, owner 2026-12-17):
32 frames a character, up to 19 x 16 dots, given to the Digimon scenes as
their `_dmc` frames 0-15 and whole to the DinoKun's own scenes.

    complete   every one of the 32 present: a pose's missing slots repeat
               its own frames, a pose with none shows its FALLBACK
    wobble     frame 31, the idle's optional third drawing (2026-12-19):
               the idle plays 0 1 0 1 0 31 0 31 as the device's egg does;
               a set without it idles 0, 1 as before; the egg board plays
               a `_kun` egg's whole idle
    dmc_view   the `_dmc` frames; SPECIAL only from an attack frame of the
               set's own (a critical hit looks for it)
    loader     a module with "name_format": "$_kun" loads `<name>_kun.zip`,
               remapped, whole pixels by height (57 x 48 stays 57 x 48)
"""
import io
import os
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "support"))

import pygame

from core import game_globals, runtime_globals  # noqa: F401  (runtime_globals first: the import order)
from models.game_configuration import GameConfiguration
from utils import kun_format, pet_formats
from utils.sprite_utils import load_pet_sprites_resolved
import paths


class Complete(unittest.TestCase):
    def test_every_slot_belongs_to_one_pose(self):
        slots = [s for v in kun_format.SLOTS.values() for s in v]
        self.assertEqual(sorted(slots), list(range(kun_format.FRAMES)))

    def test_play_orders_use_existing_slots(self):
        for pose, order in kun_format.POSES.items():
            for f in order:
                self.assertTrue(0 <= f < kun_format.FRAMES, (pose, f))

    def test_full_set_is_kept(self):
        own = {n: "f%d" % n for n in range(kun_format.FRAMES)}
        self.assertEqual(kun_format.complete(own), own)

    def test_missing_pose_shows_its_fallback(self):
        own = {0: "idle0", 1: "idle1", 2: "open", 3: "closed", 5: "cry", 11: "sick"}
        full = kun_format.complete(own)
        self.assertEqual(len(full), kun_format.FRAMES)
        self.assertEqual(full[31], "idle1")           # wobble -> idle frame 1
        self.assertEqual(full[4], "idle0")            # happy -> idle
        self.assertEqual(full[13], "open")            # drink -> eat
        self.assertEqual(full[14], "closed")
        self.assertEqual(full[17], "sick")            # cold -> sick
        self.assertEqual(full[12], "sick")            # a pose's own frame repeated
        self.assertEqual(full[6], "cry")
        self.assertEqual(full[19], "cry")             # angry -> sad
        self.assertEqual((full[15], full[16]), ("idle0", "idle0"))  # train: idle, the smile (-> idle)
        self.assertEqual((full[29], full[30]), ("open", "closed"))  # attack -> eat

    def test_train_takes_idle_and_smile(self):
        full = kun_format.complete({0: "idle0", 1: "idle1", 4: "smile"})
        self.assertEqual((full[15], full[16]), ("idle0", "smile"))

    def test_no_idle_no_set(self):
        self.assertEqual(kun_format.complete({4: "smile"}), {})

    def test_play_order(self):
        full = kun_format.complete({n: n for n in range(31)})
        self.assertEqual(kun_format.play(full, "happy"), [3, 4])
        self.assertEqual(kun_format.play(full, "bath"), [26, 27, 26, 28])


class Wobble(unittest.TestCase):
    """The egg's wobble as the device plays it (the app's hatching frames
    10-26): normal, narrow twice, then normal, wide twice."""

    def test_an_egg_wobbles_narrow_then_wide(self):
        full = kun_format.complete({0: "egg", 1: "narrow", 4: "cracked", 31: "wide"})
        self.assertEqual(kun_format.play(full, "idle"),
                         ["egg", "narrow", "egg", "narrow", "egg", "wide", "egg", "wide"])
        self.assertEqual(full[4], "cracked")          # the hatching frame stays

    def test_a_set_without_it_idles_as_before(self):
        full = kun_format.complete({0: "a", 1: "b", 9: "s", 10: "t"})
        self.assertEqual(kun_format.play(full, "idle"), ["a", "b"] * 4)

    def test_it_is_optional_and_never_a_dmc_frame(self):
        self.assertIn(31, kun_format.SLOTS["wobble"])
        self.assertNotIn(31, kun_format.DMC_FROM_KUN.values())
        self.assertEqual(kun_format.FRAMES, 32)

    def test_idle_frame(self):
        self.assertEqual([kun_format.idle_frame(s) for s in range(10)], [0, 1, 0, 1, 0, 31, 0, 31, 0, 1])


class DmcView(unittest.TestCase):
    def test_mapping(self):
        full = kun_format.complete({n: n for n in range(29)})       # no attack frames
        view = kun_format.dmc_view(full, {n: n for n in range(29)})
        self.assertEqual(view[2], 4)        # HAPPY: the smile
        self.assertEqual(view[3], 19)       # ANGRY: the hot face
        self.assertEqual((view[8], view[9]), (2, 3))    # EAT1/2
        self.assertEqual(view[10], 7)       # NOPE
        self.assertEqual((view[11], view[12]), (9, 10))  # NAP
        self.assertEqual(view[13], 11)      # SICK
        self.assertEqual(view[14], 5)       # LOSE: crying
        self.assertEqual((view[6], view[7]), (2, 3))    # ATK: the attack's fallback, eat
        self.assertNotIn(15, view)          # no SPECIAL without an attack frame

    def test_special_from_own_attack(self):
        own = {n: n for n in range(31)}
        self.assertEqual(kun_format.dmc_view(kun_format.complete(own), own)[15], 29)

    def test_is_kun(self):
        self.assertTrue(kun_format.is_kun("$_kun"))
        self.assertFalse(kun_format.is_kun("$_dmc"))
        self.assertFalse(kun_format.is_kun(None))


class OnlyKun(unittest.TestCase):
    """D3 (owner, 2026-12-17): with only pets of a format of their own in
    the party (DinoKuns, Tamagotchis) the standard Food and Vitamin leave the item menu."""

    def only(self, *modules):
        from types import SimpleNamespace
        formats = {"DINOKUN": "$_kun", "DMC": "$_dmc"}
        pets = [SimpleNamespace(module=m) if m else None for m in modules]
        with mock.patch("utils.module_utils.get_module",
                        side_effect=lambda name: SimpleNamespace(name_format=formats.get(name, ""))):
            return pet_formats.only_own(pets)

    def test_the_party(self):
        self.assertTrue(self.only("DINOKUN"))
        self.assertTrue(self.only("DINOKUN", None, "DINOKUN"))
        self.assertFalse(self.only("DINOKUN", "DMC"))
        self.assertFalse(self.only("DMC"))
        self.assertFalse(self.only())
        self.assertFalse(self.only(None))

    def test_the_inventory_leaves_them_out(self):
        src = (ROOT / "src" / "scenes" / "scene_inventory.py").read_text(encoding="utf-8")
        self.assertIn("pet_formats.only_own(game_globals.pet_list)", src.split("def load_inventory_items")[1])


class Loader(unittest.TestCase):
    """A `_kun` zip in a module folder, loaded as the game loads a pet."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def setUp(self):
        self.folder = paths.temp_dir("kun_")
        os.makedirs(os.path.join(self.folder, "monsters_dot"))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n in (0, 1, 2, 3, 4, 5, 9, 10, 19):
                pic = pygame.Surface((57, 48), pygame.SRCALPHA)
                pic.fill((n, 0, 0, 255))
                b = io.BytesIO()
                pygame.image.save(pic, b, "x.png")
                z.writestr("%d.png" % n, b.getvalue())
        with open(os.path.join(self.folder, "monsters_dot", "Babykun_kun.zip"), "wb") as f:
            f.write(buf.getvalue())
        self._config = game_globals.configuration
        game_globals.configuration = GameConfiguration()
        game_globals.configuration.sprite_resolution_preference = 0
        game_globals.configuration.enable_old_sprites = True

    def tearDown(self):
        game_globals.configuration = self._config

    def test_loads_remapped_and_whole(self):
        kun = {}
        with mock.patch("core.runtime_globals.game_console"):
            view, fmt = load_pet_sprites_resolved(
                "Babykun", self.folder, "$_kun", size=(48, 48),
                primary_sprite_format="Dot", secondary_sprite_format="Color", own=kun)
        self.assertEqual(fmt, "Dot")
        self.assertEqual(len(kun), kun_format.FRAMES)
        red = lambda s: s.get_at((0, 0))[0]  # noqa: E731
        self.assertEqual(red(view[2]), 4)            # HAPPY <- kun 4
        self.assertEqual(red(view[3]), 19)           # ANGRY <- kun 19
        self.assertEqual(red(view[14]), 5)           # LOSE <- kun 5
        self.assertEqual(red(kun[13]), 2)            # drink -> eat
        self.assertNotIn(15, view)
        # 57 x 48 asked for in a 48 x 48 slot: whole pixels by height, its own width
        self.assertEqual(view[0].get_size(), (57, 48))

    def test_the_egg_board_plays_a_kun_eggs_whole_wobble(self):
        from types import SimpleNamespace
        from ui.components.egg_board import EggBoard
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n, w, h in ((0, 13, 15), (1, 11, 15), (4, 13, 15), (31, 15, 12)):
                pic = pygame.Surface((57, 48), pygame.SRCALPHA)
                pic.fill((n * 3, 0, 0, 255), (0, 48 - h * 3, w * 3, h * 3))
                b = io.BytesIO()
                pygame.image.save(pic, b, "x.png")
                z.writestr("%d.png" % n, b.getvalue())
        with open(os.path.join(self.folder, "monsters_dot", "Egg_kun.zip"), "wb") as f:
            f.write(buf.getvalue())
        module = SimpleNamespace(name_format="$_kun", folder_path=self.folder, primary_sprite_format="Dot",
                                 secondary_sprite_format="Color", backgrounds=[])
        egg = {"name": "Egg", "art": None}
        page = {"art_loaded": False, "module": module, "name": "KUN",
                "devices": [{"raw": None, "eggs": [egg]}]}
        board = EggBoard.__new__(EggBoard)
        board.rules = SimpleNamespace(calculate_module_stats=lambda name: {})
        with mock.patch("core.runtime_globals.game_console"):
            board.load_art(page)
        red = [f.get_at((0, f.get_height() - 1))[0] for f in egg["art"]]
        self.assertEqual(red, [0, 3, 0, 3, 0, 93, 0, 93])

    def test_dmc_module_untouched(self):
        kun = {}
        with mock.patch("core.runtime_globals.game_console"):
            view, fmt = load_pet_sprites_resolved(
                "Babykun", self.folder, "$_dmc", size=(48, 48),
                primary_sprite_format="Dot", secondary_sprite_format="Color", own=kun)
        self.assertEqual((view, fmt, kun), ({}, None, {}))


if __name__ == "__main__":
    unittest.main()
