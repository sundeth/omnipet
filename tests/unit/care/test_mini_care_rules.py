"""The Digimon Mini rules the owner confirmed on 2026-10-31, as engine fields
any module can use:

  care_disturbance_mistake   a sleep disturbance is a care mistake in itself
  care_wake_delay_max        late waking: +1 h per bedtime call ignored or
                             disturbance, -1 h per call answered in time
                             (once a night), to the module's most
                             (utils.sleep_rules; the Android copy too)
  battle_weight_loss_lose    weight lost on a lost battle (default: the win's)
  traited_chance_bonus       points a traited pet adds to a route's chance
  "Stage V and Over 100 Battles"  the Mini's traited egg (more than 100)
  care_flush_blocked_sleeping   flushing is refused while pets sleep
  injury_chance_rule "Care"    the injury chance moves with wins, training,
                              disturbances and proteins (nhoko)

and the DMM data that uses them (skipped where modules/ is absent).
"""
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from core import runtime_globals  # noqa: E402
from models.game_module import _death_save  # noqa: E402,F401  (loads the loader module)
from models.game_pet import GamePet  # noqa: E402
from services.android_pet_rules import AndroidPetRules  # noqa: E402
from utils import evolution_rules, sleep_rules  # noqa: E402

sys.path.insert(0, str(ROOT / 'tests' / 'unit' / 'android'))
from test_android_offline import module, pet  # noqa: E402

MODULES = ROOT / 'modules'


class Quiet(unittest.TestCase):
    def setUp(self):
        for target, value in (('game_console', SimpleNamespace(log=lambda *_: None)),
                              ('game_sound', SimpleNamespace(play=lambda *_: None))):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)


class WakeDelay(Quiet):
    def test_the_wake_time_moves_by_the_delay(self):
        p = SimpleNamespace(wakes="08:00", wake_delay=0)
        self.assertEqual(sleep_rules.wakes(p), "08:00")
        p.wake_delay = 3
        self.assertEqual(sleep_rules.wakes(p), "11:00")
        self.assertEqual(sleep_rules.wakes(SimpleNamespace(wakes="", wake_delay=2)), "")

    def test_later_stops_at_the_most_and_earlier_at_zero(self):
        mini = SimpleNamespace(care_wake_delay_max=6)
        p = SimpleNamespace(wakes="08:00", wake_delay=0)
        for _ in range(9):
            sleep_rules.later(p, mini)
        self.assertEqual((p.wake_delay, sleep_rules.wakes(p)), (6, "14:00"))
        for _ in range(9):
            sleep_rules.earlier(p)
        self.assertEqual(p.wake_delay, 0)

    def test_off_by_default(self):
        p = SimpleNamespace(wakes="08:00", wake_delay=0)
        sleep_rules.later(p, SimpleNamespace())
        self.assertEqual(p.wake_delay, 0)

    def test_a_disturbance_is_a_mistake_and_a_later_wake(self):
        mod = module(care_disturbance_mistake=True, care_wake_delay_max=6, back_to_sleep_time=0,
                     care_disturbance_sickness_count=0)
        p = pet(mod, state="nap", mistakes=0, sleep_disturbances=0, disturbance_penalty=0)
        with patch('models.game_pet.get_module', return_value=mod), patch.object(GamePet, 'set_state'):
            p.check_disturbed_sleep()
        self.assertEqual((p.mistakes, p.wake_delay, p.sleep_disturbances), (1, 1, 1))

    def test_without_the_field_a_disturbance_is_no_mistake(self):
        mod = module(back_to_sleep_time=0, care_disturbance_sickness_count=0)
        p = pet(mod, state="nap", mistakes=0, sleep_disturbances=0, disturbance_penalty=0)
        with patch('models.game_pet.get_module', return_value=mod), patch.object(GamePet, 'set_state'):
            p.check_disturbed_sleep()
        self.assertEqual((p.mistakes, p.wake_delay), (0, 0))

    def test_lights_out_in_time_walks_back_once_a_night(self):
        mod = module(care_wake_delay_max=6, sleep_care_mistake_timer=10)
        p = pet(mod, wake_delay=3, care_sleep_mistake_timer=2)
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(GamePet, 'should_sleep', return_value=True):
            p.answer_bedtime()
            p.answer_bedtime()
        self.assertEqual(p.wake_delay, 2)

    def test_a_call_already_missed_does_not_walk_back(self):
        mod = module(care_wake_delay_max=6, sleep_care_mistake_timer=10)
        p = pet(mod, wake_delay=3, care_sleep_mistake_timer=10)
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(GamePet, 'should_sleep', return_value=True):
            p.answer_bedtime()
        self.assertEqual(p.wake_delay, 3)

    def test_both_copies_read_the_delayed_wake(self):
        for path in ('src/models/game_pet.py', 'src/services/android_pet_rules.py'):
            src = (ROOT / path).read_text(encoding='utf-8')
            body = src[src.index("    def should_sleep(self):"):]
            body = body[:body.index("\n    def ", 10)]
            self.assertIn("sleep_rules.wakes(self)", body, path)
        self.assertIn("sleep_rules.wakes(self)", (ROOT / 'src/services/android_offline.py').read_text(encoding='utf-8'))


