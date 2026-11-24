# -*- coding: utf-8 -*-
"""The Digimon Twin has no Adventure of its own: the device expects battles
between Twins. A Twin pet fights in other modules' Adventures instead (owner,
2026-11-21), under that module's rules and paying its own device's cost.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402


@unittest.skipUnless(os.path.isdir(os.path.join(bf.MODULES, "TWIN")), "modules folder not present")
class TwinInAnotherAdventure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def fight(self, win):
        from battle.battle_encounter import BattleEncounter
        from harness import quiet
        from utils.module_utils import get_module
        env = self.env
        journey = get_module("DMC").adventure_journeys()[0]
        area = journey.areas[0]
        bf.fresh(env, seed=7)
        pet = bf.ensure_battle_record(bf.battle_pet("TWIN"))
        pet.hunger, pet.strength = 4, 4
        bf.set_party(env, [pet])
        logs = len(env.logs)
        with quiet():
            encounter = BattleEncounter("DMC", area.area, area.rounds[0].round, 1, journey=journey.id)
        result = bf.run_round(env, encounter, draw_every=5, win=win)
        return pet, encounter, result, bf.battle_errors(env, logs)

    def test_it_has_none_of_its_own(self):
        from utils.module_utils import get_module
        module = get_module("TWIN")
        self.assertFalse(module.adventure_mode)
        self.assertEqual(module.available_adventure_journeys(), [])

    def test_a_win_in_another_modules_adventure(self):
        pet, encounter, result, errors = self.fight(True)
        self.assertEqual(result["victory"], "Victory", result["phases"])
        self.assertEqual(errors, [])
        self.assertEqual(encounter.module.name, "DMC", "fought on that module's rules")
        self.assertEqual((pet.battles, pet.win), (1, 1))
        self.assertEqual(pet.hunger, 3, "a battle costs a Twin 1 Hunger")

    def test_a_loss_too(self):
        pet, _encounter, result, errors = self.fight(False)
        self.assertEqual(result["victory"], "Defeat", result["phases"])
        self.assertEqual(errors, [])
        self.assertEqual((pet.battles, pet.win), (1, 0))

    def test_a_burpmon_or_an_injured_twin_stays_out(self):
        from utils import ailments
        bf.fresh(self.env, seed=1)
        pet = bf.ensure_battle_record(bf.battle_pet("TWIN"))
        pet.hunger = 4
        self.assertIsNone(pet.battle_block_reason())
        pet.burpmon_active = True
        self.assertEqual(pet.battle_block_reason(), "burpmon")
        pet.burpmon_active = False
        ailments.onset(pet, "injury")
        self.assertTrue(pet.battle_block_reason().startswith("injury"))


if __name__ == "__main__":
    unittest.main()
