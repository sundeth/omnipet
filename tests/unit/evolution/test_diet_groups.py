"""Diet groups (owner, 2026-12-17; built 2026-12-18): the line a DinoKun
takes follows what it eats, through route criteria any module can use.

An item's `diet_group` (1-8) names its group; the standard Food counts as the
pet's module's `diet_food_group`. Every meal adds 1 to its group, for the form
(`diet_counts`, reset at evolution) and the life (`total_diet_counts`). A
route's `diet` / `total_diet` is a list of [group, percent] pairs, each the
least share of the grouped meals; all must hold, and a pet that has eaten
nothing grouped meets none. GamePet and the Android copy share the check
(utils.evolution_rules.extra_criteria_fail).
"""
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
from core import game_globals, runtime_globals  # noqa: E402
from models.game_item import GameItem  # noqa: E402
from models.game_module import GameModule  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from utils import evolution_rules, evolution_text, item_effects  # noqa: E402

sys.path.insert(0, str(ROOT / 'tests' / 'unit' / 'android'))
from test_android_offline import module, pet, species  # noqa: E402

sys.path.insert(0, str(ROOT / 'tests' / 'release'))
import module_audit  # noqa: E402


def item(name, group=0, module_name="DINOKUN", status="hunger"):
    return GameItem(id=name, name=name, description="", sprite_name="", module=module_name,
                    effect="status_change", status=status, amount=1, boost_time=0,
                    component_item="", diet_group=group)


FOOD = runtime_globals.default_items["protein"]
VITAMIN = runtime_globals.default_items["vitamin"]
MEAT, PLANT = [[1, 75]], [[2, 75]]


class Rules(unittest.TestCase):
    def test_the_group_a_meal_counts_in(self):
        kun = SimpleNamespace(diet_food_group=1)
        self.assertEqual(evolution_rules.meal_group(item("Apple", 2), kun), 2)
        self.assertEqual(evolution_rules.meal_group(item("Ice Cream"), kun), 0)
        self.assertEqual(evolution_rules.meal_group(FOOD, kun), 1)
        self.assertEqual(evolution_rules.meal_group(VITAMIN, kun), 0)
        self.assertEqual(evolution_rules.meal_group(FOOD, SimpleNamespace()), 0)
        self.assertEqual(evolution_rules.meal_group(FOOD, None), 0)
        self.assertEqual(evolution_rules.meal_group(item("Odd", 9), kun), 0)

    def test_a_meal_counts_for_the_form_and_the_life(self):
        p = SimpleNamespace()
        evolution_rules.count_meal(p, 1)
        evolution_rules.count_meal(p, 1)
        evolution_rules.count_meal(p, 3)
        evolution_rules.count_meal(p, 0)
        self.assertEqual(p.diet_counts, {1: 2, 3: 1})
        self.assertEqual(p.total_diet_counts, {1: 2, 3: 1})

    def test_counts_kept_with_text_keys_still_add_up(self):
        p = SimpleNamespace(diet_counts={"1": 2}, total_diet_counts={"1": 5})
        evolution_rules.count_meal(p, 1)
        self.assertEqual((p.diet_counts, p.total_diet_counts), ({1: 3}, {1: 6}))

    def test_shares(self):
        met = evolution_rules.diet_met
        self.assertTrue(met({}, []))
        self.assertFalse(met({}, MEAT))
        self.assertTrue(met({1: 3, 2: 1}, MEAT))          # 75%
        self.assertFalse(met({1: 2, 2: 1}, MEAT))         # 66%
        self.assertTrue(met({1: 1}, MEAT))                # one burger is 100% meat
        self.assertTrue(met({1: 5, 2: 3, 3: 2}, [[1, 50], [2, 30]]))
        self.assertFalse(met({1: 5, 2: 3, 3: 2}, [[1, 50], [2, 40]]))
        self.assertTrue(met({2: 1}, [[1, 0]]))            # 0% asks only for a grouped meal

    def test_the_routes(self):
        fail = evolution_rules.extra_criteria_fail
        p = SimpleNamespace(diet_counts={2: 4}, total_diet_counts={1: 6, 2: 4})
        self.assertTrue(fail(p, {"to": "T", "diet": MEAT}, 0))
        self.assertFalse(fail(p, {"to": "T", "diet": PLANT}, 0))
        self.assertTrue(fail(p, {"to": "T", "total_diet": MEAT}, 0))      # 60%
        self.assertTrue(fail(p, {"to": "T", "total_diet": PLANT}, 0))     # 40%
        self.assertFalse(fail(p, {"to": "T", "total_diet": [[1, 60]]}, 0))
        self.assertFalse(fail(p, {"to": "T", "diet": []}, 0))
        self.assertTrue(fail(SimpleNamespace(), {"to": "T", "total_diet": MEAT}, 0))


