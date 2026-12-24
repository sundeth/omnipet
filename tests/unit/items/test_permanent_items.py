"""Permanent items (item.json `permanent`, 2026-12-18): always in the
inventory while a pet of their module is in the party (2026-12-21: a party
of Tamagotchis alone listed the DinoKun's), without a count, never used up,
as the game's Food and Vitamin. The DinoKun's foods are (owner, 2026-12-17:
"they are permanent"; its free shop retired 2026-12-18).
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
for path in (os.path.join(REPO_ROOT, "src"), REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

import pygame  # noqa: E402
from core import game_globals, runtime_globals  # noqa: E402
from models.game_module import GameModule  # noqa: E402
from scenes.scene_inventory import SceneInventory  # noqa: E402


def records():
    return {"item": [
        {"id": "burger", "name": "Burger", "sprite_name": "burger", "effect": "status_change",
         "status": "hunger", "amount": 1, "permanent": True},
        {"id": "cake", "name": "Cake", "sprite_name": "cake", "effect": "status_change",
         "status": "hunger", "amount": 1},
    ]}


class PermanentItemTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        loader = GameModule.__new__(GameModule)
        self.items = loader.load_items_from_json(records(), "KUN")

    def test_the_loader_reads_it_and_defaults_to_off(self):
        self.assertTrue(self.items[0].permanent)
        self.assertFalse(self.items[1].permanent, "older item.json files")

    def _listed(self, inventory, party=("KUN",)):
        module = SimpleNamespace(items=self.items, folder_path="modules/KUN")
        pets = [SimpleNamespace(module=name) for name in party]
        scene = SceneInventory.__new__(SceneInventory)
        with patch.object(runtime_globals, "game_modules", {"KUN": module}), \
                patch.object(runtime_globals, "default_items", {}), \
                patch.object(game_globals, "inventory", inventory), \
                patch.object(game_globals, "purchases", None, create=True), \
                patch.object(game_globals, "pet_list", pets):
            return scene.load_inventory_items()

    def test_listed_without_stock_and_without_a_count(self):
        listed = self._listed({})
        self.assertEqual([(i.game_item.name, i.quantity) for i in listed], [("Burger", -1)])

    def test_listed_before_the_items_held(self):
        listed = self._listed({"cake": 2, "burger": 5})
        self.assertEqual([(i.game_item.name, i.quantity) for i in listed], [("Burger", -1), ("Cake", 2)])

    def test_only_for_a_party_with_a_pet_of_its_module(self):
        self.assertEqual([i.game_item.name for i in self._listed({}, party=("TAMA",))], [])
        self.assertEqual([i.game_item.name for i in self._listed({}, party=())], [])
        self.assertEqual([i.game_item.name for i in self._listed({}, party=("TAMA", "KUN"))], ["Burger"])
        self.assertEqual([i.game_item.name for i in self._listed({"cake": 2}, party=("TAMA",))], ["Cake"],
                         "items held stay listed")

    def test_never_used_up(self):
        scene = SceneInventory.__new__(SceneInventory)
        remove = Mock()
        with patch("scenes.scene_inventory.remove_from_inventory", remove), \
                patch.object(runtime_globals, "default_items", {}):
            scene._consume(SimpleNamespace(id="burger", game_item=self.items[0]))
            remove.assert_not_called()
            scene._consume(SimpleNamespace(id="cake", game_item=self.items[1]))
            remove.assert_called_once_with("cake")

    def test_the_dinokun_foods_are_permanent_and_it_has_no_shop(self):
        folder = os.path.join(REPO_ROOT, "modules", "DINOKUN")
        if not os.path.isdir(folder):
            self.skipTest("DINOKUN not installed")
        import json
        with open(os.path.join(folder, "item.json"), encoding="utf-8-sig") as fh:
            data = json.load(fh)
        if not any("permanent" in r for r in data["item"]):
            self.skipTest("DINOKUN not rebuilt since the field came (build_module.py)")
        self.assertTrue(all(r.get("permanent") for r in data["item"]))
        self.assertFalse(os.path.exists(os.path.join(folder, "shop.json")))


if __name__ == "__main__":
    unittest.main()
