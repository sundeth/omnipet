"""TWIN capture: answering a Digimon Twin with the known code and recording it."""

import os
import re
import sys
import time
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

# These tests live under utilities/claude/tests/, three folders below
# the repo root, so they are not carried in the git repository.
REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

import pygame  # noqa: E402

from core import runtime_globals  # noqa: E402
from battle.sim import protocol_constants  # noqa: E402
from battle.dcom.dcom_capture import DComCapture, digit_sum  # noqa: E402

TWIN = protocol_constants.TWIN

#: A made-up Twin side, and the replies the code's operators make to it:
#: P2 echoes digit 1 and flips digit 2 by 2 (B -> 9), and P4's check digit
#: brings our P1-P4 to 4 mod 16 (33 + c + 15 = 4 mod 16, so c = 4).
THEIRS = ["1A27", "3B47", "0007", "5C0F"] + ["0000"] * 16
OURS = ["0007", "3907", "0007", "400F"] + ["0000"] * 16


def transcript(theirs, ours):
    """An adapter line for an exchange the device opened."""
    return " ".join(f"r:{t} s:{o}" for t, o in zip(theirs, ours)) + " t"


def setUpModule():
    os.chdir(REPO_ROOT)
    pygame.init()
    pygame.display.set_mode((240, 240))
    # Fonts cached before another module's pygame.quit() are dangling, and
    # rendering through one is an access violation (see test_rpm).
    from utils import asset_utils
    asset_utils._font_cache.clear()


def tearDownModule():
    from utils import asset_utils
    asset_utils._font_cache.clear()
    pygame.quit()


class ConstantsTests(unittest.TestCase):
    def test_the_code_is_the_shipped_punchbag(self):
        with open(os.path.join(os.path.dirname(SRC), "tests", "support", "data", "digiroms.txt"), encoding="utf-8") as f:
            text = f.read()
        shipped = re.search(r"Twin battle/event\s*\n(?:\s*#.*\n)*\s*(\S+)", text).group(1)
        self.assertEqual(TWIN.CAPTURE_ROM, shipped)

    def test_the_code_has_the_twins_packet_count(self):
        self.assertTrue(TWIN.CAPTURE_ROM.startswith(TWIN.DCOM_OP + "2-"))
        self.assertEqual(len(TWIN.CAPTURE_ROM.split("-")) - 1, TWIN.PACKET_COUNT)

    def test_twin_is_battled_a_turn_at_a_time_and_still_recordable(self):
        """A battle format since 2026-11-24, fought a turn at a time (no
        single exchange: battle/twin_live.py); the capture code stays for
        utilities/TWIN/twin_capture.py."""
        self.assertIn("TWIN", protocol_constants.BATTLE_FORMATS)
        self.assertIs(protocol_constants.get_constants("TWIN"), TWIN)
        self.assertTrue(protocol_constants.turn_based("TWIN"))
        self.assertNotIn("TWIN", protocol_constants.EXCHANGE_FORMATS)
        self.assertIs(protocol_constants.capture_constants("TWIN"), TWIN)
        self.assertIsNone(protocol_constants.capture_constants("DMOG"))

    def test_the_made_up_replies_follow_the_codes_operators(self):
        self.assertEqual(digit_sum(OURS[:TWIN.CAPTURE_CHECK_PACKETS]),
                         TWIN.CAPTURE_CHECK_REMAINDER)


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.capture = DComCapture("TWIN")

    def test_a_whole_exchange_is_kept_and_laid_out(self):
        report = self.capture.record(transcript(THEIRS, OURS))
        self.assertEqual(self.capture.captures, [(OURS, THEIRS)])
        text = "\n".join(report)
        self.assertIn("TWIN EXCHANGE #1: 20 of 20 packets", text)
        self.assertIn("P4  5C0F  body 5C0  EOL F  | ours 400F", text)
        self.assertIn("all zero: P5-P20", text)
        self.assertIn("ours 4 (the code asks for 4)", text)
        self.assertIn("P2 echo: TWIN 3B47 -> ours 3907, XOR per digit 0240", text)

    def test_zero_packets_are_data(self):
        self.capture.record(transcript(THEIRS, OURS))
        self.assertEqual(len(self.capture.captures[0][1]), 20)

    def test_a_short_exchange_is_kept_too(self):
        report = self.capture.record(transcript(THEIRS[:3], OURS[:3]))
        self.assertIn("3 of 20 packets", report[0])
        self.assertEqual(len(self.capture.captures), 1)

    def test_a_line_without_packets_is_not_an_exchange(self):
        self.assertEqual(self.capture.record("t"), [])
        self.assertEqual(self.capture.captures, [])

    def test_the_next_exchange_shows_what_changed(self):
        self.capture.record(transcript(THEIRS, OURS))
        changed = ["1A27", "3D47"] + THEIRS[2:]
        report = self.capture.record(transcript(changed, OURS))
        self.assertIn("since #1: P2 3B47->3D47", report[-1])
        report = self.capture.record(transcript(changed, OURS))
        self.assertIn("since #2: identical", report[-1])

    def test_it_answers_with_the_code_as_written(self):
        self.assertEqual(self.capture.cable_command(), TWIN.CAPTURE_ROM)
        self.assertEqual(self.capture.expected_packet_count, 20)
        self.assertEqual(self.capture.minigame, "None")
        self.assertFalse(self.capture.goes_first)

    def test_only_capture_lines_can_be_recorded(self):
        with self.assertRaises(ValueError):
            DComCapture("DMOG")


