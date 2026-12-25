"""Classic Shuffle: the Digital Monster Color's trainings, one at random
(owner, 2026-11-11: "only a max score is a win, otherwise its a loss"; "we
want to give the player one at random when he picks it").

The rules of each play (ui.minigames.dmc_power, ui.minigames.dmc_shadow), on
a clock of the test's own: what the max is, the times read off the owner's
recordings, the pick, the result (the max is grade 3, anything else grade 0)
and the flash rule's numbers (nothing alternates faster than 0.2 s a state;
READY's signal is as calm as the banners test_flash_safety holds the sets to).
"""

import os
import random
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)
os.chdir(REPO_ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))

from core import game_globals, runtime_globals  # noqa: E402

runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
runtime_globals.UI_SCALE = 1

from training import classic_shuffle  # noqa: E402
from training.classic_shuffle import ClassicShuffleTraining, TRAININGS, VERSIONS  # noqa: E402
from ui.banners import dmc as dmc_banners  # noqa: E402
from ui.minigames import dmc_kit, dmc_power, dmc_shadow  # noqa: E402
from ui.minigames import dummy_charge  # noqa: E402
from ui.minigames.dmc_power import PowerMash, PowerPercent, PowerSweep, TICKS  # noqa: E402
from ui.minigames.dmc_shadow import HIGH, LOW, ShadowAim  # noqa: E402

A = ("A", None)


class FakeManager:
    ui_scale = 1
    theme = "GREEN"

    def load_sprite_integer_scaling(self, *args, **kwargs):
        return pygame.Surface((24, 24))

    def get_theme_colors(self):
        return {}


class Clocked(unittest.TestCase):
    """A clock of the test's own, a silent sound, Flashy Effects on."""

    def setUp(self):
        self.clock = [1000]
        patch = mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: self.clock[0])
        patch.start()
        self.addCleanup(patch.stop)
        self.sound = SimpleNamespace(play=mock.Mock(), stop=mock.Mock(), is_playing=lambda *_: False,
                                     get_duration=lambda *_: 0)
        patch = mock.patch.object(runtime_globals, "game_sound", self.sound)
        patch.start()
        self.addCleanup(patch.stop)
        config = game_globals.configuration
        saved = config.flashy_animations
        self.addCleanup(lambda: setattr(config, "flashy_animations", saved))
        config.flashy_animations = True
        saved_mode = runtime_globals.INPUT_MODE
        self.addCleanup(lambda: setattr(runtime_globals, "INPUT_MODE", saved_mode))

    def at(self, play, ms):
        """*play* updated *ms* after it started."""
        self.clock[0] = play.started + ms
        play.update()


