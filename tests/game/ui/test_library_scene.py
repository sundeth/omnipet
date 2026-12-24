# -*- coding: utf-8 -*-
"""The Library (UI rework 3.0, scenes/scene_library.py): quests, cards, the
Digidex, secrets, the freezer and the settings as six tabs of one scene.

    tabs      L/R from anywhere (also with the focus on EXIT), LEFT/RIGHT on
              the tabs, a click or tap on a tab; "collection", "digidex",
              "freezer" and "settings" open the scene on their tab; the tab
              last open is remembered, QUESTS wins while a reward waits
    quests    A claims the focused quest, START every finished one
    cards     only the cards obtained show until ALL (SELECT); A opens a card
              and B or its X closes it (BACK shows only then); TURN shows its
              back; the faces are RLE-encoded; an iC plate is read two ways
              (PLATE, SOUL) on the device's screens: the rows, OK! or ERROR,
              what was got; a card read lately says how long is left
    pointer   a tap opens what it lands on, also between two visits of the
              pointer; the wheel and a drag turn a pane's pages
    digidex   the rosters are built a few modules a frame behind the tabs and
              the pane says so; a second visit parses no monster.json; A on a
              module opens its grid, A on a Digimon met its tree, B steps back
    secrets   UP/DOWN scroll, LEFT/RIGHT change the device
    freezer   A on a Digimon opens its menu: STORE a party Digimon, TAKE a
              boxed one back; a full box and a full party refuse; CLEAR asks
              again before a dead Digimon is cleared
    settings  a row's value changes with LEFT/RIGHT; no label is cut
    speed     a still tab is not redrawn every frame
"""
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")


def has(*names):
    return all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in names)


