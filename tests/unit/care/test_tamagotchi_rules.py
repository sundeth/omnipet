"""The original Tamagotchi's care rules (2026-12-20), shared by any module:
Discipline (utils.discipline), mistakes counted over the life, calls that
repeat while a meter stays empty, a form that falls sick by itself, and old
age. Each expected number was measured on the device's own program
(utilities/TAMAGOTCHI/mechanics_classic.md, 1.3b). GamePet and the Android
copy share the rules.
"""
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
for path in (ROOT / 'src', ROOT, ROOT / 'tests' / 'unit' / 'android'):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
from core import pet_stats, runtime_globals  # noqa: E402
from models.game_item import GameItem  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from services.android_offline import OfflineWorld  # noqa: E402
from utils import ailments, care_rules, discipline, evolution_rules, lifespan_rules, need_meters  # noqa: E402
from test_android_offline import module, snapshot, species  # noqa: E402

STATS = "Age,Weight,Hunger,Happiness,Discipline"


def chi_module(**overrides):
    data = dict(visible_stats=STATS, care_happiness_max=4, care_thirst_max=4, care_happiness_mistake_time=14,
                care_thirst_mistake_time=0, death_happiness_timer=720, death_thirst_timer=0,
                meat_care_mistake_time=14, death_hunger_timer=720, meat_weight_gain=1, protein_weight_gain=0,
                meat_hunger_gain=1, can_eat_sleeping=False, overfeed_timer=0, care_call_repeats=True,
                care_needs_aging=True, death_aged_mistakes=5, count_evolution_while_ill=False,
                care_happiness_needs_win=True, care_discipline_call_time=14, care_discipline_step=25,
                death_max_sicknesses=3, death_sick_timer=353, strength_max=0, reliability_becoming_full=0)
    data.update(overrides)
    return module(**data)


def marutchi(**overrides):
    data = dict(stage=2, hunger_loss=50, happiness_loss=60, strength_loss=0, time=1380, poop_timer=180,
                sickness_time=990, heal_doses=2, discipline_drops=6, discipline_start=0, min_weight=10)
    data.update(overrides)
    return species('Marutchi', **data)


class Quiet(unittest.TestCase):
    def setUp(self):
        for target, value in (('game_console', SimpleNamespace(log=lambda *_: None)),
                              ('game_sound', SimpleNamespace(play=lambda *_: None))):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)

    def pet(self, mod, data=None, **overrides):
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(GamePet, 'load_sprite'), patch.object(GamePet, 'begin_position'):
            p = GamePet(data or marutchi())
        p.android_id = 'pet1'
        p.hunger = p.happiness = 4
        p.x = p.y = 0
        p.__dict__.update(overrides)
        return p

    def on(self, mod):
        return patch('models.game_pet.get_module', return_value=mod)