# ====================================================================== the plays
class PowerSweepTests(Clocked):
    def sweep(self, **kwargs):
        play = PowerSweep(**kwargs)
        play.start()
        return play

    def test_the_bar_has_the_devices_fourteen_ticks(self):
        self.assertEqual(TICKS, 14)
        self.assertEqual(dmc_kit.TICKS, 14)
        # Fourteen across the device's 32 dots (96 px at 240), as the Dummy bar's fourteen segments
        self.assertEqual(TICKS * (dmc_power.TICK_W + dmc_power.TICK_GAP) - dmc_power.TICK_GAP, 96)
        self.assertEqual(dummy_charge.SEGMENTS, TICKS)

    def test_it_fills_a_tick_a_step_and_starts_again_from_empty(self):
        play = self.sweep(step_ms=50, top_steps=1)
        self.assertEqual([play.level_at(k * 50) for k in range(17)],
                         [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 0, 1])

    def test_ver2_is_fast_and_its_top_is_held_three_steps(self):
        play = TRAININGS[2]["play"]()
        self.assertIsInstance(play, PowerSweep)
        self.assertEqual((play.step_ms, play.top_steps), (50, 3))
        # The recording: empty to full in about 0.7 s
        self.assertEqual(play.level_at(13 * 50), 13)
        self.assertEqual([play.level_at(ms) for ms in (700, 750, 800)], [14, 14, 14])
        self.assertEqual(play.level_at(850), 0)

    def test_ver5_is_the_same_play_slower(self):
        play = TRAININGS[5]["play"]()
        self.assertIsInstance(play, PowerSweep)
        self.assertEqual((play.step_ms, play.top_steps), (140, 1))
        # The recording: full 1.95 s after it starts
        self.assertEqual(play.level_at(1950), 13)
        self.assertEqual(play.level_at(1960), 14)
        self.assertEqual(play.level_at(2100), 0)

    def test_only_a_full_bar_is_the_max(self):
        for stop_ms, ticks, won in ((0, 0, False), (300, 6, False), (650, 13, False), (700, 14, True),
                                    (840, 14, True), (850, 0, False), (850 + 700, 14, True)):
            with self.subTest(stop_ms=stop_ms):
                play = self.sweep(step_ms=50, top_steps=3)
                self.at(play, stop_ms)
                self.assertFalse(play.done)
                self.assertFalse(play.won)
                self.assertTrue(play.handle_event(A))
                self.assertTrue(play.done)
                self.assertEqual(play.strength, ticks)
                self.assertEqual(play.won, won)

    def test_a_stopped_bar_stays_where_it_stopped(self):
        play = self.sweep(step_ms=50, top_steps=3)
        self.at(play, 300)
        play.handle_event(A)
        self.at(play, 720)
        self.assertEqual(play.strength, 6)
        self.assertFalse(play.handle_event(A), "a second press does nothing")
        self.assertFalse(play.won)

    def test_a_click_or_a_tap_is_a_and_nothing_else_plays(self):
        play = self.sweep()
        self.assertFalse(play.handle_event(("UP", None)))
        self.assertFalse(play.handle_event(("B", None)))
        self.assertFalse(play.done)
        self.assertTrue(play.handle_event(("LCLICK", {"pos": (10, 10)})))
        self.assertTrue(play.done)

    def test_it_stops_itself(self):
        play = self.sweep(step_ms=50, top_steps=3)
        self.at(play, dmc_power.AUTO_STOP_MS - 1)
        self.assertFalse(play.done)
        self.assertEqual(play.level_at(dmc_power.AUTO_STOP_MS), TICKS, "full at that moment, as it happens")
        self.at(play, dmc_power.AUTO_STOP_MS)
        self.assertTrue(play.done)
        self.assertEqual(play.done_at, self.clock[0])
        # Left alone it goes out: never the max by doing nothing
        self.assertEqual(play.strength, 0)
        self.assertFalse(play.won)


class PowerMashTests(Clocked):
    def mash(self):
        play = PowerMash()
        play.start()
        return play

    def test_the_count_runs_from_five_to_nought_a_second_a_number(self):
        play = self.mash()
        self.assertEqual((play.COUNT_FROM, play.COUNT_MS), (5, 1000))
        self.assertEqual([play.count_at(ms) for ms in (0, 999, 1000, 2500, 3999, 4000, 4999, 5000, 9000)],
                         [5, 5, 4, 3, 2, 1, 1, 0, 0])
        self.at(play, 4999)
        self.assertFalse(play.done)
        self.at(play, 5000)
        self.assertTrue(play.done)
        self.assertEqual(play.count, 0)

    def test_a_press_is_a_tick_and_fourteen_are_the_max(self):
        play = self.mash()
        for n in range(1, TICKS + 1):
            self.assertTrue(play.handle_event(A))
            self.assertEqual(play.strength, n)
        play.handle_event(A)
        self.assertEqual(play.strength, TICKS, "the bar is full at fourteen")
        self.assertFalse(play.won, "not before the count ends")
        self.at(play, 5000)
        self.assertTrue(play.won)

    def test_thirteen_presses_are_not_the_max(self):
        play = self.mash()
        for _ in range(TICKS - 1):
            play.handle_event(A)
        self.at(play, 5000)
        self.assertTrue(play.done)
        self.assertFalse(play.won)

    def test_presses_after_the_count_do_not_count(self):
        play = self.mash()
        for _ in range(TICKS - 1):
            play.handle_event(A)
        self.at(play, 5000)
        self.assertFalse(play.handle_event(A))
        self.assertEqual(play.strength, TICKS - 1)

    def test_its_word_is_pow_with_the_count_beside_it(self):
        play = self.mash()
        self.assertIs(play.WORD, dmc_kit.POW)
        self.at(play, 2100)
        rows = play.word_rows()
        self.assertIs(rows[0][0], dmc_kit.POW)
        self.assertEqual(rows[1][0], dmc_kit.DIGITS["3"])


