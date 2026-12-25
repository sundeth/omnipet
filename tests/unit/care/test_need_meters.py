"""Need meters (owner D16/D17, 2026-12-17; built 2026-12-18): Thirst and
Happiness beside Hunger and Strength, for the DinoKun and any module that
names them in its ``visible_stats`` (utils.need_meters).

Each drains awake by its form's ``<meter>_loss``, calls when empty, costs one
care mistake after ``care_<meter>_mistake_time`` and kills after
``death_<meter>_timer`` awake minutes empty. An item whose status is the meter
is eaten like a food; a Digimon whose module has no such meter refuses it.
Every training adds a point of Happiness where the module shows it. GamePet
and the Android copy share the rules.
"""
import json
import os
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
from core import pet_stats, runtime_globals  # noqa: E402
from models.game_item import GameItem  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from services.android_offline import OfflineWorld  # noqa: E402
from utils import item_effects, need_meters  # noqa: E402

sys.path.insert(0, str(ROOT / 'tests' / 'unit' / 'android'))
from test_android_offline import module, snapshot, species  # noqa: E402

KUN_STATS = "Age,Weight,Hunger,Thirst,Happiness,Effort"


def kun_module(**overrides):
    data = dict(visible_stats=KUN_STATS, care_thirst_max=4, care_happiness_max=4,
                care_thirst_mistake_time=3, care_happiness_mistake_time=3,
                death_thirst_timer=10, death_happiness_timer=0, meat_weight_gain=0, protein_weight_gain=0,
                meat_hunger_gain=1, can_eat_sleeping=True, overfeed_timer=0)
    data.update(overrides)
    return module(**data)


def meter_pet(mod, **overrides):
    data = dict(stage=3, module="DINOKUN", thirst=4, happiness=4, thirst_loss=10,
                happiness_loss=20, _cd_thirst=10, _cd_happiness=20)
    data.update(overrides)
    return SimpleNamespace(**data)


def drink(status="thirst", amount=1):
    return GameItem(id=status, name=status, description="", sprite_name="", module="DINOKUN",
                    effect="status_change", status=status, amount=amount, boost_time=0,
                    component_item="")