class BedtimeLights(Quiet):
    """care_bedtime_lights (File Island): a woken Mini makes no bedtime call
    until it dozes off again, then calls for the lights; one lit up again on
    purpose makes no call that night."""

    def test_the_call_waits(self):
        mini = SimpleNamespace(care_bedtime_lights=True)
        self.assertTrue(sleep_rules.call_held(SimpleNamespace(back_to_sleep=7), mini))
        self.assertTrue(sleep_rules.call_held(SimpleNamespace(back_to_sleep=0, lights_on_tonight=True), mini))
        self.assertFalse(sleep_rules.call_held(SimpleNamespace(back_to_sleep=0, lights_on_tonight=False), mini))
        self.assertFalse(sleep_rules.call_held(SimpleNamespace(back_to_sleep=7), SimpleNamespace()))
        self.assertFalse(sleep_rules.sleeps_in_the_dark(mini))
        self.assertTrue(sleep_rules.sleeps_in_the_dark(SimpleNamespace()))

    def mistakes_after(self, minutes, **fields):
        mod = module(care_bedtime_lights=True, sleep_care_mistake_timer=3, care_wake_delay_max=0)
        p = pet(mod, state="idle", mistakes=0, care_sleep_mistake_timer=0, **fields)
        with patch('models.game_pet.get_module', return_value=mod),                 patch.object(GamePet, 'should_sleep', return_value=True):
            for _ in range(minutes):
                p.update_care_mistakes()
                if p.back_to_sleep > 0:
                    p.back_to_sleep -= 1
        return p.mistakes

    def test_a_woken_mini_calls_after_it_dozes_off(self):
        self.assertEqual(self.mistakes_after(12, back_to_sleep=10), 0)
        self.assertEqual(self.mistakes_after(13, back_to_sleep=10), 1)

    def test_lights_on_by_choice_is_no_mistake(self):
        self.assertEqual(self.mistakes_after(60, back_to_sleep=10, lights_on_tonight=True), 0)

    def test_both_copies_honour_it(self):
        for path in ('src/models/game_pet.py', 'src/services/android_pet_rules.py'):
            self.assertIn("sleep_rules.call_held(self, module)", (ROOT / path).read_text(encoding='utf-8'), path)
        for path in ('src/models/game_pet.py', 'src/services/android_offline.py'):
            self.assertIn("sleep_rules.sleeps_in_the_dark(", (ROOT / path).read_text(encoding='utf-8'), path)