class PowerPercentTests(Clocked):
    def percent(self):
        play = PowerPercent()
        play.start()
        return play

    def test_it_climbs_in_tens_to_a_hundred_and_starts_again(self):
        play = self.percent()
        self.assertEqual(play.STEP_MS, 225)
        self.assertEqual([play.percent_at(k * 225) for k in range(13)],
                         [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 0, 10])

    def test_only_a_hundred_is_the_max(self):
        for step, shown, won in ((0, 0, False), (5, 50, False), (9, 90, False), (10, 100, True), (11, 0, False),
                                 (21, 100, True)):
            with self.subTest(step=step):
                play = self.percent()
                self.at(play, step * 225 + 100)
                self.assertTrue(play.handle_event(A))
                self.assertEqual(play.percent, shown)
                self.assertEqual(play.won, won)

    def test_it_stops_itself(self):
        play = self.percent()
        self.at(play, dmc_power.AUTO_STOP_MS)
        self.assertTrue(play.done)
        self.assertEqual(play.percent, 0)
        self.assertFalse(play.won)


class ShadowAimTests(Clocked):
    def aim(self):
        play = ShadowAim()
        play.start()
        return play

    def test_it_points_high_until_told_and_a_throws(self):
        play = self.aim()
        self.assertEqual(play.aim, HIGH)
        self.assertFalse(play.handle_event(("DOWN", None)), "pointing is not throwing")
        self.assertEqual(play.aim, LOW)
        self.assertFalse(play.done)
        play.handle_event(("UP", None))
        self.assertEqual(play.aim, HIGH)
        play.handle_event(("DOWN", None))
        self.assertTrue(play.handle_event(A))
        self.assertTrue(play.done)
        self.assertEqual(play.aim, LOW)
        self.assertFalse(play.handle_event(("UP", None)))
        self.assertEqual(play.aim, LOW, "thrown: it no longer moves")

    def test_a_click_or_a_tap_throws_at_its_half_of_the_screen(self):
        for y, aim in ((40, HIGH), (119, HIGH), (120, LOW), (200, LOW)):
            with self.subTest(y=y):
                play = self.aim()
                self.assertTrue(play.handle_event(("LCLICK", {"pos": (120, y)})))
                self.assertEqual(play.aim, aim)
                self.assertTrue(play.done)

    def test_it_throws_by_itself_where_it_points(self):
        play = self.aim()
        play.handle_event(("DOWN", None))
        self.at(play, dmc_shadow.AUTO_STOP_MS - 1)
        self.assertFalse(play.done)
        self.at(play, dmc_shadow.AUTO_STOP_MS)
        self.assertTrue(play.done)
        self.assertEqual(play.aim, LOW)
        self.assertTrue(play.timed_out)

    def test_a_play_nobody_played_is_stopped_by_the_guard(self):
        thrown = self.aim()
        thrown.handle_event(A)
        self.assertFalse(thrown.timed_out)


