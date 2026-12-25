"""A Random journey's draw (models.journey: Area.weight, Journey.random_spot;
utilities/claude/docs/journeys.md > Area).

Each battle round of a Random journey is drawn with its area's `weight`: 1
when absent (every round equal, as before the field), 0 never. The writer
leaves the default out, so no other module's battle.json changes. XWM's X
Battle carries the odds fitted to the owner's footage (build_xwm.py from
utilities/XWM/xbattle_odds.json): the last three materials rare, the last one
the rarest.
"""
import json
import os
import random
import sys
import unittest
from collections import Counter

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)
MODULES = os.path.join(REPO_ROOT, "modules")

from models import journey as journey_model  # noqa: E402

PET = {"name": "Agumon", "version": 1}


def journey(areas, style="Random"):
    data = {"format": 2, "journeys": [{"id": "j", "name": "J", "type": "adventure", "style": style,
                                       "areas": areas}]}
    return journey_model.parse(data, "M")[0]


def area(number, weight=None, rounds=1, feeding=()):
    out = {"area": number, "rounds": [
        {"round": r, "feeding": True} if r in feeding else {"round": r, "pets": [PET]}
        for r in range(1, rounds + 1)]}
    if weight is not None:
        out["weight"] = weight
    return out


class AreaWeightTest(unittest.TestCase):
    def test_absent_is_one_and_not_written(self):
        j = journey([area(1), area(2)])
        self.assertEqual([a.weight for a in j.areas], [1.0, 1.0])
        self.assertNotIn("weight", j.areas[0].to_dict())

    def test_round_trip(self):
        data = {"format": 2, "journeys": [{"id": "j", "name": "J", "type": "adventure", "style": "Random",
                                           "areas": [area(1, 91), area(2, 0), area(3, 2.5), area(4)]}]}
        self.assertEqual(journey_model.to_json(journey_model.parse(data, "M")), data)

    def test_unreadable_or_negative(self):
        j = journey([area(1, "x"), area(2, -3), area(3, True), area(4, "12")])
        self.assertEqual([a.weight for a in j.areas], [1.0, 0.0, 1.0, 12.0])


class RandomSpotTest(unittest.TestCase):
    def test_equal_without_weights(self):
        j = journey([area(1), area(2, rounds=2)])
        rng = random.Random(7)
        seen = Counter(j.random_spot(rng) for _ in range(6000))
        self.assertEqual(set(seen), {(1, 1), (2, 1), (2, 2)})
        for count in seen.values():
            self.assertAlmostEqual(count / 6000, 1 / 3, delta=0.03)

    def test_feeding_stops_left_out(self):
        j = journey([area(1, rounds=3, feeding=(2,))])
        rng = random.Random(1)
        self.assertEqual({j.random_spot(rng) for _ in range(200)}, {(1, 1), (1, 3)})

    def test_weights_shape_the_draw(self):
        j = journey([area(1, 90), area(2, 9), area(3, 1), area(4, 0)])
        rng = random.Random(20261215)
        seen = Counter(j.random_spot(rng)[0] for _ in range(20000))
        self.assertNotIn(4, seen)
        self.assertAlmostEqual(seen[1] / 20000, 0.90, delta=0.01)
        self.assertAlmostEqual(seen[2] / 20000, 0.09, delta=0.01)
        self.assertAlmostEqual(seen[3] / 20000, 0.01, delta=0.005)

    def test_nothing_to_draw(self):
        self.assertIsNone(journey([]).random_spot())
        self.assertIsNone(journey([area(1, 0), area(2, 0)]).random_spot())
        self.assertIsNone(journey([area(1, rounds=1, feeding=(1,))]).random_spot())


class XwmOddsTest(unittest.TestCase):
    """modules/XWM/battle.json as build_xwm.py writes it (skipped without
    the module: modules/ is not in git)."""

    PATH = os.path.join(MODULES, "XWM", "battle.json")
    MONSTERS = os.path.join(MODULES, "XWM", "monster.json")

    def setUp(self):
        if not (os.path.exists(self.PATH) and os.path.exists(self.MONSTERS)):
            self.skipTest("modules/XWM not present")
        with open(self.PATH, encoding="utf-8") as fh:
            self.journey = journey_model.parse(json.load(fh), "XWM")[0]
        with open(self.MONSTERS, encoding="utf-8") as fh:
            monsters = json.load(fh)["monster"]
        index = {(m["name"], m["version"]): m["index"] for m in monsters}
        # device index of each area (one for all three versions)
        self.by_index = {}
        for a in self.journey.areas:
            found = {index[(p.name, p.version)] for r in a.rounds for p in r.pets}
            self.assertEqual(len(found), 1, "area %d" % a.area)
            self.by_index[found.pop()] = a.weight

    def test_random_and_weighted(self):
        self.assertEqual(self.journey.style, "Random")
        self.assertEqual(sorted(self.by_index), list(range(1, 19)))
        self.assertTrue(all(w > 0 for w in self.by_index.values()), "every Digimon can be drawn")

    def test_last_three_materials_rare_the_last_rarest(self):
        w = self.by_index
        common = [w[i] for i in range(2, 8)]
        self.assertLess(max(w[8], w[9], w[10]), min(common))
        self.assertEqual(w[10], min(w.values()))


if __name__ == "__main__":
    unittest.main()
