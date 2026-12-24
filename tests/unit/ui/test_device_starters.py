"""A device with no egg gives its first Digimon at once (2026-12-22).

The owner: the Mini Xros Wars "is supposed to NOT have eggs, it should go
straight to the first digimon". A device's devices.json `eggs` may name a
hatched form; the egg screen offers it (utils.egg_rules.starting_forms) and
choosing it makes that form, with no hatch. The module audit reads the same
(tests/release/module_audit.py `starts`).
"""
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT / 'src', ROOT, ROOT / 'tests' / 'unit' / 'android'):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
from core import runtime_globals  # noqa: E402
from utils.egg_rules import EggRules, is_egg, starting_forms  # noqa: E402
from android_parity import QUIET, load_module  # noqa: E402

XWM = ROOT / 'modules' / 'XWM'


def fake(records, devices):
    """A module with *records* (its monster.json) and *devices*."""
    def by_stage(stage, special_list=None):
        return [dict(r, module="FAKE") for r in records if r["stage"] == stage]
    return SimpleNamespace(name="FAKE", devices=devices, get_monsters_by_stage=by_stage,
                           get_all_monsters=lambda: [dict(r) for r in records])


def record(name, stage, version=1, **extra):
    return dict(name=name, stage=stage, version=version, special=False, special_key="", **extra)


class StartingForms(unittest.TestCase):
    def test_a_device_naming_a_hatched_form_offers_it(self):
        mod = fake([record("Starter", 1), record("Form", 4)],
                   [{"device_version": 1, "eggs": [{"name": "Starter", "version": 1}]}])
        forms = starting_forms(mod)
        self.assertEqual([(f["name"], f["stage"], f["module"]) for f in forms], [("Starter", 1, "FAKE")])
        self.assertFalse(is_egg(forms[0]))

    def test_eggs_come_first_and_are_not_repeated(self):
        mod = fake([record("Egg", 0), record("Starter", 1, version=2)],
                   [{"eggs": [{"name": "Egg", "version": 1}]},
                    {"eggs": [{"name": "Starter", "version": "2"}]}])
        self.assertEqual([f["name"] for f in starting_forms(mod)], ["Egg", "Starter"])
        self.assertTrue(is_egg(starting_forms(mod)[0]))

    def test_a_module_of_eggs_is_unchanged(self):
        mod = fake([record("Egg", 0), record("Child", 3)], [{"eggs": [{"name": "Egg", "version": 1}]}])
        self.assertEqual([f["name"] for f in starting_forms(mod)], ["Egg"])

    def test_the_egg_screen_offers_the_starter(self):
        mod = fake([record("Starter", 1)], [{"eggs": [{"name": "Starter", "version": 1}]}])
        rules = EggRules.__new__(EggRules)
        self.assertEqual([e["name"] for e in rules._get_available_eggs(mod)], ["Starter"])
        self.assertEqual([e["name"] for e in rules._get_device_eggs(mod, mod.devices[0])], ["Starter"])


@unittest.skipUnless((XWM / 'devices.json').is_file(), "modules/XWM not installed")
class MiniXrosWars(unittest.TestCase):
    def setUp(self):
        self.mod = load_module("XWM")
        if self.mod is None:
            self.skipTest("modules/XWM does not load")

    def test_no_eggs_each_device_gives_its_starter(self):
        monsters = json.loads((XWM / 'monster.json').read_text(encoding='utf-8'))["monster"]
        self.assertFalse([m["name"] for m in monsters if m["stage"] == 0])
        forms = {(f["version"], f["name"]) for f in starting_forms(self.mod)}
        self.assertEqual(forms, {(1, "Shoutmon"), (2, "Greymon (2010 Anime Version)"), (3, "SkullKnightmon")})
        self.assertTrue(all(f["stage"] >= 1 for f in starting_forms(self.mod)))

    def test_the_pet_starts_as_the_starter(self):
        from models.game_pet import GamePet
        starter = next(f for f in starting_forms(self.mod) if f["version"] == 1)
        modules = dict(runtime_globals.game_modules or {}, XWM=self.mod)
        with patch.object(runtime_globals, 'game_modules', modules), \
                patch.object(runtime_globals, 'game_console', QUIET):
            pet = GamePet(dict(starter, device_version=1))
        self.assertEqual((pet.name, pet.stage, pet.version), ("Shoutmon", starter["stage"], 1))
        self.assertNotEqual(pet.state, "hatch")


@unittest.skipUnless((XWM / 'devices.json').is_file(), "modules/XWM not installed")
class TheAudit(unittest.TestCase):
    def test_no_egg_or_reach_errors(self):
        sys.path.insert(0, str(ROOT / 'tests' / 'release'))
        import module_audit
        findings = module_audit.audit("XWM")
        bad = [f for f in findings if f["check"] in ("MOD-00", "MOD-03", "MOD-12", "MOD-13", "MOD-14")
               and f["severity"] == "error"]
        self.assertEqual(bad, [])


if __name__ == '__main__':
    unittest.main()