# ====================================================================== the training
class TrainingTests(Clocked):
    def setUp(self):
        super().setUp()
        self.pets = [SimpleNamespace(module="DMC", atk_main=1, atk_alt=0, atk_alt_2=0, stage=3, level=1,
                                     award_trophies=mock.Mock())]
        for target, value in (("training.training.get_training_targets", lambda: list(self.pets)),
                              ("training.training.module_attack_sprites", lambda m: {}),
                              ("training.training.module_crit_attack_sprites", lambda m: {})):
            patch = mock.patch(target, value)
            patch.start()
            self.addCleanup(patch.stop)
        saved = ClassicShuffleTraining.VERSION
        self.addCleanup(lambda: setattr(ClassicShuffleTraining, "VERSION", saved))
        ClassicShuffleTraining.VERSION = None
        self.shot = pygame.Surface((24, 24), pygame.SRCALPHA)
        self.shot.fill((255, 0, 0))

    def training(self, version=None):
        training = ClassicShuffleTraining(FakeManager(), version)
        training.get_attack_sprite = lambda pet, attack_id: self.shot
        return training

    def test_five_versions_and_four_plays(self):
        self.assertEqual(VERSIONS, (1, 2, 3, 4, 5))
        plays = {version: type(TRAININGS[version]["play"]()) for version in VERSIONS}
        self.assertEqual(plays, {1: ShadowAim, 2: PowerSweep, 3: PowerMash, 4: PowerPercent, 5: PowerSweep})
        self.assertEqual(len(set(plays.values())), 4)
        # What each attack is thrown at; Ver.1 has no target
        self.assertEqual({v: TRAININGS[v]["target"] for v in VERSIONS},
                         {1: None, 2: ("bag", "bag_broken"), 3: ("wall", "wall_rubble"),
                          4: ("rock", "rock_rubble"), 5: ("tree", "tree_stump")})

    def test_the_art_is_there(self):
        for name in ("orb", "bag", "bag_broken", "wall", "wall_rubble", "rock", "rock_rubble", "tree", "tree_stump"):
            path = os.path.join(REPO_ROOT, "assets", "minigames", "dmc", name + ".png")
            self.assertTrue(os.path.exists(path), name)
            size = pygame.image.load(path).get_size()
            # Three pixels a dot: a target is the device's 8 x 16 dots, the guard 8 x 8
            self.assertEqual(size, (24, 24) if name == "orb" else (24, 48), name)

    def test_one_is_picked_at_random_with_the_games_random_numbers(self):
        random.seed(7)
        picked = [self.training().version for _ in range(60)]
        self.assertEqual(set(picked), set(VERSIONS), "every training comes up")
        random.seed(7)
        self.assertEqual([self.training().version for _ in range(60)], picked, "the game's own random numbers")

    def test_the_pick_can_be_set(self):
        for version in VERSIONS:
            self.assertEqual(self.training(version).version, version)
            ClassicShuffleTraining.VERSION = version
            training = self.training()
            self.assertEqual(training.version, version)
            self.assertIsInstance(training.play, type(TRAININGS[version]["play"]()))
            ClassicShuffleTraining.VERSION = None

    def test_ready_is_told_which_training(self):
        self.assertEqual(ClassicShuffleTraining.BANNERS, "dmc")
        self.assertEqual(set(dmc_banners.SET), {"ready", "bad", "excellent"})
        for version in VERSIONS:
            training = self.training(version)
            self.assertEqual(training.animated_sprite.dmc_version, version)
            self.assertIn(version, dmc_banners.TARGETS)

    def test_the_max_is_excellent_and_anything_else_bad(self):
        """Grade 3 with a trophy for the max, grade 0 for anything else."""
        for version in (2, 3, 4, 5):
            for strength, won in ((14 if version != 4 else 10, True), (13 if version != 4 else 9, False),
                                  (0, False)):
                with self.subTest(version=version, strength=strength):
                    training = self.training(version)
                    training.play.start()
                    training.play.strength = strength
                    training.play.finish()
                    self.assertEqual(training.won, won)
                    self.assertEqual(training.check_victory(), won)
                    self.assertEqual(training.get_attack_count(), 3 if won else 0)
                    self.pets[0].award_trophies.reset_mock()
                    training.check_and_award_trophies()
                    self.assertEqual(self.pets[0].award_trophies.call_count, 1 if won else 0)

    def test_ver1_gets_through_where_the_guard_is_not(self):
        for aim, guard, won in ((HIGH, LOW, True), (LOW, HIGH, True), (HIGH, HIGH, False), (LOW, LOW, False)):
            with self.subTest(aim=aim, guard=guard):
                training = self.training(1)
                self.assertFalse(training.won, "nothing thrown yet")
                training.play.start()
                training.guard = guard
                training.play.throw(aim)
                training.prepare_attacks()
                self.assertEqual(training.won, won)
                self.assertEqual(training.get_attack_count(), 3 if won else 0)
                # The attack flies on the half of the lane the player chose
                sprite, (_x, y) = training.attack_positions[0]
                middle = y + sprite.get_height() // 2
                self.assertEqual(middle < training.lane_y(0), aim == HIGH)

    def test_ver1_left_alone_is_never_the_max(self):
        for guard in (HIGH, LOW, None):
            training = self.training(1)
            training.guard = guard
            training.play.start()
            self.clock[0] += dmc_shadow.AUTO_STOP_MS
            training.play.update()
            training.prepare_attacks()
            self.assertEqual(training.guard, training.play.aim)
            self.assertFalse(training.won)

    def test_ver1s_guard_is_the_games_random_numbers(self):
        random.seed(3)
        guards = []
        for _ in range(40):
            training = self.training(1)
            training.play.start()
            training.play.throw(HIGH)
            training.prepare_attacks()
            guards.append(training.guard)
        self.assertEqual(set(guards), {HIGH, LOW})

    def test_a_play_short_of_the_max_throws_an_attack_that_falls_short(self):
        for version in (2, 3, 4, 5):
            with self.subTest(version=version):
                training = self.training(version)
                training.play.start()
                training.play.finish()
                training.prepare_attacks()
                self.assertTrue(training.volley_fizzles)
                self.assertEqual(len(training.attack_positions), 1)
                training.play.strength = 14 if version != 4 else 10
                training.prepare_attacks()
                self.assertFalse(training.volley_fizzles)
                # The max: a critical (Training's rule for a volley's top grade)
                self.assertEqual(training.shot_power(training.attack_positions[0][0]), 3)

    def test_the_stopped_play_holds_before_the_attack(self):
        self.assertEqual(ClassicShuffleTraining.HOLD_MS, 600)
        training = self.training(4)
        training.phase = "charge"
        training.update_charge_phase()
        self.clock[0] += 10 * 225 + 50
        training.handle_event(A)
        self.assertTrue(training.play.won)
        self.clock[0] += 599
        training.update_charge_phase()
        self.assertEqual(training.phase, "charge")
        self.clock[0] += 1
        training.update_charge_phase()
        self.assertEqual(training.phase, "wait_attack")


