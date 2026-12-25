"""The main screen's clock and battery (ui.windows.window_clock, UI rework 3.0,
2026-11-29): two plates in the band the menu leaves free at the top, the
time in the LCD hand with a blinking colon, the battery in the same dots.

    the band       nothing drawn below y 20 (1x) nor off the screen, at every
                   size the game offers
    speed          the time's pictures made once a minute, the battery's once a
                   state, the battery read every 5 s (not per frame)
    the colon      lit the first half of each second, dark the second
    the battery    the old icons' thresholds; charging widens the plate leftward
"""
import os
import sys
import time as real_time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))

import pygame

from core import runtime_globals
from ui.windows import window_clock
from ui.windows.window_clock import WindowClock

SENTINEL = (255, 0, 254)
SIZES = ((240, 240), (480, 480), (720, 720), (320, 240), (640, 480))


def setUpModule():
    pygame.init()
    pygame.display.set_mode((1, 1))


class Battery:
    def __init__(self, percent=100.0, charging=False):
        self.percent, self.charging, self.reads = percent, charging, 0

    def get_battery_info(self):
        self.reads += 1
        return self.percent, self.charging


class Clock:
    """runtime_globals at a screen size, and window_clock's time at *now*."""

    def __init__(self, size=(240, 240), now=1_700_000_000.0):
        self.size, self.now = size, now
        self.values = dict(SCREEN_WIDTH=size[0], SCREEN_HEIGHT=size[1], UI_SCALE=size[1] / 240)

    def __enter__(self):
        fake = SimpleNamespace(time=lambda: self.now, localtime=real_time.localtime)
        self.patches = [mock.patch.object(runtime_globals, k, v) for k, v in self.values.items()]
        self.patches.append(mock.patch.object(window_clock, "time", fake))
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


def drawn(size, clock):
    surface = pygame.Surface(size)
    surface.fill(SENTINEL)
    clock.draw(surface)
    return surface


class Band(unittest.TestCase):
    def test_the_plates_stay_in_the_band_the_menu_leaves(self):
        for size in SIZES:
            with self.subTest(size=size), Clock(size):
                clock = WindowClock()
                clock.battery = Battery(50.0, True)
                surface = drawn(size, clock)
                band = int(20 * runtime_globals.UI_SCALE)
                below = surface.subsurface((0, band, size[0], size[1] - band))
                below_mask = pygame.mask.from_threshold(below, SENTINEL, (1, 1, 1, 255))
                self.assertEqual(below_mask.count(), below.get_width() * below.get_height(),
                                 "nothing under the band")
                top = pygame.mask.from_threshold(surface.subsurface((0, 0, size[0], band)), SENTINEL,
                                                 (1, 1, 1, 255))
                top.invert()
                rects = top.get_bounding_rects()
                self.assertTrue(rects, "the plates are drawn")
                left = min(r.left for r in rects)
                right = max(r.right for r in rects)
                scale = int(runtime_globals.UI_SCALE)
                self.assertEqual(left, window_clock.MARGIN * scale, "the time near the left side")
                self.assertEqual(right, size[0] - window_clock.MARGIN * scale, "the battery near the right")

    def test_a_new_screen_size_lays_it_out_again(self):
        with Clock((240, 240)) as c:
            clock = WindowClock()
            clock.battery = Battery()
            drawn(c.size, clock)
            at_240 = clock.battery_pos
        with Clock((480, 480)) as c:
            drawn(c.size, clock)
            self.assertEqual(clock.scale, 2)
            self.assertEqual(clock.battery_pos[0], 480 - (240 - at_240[0]) * 2)


