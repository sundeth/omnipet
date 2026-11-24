"""utils.evolution_text: an evolution route in the player's words (the
Library's evolution tree, A on a Digimon)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

from utils import evolution_text as text  # noqa: E402


class Module:
    unlocks = [{"name": "area_7_ver_1", "label": "New Koromon evolutions"}]


class EvolutionTextTest(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(text.span([0, 3]), "0-3")
        self.assertEqual(text.span([16, 999999]), "16+")
        self.assertEqual(text.span([5, 5]), "5")
        self.assertEqual(text.span([80, 100], "%"), "80-100%")
        self.assertEqual(text.minutes_text(45), "45m")
        self.assertEqual(text.minutes_text(1440), "24h")
        self.assertEqual(text.minutes_text(14400), "10d")
        self.assertEqual(text.minutes_span([14400, 999999]), "10d+")

    def test_a_timer_route_writes_its_time_and_only_what_it_asks(self):
        source = {"name": "Agumon", "time": 1440}
        evo = {"to": "Greymon", "training": [32, 999999], "mistakes": [0, 3], "cutscene": "x"}
        self.assertEqual(text.route_kind(evo), "")
        self.assertEqual(text.route_lines(evo, source),
                         [("Time", "24h"), ("Care Mistakes", "0-3"), ("Training", "32+")])

    def test_jogress_item_death_and_defeat_routes(self):
        pair = {"to": "X", "jogress": "Dual", "jogress_attribute": "Vi", "jogress_stage": 4}
        self.assertEqual(text.route_kind(pair), "JOGRESS")
        self.assertEqual(text.route_lines(pair, {"time": 60}), [("With", "Virus Adult"), ("Both evolve", "")])
        named = {"to": "X", "jogress": "Single", "jogress_name": "Stingmon", "jogress_version": 2}
        self.assertEqual(text.route_lines(named), [("With", "Stingmon Ver.2")])
        self.assertEqual(text.route_lines(named, name_of=lambda n: "????"), [("With", "???? Ver.2")])
        item = {"to": "X", "item": "Bomb", "item_amount": 5}
        self.assertEqual((text.route_kind(item), text.route_lines(item)), ("ITEM", [("Item", "Bomb x5")]))
        death = {"to": "X", "at_death": 100}
        self.assertEqual((text.route_kind(death), text.route_lines(death)), ("ON DEATH", [("When it dies", "100%")]))
        defeat = {"to": "X", "defeat_tag": "Pickmon", "confirm": True}
        self.assertEqual(text.route_kind(defeat), "AT ONCE")
        self.assertEqual(text.route_lines(defeat, {"time": 60}),
                         [("Defeat Pickmon", "1+"), ("You are asked first", "")])

    def test_the_rest(self):
        evo = {"to": "X", "area": 7, "unlock": "area_7_ver_1", "chance": 50, "time_range": ["18:00", "06:00"],
               "digisoul_dna": ["Dragon", "Bird"], "stage-6": [1, 999999], "special_encounter": False}
        self.assertEqual(text.route_lines(evo, None, Module()),
                         [("Ultimate beaten", "1+"), ("DigiSoul given most", "Dragon, Bird"),
                          ("Special battle", "not won"), ("Area cleared", "7"), ("Hour", "18:00-06:00"),
                          ("Unlock", "New Koromon evolutions"), ("Chance", "50%")])
        self.assertEqual(text.route_lines({"to": "X", "chance": -1}), [])

    def test_routes_into_keeps_the_routes_order_and_migrates_old_shapes(self):
        monsters = [{"name": "A", "evolve": [{"to": "C", "mistakes": [0, 1]}, {"to": "D"}]},
                    {"name": "B", "evolve": [{"to": "C", "stage": 4, "attribute": "Va"}]}]
        found = text.routes_into(monsters, "C")
        self.assertEqual([source["name"] for source, _ in found], ["A", "B"])
        self.assertEqual(text.route_kind(found[1][1]), "JOGRESS")
        self.assertEqual(text.route_lines(found[1][1])[0], ("With", "Vaccine Adult"))


if __name__ == "__main__":
    unittest.main()
