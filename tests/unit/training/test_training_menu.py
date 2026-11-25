"""The training menu (scenes.scene_training, UI rework 3.0): its order, its
pages of tiles and where it reopens; the minigames' tables
(training.training_modes)."""

import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

import pygame  # noqa: E402

from core import game_globals, runtime_globals  # noqa: E402
from scenes import scene_training  # noqa: E402
from scenes.scene_training import SceneTraining  # noqa: E402
from training import training_modes  # noqa: E402
from training.training_modes import (  # noqa: E402
    BONUS_MODES, TRAINING_GAMEPLAY_IDS, TRAINING_MODES, order_training_modes)
from ui.components.minigame_grid import MinigameGrid  # noqa: E402

ALL = list(TRAINING_MODES)
#: Tiles a page
PER_PAGE = MinigameGrid.ROWS * MinigameGrid.COLUMNS


def pet(module):
    return SimpleNamespace(module=module)


class OrderTests(unittest.TestCase):
    modules = {
        "PENZ": SimpleNamespace(battle_minigame="Count Match Z"),
        "DMX": SimpleNamespace(battle_minigame="Xai Roll+Bar"),
        "DMC": SimpleNamespace(battle_minigame="None"),
    }

    def test_alphabetical_without_module_minigames(self):
        self.assertEqual(
            order_training_modes(ALL, [], self.modules),
            ["classic_shuffle", "twin", "count_bar", "count_classic", "count", "count_z", "dummy",
             "excite", "head", "mogera", "punch", "rpm", "tag"])     # "twin" is named Command

    def test_a_modules_own_training_comes_first_without_being_its_battle_minigame(self):
        """Owner, 2026-11-11: Classic Shuffle is the DMOG's and the DMC's
        minigame, "not for battle" (their battles have none); Command is the
        Twin's, battle included."""
        modules = dict(self.modules, DMOG=SimpleNamespace(battle_minigame="None"),
                       TWIN=SimpleNamespace(battle_minigame="Command"))
        for module in ("DMC", "DMOG"):
            order = order_training_modes(ALL, [pet(module)], modules)
            self.assertEqual(order[0], "classic_shuffle", module)
        self.assertEqual(order_training_modes(ALL, [pet("TWIN")], modules)[0], "twin")
        self.assertEqual(order_training_modes(ALL, [pet("PENZ")], modules)[0], "count_z")
        self.assertEqual(TRAINING_MODES["classic_shuffle"]["minigames"], ())
        self.assertEqual(TRAINING_MODES["twin"]["name"], "Command")

    def test_tag_training_is_its_own_purchase(self):
        """Owner, 2026-11-11: "it should be its own minigame (separate
        purchase)"; no two minigames share a shop entry."""
        self.assertEqual(TRAINING_GAMEPLAY_IDS["tag"], "b2c3d4e5-0002-4000-b000-00000000000a")
        self.assertEqual(len(set(TRAINING_GAMEPLAY_IDS.values())), len(TRAINING_GAMEPLAY_IDS))
        self.assertEqual(TRAINING_MODES["tag"]["min_targets"], 2)

    def test_pet_modules_come_first_in_pet_order(self):
        order = order_training_modes(
            ALL, [pet("DMX"), pet("PENZ"), pet("DMX"), pet("DMC")], self.modules)
        self.assertEqual(order[:2], ["excite", "count_z"])
        self.assertEqual(sorted(order), sorted(ALL))

    def test_a_module_minigame_the_player_does_not_own_is_skipped(self):
        order = order_training_modes(["dummy", "punch"], [pet("PENZ")], self.modules)
        self.assertEqual(order, ["dummy", "punch"])

    def test_dummy_first_puts_dummy_first_and_ignores_modules(self):
        order = order_training_modes(ALL, [pet("PENZ")], self.modules, dummy_first=True)
        self.assertEqual(order[0], "dummy")
        self.assertEqual(order[1:5], ["classic_shuffle", "twin", "count_bar", "count_classic"])


def ic_pet(stage=2, state="normal", hunger=4):
    """A pet of the IC module, which the IC wire names as its own."""
    return SimpleNamespace(module="IC", stage=stage, state=state, hunger=hunger, name="Agumon",
                           check_disturbed_sleep=lambda: None)


