"""A journey's own backgrounds (models.journey.Journey.background_for;
utilities/claude/docs/journeys.md > Backgrounds).

Owner, 2026-11-11: "we want to allow modules to set backgrounds for
journeys/area/bosses just like we can set music, if a module journey has a
custom background, we should use it, otherwise use the player defined
backgrounds".

    the round's `background`, else a boss round's journey `boss_background`,
    else the area's `background`, else the journey's `background`; "" is the
    player's own background
"""
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from models import journey as journey_model  # noqa: E402

PET = [{"name": "Agumon", "version": 1}]


def journey(**fields):
    data = {"format": 2, "journeys": [dict({"id": "j", "name": "J", "areas": [
        {"area": 1, "rounds": [{"round": 1, "pets": PET}, {"round": 2, "boss": True, "pets": PET}]},
        {"area": 2, "background": "cave", "rounds": [
            {"round": 1, "pets": PET},
            {"round": 2, "background": "lava", "pets": PET},
            {"round": 3, "boss": True, "pets": PET},
            {"round": 4, "boss": True, "background": "throne", "pets": PET}]},
    ]}, **fields)]}
    return journey_model.parse(data, "M")[0]


class Backgrounds(unittest.TestCase):
    def test_none_set_is_the_players_own(self):
        j = journey()
        self.assertEqual(j.background_for(1, 1), "")
        self.assertEqual(j.background_for(1, 2), "")

    def test_the_journeys_is_every_rounds(self):
        j = journey(background="forest")
        self.assertEqual(j.background_for(1, 1), "forest")
        self.assertEqual(j.background_for(1, 2), "forest")

    def test_an_areas_is_over_the_journeys(self):
        j = journey(background="forest")
        self.assertEqual(j.background_for(2, 1), "cave")

    def test_a_boss_rounds_is_over_the_areas(self):
        j = journey(background="forest", boss_background="arena")
        self.assertEqual(j.background_for(1, 2), "arena")
        self.assertEqual(j.background_for(2, 3), "arena")
        # Not a boss round: the area's, the journey's
        self.assertEqual(j.background_for(2, 1), "cave")
        self.assertEqual(j.background_for(1, 1), "forest")

    def test_a_rounds_own_is_over_them_all(self):
        j = journey(background="forest", boss_background="arena")
        self.assertEqual(j.background_for(2, 2), "lava")
        self.assertEqual(j.background_for(2, 4), "throne")

    def test_an_area_or_round_that_is_not_there_has_the_journeys(self):
        j = journey(background="forest")
        self.assertEqual(j.background_for(9, 1), "forest")
        self.assertEqual(j.background_for(1, 9), "forest")
        self.assertEqual(j.background_for(None, None), "forest")

    def test_they_are_written_only_when_set(self):
        plain = journey().to_dict()
        self.assertNotIn("background", plain)
        self.assertNotIn("boss_background", plain)
        self.assertNotIn("background", plain["areas"][0])
        self.assertNotIn("background", plain["areas"][0]["rounds"][0])
        written = journey(background="forest", boss_background="arena").to_dict()
        self.assertEqual(written["background"], "forest")
        self.assertEqual(written["boss_background"], "arena")
        self.assertEqual(written["areas"][1]["background"], "cave")
        self.assertEqual(written["areas"][1]["rounds"][1]["background"], "lava")
        again = journey_model.parse({"format": 2, "journeys": [written]}, "M")[0]
        self.assertEqual(again.to_dict(), written)


if __name__ == "__main__":
    unittest.main()
