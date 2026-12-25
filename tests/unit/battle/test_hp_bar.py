"""The battle's HP bar (ui.components.hp_bar; owner, 2026-11-19: "it does
animate nicely as is, still take a look if it can get some visual touches").

    the bar      a partial fill is the full bar cut at its length, its end
                 capped; the drain trail keeps to the fill's rows, the rims
                 stay the track's
    flair        with Flashy Effects on the bars fill in when a battle opens
                 and a hit knocks chips off; off, the bar is full at once and
                 nothing flies
    safety       no dot of the bar swings in brightness more than the
                 minigames allow (test_flash_safety: WCAG 2.3.1) while it
                 glints or breathes; no checkered pattern (test_no_checkers)
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
for path in (os.path.join(ROOT, "src"), os.path.join(ROOT, "tests", "unit", "training")):
    if path not in sys.path:
        sys.path.insert(0, path)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.chdir(ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((240, 240))

from core import game_globals, runtime_globals  # noqa: E402

runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
runtime_globals.UI_SCALE = 1

from ui.components.hp_bar import HPBar  # noqa: E402


class _Manager:
    ui_scale = 1
    ui_offset_x = ui_offset_y = 0

    def load_sprite_integer_scaling(self, *a, **k):
        return None

    def should_render_shadow(self, *a):
        return False


class _Clock:
    def __enter__(self):
        self.now = 0
        self._real = pygame.time.get_ticks
        pygame.time.get_ticks = lambda: self.now
        return self

    def __exit__(self, *exc):
        pygame.time.get_ticks = self._real


class _Flashy:
    def __init__(self, on):
        self.on = on

    def __enter__(self):
        self.saved = game_globals.configuration.flashy_animations
        game_globals.configuration.flashy_animations = self.on

    def __exit__(self, *exc):
        game_globals.configuration.flashy_animations = self.saved


def make_bar(left=100, right=100):
    bar = HPBar(0, 0, 229, 29)
    bar.rect = pygame.Rect(5, 0, 229, 29)
    bar.manager = _Manager()
    bar.set_mode("versus")
    bar.set_totals(left, right)
    bar.set_values(1.0, 1.0)
    return bar


def frame(bar):
    s = pygame.Surface((240, 40))
    s.fill((20, 20, 30))
    bar.draw(s)
    return s


def fill_end(bar, surface, side="right"):
    """The screen x where the right bar's lit body (row 7) ends."""
    _scale, _lw, _rw, _bh, _cs, left_x, bar_y, _cl, right_left = bar._geometry()
    y = bar.rect.y + bar_y + 7
    lit = bar.get_theme_colors(bar.right_theme)["highlight"]
    xs = [x for x in range(right_left, right_left + 100)
          if surface.get_at((bar.rect.x + x, y))[:3] == lit]
    return max(xs) - right_left if xs else 0


class TheBar(unittest.TestCase):
    def test_a_partial_fill_is_cut_and_capped(self):
        bar = make_bar()
        colors = bar.get_theme_colors("BLUE")
        for progress in (0.2, 0.5, 0.8):
            s, end = bar.build_half_bar_surface(100, 14, progress, "BLUE", "right")
            self.assertEqual(end, int(bar.BODY * progress))
            self.assertEqual(s.get_at((end - 1, 7))[:3], colors["primary"])    # the end
            self.assertEqual(s.get_at((end - 1, 3))[:3], colors["shadow"])     # edges a dot short
            self.assertEqual(s.get_at((end - 3, 3))[:3], colors["primary"])
            s, end = bar.build_half_bar_surface(100, 14, progress, "BLUE", "left")
            self.assertEqual(end, 100 - int(bar.BODY * progress))
            self.assertEqual(s.get_at((end, 7))[:3], colors["primary"])
            self.assertEqual(s.get_at((end, 11))[:3], colors["shadow"])
        s, end = bar.build_half_bar_surface(100, 14, 0.0, "BLUE", "right")
        self.assertEqual(end, 0)

    def test_top_and_bottom_mirror(self):
        """Owner, 2026-11-19: the side's colour edged the top and the tip
        but not the bottom, and the bottom rim was a row thinner (the bar
        started a row down). Every row mirrors its partner (0/13, 1/12...);
        the body's light rows (4-9) mirror in shape only."""
        bar = make_bar()
        for progress in (1.0, 0.5):
            s, _ = bar.build_half_bar_surface(100, 14, progress, "RED", "right")
            for top in range(7):
                for x in range(100):
                    a, b = s.get_at((x, top)), s.get_at((x, 13 - top))
                    if top < 4:
                        self.assertEqual(a, b, (progress, top, x))
                    else:
                        self.assertEqual(a[3], b[3], (progress, top, x))

    def test_the_track_outlines_the_fill_by_a_dot(self):
        """Every row of the full fill ends a dot inside the track; the rims
        run a dot past the edges."""
        bar = make_bar()
        s, _ = bar.build_half_bar_surface(100, 14, 1.0, "RED", "right")
        shadow = bar.get_theme_colors("RED")["shadow"]

        def lit_end(y):
            return max(x for x in range(100) if s.get_at((x, y))[3] and s.get_at((x, y))[:3] != shadow) + 1

        def track_end(y):
            return max(x for x in range(100) if s.get_at((x, y))[3]) + 1
        for y in range(2, 12):
            self.assertEqual(track_end(y) - lit_end(y), 2, y)
        for rim, edge in ((0, 2), (1, 2), (12, 10), (13, 10)):
            self.assertEqual(track_end(rim), lit_end(edge), rim)

    def test_the_halves_mirror(self):
        bar = make_bar()
        right, _ = bar.build_half_bar_surface(100, 14, 1.0, "RED", "right")
        left, _ = bar.build_half_bar_surface(100, 14, 1.0, "RED", "left")
        flipped = pygame.transform.flip(right, True, False)
        self.assertEqual(pygame.image.tobytes(left, "RGBA"), pygame.image.tobytes(flipped, "RGBA"))

    def test_the_trail_keeps_to_the_fills_rows(self):
        with _Clock() as clock, _Flashy(False):
            bar = make_bar()
            frame(bar)
            clock.now = 1000
            bar.add_damage("right", 40)
            clock.now = 1000 + 300          # past the flash, draining
            s = frame(bar)
            _scale, _lw, _rw, _bh, _cs, _l, bar_y, _cl, right_left = bar._geometry()
            shadow = bar.get_theme_colors(bar.right_theme)["shadow"]
            x = bar.rect.x + right_left + 70
            self.assertEqual(s.get_at((x, bar_y + 1))[:3], shadow)        # the rim
            self.assertNotEqual(s.get_at((x, bar_y + 7))[:3], shadow)     # the trail
            clock.now = 1000 + 900
            s = frame(bar)
            self.assertEqual(s.get_at((x, bar_y + 7))[:3], shadow)        # drained
            self.assertFalse(bar.is_animating())


