# -*- coding: utf-8 -*-
"""DMXW's Event Battle chain (audit ENM-009; utilities/claude/
dmxw_event_chain_20261123.py), from humulos's manual:

    Greymon (2010)        Clear World 8                                 30
    Mail Birdramon        Defeat Greymon (2010), win one more battle    22
    Metal Greymon (2010)  Defeat Mail Birdramon, win one more battle    65
    Deadly Axemon         Blue Flare: Clear World 16                    70
    Skull Knightmon       Blue Flare: Defeat Deadly Axemon, one more    90

Events do not recur once cleared, except Armamon's. Progress is module-wide
(game_globals.event_progress) and an old save has none.
"""
import datetime
import os
import pickle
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

GREYMON = "6a1f0c3e-1d2b-4f52-9a77-0dmxw0000002"
MAILBIRDRAMON = "6a1f0c3e-1d2b-4f52-9a77-0dmxw0000003"
METALGREYMON = "af88eb4c-de34-4cf7-b3c7-a6b0ad1b6eb4"
DEADLY_AXEMON = "6a1f0c3e-1d2b-4f52-9a77-0dmxw0000004"
SKULL_KNIGHTMON = "6a1f0c3e-1d2b-4f52-9a77-0dmxw0000005"

#: The Friends journey's Digimon: already Friends here, so their own Event
#: Battles (test_dmxw_friends.py) stay out of the chain's way.
EVERY_FRIEND = ["Starmons", "Sparrowmon", "Spadamon", "PawnChessmon (White)", "Ballistamon",
                "Deckerdramon", "Dorulumon", "Baalmon", "Knightmon", "KingWhamon"]

#: Every roll hits, the first choice is taken.
ALWAYS = SimpleNamespace(random=lambda: 0.0, randint=lambda a, b: a, choice=lambda seq: seq[0])


def pet(version=1):
    return SimpleNamespace(module="DMXW", version=version, device_version=5, stage=3,
                           state="normal", temp_evolve=[], name="Pet", connect_points=0)


@unittest.skipUnless(HAVE_DMXW, "modules/DMXW is not installed")
class ChainCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dmxw = load_modules("DMXW")["DMXW"]

    def setUp(self):
        from core import game_globals
        from utils import event_utils
        self.gg, self.events = game_globals, event_utils
        real_after = event_utils.after_battle
        for patcher in (patch.object(game_globals, "event", None),
                        patch.object(game_globals, "event_progress", {}),
                        patch.object(game_globals, "friends", {"DMXW": list(EVERY_FRIEND)}),
                        patch("utils.module_utils.get_module", lambda name: self.dmxw),
                        patch("utils.xros_utils.promise_friend_event", lambda *a, **k: False),
                        patch("utils.connect_points.award", lambda *a, **k: None),
                        # Every battle rolls with every chance hitting.
                        patch.object(event_utils, "after_battle",
                                     lambda *a, **k: real_after(*a, **dict(k, rng=ALWAYS)))):
            patcher.start()
            self.addCleanup(patcher.stop)

    # ------------------------------------------------------------ battles
    def offered(self):
        """The event now pending, taken off."""
        event, self.gg.event = self.gg.event, None
        return event.id if event else None

    def clear_world(self, area, *pets):
        self.events.after_battle("area_clear", "DMXW", list(pets) or [pet()], True, area=area)
        return self.offered()

    def win_adventure(self, *pets):
        self.events.after_adventure("DMXW", list(pets) or [pet()], True, area=1)
        return self.offered()

    def win_connection(self, *pets):
        self.events.after_connection([(p, True) for p in (pets or [pet()])])
        return self.offered()

    def win_event_battle(self, event_id, *pets):
        """As BattleEncounter does: the win is counted, then remembered."""
        team = list(pets) or [pet()]
        self.events.note_battle_won(team)
        self.events.after_event_battle("DMXW", team, True, event_id)
        return self.offered()