class AilmentClockAsleep(Quiet):
    def test_the_minis_clock_runs_through_sleep(self):
        for flag, expected in ((True, 1), (False, 0)):
            mod = module(care_ailment_timer_while_sleeping=flag, sleep_care_mistake_timer=3)
            p = pet(mod, state="idle", sick=1, sick_untreated_minutes=0, care_sleep_mistake_timer=3)
            from utils import ailments
            timer = ailments.TIMERS["sick"]
            setattr(p, timer, 0)
            with patch('models.game_pet.get_module', return_value=mod),                     patch.object(GamePet, 'should_sleep', return_value=True),                     patch('utils.ailments.doses', return_value=1):
                p.update_care_mistakes()
            self.assertEqual(getattr(p, timer), expected, flag)

    def test_and_while_napping_in_both_copies(self):
        for path in ('src/models/game_pet.py', 'src/services/android_offline.py'):
            src = (ROOT / path).read_text(encoding='utf-8')
            self.assertIn("ailments.tick_timers(self, False)", src, path)


class BattleWeight(Quiet):
    def weight_after(self, won, **fields):
        mod = module(battle_cost_type="Nothing", battle_cost_amount=0, **fields)
        p = pet(mod, weight=20, stage=4)
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(GamePet, 'update_99g_effect'):
            p._deduct_battle_cost(won)
        return p.weight

    def test_a_loss_sheds_its_own_amount(self):
        self.assertEqual(self.weight_after(True, battle_weight_loss=1, battle_weight_loss_lose=0), 19)
        self.assertEqual(self.weight_after(False, battle_weight_loss=1, battle_weight_loss_lose=0), 20)

    def test_without_it_a_loss_sheds_the_wins(self):
        self.assertEqual(self.weight_after(False, battle_weight_loss=4), 16)


class InjuryChance(Quiet):
    def moved(self, rule, *events):
        mod = module(injury_chance_step=1, injury_chance_rule=rule)
        p = pet(mod, injury_probability=10, injury_chance_offset=0)
        with patch('models.game_pet.get_module', return_value=mod):
            for event in events:
                p.move_injury_chance(event)
        return p.injury_chance()

    def test_the_minis_care_rule(self):
        self.assertEqual(self.moved("Care", "protein", "disturbance"), 12)
        self.assertEqual(self.moved("Care", "training", "win"), 8)
        self.assertEqual(self.moved("Care", "loss"), 10)

    def test_the_ics_battle_rule_is_the_default(self):
        self.assertEqual(self.moved("Battle Result", "win", "loss", "loss"), 11)
        self.assertEqual(self.moved("Battle Result", "training", "protein"), 10)

    def test_it_stays_between_0_and_100(self):
        self.assertEqual(self.moved("Care", *["win"] * 15), 0)

    def test_the_events_reach_it(self):
        src = (ROOT / 'src/models/game_pet.py').read_text(encoding='utf-8')
        for event in ("protein", "disturbance", "training"):
            self.assertIn('self.move_injury_chance("%s")' % event, src)


class TraitedChance(unittest.TestCase):
    def test_a_traited_pet_adds_the_bonus(self):
        mini = SimpleNamespace(traited_chance_bonus=10)
        route = {"to": "MetalGreymon", "chance": 80}
        self.assertEqual(evolution_rules.route_chance(route, SimpleNamespace(traited=True), mini), 90)
        self.assertEqual(evolution_rules.route_chance(route, SimpleNamespace(traited=False), mini), 80)
        self.assertEqual(evolution_rules.route_chance({"chance": 95}, SimpleNamespace(traited=True), mini), 100)
        self.assertEqual(evolution_rules.route_chance({"chance": 0}, SimpleNamespace(traited=True), mini), 0)
        self.assertEqual(evolution_rules.route_chance(route, SimpleNamespace(traited=True), SimpleNamespace()), 80)

    def test_both_copies_roll_it(self):
        for path in ('src/models/game_pet.py', 'src/services/android_pet_rules.py'):
            self.assertIn("evolution_rules.route_chance(evo, self, module_obj)",
                          (ROOT / path).read_text(encoding='utf-8'), path)