class Thoughts(unittest.TestCase):
    """What makes it misbehave (the ROM study's timeline, checked on it)."""

    def calls(self, percent, checks=32, scolded=False):
        mod = chi_module()
        p = SimpleNamespace(stage=2, discipline=percent, discipline_drops=6, _cd_discipline=6,
                            discipline_carry=0, misbehaving=0, discipline_mistakes=0)
        calls = 0
        for _ in range(checks):
            if discipline.point_lost(p, mod, 6):
                calls += 1
                if scolded:
                    discipline.scold(p, mod)
                p.misbehaving = 0
        return calls, p.discipline

    def test_how_often(self):
        self.assertEqual(self.calls(0)[0], 30)         # all but one thought in 16
        self.assertEqual(self.calls(50)[0], 14)
        self.assertEqual(self.calls(75)[0], 6)
        self.assertEqual(self.calls(100)[0], 0)

    def test_four_scoldings_fill_it(self):
        calls, level = self.calls(0, checks=40, scolded=True)
        self.assertEqual((calls, level), (4, 100))

    def test_six_hearts_a_thought(self):
        mod = chi_module()
        p = SimpleNamespace(discipline=0, discipline_drops=6, _cd_discipline=6, discipline_carry=0, misbehaving=0)
        self.assertFalse(discipline.point_lost(p, mod, 5))
        self.assertTrue(discipline.point_lost(p, mod, 1))
        self.assertEqual((p.misbehaving, p._cd_discipline), (14, 6))

    def test_only_where_the_module_shows_it(self):
        p = SimpleNamespace(discipline=0, discipline_drops=1, _cd_discipline=1, discipline_carry=0, misbehaving=0)
        self.assertFalse(discipline.point_lost(p, chi_module(visible_stats="Hunger,Happiness"), 3))
        self.assertFalse(discipline.point_lost(p, chi_module(care_discipline_call_time=0), 3))
        p.discipline_drops = 0                          # Babytchi, Mametchi: never
        self.assertFalse(discipline.point_lost(p, chi_module(), 3))

    def test_fourteen_minutes_then_a_discipline_mistake(self):
        mod = chi_module()
        p = SimpleNamespace(misbehaving=14, discipline_mistakes=2)
        self.assertFalse(any(discipline.tick(p, mod, sleeping=False) for _ in range(13)))
        self.assertFalse(discipline.tick(p, mod, sleeping=True))
        self.assertTrue(discipline.tick(p, mod, sleeping=False))
        self.assertEqual((p.misbehaving, p.discipline_mistakes), (0, 3))
        self.assertFalse(discipline.tick(p, mod, sleeping=False))

    def test_scolding(self):
        mod = chi_module()
        p = SimpleNamespace(misbehaving=9, discipline=50)
        self.assertTrue(discipline.scold(p, mod))
        self.assertEqual((p.misbehaving, p.discipline), (0, 75))
        self.assertFalse(discipline.scold(p, mod))      # for nothing
        self.assertEqual(p.discipline, 75)

    def test_a_new_form_starts_from_its_own(self):
        p = SimpleNamespace(discipline=100, discipline_mistakes=1, misbehaving=3, _cd_discipline=2)
        discipline.read_form(p, {"discipline_drops": 7, "discipline_start": 50})
        discipline.reset_form(p)
        self.assertEqual((p.discipline, p.discipline_mistakes, p.misbehaving, p._cd_discipline), (50, 1, 0, 7))
        discipline.read_form(p, {})
        discipline.reset_form(p)
        self.assertEqual((p.discipline, p._cd_discipline), (50, 0))


class LifeMistakes(Quiet):
    def test_no_evolution_clears_them(self):
        mod = chi_module()
        p = self.pet(mod)
        with self.on(mod):
            p.add_care_mistake("hunger")
            p.add_care_mistake("happiness")
            p.discipline_mistakes = 1
            p.reset_variables()
        self.assertEqual((p.mistakes, p.life_mistakes, p.discipline_mistakes), (0, 2, 1))

    def test_the_routes_read_them(self):
        p = SimpleNamespace(life_mistakes=3, discipline_mistakes=1, mistakes=0)
        fail = lambda evo: evolution_rules.extra_criteria_fail(p, evo, 0)
        self.assertFalse(fail({"to": "Kuchipatchi", "life_mistakes": [3, 999999], "discipline_mistakes": [0, 1]}))
        self.assertTrue(fail({"to": "Mametchi", "life_mistakes": [0, 2]}))
        self.assertTrue(fail({"to": "Nyorotchi", "discipline_mistakes": [2, 3]}))
        self.assertFalse(fail({"to": "Marutchi"}))

    def test_an_old_save_starts_at_its_forms(self):
        state = {"mistakes": 2}
        care_rules.migrate_life(state)
        self.assertEqual(state["life_mistakes"], 2)
        src = (ROOT / 'src' / 'models' / 'game_pet.py').read_text(encoding='utf-8')
        self.assertEqual(src.count("care_rules.migrate_life(self.__dict__)"), 3)


class Calls(Quiet):
    def empty(self, mod, minutes=240, **overrides):
        """The minutes an emptied Hunger's mistakes come at."""
        p = self.pet(mod, hunger=0, _cd_hunger=50, _cd_poop=0, sickness_time=0, discipline_drops=0, happiness_loss=0)
        p.__dict__.update(overrides)
        at, seen = [], 0
        with self.on(mod), patch.object(GamePet, 'should_sleep', return_value=False):
            for minute in range(1, minutes + 1):
                p.update_needs(1)
                p.update_care_mistakes()
                if p.mistakes != seen:
                    seen = p.mistakes
                    at.append(minute)
        return at

    def test_an_empty_heart_calls_again(self):
        # On the device: 14, 64, 114, 164, 214 for Marutchi's 50 minutes
        self.assertEqual(self.empty(chi_module()), [14, 63, 113, 163, 213])
        self.assertEqual(self.empty(chi_module(care_call_repeats=False)), [14])

    def test_a_heart_of_less_than_the_call_costs_nothing_more(self):
        # The "oldie strat": an old pet's hearts drain faster than its calls run
        self.assertEqual(self.empty(chi_module(), _cd_hunger=12, hunger_loss=12), [])

    def test_the_need_meters_too(self):
        mod = chi_module()
        p = SimpleNamespace(stage=2, happiness=0, happiness_loss=60, _cd_happiness=60, happiness_mistake_timer=14)
        self.assertEqual(need_meters.drain(p, mod, 60, False), 0)
        self.assertEqual(p.happiness_mistake_timer, 0)
        p.happiness = 2
        self.assertEqual(need_meters.drain(p, mod, 60, False), 1)