# ====================================================================== the flash rule
class FlashRuleTests(Clocked):
    def test_nothing_in_the_plays_alternates_faster_than_a_fifth_of_a_second(self):
        step = dummy_charge.STEP_MS
        # A lit tick's one flash: at most 0.1 s, and smaller than 60 x 60
        self.assertLessEqual(dmc_power.POP_STEPS * step, 100)
        self.assertLess(dmc_power.TICK_W * dmc_power.TICK_H, 60 * 60)
        self.assertLessEqual(dmc_shadow.POP_STEPS * step, 100)
        self.assertLess(dmc_shadow.CHEVRON_W * dmc_shadow.CHEVRON_H, 60 * 60)
        # The prompt's blink and MAX's pulse: eight steps a state
        self.assertGreaterEqual(8 * step, 200)
        # A whole bar comes and goes once a sweep: 0.85 s on Ver.2, the fastest
        fast = TRAININGS[2]["play"]()
        self.assertGreaterEqual((TICKS + fast.top_steps) * fast.step_ms, 2 * 200)
        # The percent holds each number 0.225 s
        self.assertGreaterEqual(PowerPercent.STEP_MS, 200)
        # Ver.1's guard stands half a second on a stopped attack; a hit target rocks, it does not blink
        self.assertGreaterEqual(ClassicShuffleTraining.BLOCK_STEPS * 33, 200)

    def test_the_percent_never_flashes_white(self):
        """The number is wider than 60 px: its stop lights nothing."""
        play = PowerPercent()
        play.start()
        self.clock[0] = play.started + 10 * 225 + 10
        play.handle_event(A)
        self.assertTrue(play.won)
        play._sparks = []                               # the max's few sparks apart
        canvas = play.picture()
        ox, oy = play._well_origin()
        well = pygame.Rect(ox, oy, dmc_power.WELL_W, 7 * dmc_kit.DOT + 2)
        colors = {tuple(canvas.get_at((x, y)))[:3] for x in range(well.left, well.right)
                  for y in range(well.top, well.bottom)}
        self.assertNotIn((255, 255, 255), colors)
        self.assertIn(dummy_charge.MAX, colors, "100% in the MAX red")

    def test_flashy_off_shows_no_press_effects(self):
        game_globals.configuration.flashy_animations = False
        play = PowerMash()
        play.start()
        for _ in range(TICKS):
            play.handle_event(A)
        self.assertEqual((play._pop, play._kick, play._press, play._sparks), (0, 0, 0, []))
        sweep = PowerSweep(step_ms=50, top_steps=3)
        sweep.start()
        self.clock[0] = sweep.started + 720
        sweep.handle_event(A)
        self.assertTrue(sweep.won)
        self.assertEqual((sweep._pop, sweep._kick, sweep._press, sweep._sparks), (0, 0, 0, []))
        aim = ShadowAim()
        aim.start()
        aim.handle_event(A)
        self.assertEqual((aim._pop, aim._kick, aim._press), (0, 0, 0))

    def test_readys_signal_is_as_calm_as_the_banners(self):
        """READY with each training's signal over the four beeps: at most
        six opposing changes of brightness in any second, per region (what
        test_flash_safety holds every set to; it plays the set with no
        training picked)."""
        import test_flash_safety as flash
        from ui.components.minigame_banners import MinigameBanners
        from utils.sound_beats import ready_beats
        banner = dmc_banners.SET["ready"]
        duration = 4.0
        for version in VERSIONS:
            with self.subTest(version=version):
                player = MinigameBanners(FakeManager(), {})
                player.dmc_version = version
                player._start(banner, duration, ready_beats(duration))
                self.assertEqual(len(player.beats), 4, "READY's four beeps")
                frame = pygame.Surface((240, 240))
                series = [[] for _ in range(flash.GRID * flash.GRID)]
                for i in range(int(duration * flash.RATE)):
                    self.clock[0] = player.start_time + int(i * 1000 / flash.RATE)
                    frame.fill((0, 0, 0))
                    player.draw(frame)
                    small = pygame.transform.smoothscale(frame, (flash.GRID, flash.GRID))
                    for y in range(flash.GRID):
                        for x in range(flash.GRID):
                            series[y * flash.GRID + x].append(flash.luminance(small.get_at((x, y))))
                for region, values in enumerate(series):
                    worst = flash.worst_second(flash.changes(values))
                    self.assertLessEqual(worst, flash.MOST, f"region {region}")

    def test_readys_small_screen_takes_a_step_a_beep_and_ends_on_the_max(self):
        self.assertEqual(dmc_banners.BAR_STEPS[-1], TICKS)
        self.assertEqual(dmc_banners.PERCENT_STEPS[-1], 100)
        self.assertEqual(len(dmc_banners.BAR_STEPS), 5)        # before the first beep, then the four
        for version in VERSIONS:
            screens = [dmc_banners.screen_rows(version, step) for step in range(5)]
            for before, after in zip(screens, screens[1:]):
                self.assertNotEqual(before, after, f"Ver.{version}: every beep changes it")
            for rows, x, y in screens[-1]:
                self.assertLessEqual(x + dmc_kit.rows_width(rows), 32)
                self.assertLessEqual(y + len(rows), 16)


if __name__ == "__main__":
    unittest.main()
