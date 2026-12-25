# -*- coding: utf-8 -*-
"""DMXW's Event Battles (journeys, 2026-10-28; utilities/claude/
dmxw_metalgreymon_event_20261028.py).

The Friends journey holds Friends only: the Friend Battle event offers a
Friend a party pet's DigiXros still needs, and a win registers it.
MetalGreymon (2010) is no Friend (owner: "remove it" from the Friends); it is
an Event Battle of its own, whose win grants the Blue Flare Digitama ("Blue
Flare - Unlocked by defeating Metal Greymon (2010) in an Event Battle",
humulos). Since 2026-11-23 a World from 8 on starts the chain at Greymon
(2010), and MetalGreymon waits for it (test_dmxw_event_chain.py).
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "unit", "ic"))
from ic_fixtures import MODULES, load_modules  # noqa: E402

HAVE_DMXW = os.path.exists(os.path.join(MODULES, "DMXW", "module.json"))
METALGREYMON = "MetalGreymon (2010 Anime Version)"
FRIENDS_JOURNEY = []

#: Every roll hits, the first choice is taken.
ALWAYS = SimpleNamespace(random=lambda: 0.0, randint=lambda a, b: a, choice=lambda seq: seq[0])


@unittest.skipUnless(HAVE_DMXW, "modules/DMXW is not installed")
class DMXWEventBattles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dmxw = load_modules("DMXW")["DMXW"]

    def test_the_friends_journey_holds_friends_only(self):
        friends = {m["name"] for m in self.dmxw.get_all_monsters() if m.get("availability") == "Friend"}
        friends.discard("MailBirdramon")    # the chain's only (2026-11-24)
        rounds = self.dmxw.journey("friends").areas[0].rounds
        self.assertTrue(rounds)
        for rnd in rounds:
            for rp in rnd.pets:
                self.assertTrue(rp.friend and rp.name in friends, rp.name)
        self.assertEqual(sorted(e["name"] for e in self.dmxw.get_friend_encounters()),
                         sorted(rp.name for r in rounds for rp in r.pets))

    def test_metalgreymon_is_an_event_battle_that_unlocks_blue_flare(self):
        journey = self.dmxw.journey("metalgreymon")
        self.assertEqual(journey.type, "event")
        rnd = journey.round_at(1, 1)
        self.assertEqual([(rp.name, rp.friend) for rp in rnd.pets], [(METALGREYMON, False)])
        self.assertEqual([(p.type, p.name, p.chance) for p in rnd.prizes], [("unlock", "blue_flare_egg", 100)])
        unlock = next(u for u in self.dmxw.unlocks if u.get("name") == "blue_flare_egg")
        self.assertEqual(unlock.get("type"), "encounter")
        egg = next(m for m in self.dmxw.get_all_monsters() if m.get("stage") == 0 and m.get("version") == 2)
        self.assertEqual(egg.get("special_key"), "blue_flare_egg", "the Blue Flare Digitama waits for it")
        enemy, = self.dmxw.get_enemies(1, 1, [1], special_encounter=True, journey="metalgreymon")
        self.assertEqual(enemy.name, METALGREYMON)

    def test_clearing_world_8_or_later_starts_the_chain(self):
        from core import game_globals
        from utils import event_utils
        pet = SimpleNamespace(module="DMXW", version=1, stage=3, state="normal", temp_evolve=[])
        # Every Friend met already, so their own Event Battles stay quiet.
        FRIENDS_JOURNEY.extend(rp.name for r in self.dmxw.journey("friends").areas[0].rounds
                               for rp in r.pets)
        for area, expected in ((7, False), (8, True), (20, True)):
            with self.subTest(area=area), \
                    patch.object(game_globals, "event", None), \
                    patch.object(game_globals, "event_progress", {}), \
                    patch.object(game_globals, "friends", {"DMXW": FRIENDS_JOURNEY}), \
                    patch("utils.module_utils.get_module", lambda name: self.dmxw), \
                    patch("utils.xros_utils.promise_friend_event", lambda *a, **k: False):
                event_utils.after_battle("area_clear", "DMXW", [pet], True, rng=ALWAYS, area=area)
                event = game_globals.event
                self.assertEqual(event and (event.name, event.journey, event.area, event.round),
                                 ("Greymon (2010)", "greymon_2010", 1, 1) if expected else None)


if __name__ == "__main__":
    unittest.main()
