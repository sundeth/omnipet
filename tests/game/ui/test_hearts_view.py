"""The main screen's hearts view (SELECT): what stands under each pet.

A Digimon shows Hunger and Strength as hearts; a DinoKun Hunger and Thirst,
its basic needs, as its device's bowls and glasses (owner, 2026-12-19: "the
hearts view in the main game, we should show thirst on it too" and "replace
the hearts for hunger and thirst with the icons used in the game's status
menu"), the half filled one between full and empty.
"""
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")


@unittest.skipUnless(all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in ("DINOKUN", "DMC")),
                     "modules/ is gitignored")
class HeartsView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def rows(self, *pets):
        """{pet's name: its rows, each (value, pictures or None)}."""
        from models.game_pet import GamePet
        from scenes.scene_maingame import SceneMainGame
        self.env.reset()
        rg, gg = self.env.rg, self.env.gg
        gg.pet_list = []
        for module, name, stats in pets:
            pet = GamePet(dict(rg.game_modules[module].find_monster(name), module=module))
            for stat, value in stats.items():
                setattr(pet, stat, value)
            gg.pet_list.append(pet)
        game = self.env.game("game", SceneMainGame)
        rg.show_hearts = True
        self.addCleanup(setattr, rg, "show_hearts", False)
        scene = game.scene
        seen, now = {}, []
        draw_hearts, draw_pet = type(scene).draw_hearts, type(scene).draw_pet

        def hearts(this, surface, x, y, value, *args, **kwargs):
            seen.setdefault(now[-1], []).append((value, kwargs.get("art"), y))
            return draw_hearts(this, surface, x, y, value, *args, **kwargs)

        def one(this, surface, pet, *args, **kwargs):
            now.append(pet.name)
            return draw_pet(this, surface, pet, *args, **kwargs)
        import pygame
        with patch.object(type(scene), "draw_hearts", hearts), patch.object(type(scene), "draw_pet", one):
            scene.draw(pygame.Surface((240, 240)))
        return seen

    def test_a_dinokun_shows_hunger_and_thirst_in_its_own_pictures(self):
        from utils import art_overrides
        rows = self.rows(("DINOKUN", "Mochikun", {"hunger": 3, "thirst": 1}),
                         ("DMC", "Agumon", {"hunger": 2, "strength": 4}))
        kun = rows["Mochikun"]
        self.assertEqual([r[0] for r in kun], [3, 1])
        self.assertLess(kun[0][2], kun[1][2], "thirst under hunger")
        pet = next(p for p in self.env.gg.pet_list if p.name == "Mochikun")
        for (_value, art, _y), stat in zip(kun, ("hunger", "thirst")):
            self.assertEqual(art, art_overrides.meter_art(stat, pet))
            self.assertIsNotNone(art)
        self.assertEqual([(value, art) for value, art, _y in rows["Agumon"]], [(2, None), (4, None)])


if __name__ == "__main__":
    unittest.main()
