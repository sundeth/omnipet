"""The lights (utilities/claude/docs/sleep-lights-plan.md; owner 2026-11-19/20):
each Digimon has its own light, sleeps by its own clock, and what switching
the light does is its device's (utils.sleep_rules):

  sleep_rule        Falls Asleep / Lights Off: asleep (tired) at bedtime, the
                    call asks for the lights; an unanswered call is a care
                    mistake and it then sleeps in the light. Auto (the Vital
                    Bracelets): asleep at its time, no call, no light.
  lights_off_awake  Dark (awake in the dark), Nap (the DM20's 3 h), Freeze
                    (Cold Mode: DMX, PENZ, PEN20, DMVR)
  lights_on_asleep  Sleeps On, Wakes (no mistake), Disturbs (PENC)

and the Android copy, and the module data (skipped where modules/ is absent).
"""
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from core import runtime_globals  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from services.android_offline import OfflineWorld  # noqa: E402
from utils import sleep_rules  # noqa: E402

sys.path.insert(0, str(ROOT / 'tests' / 'unit' / 'android'))
from test_android_offline import module, pet, snapshot  # noqa: E402

MODULES = ROOT / 'modules'
S = sleep_rules


def rules(rule="Falls Asleep", off="Dark", on="Sleeps On", **more):
    return module(sleep_rule=rule, lights_off_awake=off, lights_on_asleep=on, lights_nap_minutes=180,
                  back_to_sleep_time=10, care_disturbance_sickness_count=0, **more)


class Quiet(unittest.TestCase):
    def setUp(self):
        for target, value in (('game_console', SimpleNamespace(log=lambda *_: None)),
                              ('game_sound', SimpleNamespace(play=lambda *_: None))):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)

    def window(self, mod, inside):
        """GamePet in (or out of) its bedtime, with *mod* as its module."""
        for p in (patch('models.game_pet.get_module', return_value=mod),
                  patch.object(GamePet, 'should_sleep', return_value=inside),
                  patch.object(GamePet, 'set_back_to_sleep', lambda self: setattr(self, 'back_to_sleep', 10)),
                  patch.object(GamePet, 'load_sprite')):
            p.start()
            self.addCleanup(p.stop)


class Outcome(unittest.TestCase):
    """What a switch would do, shown before it is done."""

    def p(self, **kw):
        data = dict(state="idle", stage=3, lights_off=False, frozen=False)
        data.update(kw)
        return SimpleNamespace(**data)

    def test_lights_off(self):
        self.assertEqual(S.outcome(self.p(), rules(), True, True), S.SLEEP)
        self.assertEqual(S.outcome(self.p(state="tired"), rules(), True, True), S.SLEEP)
        self.assertEqual(S.outcome(self.p(state="nap"), rules(), True, False), S.SLEEP)
        self.assertEqual(S.outcome(self.p(), rules(off="Dark"), True, False), S.STAYS_DARK)
        self.assertEqual(S.outcome(self.p(), rules(off="Nap"), True, False), S.NAPS)
        self.assertEqual(S.outcome(self.p(), rules(off="Freeze"), True, False), S.FREEZES)
        self.assertEqual(S.outcome(self.p(lights_off=True), rules(), True, True), S.NONE)

    def test_lights_on(self):
        asleep = self.p(state="nap", lights_off=True)
        self.assertEqual(S.outcome(asleep, rules(on="Sleeps On"), False, True), S.SLEEPS_LIT)
        self.assertEqual(S.outcome(asleep, rules(on="Wakes"), False, True), S.WAKES_UP)
        self.assertEqual(S.outcome(asleep, rules(on="Disturbs"), False, True), S.DISTURBED)
        self.assertEqual(S.outcome(self.p(frozen=True, lights_off=True), rules(), False, False), S.THAWS)
        self.assertEqual(S.outcome(self.p(lights_off=True), rules(), False, False), S.LIT)
        self.assertEqual(S.outcome(self.p(), rules(), False, False), S.NONE)

    def test_no_light_no_egg_no_dead(self):
        self.assertEqual(S.outcome(self.p(), rules(rule="Auto"), True, True), S.NONE)
        self.assertEqual(S.outcome(self.p(stage=0), rules(), True, True), S.NONE)
        self.assertEqual(S.outcome(self.p(state="dead"), rules(), True, True), S.NONE)

    def test_unknown_values_fall_back(self):
        mod = SimpleNamespace(sleep_rule="Sometimes", lights_off_awake="Explode", lights_on_asleep=None)
        self.assertEqual((S.rule(mod), S.off_awake(mod), S.on_asleep(mod)), (S.FALLS_ASLEEP, S.DARK, S.SLEEPS_ON))