class Rules(unittest.TestCase):
    def test_a_module_has_the_meters_it_names(self):
        self.assertEqual(need_meters.meters_of(kun_module()), ["thirst", "happiness"])
        self.assertEqual(need_meters.meters_of(module(visible_stats="Hunger,Thirst")), ["thirst"])
        # A module naming no stats hides nothing else, but has no meters.
        self.assertEqual(need_meters.meters_of(module()), [])
        self.assertEqual(need_meters.meters_of(None), [])

    def test_they_drain_awake_by_the_form(self):
        mod = kun_module()
        p = meter_pet(mod)
        need_meters.drain(p, mod, 25, sleeping=False)
        self.assertEqual((p.thirst, p._cd_thirst), (2, 5))
        self.assertEqual((p.happiness, p._cd_happiness), (3, 15))
        need_meters.drain(p, mod, 60, sleeping=True)
        self.assertEqual((p.thirst, p.happiness), (2, 3))
        need_meters.drain(p, mod, 500, sleeping=False)
        self.assertEqual((p.thirst, p.happiness), (0, 0))

    def test_nothing_drains_without_the_meter_a_loss_or_a_hatch(self):
        p = meter_pet(None)
        need_meters.drain(p, module(), 60, sleeping=False)
        self.assertEqual((p.thirst, p.happiness), (4, 4))
        p = meter_pet(None, thirst_loss=0)
        need_meters.drain(p, module(visible_stats="Thirst"), 60, sleeping=False)
        self.assertEqual(p.thirst, 4)
        egg = meter_pet(None, stage=0)
        need_meters.drain(egg, kun_module(), 60, sleeping=False)
        self.assertEqual(egg.thirst, 4)

    def test_an_empty_meter_calls_then_costs_one_mistake(self):
        mod = kun_module(care_happiness_mistake_time=0)
        p = meter_pet(mod, thirst=0, happiness=0)
        self.assertTrue(need_meters.calling(p, mod))
        fired = [need_meters.tick(p, mod, sleeping=False) for _ in range(5)]
        self.assertEqual(fired, [[], [], ["thirst"], [], []])
        self.assertFalse(need_meters.calling(p, mod))
        self.assertEqual(need_meters.empty(p, mod), ["thirst", "happiness"])
        self.assertEqual(p.thirst_empty_minutes, 5)
        need_meters.tick(p, mod, sleeping=True)
        self.assertEqual(p.thirst_empty_minutes, 5)
        self.assertEqual(need_meters.tick(meter_pet(mod, stage=0, thirst=0), mod, False), [])

    def test_thirst_kills_unhappiness_does_not(self):
        mod = kun_module()
        p = meter_pet(mod, thirst=0, happiness=0)
        for _ in range(9):
            need_meters.tick(p, mod, sleeping=False)
        self.assertEqual(need_meters.death_cause(p, mod), "")
        need_meters.tick(p, mod, sleeping=False)
        self.assertEqual(need_meters.death_cause(p, mod), "thirst")
        self.assertTrue(need_meters.undo(p, "thirst"))
        self.assertEqual((p.thirst_mistake_timer, p.thirst_empty_minutes), (0, 0))
        self.assertFalse(need_meters.undo(p, "hunger"))

    def test_filling(self):
        mod = kun_module(care_happiness_max=6)
        p = meter_pet(mod, thirst=0, happiness=5, thirst_mistake_timer=3, thirst_empty_minutes=7)
        self.assertTrue(need_meters.fill(p, mod, "thirst", 1))
        self.assertEqual((p.thirst, p.thirst_mistake_timer, p.thirst_empty_minutes), (1, 0, 0))
        self.assertTrue(need_meters.fill(p, mod, "happiness", 2))
        self.assertEqual(p.happiness, 6)                       # its top
        self.assertFalse(need_meters.fill(p, mod, "happiness", 1))
        self.assertFalse(need_meters.fill(p, module(), "thirst", 1))

    def test_training_cheers_up_where_happiness_shows(self):
        mod = kun_module()
        p = meter_pet(mod, happiness=1)
        self.assertTrue(need_meters.train(p, mod))
        self.assertEqual(p.happiness, 2)
        q = meter_pet(None, happiness=1)
        self.assertFalse(need_meters.train(q, module(visible_stats="Hunger,Thirst")))
        self.assertEqual(q.happiness, 1)

    def test_an_old_save_starts_every_field(self):
        state = {"thirst_loss": 30}
        need_meters.migrate(state)
        self.assertEqual(state["thirst"], 0)
        self.assertEqual(state["_cd_thirst"], 30)
        self.assertEqual(state["happiness_mistake_timer"], 0)
        self.assertEqual(state["happiness_empty_minutes"], 0)

    def test_the_hearts(self):
        self.assertEqual(pet_stats.heart_meter("thirst", 3, 4, ["Thirst"]), (3, 4, 1.0))
        self.assertEqual(pet_stats.heart_meter("happiness", 3, 4, ["Happiness"], meter_max=8), (3, 4, 2.0))
        self.assertEqual(pet_stats.heart_meter("happiness", 1, 4, ["Happiness"], meter_max=2), (1, 2, 1.0))
        self.assertIsNone(pet_stats.heart_meter("thirst", 3, 4, ["Hunger"]))


class Medicine(unittest.TestCase):
    def test_the_dinokuns_injection_empties_the_needs(self):
        from utils import care_rules
        mod = kun_module(medicine_empties_needs=True)
        p = meter_pet(mod, hunger=3, strength=2)
        self.assertTrue(care_rules.medicine_empties(p, mod))
        self.assertEqual((p.hunger, p.thirst, p.happiness, p.strength), (0, 0, 0, 2))
        q = meter_pet(mod, hunger=3)
        self.assertFalse(care_rules.medicine_empties(q, kun_module()))
        self.assertEqual((q.hunger, q.thirst), (3, 4))

    def test_only_a_dose_that_cures(self):
        import scenes.scene_healing as healing
        mod = kun_module(medicine_empties_needs=True)
        sick = meter_pet(mod, name="Mochikun", hunger=3, sick=2, injury=0, set_state=lambda *_: None)
        with patch.object(healing.game_globals, "pet_list", [sick]), \
                patch.object(healing, "distribute_pets_evenly"), \
                patch.object(runtime_globals, "game_modules", {"DINOKUN": mod}), \
                patch.object(runtime_globals, "game_console", SimpleNamespace(log=lambda *_: None)):
            healing.give_dose("sick")
            self.assertEqual((sick.sick, sick.hunger), (1, 3))
            healing.give_dose("sick")
        self.assertEqual((sick.sick, sick.hunger, sick.thirst), (0, 0, 0))