class FakeController:
    """An adapter that has said what it is and remembers what it was sent."""

    def __init__(self, info="wificom & pico-terminal"):
        self.device_info = info
        self.sent = []
        self.disconnected = False

    def _send_raw(self, data):
        self.sent.append(data)

    def disconnect(self):
        self.disconnected = True


class LiveIntro(unittest.TestCase):
    """A live Twin battle opens as the device does: OK!, then READY (owner,
    2026-12-05: "add the ready phase"), each kept only whole and only while
    turn 1's charge still ends before the link must answer the Twin."""

    def steps(self, left):
        from scenes.scene_battle_pvp import SceneBattlePvP
        scene = SceneBattlePvP.__new__(SceneBattlePvP)
        with mock.patch.object(runtime_globals.game_sound, "get_duration", return_value=3.09):
            return [(name, round(at, 2), round(length, 2)) for name, at, length in scene._live_steps(left)]

    def test_ok_then_ready_when_both_fit(self):
        # The owner's battle of 10:50: the screen up with 6.7 s left
        self.assertEqual(self.steps(6.7), [("OK", 0.0, 1.0), ("READY", 1.0, 3.09)])
        self.assertEqual(self.steps(None), [("OK", 0.0, 1.0), ("READY", 1.0, 3.09)], "we opened")

    def test_ready_alone_then_the_ok_alone_then_nothing(self):
        self.assertEqual(self.steps(6.0), [("READY", 0.0, 3.09)])
        self.assertEqual(self.steps(3.5), [("OK", 0.0, 0.95)])
        self.assertEqual(self.steps(2.8), [])


