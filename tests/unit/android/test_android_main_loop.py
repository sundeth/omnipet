"""The Android main loop plays through an error, as the desktop loop does.

main_android.py ran the game without main.py's per-frame guard: any exception
in a frame (input, update, draw) or in the resume path ended on the red crash
screen at once, so a bug the desktop build logged and played through closed
the phone game (login reports, 2026-10-31). Now:

  one error     a frame that raises is logged and the next frame runs.
  stuck         an error in every frame for FRAME_ERRORS_BEFORE_CRASH_SCREEN
                frames (a state the game cannot leave) still ends on the
                crash screen, with that error's traceback.
  resume        android_progress.enter_foreground raising (its offline
                recovery re-raises) leaves the app running and unpaused.

main() runs on SDL's dummy driver with a stand-in game: main_android imports
VirtualPetGame from vpet, so a fake vpet module takes its place, and the
android_progress lifecycle calls are replaced so nothing is saved.
"""
import os
import sys
import types
import unittest
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "support"))
from paths import ROOT, temp_dir, use_src  # noqa: E402

use_src()
import pygame  # noqa: E402
import main_android  # noqa: E402
from core import game_globals  # noqa: E402
from services import android_progress  # noqa: E402


class FakeGame:
    """Calls *on_update(game)* every frame; counts frames."""

    def __init__(self, on_update):
        self.scene = types.SimpleNamespace()
        self.updates = 0
        self.on_update = on_update

    def save(self):
        return True

    def handle_event(self, event):
        pass

    def update(self):
        self.updates += 1
        self.on_update(self)

    def draw(self, surface, clock=None):
        pass


def quit_at(frame):
    """QUIT posted in *frame*'s update; the next frame reads it (and still
    runs), so the game sees frame + 1 updates."""
    def post(game):
        if game.updates == frame:
            pygame.event.post(pygame.event.Event(pygame.QUIT))
    return post


class AndroidMainLoop(unittest.TestCase):
    def run_main(self, on_update, enter_foreground=lambda: None):
        """main_android.main() with a FakeGame; returns (game, crash screen shown)."""
        game = FakeGame(on_update)
        fake_vpet = types.ModuleType("vpet")
        fake_vpet.VirtualPetGame = lambda: game
        crash_screen = []
        real_font = pygame.font.Font

        def font(*a, **k):
            # Only the crash screen makes a font; a key dismisses it, so a
            # crash fails the test instead of waiting for a tap.
            crash_screen.append(True)
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, mod=0, unicode="a"))
            return real_font(*a, **k)
        save_root = temp_dir()
        with patch.dict(sys.modules, {"vpet": fake_vpet}), \
                patch.object(pygame.font, "Font", font), \
                patch.object(game_globals, "_get_base_save_dir", lambda: save_root), \
                patch.object(game_globals.configuration, "frame_rate", 240), \
                patch.object(android_progress, "enter_background", lambda: None), \
                patch.object(android_progress, "enter_foreground", enter_foreground), \
                patch.object(android_progress, "refresh_scene", lambda g: None), \
                patch("builtins.print"):
            with self.assertRaises(SystemExit):
                main_android.main()
        return game, bool(crash_screen)

    def test_one_error_is_logged_and_the_game_goes_on(self):
        def on_update(game):
            quit_at(10)(game)
            if game.updates == 3:
                raise ValueError("a bug the desktop loop plays through")
        game, crashed = self.run_main(on_update)
        self.assertEqual(game.updates, 11, "the loop stopped at the error")
        self.assertFalse(crashed)

    def test_an_error_every_frame_still_ends_on_the_crash_screen(self):
        limit = 90                          # FRAME_ERRORS_BEFORE_CRASH_SCREEN

        def on_update(game):
            raise ValueError("a state the game cannot leave")
        game, crashed = self.run_main(on_update)
        self.assertEqual(game.updates, limit)
        self.assertTrue(crashed)

    def test_a_failed_resume_leaves_the_game_running(self):
        def on_update(game):
            if game.updates == 2:
                pygame.event.post(pygame.event.Event(pygame.APP_DIDENTERBACKGROUND))
                pygame.event.post(pygame.event.Event(pygame.APP_DIDENTERFOREGROUND))
            quit_at(8)(game)

        def enter_foreground():
            raise RuntimeError("offline recovery failed")
        game, crashed = self.run_main(on_update, enter_foreground)
        self.assertEqual(game.updates, 9, "the game stayed paused or stopped")
        self.assertFalse(crashed)


if __name__ == "__main__":
    unittest.main()
