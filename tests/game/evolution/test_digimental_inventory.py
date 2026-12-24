"""The D-3's DigiMentals are used from the Inventory (2026-12-24): since the
Battle scene's rework its ARMOR screen has no entry, and the inventory left
them out, so no armor evolution could be reached in the game. Through the real
scene: listed, taken only by a Digimon with a route for it, used up, counted
by the Armor Evolution quests, and through the evolution's cutscene.

Checklist: MOD-19 (the crawl evolves by the game's method, not by its menus).
"""
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))

COURAGE = "Courage DigiMental"


@unittest.skipUnless(os.path.isdir(os.path.join(REPO_ROOT, "modules", "D-3")), "D-3 not present")
class DigimentalInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", party=[("DMC", 1), ("D-3", 1)])

    def setUp(self):
        from core import game_globals
        from models.game_pet import GamePet
        from utils.inventory_utils import get_item_by_name
        from utils.module_utils import get_module
        self.env.reset()
        self.gg = game_globals
        module = get_module("D-3")
        self.pets = {}
        for name in ("Veemon",):
            data = module.get_monster(name, 1)
            self.assertIsNotNone(data, name)
            self.pets[name] = GamePet(dict(data, module="D-3"))
            self.pets[name].set_state("idle")
        self.item = get_item_by_name("D-3", COURAGE)
        self.gg.inventory = {self.item.id: 1}

    def scene(self, *pets):
        self.gg.pet_list[:] = pets
        game = self.env.game("feeding")
        self.env.frames(game, 3)
        scene = game.scene
        entry = next((i for i in scene.item_list.items if i.game_item.name == COURAGE), None)
        self.assertIsNotNone(entry, "the DigiMental is not in the inventory")
        return game, scene, entry

    def test_it_evolves_the_digimon_with_a_route_for_it(self):
        veemon = self.pets["Veemon"]
        target = next(e["to"] for e in veemon.evolve if e.get("item") == COURAGE)
        counted = []
        import utils.quest_event_utils as quests
        original = quests.update_evolution_quest_progress
        quests.update_evolution_quest_progress = lambda *a, **k: counted.append(a)
        try:
            game, scene, entry = self.scene(veemon)
            self.assertEqual(scene.item_category(entry.game_item), "evolve")
            self.assertFalse(scene._is_food_item(entry))
            scene._use_item(entry, scene.item_list.items.index(entry))
        finally:
            quests.update_evolution_quest_progress = original
        self.assertEqual(veemon.name, target)
        self.assertEqual(self.gg.inventory.get(self.item.id, 0), 0, "used up")
        self.assertIn(("armor", "D-3"), counted)
        from core import runtime_globals
        self.assertEqual(runtime_globals.game_state, "evolution")

    def test_a_digimon_without_a_route_keeps_it(self):
        dmc = next(p for p in self.gg.pet_list if p.module == "DMC")
        before = dmc.name
        game, scene, entry = self.scene(dmc)
        self.assertEqual(scene._takers(entry, [dmc]), [])
        scene._use_item(entry, scene.item_list.items.index(entry))
        self.assertEqual((dmc.name, self.gg.inventory.get(self.item.id)), (before, 1))

    def test_every_digimental_route_is_open_or_locked_by_its_own_key(self):
        """has_open_route agrees with GamePet.use_evolution_item."""
        from models.game_pet import GamePet
        from utils import evolution_items
        from utils.inventory_utils import get_item_by_name
        from utils.module_utils import get_module
        module, tried = get_module("D-3"), 0
        for data in module.get_all_monsters():
            for route in data.get("evolve") or []:
                if not str(route.get("item", "")).endswith("DigiMental"):
                    continue
                pet = GamePet(dict(data, module="D-3"))
                item = get_item_by_name("D-3", route["item"])
                open_ = evolution_items.has_open_route(pet, item)
                self.assertEqual(open_, bool(pet.use_evolution_item(item.name)), (data["name"], route))
                tried += 1
        self.assertGreater(tried, 70)


if __name__ == "__main__":
    unittest.main()
