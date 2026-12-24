"""A module's minimum game version (1.1; plan-module-min-version.md).

Protects: the version rules ("1.1" is 1.1.0, "1.1.0 Beta 1" is 1.1.0, an
unreadable minimum is not met, none always is); the floor a module's content
needs (format-2 battle.json, a sprite format other than $_dmc, non_combat,
permanent items: the Module Editor's GameVersion.cs words); the loader's
default; a module made for a newer game left unloaded with a yellow slide,
its install refused with the installed copy kept, skipped by the Progress
sync and greyed in the shop as "Needs Omnipet X"; its pets held in the save
until it loads again (a pet whose module was not loaded made every save
fail, and the game start fresh); the three headers on every
Omninet request and the fake server's answers by version (a 1.0 game sees
only the versions it can run); an arena opponent from a module this player
lacks drawn with the unknown picture, its shots from the global folders.
"""
import io
import json
import os
import sys
import unittest
import zipfile
from unittest import mock

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))

from paths import temp_dir, use_src  # noqa: E402

use_src()
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.chdir(REPO_ROOT)                     # the game reads assets/ from its own folder

from core import runtime_globals, game_globals  # noqa: E402
from utils import game_version as gv  # noqa: E402
from utils import module_utils  # noqa: E402


#: A whole module.json for the loader (modules/ is gitignored: those tests skip without it).
DMC_MODULE = os.path.join(REPO_ROOT, "modules", "DMC", "module.json")


