"""The battle items offered on the D-Com wire (the iC's weapons, packet 3).

Until 2026-11-24 this file also tested AdventureBattleView's own Menu lists
(the Food menu, the battle item list: BAT-F10). Those lists were dead code:
AdventureFightView, the only adventure battle view, draws its own prompts,
and the lists were removed (the UI audit of 2026-11-24). The prompts'
behaviour is tested in tests/game/battle/test_adventure_trail.py and
test_adventure_scene_flow.py.
"""

import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

from core import runtime_globals  # noqa: E402


class FakeUI:
    """Just what the view asks of a UI manager."""

    def __init__(self):
        self.active_menu = None
        self.show_external_border = True
        self.components = []

    def add_component(self, component):
        self.components.append(component)

    def remove_component(self, component):
        if component in self.components:
            self.components.remove(component)

    def set_active_menu(self, menu):
        self.active_menu = menu
        if menu is not None:
            menu.manager = self


def _quiet():
    return (patch.object(runtime_globals, "game_sound", SimpleNamespace(play=Mock())),
            patch.object(runtime_globals, "game_console", SimpleNamespace(log=Mock())),
            patch.object(runtime_globals, "game_message", SimpleNamespace(add_slide=Mock())))


class DComWeaponTests(unittest.TestCase):
    """The iC's weapons go on the DCom wire (packet 3): chosen before the
    charge, used up by the battle."""

    def view(self, battle_format="IC"):
        from scenes.connect_views.dcom_view import DComView
        view = DComView.__new__(DComView)
        view.ui_manager = FakeUI()
        view.selected_pets = [SimpleNamespace(module="IC", digisoul="Dragon", stage=3)]
        view.battle_format = battle_format
        view.simulator = SimpleNamespace()
        view.items_menu = None
        view.phase = "protocol_select"
        view.status_label = SimpleNamespace(set_text=Mock())
        view._start_minigame = Mock()
        return view

    def test_a_weapon_then_the_charge(self):
        cannon = SimpleNamespace(id="cannon", name="Digi Cannon", module="IC", protocol_value=9)
        stock = {"n": 1}

        def rows(module, pet):
            return [(cannon, stock["n"])] if stock["n"] else []

        def use(item, pets):
            stock["n"] -= 1
            return []
        view = self.view()
        a, b, c = _quiet()
        with a, b, c, patch.dict(runtime_globals.game_modules, {"IC": SimpleNamespace(name="IC")}), \
                patch("utils.battle_items.wire_items", side_effect=rows), \
                patch("utils.battle_items.use_battle_item", side_effect=use) as used, \
                patch("scenes.connect_views.dcom_view.DComView._capturing", False):
            view._offer_battle_items()
            self.assertEqual(view.phase, "battle_items")
            view._start_minigame.assert_not_called()
            view.items_menu.set_selected_index(1)
            view.items_menu.handle_event(("A", None))
        used.assert_called_once()
        view._start_minigame.assert_called_once()   # nothing left: straight to the charge

    def test_another_line_goes_straight_to_the_charge(self):
        view = self.view("DMX")
        with patch("scenes.connect_views.dcom_view.DComView._capturing", False):
            view._offer_battle_items()
        view._start_minigame.assert_called_once()

    def test_the_battle_uses_the_weapon_up(self):
        from core import game_globals
        from utils import battle_items
        effects = {"attack": {"amount": 1, "boost_time": 1, "module": "IC", "item_id": "cannon"},
                   "hp": {"amount": 2, "boost_time": 2, "module": "DMX", "item_id": "rom"}}
        a, b, c = _quiet()
        with a, b, c, patch.object(game_globals, "battle_effects", effects):
            battle_items.count_down("IC")
        self.assertEqual(list(effects), ["hp"], "another module's effect is left alone")


if __name__ == "__main__":
    unittest.main()