class TheData(ChainCase):
    def test_the_five_events(self):
        by_id = {e.id: e for e in self.dmxw.load_events_json()}
        rows = {
            GREYMON: ("area_clear", None, "", list(range(8, 21)), "greymon_2010"),
            MAILBIRDRAMON: ("any_battle", None, GREYMON, None, "mailbirdramon"),
            METALGREYMON: ("any_battle", None, MAILBIRDRAMON, None, "metalgreymon"),
            DEADLY_AXEMON: ("area_clear", [2], "", list(range(16, 21)), "deadly_axemon"),
            SKULL_KNIGHTMON: ("any_battle", [2], DEADLY_AXEMON, None, "skull_knightmon"),
        }
        for event_id, (trigger, versions, after, areas, journey) in rows.items():
            with self.subTest(event=event_id):
                e = by_id[event_id]
                self.assertEqual((e.trigger, e.versions, e.after_event, e.trigger_areas, e.journey),
                                 (trigger, versions, after, areas, journey))
                self.assertEqual(e.after_event_wins, 1)
                self.assertTrue(e.once)

    def test_each_battle_is_fought_at_the_devices_power(self):
        for journey, name, power in (("greymon_2010", "Greymon (2010 Anime Version)", 30),
                                     ("mailbirdramon", "MailBirdramon", 22),
                                     ("metalgreymon", "MetalGreymon (2010 Anime Version)", 65),
                                     ("deadly_axemon", "Deadly Axemon", 70),
                                     ("skull_knightmon", "Skull Knightmon", 90)):
            with self.subTest(journey=journey):
                enemy, = self.dmxw.get_enemies(1, 1, [1], special_encounter=True, journey=journey)
                self.assertEqual((enemy.name, enemy.power), (name, power))

    def test_metalgreymon_keeps_the_blue_flare_prize(self):
        rnd = self.dmxw.journey("metalgreymon").round_at(1, 1)
        self.assertEqual([(p.type, p.name) for p in rnd.prizes], [("unlock", "blue_flare_egg")])

    def test_the_friends_journey_holds_the_other_friends(self):
        """MailBirdramon is met in the chain only (2026-11-24)."""
        names = [p.name for r in self.dmxw.journey("friends").areas[0].rounds for p in r.pets]
        self.assertEqual(sorted(names), sorted(EVERY_FRIEND))

    def test_only_one_metalgreymon_event(self):
        self.assertEqual(sum(e.journey == "metalgreymon" for e in self.dmxw.load_events_json()), 1)


class TheChain(ChainCase):
    def test_locked_before_the_first_win(self):
        for _ in range(3):
            self.assertIsNone(self.win_adventure())
            self.assertIsNone(self.win_connection())
        self.assertEqual(self.gg.event_progress, {})

    def test_world_8_starts_it_and_world_7_does_not(self):
        self.assertIsNone(self.clear_world(7))
        self.assertEqual(self.clear_world(8), GREYMON)
        self.assertEqual(self.clear_world(20), GREYMON)

    def test_the_win_itself_is_not_the_one_more(self):
        self.assertIsNone(self.win_event_battle(GREYMON))
        self.assertEqual(self.gg.event_progress["DMXW"][GREYMON], 0)

    def test_every_battle_type_is_the_one_more(self):
        for name, win in (("adventure", self.win_adventure), ("connection", self.win_connection),
                          ("event", lambda: self.win_event_battle("armamon-is-not-tracked"))):
            with self.subTest(battle=name):
                self.gg.event_progress.clear()
                self.win_event_battle(GREYMON)
                self.assertEqual(win(), MAILBIRDRAMON)

    def test_a_loss_is_not_a_win(self):
        self.win_event_battle(GREYMON)
        self.events.after_adventure("DMXW", [pet()], False, area=1)
        self.events.after_connection([(pet(), False)])
        self.assertIsNone(self.offered())
        self.assertEqual(self.gg.event_progress["DMXW"][GREYMON], 0)

    def test_two_pets_in_one_battle_are_one_win(self):
        self.win_event_battle(GREYMON)
        self.win_adventure(pet(), pet())
        self.assertEqual(self.gg.event_progress["DMXW"][GREYMON], 1)

    def test_the_whole_chain(self):
        self.assertEqual(self.clear_world(8), GREYMON)
        self.assertIsNone(self.win_event_battle(GREYMON))
        self.assertEqual(self.win_adventure(), MAILBIRDRAMON)
        self.assertIsNone(self.win_event_battle(MAILBIRDRAMON))
        self.assertEqual(self.win_connection(), METALGREYMON)
        self.assertIsNone(self.win_event_battle(METALGREYMON))
        self.assertIsNone(self.win_adventure())
        self.assertIsNone(self.clear_world(8))

    def test_metalgreymon_needs_mailbirdramon(self):
        self.win_event_battle(GREYMON)
        for _ in range(5):
            self.gg.event = None
            self.assertNotEqual(self.win_adventure(), METALGREYMON)

    def test_a_missed_alert_comes_again(self):
        self.win_event_battle(GREYMON)
        self.assertEqual(self.win_adventure(), MAILBIRDRAMON)     # let go, never fought
        self.assertEqual(self.win_adventure(), MAILBIRDRAMON)

    def test_a_lost_event_battle_can_be_fought_again(self):
        self.assertEqual(self.clear_world(8), GREYMON)
        self.events.after_event_battle("DMXW", [pet()], False, GREYMON)
        self.assertEqual(self.clear_world(8), GREYMON)


