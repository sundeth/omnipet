"""The phone's window follows the surface Android gave the game.

SDL opens a fullscreen window at the device's size; with a status bar or a
camera cutout the surface is smaller, and the game was drawn larger than the
screen until something resized it (owner's phone and BlueStacks, 2026-12-25:
window 1280x720 on a 1280x696 surface). The canvas is also the display itself,
enlarged by the GPU: enlarging it in software took most of a frame.

A stand-in SDLActivity plays the phone; SDL's window is its record of the size.
"""
import os
import sys
import types
import unittest
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "support"))
from paths import use_src  # noqa: E402

use_src()
import pygame  # noqa: E402
from core import game_globals, runtime_globals  # noqa: E402
from models.game_configuration import GameConfiguration  # noqa: E402
from utils import android_display, display_utils  # noqa: E402


class Phone:
    """SDLActivity: a surface that can change, and SDL's idea of it."""

    def __init__(self, surface, window):
        self.surface = surface
        self.window = window
        self.told = []
        self.mSurface = types.SimpleNamespace(getWidth=lambda: self.surface[0],
                                              getHeight=lambda: self.surface[1])

    def nativeSetScreenResolution(self, sw, sh, dw, dh, rate):
        self._next = (sw, sh)
        self.told.append((sw, sh, dw, dh))

    def onNativeResize(self):
        self.window = self._next


class AndroidDisplay(unittest.TestCase):

    def setUp(self):
        pygame.init()
        self.modes = []
        self.canvas = pygame.display.set_mode((320, 240))
        self.saved = (runtime_globals.IS_ANDROID, game_globals.configuration,
                      runtime_globals.render_surface, android_display.gpu_scaled)

    def tearDown(self):
        (runtime_globals.IS_ANDROID, game_globals.configuration,
         runtime_globals.render_surface, android_display.gpu_scaled) = self.saved

    def on(self, phone, scaled=True):
        """android_display on *phone*; the dummy driver has no renderer, so
        SCALED is recorded and opened plain."""
        real = pygame.display.set_mode

        def set_mode(size=(0, 0), flags=0, *a, **k):
            self.modes.append((tuple(size), bool(flags & pygame.SCALED)))
            if flags & pygame.SCALED and not scaled:
                raise pygame.error("failed to create renderer")
            return real(size if size != (0, 0) else phone.window)
        for p in (patch.object(android_display, "_sdl_activity", lambda: phone),
                  patch.object(android_display, "window_size", lambda: phone.window),
                  patch.object(pygame.display, "set_mode", set_mode),
                  patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)

    def test_a_window_larger_than_the_surface_is_corrected(self):
        phone = Phone((1280, 696), (1280, 720))
        self.on(phone)
        self.assertEqual(android_display.open_window(), (1280, 696))
        self.assertEqual(phone.window, (1280, 696))
        # Its device size too: SDL sizes the next fullscreen window from it
        self.assertEqual(phone.told, [(1280, 696, 1280, 696)])

    def test_a_window_that_matches_is_left_alone(self):
        phone = Phone((2400, 1080), (2400, 1080))
        self.on(phone)
        self.assertEqual(android_display.open_window(), (2400, 1080))
        self.assertFalse(android_display.match_window())
        self.assertEqual(phone.told, [])

    def test_a_later_change_is_followed(self):
        phone = Phone((1280, 720), (1280, 720))
        self.on(phone)
        android_display.open_window()
        phone.surface = (1280, 696)
        self.assertTrue(android_display.match_window())
        self.assertEqual(phone.window, (1280, 696))

    def test_the_turn_to_landscape_is_waited_for(self):
        phone = Phone((1080, 2400), (1080, 2400))
        self.on(phone)
        waits = []

        def wait(ms):
            waits.append(ms)
            if len(waits) == 8:
                phone.surface = (2400, 1080)
            return pygame.time.delay(ms)
        with patch.object(pygame.time, "wait", wait):
            self.assertEqual(android_display.open_window(), (2400, 1080))

    def test_the_display_is_the_canvas(self):
        phone = Phone((2400, 1080), (2400, 1080))
        self.on(phone)
        self.assertEqual(android_display.canvas_size(android_display.open_window()), (1200, 540))
        self.assertTrue(android_display.open_canvas((1200, 540)))
        self.assertEqual(self.modes[-1], ((1200, 540), True))
        self.assertEqual(pygame.display.get_surface().get_size(), (1200, 540))

    def test_reopening_the_window_is_not_a_pause(self):
        """SDL's own "hidden" left the game paused and black at start; a real
        trip to the background is still delivered."""
        phone = Phone((2400, 1080), (2400, 1080))
        self.on(phone)
        opened = pygame.display.set_mode

        def set_mode(*a, **k):
            pygame.event.post(pygame.event.Event(pygame.WINDOWHIDDEN))
            pygame.event.post(pygame.event.Event(pygame.APP_DIDENTERBACKGROUND))
            return opened(*a, **k)
        pygame.event.clear()
        with patch.object(pygame.display, "set_mode", set_mode):
            android_display.open_canvas((1200, 540))
        kinds = [e.type for e in pygame.event.get()]
        self.assertNotIn(pygame.WINDOWHIDDEN, kinds)
        self.assertIn(pygame.APP_DIDENTERBACKGROUND, kinds)

    def test_without_gpu_scaling_the_window_is_the_devices(self):
        phone = Phone((2400, 1080), (2400, 1080))
        self.on(phone, scaled=False)
        self.assertFalse(android_display.open_canvas((1200, 540)))
        canvas = pygame.Surface((1200, 540))
        canvas.fill((10, 200, 30))
        android_display.present(canvas)
        self.assertEqual(pygame.display.get_surface().get_at((2399, 1079))[:3], (10, 200, 30))

    def test_render_res_changes_the_display_with_the_canvas(self):
        phone = Phone((2400, 1080), (2400, 1080))
        self.on(phone)
        runtime_globals.IS_ANDROID = True
        cfg = game_globals.configuration = GameConfiguration()
        cfg.fullscreen = True
        cfg.window_width, cfg.window_height = 2400, 1080
        cfg.screen_width, cfg.screen_height = 1200, 540
        cfg.base_resolution_width, cfg.base_resolution_height = 1200, 540
        android_display.open_canvas((1200, 540))
        runtime_globals.render_surface = pygame.display.get_surface()
        with patch.object(game_globals, "save"):
            for multiplier, size in ((2, (2400, 1080)), (4, (2400, 1080)), (1, (1200, 540))):
                display_utils.apply_render_multiplier(multiplier)
                self.assertEqual(self.modes[-1], (size, True))
                self.assertIs(runtime_globals.render_surface, pygame.display.get_surface())
                self.assertEqual(runtime_globals.render_surface.get_size(), size)


if __name__ == "__main__":
    unittest.main()