class ViewTests(unittest.TestCase):
    """DCom on TWIN (2026-11-24): the header exchange in the view, then the
    battle screen with the adapter kept open (battle/twin_live.py)."""

    def view(self, info="wificom & pico-terminal"):
        from scenes.connect_views.dcom_view import DComView
        from ui.ui_manager import UIManager

        class Pet:
            module = "TWIN"
            name = "Gaomon"
            attribute = "Da"
            hunger = 4
            strength = 0
            power = 40

        with mock.patch.object(DComView, "_start_dcom_scan"):
            view = DComView(UIManager("RED"), lambda *a, **k: None,
                            selected_pets=[Pet()])
        view.dcom_controller = FakeController(info)
        self.addCleanup(view.cleanup)
        return view

    def test_choosing_twin_answers_with_our_header(self):
        """Gaomon's number, base 24 at no Strength arrow, no charge first."""
        from battle.dcom.twin_battle import TwinBattleLink
        from battle.sim import twin_wire
        view = self.view()
        view._on_protocol_select("TWIN")
        self.assertIsInstance(view.simulator, TwinBattleLink)
        self.assertEqual(view.phase, "communicating")
        self.assertEqual(view.dcom_controller.sent,
                         ["IC2-" + "-".join(twin_wire.header(4, False, False, 0x18)) + "\r"])

    def end_of_wait(self, view, line):
        """*line* heard, then the wait's next frame: (status, phase)."""
        view.comm_start_time = time.time()
        view.communicating = True
        self.assertFalse(view._consume_line(line))
        view._update_dcom_communication()
        return view.status_label.text, view.communicating

    def test_an_ic_on_the_twins_line_is_named(self):
        """The owner's real iC held to the TWIN line (2026-12-05): its five
        battle packets are no Twin header; the wait ends, naming it, rather
        than waiting out its minute ("better to get an error")."""
        view = self.view()
        view._on_protocol_select("TWIN")
        status, waiting = self.end_of_wait(
            view, "r:E067 s:0007 r:4317 s:0007 r:0B37 s:0007 r:3FF7 s:F5CF r:11F7")
        self.assertIn("iC", status)
        self.assertIn("pick IC", status)
        self.assertFalse(waiting)
        self.assertEqual(view.dcom_controller.sent[-1], "P\r", "the adapter paused")

    def test_a_twin_on_the_ic_line_is_named(self):
        """The owner's Twin (BATTLE) held to the IC line (2026-12-05): its
        header came in, four packets of the iC's five."""
        view = self.view()
        view._on_protocol_select("IC")
        status, waiting = self.end_of_wait(
            view, "r:C087 s:0017 r:0A47 s:4067 r:2C17 s:0197 r:D1DF s:0E17 t")
        self.assertIn("Digimon Twin", status)
        self.assertIn("pick TWIN", status)
        self.assertFalse(waiting)

    def test_a_short_ic_exchange_is_not_taken_for_a_twin(self):
        """An iC's exchange broken off after four packets is not a Twin's
        header (they do not check as one): the wait goes on."""
        view = self.view()
        view._on_protocol_select("IC")
        _status, waiting = self.end_of_wait(
            view, "r:E067 s:0017 r:4317 s:4067 r:0B37 s:0197 r:3FF7 s:0E17 t")
        self.assertTrue(waiting)
        self.assertIsNone(view._wrong_device)

    def test_the_header_hands_the_battle_on_with_the_adapter_open(self):
        """Capture 513's Puppetmon opens: the adapter is paused for turn 1's
        charge (2026-12-05: no Single kept ready), the battle screen takes it,
        and turn 1's deadline runs from the header."""
        from battle import twin_live
        view = self.view()
        view._on_protocol_select("TWIN")
        controller = view.dcom_controller
        ours = view.simulator.side.header()
        line = " ".join(f"r:{t} s:{o}" for t, o in zip("C1C7 0327 4087 5B2F".split(), ours)) + " t"
        with mock.patch("utils.scene_utils.change_scene") as change:
            self.assertTrue(view._consume_line(line))
            view._process_battle_result()
        change.assert_called_once_with("battle_pvp")
        live = runtime_globals.pvp_battle_data["twin_live"]
        self.assertIsInstance(live, twin_live.TwinLiveBattle)
        self.assertEqual(live.side.theirs["name"], "Puppetmon")
        self.assertEqual(controller.sent[-1], "P\r")
        self.assertTrue(live.clocked)
        self.assertIsNotNone(live.answer_left())
        self.assertFalse(controller.disconnected)
        self.assertIsNone(view.dcom_controller)
        self.assertTrue(runtime_globals.pvp_battle_data["enemy_first"])

    def test_a_prong_adapter_is_warned_and_its_refusal_named(self):
        view = self.view(info="dmcomm-original 4")
        view._on_protocol_select("TWIN")
        self.assertIn("infrared", view._transport_warning)
        view._consume_line("(paused)")
        self.assertIn("infrared firmware", view._connection_diagnosis())


if __name__ == "__main__":
    unittest.main()