@unittest.skipUnless(has("DMC", "PENC", "IC", "VB", "DW1"), "modules/ is gitignored")
class LibraryScene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        from scenes.scene_library import SceneLibrary
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        SceneLibrary.memory.clear()

    def open(self, name="library", frames=20):
        game = self.env.game(name)
        self.env.frames(game, frames)
        return game, game.scene

    def to(self, game, key):
        from ui.components.library_view import TAB_KEYS
        game.scene.view.open_tab(TAB_KEYS.index(key))
        self.env.frames(game, 12)
        return game.scene.view.pane

    def quest(self, done=True):
        from models.game_quest import GameQuest, QuestStatus, QuestType, RewardType
        quest = GameQuest(f"q-{len(self.gg.quests)}", "Win", "DMC", QuestType.BATTLE, 2, RewardType.TROPHY, 1, 1)
        if done:
            quest.current_amount, quest.status = 2, QuestStatus.SUCCESS
        return quest

    def make_pet(self, module="DMC", stage=3):
        from models.game_pet import GamePet
        from utils.module_utils import get_module
        pet = GamePet(dict(get_module(module).get_monsters_by_stage(stage)[0], module=module))
        pet.hunger = pet.strength = 4
        return pet

    def own(self, module, index=0, **kwargs):
        """A copy of the module's card *index* (in the collection's order)."""
        from utils import card_utils
        card = card_utils.ordered_cards(card_utils.get_module_cards(module)["cards"])[index]
        card_utils.add_card_copy(module, card.get("id"), **kwargs)
        return card

    def at(self, game, x, y):
        """A point of the view's canvas (1x) on the screen."""
        view, m = game.scene.view, game.scene.ui_manager
        return (m.ui_offset_x + int(x * m.ui_scale), m.ui_offset_y + int((view.RECT[1] + y) * m.ui_scale))

    def tap_tab(self, game, index):
        view, m = game.scene.view, game.scene.ui_manager
        r = view.tab_rects()[index]
        pos = (m.ui_offset_x + int(r.centerx * m.ui_scale), m.ui_offset_y + int((view.RECT[1] + r.centery) * m.ui_scale))
        self.env.tap(game, pos, motion=True)
        self.env.frames(game, 12)

    # ------------------------------------------------------------ tabs
    def test_l_and_r_walk_the_six_tabs(self):
        from ui.components.library_view import TAB_KEYS
        self.gg.quests = []
        game, scene = self.open()
        self.assertEqual(scene.view.key, "quests")
        seen = []
        for _ in TAB_KEYS:
            self.env.press(game, "R")
            self.env.frames(game, 12)
            seen.append(scene.view.key)
        self.assertEqual(seen, list(TAB_KEYS[1:]) + ["quests"])
        self.env.press(game, "L")
        self.assertEqual(scene.view.key, "set")
        self.assertEqual(self.env.error_logs(), [])

    def test_the_tabs_take_the_arrows_and_the_header_keeps_l_and_r(self):
        self.gg.quests = []
        game, scene = self.open()
        self.env.press(game, "UP")                 # the quests' top: the tabs
        self.assertEqual(scene.view.zone, "tabs")
        self.env.press(game, "RIGHT")
        self.assertEqual(scene.view.key, "cards")
        self.env.press(game, "UP")                 # the header: EXIT
        self.assertFalse(scene.view.focused)
        self.env.press(game, "R")
        self.assertEqual(scene.view.key, "dex", "L/R change the tab with the focus on EXIT")

    def test_a_click_and_a_tap_open_a_tab(self):
        for mode in (self.rg.MOUSE_MODE, self.rg.TOUCH_MODE):
            with self.subTest(mode=mode):
                self.env.reset(input_mode=mode)
                game, scene = self.open()
                for index in (4, 1, 5, 0):
                    self.tap_tab(game, index)
                    self.assertEqual(scene.view.tab, index)
                self.assertEqual(self.env.error_logs(), [])

    def test_the_old_scene_names_open_their_tab(self):
        for name, key in (("collection", "cards"), ("digidex", "dex"), ("freezer", "box"), ("settings", "set")):
            with self.subTest(scene=name):
                _game, scene = self.open(name, frames=3)
                self.assertEqual(scene.view.key, key)

    def test_the_last_tab_is_remembered_unless_a_reward_waits(self):
        self.gg.quests = []
        game, scene = self.open()
        self.to(game, "secrets")
        scene.on_exit()
        self.env.frames(game, 3)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        _game, scene = self.open()
        self.assertEqual(scene.view.key, "secrets")
        self.gg.quests = [self.quest()]
        _game, scene = self.open("game", frames=2)
        _game, scene = self.open()
        self.assertEqual(scene.view.key, "quests")

    # ------------------------------------------------------------ quests
    def test_a_claims_the_focused_quest_and_start_claims_all(self):
        from models.game_quest import QuestStatus
        self.gg.quests = [self.quest(False), self.quest(), self.quest()]
        game, scene = self.open()
        pane = scene.view.pane
        self.assertEqual(pane.focus, 1, "the first quest to claim has the cursor")
        self.env.press(game, "A")
        self.assertEqual(self.gg.quests[1].status, QuestStatus.FINISHED)
        self.assertEqual(self.gg.quests[2].status, QuestStatus.SUCCESS)
        self.assertTrue(scene.reward_popup.is_active())
        self.env.press(game, "A")                  # the popup
        self.env.frames(game, 40)
        while scene.reward_popup.is_active():
            self.env.press(game, "A")
            self.env.frames(game, 10)
        self.env.press(game, "START")
        self.assertEqual(self.gg.quests[2].status, QuestStatus.FINISHED)
        self.env.frames(game, 5)
        self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ cards
    def test_a_card_opens_and_closes_and_back_shows_only_then(self):
        game, scene = self.open()
        self.own("IC", 2)
        pane = self.to(game, "cards")
        self.assertEqual(len(pane.rows), 1, "only the cards obtained, until ALL")
        self.assertFalse(scene.back_button.visible)
        self.env.press(game, "A")
        self.env.frames(game, 12)
        self.assertEqual(pane.level, "view")
        self.assertTrue(scene.back_button.visible)
        self.env.press(game, "B")
        self.env.frames(game, 3)
        self.assertEqual(pane.level, "grid")
        self.assertFalse(scene.back_button.visible)
        self.assertIs(game.scene, scene, "B stepped back inside the scene")
        self.env.press(game, "B")
        self.env.frames(game, 3)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")

    def test_all_shows_the_missing_cards_too(self):
        from utils import card_utils
        game, scene = self.open()
        owned = self.own("IC", 3)
        pane = self.to(game, "cards")
        every = len(card_utils.get_module_cards(pane.module)["cards"])
        self.assertEqual([c.get("id") for c in pane.rows], [owned.get("id")])
        self.env.press(game, "SELECT")
        self.env.frames(game, 5)
        self.assertEqual(len(pane.rows), every)
        self.env.press(game, "SELECT")
        self.assertEqual(len(pane.rows), 1)
        # with nothing obtained the pane says how to see them
        self.env.reset()
        game, scene = self.open()
        pane = self.to(game, "cards")
        self.assertEqual(pane.rows, [])
        self.assertIn("ALL", pane.describe())
        self.assertEqual(self.env.error_logs(), [])

    def test_the_cards_are_a_grid_with_their_controls_under_it(self):
        game, scene = self.open()
        for index in range(12):
            self.own("IC", index)
        pane = self.to(game, "cards")
        self.assertTrue(pane._rle, "the page's faces were drawn through CardPane.face")
        self.assertEqual(pane.per, pane.cols * 2, "two rows a page")
        self.env.press(game, "DOWN")
        self.assertEqual(pane.sel, pane.cols, "the second row")
        self.env.press(game, "DOWN")
        self.assertEqual(pane.level, "bar")
        first = pane.module
        self.env.press(game, "A")                  # the device: the next one
        self.env.frames(game, 12)
        self.assertNotEqual(pane.module, first)
        self.env.press(game, "RIGHT")              # ALL
        self.env.press(game, "A")
        self.assertFalse(pane.obtained_only)
        self.env.press(game, "RIGHT")              # READ: no reader in the tests
        self.env.press(game, "A")
        self.assertIn("reader", pane.describe())
        self.assertEqual(self.env.error_logs(), [])

    def plate(self, game):
        """An iC iD Plate the player has, opened; its buttons."""
        from utils import card_utils
        cards = card_utils.ordered_cards(card_utils.get_module_cards("IC")["cards"])
        index = next(i for i, c in enumerate(cards) if c.get("type") == "iD Plate"
                     and card_utils.resolve_card_effects("IC", c, card_utils.CARD_TOOL_PLATE))
        card = self.own("IC", index)
        pane = self.to(game, "cards")
        self.assertEqual(pane.module, "IC")
        self.env.press(game, "A")
        self.env.frames(game, 12)
        return pane, card

    def test_an_ic_plate_is_read_two_ways_on_the_devices_screens(self):
        import core.constants as constants
        from scenes.library_views import cards as cards_view
        from utils import card_utils
        game, scene = self.open()
        pane, card = self.plate(game)
        keys = [k for k, _label, _on in pane.buttons(card)]
        self.assertEqual(keys[:2], [card_utils.CARD_TOOL_PLATE, card_utils.CARD_TOOL_DIGISOUL])
        self.assertEqual(keys[-2:], ["turn", "x"])
        self.env.sounds.clear()
        self.env.press(game, "A")                  # PLATE
        self.env.frames(game, 3)
        self.assertEqual(pane.level, "charge")
        self.assertEqual(pane.charge.phase, "charging", "a digital card goes straight to the rows")
        self.assertIn("ic_charge", self.env.sounds)
        self.env.press(game, "B")
        self.assertEqual(pane.level, "charge", "nothing to step back from while it is read")
        self.env.frames(game, int(cards_view.CHARGING * constants.FRAME_RATE) + 3)
        self.assertEqual(pane.charge.phase, "ok")
        self.assertGreater(card_utils.cooldown_remaining(card.get("id")), 0)
        self.env.frames(game, int(cards_view.RESULT * constants.FRAME_RATE) + 3)
        self.assertEqual(pane.charge.phase, "got")
        self.assertIn("ic_get", self.env.sounds)
        self.assertTrue(pane.describe().startswith("Got "), pane.describe())
        self.assertFalse(scene.reward_popup.is_active(), "what was got is shown on the device's screen")
        for _ in range(6):
            if pane.level != "charge":
                break
            self.env.press(game, "A")
            self.env.frames(game, 3)
        self.assertEqual(pane.level, "view")
        # read lately: its buttons wait, and the bar says for how long
        self.assertFalse(dict((k, on) for k, _l, on in pane.buttons(card))[card_utils.CARD_TOOL_PLATE])
        self.env.press(game, "A")
        self.assertIn("Ready again in", pane.describe())
        self.assertEqual(self.env.error_logs(), [])

    def test_a_plate_with_nothing_for_that_menu_says_error(self):
        import core.constants as constants
        from scenes.library_views import cards as cards_view
        from utils import card_utils
        game, scene = self.open()
        pane, card = self.plate(game)
        if card_utils.resolve_card_effects("IC", card, card_utils.CARD_TOOL_DIGISOUL):
            self.skipTest("this plate has a DigiSoul result too")
        self.env.press(game, "DOWN")               # SOUL
        self.env.press(game, "A")
        self.env.frames(game, int(cards_view.CHARGING * constants.FRAME_RATE) + 4)
        self.assertEqual(pane.charge.phase, "error")
        self.assertIn("ic_fail", self.env.sounds)
        self.assertEqual(card_utils.cooldown_remaining(card.get("id")), 0, "nothing read, nothing to wait for")
        self.env.frames(game, int(cards_view.RESULT * constants.FRAME_RATE) + 4)
        self.assertEqual(pane.level, "view")

    def test_turn_shows_the_back_and_x_goes_back(self):
        game, scene = self.open()
        pane, card = self.plate(game)
        buttons = [k for k, _l, _on in pane.buttons(card)]
        for _ in range(buttons.index("turn")):
            self.env.press(game, "DOWN")
        self.env.press(game, "A")
        self.assertEqual(pane.side, "back")
        self.env.frames(game, 5)
        self.env.press(game, "DOWN")               # X
        self.env.press(game, "A")
        self.assertEqual(pane.level, "grid")
        self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ the Digidex
    def test_the_rosters_are_built_behind_the_tabs(self):
        from scenes.scene_library import SceneLibrary
        old, SceneLibrary.ROSTER_BUDGET = SceneLibrary.ROSTER_BUDGET, 0     # one module a frame
        try:
            game = self.env.game("digidex")
            scene = game.scene
            self.env.frames(game, 2)
            self.assertFalse(scene.roster.done)
            self.assertTrue(scene.view.describe().startswith("Loading... "), scene.view.describe())
            self.env.frames(game, len(self.rg.game_modules) + 3)
            self.assertTrue(scene.roster.done)
        finally:
            SceneLibrary.ROSTER_BUDGET = old
        listed = sum(1 for m in self.rg.game_modules.values() for _n, _v, _a, stage, availability in m.roster_summary()
                     if stage and availability not in ("Unobtainable", "Friend"))
        self.assertEqual(len(scene.roster.all["entries"]), listed)

    def test_a_second_visit_parses_no_monster_json(self):
        from models import game_module
        self.open("digidex", frames=60)
        parses = [0]
        original = game_module.GameModule.get_all_monsters

        def counting(module):
            parses[0] += 1
            return original(module)

        game_module.GameModule.get_all_monsters = counting
        try:
            _game, scene = self.open("digidex", frames=60)
        finally:
            game_module.GameModule.get_all_monsters = original
        self.assertTrue(scene.roster.done)
        self.assertEqual(parses[0], 0)

    def test_a_module_opens_its_grid_and_a_digimon_met_its_tree(self):
        from models.game_digidex import register_digidex_entry
        pet = self.gg.pet_list[0]
        register_digidex_entry(pet.name, pet.module, pet.version, reward=False)
        game, scene = self.open("digidex", frames=60)
        pane = scene.view.pane
        self.assertEqual(pane.mods[0]["name"], "ALL")
        self.assertEqual(pane.mods[1]["name"], pet.module, "the party's modules come first")
        self.env.press(game, "RIGHT")
        self.env.press(game, "A")
        self.env.frames(game, 12)
        self.assertEqual(pane.level, "grid")
        self.assertLessEqual(len(pane._frames), pane.per, "only the page's own art is loaded")
        unknown = next(i for i, e in enumerate(pane.entries) if not e.known)
        pane.go(unknown)
        self.env.press(game, "A")
        self.assertFalse(scene._tree_open, "a Digimon not met has no tree")
        pane.go(next(i for i, e in enumerate(pane.entries) if e.known and e.name == pet.name))
        self.env.press(game, "A")
        self.env.frames(game, 6)
        self.assertTrue(scene._tree_open)
        self.assertTrue(scene.tree.visible)
        # zoom: L further, R closer, SELECT round; the view stays on its Digimon
        tree = scene.tree
        self.assertEqual(tree.zoom_index, 0)
        self.assertEqual(tree.node_at_cursor(), pet.name)
        wide = tree.tree_surface.get_width()
        self.env.press(game, "L")
        self.env.frames(game, 3)
        self.assertEqual(tree.zoom_index, 1)
        self.assertLess(tree.tree_surface.get_width(), wide)
        self.assertEqual(tree.node_at_cursor(), pet.name)
        self.assertIn(pet.name, scene.description)
        self.env.press(game, "L")
        self.env.press(game, "L")
        self.assertEqual(tree.zoom_index, 2, "the smallest: no further")
        self.env.press(game, "SELECT")
        self.assertEqual(tree.zoom_index, 0)
        scene.zoom_tree(-1)                        # the buttons over the tree
        self.assertEqual(tree.zoom_index, 1)
        self.assertTrue(all(b.visible for b in scene.zoom_buttons))
        self.env.frames(game, 3)
        # A: the window with what it takes to become the Digimon the view is on
        tree.set_zoom(0)
        self.env.press(game, "A")
        self.env.frames(game, 3)
        info = scene.info
        self.assertTrue(info.visible)
        self.assertEqual(info.title, pet.name)
        self.assertTrue(info.pages, "an Adult has a way in")
        self.assertTrue(all(page["lines"] for page in info.pages))
        cursor = tree.tree_cursor
        self.env.press(game, "RIGHT")              # the window's: the next way, not the tree's view
        self.assertEqual(tree.tree_cursor, cursor)
        self.env.press(game, "B")
        self.assertFalse(info.visible)
        self.assertTrue(scene._tree_open, "B closed the window, not the tree")
        self.env.frames(game, 2)
        self.env.press(game, "B")
        self.env.frames(game, 3)
        self.assertFalse(scene._tree_open)
        self.assertEqual(pane.level, "grid")
        self.env.press(game, "B")
        self.assertEqual(pane.level, "mods")
        self.assertEqual(self.env.error_logs(), [])

    def test_a_stage_mark_jumps_the_grid(self):
        game, scene = self.open("digidex", frames=60)
        pane = scene.view.pane
        self.env.press(game, "RIGHT")
        self.env.press(game, "A")
        self.env.press(game, "UP")
        self.assertEqual(pane.level, "stages")
        first = pane.entries[pane.sel].stage
        page = pane.where(pane.sel)[0]
        self.env.press(game, "RIGHT")
        self.assertGreater(pane.entries[pane.sel].stage, first)
        self.assertEqual(pane.entries[pane.sel - 1].stage, first, "the stage's first Digimon")
        self.assertGreater(pane.where(pane.sel)[0], page, "a stage starts a page of its own")
        self.assertEqual(pane.where(pane.sel)[1], 0, "at the page's first place")
        stages = {pane.entries[i].stage for i in pane.page_list()[pane.where(pane.sel)[0]]}
        self.assertEqual(len(stages), 1, "a page holds one stage")

    # ------------------------------------------------------------ secrets
    def test_secrets_scroll_and_change_device(self):
        game, scene = self.open()
        pane = self.to(game, "secrets")
        pane.m = next(i for i, m in enumerate(pane.mods) if len(m.unlocks) > pane.vis)
        first = pane.mods[pane.m].name
        self.env.press(game, "DOWN")
        self.assertEqual(pane.top, 1)
        self.env.press(game, "UP")
        self.assertEqual(pane.top, 0)
        self.env.press(game, "RIGHT")
        self.assertNotEqual(pane.mods[pane.m].name, first)
        self.env.frames(game, 12)
        self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ the freezer
    def test_a_stores_and_takes_back_and_full_places_refuse(self):
        from models.game_freezer import BOX_CAPACITY
        game, scene = self.open("freezer")
        pane = scene.view.pane
        pet = self.gg.pet_list[0]
        size = len(self.gg.pet_list)
        pane.go_slot(0)
        self.env.press(game, "A")                  # its menu: STORE first
        self.assertEqual(pane.menu["keys"][0], "store")
        self.env.press(game, "A")
        self.assertNotIn(pet, self.gg.pet_list)
        self.assertEqual(pane.pets(), [pet])
        self.env.frames(game, 12)
        # saved at once: another visit reads it from the file
        _game2, scene2 = self.open("freezer")
        self.assertEqual([p.name for p in scene2.view.pane.pets()], [pet.name])
        pane = scene2.view.pane
        game = _game2
        pane.go_cell(0, 0)
        self.env.press(game, "A")                  # its menu: TAKE first
        self.assertEqual(pane.menu["keys"][0], "take")
        self.env.press(game, "A")
        self.assertEqual(len(self.gg.pet_list), size)
        self.assertEqual([p for p in pane.pets() if p is not None], [], "its place stays empty")
        # a full box refuses, and says so
        pane.pets()[:] = [self.make_pet() for _ in range(BOX_CAPACITY)]
        pane.go_slot(0)
        self.env.press(game, "A")
        self.env.press(game, "A")                  # STORE
        self.assertEqual(len(self.gg.pet_list), size)
        self.assertIn("full", pane.describe())
        self.assertEqual(self.env.sounds[-1], "cancel")
        # a full party refuses
        self.gg.configuration.max_pets = size
        pane.go_cell(0, 0)
        self.env.press(game, "A")
        self.env.press(game, "A")                  # TAKE
        self.assertEqual(len(self.gg.pet_list), size)
        self.assertIn("party is full", pane.describe())
        self.env.frames(game, 12)
        self.assertEqual(self.env.error_logs(), [])

    def test_a_boxed_digimon_without_its_module_only_moves(self):
        """TAKE and STATUS read the module: without it they raised."""
        from unittest import mock
        game, scene = self.open("freezer")
        pane = scene.view.pane
        pet = self.make_pet("PENC")
        pane.pets()[:] = [pet]
        size = len(self.gg.pet_list)
        less = {k: v for k, v in self.rg.game_modules.items() if k != "PENC"}
        with mock.patch.object(self.rg, "game_modules", less):
            for blocked, words in (({}, "not installed"), ({"PENC": "9.0.0"}, "Needs Omnipet 9.0.0")):
                with mock.patch.object(self.rg, "blocked_modules", blocked):
                    pane.line = None
                    pane.go_cell(0, 0)
                    self.assertIn(words, pane.describe())
                    self.env.press(game, "SELECT")
                    self.assertIsNone(self.env.gg and scene.ui_manager.active_stats_panel)
                    self.assertIn(words, pane.describe())
            self.env.press(game, "A")
            self.assertEqual(pane.menu["keys"], ["move"])
            self.env.press(game, "A")
            pane.go_cell(2, 1)
            self.env.press(game, "A")
            self.env.frames(game, 8)
        self.assertIs(pane.pets()[7], pet)
        self.assertEqual(len(self.gg.pet_list), size)
        self.assertEqual(self.env.error_logs(), [])

    def test_a_dead_digimon_is_cleared_by_a_twice(self):
        game, scene = self.open("freezer")
        pane = scene.view.pane
        pet = self.gg.pet_list[1]
        pet.state = "dead"
        pane.go_slot(1)
        self.env.press(game, "A")                  # its menu: CLEAR first
        self.assertEqual(pane.menu["keys"][0], "clear")
        self.env.press(game, "A")
        self.assertIn(pet, self.gg.pet_list, "CLEAR asks again")
        self.assertIn("clears", pane.describe())
        self.env.press(game, "A")
        self.assertNotIn(pet, self.gg.pet_list)
        self.assertEqual(pane.pets(), [], "cleared, not stored")

    def test_a_box_changes_with_the_edges_and_the_arrows(self):
        game, scene = self.open("freezer")
        pane = scene.view.pane
        self.assertEqual((pane.zone, pane.box), ("box", 0))
        self.env.press(game, "LEFT")
        self.assertEqual(pane.box, len(pane.boxes) - 1)
        for _ in range(5):
            self.env.press(game, "RIGHT")
        self.assertEqual(pane.box, 0)

    # ------------------------------------------------------------ settings
    def test_a_setting_changes_from_its_row(self):
        game, scene = self.open("settings")
        pane = scene.view.pane
        self.assertNotIn("Secrets", [s["label"] for s in pane.secs], "a tab of its own")
        audio = next(i for i, s in enumerate(pane.secs) if s["key"] == "audio")
        for _ in range(audio):
            self.env.press(game, "DOWN")
        self.env.press(game, "RIGHT")
        self.assertEqual(pane.col, 1)
        before = self.gg.configuration.sound_volume
        self.env.press(game, "RIGHT")
        self.assertEqual(self.gg.configuration.sound_volume, (before + 1) % 11)
        self.env.press(game, "LEFT")
        self.assertEqual(self.gg.configuration.sound_volume, before)
        self.env.press(game, "B")
        self.assertEqual(pane.col, 0)
        self.assertIs(game.scene, scene)

    def test_no_setting_label_is_cut(self):
        from ui import library_kit as kit
        _game, scene = self.open("settings")
        pane = scene.view.pane
        row_w = pane.w - pane.COL - 3
        for sec in pane.secs:
            self.assertLessEqual(kit.twidth(sec["label"]) + 8, pane.COL, sec["label"])
            for row in sec["rows"]:
                value = str(row["get"]()) if row.get("get") else ""
                need = 5 + kit.twidth(row["label"]) + (3 + 5 + kit.twidth(value) + 8 if value else 10)
                self.assertLessEqual(need, row_w, (row["label"], value))

    def test_the_background_picker_shows_the_room_and_gives_it_back(self):
        game, scene = self.open("settings")
        pane = scene.view.pane
        pane.go_section(next(i for i, s in enumerate(pane.secs) if s["key"] == "background"))
        self.env.press(game, "A")
        self.env.frames(game, 5)
        if pane.level != "background":
            self.skipTest("no background unlocked in the fixture")
        self.assertFalse(scene.background.visible)
        self.env.press(game, "RIGHT")
        self.env.frames(game, 5)
        self.env.press(game, "B")
        self.env.frames(game, 5)
        self.assertTrue(scene.background.visible)
        self.assertEqual(pane.level, "rows")
        self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ the pointer
    def test_a_tap_opens_what_it_lands_on(self):
        self.env.reset(input_mode=self.rg.TOUCH_MODE)
        self.own("IC", 0)
        game, scene = self.open()
        pane = self.to(game, "cards")
        cell = pane.cell(0).move(scene.view.PANE[0], scene.view.PANE[1])
        self.env.tap(game, self.at(game, *cell.center))
        self.env.frames(game, 12)
        self.assertEqual(pane.level, "view")
        # its X, tapped, goes back
        rect = next(r for r, click, *_rest in pane.hits if click is not None and r.w == 20)
        self.env.tap(game, self.at(game, *rect.center))
        self.env.frames(game, 5)
        self.assertEqual(pane.level, "grid")
        # a tap between two controls keeps the view under the finger
        self.env.tap(game, self.at(game, 120, 150))
        self.env.frames(game, 3)
        self.assertEqual(pane.level, "grid")
        self.assertEqual(self.env.error_logs(), [])

    def test_the_wheel_and_a_drag_turn_the_pages(self):
        self.env.reset(input_mode=self.rg.MOUSE_MODE)
        game, scene = self.open("digidex", frames=60)
        pane = scene.view.pane
        self.rg.game_input.mouse_position = self.at(game, 120, 100)
        game.dispatch_input(("MOUSE_MOTION", {"pos": self.at(game, 120, 100)}))
        game.dispatch_input(("SCROLL", {"direction": "DOWN", "amount": 1}))
        self.assertEqual(pane.m // pane.mper, 1, "the wheel: the next page of devices")
        game.dispatch_input(("SCROLL", {"direction": "UP", "amount": 1}))
        self.assertEqual(pane.m // pane.mper, 0)
        for mode in (self.rg.MOUSE_MODE, self.rg.TOUCH_MODE):
            with self.subTest(mode=mode):
                self.rg.INPUT_MODE = mode
                before = pane.m // pane.mper
                game.dispatch_input(("DRAG_START", {"pos": self.at(game, 180, 100)}))
                game.dispatch_input(("DRAG_MOTION", {"pos": self.at(game, 130, 100)}))
                game.dispatch_input(("DRAG_END", {"pos": self.at(game, 130, 100)}))
                self.env.frames(game, 3)
                self.assertEqual(pane.m // pane.mper, before + 1, "a drag to the left: the next page")
        # the Secrets' list follows the finger a row at a time
        pane = self.to(game, "secrets")
        pane.m = next(i for i, m in enumerate(pane.mods) if len(m.unlocks) > pane.vis + 2)
        game.dispatch_input(("DRAG_START", {"pos": self.at(game, 120, 140)}))
        game.dispatch_input(("DRAG_MOTION", {"pos": self.at(game, 120, 140 - 2 * pane.ROW)}))
        game.dispatch_input(("DRAG_END", {"pos": self.at(game, 120, 140 - 2 * pane.ROW)}))
        self.assertEqual(pane.top, 2)
        self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ speed
    def test_a_still_tab_is_not_redrawn_every_frame(self):
        self.gg.quests = [self.quest(False)]
        game, scene = self.open(frames=60)
        view = scene.view
        renders = [0]
        original = view.render

        def counting():
            renders[0] += 1
            return original()

        view.render = counting
        self.env.frames(game, 60)
        self.assertLessEqual(renders[0], 12, "only the cursor's breath redraws a still pane")


if __name__ == "__main__":
    unittest.main()