class Misbehaving(Quiet):
    def test_it_refuses_its_meal_and_to_play_but_not_a_treat(self):
        mod = chi_module()
        p = self.pet(mod, hunger=2, happiness=2, misbehaving=14)
        with self.on(mod):
            self.assertTrue(p.call_sign())
            self.assertFalse(p.can_train())
            self.assertEqual(p.battle_block_reason(), "misbehaving")
            self.assertFalse(p.set_eating("hunger", 1))
            self.assertEqual((p.hunger, p.state, p.misbehaving), (2, "nope", 14))
            self.assertTrue(p.set_eating("happiness", 1))
            self.assertTrue(p.scold())
            self.assertEqual((p.discipline, p.state), (25, "angry"))
            self.assertFalse(p.call_sign())
            self.assertTrue(p.can_train())
            self.assertTrue(p.set_eating("hunger", 1))

    def test_a_scolding_for_nothing_changes_nothing(self):
        mod = chi_module()
        p = self.pet(mod)
        with self.on(mod):
            self.assertFalse(p.scold())
        self.assertEqual((p.discipline, p.happiness, p.mistakes, p.state), (0, 4, 0, "angry"))

    def test_the_snack_is_never_refused(self):
        mod = chi_module()
        p = self.pet(mod, happiness=4)
        with self.on(mod):
            self.assertFalse(p.set_eating("happiness", 1))
            self.assertTrue(p.set_eating("happiness", 1, never_refused=True))
        self.assertEqual(p.happiness, 4)
        other = chi_module(visible_stats="Hunger")
        q = self.pet(other)
        with self.on(other):
            self.assertFalse(q.set_eating("happiness", 1, never_refused=True))
        self.assertFalse(GameItem(id="", name="", description="", sprite_name="", module="", effect="", status="",
                                  amount=1, boost_time=0, component_item="").never_refused)


class Health(Quiet):
    def test_it_falls_sick_by_itself(self):
        p = SimpleNamespace(stage=2, sickness_time=45, _cd_sickness=45, sick=0, injury=0, heal_doses=2)
        self.assertFalse(any(ailments.tick_sickness(p, False) for _ in range(44)))
        self.assertFalse(ailments.tick_sickness(p, True))           # asleep
        self.assertTrue(ailments.tick_sickness(p, False))
        p._cd_sickness, p.sick = 3, 2                               # ill: its clock waits at the top
        ailments.tick_sickness(p, False)
        self.assertEqual(p._cd_sickness, 45)
        p.sickness_time = 0
        self.assertFalse(any(ailments.tick_sickness(p, False) for _ in range(99)))

    def test_the_third_sickness_kills(self):
        mod = chi_module()
        p = self.pet(mod, marutchi(sickness_time=10), _cd_poop=0)
        with self.on(mod), patch.object(GamePet, 'should_sleep', return_value=False):
            deaths = []
            for _ in range(30):
                p.update_care_mistakes()
                p.sick = 0                                          # cured at once
                deaths.append(p.check_death_conditions())
        self.assertEqual(deaths.index(True), 29)

    def test_the_evolution_timer_stops_while_ill(self):
        p = SimpleNamespace(sick=1, injury=0)
        self.assertFalse(care_rules.evolution_counts(p, chi_module()))
        self.assertTrue(care_rules.evolution_counts(p, module()))
        p.sick = 0
        self.assertTrue(care_rules.evolution_counts(p, chi_module()))


