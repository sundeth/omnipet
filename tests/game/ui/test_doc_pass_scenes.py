# -*- coding: utf-8 -*-
"""Scene fixes from the 2026-10-22 documentation pass
(utilities/claude/docs/archive/doc-pass-findings-2026-10-22.md), in the running game.

(1, the first evolution cutscene, went with the scene on 2026-10-27.)
7   A on a Library quest that can be claimed claims it
8   a new day while the main screen or the Library stays open deals the
    day's quests
22  BACK from the Discord pet selection returns to the main menu (since
    2026-11-21 the Battle scene's DISCORD screen: B returns to its LINK tab)
30  the Library's hints say LEFT/RIGHT for LEFT/RIGHT
31  Secrets scrolls by the wheel
33  a stage-8 Digimon (DMX's Jesmon GX) shows on Status and in the Digidex
(28, the full freezer box, is test_library_scene's freezer test since the
Library of 2026-11-20; 32, the Digidex FILTER, went with the old Digidex: the
new one jumps to a stage instead.)
36  the Status Evolution Timer reads the evolution clock
38  Data is "Data"; Next Evolution has a tooltip; a 4-digit trophy count
    shows 999; the Reliability tooltip gives the value; the wheel moves the
    Status pet row
40  no Strength hearts for an iC Digimon; the press that wakes the
    screensaver only wakes it
48  the healing strip shows the party a dose reaches
"""
import datetime
import os
import sys
import types
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")


def has(*names):
    return all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in names)


