"""Flash safety of the minigames' banners and impact screen (owner,
2026-11-08: "in the past the blinking impact played very fast and I had
complaints for epilepsy risk ... make sure the game animations are safe").

Every banner of every set (``src/ui/banners/<set>.py``: READY on its beats,
the results, the iC's START and CLEAR) and the impact screen are drawn at
240x240 sixty times a second over their time on screen. The screen is cut in
4 x 4 regions (each 1/16 of it: smaller elements may flash once on an event,
minigame-rework.md); in every region the brightness (relative luminance, of
the region's average colour) must not swing up and down by 10% or more more
than three times (six opposing changes) in any one second -- the WCAG 2.3.1
general flash threshold. The impact screen's own two pictures, every 1/3 s,
are 1.5 flashes a second, and pass.

The play screens drawn by the minigames themselves are held to the same
threshold where a test drives them headless: the DinoKun's Jokenpo and Study
(2026-12-18), over a whole play, their poses, lamps, shakes, tiles and the
background's walking paws; the Tamagotchi's Look This Way! (2026-12-21), its
sway, eggs, arrow, buttons and drifting print.
"""

import importlib
import os
import pkgutil
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)
os.chdir(REPO_ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))

from core import runtime_globals  # noqa: E402

runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
runtime_globals.UI_SCALE = 1

from ui.components import minigame_banners  # noqa: E402
from ui.components.minigame_banners import DEFAULT_IMPACT, MinigameBanners  # noqa: E402
from utils.sound_beats import READY_FRACTIONS  # noqa: E402

RATE = 60
GRID = 4
#: A change this big (relative luminance, 0-1) counts; the darker side must be under DARK
STEP, DARK = 0.1, 0.8
#: Opposing changes allowed in any one second (three flashes)
MOST = 6
#: Seconds each kind is on screen (READY's sound is 4 s; a result 3 s; the impact 2 s)
DURATION = {"ready": 4.0, "impact": 2.0}


