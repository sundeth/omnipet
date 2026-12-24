# -*- coding: utf-8 -*-
"""MOD-03 / MOD-13 (tests/release/module_audit.py) on what the game gives out
of battles and Events: the egg an Event Communication leaves (special_key
`event_egg`, the Twin's Special Digitama) and the unlock every Friend gives
(`every_friend`, DMXW's Metal Album Cover)."""
import collections
import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
for path in (os.path.join(ROOT, "tests", "release"), os.path.join(ROOT, "tests", "support"),
             os.path.join(ROOT, "src")):
    if path not in sys.path:
        sys.path.insert(0, path)

import module_audit  # noqa: E402

HAVE = {m: os.path.isfile(os.path.join(ROOT, "modules", m, "monster.json")) for m in ("TWIN", "DMXW")}


def module(name="TEST", monsters=(), meta=None, **files):
    """A module_audit.Module made of these files' lists, nothing read from disk."""
    mod = module_audit.Module(name)
    mod.monsters = list(monsters)
    mod.meta = dict(meta or {})
    mod.unlocks = mod.meta.get("unlocks") or []
    mod.unlock_names = {u.get("name") for u in mod.unlocks}
    mod.by_key, mod.by_name = {}, collections.defaultdict(list)
    for m in mod.monsters:
        mod.by_key.setdefault((m["name"], m["version"]), m)
        mod.by_name[m["name"]].append(m)
    for key, value in files.items():
        setattr(mod, key, value)
    mod.enemies = module_audit.journey_rows(mod)
    mod.adventure_areas = sorted({e["area"] for e in mod.enemies if not e["special_encounter"]})
    return mod


def errors(mod):
    """{subject: detail} of the reachability and unlock errors."""
    audit = module_audit.Audit(mod)
    audit.reachability()
    audit.unlocks()
    return {f["subject"]: f["detail"] for f in audit.findings if f["severity"] == "error"}


class EventEgg(unittest.TestCase):
    """An L and an R device, each with a plain Digitama and one an Event leaves."""

    def make(self, **meta):
        monsters = []
        for version, device in ((1, "L"), (2, "R")):
            monsters += [{"name": f"{device} Digitama", "stage": 0, "version": version, "evolve": [{"to": "Baby"}]},
                         {"name": "Baby", "stage": 2, "version": version, "evolve": []},
                         {"name": f"{device} Special", "stage": 0, "version": version + 2, "special": True,
                          "special_key": "event_egg", "evolve": [{"to": "Rare"}]},
                         {"name": "Rare", "stage": 2, "version": version + 2, "evolve": []}]
        devices = [{"name": d, "device_version": v, "eggs": [{"name": f"{d} Digitama", "version": v},
                                                             {"name": f"{d} Special", "version": v + 2}]}
                   for v, d in ((1, "L"), (2, "R"))]
        meta = {"event_communication": True,
                "event_communication_outcomes": [{"outcome": "egg", "item": "", "chance": 5, "cross_version": True}],
                **meta}
        return module(monsters=monsters, meta=meta, devices=devices)

    def test_the_key_is_the_games(self):
        from utils import care_rules, event_communication
        self.assertEqual(module_audit.EVENT_EGG_KEY, care_rules.EVENT_EGG_KEY)
        self.assertEqual(module_audit.EVENT_MIN_STAGE, event_communication.MIN_STAGE)

    def test_an_event_leaves_it(self):
        self.assertEqual(errors(self.make()), {})

    def test_no_event_leaves_it(self):
        row = {"outcome": "egg", "item": "", "chance": 5, "cross_version": True}
        for meta, why in (({"event_communication": False}, "no event_communication"),
                          ({"event_communication_outcomes": []}, "no event_communication_outcomes row"),
                          ({"event_communication_outcomes": [dict(row, chance=0)]}, "row with a chance"),
                          ({"event_communication_outcomes": [dict(row, item="other_unlock")]}, "row with a chance")):
            with self.subTest(meta=meta):
                found = errors(self.make(**meta))
                self.assertIn(why, found["L Special v3"])
                self.assertIn("not reachable", found["Rare v3"])

    def test_a_mixed_event_needs_both_devices(self):
        mod = self.make()
        next(m for m in mod.monsters if m["name"] == "R Digitama")["evolve"] = []
        self.assertIn("reaches the stage", errors(mod)["R Special v4"])
        self.assertIn("two devices", errors(mod)["L Special v3"])
        mod.meta["event_communication_outcomes"][0]["cross_version"] = False
        self.assertNotIn("L Special v3", errors(mod))

    def test_only_a_digitama(self):
        mod = self.make()
        mod.monsters[1].update(special=True, special_key="event_egg")
        self.assertIn("only a Digitama", errors(mod)["Baby v1"])

    @unittest.skipUnless(HAVE["TWIN"], "modules/TWIN is not installed")
    def test_the_twin(self):
        self.assertEqual({k: v for k, v in errors(module_audit.Module("TWIN")).items() if "Special" in k}, {})


