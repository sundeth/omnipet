"""The adventure's screen and its choices between rounds (UI rework 3.0,
2026-11-17; battle_views/adventure_trail_view.py, adventure_fight_view.py;
utilities/claude/docs/battle-scene-plan.md, "the adventure screens").

    python -B tests/game/battle/test_adventure_trail.py

The trail: left/right on it choose a reached area (never one not reached),
a tap on a stop chooses it; VIEW turns it into the board (remembered for the
module) where up/down go a row; FIGHT fights the chosen area. The items: a
drawer, one item a module at a time, the one in use shown on ITEMS until it
wears off (after leaving and coming back too). Between rounds: B moves the
cursor and never acts; the items before a round take one weapon.
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "support"))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class AdventureTrail(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    # ------------------------------------------------------------ helpers
    def open(self, module_name, input_mode=None, prepare=None, fresh_memory=True, enter=True):
        """The module's adventure screen, a battle-ready pet of it alone in
        the party; *prepare(pet)* runs before the scene opens. A module with
        several journeys opens on their list: *enter* goes into the one
        under the cursor."""
        if bf.installed(module_name) is None:
            self.skipTest(f"{module_name} not installed")
        from scenes.battle_views.adventure_trail_view import AdventureTrailView
        from scenes.battle_views.battle_tabs_view import BattleTabsView
        env = self.env
        bf.fresh(env, seed=1, input_mode=input_mode or env.rg.KEYBOARD_MODE)
        pet = bf.ensure_battle_record(bf.battle_pet(module_name))
        bf.set_party(env, [pet])
        env.gg.battle_effects.clear()
        if prepare:
            prepare(pet)
        if fresh_memory:
            AdventureTrailView._boards, AdventureTrailView._picked, AdventureTrailView._journeys = set(), {}, {}
        BattleTabsView._tab, BattleTabsView._focus = "adventure", {}
        game = env.game("battle")
        env.frames(game, 20)
        view = game.scene.current_view
        self.assertTrue(view.show_card(f"adv:{module_name}"))
        if input_mode == env.rg.TOUCH_MODE:
            self.env.frames(game, 3)
            self.tap(game, view.card_rect(f"adv:{module_name}"), frames=40)
        else:
            self.press(game, "A", frames=40)
        self.assertEqual(game.scene.current_view_name, "adventure")
        view = game.scene.current_view
        if view.picking and enter:                          # several journeys: the list first
            self.enter_journey(game, view, input_mode=input_mode)
        return game, view, pet

    def enter_journey(self, game, view, journey=None, input_mode=None):
        """The journey list's row of *journey* (the one under the cursor when
        None) chosen: by A, or a tap in touch mode."""
        self.assertTrue(view.picking)
        key = f"pick:{journey}" if journey else view.grid.current().key
        if input_mode == self.env.rg.TOUCH_MODE:
            self.tap(game, view.card_rect(key), frames=40)
        else:
            view.grid.go_to([c.key for c in view.grid.cards].index(key))
            self.press(game, "A", frames=40)
        self.assertFalse(view.picking, "the journey list stayed")

    def press(self, game, *actions, frames=4):
        for action in actions:
            self.env.press(game, action)
            self.env.frames(game, frames)

    def tap(self, game, rect, frames=30):
        self.assertIsNotNone(rect, "not on screen")
        self.env.tap(game, rect.center)
        self.env.frames(game, frames)

    def at_area(self, module, journey_id, area):
        def prepare(pet):
            from utils import journey_progress
            journey = bf.installed(module).journey(journey_id)
            first = journey.area_at(area).rounds[0].round
            journey_progress.set_position(journey, area, first)
        return prepare

    def give(self, module_name, *names):
        from utils.inventory_utils import add_to_inventory, get_item_by_name
        items = []
        for name in names:
            item = get_item_by_name(module_name, name)
            if item is None:
                self.skipTest(f"{module_name} has no {name}")
            add_to_inventory(item.id, 2)
            items.append(item)
        return items

    # ------------------------------------------------------------ the trail
    def test_the_screen_is_the_modules_and_fight_is_one_press_away(self):
        game, view, _pet = self.open("DMC")
        self.assertEqual(game.scene.title, "DMC")
        self.assertEqual(view.grid.current().key, "fight")
        self.assertEqual(view._fight_spot(), (1, 1))
        self.press(game, "A", frames=40)
        self.assertEqual(game.scene.current_view_name, "adventure_battle")
        self.assertTrue(game.scene.current_view.items_chosen)

    def test_left_and_right_choose_a_reached_area(self):
        game, view, _pet = self.open("DMC", prepare=self.at_area("DMC", "adventure", 3))
        self.assertEqual(view.node()["area"], 3)
        self.press(game, "UP")
        self.assertEqual(view.grid.current().key, "trail")
        self.press(game, "LEFT")
        self.assertEqual(view.node()["area"], 2)
        self.press(game, "RIGHT", "RIGHT")
        self.assertEqual(view.node()["area"], 3, "an area not reached was chosen")
        self.press(game, "LEFT", "LEFT")
        self.assertEqual(view.node()["area"], 1)
        self.press(game, "A", frames=40)                    # A on the trail fights
        self.assertEqual(game.scene.current_view_name, "adventure_battle")
        encounter = game.scene.current_view.battle_encounter
        self.assertEqual(encounter.area, 1)

    def test_a_tap_on_a_stop_chooses_it(self):
        game, view, _pet = self.open("DMC", input_mode=self.env.rg.TOUCH_MODE,
                                     prepare=self.at_area("DMC", "adventure", 3))
        self.tap(game, view.stop_rect(view.sel - 1), frames=10)
        self.assertEqual(view.node()["area"], 2)
        self.assertEqual(game.scene.current_view_name, "adventure", "a tap on a stop fought")
        self.tap(game, view.card_rect("fight"), frames=40)
        self.assertEqual(game.scene.current_view.battle_encounter.area, 2)

    def test_view_turns_the_trail_into_the_board_and_is_remembered(self):
        game, view, _pet = self.open("PENZ", prepare=self.at_area("PENZ", "adventure", 14))
        self.assertFalse(view.board)
        self.tap(game, view.card_rect("view"), frames=30)
        self.assertTrue(view.board)
        self.press(game, "DOWN")                            # VIEW -> the board
        self.assertEqual(view.grid.current().key, "trail")
        self.press(game, "UP")
        self.assertEqual(view.node()["area"], 8, "up goes a row of six")
        self.press(game, "DOWN")
        self.assertEqual(view.node()["area"], 14)
        self.press(game, "DOWN")
        self.assertEqual(view.grid.current().key, "fight", "down past the reached areas leaves the board")
        self.press(game, "B", frames=10)
        self.assertEqual(game.scene.current_view_name, "main_menu")
        game, view, _pet = self.open("PENZ", fresh_memory=False)
        self.assertTrue(view.board, "the board was not remembered")

    # ------------------------------------------------------------ journeys
    def test_several_journeys_open_on_their_list(self):
        """The iC (10X, 20X Coliseum): the card opens the journey list, the
        last one entered under the cursor; A goes in, BACK returns to the
        list, A on the header opens it, BACK from it is the tab."""
        game, view, _pet = self.open("IC", enter=False)
        ids = [j.id for j in view.journeys]
        if len(ids) < 2:
            self.skipTest("the iC has one adventure journey")
        self.assertTrue(view.picking)
        self.assertEqual([c.key for c in view.grid.cards], [f"pick:{i}" for i in ids])
        self.assertIsNone(view.card_rect("fight"), "FIGHT shows over the list")
        self.press(game, "DOWN")
        self.press(game, "A", frames=40)
        self.assertFalse(view.picking)
        self.assertEqual(view.journey.id, ids[1])
        self.assertEqual(view.grid.current().key, "fight")
        self.assertEqual(game.scene.title, "IC")
        self.press(game, "B", frames=30)                    # back to the list, on that journey
        self.assertTrue(view.picking)
        self.assertEqual(game.scene.current_view_name, "adventure")
        self.assertEqual(view.grid.current().key, f"pick:{ids[1]}")
        self.press(game, "A", frames=40)
        self.press(game, "UP", "UP")                        # the header opens the list
        self.assertEqual(view.grid.current().key, "journey")
        self.press(game, "A", frames=40)
        self.assertTrue(view.picking)
        self.press(game, "B", frames=10)
        self.assertEqual(game.scene.current_view_name, "main_menu")
        # Opened again: the journey left under the cursor
        game, view, _pet = self.open("IC", enter=False, fresh_memory=False)
        self.assertEqual(view.grid.current().key, f"pick:{ids[1]}")
        self.assertEqual(bf.battle_errors(self.env), [])

    def test_a_tap_on_a_journey_goes_in(self):
        game, view, _pet = self.open("DMX", input_mode=self.env.rg.TOUCH_MODE, enter=False)
        self.assertTrue(view.picking)
        self.enter_journey(game, view, "xc_xd", input_mode=self.env.rg.TOUCH_MODE)
        self.assertEqual(view.journey.id, "xc_xd")
        self.tap(game, view.card_rect("fight"), frames=40)
        self.assertEqual(game.scene.current_view_name, "adventure_battle")
        self.assertEqual(game.scene.current_view.battle_encounter.journey.id, "xc_xd")

    def test_an_area_icon_is_drawn_on_the_trail(self):
        game, view, _pet = self.open("IC")
        icon = view._area_icon(view.node()["area"])
        if not view.journey.area_at(view.node()["area"]).icon:
            self.skipTest("the iC's areas have no icon")
        self.assertIsNotNone(icon)
        self.assertLessEqual(icon.get_height(), 32)
        self.assertEqual(bf.battle_errors(self.env), [])

    # ------------------------------------------------------------ items
    def test_one_item_at_a_time_and_the_one_in_use_shows(self):
        from utils import battle_items
        module = bf.installed("IC")
        if module is None:
            self.skipTest("IC not installed")

        def prepare(pet):
            self.give("IC", "Digi Cannon", "Silver Robe")
        game, view, _pet = self.open("IC", prepare=prepare)
        self.assertIsNotNone(view.card_rect("items"))
        self.press(game, "RIGHT", "A", frames=30)           # ITEMS
        self.assertTrue(view.drawer)
        keys = [c.key for c in view.grid.cards]
        self.assertTrue(all(k.startswith("item:") for k in keys))
        cannon = next(c for c in view.grid.cards if c.item.name == "Digi Cannon")
        view.grid.go_to(view.grid.cards.index(cannon))
        self.press(game, "A", frames=30)
        self.assertFalse(view.drawer, "the drawer stayed open after the item")
        self.assertEqual(battle_items.active_item(module).name, "Digi Cannon")
        items = next(c for c in view.grid.cards if c.key == "items")
        self.assertIn("in use", items.description)
        robe = next(i for i in module.items if i.name == "Silver Robe")
        self.assertIn("already applied", battle_items.refusal(robe))
        self.assertIsNone(battle_items.use_battle_item(robe, [_pet]), "a second buff was taken")
        # The drawer: the robe dimmed, saying why
        view.open_items()
        self.env.frames(game, 10)
        robe_card = next(c for c in view.grid.cards if c.item.name == "Silver Robe")
        self.assertIn("already applied", robe_card.disabled or "")
        self.press(game, "B", frames=10)
        self.assertFalse(view.drawer)
        self.assertEqual(game.scene.current_view_name, "adventure")
        # Leave and come back: still in use (B: the journey list, the tab)
        self.press(game, "B", frames=10)
        self.assertTrue(view.picking)
        self.press(game, "B", frames=10)
        self.assertEqual(game.scene.current_view_name, "main_menu")
        game = self.env.game("battle")
        self.env.frames(game, 20)
        game.scene.current_view.show_card("adv:IC")
        self.press(game, "A", frames=40)
        view = game.scene.current_view
        self.enter_journey(game, view)
        items = next(c for c in view.grid.cards if c.key == "items")
        self.assertIn("Digi Cannon in use", items.description)

    # ------------------------------------------------------------ Random
    def test_a_random_module_fights_at_once(self):
        module = bf.installed("XWM")
        if module is None or not module.available_adventure_journeys():
            self.skipTest("XWM not installed")
        if module.available_adventure_journeys()[0].style != "Random":
            self.skipTest("XWM's journey is not Random")
        from scenes.battle_views.battle_tabs_view import BattleTabsView
        env = self.env
        bf.fresh(env, seed=1, input_mode=env.rg.KEYBOARD_MODE)
        bf.set_party(env, [bf.ensure_battle_record(bf.battle_pet("XWM"))])
        BattleTabsView._tab, BattleTabsView._focus = "adventure", {}
        game = env.game("battle")
        env.frames(game, 20)
        game.scene.current_view.show_card("adv:XWM")
        self.press(game, "A", frames=40)
        self.assertEqual(game.scene.current_view_name, "adventure_battle")

    # ------------------------------------------------------------ between rounds
    def _fight(self, module_name, prepare=None):
        game, view, pet = self.open(module_name, prepare=prepare)
        self.press(game, "A", frames=40)
        fight = game.scene.current_view
        self.assertEqual(game.scene.current_view_name, "adventure_battle")
        return game, fight, pet

    def test_continue_b_moves_to_retire_and_never_acts(self):
        game, fight, _pet = self._fight("DMC")
        encounter = fight.battle_encounter
        with mock.patch.object(encounter, "do_retire") as retire, \
                mock.patch.object(encounter, "do_continue_battle") as go_on:
            encounter.phase = "retire_check"
            fight.update()
            self.assertIsNotNone(fight._prompt)
            self.assertEqual(fight._prompt.key(), "continue")
            self.press(game, "B")
            self.assertEqual(fight._prompt.key(), "retire")
            retire.assert_not_called()
            self.press(game, "B")
            retire.assert_not_called()
            self.press(game, "RIGHT", "A")
            go_on.assert_called_once()
        fight.draw(self.env.rg.render_surface)

    def test_the_prompt_is_a_grid_its_buttons_take_taps(self):
        """The prompt's buttons are a MinigameGrid's tiles (2026-11-24): the
        standard cursor, and a tap on one acts at once."""
        from ui.components.minigame_grid import MinigameGrid
        game, fight, _pet = self._fight("DMC")
        encounter = fight.battle_encounter
        with mock.patch.object(encounter, "do_retire") as retire, \
                mock.patch.object(encounter, "do_continue_battle") as go_on:
            encounter.phase = "retire_check"
            fight.update()
            self.assertIsInstance(fight._grid, MinigameGrid)
            self.assertIs(game.scene.ui_manager, fight._grid.manager)
            self.assertEqual([c.key for c in fight._grid.cards], ["retire", "continue"])
            self.assertEqual(fight._grid.current().key, "continue", "the cursor on the way on")
            self.env.frames(game, 12)
            fight.draw(self.env.rg.render_surface)
            rect = fight._grid.card_rect(0)
            self.assertIsNotNone(rect)
            self.env.tap(game, rect.center)
            retire.assert_called_once()
            go_on.assert_not_called()
        self.assertIsNone(fight._grid, "the prompt's grid left with it")

    def test_round_items_take_one_weapon(self):
        from utils import battle_items
        module = bf.installed("IC")
        if module is None:
            self.skipTest("IC not installed")
        if battle_items.item_use_timing(module) != battle_items.BATTLE_ITEM_USE_ROUND:
            self.skipTest("the iC does not use items every round")

        def prepare(pet):
            self.give("IC", "Digi Cannon", "Silver Robe")
        game, fight, pet = self._fight("IC", prepare=prepare)
        self.assertIsNone(fight._prompt, "the items were asked again before the first round")
        encounter = fight.battle_encounter
        with mock.patch.object(encounter, "end_battle_items_and_proceed") as proceed:
            encounter.phase = "battle_items"
            fight.update()
            prompt = fight._prompt
            self.assertIsNotNone(prompt)
            self.assertEqual(prompt.key(), "fight")
            self.press(game, "LEFT", "LEFT")
            first = prompt.key()
            self.assertTrue(first.startswith("item:"))
            self.press(game, "A")
            self.assertIsNotNone(battle_items.active_item(module))
            self.assertEqual(prompt.key(), "fight")
            before = battle_items.active_item(module).id
            self.press(game, "LEFT", "A")
            self.assertEqual(battle_items.active_item(module).id, before, "a second weapon was taken")
            fight.draw(self.env.rg.render_surface)
            self.press(game, "B")
            self.assertEqual(prompt.key(), "fight")
            proceed.assert_not_called()
            self.press(game, "A")
            proceed.assert_called_once()

    def test_an_events_battle_asks_for_items_first(self):
        """A battle not started from the adventure's screen (an event's):
        the items before it, FIGHT then starts it."""
        module = bf.installed("IC")
        if module is None:
            self.skipTest("IC not installed")
        from scenes.battle_views.adventure_fight_view import AdventureFightView
        env = self.env
        bf.fresh(env, seed=1, input_mode=env.rg.KEYBOARD_MODE)
        pet = bf.ensure_battle_record(bf.battle_pet("IC"))
        bf.set_party(env, [pet])
        env.gg.battle_effects.clear()
        self.give("IC", "Digi Cannon")
        game = env.game("battle")
        env.frames(game, 10)
        scene = game.scene
        scene._change_view("adventure_battle", module=module, area=1, round_num=1, journey="adventure")
        fight = scene.current_view
        self.assertIsInstance(fight, AdventureFightView)
        self.assertIsNone(fight.battle_encounter)
        self.assertEqual(fight._prompt.kind, "items")
        fight.draw(env.rg.render_surface)
        self.press(game, "A")
        self.assertIsNotNone(fight.battle_encounter, "FIGHT did not start the battle")


class BattleItemRule(unittest.TestCase):
    """battle_items.refusal: one battle item a module at a time."""

    def test_refusal(self):
        sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "src"))
        from types import SimpleNamespace
        from core import game_globals
        from utils import battle_items
        cannon = SimpleNamespace(id="m:cannon", name="Cannon", module="M")
        robe = SimpleNamespace(id="m:robe", name="Robe", module="M")
        other = SimpleNamespace(id="n:x", name="X", module="N")
        saved = dict(game_globals.battle_effects)
        try:
            game_globals.battle_effects.clear()
            with mock.patch("utils.inventory_utils.get_item_by_id",
                            side_effect=lambda i: {"m:cannon": cannon, "m:robe": robe, "n:x": other}.get(i)):
                self.assertIsNone(battle_items.refusal(cannon))
                game_globals.battle_effects["attack"] = {"module": "M", "boost_time": 1, "item_id": "m:cannon",
                                                         "amount": 1}
                self.assertEqual(battle_items.active_item("M"), cannon)
                self.assertIn("already applied", battle_items.refusal(cannon))
                self.assertIn("already applied", battle_items.refusal(robe))
                self.assertIsNone(battle_items.refusal(other), "another module's item was refused")
                game_globals.battle_effects["attack"]["boost_time"] = 0
                self.assertIsNone(battle_items.active_item("M"), "a spent effect still counts")
        finally:
            game_globals.battle_effects.clear()
            game_globals.battle_effects.update(saved)


if __name__ == "__main__":
    unittest.main()
