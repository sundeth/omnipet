"""A renamed module (DMRV -> DMVR) keeps everything a player has on it.

Covers the save, the files beside it, an installed copy, first-time reward
keys, and the old name arriving from an older client or a stored arena battle.
"""
import json
import os
import pickle
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))

from core import runtime_globals  # noqa: E402,F401  (first: it settles a circular import)
from core import game_globals  # noqa: E402
from battle import lan_battle  # noqa: E402
from battle.arena import engine  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from models.game_purchases import GamePurchases  # noqa: E402
from utils import module_utils, reward_utils  # noqa: E402
from utils.arena_replay import enemy_data  # noqa: E402
from utils.module_names import current_module_key, renamed_digidex  # noqa: E402


class SaveTests(unittest.TestCase):
    def setUp(self):
        values = {
            "pet_list": [SimpleNamespace(name="Agumon", module="DMRV")], "unlocks": {"DMRV": ["egg"]},
            "battle_area": {}, "battle_round": {}, "total_victories": {}, "versus_progress": {},
            "friends": {}, "card_collection": {}, "card_cooldowns": {}, "currency": {}, "shop_access": {},
            "last_adventure_module": "DMRV", "background_module_name": "DMRV",
            "traited": ["DMRV@1", "DMC@2"], "generations": {"DMRV@1": 3},
            "gcell_fragments": ["DMRV@2"], "redeemed_codes": {"DMRV@CODE": 9, "DMVR@CODE": 10},
            "quests": [SimpleNamespace(module="DMRV")], "event": SimpleNamespace(module="DMRV"),
            "battle_effects": {"boost": {"module": "DMRV"}},
            "friend_event_pending": {"module": "DMRV", "pet": "Agumon"},
            "purchases": GamePurchases(module_names={"DMRV", "DMC"}),
            "android_offline": {"accepted_gift": {"module": "DMRV"},
                                "digidex_pending": [{"name": "Agumon", "module": "DMRV", "version": 1}]},
        }
        for name, value in values.items():
            patcher = patch.object(game_globals, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_everything_in_the_save_moves(self):
        game_globals._rename_saved_modules()
        g = game_globals
        self.assertEqual(g.pet_list[0].module, "DMVR")
        self.assertEqual(g.unlocks, {"DMVR": ["egg"]})
        self.assertEqual((g.last_adventure_module, g.background_module_name), ("DMVR", "DMVR"))
        self.assertEqual(g.traited, ["DMVR@1", "DMC@2"])
        self.assertEqual(g.generations, {"DMVR@1": 3})
        self.assertEqual(g.gcell_fragments, ["DMVR@2"])
        self.assertEqual(g.quests[0].module, "DMVR")
        self.assertEqual(g.event.module, "DMVR")
        self.assertEqual(g.battle_effects["boost"]["module"], "DMVR")
        self.assertEqual(g.friend_event_pending["module"], "DMVR")
        self.assertEqual(g.purchases.module_names, {"DMVR", "DMC"})
        self.assertEqual(g.android_offline["accepted_gift"]["module"], "DMVR")
        self.assertEqual(g.android_offline["digidex_pending"][0]["module"], "DMVR")

    def test_state_already_under_the_new_name_wins(self):
        game_globals._rename_saved_modules()
        self.assertEqual(game_globals.redeemed_codes, {"DMVR@CODE": 10})


class FilesBesideTheSaveTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name
        patcher = patch.object(game_globals, "get_save_dir", return_value=self.dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.freezer = os.path.join(self.dir, "freezer.pkl")

    def test_digidex_and_freezer_move(self):
        with open(os.path.join(self.dir, "digidex.json"), "w", encoding="utf-8") as f:
            json.dump([{"name": "Agumon", "module": "DMRV", "version": 1},
                       {"name": "Agumon", "module": "DMVR", "version": 1}], f)
        page = SimpleNamespace(background_module="DMRV", pets=[SimpleNamespace(module="DMRV"), None])
        with open(self.freezer, "wb") as f:
            pickle.dump([page], f)
        game_globals._rename_modules_in_save_files()
        with open(os.path.join(self.dir, "digidex.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), [{"name": "Agumon", "module": "DMVR", "version": 1}])
        with open(self.freezer, "rb") as f:
            moved = pickle.load(f)[0]
        self.assertEqual((moved.background_module, moved.pets[0].module), ("DMVR", "DMVR"))

    def test_a_freezer_without_old_names_is_not_touched(self):
        page = SimpleNamespace(background_module="DMC", pets=[SimpleNamespace(module="DMC")])
        with open(self.freezer, "wb") as f:
            pickle.dump([page], f)
        before = Path(self.freezer).read_bytes()
        with patch.object(game_globals.pickle, "loads") as loads:
            game_globals._rename_modules_in_save_files()
        loads.assert_not_called()
        self.assertEqual(Path(self.freezer).read_bytes(), before)


class InstalledFolderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name

    def module(self, folder, name):
        path = os.path.join(self.dir, folder)
        os.makedirs(path)
        with open(os.path.join(path, "module.json"), "w", encoding="utf-8") as f:
            f.write('{\n  "name": "%s",\n  "version": "1.0.8",\n  "note": "DMRV"\n}' % name)

    def declared(self, folder):
        with open(os.path.join(self.dir, folder, "module.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_an_installed_copy_moves_and_keeps_its_data(self):
        self.module("DMRV", "DMRV")
        self.assertEqual(module_utils._adopt_renamed_folders(self.dir), set())
        self.assertFalse(os.path.exists(os.path.join(self.dir, "DMRV")))
        self.assertEqual(self.declared("DMVR"), {"name": "DMVR", "version": "1.0.8", "note": "DMRV"})

    def test_the_old_copy_is_not_loaded_beside_the_new_one(self):
        self.module("DMRV", "DMRV")
        self.module("DMVR", "DMVR")
        self.assertEqual(module_utils._adopt_renamed_folders(self.dir), {"DMRV"})
        self.assertTrue(os.path.isdir(os.path.join(self.dir, "DMRV")))

    def test_an_old_zip_installed_in_the_new_folder_is_corrected(self):
        self.module("DMVR", "DMRV")
        module_utils._adopt_renamed_folders(self.dir)
        self.assertEqual(self.declared("DMVR")["name"], "DMVR")

    def test_another_module_in_that_folder_is_left_alone(self):
        self.module("DMRV", "My Revival")
        self.assertEqual(module_utils._adopt_renamed_folders(self.dir), set())
        self.assertEqual(self.declared("DMRV")["name"], "My Revival")


class OldNameFromOutsideTests(unittest.TestCase):
    def test_first_time_rewards_keep_their_key(self):
        with patch.object(reward_utils, "_claim") as claim:
            reward_utils.reward_new_pet("DMVR", "Agumon", 1)
            reward_utils.reward_unlock("DMVR", "egg", "Brown")
            reward_utils.reward_area_clear("DMVR", 2)
            reward_utils.reward_adventure_complete("DMVR")
            reward_utils.reward_new_pet("DMC", "Agumon", 1)
        self.assertEqual([c.args[1] for c in claim.call_args_list],
                         ["new_pet:DMRV:Agumon:1", "unlock:DMRV:egg:Brown", "area_clear:DMRV:2",
                          "adventure:DMRV", "new_pet:DMC:Agumon:1"])

    def test_an_older_peer_is_read_under_the_new_name(self):
        entry = lan_battle.clean_entry({"name": "Agumon", "module": "DMRV", "atk_main": 1,
                                        "stage": 3, "power": 10, "hp": 10})
        self.assertEqual(entry["module"], "DMVR")

    def test_a_stored_arena_battle_is_read_under_the_new_name(self):
        entry = {"name": "Agumon", "module": "DMRV", "power": 1, "attribute": "", "atk_main": 1,
                 "atk_alt": 1, "stage": 2, "hp": 1}
        self.assertEqual(enemy_data(entry)["module"], "DMVR")

    def arena_error(self, runtime_modules, sent):
        catalog = SimpleNamespace(module=lambda name: {"monsters": {}} if name in runtime_modules else None)
        with self.assertRaises(engine.ArenaError) as caught:
            engine.build_entry(catalog, {"module_name": sent, "name": "Agumon", "pet_version": 1})
        return str(caught.exception)

    def test_the_arena_finds_the_module_under_either_name(self):
        self.assertIn("is not in DMVR", self.arena_error({"DMVR"}, "DMRV"))
        self.assertIn("is not in DMRV", self.arena_error({"DMRV"}, "DMVR"))

    def test_a_saved_pet_has_its_new_name_before_its_sprites_load(self):
        seen = []
        pet = GamePet.__new__(GamePet)
        with patch.object(GamePet, "load_sprite", lambda p: seen.append(p.module)):
            pet.__setstate__({"name": "Agumon", "module": "DMRV", "state": "idle"})
        self.assertEqual(seen, ["DMVR"])

    def test_keys_and_digidex_helpers(self):
        self.assertEqual(current_module_key("DMRV@3"), "DMVR@3")
        self.assertEqual(current_module_key("DMC@3"), "DMC@3")
        self.assertEqual(renamed_digidex([{"name": "A", "module": "DMC", "version": 1}])[1], False)


if __name__ == "__main__":
    unittest.main()