class Bedtime(Quiet):
    def test_tired_at_bedtime_with_the_light_on(self):
        mod = rules()
        self.window(mod, True)
        p = pet(mod, state="idle")
        p.update_bedtime()
        self.assertEqual(p.state, "tired")

    def test_lights_already_off_sleeps_with_no_call(self):
        mod = rules()
        self.window(mod, True)
        p = pet(mod, state="idle", lights_off=True)
        p.update_bedtime()
        self.assertEqual(p.state, "idle", "no tired look: it falls asleep on the minute")
        p.sleep_at_bedtime()
        self.assertEqual(p.state, "nap")
        self.assertTrue(S.call_held(p, mod))

    def test_vital_bracelet_sleeps_by_itself_with_no_call(self):
        mod = rules(rule="Auto")
        self.window(mod, True)
        p = pet(mod, state="idle")
        p.sleep_at_bedtime()
        self.assertEqual(p.state, "nap")
        self.assertTrue(S.call_held(pet(mod, state="idle"), mod))

    def test_woken_stays_awake_until_back_to_sleep_runs_out(self):
        mod = rules()
        self.window(mod, True)
        p = pet(mod, state="idle", back_to_sleep=5)
        p.update_bedtime()
        self.assertEqual(p.state, "idle")

    def test_bedtime_over_tired_wakes_and_the_dark_lights_up(self):
        mod = rules()
        self.window(mod, False)
        p = pet(mod, state="tired", lights_off=False)
        p._rt_in_window = True
        p.update_bedtime()
        self.assertEqual(p.state, "idle")
        q = pet(mod, state="idle", lights_off=True)
        q._rt_in_window = True
        q.sleep_at_bedtime()
        self.assertFalse(q.lights_off)

    def test_an_unanswered_call_is_one_mistake_then_sleep_in_the_light(self):
        mod = rules(sleep_care_mistake_timer=3)
        self.window(mod, True)
        p = pet(mod, state="tired", mistakes=0)
        for _ in range(6):
            if p.state != "nap":
                p.update_care_mistakes()
        self.assertEqual((p.state, p.mistakes, p.lights_off), ("nap", 1, False))


class Switching(Quiet):
    def test_off_at_bedtime_answers_the_call_and_sleeps(self):
        mod = rules(sleep_care_mistake_timer=3)
        self.window(mod, True)
        p = pet(mod, state="tired", mistakes=0)
        self.assertEqual(p.switch_lights(True), S.SLEEP)
        self.assertEqual((p.state, p.lights_off), ("nap", True))
        self.assertTrue(S.call_held(p, mod))

    def test_off_when_awake(self):
        self.window(rules(), False)
        dark = pet(rules(off="Dark"), state="idle")
        with patch('models.game_pet.get_module', return_value=rules(off="Dark")):
            self.assertEqual(dark.switch_lights(True), S.STAYS_DARK)
        self.assertEqual((dark.state, dark.lights_off), ("idle", True))

    def test_the_dm20_naps_three_hours(self):
        mod = rules(rule="Lights Off", off="Nap", on="Wakes")
        self.window(mod, False)
        p = pet(mod, state="idle")
        now = datetime(2026, 11, 20, 15, 0)
        self.assertEqual(p.switch_lights(True, now=now), S.NAPS)
        self.assertEqual((p.state, p.nap_until), ("nap", now + timedelta(minutes=180)))

    def test_the_dmx_freezes_and_thaws(self):
        mod = rules(rule="Lights Off", off="Freeze", on="Wakes")
        self.window(mod, False)
        p = pet(mod, state="idle", hunger=4)
        self.assertEqual(p.switch_lights(True), S.FREEZES)
        self.assertTrue(p.frozen)
        self.assertTrue(p._is_blocked_by_sleep())
        self.assertEqual(p.switch_lights(False), S.THAWS)
        self.assertFalse(p.frozen or p.lights_off)

    def test_lights_on_while_asleep(self):
        for on, expected, state in (("Sleeps On", S.SLEEPS_LIT, "nap"), ("Wakes", S.WAKES_UP, "idle"),
                                    ("Disturbs", S.DISTURBED, "idle")):
            mod = rules(on=on, care_disturbance_mistake=False, care_wake_delay_max=0)
            self.window(mod, True)
            p = pet(mod, state="nap", lights_off=True, sleep_disturbances=0, disturbance_penalty=0)
            self.assertEqual(p.switch_lights(False), expected, on)
            self.assertEqual(p.state, state, on)
            self.assertEqual(p.sleep_disturbances, 1 if on == "Disturbs" else 0, on)

    def test_woken_by_the_light_on_a_dm20_makes_no_call(self):
        mod = rules(rule="Lights Off", on="Wakes")
        self.window(mod, True)
        p = pet(mod, state="nap", lights_off=True)
        p.switch_lights(False)
        self.assertTrue(S.call_held(p, mod))

    def test_a_night_asleep_refills_dp_on_waking(self):
        mod = rules(on="Wakes")
        self.window(mod, True)
        now = datetime(2026, 11, 20, 7, 0)
        p = pet(mod, state="nap", lights_off=True, dp=0, energy=20, sleep_start_time=now - timedelta(hours=9))
        p.switch_lights(False, now=now)
        self.assertEqual(p.dp, 20)


