# -*- coding: utf-8 -*-
"""The iD Plates that start a battle (owner, 2026-10-21: "you can implement
cards with encounters as effect"; utilities/IC/plate_encounters_20261021.py).

Six Plate Charge results of the 10X and 20X are a battle whose prize comes
only with the win: the card's Encounter effect names an area of the special
journey (areas 2-7 since the journeys, 2026-10-27; card_utils.
apply_card_effects), the pet's device picks the opponent
(GameModule.get_enemies), and the won battle pays the round's prize
(battle_encounter). The Burst's (File Island's table) came with 1.1. The 20X's Asuramon and
HippoGryphonmon fight at an assumed power since 2026-10-24 (owner: valid
values for launch; utilities/IC/ic_launch_values_20261024.py).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ic_fixtures import ICCase  # noqa: E402

#: The special journey holding the Plates' battles, and the area of the
#: first (the tickets' is area 1).
JOURNEY, FIRST_AREA = "special", 2

#: (pattern, side, round, 10X opponent, 20X opponent, prize)
BATTLES = (
    ("10101", "L", 1, "MetalGreymon (Vaccine)", "WarGrowlmon", "Aura"),
    ("10111", "L/R", 2, "Gallantmon", "LoaderLeomon", "Aura"),
    ("11110", "R", 3, "Angewomon", "Megadramon", "Metal Armor"),
    ("11111", "L", 4, "LadyDevimon", "Asuramon", "Reliability Max"),
    ("11111", "R", 5, "WereGarurumon", "HippoGryphonmon", "Reliability Max"),
    ("11111", "L/R", 6, "Kuwagamon", "Puppetmon", "Reliability Max"),
)

#: (pattern, side, area, the Burst's opponent, prize): BP-Max needs its own areas
BURST = (
    ("10101", "L", 8, "MegaSeadramon", "BP-MAX"),
    ("10111", "L/R", 9, "Orochimon", "BP-MAX"),
    ("11110", "R", 4, "ShogunGekomon", "Metal Armor"),
    ("11111", "L", 5, "Digitamamon", "Reliability Max"),
    ("11111", "R", 6, "Myotismon", "Reliability Max"),
    ("11111", "L/R", 7, "Monzaemon", "Reliability Max"),
)


class PlateBattles(ICCase):
    def setUp(self):
        super().setUp()
        from utils import card_utils
        self.cards = card_utils
        card_utils.clear_card_caches()

    def effects(self, pattern, side):
        groups = [g for g in self.cards.get_module_cards("IC")["effects"]
                  if g.get("tool") == "Plate Charge" and g.get("value") == pattern and g.get("lr") == side]
        self.assertEqual(len(groups), 1, (pattern, side))
        return groups[0]["effects"]

    def test_each_plate_starts_its_battle_for_both_lines(self):
        for pattern, side, round_, ten, twenty, _prize in BATTLES:
            for version, opponent in ((1, ten), (2, twenty)):
                with self.subTest(pattern=pattern, side=side, version=version):
                    pet = self.pet(stage=3, version=version)
                    outcome = self.cards.apply_card_effects("IC", self.effects(pattern, side), pet)
                    self.assertEqual(outcome["encounter"],
                                     ("IC", FIRST_AREA + round_ - 1, 1, JOURNEY) if opponent else None)
                    self.assertEqual(outcome["rewards"], [], "nothing before the battle")

    def test_the_version_picks_the_opponent_and_the_win_pays_the_prize(self):
        for _pattern, _side, round_, ten, twenty, prize in BATTLES:
            for version, name in ((1, ten), (2, twenty)):
                if name is None:
                    continue
                with self.subTest(round=round_, version=version):
                    area = FIRST_AREA + round_ - 1
                    enemy, = self.ic.get_enemies(area, 1, [version], special_encounter=True, journey=JOURNEY)
                    prizes = self.ic.journey(JOURNEY).round_at(area, 1).prizes
                    self.assertEqual(enemy.name, name)
                    self.assertEqual([(p.type, p.name, p.chance) for p in prizes], [("item", prize, 100)])
                    self.assertIn(prize, {item.name for item in self.ic.items})

    def test_the_burst_has_its_own_opponents(self):
        for pattern, side, area, name, prize in BURST:
            with self.subTest(pattern=pattern, side=side):
                pet = self.pet(stage=3, version=3)
                outcome = self.cards.apply_card_effects("IC", self.effects(pattern, side), pet)
                self.assertEqual(outcome["encounter"], ("IC", area, 1, JOURNEY))
                enemy, = self.ic.get_enemies(area, 1, [3], special_encounter=True, journey=JOURNEY)
                self.assertEqual(enemy.name, name)
                self.assertEqual([p.name for p in self.ic.journey(JOURNEY).round_at(area, 1).prizes], [prize])


if __name__ == "__main__":
    unittest.main()
