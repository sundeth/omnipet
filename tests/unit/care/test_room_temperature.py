"""The room's temperature and its AC (2026-12-18; the DinoKun's Temperature,
owner D16; the AC in the Sleep scene, owner 2026-12-18): utils.room_temperature.

One room for the party. With the AC off it warms a rate of 0-3 degrees an
hour (a new one each hour), with it on a degree cooler every 10 minutes down
to 10; nothing moves while every Digimon that feels it sleeps. A Digimon
whose module shows Temperature is uncomfortable at or past its module's hot
and cold (32 and 12 unless the module says, the owner's unit, 2026-12-21; the
AC switched off while too cold puts the room back at 25): awake, it calls, one care mistake after the call's minutes, sick
after an hour; comfortable again, both start over. GamePet and the Android
copy share the rules; the checkpoint carries the room.
"""
import os
import random
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT / 'src', ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
from core import game_globals, runtime_globals  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from services.android_offline import OfflineWorld  # noqa: E402
from utils import room_temperature as rt  # noqa: E402

sys.path.insert(0, str(ROOT / 'tests' / 'unit' / 'android'))
from test_android_offline import module, snapshot, species  # noqa: E402

STATS = "Age,Weight,Hunger,Temperature,Effort"


def kun_module(**overrides):
    data = dict(visible_stats=STATS, care_temperature_hot=28, care_temperature_cold=18,
                care_temperature_mistake_time=10, care_temperature_sick_time=60, heal_doses=1)
    data.update(overrides)
    return module(**data)


def room(temp=25, ac=False, rate=0, left=0):
    return {"temp": temp, "ac": ac, "rate": rate, "left": left, "heat": 0.0}


def feeler(stage=3, state="idle", mod="kun"):
    return SimpleNamespace(stage=stage, state=state, module=mod)


class Room(unittest.TestCase):
    def test_a_new_room_and_an_old_save(self):
        self.assertEqual(rt.ensure(None)["temp"], 25)
        old = {}
        self.assertIs(rt.ensure(old), old, "filled in place")
        self.assertEqual((old["temp"], old["ac"]), (25, False))
        self.assertEqual(rt.text(old), "25°C")
        self.assertEqual(rt.text(old, ""), "25C")

    def test_it_warms_by_the_hours_rate(self):
        r = room(rate=2, left=60)
        rt.advance(r, 60, True, random.Random(1))
        self.assertEqual(r["temp"], 27)
        # Each hour draws a rate of 0-3
        rates = set()
        rng = random.Random(3)
        r = room(left=0)
        for _ in range(40):
            r["temp"], r["heat"] = 25, 0.0
            rt.advance(r, 60, True, rng)
            rates.add(r["rate"])
            self.assertEqual(r["temp"], 25 + r["rate"])
        self.assertEqual(rates, {0, 1, 2, 3})
        r = room(temp=39, rate=3, left=600)
        rt.advance(r, 600, True, rng)
        self.assertEqual(r["temp"], rt.CEILING)

    def test_the_rates_are_the_rooms_own(self):
        # The open game and the Android copy draw from different random
        # streams: a room and its copy still warm alike (2026-12-22)
        r = room(temp=31, left=0)
        rt.ensure(r)
        copy = dict(r)
        rt.advance(r, 300, True, random.Random(1))
        rt.advance(copy, 300, True, random.Random(2))
        self.assertEqual(r, copy)
        # An old save's room (no seed) takes the same one on both sides
        old_a, old_b = room(temp=30), room(temp=30)
        self.assertEqual(rt.ensure(old_a)["seed"], rt.ensure(old_b)["seed"])

    def test_the_ac_cools_a_degree_every_ten_minutes(self):
        r = room(temp=30, ac=True)
        rt.advance(r, 25, True, random.Random(1))
        self.assertEqual(r["temp"], 28)
        rt.advance(r, 1000, True, random.Random(1))
        self.assertEqual(r["temp"], rt.FLOOR, "left on, it chills the room")
        self.assertTrue(rt.set_ac(r, False))
        self.assertFalse(rt.set_ac(r, False))
        self.assertEqual(r["heat"], 0.0)

    def test_the_ac_off_while_too_cold_is_25_at_once(self):
        r = room(temp=12, ac=True)
        self.assertTrue(rt.set_ac(r, False, "cold"))
        self.assertEqual((r["temp"], r["ac"]), (25, False))
        # Comfortable, it only stops cooling; switched on, it jumps nowhere
        r = room(temp=13, ac=True)
        rt.set_ac(r, False, "")
        self.assertEqual(r["temp"], 13)
        for temp, feel in ((32, "hot"), (12, "cold")):
            r = room(temp=temp)
            rt.set_ac(r, True, feel)
            self.assertEqual(r["temp"], temp)

    def test_nothing_moves_asleep(self):
        r = room(temp=30, ac=True)
        self.assertFalse(rt.advance(r, 100, False, random.Random(1)))
        self.assertEqual(r["temp"], 30)

    def test_only_the_first_that_feels_it_moves_it(self):
        mods = {"kun": kun_module(), "dmc": module(visible_stats="Hunger")}
        a, b, other = feeler(), feeler(), feeler(mod="dmc")
        egg = feeler(stage=0)
        party = [other, egg, a, b]
        self.assertEqual(rt.feeling(party, mods.get), [a, b])
        r = room(temp=30, ac=True)
        self.assertFalse(rt.minute(b, party, mods.get, r, 10, random.Random(1)))
        self.assertFalse(rt.minute(other, party, mods.get, r, 10, random.Random(1)))
        self.assertTrue(rt.minute(a, party, mods.get, r, 10, random.Random(1)))
        self.assertEqual(r["temp"], 29)
        a.state = b.state = "nap"
        self.assertFalse(rt.minute(a, party, mods.get, r, 10, random.Random(1)), "all asleep")
        self.assertFalse(rt.in_use([other, egg], mods.get))