@unittest.skipUnless(has("DMC", "PENC", "IC", "VB", "DMX"), "modules/ is gitignored")
class DocPassScenes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg

    def pet(self, module):
        return next(p for p in self.gg.pet_list if p.module == module)

    def make_pet(self, module, stage, name=None):
        from models.game_pet import GamePet
        from utils.module_utils import get_module
        records = [m for m in get_module(module).get_monsters_by_stage(stage)
                   if name is None or m.get("name") == name]
        pet = GamePet(dict(records[0], module=module))
        pet.hunger = pet.strength = 4
        return pet

    # ------------------------------------------------------------ 7
    def test_a_on_a_claimable_quest_claims_it(self):
        from models.game_quest import GameQuest, QuestStatus, QuestType, RewardType
        quest = GameQuest("q-doc", "Win", "DMC", QuestType.BATTLE, 1, RewardType.TROPHY, 1, 1)
        quest.current_amount, quest.status = 1, QuestStatus.SUCCESS
        self.gg.quests = [quest]
        game = self.env.game("library")
        self.env.frames(game, 2)
        self.assertEqual(game.scene.view.key, "quests", "a reward waits: the Library opens on QUESTS")
        self.assertEqual(game.scene.view.pane.focus, 0)
        self.env.press(game, "A")
        self.assertEqual(quest.status, QuestStatus.FINISHED)

    # ------------------------------------------------------------ 8
    def test_a_new_day_deals_new_quests_on_the_main_screen(self):
        import core.constants as constants
        game = self.env.game("game")
        self.env.frames(game, 1)
        old = list(self.gg.quests)
        self.assertTrue(old, "the main screen deals the day's quests")
        self.gg.xai_date = datetime.date.today() - datetime.timedelta(days=1)
        marker = object()
        with patch("utils.quest_event_utils.generate_daily_quests", return_value=[marker]):
            self.env.frames(game, constants.FRAME_RATE + 1)
        self.assertEqual(self.gg.quests, [marker])
        self.assertEqual(self.gg.xai_date, datetime.date.today())

    def test_a_new_day_deals_new_quests_in_the_library(self):
        import core.constants as constants
        game = self.env.game("library")
        self.env.frames(game, 1)
        self.gg.xai_date = datetime.date.today() - datetime.timedelta(days=1)
        with patch("utils.quest_event_utils.generate_daily_quests", return_value=[]) as deal:
            self.env.frames(game, constants.FRAME_RATE + 1)
        self.assertTrue(deal.called)
        self.assertEqual(self.gg.xai_date, datetime.date.today())

    # ------------------------------------------------------------ 22
    def test_back_from_the_discord_screen_opens_the_link_tab(self):
        self.rg.scene_battle_initial_view = ("discord", {})
        game = self.env.game("battle")
        self.env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "discord")
        self.env.press(game, "B")
        for _ in range(30):                 # B acts when its press ends (ui.press)
            if game.scene.current_view_name != "discord":
                break
            self.env.frames(game, 1)
        self.assertEqual(game.scene.current_view_name, "main_menu")
        self.assertEqual(game.scene.current_view.tab, "link", "not back on LINK")

    # ------------------------------------------------------------ 30, 31
    def test_the_library_hints_say_left_right(self):
        import inspect
        from scenes import scene_library
        from scenes.library_views import digidex, freezer, secrets, settings
        for module in (scene_library, digidex, freezer, secrets, settings):
            with self.subTest(module=module.__name__):
                self.assertNotIn('"L/R:', inspect.getsource(module))

    def test_secrets_scroll_by_the_wheel(self):
        from ui.components.library_view import TAB_KEYS
        self.env.reset(input_mode=self.rg.MOUSE_MODE)
        game = self.env.game("library")
        self.env.frames(game, 2)
        view = game.scene.view
        view.open_tab(TAB_KEYS.index("secrets"))
        self.env.frames(game, 12)
        pane = view.pane
        pane.m = next(i for i, m in enumerate(pane.mods) if len(m.unlocks) > pane.vis)
        pane.top = 0
        m = game.scene.ui_manager
        inside = (m.ui_offset_x + int(120 * m.ui_scale), m.ui_offset_y + int(120 * m.ui_scale))
        self.rg.game_input.mouse_position = inside
        game.dispatch_input(("MOUSE_MOTION", {"pos": inside}))
        game.dispatch_input(("SCROLL", {"direction": "DOWN", "amount": 1}))
        self.assertGreater(pane.top, 0)
        game.dispatch_input(("SCROLL", {"direction": "UP", "amount": 1}))
        self.assertEqual(pane.top, 0)
        self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ 33
    def test_a_stage_8_digimon_shows_on_status_and_in_the_digidex(self):
        import core.constants as constants
        from ui.components.stats_panel import StatsPanel
        pet = self.make_pet("DMX", 8)
        self.assertEqual(pet.stage, 8)
        self.assertEqual(constants.stage_name(8), "VIII-Super Ultimate+")
        self.assertEqual(constants.stage_name(42), "42")
        self.gg.pet_list.append(pet)
        game = self.env.game("status")
        self.env.frames(game, 2)
        game.scene.on_pet_selected(pet)
        self.env.frames(game, 2)
        StatsPanel(pet)
        self.assertEqual(self.env.error_logs(), [])

    # ------------------------------------------------------------ 36
    def test_the_evolution_timer_reads_the_evolution_clock(self):
        from ui.components.status_carousel import StatusCarousel
        fmt = StatusCarousel.format_evolution_timer
        data = {"evolution_timer": 120, "evolution_minutes": 30, "timer": 10 ** 7, "evolve": [{"to": "X"}]}
        self.assertEqual(fmt(None, data), "01:30")
        self.assertEqual(fmt(None, dict(data, evolution_minutes=200)), "00:00")
        self.assertEqual(fmt(None, dict(data, evolve=[])), "")
        self.assertEqual(fmt(None, dict(data, evolution_timer="00:00")), "")
        pet = self.pet("DMC")
        pet.time, pet._evol_minutes, pet.timer = 600, 120, 5
        game = self.env.game("status")
        self.env.frames(game, 2)
        game.scene.on_pet_selected(pet)
        self.env.frames(game, 1)
        boxes = {b["id"]: b for b in game.scene.status_carousel.boxes}
        if "evolution_timer" in boxes:
            self.assertEqual(boxes["evolution_timer"]["value"], "08:00")

    # ------------------------------------------------------------ 38
    def test_status_small_fixes(self):
        from ui.components.flag_panel import FlagPanel
        from ui.components.numeric_meter import NumericMeter
        from ui.components.status_carousel import StatusCarousel
        panel = FlagPanel.__new__(FlagPanel)
        panel.flags = []
        with patch.object(FlagPanel, "_layout_flags", create=True, return_value=[]):
            try:
                panel.set_pet_flags(types.SimpleNamespace(attribute="Da"))
            except Exception:
                pass
        self.assertIn(("Da", "Attribute: Data"), panel.flags)
        self.assertEqual(StatusCarousel.box_tooltip({"id": "next_evolution", "name": "Next Evolution",
                                                     "value": "", "sprite": None}),
                         "Next Evolution: no route met yet")
        self.assertTrue(StatusCarousel.box_tooltip({"id": "next_evolution", "name": "Next Evolution",
                                                    "value": "", "sprite": object()}).endswith("heading for"))
        meter = NumericMeter(0, 0, 47, 24, "Trophies", 1234, max_digits=3)
        self.assertEqual(meter.display_text(), "999")
        meter.set_value(42)
        self.assertEqual(meter.display_text(), "42")

    def test_the_reliability_tooltip_gives_the_value(self):
        pet = self.pet("IC")
        pet.reliability = 12
        game = self.env.game("status")
        self.env.frames(game, 2)
        game.scene.on_pet_selected(pet)
        self.env.frames(game, 1)
        meter = game.scene.reliability_meter
        self.assertTrue(meter.visible)
        self.assertTrue(meter.tooltip_text.startswith("Reliability 12/31"), meter.tooltip_text)

    def test_the_wheel_moves_the_status_pet_row(self):
        self.env.reset(input_mode=self.rg.MOUSE_MODE)
        game = self.env.game("status")
        self.env.frames(game, 2)
        from ui.components.pet_list import PetList
        lists = [c for c in game.scene.ui_manager.components if isinstance(c, PetList)]
        self.assertTrue(lists, "the Status scene has a pet row")
        row = lists[0]
        before = row.selected_index
        self.assertTrue(row.handle_scroll(("SCROLL", {"direction": "DOWN", "amount": 1})))
        self.assertNotEqual(row.selected_index, before)
        self.assertTrue(row.handle_scroll(("SCROLL", {"direction": "UP", "amount": 1})))
        self.assertEqual(row.selected_index, before)

    # ------------------------------------------------------------ 40
    def test_no_strength_hearts_for_an_ic_digimon(self):
        game = self.env.game("game")
        self.env.frames(game, 1)
        scene = game.scene
        calls = []
        with patch.object(type(scene), "draw_hearts", lambda self, *a: calls.append(a)):
            scene.draw_pet(self.rg.render_surface, self.pet("IC"), 0, set(), True)
            ic_rows = len(calls)
            del calls[:]
            scene.draw_pet(self.rg.render_surface, self.pet("DMC"), 0, set(), True)
            dmc_rows = len(calls)
        self.assertEqual((ic_rows, dmc_rows), (1, 2))

    def test_the_press_that_wakes_the_screensaver_only_wakes_it(self):
        game = self.env.game("game")
        self.env.frames(game, 1)
        scene = game.scene
        scene._ss_active = True
        with patch.object(type(scene), "handle_action_keys", create=True) as act:
            self.env.press(game, "A")
            self.assertFalse(act.called, "the waking press acted")
            self.assertFalse(scene._ss_active)
            self.env.press(game, "A")
        self.assertTrue(act.called, "the next press acts")

    # ------------------------------------------------------------ 48
    def test_the_healing_strip_shows_the_party(self):
        from utils import ailments
        party = [p for p in self.gg.pet_list if p.stage > 0]
        self.rg.selected_pets = [party[0]]
        ailments.add(party[1], "sick") if hasattr(ailments, "add") else None
        game = self.env.game("healing")
        self.env.frames(game, 1)
        self.assertEqual(list(game.scene.pet_selector.pets), party)


if __name__ == "__main__":
    unittest.main()