class Eating(unittest.TestCase):
    def test_each_pet_that_took_the_item_counts_it(self):
        kun = SimpleNamespace(diet_food_group=1, visible_stats=[])
        dmc = SimpleNamespace(diet_food_group=0, visible_stats=[])
        dino, digimon = SimpleNamespace(module="DINOKUN"), SimpleNamespace(module="DMC")
        mods = {"DINOKUN": kun, "DMC": dmc}
        with patch.object(item_effects, "get_module", side_effect=lambda name: mods.get(name)):
            item_effects.finish_use(FOOD, [dino, digimon])
            item_effects.finish_use(item("Carrot", 2), [dino, digimon])
        self.assertEqual(dino.total_diet_counts, {1: 1, 2: 1})
        self.assertEqual(digimon.total_diet_counts, {2: 1})

    def test_the_loader_reads_the_fields(self):
        mod = GameModule.__new__(GameModule)
        items = mod.load_items_from_json({"item": [
            {"id": "a", "name": "Apple", "status": "hunger", "diet_group": 2},
            {"id": "b", "name": "Drink", "status": "hunger"}]}, "DINOKUN")
        self.assertEqual([i.diet_group for i in items], [2, 0])
        src = (ROOT / 'src' / 'models' / 'game_module.py').read_text(encoding='utf-8')
        self.assertIn('self.diet_food_group = max(0, int(data.get("diet_food_group", 0) or 0))', src)


class Pets(unittest.TestCase):
    def setUp(self):
        for target, value in (('game_console', SimpleNamespace(log=lambda *_: None)),
                              ('game_sound', SimpleNamespace(play=lambda *_: None))):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)

    def test_a_new_form_starts_counting_again_its_life_does_not(self):
        mod = module()
        p = pet(mod, diet_counts={1: 3}, total_diet_counts={1: 3})
        with patch('models.game_pet.get_module', return_value=mod):
            p.reset_variables()
        self.assertEqual((p.diet_counts, p.total_diet_counts), ({}, {1: 3}))

    def test_an_old_save_gains_empty_counts(self):
        mod = module()
        p = pet(mod)
        state = dict(p.__dict__)
        state.pop("diet_counts")
        state.pop("total_diet_counts")
        old = GamePet.__new__(GamePet)
        with patch('models.game_pet.get_module', return_value=mod), \
                patch.object(GamePet, 'load_sprite'), patch.object(GamePet, 'begin_position'):
            old.__setstate__(state)
        self.assertEqual((old.diet_counts, old.total_diet_counts), ({}, {}))

    def test_the_android_copy_resets_the_form(self):
        self.assertIn("self.diet_counts = {}", (ROOT / 'src' / 'services' / 'android_pet_rules.py')
                      .read_text(encoding='utf-8').split("def reset_variables")[1].split("\n    def ")[0])

    def test_the_first_route_met_is_taken(self):
        routes = [{"to": "Piyokun", "total_diet": MEAT}, {"to": "Shizukun", "total_diet": PLANT},
                  {"to": "Korokun"}]
        targets = {r["to"]: species(r["to"], stage=4) for r in routes}
        mod = module(get_monster=lambda name, *a, **k: targets.get(name))
        found = {}
        for meals, expected in (({1: 8, 2: 2}, "Piyokun"), ({1: 1, 2: 3}, "Shizukun"),
                                ({1: 1, 2: 1, 3: 2}, "Korokun"), ({}, "Korokun")):
            p = pet(mod, evolve=routes, total_diet_counts=meals)
            with patch('models.game_pet.get_module', return_value=mod), \
                    patch.object(game_globals, 'poop_list', []):
                route = p.find_evolution(roll_chance=False)
            found[str(meals)] = route[0]["to"] if route else None
            self.assertEqual(found[str(meals)], expected, meals)


class Words(unittest.TestCase):
    def test_the_library_names_the_foods(self):
        mod = SimpleNamespace(items=[item("Hamburger", 1), item("Chicken", 1), item("Apple", 2)],
                              diet_food_group=1)
        lines = evolution_text.route_lines({"to": "T", "total_diet": MEAT, "diet": [[2, 50]]}, module=mod)
        self.assertIn(("Diet", "Apple 50%+"), lines)
        self.assertIn(("Diet in life", "Hamburger/Chicken/Food 75%+"), lines)
        self.assertIn(("Diet", "group 4 10%+"), evolution_text.route_lines({"to": "T", "diet": [[4, 10]]}, module=mod))


class Audit(unittest.TestCase):
    def test_what_the_audit_flags(self):
        problems = module_audit.diet_problems
        self.assertEqual(problems(None, {1}), [])
        self.assertEqual(problems([[1, 75]], {1, 2}), [])
        self.assertEqual(len(problems([[3, 75]], {1, 2})), 1)
        self.assertEqual(len(problems([[9, 75]], {1, 2})), 1)
        self.assertEqual(len(problems([[1, 120]], {1, 2})), 2)       # out of range, and over 100 in all
        self.assertEqual(len(problems([[1, 60], [2, 50]], {1, 2})), 1)
        self.assertEqual(len(problems("meat", {1})), 1)


if __name__ == '__main__':
    unittest.main()