class TraitedEgg(Quiet):
    def granted(self, rule, battles):
        mod = module(traited_egg_rule=rule)
        p = pet(mod, stage=5, battles=battles)
        granted = []
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(GamePet, '_grant_traited_egg', lambda self: granted.append(1)):
            p.set_traited_egg()
        return bool(granted)

    def test_the_twin_wants_100_or_more_the_mini_more_than_100(self):
        self.assertTrue(self.granted("Stage V and Battles", 100))
        self.assertFalse(self.granted("Stage V and Over 100 Battles", 100))
        self.assertTrue(self.granted("Stage V and Over 100 Battles", 101))

    def test_the_android_copy_knows_the_rule(self):
        src = (ROOT / 'src/services/android_pet_rules.py').read_text(encoding='utf-8')
        self.assertIn('"Stage V and Over 100 Battles"', src)


class Flush(unittest.TestCase):
    def can_flush(self, *pets):
        from scenes.scene_maingame import SceneMainGame
        mods = {"MINI": SimpleNamespace(care_flush_blocked_sleeping=True),
                "IC": SimpleNamespace(care_flush_blocked_sleeping=False)}
        party = [SimpleNamespace(state=state, module=m) for state, m in pets]
        with patch('scenes.scene_maingame.game_globals', SimpleNamespace(pet_list=party)), \
                patch('scenes.scene_maingame.get_module', side_effect=mods.get):
            return SceneMainGame._can_flush()

    def test_a_sleeping_mini_refuses_the_flush(self):
        self.assertFalse(self.can_flush(("nap", "MINI")))
        self.assertTrue(self.can_flush(("idle", "MINI")))

    def test_a_module_that_does_not_refuse_allows_it(self):
        self.assertTrue(self.can_flush(("nap", "IC")))
        self.assertTrue(self.can_flush(("nap", "MINI"), ("nap", "IC")))

    def test_an_awake_pet_in_the_party_allows_it(self):
        self.assertTrue(self.can_flush(("nap", "MINI"), ("idle", "MINI")))


@unittest.skipUnless((MODULES / 'DMM' / 'monster.json').exists(), "modules/ is gitignored")
class DmmData(unittest.TestCase):
    def setUp(self):
        self.module = json.loads((MODULES / 'DMM' / 'module.json').read_text(encoding='utf-8-sig'))
        self.monsters = json.loads((MODULES / 'DMM' / 'monster.json').read_text(encoding='utf-8-sig'))['monster']

    def test_the_owners_answers(self):
        m = self.module
        self.assertFalse(m["battle_keep_counts_on_evolution"])
        self.assertEqual((m["battle_weight_loss"], m["battle_weight_loss_lose"]), (1, 0))
        self.assertTrue(m["care_disturbance_mistake"])
        self.assertTrue(m["care_flush_blocked_sleeping"])
        self.assertEqual((m["injury_chance_rule"], m["injury_chance_step"], m["care_protein_penalty"]),
                         ("Care", 1, 0))
        # File Island's care rules (dmm_file_island_care_20261031.py)
        self.assertEqual((m["care_meat_care_mistake_time"], m["care_sleep_care_mistake_timer"],
                          m["care_protein_care_mistake_time"], m["care_back_to_sleep_time"]), (3, 3, 0, 10))
        self.assertTrue(m["care_bedtime_lights"] and m["care_ailment_timer_while_sleeping"])
        self.assertTrue(m["training_uses_battle_cost"])
        self.assertEqual((m["battle_cost_type"], m["battle_cost_amount"]), ("Hunger", 0))
        self.assertEqual(m["care_wake_delay_max"], 6)
        self.assertEqual(m["traited_chance_bonus"], 10)
        self.assertEqual(m["traited_egg_rule"], "Stage V and Over 100 Battles")

    def test_every_child_falls_back_to_its_failed_evolution(self):
        fallback = {1: "Numemon", 2: "Sukamon"}
        for x in self.monsters:
            if x["version"] in fallback and x["stage"] == 3:
                with self.subTest(name=x["name"]):
                    # Its cutscene (the dud's) is no requirement.
                    last = {k: v for k, v in x["evolve"][-1].items() if k not in ("cutscene", "music")}
                    self.assertEqual(last, {"to": fallback[x["version"]]})


if __name__ == '__main__':
    unittest.main()