class StubModule:
    """GameModule's stand-in for load_modules: its name and version only."""
    def __init__(self, folder):
        with open(os.path.join(folder, "module.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.folder_path, self.name, self.version = folder, data["name"], data.get("version", "1.0")


def write_module(folder, module=None, battle=None, items=None, whole=False):
    """A module folder: module.json (named after the folder unless given;
    *whole*: over DMC's, for the real loader), and battle.json / item.json
    when given."""
    os.makedirs(folder, exist_ok=True)
    data = {}
    if whole:
        with open(DMC_MODULE, encoding="utf-8-sig") as f:
            data = json.load(f)
        data.pop("min_game_version", None)
    data.update({"name": os.path.basename(folder), "version": "1.0.0"})
    data.update(module or {})
    with open(os.path.join(folder, "module.json"), "w", encoding="utf-8") as f:
        json.dump(data, f)
    if battle is not None:
        with open(os.path.join(folder, "battle.json"), "w", encoding="utf-8") as f:
            json.dump(battle, f)
    if items is not None:
        with open(os.path.join(folder, "item.json"), "w", encoding="utf-8") as f:
            json.dump({"item": items}, f)
    return folder


def module_zip(module):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as zf:
        zf.writestr("module.json", json.dumps(module))
    return data.getvalue()


class VersionRules(unittest.TestCase):
    def test_reading_a_version(self):
        for text, parsed in (("1.1", (1, 1, 0)), ("1.1.0", (1, 1, 0)), ("1.1.0 Beta 1", (1, 1, 0)),
                             (" 1.0.1 ", (1, 0, 1)), ("2", (2, 0, 0)), ("1.10.3", (1, 10, 3))):
            self.assertEqual(gv.parse(text), parsed, text)
        for text in ("", "  ", None, "abc", "v1.1", "1.2.3.4", "1..1", "1.1.", "\u0661.\u0661", True):
            self.assertIsNone(gv.parse(text), repr(text))
        self.assertEqual(gv.text((1, 1, 0)), "1.1.0")

    def test_what_a_game_runs(self):
        self.assertTrue(gv.satisfies(None, "1.0.1"))
        self.assertTrue(gv.satisfies("", "1.0.1"))
        self.assertTrue(gv.satisfies("1.0", "1.0.1"))
        self.assertFalse(gv.satisfies("1.1.0", "1.0.1"))
        self.assertTrue(gv.satisfies("1.1", "1.1.0 Beta 1"), "a beta of 1.1.0 runs 1.1.0 modules")
        self.assertFalse(gv.satisfies("1.2.0", "1.1.0 Beta 1"))
        self.assertFalse(gv.satisfies("soon", "9.9.9"), "a minimum it cannot read is not met")
        self.assertEqual(gv.LEGACY_CLIENT_VERSION, "1.0.1")

    def test_this_game_is_1_1(self):
        # The dev tree is the 1.1 game: the modules carry 1.1.0 (§6).
        self.assertGreaterEqual(gv.game_version(), (1, 1, 0))
        self.assertTrue(gv.satisfies("1.1.0"))


class Floor(unittest.TestCase):
    def setUp(self):
        self.root = temp_dir("game_version_")

    def test_a_1_0_module_needs_no_newer_game(self):
        folder = write_module(os.path.join(self.root, "Old"), {"name_format": "$_dmc"},
                              battle={"enemies": []}, items=[{"id": "a", "name": "A"}])
        self.assertEqual(gv.module_floor(folder), ("", []))
        self.assertEqual(gv.declared_minimum(folder), "")

    def test_each_rule_and_its_reason(self):
        cases = (
            ({}, {"format": 2, "journeys": []}, None, "battle.json format 2 (journeys)"),
            ({"name_format": "$_chi"}, None, None, "sprite format $_chi"),
            ({"non_combat": True}, None, None, "non_combat"),
            ({}, None, [{"id": "v", "name": "Vitamin", "permanent": True}], "permanent items"),
        )
        for i, (module, battle, items, reason) in enumerate(cases):
            folder = write_module(os.path.join(self.root, f"M{i}"), module, battle, items)
            self.assertEqual(gv.module_floor(folder), ("1.1.0", [reason]), reason)

    def test_a_cards_sprite_sets(self):
        for i, name in enumerate(("Agumon_vb.zip", "Egg_vbegg.zip", "Agumon_dmc.zip")):
            folder = write_module(os.path.join(self.root, f"Card{i}"), {"name_format": "$_dmc"})
            os.makedirs(os.path.join(folder, "monsters_hidef"))
            open(os.path.join(folder, "monsters_hidef", name), "wb").close()
            self.assertEqual(gv.module_floor(folder),
                             ("1.1.0", ["Vital Bracelet sprite sets (_vb)"]) if i < 2 else ("", []))

    def test_the_reasons_are_listed_in_the_editors_order(self):
        folder = write_module(os.path.join(self.root, "Tama"),
                              {"name_format": "$_chi", "non_combat": True, "min_game_version": " 1.1.0 "},
                              battle={"format": 2, "journeys": []},
                              items=[{"id": "v", "name": "Vitamin", "permanent": True}])
        self.assertEqual(gv.module_floor(folder),
                         ("1.1.0", ["battle.json format 2 (journeys)", "sprite format $_chi",
                                    "non_combat", "permanent items"]))
        self.assertEqual(gv.declared_minimum(folder), "1.1.0")

    @unittest.skipUnless(os.path.isfile(os.path.join(REPO_ROOT, "modules", "TAMA", "module.json")),
                         "modules/ is gitignored")
    def test_the_dev_modules_declare_their_floor(self):
        modules = os.path.join(REPO_ROOT, "modules")
        for name in sorted(os.listdir(modules)):
            folder = os.path.join(modules, name)
            if not os.path.isfile(os.path.join(folder, "module.json")):
                continue
            floor, _ = gv.module_floor(folder)
            declared = gv.declared_minimum(folder)
            if floor:
                self.assertTrue(declared and gv.parse(declared) >= gv.parse(floor),
                                f"{name}: declares {declared or 'none'}, needs {floor}")
            self.assertTrue(gv.satisfies(declared), f"{name}: this game could not load it")


class LoadAndInstall(unittest.TestCase):
    def setUp(self):
        self.root = temp_dir("game_version_load_")
        self.modules = os.path.join(self.root, "modules")
        os.makedirs(self.modules)
        saved = (module_utils.get_modules_dir, runtime_globals.game_modules,
                 dict(runtime_globals.blocked_modules), list(runtime_globals.game_message.slide_queue))
        module_utils.get_modules_dir = lambda: self.modules
        module_utils._too_new_announced.clear()
        loader = mock.patch.object(module_utils, "GameModule", StubModule)
        loader.start()
        self.addCleanup(loader.stop)

        def restore():
            (module_utils.get_modules_dir, runtime_globals.game_modules,
             runtime_globals.blocked_modules, runtime_globals.game_message.slide_queue[:]) = saved
        self.addCleanup(restore)
        runtime_globals.game_message.slide_queue[:] = []

    @unittest.skipUnless(os.path.isfile(DMC_MODULE), "modules/ is gitignored")
    def test_the_loader_reads_the_field(self):
        from models.game_module import GameModule
        new = GameModule(write_module(os.path.join(self.modules, "New"), {"min_game_version": "1.1.0"},
                                      whole=True))
        old = GameModule(write_module(os.path.join(self.modules, "Old"), whole=True))
        self.assertEqual(new.min_game_version, "1.1.0")
        self.assertEqual(old.min_game_version, "")

    def test_a_module_made_for_a_newer_game_is_not_loaded(self):
        write_module(os.path.join(self.modules, "Now"), {"min_game_version": "1.1.0"})
        write_module(os.path.join(self.modules, "Later"), {"name": "LATER", "min_game_version": "9.9"})
        write_module(os.path.join(self.modules, "Odd"), {"min_game_version": "soon"})
        module_utils.load_modules()
        self.assertIn("Now", runtime_globals.game_modules)
        self.assertNotIn("LATER", runtime_globals.game_modules)
        self.assertNotIn("Odd", runtime_globals.game_modules)
        self.assertEqual(runtime_globals.blocked_modules, {"Later": "9.9", "Odd": "soon"})
        slides = list(runtime_globals.game_message.slide_queue)
        self.assertIn(("LATER needs Omnipet 9.9.0: update the game", (255, 255, 0)), slides)
        self.assertIn(("Odd needs a newer Omnipet: update the game", (255, 255, 0)), slides)
        self.assertFalse(any(text.startswith("Error loading") for text, _ in slides),
                         "not the red load error: nothing is broken")
        # A reload (after a sync) does not say it again
        module_utils.load_modules()
        self.assertEqual(len(runtime_globals.game_message.slide_queue), len(slides))

    def test_it_loads_once_the_game_is_new_enough(self):
        write_module(os.path.join(self.modules, "Later"), {"min_game_version": "1.2.0"})
        with mock.patch.object(gv, "VERSION", "1.2.0"):
            module_utils.load_modules()
        self.assertIn("Later", runtime_globals.game_modules)
        self.assertEqual(runtime_globals.blocked_modules, {})

    def test_the_install_of_a_module_for_a_newer_game_keeps_the_installed_one(self):
        target = write_module(os.path.join(self.modules, "Mod"), {"version": "1.0.0"})
        refused = module_utils.install_zip_into(
            target, module_zip({"name": "Mod", "version": "1.1.0", "min_game_version": "9.9.0"}), "Mod")
        self.assertFalse(refused)
        self.assertEqual(module_utils.last_install_refusal, "Needs Omnipet 9.9.0")
        with open(os.path.join(target, "module.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["version"], "1.0.0", "the installed copy was replaced")
        self.assertFalse(os.path.exists(target + ".installing"))
        ok = module_utils.install_zip_into(
            target, module_zip({"name": "Mod", "version": "1.1.0", "min_game_version": "1.1.0"}), "Mod")
        self.assertTrue(ok)
        self.assertEqual(module_utils.last_install_refusal, "")


class SyncAndShop(unittest.TestCase):
    def setUp(self):
        from models.game_purchases import GamePurchases
        self.purchases = GamePurchases()
        for mid, name in (("id-new", "NEW"), ("id-ok", "OK")):
            self.purchases.add_module(mid, name)
        patches = (mock.patch.object(game_globals, "purchases", self.purchases),
                   mock.patch.object(game_globals, "is_progress_mode", return_value=True),
                   mock.patch.object(game_globals, "save"),
                   mock.patch.object(runtime_globals, "game_modules", {}))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_the_sync_never_downloads_a_module_this_game_cannot_run(self):
        from services.omninet_service import omninet_service
        listing = [
            {"id": "id-new", "name": "NEW", "version": "2.0.0", "min_game_version": "9.9.0",
             "compatible": False, "latest_version": "2.0.0", "latest_min_game_version": "9.9.0"},
            {"id": "id-ok", "name": "OK", "version": "1.0.1", "min_game_version": "1.1.0",
             "compatible": True, "latest_version": "1.0.1", "latest_min_game_version": "1.1.0"},
        ]
        with mock.patch.object(omninet_service, "is_logged_in", return_value=True), \
                mock.patch.object(omninet_service, "get_shop_modules", return_value=(True, listing)), \
                mock.patch.object(omninet_service, "download_module_zip",
                                  return_value=(False, "offline")) as download:
            module_utils.sync_owned_modules(download_missing=True)
        self.assertEqual([c.args[0] for c in download.call_args_list], ["id-ok"])
        self.assertTrue(self.purchases.owns_module("id-new"), "still the account's")

    def _good(self, data, installed_version=None):
        from scenes.shop_views.stock import Good, ModuleShelf
        shelf = ModuleShelf(stock=None)
        good = Good(shelf, data["id"], data["name"], 0, version=data["version"])
        good.data = data
        if installed_version is not None:
            runtime_globals.game_modules[data["name"]] = mock.Mock(version=installed_version)
        return shelf, good

    def test_the_shop_greys_a_module_for_a_newer_game(self):
        shelf, good = self._good({"id": "id-x", "name": "X", "version": "2.0.0", "compatible": False,
                                  "min_game_version": "1.2.0", "latest_version": "2.0.0",
                                  "latest_min_game_version": "1.2.0"})
        good.state = shelf._state(good)
        self.assertEqual(good.state, "closed")
        self.assertEqual(good.why, "Needs Omnipet 1.2.0")
        self.assertEqual(shelf.label(good), ("CLOSED", False))

    def test_an_owned_module_says_when_its_next_version_needs_a_newer_game(self):
        shelf, good = self._good({"id": "id-ok", "name": "OK", "version": "1.0.1", "compatible": True,
                                  "min_game_version": "1.1.0", "latest_version": "1.0.2",
                                  "latest_min_game_version": "1.2.0"}, installed_version="1.0.1")
        self.assertEqual(shelf._state(good), "owned")
        self.assertEqual(good.why, "1.0.2: Needs Omnipet 1.2.0")

    def test_an_old_server_answer_reads_as_before(self):
        shelf, good = self._good({"id": "id-ok", "name": "OK", "version": "1.0.1"}, installed_version="1.0.0")
        self.assertEqual(shelf._state(good), "update")
        self.assertEqual(good.why, "")


class Omninet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fake_omninet import FakeOmninet, isolate_client, isolate_saves
        cls.save_root = temp_dir("game_version_online_")
        cls.fake = FakeOmninet().start()
        cls._saves = isolate_saves(cls.save_root)
        cls._saves.__enter__()
        cls._client = isolate_client(cls.save_root, cls.fake, timeout=2.0)
        cls.svc = cls._client.__enter__()
        cls.old = cls.fake.add_module("OLD", b"old-1.0.4", version="1.0.4")
        cls.both = cls.fake.add_module("BOTH", b"dmc-1.0.4", version="1.0.4")
        cls.fake.add_module_version(cls.both, "1.0.5", b"dmc-1.0.5", min_game_version="1.1.0")
        cls.new = cls.fake.add_module("NEW", b"tama-1.0.0", version="1.0.0", min_game_version="1.1.0")
        cls.later = cls.fake.add_module("LATER", b"later", version="1.0.0", min_game_version="9.9.0")

    @classmethod
    def tearDownClass(cls):
        cls._client.__exit__(None, None, None)
        cls._saves.__exit__(None, None, None)
        cls.fake.stop()

    def test_every_request_says_which_game_asks(self):
        self.fake.requests.clear()
        ok, _ = self.svc.get_shop_modules()
        self.assertTrue(ok)
        headers = self.fake.requests[-1][3]
        self.assertEqual(headers.get("X-Omnipet-Version"), gv.VERSION)
        self.assertTrue(headers.get("User-Agent", "").startswith(f"Omnipet/{gv.text(gv.game_version())} ("))
        self.assertTrue(headers.get("X-Omnipet-Platform"))

    def test_this_game_gets_the_newest_version_it_can_run(self):
        ok, listing = self.svc.get_shop_modules()
        by_name = {m["name"]: m for m in listing}
        self.assertEqual(by_name["OLD"]["version"], "1.0.4")
        self.assertEqual(by_name["BOTH"]["version"], "1.0.5")
        self.assertEqual(by_name["NEW"]["version"], "1.0.0")
        self.assertFalse(by_name["LATER"]["compatible"])
        ok, data = self.svc.download_module_zip(self.both["id"])
        self.assertEqual(data, b"dmc-1.0.5")
        ok, data = self.svc.download_module_zip(self.later["id"])
        self.assertFalse(ok, "no download of a version this game cannot run")

    def test_a_1_0_game_sees_what_it_saw_before(self):
        import requests
        listing = requests.get(self.fake.url + "/api/v1/shop/modules", timeout=5).json()["modules"]
        by_name = {m["name"]: m for m in listing}
        self.assertEqual(sorted(by_name), ["BOTH", "OLD"], "1.1-only modules are not listed")
        self.assertEqual(by_name["BOTH"]["version"], "1.0.4")
        self.assertNotIn("compatible", by_name["BOTH"], "the 1.0 answer is unchanged")
        got = requests.get(f"{self.fake.url}/api/v1/modules/{self.both['id']}/download", timeout=5)
        self.assertEqual(got.content, b"dmc-1.0.4")
        got = requests.get(f"{self.fake.url}/api/v1/modules/{self.new['id']}/download", timeout=5)
        self.assertEqual(got.status_code, 404)
        # The version as a parameter, as Omninet also takes it
        listing = requests.get(self.fake.url + "/api/v1/shop/modules?game_version=1.1.0", timeout=5).json()["modules"]
        self.assertIn("NEW", {m["name"] for m in listing})


@unittest.skipUnless(all(os.path.isfile(os.path.join(REPO_ROOT, "modules", m, "module.json"))
                         for m in ("DMC", "PENC")), "modules/ is gitignored")
class PetsOfAModuleNotLoaded(unittest.TestCase):
    """A save with a pet whose module is not loaded used to fail whole (its
    unpickling asked for the module), and with every save failing the game
    started fresh. The pet now waits in the save and comes back."""

    @classmethod
    def setUpClass(cls):
        import pygame
        from fake_omninet import isolate_saves
        from models.game_module import GameModule
        pygame.display.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((1, 1))
        cls.mods = {m: GameModule(os.path.join(REPO_ROOT, "modules", m)) for m in ("DMC", "PENC")}
        cls._saves = isolate_saves(temp_dir("held_pets_"))
        cls.gg = cls._saves.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._saves.__exit__(None, None, None)

    def setUp(self):
        saved = (runtime_globals.game_modules, list(self.gg.pet_list), list(self.gg.held_pets))

        def restore():
            runtime_globals.game_modules, self.gg.pet_list, self.gg.held_pets = saved
        self.addCleanup(restore)
        runtime_globals.game_modules = dict(self.mods)

    def child(self, module):
        from models.game_pet import GamePet
        record = next(m for m in self.mods[module].get_monsters_by_stage(3) if m.get("version") == 1)
        return GamePet(dict(record, module=module))

    def test_it_waits_in_the_save_and_comes_back(self):
        gg = self.gg
        gg.pet_list = [self.child("DMC"), self.child("PENC")]
        gg.held_pets = []
        gg.save()
        runtime_globals.game_modules = {"DMC": self.mods["DMC"]}       # PENC refused
        gg.load()
        self.assertEqual([p.module for p in gg.pet_list], ["DMC"], "the save loaded, without it")
        self.assertEqual([p.module for p in gg.held_pets], ["PENC"])
        gg.save()                                                       # and kept
        runtime_globals.game_modules = dict(self.mods)
        gg.load()
        self.assertEqual(sorted(p.module for p in gg.pet_list), ["DMC", "PENC"])
        self.assertEqual(gg.held_pets, [])
        self.assertTrue(all(runtime_globals.pet_sprites.get(p) for p in gg.pet_list))


    def test_a_frozen_one_waits_in_its_box(self):
        """The freezer: read, saved and read again without the module, it is
        the same Digimon once the module is back."""
        from utils import freezer_utils
        kept = self.child("PENC")
        kept.state = "dead"                       # the grave is shown as it is read
        boxes = freezer_utils.load_freezer()
        boxes[0].pets = [self.child("PENC"), None, self.child("DMC"), kept]
        freezer_utils.save_freezer(boxes)
        self.addCleanup(lambda: os.path.exists(freezer_utils._path()) and os.remove(freezer_utils._path()))
        runtime_globals.game_modules = {"DMC": self.mods["DMC"]}
        boxes = freezer_utils.load_freezer()
        self.assertEqual([p and p.module for p in boxes[0].pets], ["PENC", None, "DMC", "PENC"])
        freezer_utils.save_freezer(boxes)
        self.assertEqual(self.gg.freezer_deposit_pets([self.child("DMC")]), 1)       # an arena team's
        runtime_globals.game_modules = dict(self.mods)
        back = freezer_utils.load_freezer()[0].pets
        self.assertEqual([p.module for p in back], ["PENC", "DMC", "DMC", "PENC"])
        self.assertTrue(runtime_globals.pet_sprites.get(back[0]))

    def test_a_freezer_that_cannot_be_read_is_kept(self):
        from utils import freezer_utils
        path = freezer_utils._path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"not a freezer")
        self.assertEqual(self.gg.freezer_deposit_pets([self.child("DMC")]), 0, "nothing is saved over it")
        self.assertFalse(any(p for box in freezer_utils.load_freezer() for p in box.pets))
        with open(path + ".unreadable1", "rb") as f:
            self.assertEqual(f.read(), b"not a freezer")
        for name in (path, path + ".unreadable1"):
            os.remove(name)


class ArenaOpponentFromAMissingModule(unittest.TestCase):
    def setUp(self):
        import pygame
        pygame.display.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((1, 1))
        patcher = mock.patch.object(runtime_globals, "game_modules", {})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_its_shots_come_from_the_global_folders(self):
        from utils.pygame_utils import module_attack_sprites, module_crit_attack_sprites
        self.assertFalse(module_attack_sprites("NOT_INSTALLED"))
        self.assertFalse(module_crit_attack_sprites("NOT_INSTALLED"))

    def test_it_is_drawn_with_the_unknown_picture(self):
        from models.game_enemy import GameEnemy
        enemy = GameEnemy(name="Nobodymon Not A Real One", power=1, attribute="", area=0, round=0, version=1,
                          atk_main=1, atk_alt=1, atk_alt_2=0, handicap=0, id=0, stage=3, hp=4,
                          unlock="", prize="")
        enemy.load_sprite("NOT_INSTALLED")
        self.assertTrue(enemy.frames and all(f is not None for f in enemy.frames))
        self.assertEqual(enemy.frames[0].get_size(), (runtime_globals.PET_WIDTH, runtime_globals.PET_HEIGHT))


if __name__ == "__main__":
    unittest.main()
