"""The card collection (owner, 2026-10-20, from screenshots at 240x240), in
the Library's CARDS tab (scenes/library_views/cards.py) since the Library of
2026-11-20 replaced the Collection scene:

1. "Some texts are drawn over each other": the tab is drawn at 1x and scaled
   whole; it draws without an error at every resolution the game offers.
2. "No drag or scroll-wheel support in the grid": the wheel and a drag turn
   the grid's pages; the selection stays on the page shown.
3. "An option to show only obtained cards": the default, ALL shows every
   card (test_library_scene.test_all_shows_the_missing_cards_too).
4. "Show how many copies of each card the player has": x<copies> under the
   card.
6. "The card grid is not horizontally centred."
7. Shiny cards shimmer in holo foil (`ui.card_holo`), over the art only.

(5, the old bottom row's place, went with the old scene: the device, ALL and
READ are the tab's own bar. The faces' RLE encoding for the Pi is
test_library_scene.test_the_cards_are_a_grid_with_their_controls_under_it.)
"""
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")

#: Every resolution the scene sweep covers (tests/release/scene_sweep.py),
#: with the window sizes between the UI's whole scales (360x360).
RESOLUTIONS = ["240x240", "360x360", "480x480", "720x720", "960x960", "320x240",
               "240x320", "800x480", "1280x720", "1400x640", "1920x1080"]