class EveryFriend(unittest.TestCase):
    def make(self, events, chance=None):
        pets = {"name": "Pal", "version": 1, "friend": True}
        if chance is not None:
            pets["friend_chance"] = chance
        monsters = [{"name": "Egg", "stage": 0, "version": 1, "evolve": []},
                    {"name": "Pal", "stage": 3, "version": 1, "availability": "Friend"}]
        journeys = [{"id": "adventure", "type": "adventure",
                     "areas": [{"area": 1, "rounds": [{"round": 1, "pets": [{"name": "Foe", "version": 1}]}]}]},
                    {"id": "friends", "type": "event", "areas": [{"area": 1, "rounds": [{"round": 1, "pets": [pets]}]}]}]
        return module(monsters=monsters, journeys=journeys, events=events,
                      meta={"unlocks": [{"name": "cover", "type": "encounter", "every_friend": True}]})

    EVENT = {"id": "a", "name": "Pal", "area": 1, "round": 1, "journey": "friends", "chance_percent": 50}

    def test_granted(self):
        self.assertNotIn("unlock cover", errors(self.make([self.EVENT])))

    def test_a_friend_nothing_leads_to(self):
        for name, change in (("another round", {"round": 2}), ("never", {"chance_percent": 0}),
                             ("a version nobody raises", {"versions": [7]}),
                             ("an area that is not there", {"trigger_areas": [9]}),
                             ("after an event that is not there", {"after_event": "b"}),
                             ("after itself", {"after_event": "a"})):
            with self.subTest(name):
                found = errors(self.make([dict(self.EVENT, **change)]))
                self.assertIn("nothing starts the battles of Pal", found["unlock cover"])

    def test_no_friend_can_join(self):
        self.assertIn("no battle can make a Friend", errors(self.make([self.EVENT], chance=0))["unlock cover"])

    def test_an_amount_no_module_can_give(self):
        mod = self.make([self.EVENT])
        mod.unlocks[0].update(every_friend=False, amount=2)
        self.assertIn("2 Friends; 1 can join", errors(mod)["unlock cover"])
        mod.unlocks[0]["amount"] = 1
        self.assertNotIn("unlock cover", errors(mod))

    @unittest.skipUnless(HAVE["DMXW"], "modules/DMXW is not installed")
    def test_dmxws_friends_are_the_games(self):
        """The audit's reading of battle.json against the game's own
        (xros_utils.grantable_friends)."""
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        from core import runtime_globals  # noqa: F401  (first: it breaks an import cycle)
        from models.game_module import GameModule
        from utils.xros_utils import grantable_friends
        mod = module_audit.Module("DMXW")
        joining, waiting = module_audit.Audit(mod).friends_joining({1, 2})
        self.assertEqual(joining, grantable_friends(GameModule(os.path.join(ROOT, "modules", "DMXW"))))
        self.assertEqual(waiting, set())
        # without the events the Friends are still there, and nobody meets them
        broken = copy.copy(mod)
        broken.events = []
        self.assertEqual(module_audit.Audit(broken).friends_joining({1, 2}), (set(), joining))


if __name__ == "__main__":
    unittest.main()
