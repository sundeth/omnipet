"""Non-combat modules (D15, owner 2026-12-17): module.json `non_combat`
marks a module whose pets are not fighters (the DinoKun; later the
Tamagotchis). They battle only when the player turns on Settings, Gameplay,
All Pets Fight (`configuration.non_combat_battles`); a Baby I never
fights either way. GamePet and the Android copy share the rule
(utils.care_rules.sits_out).
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

from core import game_globals  # noqa: E402
from models.game_configuration import GameConfiguration  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from services.android_pet_rules import AndroidPetRules  # noqa: E402
from utils import care_rules  # noqa: E402


def _fields(pet, stage=3):
    pet.module = "DINOKUN"
    pet.name = "Piyokun"
    pet.state = "idle"
    pet.hunger = pet.dp = 4
    pet.sick = pet.injury = 0
    pet.stage = stage
    pet.power = 30
    pet.atk_main = 1
    return pet


def _module(non_combat=True):
    return SimpleNamespace(non_combat=non_combat, battle_cost_type="DP", battle_cost_amount=1,
                           care_can_battle_while_sick=True, care_block_actions_when_sleeping=False)


class Rule(unittest.TestCase):
    def test_who_sits_out(self):
        self.assertTrue(care_rules.sits_out(_module(), False))
        self.assertFalse(care_rules.sits_out(_module(), True))
        self.assertFalse(care_rules.sits_out(_module(non_combat=False), False))
        self.assertFalse(care_rules.sits_out(SimpleNamespace(), False))


class GamePets(unittest.TestCase):
    def reason(self, module, allowed, stage=3):
        config = SimpleNamespace(non_combat_battles=allowed)
        with patch("models.game_pet.get_module", return_value=module), \
                patch.object(game_globals, "configuration", config):
            return _fields(GamePet.__new__(GamePet), stage).battle_block_reason()

    def test_the_setting_lets_them_fight(self):
        self.assertEqual(self.reason(_module(), False), "non-combat")
        self.assertIsNone(self.reason(_module(), True))
        self.assertIsNone(self.reason(_module(non_combat=False), False))

    def test_a_baby_i_never_fights(self):
        self.assertEqual(self.reason(_module(), True, stage=1), "stage=1")

    def test_a_baby_ii_fights(self):
        # Owner, 2026-12-18: "only stage 1 dont fight (but can train)"
        self.assertIsNone(self.reason(_module(), True, stage=2))

    def test_a_baby_i_still_trains(self):
        pet = _fields(GamePet.__new__(GamePet), stage=1)
        pet._is_blocked_by_sleep = lambda: False
        with patch("models.game_pet.get_module", return_value=_module()):
            self.assertTrue(pet.can_train())

    @unittest.skipUnless(os.path.exists(os.path.join(REPO_ROOT, "modules", "DINOKUN", "monster.json")),
                         "no DINOKUN module")
    def test_the_dinokun_big_blob_can_fight(self):
        import json
        with open(os.path.join(REPO_ROOT, "modules", "DINOKUN", "monster.json"), encoding="utf-8") as fh:
            forms = json.load(fh)["monster"]
        for form in forms:
            if form["stage"] >= 2:
                self.assertGreater(form["power"], 0, form["name"])
                self.assertGreater(form["energy"], 0, form["name"])
                self.assertGreater(form["atk_main"], 0, form["name"])
            elif form["stage"] == 1:
                self.assertGreater(form["atk_main"], 0, "Babykun trains")


class AndroidCopy(unittest.TestCase):
    def reason(self, allowed):
        pet = _fields(AndroidPetRules.__new__(AndroidPetRules))
        pet.world = SimpleNamespace(get_module=lambda name: _module(), non_combat_battles=allowed)
        pet._is_blocked_by_sleep = lambda: False
        return pet.battle_block_reason()

    def test_it_reads_the_setting_from_its_world(self):
        self.assertEqual(self.reason(False), "non-combat")
        self.assertIsNone(self.reason(True))

    def test_the_snapshot_carries_the_setting(self):
        with open(os.path.join(SRC, "services", "android_progress.py"), encoding="utf-8") as f:
            self.assertIn("non_combat_battles=bool(", f.read())
        with open(os.path.join(SRC, "services", "android_offline.py"), encoding="utf-8") as f:
            self.assertIn("self.non_combat_battles = bool(snapshot.get('non_combat_battles', False))", f.read())


class Settings(unittest.TestCase):
    def test_it_is_saved_off_by_default(self):
        cfg = GameConfiguration()
        self.assertFalse(cfg.non_combat_battles)
        self.assertIn("non_combat_battles", cfg.to_dict())
        cfg.from_dict({"non_combat_battles": True})
        self.assertTrue(cfg.non_combat_battles)

    def test_the_loader_reads_the_flag(self):
        with open(os.path.join(SRC, "models", "game_module.py"), encoding="utf-8") as f:
            self.assertIn('self.non_combat = bool(data.get("non_combat", False))', f.read())


if __name__ == "__main__":
    unittest.main()