class Feeling(unittest.TestCase):
    def test_hot_and_cold_by_the_module(self):
        mod = kun_module()
        p = feeler()
        self.assertEqual([rt.feels(p, mod, room(t)) for t in (17, 18, 19, 27, 28, 35)],
                         ["cold", "cold", "", "", "hot", "hot"])
        self.assertEqual(rt.feels(p, kun_module(care_temperature_hot=31), room(30)), "")
        self.assertEqual(rt.feels(p, module(visible_stats="Hunger"), room(35)), "", "it does not feel the room")

    def test_the_games_own_limits_are_the_devices(self):
        mod = SimpleNamespace(visible_stats=STATS)
        self.assertEqual([rt.feels(feeler(), mod, room(t)) for t in (11, 12, 13, 25, 31, 32, 33)],
                         ["cold", "cold", "", "", "", "hot", "hot"])

    def test_a_call_one_mistake_then_sick(self):
        mod = kun_module()
        p = feeler()
        r = room(31)
        results = [rt.tick(p, mod, r, False) for _ in range(70)]
        self.assertEqual([k for k, (m, _s) in enumerate(results) if m], [9], "one mistake, at 10 minutes")
        self.assertEqual([k for k, (_m, s) in enumerate(results) if s], [59], "sick at an hour")
        self.assertFalse(rt.calling(p, mod, r), "the call ends at the mistake")

    def test_asleep_it_waits_comfortable_it_starts_over(self):
        mod = kun_module()
        p = feeler()
        r = room(15)
        for _ in range(5):
            rt.tick(p, mod, r, False)
        self.assertTrue(rt.calling(p, mod, r))
        for _ in range(30):
            rt.tick(p, mod, r, True)
        self.assertEqual((p.temperature_mistake_timer, p.temperature_minutes), (5, 5))
        r["temp"] = 22
        rt.tick(p, mod, r, False)
        self.assertEqual((p.temperature_mistake_timer, p.temperature_minutes), (0, 0))
        self.assertFalse(rt.calling(p, mod, r))


class Pets(unittest.TestCase):
    def setUp(self):
        for target, value in (('game_console', SimpleNamespace(log=lambda *_: None)),
                              ('game_sound', SimpleNamespace(play=lambda *_: None))):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)

    def kun(self, mod, **overrides):
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(GamePet, 'load_sprite'), patch.object(GamePet, 'begin_position'):
            # Hunger and Strength that last: only the room costs mistakes
            p = GamePet(species(hunger_loss=100000, strength_loss=100000))
        p.hunger = p.strength = 4
        p.x = p.y = 0
        p.__dict__.update(overrides)
        return p

    def test_it_calls_then_a_mistake_then_sick(self):
        mod = kun_module()
        p = self.kun(mod, _cd_poop=9999)
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(game_globals, 'room', room(31)):
            self.assertTrue(p.call_sign())
            for _ in range(60):
                p.update_care_mistakes()
            self.assertEqual(p.mistakes, 1)
            self.assertEqual(p.mistake_kinds.get("temperature"), 1)
            self.assertTrue(p.sick)
        q = self.kun(module(visible_stats="Hunger"), _cd_poop=9999)
        with patch('models.game_pet.get_module', return_value=module(visible_stats="Hunger")), \
                patch.object(game_globals, 'room', room(31)):
            self.assertFalse(q.call_sign())

    def test_the_android_copy_keeps_pace(self):
        mod = kun_module()
        p = self.kun(mod, _cd_poop=9999)
        p.android_id = 'pet1'
        state = snapshot([p])
        start = room(35, ac=True)
        state['room'] = dict(start)
        world = OfflineWorld(state, {'Test': mod})
        mine = dict(start)
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(game_globals, 'room', mine):
            for _ in range(75):
                rt.minute(p, [p], lambda _n: mod, mine, 1, random)
                p.update_care_mistakes()
        world.advance(state['at'] + 75 * 60)
        offline = world.pet_list[0]
        self.assertEqual(world.room["temp"], mine["temp"])
        self.assertEqual(mine["temp"], 35 - 7)
        for field in ('temperature_mistake_timer', 'temperature_minutes', 'mistakes', 'sick'):
            self.assertEqual(getattr(p, field), getattr(offline, field), field)
        self.assertTrue(p.sick)


if __name__ == '__main__':
    unittest.main()
