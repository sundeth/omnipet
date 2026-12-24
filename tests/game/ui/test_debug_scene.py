"""The Debug scene on the reworked frame (UI rework 3.0, 2026-11-29): its
tabs, tools and the ADD picker, by keyboard, mouse and touch.

Every tool of the old scene is on one tab; a tile acts when its press is
over (MinigameGrid's start), so each press runs a few frames on.
"""
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")

from harness import quiet  # noqa: E402

#: Frames a tile's press takes before it acts (MinigameGrid.LAUNCH_FRAMES at 30 a second),
#: at the game's frame rate; set in setUp
PRESS = 0


@unittest.skipUnless(os.path.isdir(MODULES), "modules/ is gitignored")
class DebugScene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        global PRESS
        from core import constants
        from scenes import scene_debug
        from ui.components.minigame_grid import MinigameGrid
        PRESS = int(MinigameGrid.LAUNCH_FRAMES * constants.FRAME_RATE / 30) + 3
        self.debug = scene_debug
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        scene_debug.SceneDebug._tab = "care"
        scene_debug.SceneDebug._focus = {}
        self.rg.selected_pets = []                  # ALL: every Digimon
        self.game = self.env.game("debug")
        self.scene = self.game.scene
        self.env.frames(self.game, 2)

    # ------------------------------------------------------------ helpers
    def press(self, *actions, frames=None):
        for action in actions:
            self.env.press(self.game, action)
            self.env.frames(self.game, PRESS if frames is None else frames)

    def tile_center(self, index):
        rect = self.scene.grid.card_rect(index)
        self.assertIsNotNone(rect, f"tile {index} is not in sight")
        return rect.center

    def tab_center(self, key):
        return self.scene.tabs.screen_rect(self.debug.TAB_KEYS.index(key)).center

    def keys(self):
        return [card.key for card in self.scene.grid.cards]

    # ------------------------------------------------------------ the tools
    def test_every_tool_is_on_one_tab(self):
        names = [name for name, _, _ in self.scene.debug_options if name != "Add Pet"]
        placed = [name for tools in self.debug.TOOLS.values() for name in tools]
        self.assertEqual(sorted(placed), sorted(names))
        self.assertEqual(len(placed), len(set(placed)))

    def test_a_on_a_tool_acts_on_every_chosen_digimon_and_counts(self):
        pets = [p for p in self.gg.pet_list if p.stage > 0 and p.state != "dead"]
        before = [p.effort for p in pets]
        self.scene._show("stats")
        self.scene.grid.go_to(self.keys().index("Effort"))
        self.press("A")
        self.assertEqual([p.effort for p in pets], [b + 1 for b in before])
        self.assertEqual(self.scene.action_counters["Effort"], 1)
        self.assertIn("Effort x1", self.scene.grid.description)

    def test_the_strip_chooses_who_the_tools_change(self):
        first, other = self.gg.pet_list[0], self.gg.pet_list[1]
        self.rg.selected_pets = [first]
        self.scene.strip.refresh()
        self.scene.grid.go_to(self.keys().index("Overfeed"))
        before = (first.overfeed, other.overfeed)
        self.press("A")
        self.assertEqual((first.overfeed, other.overfeed), (before[0] + 1, before[1]))

    def test_a_tool_that_cannot_act_is_dimmed_and_refused(self):
        self.gg.pet_list.clear()
        self.rg.selected_pets = []
        self.scene._show("care")
        card = self.scene.grid.current()
        self.assertTrue(card.disabled)
        self.press("A")
        self.assertEqual(self.scene.action_counters[card.key], 0)
        self.assertIn("cancel", self.env.sounds)

    # ------------------------------------------------------------ the tabs
    def test_the_arrows_past_the_edge_and_l_r_turn_the_tabs(self):
        self.press("RIGHT")                         # to the right column
        self.press("RIGHT")                         # past the edge
        self.assertEqual(self.scene.tab, "stats")
        self.press("R")
        self.assertEqual(self.scene.tab, "battle")
        self.press("L", "L")
        self.assertEqual(self.scene.tab, "care")
        self.assertEqual(self.scene.grid.index() % 2, 1, "CARE's tile last used: the right column")
        self.press("LEFT")
        self.assertEqual(self.scene.tab, "care")
        self.press("LEFT")                          # past the edge: round to the last
        self.assertEqual(self.scene.tab, "add")

    def test_a_tap_opens_a_tab_and_uses_a_tile(self):
        self.rg.INPUT_MODE = self.rg.TOUCH_MODE
        self.env.tap(self.game, self.tab_center("world"))
        self.env.frames(self.game, 4)
        self.assertEqual(self.scene.tab, "world")
        quests = list(self.gg.quests or [])
        self.env.tap(self.game, self.tile_center(self.keys().index("Quest Reset")))
        self.env.frames(self.game, PRESS)
        self.assertEqual(self.scene.action_counters["Quest Reset"], 1)
        self.assertIsNot(self.gg.quests, quests)

    def test_the_mouse_hovers_and_clicks(self):
        self.rg.INPUT_MODE = self.rg.MOUSE_MODE
        target = self.keys().index("Mistake")
        pos = self.tile_center(target)
        self.rg.game_input.mouse_position = pos
        with quiet():
            self.game.dispatch_input(("MOUSE_MOTION", {"pos": pos}))
        self.env.frames(self.game, 2)
        self.assertEqual(self.scene.grid.index(), target)
        self.env.tap(self.game, pos)
        self.env.frames(self.game, PRESS)
        self.assertEqual(self.scene.action_counters["Mistake"], 1)

    def test_the_tab_and_tile_are_remembered(self):
        self.scene._show("battle")
        self.scene.grid.go_to(self.keys().index("+Stage5"))
        game = self.env.game("debug")
        self.env.frames(game, 2)
        self.assertEqual(game.scene.tab, "battle")
        self.assertEqual(game.scene.grid.current().key, "+Stage5")

    # ------------------------------------------------------------ ADD
    def open_module(self, name):
        self.scene._show("add")
        self.scene.grid.go_to(self.scene.picker_modules.index(name))
        self.press("A")

    def test_add_walks_module_version_digimon_and_back(self):
        if "DMC" not in self.rg.game_modules:
            self.skipTest("DMC is not installed")
        self.assertFalse(self.scene.back_button.visible)
        self.open_module("DMC")
        self.assertEqual(self.scene.picker_step, 1)
        self.assertTrue(self.scene.back_button.visible)
        self.assertEqual(self.scene.title, "DMC")
        self.press("A")
        self.assertEqual(self.scene.picker_step, 2)
        self.assertTrue(self.scene.title.startswith("DMC VER."))
        self.press("B")
        self.assertEqual(self.scene.picker_step, 1)
        self.press("B")
        self.assertEqual(self.scene.picker_step, 0)
        self.assertFalse(self.scene.back_button.visible)
        self.assertEqual(self.scene.title, "DEBUG")

    def test_a_digimon_joins_the_party_and_the_strip(self):
        if "DMC" not in self.rg.game_modules:
            self.skipTest("DMC is not installed")
        self.gg.configuration.max_pets = 8
        self.open_module("DMC")
        self.press("A")
        size = len(self.gg.pet_list)
        self.scene.grid.go_to(1)                    # past the egg
        self.press("A")
        self.assertEqual(len(self.gg.pet_list), size + 1)
        self.assertEqual(len(self.scene.strip.selector.pets), size + 1)
        self.assertEqual(self.scene.action_counters["Add Pet"], 1)
        self.assertIn("joined the party", self.scene.grid.description)

    def test_add_offers_no_enemies_materials_or_friends(self):
        # Owner, 2026-12-17: XWM offered its DigiXros materials (Unobtainable).
        if "XWM" not in self.rg.game_modules:
            self.skipTest("XWM is not installed")
        self.open_module("XWM")
        self.press("A")                             # the Red, version 1
        names = [m.get("name") for m in self.scene.picker_monsters]
        self.assertIn("Shoutmon", names)
        self.assertNotIn("Pickmon", names)          # a material
        self.assertFalse([m.get("name") for m in self.scene.picker_monsters
                          if m.get("availability") in ("Unobtainable", "Friend")])

    def test_a_full_party_dims_the_digimon(self):
        if "DMC" not in self.rg.game_modules:
            self.skipTest("DMC is not installed")
        self.gg.configuration.max_pets = len(self.gg.pet_list)
        self.open_module("DMC")
        self.press("A")
        self.assertTrue(all(card.disabled for card in self.scene.grid.cards))

    def test_the_art_arrives_a_few_a_frame(self):
        if "DMC" not in self.rg.game_modules:
            self.skipTest("DMC is not installed")
        self.open_module("DMC")
        self.press("A", frames=1)
        self.env.frames(self.game, 120)
        self.assertEqual(self.scene._art_queue, [])
        loaded = [key for key, icon in self.scene._icons.items() if key[0] == "DMC" and icon is not None]
        self.assertGreater(len(loaded), 5)

    def test_a_long_list_scrolls_by_keys_and_by_drag(self):
        self.scene._show("add")
        grid = self.scene.grid
        if len(grid.cards) <= 10:
            self.skipTest("too few modules to scroll")
        for _ in range(6):
            self.press("DOWN", frames=3)
        self.env.frames(self.game, 20)
        scroll, most, _area = grid.scroll_span()
        self.assertGreater(scroll, 0)
        self.assertGreater(most, 0)
        # a finger dragging up scrolls further down
        start = self.tile_center(grid.index())
        with quiet():
            self.game.dispatch_input(("DRAG_START", {"pos": start}))
            self.game.dispatch_input(("DRAG_MOTION", {"pos": (start[0], start[1] - 30)}))
            self.game.dispatch_input(("DRAG_END", {"pos": (start[0], start[1] - 30)}))
        self.assertGreater(grid.scroll_span()[0], scroll)

    def test_b_at_the_first_level_leaves(self):
        self.press("B")
        self.assertEqual(self.rg.game_state, "game")

    def test_select_switches_the_strip_back_to_all(self):
        self.rg.selected_pets = [self.gg.pet_list[0]]
        self.scene.strip.refresh()
        self.assertEqual(self.scene.strip.mode(), "sel")
        self.press("SELECT")
        self.assertEqual(self.scene.strip.mode(), "all")


if __name__ == "__main__":
    unittest.main()
