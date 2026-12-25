# -*- coding: utf-8 -*-
"""The Status scene's Connect Points and Next Evolution, in the running game
(owner, 2026-10-20), on the reworked Status board (2026-11-21:
``ui.components.status_board.StatusBoard`` reading ``ui.status_fields``).

    iC Connect Points   a "cp" row on Reliability's gauge: the pet's points
                        out of the module's cap (15); the iC has no Effort
    other modules       a module without Connect Points (DMC) shows none
    DW1                 Effort keeps its row, and its Connect Points (cap 10)
                        are shown too
    iC Next Evolution   the iC lists it: the coming form's frame in black, or
                        no shape ("no route met") when no route is met; DMC
                        does not list it
    nothing per frame   frames on the Status scene and showing a pet again
                        neither preview the evolution nor load sprites

The party is the harness's DMC and iC pets plus a DW1 one (each a Child).
The 1.0 scene's meters, their places and tooltips went with it; this file
was ported on 2026-11-24.
"""
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")


@unittest.skipUnless(os.path.exists(os.path.join(MODULES, "IC", "module.json")), "modules/ is gitignored")
class StatusICComponents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", party=[("DMC", 1), ("IC", 1), ("DW1", 1)])

    def setUp(self):
        from ui import status_fields
        env = self.env
        env.reset(input_mode=env.rg.TOUCH_MODE)
        status_fields._SILHOUETTES.clear()
        self.gg = env.gg
        self.ic = self.pet("IC")
        self.dmc = self.pet("DMC")

    def pet(self, module):
        return next((p for p in self.gg.pet_list if p.module == module), None)

    def status(self, pet):
        game = self.env.game("status")
        self.env.frames(game, 2)
        self.show(game, pet)
        return game, game.scene.board

    def show(self, game, pet):
        board = game.scene.board
        index = board.pets.index(pet)
        if index != board.index:
            board.show(index)
        else:
            board.refresh()
        self.env.frames(game, 2)

    @staticmethod
    def rows(board):
        sheet = board.sheet
        return {r["key"]: r for r in sheet["care"] + sheet["battle"] + sheet["record"]}

    # ------------------------------------------------------------ Connect Points
    def test_ic_connect_points_on_reliabilitys_gauge(self):
        self.ic.connect_points = 9
        _, board = self.status(self.ic)
        rows = self.rows(board)
        self.assertIn("rel", rows)
        cp = rows.get("cp")
        self.assertIsNotNone(cp, "the iC shows Connect Points")
        self.assertEqual((cp["kind"], cp["value"], cp["lo"], cp["hi"]), ("gauge", 9, 0, 15))
        self.assertEqual(rows["rel"]["kind"], "gauge", "the same gauge as Reliability")
        self.assertNotIn("effort", rows)
        self.assertEqual(self.env.error_logs(), [])

    def test_only_modules_with_connect_points_show_them(self):
        self.ic.connect_points = 4
        game, board = self.status(self.dmc)
        self.assertNotIn("cp", self.rows(board))
        self.show(game, self.ic)
        self.assertEqual(self.rows(board)["cp"]["value"], 4)
        self.show(game, self.dmc)
        self.assertNotIn("cp", self.rows(board))
        self.assertEqual(self.env.error_logs(), [])

    def test_dw1_shows_effort_and_connect_points(self):
        dw1 = self.pet("DW1")
        if dw1 is None:
            self.skipTest("no DW1 module")
        from utils import connect_points
        from utils.module_utils import get_module
        cap = int((connect_points.settings(get_module("DW1")) or {}).get("cap", 0))
        if not cap:
            self.skipTest("DW1 has no Connect Points")
        dw1.connect_points = 3
        _, board = self.status(dw1)
        rows = self.rows(board)
        self.assertIn("effort", rows, "Effort keeps its row")
        self.assertEqual((rows["cp"]["value"], rows["cp"]["hi"]), (3, cap))
        self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ Next Evolution
    def test_ic_shows_the_next_evolution(self):
        from utils.module_utils import get_module
        self.assertIn("Next Evolution", get_module("IC").visible_stats)
        target = self.ic.preview_evolution()
        self.assertIsNotNone(target, "the harness's iC Child has a route")
        game, board = self.status(self.ic)
        row = self.rows(board).get("next")
        self.assertIsNotNone(row, "a Next Evolution row")
        sprite = row["shadow"]
        self.assertIsNotNone(sprite, f"{target['name']}'s frame")
        w, h = sprite.get_size()
        shown = [sprite.get_at((x, y)) for x in range(w) for y in range(h)]
        self.assertTrue(any(c[3] for c in shown), "not empty")
        self.assertTrue(all(tuple(c[:3]) == (0, 0, 0) for c in shown if c[3]), "all black")

        self.show(game, self.dmc)
        self.assertNotIn("next", self.rows(board), "DMC does not list it")
        with patch.object(type(self.ic), "preview_evolution", lambda pet: None):
            self.show(game, self.ic)
        row = self.rows(board).get("next")
        self.assertIsNotNone(row)
        self.assertIsNone(row["shadow"], "no route: no shape")
        self.assertEqual(self.env.error_logs(), [])

    def test_nothing_is_worked_out_per_frame(self):
        from models.game_pet import GamePet
        game, board = self.status(self.ic)
        previews = []
        real_preview = GamePet.preview_evolution

        def counted(pet):
            previews.append(pet.name)
            return real_preview(pet)
        with patch.object(GamePet, "preview_evolution", counted), \
                patch("utils.sprite_utils.load_pet_sprites", side_effect=AssertionError("loaded")) as loads:
            self.env.frames(game, 30)
            self.assertEqual(previews, [], "no evolution check while the screen shows")
            self.show(game, self.dmc)
            self.show(game, self.ic)                # its form is cached
            self.env.frames(game, 5)
            self.assertEqual(loads.call_count, 0)
        self.assertEqual(previews, [self.ic.name], "once, when the iC pet is shown again")
        self.assertIsNotNone(self.rows(board)["next"]["shadow"])
        self.assertEqual(self.env.error_logs(), [])


if __name__ == "__main__":
    unittest.main()