def _linear(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = rgb[:3]
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def changes(series):
    """The times (indices) of the opposing changes of at least STEP in
    *series* whose darker side is under DARK."""
    out = []
    low = high = extreme = series[0]
    direction = 0
    for i, value in enumerate(series[1:], 1):
        if direction == 0:
            low, high = min(low, value), max(high, value)
            if high - low >= STEP and low < DARK:
                out.append(i)
                direction, extreme = (1 if value == high else -1), value
        elif direction > 0:                 # last went up: *extreme* the top since
            if value > extreme:
                extreme = value
            elif extreme - value >= STEP and value < DARK:
                out.append(i)
                direction, extreme = -1, value
        else:                               # last went down: *extreme* the bottom since
            if value < extreme:
                extreme = value
            elif value - extreme >= STEP and extreme < DARK:
                out.append(i)
                direction, extreme = 1, value
    return out


def worst_second(times):
    """The most changes in any one second (RATE samples)."""
    best = 0
    for k, start in enumerate(times):
        best = max(best, sum(1 for t in times[k:] if t - start < RATE))
    return best


class FakeManager:
    ui_scale = 1
    theme = "GREEN"

    def load_sprite_integer_scaling(self, *args, **kwargs):
        return pygame.Surface((240, 240))


def banner_sets():
    import ui.banners as package
    for info in pkgutil.iter_modules(package.__path__):
        module = importlib.import_module(f"ui.banners.{info.name}")
        if getattr(module, "SET", None):
            yield info.name, module.SET


def regions_over_time(banner, name):
    """[region][sample] luminance of *banner* drawn over its time."""
    clock = [0]
    real = pygame.time.get_ticks
    pygame.time.get_ticks = lambda: clock[0]
    try:
        player = MinigameBanners(FakeManager(), {})
        duration = DURATION.get(name, 3.0)
        beats = tuple(f * duration for f in READY_FRACTIONS) if name == "ready" else ()
        player._start(banner, duration, beats)
        frame = pygame.Surface((240, 240))
        series = [[] for _ in range(GRID * GRID)]
        for i in range(int(duration * RATE)):
            clock[0] = int(i * 1000 / RATE)
            frame.fill((0, 0, 0))
            player.draw(frame)
            small = pygame.transform.smoothscale(frame, (GRID, GRID))
            for y in range(GRID):
                for x in range(GRID):
                    series[y * GRID + x].append(luminance(small.get_at((x, y))))
        return series
    finally:
        pygame.time.get_ticks = real


def play_regions(cls, drive, seconds=40.0):
    """[region][sample] luminance of minigame *cls*'s play screen (its charge
    phase, READY skipped) at 240x240, sixty times a second, *drive(mode,
    ms)* playing it, until the play ends or *seconds* pass."""
    import random
    from unittest import mock
    clock = [0]
    real = pygame.time.get_ticks
    pygame.time.get_ticks = lambda: clock[0]
    patches = [mock.patch("training.training.get_training_targets", return_value=[]),
               mock.patch.object(runtime_globals, "game_sound", mock.Mock(), create=True)]
    for patch in patches:
        patch.start()
    try:
        mode = cls(FakeManager(), rng=random.Random(3))
        mode._finish_alert_phase()
        frame = pygame.Surface((240, 240))
        series = [[] for _ in range(GRID * GRID)]
        for i in range(int(seconds * RATE)):
            clock[0] = int(i * 1000 / RATE)
            drive(mode, clock[0])
            mode.update()
            if mode.phase != "charge":
                break
            frame.fill((0, 0, 0))
            mode.draw(frame)
            small = pygame.transform.smoothscale(frame, (GRID, GRID))
            for y in range(GRID):
                for x in range(GRID):
                    series[y * GRID + x].append(luminance(small.get_at((x, y))))
        return series
    finally:
        pygame.time.get_ticks = real
        for patch in patches:
            patch.stop()


class FlashSafetyTests(unittest.TestCase):
    def check(self, banner, name):
        for region, series in enumerate(regions_over_time(banner, name)):
            worst = worst_second(changes(series))
            self.assertLessEqual(worst, MOST, f"region {region}: {worst} opposing changes in one second")

    def test_every_banner_of_every_set(self):
        sets = list(banner_sets())
        self.assertTrue(sets)
        for set_name, banners in sets:
            for name, banner in banners.items():
                with self.subTest(set=set_name, banner=name):
                    self.check(banner, name)

    def test_the_impact_screen(self):
        self.check(DEFAULT_IMPACT, "impact")

    def test_the_checker_catches_a_fast_blink(self):
        class Strobe:
            def draw(self, player, surface, t):
                surface.fill((255, 255, 255) if int(t * 10) % 2 else (0, 0, 0))
        with self.assertRaises(AssertionError):
            self.check(Strobe(), "bad")

    def test_the_impact_keeps_its_pace(self):
        self.assertAlmostEqual(minigame_banners.ImpactBanner.PERIOD, 1 / 3)

    def check_play(self, series):
        self.assertGreater(len(series[0]), RATE * 5, "the play ran")
        for region, values in enumerate(series):
            worst = worst_second(changes(values))
            self.assertLessEqual(worst, MOST, f"region {region}: {worst} opposing changes in one second")

    def test_jokenpo_play(self):
        """Five rounds, a hand thrown 0.3 s into each choice, each hand in
        turn (the pet's wins and losses both shown)."""
        from training.jokenpo_rules import HANDS
        from training.jokenpo_training import JokenpoTraining

        def drive(mode, ms):
            if mode.step == "choose" and mode.elapsed() >= 300:
                mode.throw(HANDS[len(mode.match.rounds) % 3])
        self.check_play(play_regions(JokenpoTraining, drive))

    def test_look_play(self):
        """Five rounds of Look This Way!, a side said 0.3 s into each choice,
        left and right in turn (rounds right and wrong both shown)."""
        from training.look_rules import SIDES
        from training.look_training import LookTraining

        def drive(mode, ms):
            if mode.step == "choose" and mode.elapsed() >= 300:
                mode.press(SIDES[len(mode.match.rounds) % 2])
        self.check_play(play_regions(LookTraining, drive))

    def test_higher_lower_play(self):
        """Five rounds of HIGHER OR LOWER, a guess said 0.3 s into each
        choice, lower and higher in turn (rounds right and wrong both shown,
        the cards turning up)."""
        from training.higher_lower_rules import GUESSES
        from training.higher_lower_training import HigherLowerTraining

        def drive(mode, ms):
            if mode.step == "choose" and mode.elapsed() >= 300:
                mode.press(GUESSES[len(mode.match.rounds) % 2])
        self.check_play(play_regions(HigherLowerTraining, drive))

    def test_study_play(self):
        """Three pages, each answered 0.6 s in, right and wrong in turn."""
        from training.study import Study

        def drive(mode, ms):
            if mode.step == "answer" and mode.elapsed() >= 600:
                count, _spots, choices = mode.question()
                right = mode.page % 2 == 0
                mode.answer(count if right else next(c for c in choices if c != count))
        self.check_play(play_regions(Study, drive))


if __name__ == "__main__":
    unittest.main()