class TheFlair(unittest.TestCase):
    def test_the_bars_fill_in_when_a_battle_opens(self):
        with _Clock() as clock, _Flashy(True):
            bar = make_bar()
            clock.now = 5000
            self.assertEqual(fill_end(bar, frame(bar)), 0)
            clock.now = 5000 + bar.ARRIVE_MS // 3
            middle = fill_end(bar, frame(bar))
            self.assertTrue(0 < middle < 90, middle)
            clock.now = 5000 + bar.ARRIVE_MS + 20
            self.assertGreaterEqual(fill_end(bar, frame(bar)), 90)
            self.assertFalse(bar.is_animating())

    def test_flashy_off_is_full_at_once_and_nothing_flies(self):
        with _Clock() as clock, _Flashy(False):
            bar = make_bar()
            clock.now = 5000
            self.assertGreaterEqual(fill_end(bar, frame(bar)), 90)
            bar.add_damage("left", 30)
            self.assertFalse(getattr(bar, "_chips", []))

    def test_a_hit_knocks_chips_off(self):
        with _Clock() as clock, _Flashy(True):
            bar = make_bar()
            frame(bar)
            clock.now = 2000
            bar.add_damage("left", 30)
            self.assertEqual(len(bar._chips), 5)
            clock.now = 2000 + bar.CHIP_MS + 10
            frame(bar)
            self.assertEqual(bar._chips, [])


class Safety(unittest.TestCase):
    def dots(self, bar, seconds, start):
        from test_flash_safety import RATE, luminance
        _scale, _lw, _rw, _bh, _cs, left_x, bar_y, _cl, right_left = bar._geometry()
        points = [(bar.rect.x + side + x, bar.rect.y + bar_y + y)
                  for side in (left_x, right_left) for x in range(2, 98, 2) for y in (3, 5, 7, 9)]
        out = [[] for _ in points]
        with _Clock() as clock:
            for i in range(int(seconds * RATE)):
                clock.now = start + int(i * 1000 / RATE)
                s = frame(bar)
                for k, p in enumerate(points):
                    out[k].append(luminance(s.get_at(p)))
        return out

    def test_glints_and_breaths_do_not_flash(self):
        from test_flash_safety import MOST, changes, worst_second
        with _Flashy(True):
            for left, right in ((100, 100), (20, 15)):
                bar = make_bar()
                bar.set_current_hp(left_current=left, right_current=right)
                with _Clock():
                    frame(bar)                      # the fill-in starts at 0
                for k, series in enumerate(self.dots(bar, 7.5, 1000)):
                    worst = worst_second(changes(series))
                    self.assertLessEqual(worst, MOST, (left, right, k, worst))

    def test_no_checkers(self):
        from test_no_checkers import MOST, checker_cells
        with _Clock() as clock, _Flashy(True):
            bar = make_bar()
            frame(bar)
            for ms in (1000, 3700, 4000):
                clock.now = ms
                s = pygame.Surface((240, 240))
                bar.draw(s)
                self.assertLessEqual(checker_cells(s), MOST, ms)


if __name__ == "__main__":
    unittest.main()
