# -*- coding: utf-8 -*-
"""R-Shinka and Level Reverse draw a random form no item is needed for.

Owner, 2026-11-06: R-Shinka "evolves to a random digimon that doesnt need an
item, level reverse is the same it goes to a random previous one but not the
special evos like agumon expert". Level Reverse used to return to the form
the pet came from; the Master Book already said a random form of the stage
before. Both draw from `item_effects.ordinary_forms`: the version's forms of
the stage that an ordinary route reaches (no item's form, no Coliseum-only).
"""
import os
import random
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ic_fixtures import ICCase  # noqa: E402

#: Forms only an item reaches.
ITEM_FORMS = {"Agumon Expert", "Chaosmon", "Darkdramon", "MarineAngemon", "TonosamaMamemon",
              "Ouryumon", "BanchoLeomon", "PlatinumNumemon"}


class RandomForms(ICCase):
    def forms(self, version, stage):
        from utils import item_effects
        return {name for name, _v in item_effects.ordinary_forms(self.ic, version, stage)}

    def test_the_20x_children_are_the_five_without_agumon_expert(self):
        self.assertEqual(self.forms(2, 3), {"Falcomon", "Elecmon", "Kamemon", "Kudamon", "Goblimon"})

    def test_no_item_form_and_no_coliseum_only_form(self):
        for version in (1, 2):
            for stage in range(1, 7):
                with self.subTest(version=version, stage=stage):
                    forms = self.forms(version, stage)
                    self.assertFalse(forms & ITEM_FORMS)
                    for name in forms:
                        record = self.ic.get_monster(name, version)
                        self.assertNotEqual(record.get("availability"), "Unobtainable", name)

    def test_r_shinka_draws_the_next_stages_forms(self):
        from utils import item_effects
        pet = self.pet(name="Falcomon", version=2, party=False)
        targets = {name for name, _v in item_effects.random_evolution_targets(pet)}
        self.assertEqual(targets, self.forms(2, 4))
        self.assertEqual(targets, {"Peckmon", "Starmon", "Gawappamon", "Reppamon", "Bakemon"})

    def test_level_reverse_goes_to_a_random_form_of_the_stage_before(self):
        seen = set()
        for seed in range(40):
            pet = self.pet(name="Peckmon", version=2, party=False)
            pet.evolution_history = ["iC 20X", "Puwamon", "Pinamon", "Falcomon"]
            random.seed(seed)
            self.assertTrue(pet.devolve())
            self.assertEqual(pet.stage, 3)
            self.assertEqual(pet.evolution_history, ["iC 20X", "Puwamon", "Pinamon"])
            seen.add(pet.name)
        self.assertEqual(seen, self.forms(2, 3), "every ordinary Child, never Agumon Expert")

    def test_level_reverse_from_an_item_form(self):
        pet = self.pet(name="Chaosmon", version=2, party=False)
        pet.evolution_history = ["iC 20X", "Puwamon", "Pinamon", "Falcomon", "Peckmon", "Crowmon"]
        with patch("random.choice", side_effect=lambda seq: seq[0]):
            self.assertTrue(pet.devolve())
        self.assertIn(pet.name, self.forms(2, 5))

    def test_a_pet_with_no_earlier_form_is_left_alone(self):
        pet = self.pet(name="Puwamon", version=2, party=False)
        pet.evolution_history = ["iC 20X"]
        self.assertFalse(pet.devolve())
        self.assertEqual(pet.name, "Puwamon")


if __name__ == "__main__":
    unittest.main()