class Speed(unittest.TestCase):
    def test_pictures_are_made_once_a_minute_and_once_a_battery_state(self):
        with Clock() as c:
            start = (int(c.now) // 60 + 1) * 60 - 10      # 10 s before a minute turns
            c.now = float(start)
            clock = WindowClock()
            battery = clock.battery = Battery(80.0, False)
            with mock.patch.object(clock, "_build_time", wraps=clock._build_time) as times, \
                    mock.patch.object(clock, "_build_battery", wraps=clock._build_battery) as batteries:
                surface = pygame.Surface(c.size)
                for frame in range(30 * 70):                 # 70 s at 30 frames a second
                    c.now = start + frame / 30
                    clock.draw(surface)
            self.assertEqual(times.call_count, 2, "the first frame, then the minute's turn")
            self.assertEqual(batteries.call_count, 1, "the battery's state never changed")
            self.assertLessEqual(battery.reads, 70 // 5 + 1)

    def test_a_new_battery_state_remakes_only_the_battery(self):
        with Clock() as c:
            clock = WindowClock()
            battery = clock.battery = Battery(80.0, False)
            drawn(c.size, clock)
            full = clock._battery_picture
            pictures = clock._time_pictures
            battery.percent = 20.0
            c.now += 2
            drawn(c.size, clock)
            self.assertIs(clock._battery_picture, full, "read every 5 s, not every frame")
            c.now += 5
            drawn(c.size, clock)
            self.assertEqual(clock.current_icon_key, "battery_low")
            self.assertIsNot(clock._battery_picture, full)
            self.assertIs(clock._time_pictures, pictures)


class Colon(unittest.TestCase):
    def test_the_colon_is_lit_the_first_half_of_each_second(self):
        with Clock() as c:
            clock = WindowClock()
            clock.battery = Battery()
            second = float(int(c.now))
            c.now = second + 0.2
            lit = drawn(c.size, clock)
            c.now = second + 0.7
            dark = drawn(c.size, clock)
            scale = clock.scale
            x = clock.time_pos[0] + clock._colon_x * scale
            colon = pygame.Rect(x, window_clock.TEXT_Y * scale, window_clock.DOT * scale, 14 * scale)
            lit_pixels = {lit.get_at(p)[:3] for p in _points(colon)}
            dark_pixels = {dark.get_at(p)[:3] for p in _points(colon)}
            self.assertIn(clock.palette["title"], lit_pixels)
            self.assertNotIn(clock.palette["title"], dark_pixels)
            hours = pygame.Rect(clock.time_pos[0], 0, clock._colon_x * scale, 20 * scale)
            self.assertEqual(pygame.image.tostring(lit.subsurface(hours), "RGB"),
                             pygame.image.tostring(dark.subsurface(hours), "RGB"), "only the colon changes")


def _points(rect):
    return [(x, y) for x in range(rect.left, rect.right) for y in range(rect.top, rect.bottom)]


class BatteryStates(unittest.TestCase):
    def test_the_old_thresholds(self):
        key = WindowClock.select_icon_key
        self.assertEqual(key(3, True), "battery_charging")
        self.assertEqual(key(5.0, False), "battery_empty")
        self.assertEqual(key(33.3, False), "battery_low")
        self.assertEqual(key(66.7, False), "battery_half")
        self.assertEqual(key(66.8, False), "battery_full")

    def test_charging_widens_the_plate_to_the_left(self):
        with Clock() as c:
            clock = WindowClock()
            battery = clock.battery = Battery(90.0, False)
            drawn(c.size, clock)
            plain = clock.battery_pos[0]
            battery.charging = True
            c.now += 6
            drawn(c.size, clock)
            self.assertLess(clock.battery_pos[0], plain)
            self.assertEqual(clock.battery_pos[0] + clock._battery_picture.get_width(),
                             c.size[0] - window_clock.MARGIN)

    def test_a_reader_that_fails_keeps_the_last_state(self):
        with Clock() as c:
            clock = WindowClock()
            reader = mock.Mock(side_effect=OSError("i2c"))
            clock.battery = SimpleNamespace(get_battery_info=reader)
            drawn(c.size, clock)
            self.assertIsNone(clock.current_icon_key, "nothing read yet: no battery shown")
            reader.side_effect = None
            reader.return_value = (90.0, False)
            c.now += 6
            drawn(c.size, clock)
            self.assertEqual(clock.current_icon_key, "battery_full")
            reader.side_effect = OSError("i2c")
            c.now += 6
            drawn(c.size, clock)
            self.assertEqual(clock.current_icon_key, "battery_full")

    def test_no_battery_to_read_draws_no_battery(self):
        """Owner, 2026-12-01: a desktop PC or a Pi with no gauge shows the
        time alone."""
        with Clock() as c:
            clock = WindowClock()
            battery = clock.battery = Battery()
            battery.get_battery_info = lambda: None
            surface = drawn(c.size, clock)
            self.assertIsNone(clock.current_icon_key)
            right_half = surface.subsurface((c.size[0] // 2, 0, c.size[0] // 2, window_clock.HEIGHT))
            mask = pygame.mask.from_threshold(right_half, SENTINEL, (1, 1, 1, 255))
            self.assertEqual(mask.count(), right_half.get_width() * right_half.get_height(),
                             "nothing drawn on the right")
            # a battery that appears (a gauge read at last) is shown
            battery.get_battery_info = lambda: (50.0, False)
            c.now += 6
            drawn(c.size, clock)
            self.assertEqual(clock.current_icon_key, "battery_half")


if __name__ == "__main__":
    unittest.main()