class Education(unittest.TestCase):
    """The grade (utils.education): E+ to A+ where Education is shown."""

    def test_the_ladder(self):
        from utils import education
        mod = kun_module(visible_stats=KUN_STATS + ",Education")
        p = SimpleNamespace(education=0)
        self.assertEqual(education.label(p, mod), "E+")
        self.assertTrue(education.raise_grade(p, mod))
        self.assertEqual(education.label(p, mod), "D+")
        self.assertTrue(education.raise_grade(p, mod, 9))
        self.assertEqual((p.education, education.label(p, mod)), (4, "A+"))
        self.assertFalse(education.raise_grade(p, mod))
        self.assertTrue(education.reset(p, mod))
        self.assertEqual(education.label(p, mod), "E+")
        q = SimpleNamespace(education=0)
        self.assertFalse(education.raise_grade(q, kun_module()))       # no grade shown
        self.assertEqual(q.education, 0)

    def test_a_module_names_its_own_steps(self):
        from utils import education
        mod = kun_module(visible_stats="Education", education_grades=["Bad", "Good"])
        p = SimpleNamespace(education=7)
        self.assertEqual(education.label(p, mod), "Good")
        self.assertEqual(education.grades(kun_module()), education.DEFAULT_GRADES)

    def test_the_medicine_sets_it_back(self):
        from utils import care_rules
        mod = kun_module(visible_stats=KUN_STATS + ",Education", medicine_empties_needs=True)
        p = meter_pet(mod, hunger=2, education=3)
        care_rules.medicine_empties(p, mod)
        self.assertEqual(p.education, 0)

    def test_an_old_save_starts_on_the_first_step(self):
        from utils import education
        state = {}
        education.migrate(state)
        self.assertEqual(state, {"education": 0})
        src = (ROOT / 'src' / 'models' / 'game_pet.py').read_text(encoding='utf-8')
        self.assertEqual(src.count("education.migrate(self.__dict__)"), 3)


