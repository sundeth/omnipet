"""Saved pets' attack-sprite ids moved to PEN20's new numbering (2026-11-12).

The PEN20 module's `atk/` went from 108 sprites closed up into a run to the
device's 117 at sprite + 1 (the PEN20_ATTACK_INDEX sheet). A pet carries its
ids in the save, so utils.atk_numbering moves them picture for picture --
only once the installed module has the new folder, and only once.
"""

import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from utils import atk_numbering  # noqa: E402
from utils.atk_numbering import CURRENT, PEN20_OLD_TO_NEW, mark_hatched, migrate  # noqa: E402


def module_folder(with_new_bank: bool) -> str:
    folder = tempfile.mkdtemp()
    os.makedirs(os.path.join(folder, "atk"))
    if with_new_bank:
        open(os.path.join(folder, "atk", "117.png"), "wb").close()
    return folder


def pet(module="PEN20", main=26, alt=57, **kw):
    return SimpleNamespace(module=module, name="Tentomon", atk_main=main, atk_alt=alt,
                           atk_alt_2=5, **kw)


class TestTable(unittest.TestCase):
    def test_table_covers_the_old_folder_in_order(self):
        self.assertEqual(sorted(PEN20_OLD_TO_NEW), list(range(1, 109)))
        new = [PEN20_OLD_TO_NEW[k] for k in range(1, 109)]
        self.assertEqual(new, sorted(new), "the renumber kept the folder's order")
        self.assertEqual(len(set(new)), 108)
        self.assertTrue(all(1 <= v <= 117 for v in new))

    def test_the_missing_pictures_are_the_ones_the_old_folder_lacked(self):
        # Device sprites 19, 64, 68, 70, 71, 75, 88, 90 and 111 (files + 1).
        missing = set(range(1, 118)) - set(PEN20_OLD_TO_NEW.values())
        self.assertEqual(missing, {20, 65, 69, 71, 72, 76, 89, 91, 112})

    def test_up_to_19_nothing_moves(self):
        self.assertTrue(all(PEN20_OLD_TO_NEW[k] == k for k in range(1, 20)))
        self.assertEqual(PEN20_OLD_TO_NEW[20], 21)
        self.assertEqual(PEN20_OLD_TO_NEW[108], 117)


class TestMigrate(unittest.TestCase):
    def test_old_pen20_pet_is_moved_once(self):
        folder = module_folder(True)
        p = pet(main=26, alt=57)     # Tentomon's old files: sprites 26 and 57
        self.assertTrue(migrate(p, folder_of=lambda m: folder))
        self.assertEqual((p.atk_main, p.atk_alt), (27, 58))   # the sheet's 26/57 + 1
        self.assertEqual(p.atk_alt_2, 5, "the crit bank is another folder")
        self.assertEqual(p.atk_numbering, CURRENT)
        self.assertFalse(migrate(p, folder_of=lambda m: folder))
        self.assertEqual((p.atk_main, p.atk_alt), (27, 58))

    def test_no_sprite_stays_none(self):
        folder = module_folder(True)
        p = pet(main=55, alt=0)
        migrate(p, folder_of=lambda m: folder)
        self.assertEqual((p.atk_main, p.atk_alt), (56, 0))

    def test_old_module_folder_leaves_the_pet_for_later(self):
        old = module_folder(False)
        p = pet(main=26, alt=57)
        self.assertFalse(migrate(p, folder_of=lambda m: old))
        self.assertEqual((p.atk_main, p.atk_alt), (26, 57))
        self.assertEqual(getattr(p, "atk_numbering", 0), 0)
        new = module_folder(True)
        self.assertTrue(migrate(p, folder_of=lambda m: new))
        self.assertEqual((p.atk_main, p.atk_alt), (27, 58))

    def test_missing_module_leaves_the_pet_for_later(self):
        p = pet()
        self.assertFalse(migrate(p, folder_of=lambda m: None))
        self.assertEqual(getattr(p, "atk_numbering", 0), 0)

    def test_other_modules_are_only_marked(self):
        p = pet(module="DMX", main=26, alt=31)
        self.assertFalse(migrate(p, folder_of=lambda m: None))
        self.assertEqual((p.atk_main, p.atk_alt, p.atk_numbering), (26, 31, CURRENT))

    def test_a_pen20_pet_from_step_1_is_not_moved_again(self):
        folder = module_folder(True)
        p = pet(main=27, alt=58, atk_numbering=1)
        self.assertFalse(migrate(p, folder_of=lambda m: folder))
        self.assertEqual((p.atk_main, p.atk_alt, p.atk_numbering), (27, 58, CURRENT))