class TheBlueFlareLine(ChainCase):
    def test_world_16_needs_a_blue_flare_pet(self):
        self.win_event_battle(GREYMON)                  # out of the way
        self.gg.event_progress["DMXW"][GREYMON] = 0
        self.assertIsNone(self.clear_world(15, pet(2)))
        self.assertIsNone(self.clear_world(16, pet(1)))
        self.assertEqual(self.clear_world(16, pet(2)), DEADLY_AXEMON)

    def test_skull_knightmon_needs_a_blue_flare_pet(self):
        self.win_event_battle(DEADLY_AXEMON, pet(2))
        self.assertIsNone(self.win_adventure(pet(1)))
        self.assertEqual(self.win_adventure(pet(2)), SKULL_KNIGHTMON)

    def test_neither_refires(self):
        self.win_event_battle(GREYMON)
        self.gg.event_progress["DMXW"].update({MAILBIRDRAMON: 0, METALGREYMON: 0})
        self.win_event_battle(DEADLY_AXEMON, pet(2))
        self.assertEqual(self.win_adventure(pet(2)), SKULL_KNIGHTMON)
        self.win_event_battle(SKULL_KNIGHTMON, pet(2))
        self.assertIsNone(self.clear_world(16, pet(2)))
        self.assertIsNone(self.win_adventure(pet(2)))


class Armamon(ChainCase):
    def armamon(self):
        return next(e for e in self.dmxw.load_events_json() if e.name == "Armamon")

    def test_it_stays_outside_the_chain(self):
        e = self.armamon()
        self.assertEqual((e.once, e.after_event), (False, ""))

    def test_it_keeps_recurring(self):
        e = self.armamon()
        omni = SimpleNamespace(**dict(vars(pet()), name="OmniShoutmon", stage=4))
        for _ in range(3):
            self.assertEqual(self.clear_world(20, omni), e.id)
            self.win_event_battle(e.id, omni)
        self.assertNotIn(e.id, self.gg.event_progress.get("DMXW", {}), "nothing asks about it")


class AndroidParity(ChainCase):
    """The offline replay has its own copy of the progress: a locked event
    must stay locked there, whatever this process's globals say."""

    def fake_module(self):
        from models.quest_event_data import EventData
        first = EventData(id="first", name="First", trigger="schedule", once=True)
        second = EventData(id="second", name="Second", trigger="random", chance_percent=100,
                           after_event="first")
        return SimpleNamespace(name="DMXW", load_events_json=lambda: [first, second]), first, second

    def test_the_passed_progress_decides(self):
        module, first, second = self.fake_module()
        self.gg.event_progress["DMXW"] = {"first": 9}
        self.assertEqual(self.events.random_events(module, True, progress={}), [])
        self.assertEqual(self.events.random_events(module, True, progress={"DMXW": {"first": 1}}), [second])
        self.assertFalse(self.events.event_open("DMXW", first, {"DMXW": {"first": 0}}))
        self.assertTrue(self.events.event_open("DMXW", first, {}))

    def test_the_offline_world_uses_its_snapshot(self):
        from models.event_clock import EventClock
        module, _first, second = self.fake_module()
        rng = SimpleNamespace(randint=lambda a, b: a, choice=lambda seq: seq[0], random=lambda: 0.0)
        modules = {"DMXW": module}
        with patch.object(self.events, "resolve", lambda name, m, e, *a, **k: e):
            self.assertIsNone(EventClock.choose([pet()], modules, 7, rng, {}, {}))
            self.assertIs(EventClock.choose([pet()], modules, 7, rng, {}, {"DMXW": {"first": 1}}), second)

    def test_a_snapshot_without_it_has_none(self):
        import inspect
        from services import android_offline, android_progress
        self.assertIn("'event_progress'", inspect.getsource(android_offline.OfflineWorld.__init__))
        self.assertIn("'event_progress'", inspect.getsource(android_progress.snapshot))


