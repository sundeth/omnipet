"""Digi Press, the Digivice Burst's own money game (owner, 2026-12-22).

Played on a clock the test moves, so what was read off the owner's video
(utilities/IC/burst minigame/burst_minigame_2_20261222.mp4) -- the bars, a
round's length, the press, what passes, the prizes -- is checked without
waiting for it. The third bar's rule is Wikimon's.
"""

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
from training import digi_press, ic_minigame, training  # noqa: E402
from training.digi_press import (  # noqa: E402
    BAR_MS, BOTAMON, FIGURES, PRESSED_MS, PRIZES, ROUND_MS, TAUNT_MS, DigiPress, step_of)
from training.ic_minigame import READY_20X_MS, START_20X_MS  # noqa: E402

FIGHT_MONEY = {"name": "Fight Money", "unit": "P", "cap": 9999}
ASSETS = os.path.join(REPO_ROOT, "assets")
ORIGINALS = os.path.join(REPO_ROOT, "utilities", "IC", "originals")
SKULLS = [figure for figure in FIGURES if figure != BOTAMON]


class FakePet:
    def __init__(self, **fields):
        self.__dict__.update(fields)


def quiet_sound():
    return SimpleNamespace(play=mock.Mock(return_value=None), get_duration=lambda name: 0,
                           stop=lambda name: None, is_playing=lambda name: False)


class DigiPressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.chdir(REPO_ROOT)
        pygame.init()
        pygame.display.set_mode((240, 240))

    def setUp(self):
        self.now = 0
        self.pet = FakePet(module="IC", hunger=3, stage=3, atk_main=1, atk_alt=0, atk_alt_2=0,
                           reliability=15, burst_points=50, _apply_reliability_event=mock.Mock())
        self.sound = quiet_sound()
        targets = [self.pet]
        for patch in (
                mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: self.now),
                mock.patch.object(training, "get_training_targets", return_value=targets),
                mock.patch.object(ic_minigame, "get_training_targets", return_value=targets),
                mock.patch.object(training, "distribute_pets_evenly", mock.Mock()),
                mock.patch.object(runtime_globals, "game_sound", self.sound),
                mock.patch.object(runtime_globals, "game_state", "training"),
                mock.patch.object(runtime_globals, "game_modules", {
                    "IC": SimpleNamespace(currencies=[FIGHT_MONEY],
                                          training_uses_battle_cost=True, battle_cost_type="Hunger",
                                          battle_cost_amount=1,
                                          folder_path=os.path.join(REPO_ROOT, "modules", "IC"))}),
                mock.patch.object(game_globals, "currency", {})):
            patch.start()
            self.addCleanup(patch.stop)
        digi_press.random.seed(5)
        from ui.ui_manager import UIManager
        self.game = DigiPress(UIManager("GREEN"))
        self.surface = pygame.Surface((240, 240))

    # ------------------------------------------------------------ driving
    def tick(self, ms=10):
        self.now += ms
        self.game.update()
        if self.game.phase in ("alert", "charge"):
            self.game.draw(self.surface)

    def wait(self, ms):
        end = self.now + ms
        while self.now < end:
            self.tick(min(10, end - self.now))

    def played(self):
        return [c.args[0] for c in self.sound.play.call_args_list]

    def start(self):
        for _ in range(10000):
            if self.game.phase != "alert":
                break
            self.tick()
        self.assertEqual(self.game.phase, "charge")
        self.sound.play.reset_mock()

    def show(self, figure):
        """A round of *figure*, from its first moment."""
        self.game.figure = figure
        self.game.set_step("round")

    def press(self):
        self.game.handle_event(("A", None))

    def pass_round(self):
        self.show(SKULLS[0])
        self.wait(300)
        self.press()
        self.wait(PRESSED_MS)

    def finish(self):
        """A skull left alone, then on to the result."""
        self.show(SKULLS[0])
        self.wait(ROUND_MS)
        self.assertEqual(self.game.step, "taunt")
        self.wait(TAUNT_MS)
        self.assertEqual(self.game.phase, "result")

    # ------------------------------------------------------------ the tests
    def test_the_20x_ready_and_start_open_it(self):
        self.assertEqual(self.game.phase, "alert")
        while self.game.phase == "alert":
            self.tick()
        self.assertGreaterEqual(self.now, READY_20X_MS + START_20X_MS)
        self.assertEqual(self.played(), ["ic20_ready", "ic20_start"])
        self.assertEqual(self.game.step, "round")
        self.assertIn(self.game.figure, FIGURES)

    def test_every_figure_comes_up(self):
        self.start()
        seen = set()
        for _ in range(60):
            self.game.new_round()
            seen.add(self.game.figure)
        self.assertEqual(seen, set(FIGURES))

    def test_the_bars_light_in_turn(self):
        self.start()
        self.show(BOTAMON)
        lit = {}
        for ms in range(10, ROUND_MS, 10):
            self.tick()
            lit.setdefault(self.game.bars, ms)
        self.assertEqual([lit[k] for k in (1, 2, 3)], list(BAR_MS))

    def test_a_skull_has_to_be_pressed_before_the_third_bar(self):
        self.start()
        for figure in SKULLS:
            for ms, right in ((100, True), (BAR_MS[0], True), (BAR_MS[2] - 10, True), (BAR_MS[2], False),
                              (ROUND_MS - 10, False)):
                with self.subTest(figure=figure, ms=ms):
                    before = self.game.passed
                    self.show(figure)
                    self.wait(ms)
                    self.press()
                    self.assertEqual(self.game.step, "pressed")
                    self.wait(PRESSED_MS)
                    self.assertEqual(self.game.passed - before, 1 if right else 0)
                    self.assertEqual(self.game.step, "round" if right else "taunt")

    def test_a_skull_left_alone_ends_it(self):
        self.start()
        self.show(SKULLS[1])
        self.wait(ROUND_MS - 10)
        self.assertEqual(self.game.step, "round")
        self.tick()
        self.assertEqual(self.game.step, "taunt")
        self.assertEqual(self.played(), ["ic_fail"])

    def test_botamon_is_left_alone_or_pressed_after_the_third_bar(self):
        self.start()
        self.show(BOTAMON)
        self.wait(ROUND_MS)
        self.assertEqual((self.game.passed, self.game.step), (1, "round"))
        for ms, right in ((BAR_MS[0], False), (BAR_MS[1], False), (BAR_MS[2], True)):
            with self.subTest(ms=ms):
                before = self.game.passed
                self.show(BOTAMON)
                self.wait(ms)
                self.press()
                self.wait(PRESSED_MS)
                self.assertEqual(self.game.passed - before, 1 if right else 0)

    def test_the_bars_stop_under_the_press_and_it_stays_down(self):
        self.start()
        self.show(SKULLS[0])
        self.wait(BAR_MS[0] + 20)
        self.press()
        self.press()                            # nothing: it is down already
        self.assertEqual(self.played(), ["ic_menu"])
        self.wait(PRESSED_MS - 10)
        self.assertEqual((self.game.step, self.game.bars), ("pressed", 1))
        self.tick()
        self.assertEqual((self.game.step, self.game.bars), ("round", 0))
        self.assertEqual(self.played(), ["ic_menu", "ic_success"])

    def test_a_tap_presses_too(self):
        self.start()
        for event in (("LCLICK", {"pos": (120, 120)}), ("DRAG_END", {"pos": (10, 230)})):
            self.show(SKULLS[0])
            self.game.handle_event(event)
            self.assertEqual(self.game.step, "pressed")

    def test_the_prizes_the_video_shows(self):
        for passed, prize in ((0, 0), (1, 10), (2, 10), (4, 20), (8, 50), (20, 50)):
            self.assertEqual(PRIZES[step_of(passed)][1], prize, passed)
        self.assertEqual([step_of(n) for n in range(9)], [0, 1, 1, 1, 2, 2, 2, 2, 3])

    def test_nothing_passed_is_bad_and_pays_nothing(self):
        self.start()
        self.finish()
        self.assertEqual((self.game.grade, self.game.prize, self.game.succeeded), (0, 0, False))
        self.assertEqual(self.played(), ["ic_fail"], "once, as the taunt starts")

    def test_four_passed_pay_20_but_are_no_success(self):
        self.start()
        for _ in range(4):
            self.pass_round()
        self.finish()
        self.assertEqual((self.game.grade, self.game.prize, self.game.succeeded), (2, 20, False))

    def test_eight_passed_pay_50_and_raise_reliability(self):
        self.start()
        for _ in range(9):
            self.pass_round()
        self.assertEqual(self.game.phase, "charge", "only a mistake ends it")
        self.finish()
        self.assertEqual((self.game.grade, self.game.prize, self.game.succeeded), (3, 50, True))
        self.game.apply_training_results()
        self.assertEqual(game_globals.currency, {"IC": {"Fight Money": 50}})
        self.pet._apply_reliability_event.assert_called_once_with("reliability_minigame_success")
        self.assertEqual(self.pet.burst_points, 50, "no Burst Points: that is the Air Signal's")

    def test_it_draws_with_the_effects_off(self):
        with mock.patch.object(ic_minigame, "flashy", return_value=False):
            self.start()
            self.show(SKULLS[0])
            self.tick()
            self.assertEqual(self.game.head_row(0), digi_press.HEAD_UP)
            self.press()
            self.assertEqual(self.game.head_row(0), digi_press.HEAD_DOWN, "down at once, as on the device")
            self.wait(PRESSED_MS)
            self.assertEqual(self.game.head_row(0), digi_press.HEAD_UP)


class ArtTests(unittest.TestCase):
    #: The originals' sizes (3 px a dot); the game's copies are at twice that
    SIZES = {"housing": (48, 27), "head": (42, 18), "shaft": (24, 3), "skull_1": (24, 24),
             "skull_1_flat": (24, 9), "skull_2": (24, 24), "skull_2_flat": (24, 9),
             "botamon": (24, 24), "botamon_flat": (30, 9)}

    def test_every_sprite_is_in_the_game_and_kept_as_an_original(self):
        from PIL import Image
        for name, (w, h) in self.SIZES.items():
            with self.subTest(name=name):
                art = os.path.join(ASSETS, "minigames", "digi_press", f"digi_press_{name}.png")
                original = os.path.join(ORIGINALS, "digi_press", f"digi_press_{name}.png")
                self.assertEqual(Image.open(art).size, (w * 2, h * 2))
                self.assertEqual(Image.open(original).size, (w, h))

    def test_the_bonus_list_plays_it(self):
        from training.training_modes import BONUS_MODES
        self.assertIs(BONUS_MODES["digi_press"]["cls"], DigiPress)
        self.assertNotIn("takes", BONUS_MODES["digi_press"], "every iC Digimon plays")


if __name__ == "__main__":
    unittest.main()
