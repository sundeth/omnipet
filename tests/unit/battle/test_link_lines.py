"""The device line a D-Com or WiFiCom battle is fought on.

The Battle scene's D-COM and WIFICOM screens choose it (link_common.LinePick,
starting on the Digimon's own line: link_common.own_line) and build their
core with it. Until 2026-11-29 the cores had a device-line grid of their own
(ProtocolSelector), hidden behind the screens; these tests were its view
tests (tests/unit/ui/test_protocol_selector.py), kept for the rules it
carried.
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

from core import runtime_globals  # noqa: E402
from battle.sim import protocol_constants  # noqa: E402


class Module:
    def __init__(self, battle_protocol):
        self.battle_protocol = battle_protocol


class OwnLine(unittest.TestCase):
    """The line a Digimon's module belongs to: where the screens start."""

    def own_line(self, module_name, modules):
        from scenes.battle_views.link_common import own_line
        with mock.patch.object(runtime_globals, "game_modules", modules):
            return own_line(SimpleNamespace(module=module_name))

    def test_each_module_starts_on_its_line(self):
        modules = {"DM20": Module("DM20"), "DMH": Module("DMC"),
                   "IC": Module("IC"), "OLD": Module("PENX"),
                   "OLD_IC": Module("DMM"),
                   "ACCEL": Module("DMM"), "TWIN": Module("TWIN"),
                   "PENPROG": Module("None"), "VB": Module("None")}
        expected = {"DM20": "DM20", "DMH": "DMC", "IC": "IC",
                    # Legacy spelling of the Digimon Mini line.
                    "OLD": "DMM",
                    # A declared line the menu offers wins over the name.
                    "ACCEL": "DMM",
                    # Its own battle format (2026-11-24).
                    "TWIN": "TWIN",
                    # Declaring none, a module named after a line gets it.
                    "PENPROG": "PENPROG",
                    "VB": None, "MISSING": None}
        for module_name, line in expected.items():
            self.assertEqual(self.own_line(module_name, modules), line, module_name)

    def test_a_lines_named_owner_wins(self):
        """An IC module saved when it declared DMM is still the iC."""
        modules = {"OLD_IC": Module("DMM")}
        with mock.patch.object(protocol_constants.IC, "NATIVE_MODULES", ("IC", "OLD_IC")):
            self.assertEqual(self.own_line("OLD_IC", modules), "IC")


class NotReady(unittest.TestCase):
    """A line with neither a battle format nor a capture code is refused,
    never fought as DM20 (the screens offer only ready lines; the cores say
    so if one comes anyway)."""

    def quiet(self):
        return (mock.patch.object(runtime_globals, "game_sound", SimpleNamespace(play=mock.Mock())),
                mock.patch.object(runtime_globals, "game_console", SimpleNamespace(log=mock.Mock())))

    def test_dcom(self):
        from scenes.connect_views import Line
        from scenes.connect_views.dcom_view import DComView
        view = DComView.__new__(DComView)
        view.selected_pets = [SimpleNamespace(module="DM20")]
        view.status_label = Line()
        view.battle_format = None
        a, b = self.quiet()
        with a, b:
            view._on_protocol_select("ACCEL")
        self.assertIsNone(view.battle_format)
        self.assertEqual(view.phase, "protocol_select")
        self.assertEqual(view.status_label.text, "ACCEL is not ready yet")

    def test_wificom(self):
        from scenes.connect_views import Line
        from scenes.connect_views.wificom_view import WiFiComView
        view = WiFiComView.__new__(WiFiComView)
        view.status_label = Line()
        view.battle_format = None
        a, b = self.quiet()
        with a, b:
            view._on_protocol_select("PENX")
        self.assertIsNone(view.battle_format)
        self.assertEqual(view.phase, "protocol_select")
        self.assertEqual(view.status_label.text, "PENX is not ready yet")


if __name__ == "__main__":
    unittest.main()
