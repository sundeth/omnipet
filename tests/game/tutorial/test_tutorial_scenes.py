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
    TutorialInventory SceneInventory: the chosen row's USE chip as in the
                      game; only the required item is used, by A or USE
    TutorialMainGame  SceneMainGame: the asked icon gets the main menu's
                      press and the tutorial hears of it when it is over;
                      another icon shakes with "cancel"

and the tutorial's own pieces on the 1.1 frame (2026-11-29): the dialog (a
plate whose lines arrive in turn, *marked* words, an arrow that waits, A to
read on), the highlight (a hole that slides, the cursor's corners), SKIP (in
the dialog's corner or a free corner; its press, then the skip).

The owner's answers of 2026-12-01: SKIP reads "SKIP" in every input mode
(so no dialog needs a fourth row); B does nothing in the dialog (no reading
on, no sound) and keeps its role outside it; a Replay puts the party aside
from the start and gives it back as it was; the tutorial leaves the save as
it found it (nothing saved while it plays, no Digidex entry, no reward, the
progress its Digimon touched put back) and keeps what it gives (a module
bought in its shop; on a first run, no Digimon: egg selection comes next).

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

    # ------------------------------------------------------------ inventory
    def test_inventory_uses_only_the_required_item_by_its_use(self):
        from scenes.tutorial_scenes.tutorial_inventory import TutorialInventory
        scene = TutorialInventory()
        self.frames(scene, 2)
        lst = scene.item_list
        self.assertEqual(lst.use_label, "USE", "the chosen row shows USE, as in the game")
        self.assertGreaterEqual(len(lst.items), 2)
        used = []
        mark = len(self.env.sounds)
        self.send(scene, ("A", None))
        self.assertIn("cancel", self.sounds_after(mark), "nothing is used before the tutorial allows it")
        scene.set_allow_use_item(True, callback=lambda: used.append(lst.selected_index), required_index=1)
        self.assertEqual(lst.selected_index, 1)
        chip = lst.use_chip_rect()
        self.assertIsNotNone(chip)
        x, y, w, h = scene.get_use_button_rect(1)
        self.assertEqual((round(x) + 0, round(y), round(w), round(h)),
                         (chip.x, chip.y, chip.w, chip.h), "the highlight is the chip (at 240: base = screen)")
        # Another row by touch: refused; its USE never shows
        first = lst._to_screen(lst._row_rect(0))
        mark = len(self.env.sounds)
        self.send(scene, ("LCLICK", {"pos": first.center}))
        self.assertIn("cancel", self.sounds_after(mark))
        self.assertEqual(lst.selected_index, 1)
        self.send(scene, ("LCLICK", {"pos": chip.center}))
        self.frames(scene, 20)
        self.assertEqual(used, [1], "USE used the Vitamin and told the tutorial")
        self.assertFalse(self.rg.game_state_update, "the tutorial leads on, not the inventory")
        for getter in ("get_item_list_rect", "get_filter_tabs_rect", "get_strip_rect", "get_description_panel_rect"):
            rect = getattr(scene, getter)()
            self.assertTrue(rect and rect[2] > 0 and rect[3] > 0, getter)

    # ------------------------------------------------------------ main screen
    def test_main_screen_presses_the_asked_icon_and_shakes_another(self):
        from ui import press
        from scenes.tutorial_scenes.tutorial_maingame import TutorialMainGame
        scene = TutorialMainGame()
        self.frames(scene, 2)
        chosen = []
        scene.set_allow_menu_selection(True, allowed_index=0, callback=chosen.append)
        self.rg.main_menu_index = 1
        mark = len(self.env.sounds)
        self.send(scene, ("A", None))
        self.assertIn("cancel", self.sounds_after(mark))
        self.assertEqual(scene.menu._press[2], "refuse", "the wrong icon shakes")
        self.frames(scene, 12)
        self.assertEqual(chosen, [])
        saved, press.WAIT = press.WAIT, True
        self.addCleanup(setattr, press, "WAIT", saved)
        rect = scene.menu.icon_rects[0]
        self.send(scene, ("LCLICK", {"pos": rect.center}))
        self.assertTrue(scene.menu.pressing, "the icon takes the main menu's press")
        self.assertEqual(chosen, [], "the tutorial hears of it when the press is over")
        self.send(scene, ("A", None))            # a second press during it does nothing
        for _ in range(40):                      # 0.2 s at the configured frame rate
            if chosen:
                break
            self.frames(scene)
        self.assertEqual(chosen, [0])
        self.assertFalse(self.rg.game_state_update, "the tutorial opens the scene, not the main screen")


@unittest.skipUnless(os.path.exists(os.path.join(MODULES, "DMC", "module.json")), "modules/ is gitignored")
class TutorialPieces(unittest.TestCase):
    """The tutorial's own components on the 1.1 frame."""

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.rg = self.env.rg
        self.rg.INPUT_MODE = self.rg.KEYBOARD_MODE

    def dialog(self, anchor="bottom", corner=(40, 13)):
        from ui.components.tutorial_dialog import TutorialDialog
        from ui.ui_manager import UIManager
        ui = UIManager(theme="PURPLE")
        dialog = TutorialDialog(anchor=anchor)
        dialog.corner_size = lambda: corner
        ui.add_component(dialog)
        return ui, dialog

    def test_dialog_words(self):
        from ui.components.tutorial_dialog import tokens, layout
        words = tokens("Open *Status*: no *no effort* yet")
        self.assertEqual(words[1], [("Status", True), (":", False)])
        self.assertEqual([w for w in words if any(m for _t, m in w)],
                         [[("Status", True), (":", False)], [("no", True)], [("effort", True)]])
        rows, pages = layout(["short", "a much longer message " * 4], 218, 150)
        self.assertEqual(rows, max(len(p) for p in pages))
        from ui.components.tutorial_dialog import _width
        for page in pages:
            if len(page) == rows:
                self.assertLessEqual(_width(page[-1]), 150, "the last row leaves SKIP its room")

    def test_dialog_arrives_reads_on_and_leaves(self):
        import pygame
        ui, dialog = self.dialog()
        done = []
        dialog.show_messages(["First words.", lambda: "Second, read when shown."], on_complete=lambda: done.append(1))
        self.assertEqual(dialog.state, dialog.STATE_FADE_IN)
        self.assertGreaterEqual(dialog.base_rect.bottom, 236 - 1)
        self.assertTrue(dialog.handle_event(("A", None)), "a press while it arrives shows it all")
        self.assertTrue(dialog.is_waiting())
        self.assertTrue(dialog.handle_event(("B", None)), "B is taken (it never reaches the scene behind)")
        self.assertTrue(dialog.is_waiting(), "and does nothing (owner, 2026-12-01)")
        self.assertTrue(dialog.handle_event(("A", None)))
        self.assertEqual(dialog.state, dialog.STATE_FADE_OUT, "A reads on")
        self.assertTrue(dialog.handle_event(("A", None)), "a press during the arrow's press is kept")
        for _ in range(30):
            dialog.update()
            dialog.draw(pygame.Surface((240, 240)))
        self.assertEqual(dialog.current_message, "Second, read when shown.")
        self.assertTrue(dialog.is_waiting())
        dialog.handle_event(("LCLICK", {"pos": (5, 5)}))
        for _ in range(30):
            dialog.update()
        self.assertFalse(dialog.is_active())
        self.assertEqual(done, [1])
        self.assertFalse(dialog.handle_event(("A", None)), "a hidden dialog takes nothing")
        spot = self.dialog(anchor="top")[1]
        spot.show_message("Top")
        x, y = spot.corner(40, 13)
        self.assertLess(y, 60)

    def test_focus_slides_and_keeps_its_corners_on_screen(self):
        from scenes.tutorial_scenes.tutorial_focus import TutorialFocus
        focus = TutorialFocus()
        focus.focus_on(0, 0, 48, 48)
        for _ in range(30):
            focus.update()
        self.assertTrue(focus.is_fully_visible())
        hole = focus._holes()[0]
        self.assertGreaterEqual(hole.x, 2, "room for the corners at the screen's edge")
        focus.focus_on(150, 150, 40, 40)
        focus.update()
        self.assertFalse(focus.is_fully_visible(), "the hole slides over")
        self.assertTrue(focus.is_click_inside_focus(170, 170), "a click counts where it is going")
        self.assertFalse(focus.is_click_inside_focus(20, 20))
        for _ in range(30):
            focus.update()
        self.assertTrue(focus.is_fully_visible())

    def test_skip_keeps_clear_and_waits_for_its_press(self):
        from harness import quiet
        from ui import press
        gg = self.env.gg
        gg.show_tutorial = True
        game = self.env.game("tutorial")
        self.env.frames(game, 20)                # the first dialog has arrived
        t = game.scene
        chip = t._skip_overlay
        self.assertTrue(t.dialog.is_active())
        lines = t.dialog.line_rects()
        self.assertTrue(lines)
        self.assertFalse(any(chip._rect().colliderect(r) for r in lines), "SKIP never lies on the words")
        self.assertTrue(t.dialog.rect.contains(chip._rect()), "SKIP sits in the dialog's corner")
        # Alone, it keeps off the highlight: EXIT's corner is pointed at
        t.dialog.state = t.dialog.STATE_HIDDEN
        t.focus.set_positioning_mode("global")
        t.focus.focus_on(188, 0, 48, 20)
        t._place_skip()
        hole = t.focus.screen_rects()[0]
        self.assertFalse(chip._rect().colliderect(hole))
        self.assertGreater(chip._rect().y, 120, "the bottom corner when the top one is pointed at")
        saved, press.WAIT = press.WAIT, True
        self.addCleanup(setattr, press, "WAIT", saved)
        with quiet():
            self.env.press(game, "START")
        self.env.frames(game, 2)
        self.assertIs(game.scene, t, "the skip waits for SKIP's press")
        self.assertTrue(chip.pending)
        self.env.frames(game, 10)
        self.assertIsNot(game.scene, t, "then it leaves the tutorial")
        self.assertFalse(gg.show_tutorial)

    # ------------------------------------------------------------ the owner's answers, 2026-12-01
    def replay(self, party=True):
        """The tutorial as the game opens it (Settings' Replay: the game's
        scene, show_tutorial on), its first dialog waiting."""
        gg = self.env.gg
        if not party:
            gg.pet_list = []
        gg.show_tutorial = True
        game = self.env.game("tutorial")
        t = game.scene
        for _ in range(60):
            if t.dialog.is_waiting():
                break
            self.env.frames(game)
        self.assertTrue(t.dialog.is_waiting())
        return game, t

    def test_skip_reads_skip_in_every_input_mode(self):
        from ui.components.skip_overlay import SkipOverlay
        from ui.components import tutorial_dialog as td
        chip = SkipOverlay(on_skip=lambda: None)
        sizes = set()
        for mode in (self.rg.KEYBOARD_MODE, self.rg.MOUSE_MODE, self.rg.TOUCH_MODE):
            self.rg.INPUT_MODE = mode
            self.assertEqual(chip.text(), "SKIP", mode)
            sizes.add(chip.size())
        self.assertEqual(len(sizes), 1, "one plate, whatever the input")
        self.assertLess(next(iter(sizes))[0], 87, "narrower than 'START: SKIP' was")
        # The dialog keeps that room in its last row: every message of the
        # tutorial now fits in three rows with buttons as by touch
        self.rg.INPUT_MODE = self.rg.KEYBOARD_MODE
        from harness import quiet
        from scenes.scene_tutorial import SceneTutorial
        with quiet():
            t = SceneTutorial()
            t._build_shop_tutorial_steps()
        self.assertEqual(t.dialog.corner_size(), chip.size())
        reserve = chip.size()[0] + td.MARK_W + 2 * td.MARK_GAP
        width = td.WIDTH - 2 * td.PAD_X
        most = 0
        for kind, data in t.steps:
            if kind in (t.STEP_DIALOG, t.STEP_DIALOG_TOP):
                messages = [m() if callable(m) else m for m in data]
                rows, pages = td.layout(messages, width, width - reserve + td.PAD_X - td.EDGE)
                most = max(most, rows)
        self.assertLessEqual(most, 3, "no dialog wraps to four rows any more")

    def test_b_does_nothing_in_the_dialog(self):
        game, t = self.replay()
        dialog = t.dialog
        message, mark = dialog.current_message, len(self.env.sounds)
        self.env.press(game, "B")                # as the game hands it on (dispatch_input)
        self.env.frames(game, 10)
        self.assertTrue(dialog.is_waiting())
        self.assertEqual(dialog.current_message, message, "B does not read on")
        self.assertEqual(self.env.sounds[mark:], [], "nor makes a sound (the dispatcher's 'cancel' neither)")
        self.env.press(game, "A")
        self.assertIn("menu", self.env.sounds[mark:], "A reads on with the press's sound")
        for _ in range(40):                      # the arrow's press (0.2 s), then the next words
            if dialog.current_message != message:
                break
            self.env.frames(game)
        self.assertNotEqual(dialog.current_message, message)
        # While its lines arrive, B does not show them all either
        self.assertEqual(dialog.state, dialog.STATE_FADE_IN)
        mark = len(self.env.sounds)
        self.env.press(game, "B")
        self.assertEqual(dialog.state, dialog.STATE_FADE_IN)
        self.assertEqual(self.env.sounds[mark:], [])
        # Anything else is still answered "cancel", and START still skips
        self.env.press(game, "SELECT")
        self.assertEqual(self.env.sounds[mark:], ["cancel"])
        self.env.press(game, "START")
        self.env.frames(game, 12)
        self.assertIsNot(game.scene, t)

    def test_b_keeps_its_role_outside_the_dialog(self):
        """The Status step's EXIT takes B as well (TutorialStatus.on_exit):
        with no dialog showing, B reaches the scene and the step goes on."""
        from harness import quiet
        game, t = self.replay()
        for dialog in (t.dialog, t.dialog_top):
            dialog.on_complete = None
            dialog.state = dialog.STATE_HIDDEN
        step = next(i for i, (kind, data) in enumerate(t.steps)
                    if kind == t.STEP_WAIT_ACTION and data == "exit_status")
        with quiet():
            t._switch_to_scene("status")
            t.current_step_index = step
            t.waiting_for_action = "exit_status"
            t._enable_status_exit()
        self.env.press(game, "B")
        self.assertGreater(t.current_step_index, step, "B went through to Status's EXIT")
        self.assertNotEqual(t.waiting_for_action, "exit_status")

    def test_replay_puts_the_party_aside_and_gives_it_back(self):
        from harness import quiet
        from models.game_poop import GamePoop
        gg = self.env.gg
        with quiet():
            gg.poop_list = [GamePoop(100, 150)]
        ids, poop = [id(p) for p in gg.pet_list], list(gg.poop_list)
        self.assertTrue(ids)
        game, t = self.replay()
        self.assertEqual(gg.pet_list, [], "the introduction shows the professor alone")
        self.assertEqual(gg.poop_list, [], "and none of the party's poop")
        self.assertEqual([id(p) for p in t.original_pet_list], ids)
        # The egg takes over; the party stays aside as it was
        with quiet():
            t._load_tutorial_module()
            t._create_tutorial_pet()
        self.assertEqual(gg.pet_list, [t.tutorial_pet])
        self.assertEqual([id(p) for p in t.original_pet_list], ids, "the egg does not take the aside again")
        # Skipped: back as it was (the same pets, their poop)
        self.env.press(game, "START")
        self.env.frames(game, 12)
        self.assertIsNot(game.scene, t)
        self.assertEqual([id(p) for p in gg.pet_list], ids)
        self.assertEqual(gg.poop_list, poop)
        # Finished: the same (Settings' Replay again)
        game, t = self.replay()
        self.assertEqual(gg.pet_list, [])
        with quiet():
            t.tutorial_complete = True
            self.env.frames(game, 3)
        self.assertEqual([id(p) for p in gg.pet_list], ids)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        # A tutorial built on its own (a test, a scene sweep) leaves the party
        self.rg.game_state = "boot"
        with quiet():
            from scenes.scene_tutorial import SceneTutorial
            SceneTutorial()
        self.assertEqual([id(p) for p in gg.pet_list], ids)

    def test_the_tutorial_leaves_the_save_untouched(self):
        import glob
        import pickle
        from harness import quiet
        from models.game_digidex import load_digidex
        from scenes.scene_tutorial import PROGRESS_KEYS
        from services.omninet_service import omninet_service
        gg = self.env.gg
        claims = []
        real_claim = omninet_service.claim_reward
        omninet_service.claim_reward = lambda kind, key: claims.append((kind, key))
        self.addCleanup(setattr, omninet_service, "claim_reward", real_claim)

        def saves():
            return {p: os.path.getmtime(p) for p in glob.glob(os.path.join(gg.get_save_dir(), "save_data_*.dat"))}

        with quiet():
            gg.save()
        before_files, digidex, coins = saves(), load_digidex(), gg.coins
        found = {key: pickle.dumps(getattr(gg, key)) for key in PROGRESS_KEYS}
        names = [p.name for p in gg.pet_list]

        game, t = self.replay()
        self.assertTrue(gg.progress_held())
        with quiet():
            # What the tutorial's Digimon do: hatch and evolve (the Digidex,
            # a reward), win a battle, train (in place), get a journey place
            t._load_tutorial_module()
            t._create_tutorial_pet()
            t._force_egg_hatch()
            from utils.reward_utils import reward_adventure_complete, reward_area_clear
            reward_area_clear("Tutorial", 1)
            reward_adventure_complete("Tutorial")
            gg.total_victories["Tutorial"] = 1
            gg.unlocks.setdefault("Tutorial", [])
            gg.battle_area["Tutorial"] = 2
            gg.last_adventure_module = "Tutorial"
            gg.items_day = "2099-01-01"
            gg.quests.append({"id": "tutorial", "current_amount": 1})
            # The game saves as quitting, the autosave or a battle would
            gg.save()
            game.save()
            # A module bought in the tutorial's shop: its entries stay
            self.rg.game_modules["Bought"] = self.rg.game_modules["Tutorial"]
            gg.unlocks["Bought"] = ["egg"]
        self.addCleanup(self.rg.game_modules.pop, "Bought", None)
        self.assertEqual(saves(), before_files, "nothing is written while the tutorial plays")
        self.assertEqual(load_digidex(), digidex, "the tutorial's Digimon are not recorded")
        self.assertEqual(claims, [], "nothing is claimed from Omninet")

        with quiet():
            t.skip_tutorial()
        self.rg.game_modules.pop("Bought", None)
        self.assertFalse(gg.progress_held())
        after_files = saves()
        self.assertEqual(len(set(after_files.items()) - set(before_files.items())), 1, "one save: the tutorial's own")
        for key in PROGRESS_KEYS:
            value = getattr(gg, key)
            if key == "unlocks":
                self.assertEqual(value.pop("Bought", None), ["egg"], "the bought module's entries are kept")
            self.assertEqual(pickle.dumps(value), found[key], key)
        self.assertEqual(gg.coins, coins)
        self.assertEqual([p.name for p in gg.pet_list], names)
        newest = max(after_files, key=after_files.get)
        with open(newest, "rb") as fh:
            data = pickle.load(fh)
        self.assertEqual([p.name for p in data["pet_list"]], names, "the save holds the player's party")
        self.assertFalse(data["show_tutorial"])
        self.assertNotIn("Tutorial", data["total_victories"])
        self.assertEqual(load_digidex(), digidex)

    def test_the_hold_lets_go_when_the_game_leaves_the_tutorial(self):
        from harness import quiet
        gg = self.env.gg
        game, t = self.replay()
        self.assertTrue(gg.progress_held())
        self.rg.game_state = "game"                # the game changed scene another way
        self.assertFalse(gg.progress_held(), "the saves are the player's again")
        self.rg.game_state = "tutorial"
        with quiet():
            t.skip_tutorial()
        self.assertIsNone(gg.progress_hold)
        self.assertFalse(gg.progress_held())

    def test_a_first_run_ends_with_no_digimon(self):
        """The tutorial's Digimon is never the player's: a first run (no
        party) ends in egg selection with the party still empty."""
        from harness import quiet
        gg = self.env.gg
        game, t = self.replay(party=False)
        with quiet():
            t._load_tutorial_module()
            t._create_tutorial_pet()
            t._force_egg_hatch()
        self.assertEqual(gg.pet_list, [t.tutorial_pet])
        with quiet():
            t.tutorial_complete = True
            self.env.frames(game, 3)
        self.assertEqual(gg.pet_list, [])
        self.assertEqual(type(game.scene).__name__, "SceneEggSelection")
        self.assertNotIn("Tutorial", self.rg.game_modules)


if __name__ == "__main__":
    unittest.main()