@unittest.skipUnless(os.path.isdir(os.path.join(MODULES, "IC")), "the IC module is not present")
class CollectionScene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.at("240x240")

    def at(self, res, input_mode=None):
        """Back to the fixture at *res* (the harness rebuilds the canvas)."""
        env = self.env
        env.w, env.h = (int(x) for x in res.split("x"))
        env.reset(input_mode=input_mode) if input_mode is not None else env.reset()
        from scenes.scene_library import SceneLibrary
        SceneLibrary.memory.clear()

    def ic_plates(self):
        from utils import card_utils
        cards = card_utils.ordered_cards(card_utils.get_module_cards("IC")["cards"])
        return [card for card in cards if card.get("type") == "iD Plate"]

    def open(self, obtained_only=True):
        """The CARDS tab on the iC's cards."""
        from harness import quiet
        with quiet():
            game = self.env.game("collection")
        self.env.frames(game, 12)
        pane = game.scene.view.pane
        self.assertEqual(game.scene.view.key, "cards")
        pane.m = pane.mods.index("IC")
        pane.sel = 0
        pane.obtained_only = obtained_only
        game.scene.view.needs_redraw = True
        self.env.frames(game, 2)
        return game, game.scene, pane

    def screen_point(self, game, x, y):
        """A point of the pane's canvas (1x) on the screen."""
        view, m = game.scene.view, game.scene.ui_manager
        return (m.ui_offset_x + int((view.RECT[0] + view.PANE[0] + x) * m.ui_scale),
                m.ui_offset_y + int((view.RECT[1] + view.PANE[1] + y) * m.ui_scale))

    # ------------------------------------------------------------ 1
    def test_the_cards_draw_at_every_resolution(self):
        from utils import card_utils
        for res in RESOLUTIONS:
            with self.subTest(res=res):
                self.at(res)
                card_utils.add_card_copy("IC", self.ic_plates()[0]["id"])
                game, scene, pane = self.open(obtained_only=False)
                self.env.frames(game, 3)
                self.assertTrue(pane.rows)
                self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ 2
    def test_the_wheel_turns_the_page(self):
        self.at("240x240", input_mode=self.env.rg.MOUSE_MODE)
        game, scene, pane = self.open(obtained_only=False)
        self.assertGreater(pane.pages(), 1)
        inside = self.screen_point(game, 60, 40)
        self.env.rg.game_input.mouse_position = inside
        game.dispatch_input(("MOUSE_MOTION", {"pos": inside}))
        game.dispatch_input(("SCROLL", {"amount": 1, "direction": "DOWN"}))
        self.assertEqual(pane.sel // pane.per, 1, "the next page")
        self.assertIn("menu", self.env.sounds)
        game.dispatch_input(("SCROLL", {"amount": 1, "direction": "UP"}))
        self.assertEqual(pane.sel // pane.per, 0)
        self.assertEqual(pane.level, "grid", "the wheel opens nothing")

    def test_a_drag_turns_the_page_and_selects_nothing(self):
        for mode in (self.env.rg.MOUSE_MODE, self.env.rg.TOUCH_MODE):
            with self.subTest(mode=mode):
                self.at("240x240", input_mode=mode)
                game, scene, pane = self.open(obtained_only=False)
                start, end = self.screen_point(game, 180, 60), self.screen_point(game, 120, 60)
                game.dispatch_input(("DRAG_START", {"pos": start}))
                game.dispatch_input(("DRAG_MOTION", {"pos": end, "start_pos": start}))
                game.dispatch_input(("DRAG_END", {"pos": end, "start_pos": start}))
                self.env.frames(game, 3)
                self.assertEqual(pane.sel // pane.per, 1, "a drag to the left: the next page")
                self.assertEqual(pane.level, "grid", "a drag selects nothing")

    def test_the_arrows_walk_the_page_shown(self):
        game, scene, pane = self.open(obtained_only=False)
        pane.page(1)
        first = pane.per
        self.assertEqual(pane.sel, first, "a page turn takes the selection along")
        self.env.press(game, "RIGHT")
        self.assertEqual(pane.sel, first + 1)

    # ------------------------------------------------------------ 3
    def test_only_the_obtained_cards_show_at_first(self):
        from utils import card_utils
        plates = self.ic_plates()
        card_utils.add_card_copy("IC", plates[3]["id"])
        card_utils.add_card_copy("IC", plates[7]["id"])
        game, scene, pane = self.open()
        self.assertTrue(pane.obtained_only)
        self.assertEqual([c["id"] for c in pane.rows], [plates[3]["id"], plates[7]["id"]])
        self.assertEqual(pane.stats("IC")[0], 2, "the bar counts the cards obtained")

    def test_with_nothing_obtained_the_grid_says_so(self):
        from ui import library_kit as kit
        game, scene, pane = self.open()
        self.assertEqual(pane.rows, [])
        with patch.object(kit, "T", wraps=kit.T) as text:
            scene.view.needs_redraw = True
            self.env.frames(game, 1)
        self.assertIn("No cards obtained yet", [c.args[1] for c in text.call_args_list])
        self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ 4
    def test_a_card_shows_how_many_copies_the_player_has(self):
        from ui import library_kit as kit
        from utils import card_utils
        plate = self.ic_plates()[0]
        for _ in range(2):
            card_utils.add_card_copy("IC", plate["id"])
        card_utils.add_card_copy("IC", plate["id"], physical=True)
        game, scene, pane = self.open()
        with patch.object(kit, "L", wraps=kit.L) as lcd:
            scene.view.needs_redraw = True
            self.env.frames(game, 1)
        self.assertIn("x3 P", [c.args[1] for c in lcd.call_args_list])

    # ------------------------------------------------------------ 6
    def test_the_card_grid_is_centred(self):
        game, scene, pane = self.open(obtained_only=False)
        row = [pane.cell(i) for i in range(pane.cols)]
        left, right = row[0].left, pane.w - (row[-1].right + 2)
        self.assertLessEqual(abs(left - right), 1)

    # ------------------------------------------------------------ 7
    def test_a_shiny_card_shimmers_in_the_grid_and_on_its_page(self):
        from ui import card_holo
        from utils import card_utils
        shiny, plain = self.ic_plates()[:2]
        card_utils.add_card_copy("IC", shiny["id"], shiny=True)
        card_utils.add_card_copy("IC", plain["id"])
        game, scene, pane = self.open()
        with patch.object(card_holo, "draw_holo", wraps=card_holo.draw_holo) as holo:
            scene.view.needs_redraw = True
            self.env.frames(game, 1)
            self.assertEqual({c.args[1]["id"] for c in holo.call_args_list}, {shiny["id"]})
            holo.reset_mock()
            pane.sel = [c["id"] for c in pane.rows].index(shiny["id"])
            self.env.press(game, "A")
            self.env.frames(game, 12)
            self.assertEqual(pane.level, "view")
            self.assertEqual({c.args[1]["id"] for c in holo.call_args_list}, {shiny["id"]})
        self.assertEqual(self.env.error_logs(), [])


if __name__ == "__main__":
    unittest.main()