class SceneCase(unittest.TestCase):
    """A SceneTraining in Free Mode (every minigame owned) with an empty
    party unless a test adds to self.party."""

    @classmethod
    def setUpClass(cls):
        os.chdir(REPO_ROOT)         # tile art loads from repo-relative paths
        pygame.init()
        pygame.display.set_mode((240, 240))

    def setUp(self):
        self.party = []
        patches = [
            mock.patch.object(game_globals, "game_mode", game_globals.GAME_MODE_FREE),
            mock.patch.object(game_globals, "pet_list", self.party),
            mock.patch.object(runtime_globals, "selected_pets", []),
            mock.patch.object(runtime_globals, "training_focus", None),
            mock.patch.object(runtime_globals, "scene_training_initial_view", None),
            mock.patch.object(runtime_globals, "training_bonus_return", None),
            mock.patch.object(runtime_globals, "scene_battle_initial_view", None),
            mock.patch.object(runtime_globals, "game_state", "training"),
            mock.patch.object(runtime_globals, "game_state_update", False),
            mock.patch.object(runtime_globals, "INPUT_MODE", runtime_globals.KEYBOARD_MODE),
            mock.patch.object(SceneTraining, "_loop", False),
            # The strip reads the real party; these tests check the tiles
            mock.patch("scenes.scene_training.PartyStrip"),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def keys(self, scene):
        return [card.key for card in scene.grid.cards]

    def current(self, scene):
        return scene.grid.current().key


class MenuTests(SceneCase):
    def test_every_owned_minigame_then_random(self):
        scene = SceneTraining()
        keys = self.keys(scene)
        self.assertEqual(keys[-1], "random")
        self.assertEqual(sorted(keys[:-1]), sorted(TRAINING_MODES), "no iC Digimon: no Bonus games")

    def test_more_than_a_page_makes_pages_that_turn_round(self):
        """(Was: six a page and MORE; now eight tiles a page, L/R or the
        arrows past the edge.)"""
        scene = SceneTraining()
        pages = -(-len(scene.grid.cards) // PER_PAGE)
        self.assertGreater(pages, 1)
        self.assertEqual(scene.grid.get_total_pages(), pages)
        for page in range(1, pages):
            scene.handle_event(("R", None))
            self.assertEqual(scene.grid.current_page, page)
        scene.handle_event(("R", None))
        self.assertEqual(scene.grid.current_page, 0, "R past the last page: the first")
        scene.handle_event(("L", None))
        self.assertEqual(scene.grid.current_page, pages - 1, "L before the first: the last")

    def test_one_page_does_not_turn(self):
        owned = {"dummy", "head", "count", "punch", "mogera", "excite"}
        with mock.patch.object(game_globals, "game_mode", game_globals.GAME_MODE_PROGRESS), \
                mock.patch.object(SceneTraining, "owns_training_mode", staticmethod(lambda key: key in owned)):
            scene = SceneTraining()
        self.assertEqual(sorted(self.keys(scene)), sorted(owned | {"random"}))
        self.assertEqual(scene.grid.get_total_pages(), 1)
        self.assertFalse(scene.grid.turn_page(1))
        scene.handle_event(("R", None))
        self.assertEqual(scene.grid.current_page, 0)

    def test_the_grid_fills_the_content_above_the_strip(self):
        scene = SceneTraining()
        self.assertEqual(tuple(scene.grid.base_rect), SceneTraining.GRID_RECT)
        self.assertEqual(scene.grid.items_per_page, PER_PAGE)

    def test_pressing_past_the_edge_turns_the_page(self):
        scene = SceneTraining()
        grid = scene.grid
        scene.ui_manager.set_focused_component(grid)
        grid.go_to(0)
        last_page = grid.get_total_pages() - 1
        scene.handle_event(("LEFT", None))
        self.assertEqual(grid.current_page, last_page)      # LEFT off the first page: the last
        scene.handle_event(("RIGHT", None))
        self.assertEqual(grid.current_page, 0)
        self.assertEqual(grid.index(), 0, "back on the first page at the row's first tile")

        grid.go_to(MinigameGrid.COLUMNS - 1)                  # the first row's last tile
        scene.handle_event(("RIGHT", None))
        self.assertEqual(grid.current_page, 1)
        self.assertEqual(grid.index(), PER_PAGE, "RIGHT enters a page at the row's first column")

    def test_moving_inside_the_grid_does_not_turn_the_page(self):
        scene = SceneTraining()
        scene.ui_manager.set_focused_component(scene.grid)
        scene.grid.go_to(0)
        scene.handle_event(("RIGHT", None))
        self.assertEqual(scene.grid.current_page, 0)
        self.assertEqual(scene.grid.index(), 1)

    def test_reopens_on_the_minigame_last_chosen(self):
        scene = SceneTraining()
        last = self.keys(scene)[-2]                         # the last minigame, before RANDOM
        scene.select_training(last)                         # no Digimon, so it does not start
        self.assertIsNone(scene.mode)
        self.assertEqual(runtime_globals.training_focus, last)

        reopened = SceneTraining()
        self.assertEqual(self.current(reopened), last)
        self.assertEqual(reopened.grid.current_page, reopened.grid.get_total_pages() - 1)

    def test_returning_from_a_minigame_keeps_its_page(self):
        scene = SceneTraining()
        key = self.keys(scene)[-2]
        scene.grid.go_to(len(scene.grid.cards) - 2)
        scene._hide_menu()
        self.assertFalse(scene.grid.visible)
        scene._show_menu()
        self.assertTrue(scene.grid.visible)
        self.assertEqual(self.current(scene), key)
        self.assertTrue(scene.grid.focused)

    def test_random_needs_a_playable_minigame(self):
        scene = SceneTraining()
        random_card = scene.grid.cards[-1]
        with mock.patch.object(scene_training, "training_targets", return_value=[]), \
                mock.patch.object(scene, "start_training") as start:
            scene._on_start(random_card)
        start.assert_not_called()

        one_pet = [SimpleNamespace(module="DMC", check_disturbed_sleep=lambda: None)]
        with mock.patch.object(scene_training, "training_targets", return_value=one_pet):
            pool = scene._random_pool()
            with mock.patch.object(scene, "start_training") as start:
                for _ in range(40):
                    scene._on_start(random_card)
        picked = {call.args[0] for call in start.call_args_list}
        self.assertNotIn("head", pool)                      # needs two Digimon
        self.assertNotIn("tag", pool)
        self.assertTrue(picked)
        self.assertLessEqual(picked, set(pool))


class BonusTests(SceneCase):
    """The iC's minigames (BONUS_MODES): tiles among the others while an iC
    Digimon is in the party (owner, 2026-10-06 and 2026-11-07)."""

    def test_rpm_uses_its_own_icon(self):
        """Its animated icon (the static tiles of assets/ui/training/ went
        on 2026-11-24)."""
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "assets", "ui", "minigame_icons", "rpm.png")))
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "assets", "ui", "minigame_icons", "rpm.json")))

    def test_the_ic_games_need_an_ic_digimon_in_the_party(self):
        self.party.append(SimpleNamespace(module="DMC", stage=2, state="normal"))
        self.assertFalse(set(BONUS_MODES) & set(self.keys(SceneTraining())))
        self.party.append(ic_pet(stage=0))           # an egg does not count
        self.assertFalse(set(BONUS_MODES) & set(self.keys(SceneTraining())))
        self.party.append(ic_pet())
        keys = self.keys(SceneTraining())
        self.assertLessEqual(set(BONUS_MODES), set(keys))

    def test_the_six_ic_games_come_with_the_partys_own_in_device_order(self):
        self.party.append(ic_pet())
        scene = SceneTraining()
        bonus = [card for card in scene.grid.cards if card.key in BONUS_MODES]
        self.assertEqual([card.key for card in bonus], list(BONUS_MODES))
        self.assertEqual(len(bonus), 6)
        for card in bonus:
            self.assertTrue(card.featured, card.key)
        keys = self.keys(scene)
        first = keys.index(next(iter(BONUS_MODES)))
        rest = [card.key for card in scene.grid.cards[first:] if not card.featured]
        self.assertEqual(keys[first:first + 6], list(BONUS_MODES), "together, before the others")
        self.assertEqual(rest[-1], "random")

    def test_only_ic_digimon_play_the_ic_games(self):
        """An iC Digimon in the party, a non-iC one selected: none of the
        iC's games lets the selection in."""
        self.party.append(ic_pet())
        dmc = SimpleNamespace(module="DMC", stage=2, state="normal")
        scene = SceneTraining()
        with mock.patch.object(scene_training, "training_targets", return_value=[dmc]):
            self.assertEqual(scene._takers([dmc], "gotcha"), [])
            self.assertEqual(scene._playable("gotcha"), "No Digimon can play it now")
            self.assertEqual(scene._takers([dmc], "dummy"), [dmc])

    def test_only_ic_digimon_are_bonus_targets(self):
        other = SimpleNamespace(module="DMC", stage=2, state="normal")
        mine = ic_pet()
        with mock.patch.object(training_modes, "get_training_targets", return_value=[other, mine]):
            self.assertEqual(training_modes.bonus_targets(), [mine])

    def test_bonus_minigames_are_neither_sold_nor_trained(self):
        for key in BONUS_MODES:
            self.assertNotIn(key, TRAINING_GAMEPLAY_IDS)
            self.assertNotIn(key, TRAINING_MODES)

    def test_from_the_specials_hub_exit_returns_there(self):
        self.party.append(ic_pet())
        runtime_globals.scene_training_initial_view = "bonus"
        runtime_globals.training_bonus_return = ("specials", {"module_name": "IC"})
        runtime_globals.training_focus = "mogera"
        scene = SceneTraining()
        self.assertEqual(self.current(scene), next(iter(BONUS_MODES)), "opens on the iC's first game")
        self.assertIsNone(runtime_globals.scene_training_initial_view)
        self.assertIsNone(runtime_globals.training_bonus_return)
        scene.on_exit()
        self.assertEqual(runtime_globals.game_state, "battle")
        self.assertEqual(runtime_globals.scene_battle_initial_view,
                         ("specials", {"module_name": "IC"}))

    def test_an_unwritten_minigame_has_no_tile_and_does_not_start(self):
        # Every Bonus minigame is written now (Gotcha!, 2026-10-20): one is
        # taken back to unwritten (cls None) for the test.
        self.party.append(ic_pet())
        with mock.patch.dict(BONUS_MODES["gotcha"], {"cls": None}):
            scene = SceneTraining()
            self.assertNotIn("gotcha", self.keys(scene))
            with mock.patch.object(scene_training, "training_targets", return_value=[ic_pet()]):
                self.assertFalse(scene.start_training("gotcha"))
                self.assertIsNone(scene.mode)
                self.assertEqual(scene.phase, "menu")
                self.assertNotIn("gotcha", scene._random_pool(), "RANDOM picks only what is written")
                self.assertIn("shuffle", scene._random_pool())

    def test_building_smash_starts(self):
        self.party.append(ic_pet())
        scene = SceneTraining()
        targets = [ic_pet(hunger=4)]
        ic_module = SimpleNamespace(currencies=[], folder_path=os.path.join(REPO_ROOT, "modules", "IC"),
                                    training_uses_battle_cost=True, battle_cost_type="Hunger",
                                    battle_cost_amount=1)
        with mock.patch.object(runtime_globals, "game_modules", {"IC": ic_module}), \
                mock.patch.object(scene_training, "training_targets", return_value=targets), \
                mock.patch("training.training.get_training_targets", return_value=targets), \
                mock.patch("training.ic_minigame.get_training_targets", return_value=targets), \
                mock.patch("utils.event_utils.advance_rotation"):
            self.assertTrue(scene.select_training("building_smash"))
        self.assertIsInstance(scene.mode, BONUS_MODES["building_smash"]["cls"])
        self.assertEqual(scene.mode.phase, "alert", "READY first, as every minigame")
        self.assertEqual(targets[0].hunger, 3)

    def test_the_scene_hands_a_minigame_every_button(self):
        # The minigame sorts A from B (Training.handle_input)
        scene = SceneTraining()
        scene.phase = "building_smash"
        scene.mode = SimpleNamespace(phase="currency", CANCEL="B", handle_input=mock.Mock())
        for button in ("A", "SELECT", "L", "R", "LEFT"):
            self.assertTrue(scene.handle_event((button, None)))
        self.assertEqual([call.args[0][0] for call in scene.mode.handle_input.call_args_list],
                         ["A", "SELECT", "L", "R", "LEFT"])

    def test_a_plays_and_b_cancels_in_every_minigame(self):
        # Owner, 2026-11-07: the same action and cancel buttons everywhere,
        # A and B only; A never skips, B leaves the play for the menu and
        # steps through the show after it.
        from training.training import Training
        mode = Training.__new__(Training)
        mode.animated_sprite = mock.Mock()
        mode.finish_training = mock.Mock()
        mode.handle_event = mock.Mock()
        mode.phase = "currency"
        for button in ("A", "LCLICK", "START", "SELECT", "Y", "X", "L", "R", "RCLICK"):
            # (Y is the shaking minigames' own button, and this one has none)
            mode.handle_input((button, None))
        mode.finish_training.assert_not_called()
        mode.handle_event.assert_not_called()
        mode.handle_input(("B", None))
        mode.finish_training.assert_called_once()
        mode.phase = "charge"
        mode.handle_input(("A", None))
        mode.handle_event.assert_called_once_with(("A", None))
        mode.handle_input(("B", None))
        self.assertEqual(mode.phase, "exit")
        mode.phase, mode.frame_counter = "attack_move", 5
        mode.handle_input(("B", None))
        self.assertEqual((mode.phase, mode.frame_counter), ("result", 0))

    def test_one_focus_for_every_minigame(self):
        """(Was: each list, main and Bonus, reopened on its own last game;
        now one grid, one remembered tile.)"""
        self.party.append(ic_pet())
        runtime_globals.training_focus = "gotcha"
        self.assertEqual(self.current(SceneTraining()), "gotcha")
        runtime_globals.training_focus = "mogera"
        self.assertEqual(self.current(SceneTraining()), "mogera")


if __name__ == "__main__":
    unittest.main()
