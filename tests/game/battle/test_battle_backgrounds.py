"""A battle's background, and what its charge minigame is drawn over.

Owner, 2026-11-11: "if a module journey has a custom background, we should
use it, otherwise use the player defined backgrounds"; and of the charge
minigame over the roster, "a little too polluted, maybe hide the rest of
the ui and characters (only the background and the minigame)".

    background   BattleEncounter.background() names the round's own
                 (module, name) or None; the battle scene's WindowBackground
                 shows it instead of the player's, and the player's again
                 when there is none or its picture is missing
    charge       neither team is drawn during the charge phase
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, HERE)

import battle_flow as bf  # noqa: E402
from harness import Env, quiet  # noqa: E402

MODULES = os.path.join(REPO_ROOT, "modules")
OWN = "bg_ver1"
OTHER = "abandoned_office"


@unittest.skipUnless(os.path.isfile(os.path.join(MODULES, "DMC", "backgrounds", f"bg_{OTHER}.png")),
                     "the DMC module's backgrounds are not present")
class BattleBackgroundCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = Env("240x240", party=[("DMC", 1)] * 2)

    def encounter(self):
        bf.fresh(self.env)
        self.env.rg.selected_pets = []
        from battle.battle_encounter import BattleEncounter
        return BattleEncounter("DMC", 1, 1, 1)

    def test_a_journey_with_none_has_the_players(self):
        encounter = self.encounter()
        self.assertIsNone(encounter.background())

    def test_the_rounds_own_background_is_named_with_its_module(self):
        encounter = self.encounter()
        journey = encounter.journey
        old = journey.background, journey.boss_background
        try:
            journey.background = OTHER
            self.assertEqual(encounter.background(), ("DMC", OTHER))
            encounter.pvp_mode = True
            self.assertIsNone(encounter.background())
        finally:
            journey.background, journey.boss_background = old

    def test_the_window_shows_it_and_goes_back(self):
        bf.fresh(self.env)
        from ui.windows.window_background import WindowBackground
        window = WindowBackground(False)
        self.assertIn(OWN, os.path.basename(window.last_image_path))
        own = window.image
        window.set_override(("DMC", OTHER))
        self.assertIn(f"bg_{OTHER}", os.path.basename(window.last_image_path))
        self.assertIsNot(window.image, own)
        # Asked again, nothing is loaded
        shown = window.image
        window.set_override(("DMC", OTHER))
        self.assertIs(window.image, shown)
        window.set_override(None)
        self.assertIn(OWN, os.path.basename(window.last_image_path))
        # A picture that is not there, a module that is not there: the player's
        for missing in (("DMC", "no_such_background"), ("NOPE", OTHER), ("DMC", "")):
            with self.subTest(override=missing):
                with quiet():
                    window.set_override(missing)
                self.assertIn(OWN, os.path.basename(window.last_image_path))

    def test_the_battle_scene_follows_the_encounter(self):
        bf.fresh(self.env)
        self.env.rg.selected_pets = []
        from scenes.scene_battle import SceneBattle
        with quiet():
            scene = SceneBattle()
            from utils.module_utils import get_module
            scene._change_view("adventure_battle", module=get_module("DMC"), area=1, round_num=1)
            encounter = scene.current_view.battle_encounter
            journey = encounter.journey
            old = journey.background
            try:
                scene.update()
                self.assertIn(OWN, os.path.basename(scene.window_background.last_image_path))
                journey.background = OTHER
                scene.update()
                self.assertIn(f"bg_{OTHER}", os.path.basename(scene.window_background.last_image_path))
            finally:
                journey.background = old
            scene.update()
            self.assertIn(OWN, os.path.basename(scene.window_background.last_image_path))

    def test_the_charge_minigame_is_drawn_without_the_teams(self):
        encounter = self.encounter()
        drawn = []
        encounter.draw_pets = lambda surface: drawn.append("pets")
        encounter.draw_enemies = lambda surface: drawn.append("enemies")
        surface = self.env.rg.render_surface
        seen = set()
        with quiet():
            for _ in range(3000):
                encounter.update()
                if encounter.phase == "charge":
                    drawn.clear()
                    encounter.draw(surface)
                    seen.add(tuple(drawn))
                    if len(seen) and _ % 40 == 0:
                        break
                self.env.clock_ms += 33
        self.assertEqual(seen, {()})


if __name__ == "__main__":
    unittest.main()