class Frozen(Quiet):
    def test_the_minutes_pass_a_frozen_pet_by(self):
        mod = rules()
        self.window(mod, False)
        p = pet(mod, state="idle", frozen=True, lights_off=True, _cd_hunger=1, hunger=4)
        p._rt_origin -= 600
        with patch.object(GamePet, 'update_animation'), patch.object(GamePet, 'update_cache'):
            p.update()
        self.assertEqual((p.hunger, p._evol_minutes), (4, 0))


class Android(unittest.TestCase):
    def setUp(self):
        for target, value in (('game_console', SimpleNamespace(log=lambda *_: None)),
                              ('game_sound', SimpleNamespace(play=lambda *_: None))):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)

    def world(self, mod, p, at, hours):
        state = snapshot([p], at=at.timestamp())
        return OfflineWorld(state, {'Test': mod}).advance(state['at'] + hours * 3600)

    def test_lights_off_before_bedtime_sleeps_at_bedtime(self):
        mod = rules()
        p = pet(mod, sleeps='21:00', wakes='07:00', lights_off=True)
        world = self.world(mod, p, datetime(2026, 11, 20, 20, 30), 1)
        self.assertEqual(world.pet_list[0].state, 'nap')
        self.assertEqual(world.pet_list[0].mistakes, 0)

    def test_an_unanswered_call_sleeps_in_the_light(self):
        mod = rules(sleep_care_mistake_timer=20)
        p = pet(mod, sleeps='21:00', wakes='07:00', mistakes=0)
        world = self.world(mod, p, datetime(2026, 11, 20, 20, 50), 1)
        self.assertEqual((world.pet_list[0].state, world.pet_list[0].mistakes), ('nap', 1))

    def test_the_lights_come_on_at_the_wake_time(self):
        mod = rules()
        p = pet(mod, sleeps='21:00', wakes='07:00', state='nap', lights_off=True,
                sleep_start_time=datetime(2026, 11, 20, 21, 0))
        world = self.world(mod, p, datetime(2026, 11, 21, 6, 30), 1)
        self.assertEqual((world.pet_list[0].state, world.pet_list[0].lights_off), ('idle', False))

    def test_frozen_offline(self):
        mod = rules()
        p = pet(mod, sleeps='21:00', wakes='07:00', frozen=True, lights_off=True, _cd_hunger=1)
        world = self.world(mod, p, datetime(2026, 11, 20, 12, 0), 3)
        self.assertEqual((world.pet_list[0].hunger, world.pet_list[0]._evol_minutes), (4, 0))


@unittest.skipUnless(MODULES.is_dir(), "modules/ is not here")
class ModuleData(unittest.TestCase):
    EXPECTED = {
        "DMC": ("Falls Asleep", "Dark", "Sleeps On"), "PENC": ("Falls Asleep", "Dark", "Disturbs"),
        "DM20": ("Lights Off", "Nap", "Wakes"), "DMX": ("Lights Off", "Freeze", "Wakes"),
        "DMVR": ("Lights Off", "Freeze", "Wakes"), "IC": ("Falls Asleep", "Dark", "Sleeps On"),
        "VB": ("Auto", "Dark", "Sleeps On"), "VBE": ("Auto", "Dark", "Sleeps On"),
    }

    def test_every_module_has_valid_values(self):
        for folder in sorted(MODULES.iterdir()):
            path = folder / "module.json"
            if not path.is_file():
                continue
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            self.assertIn(data.get("sleep_rule", S.FALLS_ASLEEP), S.SLEEP_RULES, folder.name)
            self.assertIn(data.get("lights_off_awake", S.DARK), S.OFF_AWAKE, folder.name)
            self.assertIn(data.get("lights_on_asleep", S.SLEEPS_ON), S.ON_ASLEEP, folder.name)
            if folder.name in self.EXPECTED:
                got = (data.get("sleep_rule"), data.get("lights_off_awake"), data.get("lights_on_asleep"))
                self.assertEqual(got, self.EXPECTED[folder.name], folder.name)


if __name__ == "__main__":
    unittest.main()
