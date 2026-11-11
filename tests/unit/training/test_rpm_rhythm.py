"""The iC's rhythm charge as the recordings show it (2026-11-10 review).

Each rule here is one read off the owner's videos, frame by frame, with the
device's own sounds timing the presses (utilities/claude/docs/design/ic_rpm.md):
the screen changes only on a press, the first press is a reference, the bars
move one a press towards the level the reading is worth, and that level is
the closeness to the Digimon's own RPM over a ramp of five. Not firmware
parity: the interval-to-reading line is a fit.
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from ui.minigames.rpm_rhythm import (
    CHARGE_MS, MAX_BARS, RPMRhythm, level_for, rpm_for_interval,
)


def play(times, target=70, until=None, frames=()):
    charge = RPMRhythm(target)
    events = [(t, 0) for t in times] + [(t, 1) for t in frames]
    for at, is_frame in sorted(events):
        (charge.advance if is_frame else charge.press)(at)
    if until is not None:
        charge.advance(until)
    return charge


def spaced(interval, count, start=100):
    return [start + k * interval for k in range(count)]


class ReadingTests(unittest.TestCase):
    def test_the_fit_reads_the_measured_paces(self):
        """Medians of the measured (interval, reading) pairs, each within
        one step of the fit: 187 ms read 90, 240 -> 80, 294 -> 70,
        337 -> 60/65, 392 -> 55, 438 -> 50 (IC 1, IC 2, IC 5); the slow
        charge of IC 6 (01:38) read 35 at about 530 ms and 20 at about 600."""
        for interval, reading in ((187, 90), (240, 80), (294, 70), (337, 65),
                                  (392, 55), (438, 50), (530, 35), (600, 20)):
            self.assertLessEqual(abs(rpm_for_interval(interval) - reading), 5, interval)

    def test_readout_has_observed_steps_and_two_digit_cap(self):
        allowed = set(range(0, 100, 5)) | {99}
        for interval in range(60, 1000):
            self.assertIn(rpm_for_interval(interval), allowed)
        self.assertEqual(rpm_for_interval(100), 99)
        self.assertEqual(rpm_for_interval(800), 0)

    def test_readout_is_the_last_interval_not_a_whole_round_average(self):
        charge = play([100, 500, 900])
        self.assertEqual(charge.rpm, 55)
        charge.press(1100)
        self.assertEqual(charge.rpm, 90)


class LevelTests(unittest.TestCase):
    """What a reading is worth: the (reading, bars) pairs the devices showed."""

    def test_ten_on_the_digimons_rpm_and_one_fewer_per_five_away(self):
        # The purple device (IC 1, IC 2, IC 6), a Digimon of 70: 70 -> 10,
        # 75 -> 9, 80 -> 8 (held for ten presses, IC 1 01:17), 85 -> 7, 90 -> 6
        for rpm, bars in ((70, 10), (65, 9), (75, 9), (80, 8), (85, 7), (90, 6)):
            self.assertEqual(level_for(rpm, 70), bars, rpm)
        # The orange device, 65: 55 -> 8 (IC 5), 60 -> 9, and a 20X Starmon
        # (65) at 50 -> 7 (the battle capture of 2026-09-22)
        for rpm, bars in ((55, 8), (60, 9), (50, 7)):
            self.assertEqual(level_for(rpm, 65), bars, rpm)
        # The blue device, 85: 85 -> 10, 70 -> 7, 99 -> 8
        for rpm, bars in ((85, 10), (70, 7), (99, 8)):
            self.assertEqual(level_for(rpm, 85), bars, rpm)

    def test_far_from_it_the_readings_own_ramp_holds_five(self):
        # 90 and 99 against a Child's 55 both measured 5 bars (2026-09-21);
        # 40, 45 and 55 against the blue device's 85 ended on 5 (IC 6, IC 7)
        for rpm, target in ((90, 55), (99, 55), (40, 85), (45, 85), (55, 85), (25, 55)):
            self.assertEqual(level_for(rpm, target), 5, (rpm, target))

    def test_the_ramp_is_a_bar_per_five(self):
        # 20 showed 4 bars (IC 6 01:38 and the device's own screen dump),
        # 05 and 10 one bar, 00 none (IC 6 04:13)
        for rpm, bars in ((0, 0), (5, 1), (10, 2), (15, 3), (20, 4), (25, 5)):
            self.assertEqual(level_for(rpm, 70), bars, rpm)

    def test_the_devices_screen_dumps(self):
        """misc_rpm_50.png and misc_rpm_20.png: 50 with ten bars, 20 with
        four (a Digimon of 50, GeoGreymon's figure)."""
        self.assertEqual(level_for(50, 50), 10)
        self.assertEqual(level_for(20, 50), 4)


class RhythmTests(unittest.TestCase):
    def test_no_input_or_one_press_does_not_award_charge(self):
        for times in ([], [10], [5900]):
            charge = play(times, until=CHARGE_MS)
            self.assertEqual((charge.rpm, charge.bars, charge.measured), (0, 0, False))

    def test_the_second_press_takes_the_first_reading_and_the_first_bar(self):
        charge = play([300])
        self.assertEqual((charge.rpm, charge.bars), (0, 0))
        charge.press(700)
        self.assertTrue(charge.measured)
        self.assertEqual((charge.rpm, charge.bars), (55, 1))

    def test_a_steady_pace_climbs_one_bar_a_press_to_its_level_and_holds(self):
        # IC 1 01:17: a steady 80 against 70 climbed a bar a press to eight
        # and stayed there for ten presses more.
        charge = RPMRhythm(70)
        seen = []
        for at in spaced(250, 20):
            charge.press(at)
            seen.append(charge.bars)
        self.assertEqual(charge.rpm, 80)
        self.assertEqual(seen[:9], [0, 1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(set(seen[9:]), {8})

    def test_faster_is_not_automatically_better(self):
        # IC 2: about 0.31 s a press read 70 and filled the ten bars; about
        # 0.2 s read 85-90 and ended on six.
        steady = play(spaced(310, 18))
        fast = play(spaced(190, 28))
        self.assertGreater(fast.rpm, steady.rpm)
        self.assertGreater(len(fast.press_times), len(steady.press_times))
        self.assertEqual(steady.bars, 10)
        self.assertEqual((fast.rpm, fast.bars), (90, 6))

    def test_the_meter_overshoots_nothing_it_follows(self):
        """Bars already above the new level come down one a press (IC 2
        00:11: seven at 85, then six once the reading settled on 90)."""
        charge = play(spaced(310, 12))
        self.assertEqual(charge.bars, 10)
        at = charge.press_times[-1]
        seen = []
        for _ in range(6):
            at += 190
            charge.press(at)
            seen.append(charge.bars)
        self.assertEqual(seen, [9, 8, 7, 6, 6, 6])

    def test_small_cadence_variations_can_sustain_maximum_charge(self):
        # IC 2 try 2 keeps a full meter while the display alternates between
        # 65 and 70: a bar lost at 65 comes back on the next 70.
        times = [100]
        for gap in [300, 320] * 9:
            times.append(times[-1] + gap)
        charge = play(times)
        self.assertGreaterEqual(charge.bars, 9)
        self.assertEqual(max(play(times[:k]).bars for k in range(2, len(times) + 1)), 10)

    def test_nothing_decays_while_the_player_waits(self):
        # IC 6 01:38: the last press at 102.4 s left "20" and four bars on
        # screen, untouched, until the charge ended 1.8 s later.
        charge = play(spaced(310, 12))
        before = (charge.rpm, charge.bars)
        self.assertEqual(before, (70, 10))
        for at in (4000, 5000, CHARGE_MS, CHARGE_MS + 500):
            charge.advance(at)
            self.assertEqual((charge.rpm, charge.bars), before)

    def test_slow_spaced_presses_finish_on_zero(self):
        # IC 6 04:13: eight slow presses, 00 and no bars.
        charge = play(range(100, 5701, 800), until=CHARGE_MS)
        self.assertEqual((charge.rpm, charge.bars), (0, 0))

    def test_a_slow_charge_climbs_the_ramp(self):
        # IC 6 01:38 against the orange device's 65: 15, 10, 20, 35, 20 read
        # one, two, three, four and four bars.
        charge = RPMRhythm(65)
        seen = []
        for at in (0, 650, 1330, 1950, 2480, 3100):
            charge.press(at)
            seen.append((charge.rpm, charge.bars))
        self.assertEqual(seen, [(0, 0), (15, 1), (10, 2), (20, 3), (35, 4), (20, 4)])

    def test_targets_change_bars_without_changing_displayed_rpm(self):
        a, b = (play(spaced(310, 19), target) for target in (70, 85))
        self.assertEqual(a.rpm, b.rpm)
        self.assertGreater(a.bars, b.bars)
        self.assertEqual(a.bars_for_target(85), b.bars)

    def test_frame_rate_and_missed_frames_do_not_change_results(self):
        times = [100, 400, 700, 1000, 1700, 1900, 2200, 2700, 3100, 5900]
        sparse = play(times, until=CHARGE_MS)
        for period in (8, 16, 33, 100):
            dense = play(times, until=CHARGE_MS, frames=range(0, CHARGE_MS, period))
            self.assertEqual((dense.rpm, dense.bars, dense.level),
                             (sparse.rpm, sparse.bars, sparse.level))

    def test_deadline_settles_and_freezes_even_on_a_late_frame(self):
        times = spaced(310, 18)
        timely = play(times, until=CHARGE_MS)
        late = play(times, until=CHARGE_MS + 2500)
        result = late.rpm, late.bars, tuple(late.press_times)
        self.assertEqual((late.rpm, late.bars), (timely.rpm, timely.bars))
        for at in (CHARGE_MS, CHARGE_MS + 3000, CHARGE_MS + 10000):
            self.assertFalse(late.press(at))
            late.advance(at)
            self.assertEqual((late.rpm, late.bars, tuple(late.press_times)), result)

    def test_duplicate_events_do_not_create_a_fake_rhythm(self):
        charge = RPMRhythm(70)
        self.assertTrue(charge.press(100))
        self.assertFalse(charge.press(100))
        self.assertFalse(charge.press(110))
        self.assertTrue(charge.press(410))
        self.assertEqual(charge.press_times, [100, 410])
        self.assertEqual(charge.rpm, 70)

    def test_history_replay_includes_pauses_and_the_deadline(self):
        times = [100, 350, 600, 850, 1100, 2000, 2250, 2500, 5000, 5250]
        primary = play(times, 70, until=CHARGE_MS)
        for target in (50, 55, 70, 85):
            separate = play(times, target, until=CHARGE_MS)
            self.assertEqual(primary.bars_for_target(target), separate.bars)

    def test_the_bars_never_leave_the_meter(self):
        for target in (50, 70, 85):
            for interval in (60, 150, 310, 500, 900):
                charge = play(spaced(interval, 40), target, until=CHARGE_MS)
                self.assertTrue(0 <= charge.bars <= MAX_BARS, (target, interval))


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pygame
        from utils import asset_utils
        pygame.init()
        pygame.display.set_mode((240, 240))
        asset_utils._font_cache.clear()

    @classmethod
    def tearDownClass(cls):
        import pygame
        from utils import asset_utils
        asset_utils._font_cache.clear()
        pygame.quit()

    def game(self, target=70):
        import pygame
        from types import SimpleNamespace
        from ui.ui_manager import UIManager
        from ui.minigames.rpm import RPM
        with mock.patch.object(pygame.time, "get_ticks", return_value=0):
            game = RPM(UIManager("GREEN"), SimpleNamespace(rpm=target))
            game.start()
        return game

    def tap(self, game, at):
        import pygame
        with mock.patch.object(pygame.time, "get_ticks", return_value=at):
            game.handle_event(("A", None))

    def test_session_manual_finish_commits_latest_press(self):
        import pygame
        from ui.minigames.minigame_session import MinigameSession
        game = self.game()
        session = MinigameSession("RPM", game.ui_manager, game.pet)
        session.phase, session.instance = "charge", game
        for at in range(100, 1901, 300):
            self.tap(game, at)
        self.assertEqual(session.strength, 0)  # no session.update yet
        with mock.patch.object(pygame.time, "get_ticks", return_value=1900):
            session.handle_event(("B", None))
        self.assertTrue(session.finished)
        self.assertEqual(session.strength, game.get_bars())
        self.assertGreater(session.strength, 0)
        self.assertEqual(session.rpm, game.get_rpm())

    def test_training_updates_and_scores_each_pets_history(self):
        import pygame
        from training.rpm_training import RPMTraining

        class Pet:
            def __init__(self, rpm):
                self.rpm = rpm

        pets = [Pet(70), Pet(85)]
        training = RPMTraining.__new__(RPMTraining)
        training.pets, training.count_bar = pets, self.game()
        training.phase, training.frame_counter = "charge", 0
        training.prepare_attack = mock.Mock()
        for at in range(100, 5901, 300):
            self.tap(training.count_bar, at)
            with mock.patch.object(pygame.time, "get_ticks", return_value=at):
                training.update_charge_phase()
        self.assertEqual(training.phase, "charge")
        with mock.patch.object(pygame.time, "get_ticks", return_value=10000), \
                mock.patch("training.rpm_training.get_ic_pattern", return_value=[4] * 5) as lookup:
            training.update_charge_phase()
        self.assertEqual(training.phase, "wait_attack")
        training.prepare_attack.assert_called_once()
        self.assertEqual([c.args[0] for c in lookup.call_args_list],
                         [training.count_bar.get_bars(p.rpm) for p in pets])
        self.assertNotEqual(lookup.call_args_list[0], lookup.call_args_list[1])

    def test_label_cache_changes_when_bars_change_at_the_same_rpm(self):
        import pygame
        from ui.minigames.rpm import label_color
        game = self.game()
        surface = pygame.Surface((240, 240))
        for at in (100, 400):
            self.tap(game, at)
        game.draw(surface)
        old_key, old_image = game._label_cache
        self.tap(game, 700)
        game.draw(surface)
        key, img = game._label_cache
        self.assertEqual(key[0], old_key[0])
        self.assertNotEqual(key[1], old_key[1])
        self.assertIsNot(img, old_image)
        self.assertNotEqual(label_color(key[1]), label_color(old_key[1]))

    def test_the_reading_is_written_as_the_device_writes_it(self):
        """A lone 0 until the second press, two digits from then on: the
        slow charge of IC 6 (04:13) shows 0, then 00, 05, 10."""
        game = self.game()
        self.assertEqual(game.reading_text(), "0")
        self.tap(game, 100)
        self.assertEqual(game.reading_text(), "0")
        self.tap(game, 1000)
        self.assertEqual(game.reading_text(), "00")
        self.tap(game, 1720)
        self.assertEqual(game.reading_text(), "05")
        self.tap(game, 2030)
        self.assertEqual(game.reading_text(), "70")

    def test_nothing_on_screen_moves_between_presses(self):
        import pygame
        game = self.game()
        for at in range(100, 1901, 300):
            self.tap(game, at)
        before = (game.get_rpm(), game.get_bars())
        with mock.patch.object(pygame.time, "get_ticks", return_value=5500):
            game.update()
        self.assertEqual((game.get_rpm(), game.get_bars()), before)

    def test_restart_clears_the_previous_rhythm(self):
        import pygame
        game = self.game()
        for at in range(100, 1901, 300):
            self.tap(game, at)
        with mock.patch.object(pygame.time, "get_ticks", return_value=3000):
            game.start()
        self.assertEqual((game.get_bars(), game.get_rpm(), game.get_presses()), (0, 0, 0))
        self.assertEqual(game.rhythm.press_times, [])
        self.assertEqual(game.reading_text(), "0")


if __name__ == "__main__":
    unittest.main()