class OldAge(Quiet):
    def old(self, **overrides):
        data = dict(stage=4, time=4095, _evol_minutes=4095, evolve=[], needs_aged=0)
        data.update(overrides)
        return SimpleNamespace(**data)

    def test_hearts_a_quarter_shorter_by_the_day(self):
        # Mametchi's hunger on the device
        p, mod = self.old(), chi_module()
        seen = []
        for _ in range(12):
            seen.append(lifespan_rules.aged(p, 81))
            lifespan_rules.new_days(p, mod)
        self.assertEqual(seen, [81, 61, 46, 35, 27, 21, 16, 12, 9, 7, 6, 5])

    def test_only_a_last_form_past_its_time(self):
        mod = chi_module()
        for pet, m in ((self.old(_evol_minutes=4000), mod), (self.old(evolve=[{"to": "Bill"}]), mod),
                       (self.old(time=0), mod), (self.old(), chi_module(care_needs_aging=False))):
            lifespan_rules.new_days(pet, m)
            self.assertEqual(pet.needs_aged, 0)

    def test_five_mistakes_made_then_kill(self):
        mod = chi_module()
        p = self.pet(mod, marutchi(stage=4, time=100), mistakes=0)
        with self.on(mod):
            for _ in range(9):
                p.add_care_mistake("hunger")
            self.assertFalse(p.check_death_conditions())            # still young: none counts
            p._evol_minutes = 100
            for _ in range(4):
                p.add_care_mistake("hunger")
            self.assertFalse(p.check_death_conditions())
            p.add_care_mistake("hunger")
            self.assertEqual((p.aged_mistakes, p.life_mistakes), (5, 14))
            self.assertTrue(p.check_death_conditions())
        self.assertFalse(care_rules.mistakes_kill(p, chi_module(death_aged_mistakes=0)))


class Cheer(Quiet):
    def test_only_a_won_game(self):
        mod = chi_module()
        p = SimpleNamespace(happiness=1)
        self.assertFalse(need_meters.train(p, mod, won=False))
        self.assertTrue(need_meters.train(p, mod, won=True))
        self.assertTrue(need_meters.train(p, chi_module(care_happiness_needs_win=False), won=False))


class Offline(Quiet):
    """The Android copy lives the same days."""
    FIELDS = ("hunger", "happiness", "mistakes", "life_mistakes", "discipline", "discipline_mistakes", "misbehaving",
              "_cd_discipline", "discipline_carry", "_cd_sickness", "sick", "sick_total", "needs_aged",
              "aged_mistakes", "_evol_minutes", "care_food_mistake_timer", "happiness_mistake_timer")

    def test_a_neglected_day(self):
        mod = chi_module(death_hunger_timer=0, death_happiness_timer=0, death_sick_timer=0, death_max_sicknesses=0,
                         death_aged_mistakes=0)
        for data in (marutchi(sickness_time=200), marutchi(stage=4, time=30, hunger_loss=45, happiness_loss=50)):
            p = self.pet(mod, data, _cd_poop=0)
            start = datetime(2026, 9, 12, 12)
            state = snapshot([p], at=start.timestamp())
            world = OfflineWorld(state, {'Test': mod}).advance((start + timedelta(hours=10)).timestamp())
            with self.on(mod), patch.object(GamePet, 'should_sleep', return_value=False):
                for _ in range(600):
                    if care_rules.evolution_counts(p, mod):
                        p._evol_minutes += 1
                    p.update_needs(1)
                    p.update_care_mistakes()
            offline = world.pet_list[0]
            self.assertGreater(p.discipline_mistakes, 0)
            self.assertEqual({f: getattr(offline, f) for f in self.FIELDS},
                             {f: getattr(p, f) for f in self.FIELDS})

    def test_midnights_age_it(self):
        mod = chi_module(death_hunger_timer=0, death_happiness_timer=0, death_max_sicknesses=0, death_sick_timer=0,
                         death_aged_mistakes=0)
        p = self.pet(mod, marutchi(stage=4, time=30), _cd_poop=0)
        start = datetime(2026, 9, 12, 12)
        world = OfflineWorld(snapshot([p], at=start.timestamp()), {'Test': mod})
        world.advance((start + timedelta(hours=37)).timestamp())
        self.assertEqual(world.pet_list[0].needs_aged, 2)

    def test_a_checkpoint_from_before(self):
        mod = chi_module()
        p = self.pet(mod)
        state = snapshot([p])
        for key in ("discipline", "discipline_drops", "discipline_start", "discipline_mistakes", "discipline_carry",
                    "misbehaving", "_cd_discipline", "life_mistakes", "sickness_time", "_cd_sickness",
                    "needs_aged", "aged_mistakes"):
            state['pets'][0].pop(key)
        offline = OfflineWorld(state, {'Test': mod}).advance(state['at'] + 3600).pet_list[0]
        self.assertEqual((offline.discipline, offline.misbehaving, offline.needs_aged), (0, 0, 0))


class Weight(unittest.TestCase):
    def test_ounces(self):
        self.assertEqual(pet_stats.weight_text(12, SimpleNamespace(weight_unit="oz")), "12oz")


if __name__ == "__main__":
    unittest.main()
