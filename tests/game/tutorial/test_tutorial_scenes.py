# -*- coding: utf-8 -*-
"""The tutorial's scenes on the 1.1 UI (UI rework 3.0), in the running game.

The tutorial embeds the scenes the game opens, each gated by a subclass in
src/scenes/tutorial_scenes/ (ported 2026-11-20 from the old training and
battle scenes and SceneConnect):

    TutorialTraining  SceneTraining: one page, the Dummy first and the only
                      tile that starts; LOOP, EXIT and the strip take no
                      focus; B and SELECT refused; the player's remembered
                      tile untouched; the Dummy over tells the tutorial
                      instead of leaving for the main screen
    TutorialBattle    SceneBattle: the ADVENTURE tab, the Tutorial's card
                      under the cursor and the only one enabled; the tabs do
                      not turn; its adventure screen with only FIGHT; EXIT,
                      BACK and B refused
    TutorialShop      SceneShop: the front; Omninet's door only when allowed;
                      BACK, EXIT, B and USER refused; the other shelves too

The whole tutorial, by every input, is tests/release/tutorial_crawl.py.
"""
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")


@unittest.skipUnless(os.path.exists(os.path.join(MODULES, "DMC", "module.json")), "modules/ is gitignored")
class TutorialScenes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        self.rg.INPUT_MODE = self.rg.KEYBOARD_MODE
        self.rg.game_state_update = False
        from harness import quiet
        from models.game_module import GameModule
        from models.game_pet import GamePet
        with quiet():
            self.module = GameModule(os.path.join("assets", "Tutorial"))
        self.rg.game_modules[self.module.name] = self.module
        self.addCleanup(self.rg.game_modules.pop, self.module.name, None)
        # Agumon of the Tutorial module, alone, as the tutorial's battle has it
        agumon = next(m for m in self.module.get_monsters_by_stage(3))
        self.party = [GamePet(agumon)]
        self.saved_party = self.gg.pet_list
        self.gg.pet_list = self.party
        self.addCleanup(setattr, self.gg, "pet_list", self.saved_party)

    def frames(self, scene, n=1):
        """n frames on the harness's fake clock (at the game's rate: a press
        lasts 0.2 s of them)."""
        from harness import FRAME_MS, quiet
        with quiet():
            for _ in range(n):
                scene.update()
                scene.draw(self.rg.render_surface)
                self.env.clock_ms += FRAME_MS

    def send(self, scene, event):
        from harness import quiet
        with quiet():
            return scene.handle_event(event)

    def sounds_after(self, mark):
        return self.env.sounds[mark:]

    # ------------------------------------------------------------ training
    def test_training_offers_the_dummy_only(self):
        from scenes.tutorial_scenes.tutorial_training import TutorialTraining
        self.rg.training_focus = "mogera"
        scene = TutorialTraining()
        self.assertEqual(self.rg.training_focus, "mogera", "the player's tile is left as it was")
        cards = scene.grid.cards
        self.assertEqual(cards[0].key, "dummy")
        self.assertEqual(scene.grid.current().key, "dummy")
        self.assertLessEqual(len(cards), scene.grid.items_per_page, "one page")
        self.assertNotIn("random", [c.key for c in cards])
        self.frames(scene, 2)
        self.assertIsNone(cards[0].disabled)
        self.assertTrue(all(c.disabled for c in cards[1:]), "every other tile is dimmed")
        for component in (scene.loop_button, scene.exit_button, scene.pet_selector):
            self.assertFalse(component.focusable)
        x, y, w, h = scene.get_dummy_training_rect()
        self.assertEqual((x, y), (scene.GRID_RECT[0] + scene.grid._cell_rect(0).x,
                                  scene.GRID_RECT[1] + scene.grid._cell_rect(0).y))

    def test_training_refuses_what_the_tutorial_does_not_allow(self):
        from scenes.tutorial_scenes.tutorial_training import TutorialTraining
        scene = TutorialTraining()
        self.frames(scene, 2)
        for event in ("B", "SELECT", "L", "R", "A"):
            mark = len(self.env.sounds)
            self.send(scene, (event, None))
            self.frames(scene, 20)
            self.assertIn("cancel", self.sounds_after(mark), event)
            self.assertIsNone(scene.mode, event)
            self.assertFalse(self.rg.game_state_update, f"{event} left the scene")

    def test_training_dummy_tells_the_tutorial_and_stays(self):
        from scenes.tutorial_scenes.tutorial_training import TutorialTraining
        from scenes.tutorial_scenes.tutorial_dummy_training import TutorialDummyTraining
        self.gg.configuration.sound_volume = 0          # READY timed on the fake clock
        scene = TutorialTraining()
        seen = []
        scene.set_on_charge_phase_started(lambda: seen.append("charge"))
        scene.set_tutorial_training_mode(True, target_strength=14)
        scene.set_tutorial_controlled(True)
        scene.set_on_training_animation_complete(lambda: seen.append("done"))
        scene.set_on_training_complete(lambda: seen.append("full"))
        scene.set_allow_button_selection(True, callback=lambda: seen.append("started"))
        self.frames(scene, 2)
        # Another tile does not start
        self.send(scene, ("RIGHT", None))
        self.send(scene, ("A", None))
        self.frames(scene, 20)
        self.assertIsNone(scene.mode)
        self.send(scene, ("LEFT", None))
        self.send(scene, ("A", None))
        self.frames(scene, 20)                           # the press, then the start
        self.assertIsInstance(scene.mode, TutorialDummyTraining)
        self.assertEqual(seen, ["started"])
        self.assertIsNone(scene.training_exit_button, "no way out of the tutorial's Dummy")
        for _ in range(600):
            if scene.mode.phase == "charge":
                break
            self.frames(scene)
        self.frames(scene)
        self.assertIn("charge", seen)
        mark = len(self.env.sounds)
        self.send(scene, ("B", None))
        self.assertIn("cancel", self.sounds_after(mark))
        self.assertEqual(scene.mode.phase, "charge", "B does not leave the play")
        for _ in range(3000):
            if "done" in seen:
                break
            if scene.mode.phase == "charge":
                self.send(scene, ("A", None))
            self.frames(scene)
        self.assertEqual(seen, ["started", "charge", "full", "done"])
        self.assertFalse(self.rg.game_state_update, "the Dummy over does not leave for the main screen")

    # ------------------------------------------------------------ battle
    def test_battle_opens_on_the_tutorials_adventure(self):
        from scenes.tutorial_scenes.tutorial_battle import TUTORIAL_CARD, TutorialBattle
        from scenes.battle_views.battle_tabs_view import BattleTabsView
        BattleTabsView._tab = "link"
        self.addCleanup(setattr, BattleTabsView, "_tab", "adventure")
        scene = TutorialBattle()
        view = scene.current_view
        self.assertEqual(view.tab, "adventure")
        self.assertEqual(BattleTabsView._tab, "link", "the game's own tab is left as it was")
        self.assertEqual(view.grid.current().key, TUTORIAL_CARD)
        self.assertTrue(all(c.disabled for c in view.grid.cards if c.key != TUTORIAL_CARD))
        self.assertIsNotNone(scene.get_adventure_button_rect())
        self.frames(scene, 2)
        for event in ("B", "SELECT", "LEFT", "L", "R", "A"):
            mark = len(self.env.sounds)
            self.send(scene, (event, None))
            self.frames(scene, 20)
            self.assertIn("cancel", self.sounds_after(mark), event)
            self.assertEqual(scene.current_view_name, "main_menu", event)
            self.assertEqual(scene.current_view.tab, "adventure", event)
            self.assertFalse(self.rg.game_state_update, f"{event} left the scene")
        opened = []
        scene.set_allow_adventure_selection(True, callback=lambda: opened.append(scene.current_view_name))
        self.send(scene, ("A", None))
        self.frames(scene, 20)
        self.assertEqual(opened, ["adventure"])
        self.assertEqual(scene.current_view.module.name, "Tutorial")
        # The adventure screen: FIGHT only, no way back
        cards = scene.current_view.grid.cards
        self.assertEqual([c.key for c in cards if not c.disabled], ["fight"])
        self.assertEqual(scene.current_view.grid.current().key, "fight")
        self.assertIsNotNone(scene.get_fight_button_rect())
        for event in ("B", "A"):
            mark = len(self.env.sounds)
            self.send(scene, (event, None))
            self.frames(scene, 20)
            self.assertIn("cancel", self.sounds_after(mark), event)
            self.assertEqual(scene.current_view_name, "adventure", event)
        last = self.gg.last_adventure_module
        fought = []
        scene.set_allow_fight_selection(True, callback=lambda: fought.append(scene.current_view_name))
        scene.set_on_battle_complete(lambda: fought.append("over"))
        self.send(scene, ("A", None))
        self.frames(scene, 20)
        self.assertEqual(fought, ["adventure_battle"])
        self.assertEqual(self.gg.last_adventure_module, last, "the player's last adventure is left as it was")
        import battle.battle_encounter as be
        from utils import scene_utils
        self.assertIsNot(be.change_scene, scene_utils.change_scene, "the battle's exit is the tutorial's")
        be.change_scene("game")
        self.assertEqual(fought[-1], "over")
        self.assertIs(be.change_scene, scene_utils.change_scene, "and put back at once")
        self.assertFalse(self.rg.game_state_update)

    # ------------------------------------------------------------ shop
    def test_shop_has_no_way_out(self):
        from scenes.tutorial_scenes.tutorial_shop import TutorialShop
        scene = TutorialShop()
        board = scene.board
        self.frames(scene, 2)
        self.assertEqual(board.place, "front")
        for event in ("B", "SELECT", "A"):
            mark = len(self.env.sounds)
            self.send(scene, (event, None))
            self.frames(scene, 20)
            self.assertIn("cancel", self.sounds_after(mark), event)
            self.assertEqual(board.place, "front", event)
            self.assertFalse(self.rg.game_state_update, f"{event} left the scene")
        scene.open_account()
        self.assertIsNone(board.panel)
        scene.on_exit()
        scene.on_back()
        self.assertFalse(self.rg.game_state_update)
        entered = []
        scene.set_allow_enter(True, callback=lambda: entered.append(board.place))
        self.send(scene, ("A", None))
        self.frames(scene, 20)
        self.assertEqual(entered, ["shop"])
        self.assertEqual(board.shelf.key, "modules")
        for event in ("B", "R", "L", "RIGHT"):
            mark = len(self.env.sounds)
            self.send(scene, (event, None))
            self.frames(scene, 4)
            self.assertIn("cancel", self.sounds_after(mark), event)
            self.assertEqual((board.place, board.shelf.key), ("shop", "modules"), event)
        self.assertFalse(self.rg.game_state_update)
        x, y, w, h = scene.get_omninet_door_rect(room=194)
        self.assertLessEqual(x + w, 194)


if __name__ == "__main__":
    unittest.main()