@unittest.skipUnless(HAVE_DMXW, "modules/DMXW is not installed")
class TheSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg = self.env.gg

    def saves(self):
        for folder, _dirs, files in os.walk(self.env.save_root):
            for name in files:
                if name.startswith("save_data_"):
                    yield os.path.join(folder, name)

    def save(self):
        """So the save written now is the newest, on a two-second file system."""
        for path in self.saves():
            stamp = os.path.getmtime(path) - 3600
            os.utime(path, (stamp, stamp))
        self.assertTrue(self.gg.save())

    def test_progress_survives_saving(self):
        self.gg.event_progress = {"DMXW": {GREYMON: 2}}
        self.save()
        self.gg.event_progress = {}
        self.gg.load()
        self.assertEqual(self.gg.event_progress, {"DMXW": {GREYMON: 2}})

    def test_an_old_save_loads_with_no_progress(self):
        self.gg.event_progress = {"DMXW": {GREYMON: 2}}
        self.save()
        for path in list(self.saves()):
            with open(path, "rb") as fh:
                data = pickle.load(fh)
            data.pop("event_progress", None)
            stamp = os.path.getmtime(path)
            with open(path, "wb") as fh:
                pickle.dump(data, fh)
            os.utime(path, (stamp, stamp))
        self.gg.load()
        self.assertEqual(self.gg.event_progress, {})


@unittest.skipUnless(HAVE_DMXW, "modules/DMXW is not installed")
class TheRealBattle(unittest.TestCase):
    """The handoff: the main game names the event, the battle takes it over,
    its result screen records the win."""

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        self.gg.event_progress = {}
        self.gg.event = None

    def encounter(self, journey, event_id, area=1, round_=1):
        from battle.battle_encounter import BattleEncounter
        self.rg.special_event = {"id": event_id, "encounter": ["DMXW", area, round_]}
        encounter = BattleEncounter("DMXW", area, round_, 1, is_special_encounter=True,
                                    encounter_name=None, journey=journey)
        self.assertIsNone(self.rg.special_event, "the battle took it over")
        return encounter

    def finish(self, encounter, status):
        encounter.victory_status = status
        encounter.result_timer = 10 ** 6
        encounter._result_banner_only = False
        encounter.battle_player.team1 = [pet()]
        encounter.battle_player.team2 = encounter.battle_player.team2 or []
        with patch.object(encounter, "return_to_main_scene", lambda: None):
            encounter.update_result()

    def test_a_won_event_battle_is_remembered(self):
        self.finish(self.encounter("greymon_2010", GREYMON), "Victory")
        self.assertEqual(self.gg.event_progress.get("DMXW"), {GREYMON: 0})

    def test_a_lost_one_is_not(self):
        self.finish(self.encounter("greymon_2010", GREYMON), "Defeat")
        self.assertEqual(self.gg.event_progress, {})

    def test_another_event_battle_is_the_one_more(self):
        self.gg.event_progress = {"DMXW": {GREYMON: 0}}
        with patch("random.random", lambda: 0.0):
            self.finish(self.encounter("special", "armamon-id", area=13), "Victory")
        self.assertEqual(self.gg.event_progress["DMXW"][GREYMON], 1)
        self.assertEqual(getattr(self.gg.event, "id", None), MAILBIRDRAMON)

    def test_a_stale_event_is_not_taken_by_another_encounter(self):
        from battle.battle_encounter import BattleEncounter
        self.rg.special_event = {"id": GREYMON, "encounter": ["DMXW", 1, 1]}
        encounter = BattleEncounter("DMXW", 13, 1, 1, is_special_encounter=True, journey="special")
        self.assertIsNone(encounter.event_id)
        self.assertIsNone(self.rg.special_event)


if __name__ == "__main__":
    unittest.main()
