# -*- coding: utf-8 -*-
"""The Battle scene's first level: ADVENTURE | ARENA | LINK (UI rework 3.0,
2026-11-14; battle_views/battle_tabs_view.py, the plan in
utilities/claude/docs/battle-scene-plan.md).

* the tabs turn by the arrows past the pane's edge, by L/R and by a tap;
* each tab's tile and the tab last open are remembered for the session,
  across visits to the scene;
* ADVENTURE lists the modules with an adventure, the party's first, and
  scrolls by rows beyond two (a drag moves the list with the finger, and
  it stays where it is left); a card opens the module's areas, and BACK
  from them lands on the tab; an area fought in a row shows no round;
* LINK's LOCAL opens its screen, and B from it comes back to LINK; a link
  that cannot be used is dimmed with the reason, not hidden, and a press on
  it opens nothing;
* ARENA is dimmed in Free Mode;
* JOGRESS, ARMOR and SPECIALS are on no tab (owner, 2026-11-14), and their
  views still open directly.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class BattleTabs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def open(self, module_name="DMC", input_mode=None, fresh=True):
        """The Battle scene with a battle-ready *module_name* pet alone in the
        party; *fresh*: the session's memory of tabs forgotten."""
        if bf.installed(module_name) is None:
            self.skipTest(f"{module_name} not installed")
        from scenes.battle_views.battle_tabs_view import BattleTabsView
        env = self.env
        if fresh:
            bf.fresh(env, seed=1, input_mode=input_mode or env.rg.KEYBOARD_MODE)
            bf.set_party(env, [bf.ensure_battle_record(bf.battle_pet(module_name))])
            BattleTabsView._tab, BattleTabsView._focus = "adventure", {}
        game = env.game("battle")
        env.frames(game, 20)
        self.assertEqual(game.scene.current_view_name, "main_menu")
        self.assertIsInstance(game.scene.current_view, BattleTabsView)
        return game, game.scene.current_view

    def press(self, game, *actions, frames=3):
        for action in actions:
            self.env.press(game, action)
            self.env.frames(game, frames)

    def keys(self, view):
        return [card.key for card in view.grid.cards]

    # ------------------------------------------------------------ turning
    def test_the_tabs_turn_by_the_edge_and_by_l_r(self):
        game, view = self.open()
        self.assertEqual(view.tab, "adventure")
        self.assertEqual(view.grid.current().key, "adv:DMC", "the party's module comes first")
        self.press(game, "RIGHT")                      # the right column
        self.assertEqual(view.tab, "adventure")
        self.press(game, "RIGHT")                      # past the edge
        self.assertEqual(view.tab, "arena")
        self.press(game, "R")
        self.assertEqual(view.tab, "link")
        self.press(game, "R")                          # round to the first
        self.assertEqual(view.tab, "adventure")
        self.press(game, "L")
        self.assertEqual(view.tab, "link")
        self.assertEqual(view.grid.current().key, "link:local")
        self.press(game, "LEFT")                       # past the left edge
        self.assertEqual(view.tab, "arena")
        self.assertEqual(self.env.error_logs(), [])

    def test_a_tap_opens_a_tab(self):
        game, view = self.open(input_mode=self.env.rg.TOUCH_MODE)
        self.env.tap(game, view.tab_rect("link").center)
        self.env.frames(game, 12)
        self.assertEqual(view.tab, "link")
        self.assertEqual(game.scene.current_view_name, "main_menu", "a tab tap opened a tile")
        self.env.tap(game, view.tab_rect("adventure").center)
        self.env.frames(game, 12)
        self.assertEqual(view.tab, "adventure")

    def test_the_tab_and_its_tile_are_remembered(self):
        game, view = self.open()
        self.press(game, "L", "RIGHT", "DOWN")         # LINK: D-COM, then WIFI
        self.assertEqual(view.grid.current().key, "link:wifi")
        self.press(game, "R", "L")
        self.assertEqual(view.grid.current().key, "link:wifi")
        game, view = self.open(fresh=False)            # the scene again
        self.assertEqual(view.tab, "link")
        self.assertEqual(view.grid.current().key, "link:wifi")

    # ------------------------------------------------------------ ADVENTURE
    def test_adventure_lists_the_modules_and_scrolls_by_rows(self):
        game, view = self.open()
        modules = [m.name for m in self.env.rg.game_modules.values() if m.available_adventure_journeys()]
        self.assertEqual(sorted(self.keys(view)), sorted(f"adv:{n}" for n in modules))
        if len(modules) <= 4:
            self.skipTest("four modules or fewer: nothing to scroll")
        fifth = self.keys(view)[4]
        self.assertIsNone(view.card_rect(fifth), "the third row shows before scrolling")
        self.assertEqual(view.grid.scroll_marks(), (False, True))
        self.press(game, "DOWN", "DOWN", frames=40)
        self.assertEqual(view.grid.current().key, fifth)
        self.assertIsNotNone(view.card_rect(fifth))
        self.assertIsNone(view.card_rect(self.keys(view)[0]), "the first row still shows")
        self.assertEqual(view.grid.scroll_marks()[0], True)

    def test_a_drag_scrolls_the_module_list_and_it_stays(self):
        """Touch (owner, 2026-11-18): the list follows the finger and stays
        where it is left; a tile then tapped opens its module."""
        game, view = self.open(input_mode=self.env.rg.TOUCH_MODE)
        grid = view.grid
        if grid._max_scroll() < 60:
            self.skipTest("too few modules to scroll")
        bf.drag(self.env, game, (120, 190), (120, 130))
        self.assertEqual(grid._scroll, 60.0, "the list did not follow the finger")
        self.env.frames(game, 30)
        self.assertEqual(grid._scroll, 60.0, "the list slid back to the cursor")
        bf.drag(self.env, game, (120, 130), (120, 150))
        self.assertEqual(grid._scroll, 40.0)
        key = next(k for k in self.keys(view) if view.card_rect(k) is not None)
        self.env.tap(game, view.card_rect(key).center)
        self.env.frames(game, 40)
        self.assertEqual(game.scene.current_view_name, "adventure")
        self.assertEqual(game.scene.current_view.module.name, key.split(":", 1)[1])
        self.assertEqual(self.env.error_logs(), [])

    def test_an_area_fought_in_a_row_shows_no_round(self):
        """Owner, 2026-11-18: a journey whose area's rounds are fought in a
        row shows "Area N" on its card, the others "Area N-R"."""
        from scenes.battle_views.battle_tabs_view import BattleTabsView
        self.open()
        kinds = set()
        for module in self.env.rg.game_modules.values():
            for journey in module.available_adventure_journeys():
                if journey.style == "Random":
                    continue
                where = BattleTabsView.where(journey)
                kinds.add(bool(journey.sequential_rounds))
                pattern = r"^Area \d+$" if journey.sequential_rounds else r"^Area \d+-\d+$"
                self.assertRegex(where, pattern, f"{module.name}/{journey.key}")
        self.assertIn(True, kinds, "no module fights an area in a row")

    def test_a_module_card_opens_its_adventure_and_back_lands_on_the_tab(self):
        game, view = self.open("DMC")
        self.press(game, "A", frames=30)
        scene = game.scene
        self.assertEqual(scene.current_view_name, "adventure")
        self.assertEqual(scene.current_view.module.name, "DMC")
        self.press(game, "B")
        self.assertEqual(scene.current_view_name, "main_menu")
        self.assertEqual(scene.current_view.tab, "adventure")
        self.assertEqual(scene.current_view.grid.current().key, "adv:DMC")

    # ------------------------------------------------------------ LINK
    def test_a_top_tiles_corners_are_drawn_past_the_grids_edge(self):
        """Owner, 2026-11-18: the cursor's corners (one pixel outside the
        tile) and the lifted tile reach past the grid; they are drawn in its
        rim (MinigameGrid.OVERHANG), not cut."""
        import pygame
        from ui.scene_palette import scene_palette
        game, view = self.open()
        view.turn_to("link")
        self.env.frames(game, 20)
        grid = view.grid
        self.assertEqual(grid.current().key, "link:local")
        self.assertEqual(grid._cell_rect(0).top, 0, "LOCAL is not along the grid's top")
        manager = game.scene.ui_manager
        highlight = pygame.Color(*scene_palette(manager.theme, manager.get_theme_colors())["highlight"])
        rim = grid._rim
        scale = manager.ui_scale
        top = rim.subsurface((0, 0, rim.get_width(), grid.OVERHANG * scale))
        lit = [(x, y) for x in range(top.get_width()) for y in range(top.get_height())
               if top.get_at((x, y)) == highlight]
        self.assertTrue(lit, "the top corners were cut at the grid's edge")

    def test_local_opens_versus_and_b_comes_back_to_link(self):
        game, view = self.open()
        self.press(game, "L", "A", frames=3)
        self.env.frames(game, 40)
        scene = game.scene
        self.assertEqual(scene.current_view_name, "local")
        self.press(game, "B")
        self.assertEqual(scene.current_view_name, "main_menu")
        self.assertEqual(scene.current_view.tab, "link")
        self.assertEqual(scene.current_view.grid.current().key, "link:local")

    def test_a_link_that_cannot_be_used_is_dimmed_with_its_reason(self):
        game, view = self.open("DMC")                 # no Twin: no Event Communication
        view.turn_to("link")
        self.assertIn("link:event", self.keys(view), "EVENT was hidden")
        self.assertTrue(view.show_card("link:event"))
        self.env.frames(game, 3)
        card = view.grid.current()
        self.assertTrue(card.disabled)
        self.assertEqual(view.grid.description, card.disabled)
        self.press(game, "A", frames=20)
        self.assertEqual(game.scene.current_view_name, "main_menu")

    # ------------------------------------------------------------ ARENA
    def test_the_arena_is_dimmed_in_free_mode(self):
        game, view = self.open()
        self.env.gg.game_mode = self.env.gg.GAME_MODE_FREE
        game, view = self.open(fresh=False)
        view.turn_to("arena")
        self.assertEqual(self.keys(view), ["arena:battle", "arena:team", "arena:ranks", "arena:history",
                                           "arena:rules"])
        self.assertTrue(all(card.disabled for card in view.grid.cards))
        self.press(game, "A", frames=20)
        self.assertEqual(game.scene.current_view_name, "main_menu")

    # ------------------------------------------------------------ elsewhere
    def test_jogress_armor_and_specials_are_on_no_tab_but_still_open(self):
        game, view = self.open()
        every = []
        for tab in ("adventure", "arena", "link"):
            view.turn_to(tab)
            every += self.keys(view)
        for gone in ("jogress", "armor", "specials", "versus"):
            self.assertFalse([k for k in every if k.split(":")[-1] == gone], f"{gone} has a tile")
        # JOGRESS lives in the Status scene and the Specials hub went (its
        # doors are elsewhere): only ARMOR waits here for a new home
        # (removed views: 2026-11-21 Specials, 2026-11-24 the jogress screen)
        self.assertNotIn("jogress", game.scene.VIEWS)
        for name in ("armor",):
            self.env.rg.scene_battle_initial_view = (name, {})
            game = self.env.game("battle")
            self.env.frames(game, 3)
            self.assertEqual(game.scene.current_view_name, name)


if __name__ == "__main__":
    unittest.main()