class Items(unittest.TestCase):
    def test_a_meter_item_is_a_food(self):
        from scenes.scene_inventory import SceneInventory
        self.assertTrue(item_effects.plain_food(drink()))
        self.assertTrue(item_effects.plain_food(drink("happiness", 2)))
        self.assertEqual(SceneInventory.item_category(drink()), "food")

    def test_who_has_the_meter(self):
        kun, dmc = SimpleNamespace(module="DINOKUN"), SimpleNamespace(module="DMC")
        mods = {"DINOKUN": kun_module(), "DMC": module()}
        with patch.object(item_effects, "get_module", side_effect=lambda name: mods.get(name)):
            self.assertTrue(item_effects.shows_stat(kun, "thirst"))
            self.assertFalse(item_effects.shows_stat(dmc, "thirst"))
            self.assertTrue(item_effects.shows_stat(dmc, "hunger"))     # no list hides nothing

    def test_an_extra_effect_fills_it(self):
        mod = kun_module()
        p = meter_pet(mod, thirst=1)
        with patch.object(item_effects, "get_module", return_value=mod):
            self.assertTrue(item_effects.apply_status(p, "thirst", 2))
        self.assertEqual(p.thirst, 3)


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
            p = GamePet(species(thirst_loss=10, happiness_loss=20))
        p.hunger = p.strength = 4
        p.x = p.y = 0
        p.__dict__.update(overrides)
        return p

    def test_a_form_reads_its_losses(self):
        p = self.kun(kun_module())
        self.assertEqual((p.thirst_loss, p.happiness_loss, p._cd_thirst, p._cd_happiness), (10, 20, 10, 20))
        self.assertEqual((p.thirst, p.happiness), (0, 0))

    def test_only_a_digimon_with_the_meter_drinks(self):
        mod = kun_module()
        p = self.kun(mod)
        with patch('models.game_pet.get_module', return_value=mod):
            self.assertTrue(p.set_eating("thirst", 1))
            self.assertEqual(p.thirst, 1)
            self.assertTrue(p.set_eating("happiness", 2))
            self.assertEqual(p.happiness, 2)
        other = kun_module(visible_stats="Hunger,Strength")
        q = self.kun(other)
        with patch('models.game_pet.get_module', return_value=other):
            self.assertFalse(q.set_eating("thirst", 1))
            self.assertEqual(q.thirst, 0)

    def test_an_empty_meter_needs_care_and_calls(self):
        mod = kun_module()
        p = self.kun(mod, thirst=0, happiness=4)
        with patch('models.game_pet.get_module', return_value=mod):
            self.assertTrue(p.need_care())
            self.assertTrue(p.call_sign())
            p.thirst = 4
            self.assertFalse(p.need_care())
        q = self.kun(module(), thirst=0, happiness=0)
        with patch('models.game_pet.get_module', return_value=module()):
            self.assertFalse(q.need_care())

    def test_a_meter_that_never_calls_is_no_basic_need(self):
        """The DinoKun's Happiness (owner, 2026-12-19: "I think only thirst
        and hunger are basic needs that turn the call alarm on"): empty, it
        raises no alarm, costs no care mistake and does not hold the
        evolution up, in the game and in its Android copy."""
        mod = kun_module(care_happiness_mistake_time=0, count_evolution_while_sleeping=True)
        p = self.kun(mod, thirst=4, happiness=0, _cd_poop=9999)
        self.assertEqual((need_meters.empty(p, mod), need_meters.needed(p, mod)), (["happiness"], []))
        with patch('models.game_pet.get_module', return_value=mod):
            self.assertFalse(p.call_sign())
            self.assertFalse(p.need_care())
            for _ in range(5):
                p.update_care_mistakes()
            self.assertEqual(p.mistakes, 0)
        p.android_id = 'pet1'
        offline = OfflineWorld(snapshot([p]), {'Test': mod}).pet_list[0]
        self.assertFalse(offline.call_sign())
        self.assertFalse(offline.need_care())
        p.thirst = offline.thirst = 0
        with patch('models.game_pet.get_module', return_value=mod):
            self.assertTrue(p.call_sign() and p.need_care())
        self.assertTrue(offline.call_sign() and offline.need_care())

    def test_the_dinokun_calls_for_hunger_and_thirst_only(self):
        path = ROOT / 'modules' / 'DINOKUN' / 'module.json'
        if not path.exists():
            self.skipTest("modules/ is gitignored")
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertGreater(data["care_meat_care_mistake_time"], 0)
        self.assertGreater(data["care_thirst_mistake_time"], 0)
        self.assertFalse(data.get("care_happiness_mistake_time"))

    def test_the_minute_counts_a_mistake_then_the_death(self):
        mod = kun_module(care_happiness_mistake_time=0)
        p = self.kun(mod, thirst=0, happiness=4, _cd_poop=9999)
        with patch('models.game_pet.get_module', return_value=mod):
            for _ in range(10):
                p.update_care_mistakes()
            self.assertEqual(p.mistakes, 1)
            self.assertTrue(p.check_death_conditions())

    def test_training_cheers_it_up(self):
        mod = kun_module(training_effort_gain=[0, 1, 1, 1], training_strength_gain=[0, 0, 0, 0],
                         training_weight_loss=[0, 0, 0, 0], strength_max=0,
                         reliability_minigame_success=0)
        p = self.kun(mod, happiness=1)
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(GamePet, '_gcell_event'), patch.object(GamePet, 'move_injury_chance'):
            p.finish_training(won=False, grade=0)
        self.assertEqual(p.happiness, 2)

    def test_an_old_save_gains_the_meters(self):
        mod = kun_module()
        p = self.kun(mod)
        state = {k: v for k, v in p.__dict__.items() if "thirst" not in k and "happiness" not in k}
        old = GamePet.__new__(GamePet)
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(GamePet, 'load_sprite'), patch.object(GamePet, 'begin_position'):
            old.__setstate__(state)
        self.assertEqual((old.thirst, old.happiness, old.thirst_empty_minutes), (0, 0, 0))

    def test_the_android_copy_keeps_pace(self):
        mod = kun_module(death_thirst_timer=0)
        p = self.kun(mod, thirst=2, happiness=3, _cd_poop=9999)
        p.android_id = 'pet1'
        state = snapshot([p])
        world = OfflineWorld(state, {'Test': mod})
        with patch('models.game_pet.get_module', return_value=mod):
            for _ in range(75):
                p.update_needs(1)
                p.update_care_mistakes()
        world.advance(state['at'] + 75 * 60)
        offline = world.pet_list[0]
        for field in ('thirst', 'happiness', '_cd_thirst', '_cd_happiness', 'thirst_mistake_timer',
                      'happiness_mistake_timer', 'thirst_empty_minutes', 'mistakes'):
            self.assertEqual(getattr(p, field), getattr(offline, field), field)
        self.assertEqual(p.thirst, 0)


if __name__ == '__main__':
    unittest.main()
