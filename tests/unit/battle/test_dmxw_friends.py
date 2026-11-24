# -*- coding: utf-8 -*-
"""DMXW's Friends and Armamon follow the manual (owner, 2026-11-24;
utilities/claude/dmxw_friends_and_armamon_20261124.py).

humulos's manual, "Event Battles and Friends": each Friend's Event Battle
comes under its own requirement, and the "Success Chance" column is the
chance the beaten opponent joins as a Friend. "Clear World N" is read as
that World or a later one; "train N times" as the pet's effort (one a
training on this module, since it last evolved).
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
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
from ic_fixtures import MODULES, load_modules  # noqa: E402

HAVE_DMXW = os.path.exists(os.path.join(MODULES, "DMXW", "module.json"))

GREYMON_EVENT = "6a1f0c3e-1d2b-4f52-9a77-0dmxw0000002"
DEADLY_EVENT = "6a1f0c3e-1d2b-4f52-9a77-0dmxw0000004"
ARMAMON_EVENT = "94349040-c163-472f-900a-9098d5956e67"
GREYMON = "Greymon (2010 Anime Version)"
METALGREYMON = "MetalGreymon (2010 Anime Version)"

#: (Friend, World that starts it) for the area-clear ones.
WORLDS = [("Dorulumon", 1), ("KingWhamon", 2), ("PawnChessmon (White)", 3), ("Knightmon", 3),
          ("Baalmon", 4), ("Sparrowmon", 5), ("Spadamon", 7)]
FRIENDS = ["Ballistamon", "Starmons", "Deckerdramon"] + [name for name, _w in WORLDS]
#: The manual's join chances (the "Success Chance" column), by journey and pet.
JOIN = [("friends", name, 80 if name == "Sparrowmon" else 100, [name]) for name in FRIENDS] + [
    ("greymon_2010", GREYMON, None, None),
    ("mailbirdramon", "MailBirdramon", 0, []),
    ("metalgreymon", METALGREYMON, 80, [GREYMON, "MailBirdramon"]),
    ("deadly_axemon", "Deadly Axemon", 80, ["Deadly Axemon"]),
    ("skull_knightmon", "Skull Knightmon", 60, ["Skull Knightmon"]),
    ("special", "Armamon", None, None),
]

ALWAYS = SimpleNamespace(random=lambda: 0.0, randint=lambda a, b: a, choice=lambda seq: seq[0])


def pet(version=1, stage=3, effort=0, name="Pet"):
    return SimpleNamespace(module="DMXW", version=version, device_version=5, stage=stage, effort=effort,
                           state="normal", temp_evolve=[], name=name, connect_points=0)


def roll(value):
    return SimpleNamespace(random=lambda: value)


@unittest.skipUnless(HAVE_DMXW, "modules/DMXW is not installed")
class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dmxw = load_modules("DMXW")["DMXW"]

    def setUp(self):
        from core import game_globals
        from utils import event_utils
        self.gg, self.events = game_globals, event_utils
        real_after = event_utils.after_battle
        # The chain's first steps are done, so its events stay out of the way.
        for patcher in (patch.object(game_globals, "event", None),
                        patch.object(game_globals, "event_progress",
                                     {"DMXW": {GREYMON_EVENT: 0, DEADLY_EVENT: 0}}),
                        patch.object(game_globals, "friends", {"DMXW": []}),
                        patch("utils.module_utils.get_module", lambda name: self.dmxw),
                        patch("utils.connect_points.award", lambda *a, **k: None),
                        patch.object(event_utils, "after_battle",
                                     lambda *a, **k: real_after(*a, **dict(k, rng=ALWAYS)))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def friends_but(self, *names):
        self.gg.friends["DMXW"] = [n for n in FRIENDS if n not in names]

    def clear_world(self, area, *pets):
        self.events.after_battle("area_clear", "DMXW", list(pets) or [pet()], True, area=area)
        event, self.gg.event = self.gg.event, None
        return event and event.name

    def hourly(self, *pets):
        """The hourly roll, as the game and the Android replay make it."""
        from models.event_clock import EventClock
        event = EventClock.choose(list(pets) or [pet()], {"DMXW": self.dmxw}, 7, ALWAYS, None, None)
        return event and event.name


class EachFriendsRequirement(Case):
    def test_the_worlds(self):
        for name, world in WORLDS:
            with self.subTest(friend=name):
                self.friends_but(name)
                if world > 1:
                    self.assertIsNone(self.clear_world(world - 1))
                self.assertEqual(self.clear_world(world), name)
                self.assertEqual(self.clear_world(20), name, "a later World too")

    def test_ballistamon_from_stage_iii(self):
        self.friends_but("Ballistamon")
        self.assertIsNone(self.hourly(pet(stage=2)))
        self.assertEqual(self.hourly(pet(stage=3)), "Ballistamon")

    def test_starmons_from_stage_iii_and_5_trainings(self):
        self.friends_but("Starmons")
        self.assertIsNone(self.hourly(pet(stage=3, effort=4)))
        self.assertIsNone(self.hourly(pet(stage=2, effort=9)))
        self.assertEqual(self.hourly(pet(stage=3, effort=5)), "Starmons")

    def test_deckerdramon_on_blue_flare_from_stage_iii_and_10_trainings(self):
        self.friends_but("Deckerdramon")
        self.assertIsNone(self.hourly(pet(version=1, stage=4, effort=20)))
        self.assertIsNone(self.hourly(pet(version=2, stage=4, effort=9)))
        self.assertEqual(self.hourly(pet(version=2, stage=3, effort=10)), "Deckerdramon")

    def test_one_training_is_one_effort(self):
        self.assertEqual(list(self.dmxw.training_effort_gain), [1, 1, 1, 1])

    def test_a_friend_is_not_met_again(self):
        self.friends_but()
        self.assertIsNone(self.clear_world(20))
        self.assertIsNone(self.hourly(pet(version=2, stage=4, effort=20)))

    def test_no_general_friend_battle(self):
        self.assertFalse([e for e in self.dmxw.load_events_json() if e.type == 2])
        self.assertNotIn("MailBirdramon",
                         [rp.name for r in self.dmxw.journey("friends").areas[0].rounds for rp in r.pets])

    def test_mailbirdramon_only_through_the_chain(self):
        rounds = [(j.id, rp.name) for j in self.dmxw.journeys for a in j.areas for r in a.rounds
                  for rp in r.pets if rp.name == "MailBirdramon"]
        self.assertEqual(rounds, [("mailbirdramon", "MailBirdramon")])


class JoinChances(Case):
    def enemy(self, journey, name):
        j = self.dmxw.journey(journey)
        area, round_ = j.round_with_pet(name)
        enemy, = self.dmxw.get_enemies(area, round_, [1], special_encounter=True, journey=journey)
        self.assertEqual(enemy.name, name)
        return enemy

    def test_the_manuals_table(self):
        from utils.xros_utils import friends_won
        for journey, name, chance, joins in JOIN:
            with self.subTest(pet=name):
                enemy = self.enemy(journey, name)
                if joins is None:
                    self.assertIsNone(friends_won(self.dmxw, enemy, roll(0.0)), "no Friend encounter")
                    continue
                self.assertEqual(enemy.friend_chance, chance)
                hit = (chance - 0.5) / 100
                self.assertEqual(friends_won(self.dmxw, enemy, roll(max(0.0, hit))), joins if chance else [])
                if chance < 100:
                    self.assertEqual(friends_won(self.dmxw, enemy, roll(chance / 100)), [])

    def test_metalgreymon_itself_never_joins(self):
        from utils.xros_utils import friends_won
        names = friends_won(self.dmxw, self.enemy("metalgreymon", METALGREYMON), roll(0.0))
        self.assertNotIn(METALGREYMON, names)


class Armamon(Case):
    FORMS = (("OmniShoutmon", 1, 4), ("ZeigGreymon", 2, 4), ("Arresterdramon", 1, 4))

    def setUp(self):
        super().setUp()
        self.friends_but()

    def test_world_20_as_one_of_the_three(self):
        for name, version, stage in self.FORMS:
            with self.subTest(form=name):
                self.assertTrue(any(m["name"] == name for m in self.dmxw.get_all_monsters()))
                self.assertEqual(self.clear_world(20, pet(version, stage, name=name)), "Armamon")
                self.assertIsNone(self.clear_world(19, pet(version, stage, name=name)))
        self.assertIsNone(self.clear_world(20, pet(1, 3, name="Shoutmon")))
        self.assertIsNone(self.clear_world(20, pet(1, 4, name="Shoutmon X7")))

    def test_it_recurs_at_power_170_and_never_joins(self):
        from utils.xros_utils import friends_won
        omni = pet(1, 4, name="OmniShoutmon")
        for _ in range(3):
            self.assertEqual(self.clear_world(20, omni), "Armamon")
            self.events.note_battle_won([omni])
            self.events.after_event_battle("DMXW", [omni], True, ARMAMON_EVENT)
            self.gg.event = None
        event = next(e for e in self.dmxw.load_events_json() if e.id == ARMAMON_EVENT)
        self.assertFalse(event.once)
        enemy, = self.dmxw.get_enemies(13, 1, [1], special_encounter=True, journey="special")
        self.assertEqual((enemy.name, enemy.power), ("Armamon", 170))
        self.assertIsNone(friends_won(self.dmxw, enemy, roll(0.0)))

    def test_not_on_the_hourly_roll_any_more(self):
        self.assertNotEqual(self.hourly(pet(1, 4, name="OmniShoutmon")), "Armamon")


class DigiXros(Case):
    def obtainable(self):
        """Every Friend some battle can make."""
        names = set()
        for j in self.dmxw.journeys:
            for a in j.areas:
                for r in a.rounds:
                    for rp in r.pets:
                        enemy, = self.dmxw.get_enemies(a.area, r.round, [1], special_encounter=True,
                                                       journey=j.id, encounter_name=rp.name)
                        from utils.xros_utils import friends_won
                        names.update(friends_won(self.dmxw, enemy, roll(0.0)) or [])
        return names

    def test_every_requirement_is_reachable_on_one_device(self):
        """Every Friend a DigiXros needs is won in a battle, or is a raisable
        Digimon an evolution reaches, met once it is in the digidex (owner,
        2026-11-24: OmniShoutmon, ZeigGreymon, Shoutmon)."""
        monsters = self.dmxw.get_all_monsters()
        needed = {n for m in monsters
                  for form in m.get("temporary-evolution") or [] for n in form.get("friend") or []}
        raised = needed - self.obtainable()
        self.assertEqual(raised, {"OmniShoutmon", "ZeigGreymon", "Shoutmon"})
        targets = {e.get("to") for m in monsters for e in m.get("evolve") or []}
        for name in raised:
            with self.subTest(digimon=name):
                self.assertIn(name, targets, "an evolution reaches it")
                self.assertTrue(all(m.get("availability") not in ("Friend", "Unobtainable")
                                    for m in monsters if m["name"] == name))

    def form(self, owner, to):
        record = next(m for m in self.dmxw.get_all_monsters() if m["name"] == owner)
        return next(f for f in record["temporary-evolution"] if f["to"] == to)

    def check(self, evo, friends, digidex):
        from utils import xros_utils
        owner = SimpleNamespace(module="DMXW")
        keys = {(name, module, 1) for name, module in digidex}
        with patch.object(xros_utils, "get_module", lambda name: self.dmxw), \
                patch("models.game_digidex.known_pet_keys", lambda: keys):
            self.gg.friends["DMXW"] = list(friends)
            return xros_utils._friends_ok(evo, owner)

    def test_a_raised_digimon_counts_once_in_the_digidex(self):
        dx = self.form("OmniShoutmon", "Shoutmon DX")           # needs ZeigGreymon
        self.assertFalse(self.check(dx, [], []))
        self.assertTrue(self.check(dx, [], [("ZeigGreymon", "DMXW")]))
        self.assertFalse(self.check(dx, [], [("ZeigGreymon", "XWM")]), "the same module's digidex")
        gm = self.form("Greymon (2010 Anime Version)", "Shoutmon X3GM")
        self.assertTrue(self.check(gm, ["MailBirdramon", "Ballistamon", "Dorulumon"], [("Shoutmon", "DMXW")]))

    def test_friends_still_have_to_join(self):
        """The digidex does not stand in for a Friend or an Unobtainable."""
        x2 = self.form("Shoutmon", "Shoutmon X2")               # needs Ballistamon
        self.assertFalse(self.check(x2, [], [("Ballistamon", "DMXW")]))
        self.assertTrue(self.check(x2, ["Ballistamon"], []))
        sd = self.form("Shoutmon", "Shoutmon X3SD")
        self.assertFalse(self.check(sd, ["Ballistamon", "Dorulumon"],
                                    [("Skull Knightmon", "DMXW"), ("Deadly Axemon", "DMXW")]))


class EveryFriend(Case):
    """The Metal Album Cover, "Obtain every friend" (unlock `every_friend`)."""

    EVERY = set(FRIENDS) | {GREYMON, "MailBirdramon", "Deadly Axemon", "Skull Knightmon"}

    def test_the_friends_the_module_can_grant(self):
        from utils.xros_utils import grantable_friends
        self.assertEqual(grantable_friends(self.dmxw), self.EVERY)
        self.assertEqual(len(self.EVERY), 14)

    def test_the_unlock(self):
        unlock = next(u for u in self.dmxw.unlocks if u.get("name") == "metal_album_cover")
        self.assertEqual((unlock.get("type"), unlock.get("every_friend"), unlock.get("amount")),
                         ("encounter", True, None))

    def granted(self, friends):
        from core import runtime_globals
        from utils import utils_unlocks
        got = []
        self.gg.friends["DMXW"] = list(friends)
        with patch.object(runtime_globals, "game_modules", {"DMXW": self.dmxw}), \
                patch.object(utils_unlocks, "is_unlocked", lambda *a: False), \
                patch.object(utils_unlocks, "unlock_item", lambda module, kind, name: got.append(name)):
            utils_unlocks.check_encounter_unlocks("DMXW", [])
        return "metal_album_cover" in got

    def test_granted_with_every_friend_only(self):
        self.assertTrue(self.granted(sorted(self.EVERY)))
        for missing in sorted(self.EVERY):
            with self.subTest(missing=missing):
                self.assertFalse(self.granted(sorted(self.EVERY - {missing})))
        self.assertTrue(self.granted(sorted(self.EVERY) + ["Armamon"]), "an extra name does no harm")


@unittest.skipUnless(HAVE_DMXW, "modules/DMXW is not installed")
class TheRealBattle(unittest.TestCase):
    """A MetalGreymon (2010) win through the battle's own result screen."""

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        self.gg.friends = {"DMXW": ["Ballistamon"]}     # a Friend from an old save
        self.gg.event = None

    def win(self, journey, value):
        from battle.battle_encounter import BattleEncounter
        encounter = BattleEncounter("DMXW", 1, 1, 1, is_special_encounter=True, journey=journey)
        encounter.victory_status = "Victory"
        encounter.result_timer = 10 ** 6
        encounter._result_banner_only = False
        encounter.battle_player.team1 = [pet()]
        with patch("random.random", lambda: value), \
                patch.object(encounter, "return_to_main_scene", lambda: None):
            encounter.update_result()

    def test_metalgreymon_makes_greymon_and_mailbirdramon_friends(self):
        self.win("metalgreymon", 0.79)
        self.assertEqual(self.gg.friends["DMXW"], ["Ballistamon", GREYMON, "MailBirdramon"])

    def test_at_80_percent(self):
        self.win("metalgreymon", 0.80)
        self.assertEqual(self.gg.friends["DMXW"], ["Ballistamon"])

    def test_deadly_axemon_joins(self):
        self.win("deadly_axemon", 0.0)
        self.assertIn("Deadly Axemon", self.gg.friends["DMXW"])

    def test_the_chains_mailbirdramon_never_joins(self):
        self.win("mailbirdramon", 0.0)
        self.assertEqual(self.gg.friends["DMXW"], ["Ballistamon"])


if __name__ == "__main__":
    unittest.main()