class TestDM20(unittest.TestCase):
    """Step 2: the DM20's folder became the shared 117 too."""

    def test_table_lands_on_the_dm20s_own_pictures(self):
        from battle.sim.protocol_constants import DM20
        self.assertEqual(sorted(atk_numbering.DM20_OLD_TO_NEW), list(range(1, 45)))
        new = [atk_numbering.DM20_OLD_TO_NEW[k] for k in range(1, 45)]
        self.assertEqual(new, sorted(set(new)))
        # Every old picture is one the DM20 draws: the bank less 19 and 33,
        # which the guide's 44 lacked.
        self.assertEqual({v - 1 for v in new}, set(DM20.SHOT_BANK) - {19, 34})

    def test_a_dm20_pet_marked_at_step_1_is_moved(self):
        folder = module_folder(True)
        # Agumon's old files: strong 2, weak 26 (picture 26, the wire's 26).
        p = pet(module="DM20", main=2, alt=26, atk_numbering=1)
        self.assertTrue(migrate(p, folder_of=lambda m: folder))
        self.assertEqual((p.atk_main, p.atk_alt, p.atk_numbering), (2, 27, CURRENT))

    def test_dm20_pet_on_an_old_folder_waits(self):
        p = pet(module="DM20", main=2, alt=26)
        mark_hatched(p, folder_of=lambda m: module_folder(False))
        self.assertLess(p.atk_numbering, 2, "before DM20's step")
        self.assertFalse(migrate(p, folder_of=lambda m: module_folder(False)))
        self.assertTrue(migrate(p, folder_of=lambda m: module_folder(True)))
        self.assertEqual((p.atk_main, p.atk_alt), (2, 27))


class TestMarkHatched(unittest.TestCase):
    def test_hatched_from_the_new_folder_is_current(self):
        folder = module_folder(True)
        p = pet(main=27, alt=58)
        mark_hatched(p, folder_of=lambda m: folder)
        self.assertEqual(p.atk_numbering, CURRENT)
        self.assertFalse(migrate(p, folder_of=lambda m: folder))
        self.assertEqual((p.atk_main, p.atk_alt), (27, 58))

    def test_hatched_from_an_old_folder_is_moved_when_the_module_updates(self):
        p = pet(main=26, alt=57)
        mark_hatched(p, folder_of=lambda m: module_folder(False))
        self.assertEqual(p.atk_numbering, 0)
        self.assertTrue(migrate(p, folder_of=lambda m: module_folder(True)))
        self.assertEqual((p.atk_main, p.atk_alt), (27, 58))


class TestSaveRoundTrip(unittest.TestCase):
    """A real GamePet, pickled the way the save keeps it."""

    def setUp(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        android = os.path.join(REPO_ROOT, "tests", "unit", "android")
        if android not in sys.path:
            sys.path.insert(0, android)
        from unittest.mock import patch
        from models.game_pet import GamePet
        from test_android_offline import module
        self.patch, self.GamePet = patch, GamePet
        self.mod = module(name="PEN20", folder_path=module_folder(True))

    def make(self, **species):
        from test_android_offline import species as make_species
        GamePet, patch = self.GamePet, self.patch
        with patch("models.game_pet.get_module", return_value=self.mod), \
                patch("utils.module_utils.get_module", return_value=self.mod), \
                patch.object(GamePet, "load_sprite"), patch.object(GamePet, "begin_position"):
            return GamePet(make_species(module="PEN20", **species))

    def load(self, state):
        import pickle
        GamePet, patch = self.GamePet, self.patch
        loaded = GamePet.__new__(GamePet)
        with patch("models.game_pet.get_module", return_value=self.mod), \
                patch("utils.module_utils.get_module", return_value=self.mod), \
                patch.object(GamePet, "load_sprite"):
            loaded.__setstate__(pickle.loads(pickle.dumps(state)))
            # As game_globals, the boot scene and the freezer do after loading.
            loaded.patch()
        return loaded

    def test_a_save_from_before_is_moved(self):
        p = self.make(name="Tentomon", atk_main=27, atk_alt=58)
        self.assertEqual(p.atk_numbering, CURRENT, "hatched from the new folder")
        state = p.__getstate__()
        state.pop("atk_numbering")
        state.update(atk_main=26, atk_alt=57)          # as 1.0 saved it
        loaded = self.load(state)
        self.assertEqual((loaded.atk_main, loaded.atk_alt, loaded.atk_numbering), (27, 58, CURRENT))

    def test_a_current_save_is_left_alone(self):
        p = self.make(name="Tentomon", atk_main=27, atk_alt=58)
        loaded = self.load(p.__getstate__())
        self.assertEqual((loaded.atk_main, loaded.atk_alt), (27, 58))


class TestInstalledModule(unittest.TestCase):
    """The PEN20 module in this workspace, where it is installed."""

    FOLDER = os.path.join(REPO_ROOT, "modules", "PEN20")

    @unittest.skipUnless(os.path.isdir(os.path.join(REPO_ROOT, "modules", "PEN20", "atk")),
                         "PEN20 module not installed")
    def test_installed_folder_is_the_full_bank(self):
        atk = os.path.join(self.FOLDER, "atk")
        for n in range(1, 118):
            for suffix in ("", "_dot"):
                self.assertTrue(os.path.isfile(os.path.join(atk, f"{n}{suffix}.png")), f"{n}{suffix}")
        self.assertTrue(atk_numbering._on_new_folder("PEN20", lambda m: self.FOLDER))


if __name__ == "__main__":
    unittest.main()
