"""Omninet login on Android: the phone's keyboard and the trip to the mail app.

Players reported the login failing on phones (2026-10-31). On Android:

  - the code boxes (CodeEntry) never opened the phone's keyboard; Android
    draws no on-screen keypad, so a code could only be tapped in digit by
    digit;
  - the keyboard's Enter/Done after the code went through the A mapping and
    stepped the selected box, so 135790 was sent as 135791 ("Invalid or
    expired verification code");
  - a keyboard opened by a form stayed open over the next form and, after
    the login, over the game.

Typing is what SDL's Android IME sends for each committed character: a key
press (with Shift for capitals and symbols), then the TEXTINPUT, all through
VirtualPetGame.handle_event as main_android hands them on. The player also
leaves the app for the mail with the verify screen up (pause and resume as
main_android runs them), and must come back to that screen.
"""
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, HERE)
MODULES = os.path.join(REPO_ROOT, "modules")

from fake_omninet import EMAIL_CODE, FakeOmninet, isolate_client, reset_service, wait_for  # noqa: E402
from online_ui import login_tab, progress_mode, scene_name, tap_button, until_routed  # noqa: E402

SHIFTED = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ!@#$%^&*()_+{}|:"<>?~')
UNSHIFTED = {'@': '2', '!': '1', '#': '3', '_': '-', '+': '='}


@unittest.skipUnless(os.path.isdir(MODULES), "modules folder not present")
class AndroidLoginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", network="local")
        cls.fake = FakeOmninet().start()
        cls._iso = isolate_client(cls.env, cls.fake, timeout=1.0)
        cls.svc = cls._iso.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._iso.__exit__(None, None, None)
        cls.fake.stop()

    def setUp(self):
        import pygame
        from services import android_progress
        env = self.env
        env.reset(input_mode=env.rg.TOUCH_MODE)
        self.fake.clear_faults()
        reset_service(self.svc)
        progress_mode(env)
        android_progress._needs_scene_refresh = False
        android_progress._checkpoint = None
        android_progress._background = False
        self.keyboard = False
        self.closed = 0

        def start():
            self.keyboard = True

        def stop():
            self.keyboard = False
            self.closed += 1
        gg = env.gg

        def can_access_save_dir():
            # The harness lets every save through; the game refuses Progress
            # Mode saves until the login has set a player id.
            return gg.has_game_mode_preference() and not (
                gg.game_mode == gg.GAME_MODE_PROGRESS and not gg.player_id)
        for p in (patch.object(env.rg, "IS_ANDROID", True),
                  patch.object(pygame.key, "start_text_input", start),
                  patch.object(pygame.key, "stop_text_input", stop),
                  patch.object(gg, "_can_access_save_dir", can_access_save_dir)):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        tracebacks = [l for l in self.env.logs if "Traceback" in l]
        self.assertEqual(tracebacks, [], "a scene or view logged a traceback")

    # ------------------------------------------------------------ helpers
    def key(self, game, k, mod=0):
        import pygame
        for t in (pygame.KEYDOWN, pygame.KEYUP):
            game.handle_event(pygame.event.Event(t, key=k, mod=mod, unicode="", scancode=0))

    def ime_type(self, game, text, enter=False):
        """Text as the phone's keyboard commits it, optionally then Enter/Done."""
        import pygame
        for ch in text:
            base = UNSHIFTED.get(ch, ch.lower())
            k = pygame.key.key_code(base) if base.strip() else pygame.K_SPACE
            if ch in SHIFTED:
                game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LSHIFT, mod=0,
                                                     unicode="", scancode=0))
                self.key(game, k, pygame.KMOD_LSHIFT)
                game.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_LSHIFT, mod=0,
                                                     unicode="", scancode=0))
            else:
                self.key(game, k)
            game.handle_event(pygame.event.Event(pygame.TEXTINPUT, text=ch))
            self.env.frames(game, 1)
        if enter:
            self.key(game, pygame.K_RETURN)
            self.env.frames(game, 1)

    def finish(self, game, frames=3):
        """The request's answer, applied (also when the frames of the typing
        already applied it)."""
        scene = game.scene
        self.assertTrue(wait_for(lambda: getattr(scene, "_async_result", None) is not None
                                 or getattr(scene, "_async_callback", None) is None),
                        "the login worker never answered")
        self.env.frames(game, frames)

    def to_verify(self, acc):
        """SIGN IN, the form typed on the phone's keyboard; Done on the last
        field sends it."""
        env = self.env
        game = env.game("login")
        env.frames(game, 2)
        scene = game.scene
        self.assertEqual(scene.phase, "login", "SIGN IN is the first tab")
        self.assertTrue(self.keyboard, "the form's first field opens the phone's keyboard")
        for field, text in ((scene.inp_email, acc["email"]), (scene.inp_password, acc["password"])):
            env.tap(game, field.rect.center)
            env.frames(game, 1)
            self.assertTrue(self.keyboard, "a focused field opens the phone's keyboard")
            self.ime_type(game, text, enter=True)
        self.assertEqual(scene.inp_email.get_text(), acc["email"])
        self.assertEqual(scene.inp_password.get_text(), acc["password"])
        self.finish(game)
        self.assertEqual(game.scene.phase, "verify")
        return game

    # ------------------------------------------------------------ tests
    def test_the_code_boxes_open_the_keyboard_and_done_confirms_the_code(self):
        acc = self.fake.add_account("Typist", email="Typist.User@Example.com", password="Pass word1")
        game = self.to_verify(acc)
        self.assertTrue(self.keyboard, "the verify screen's code boxes open the phone's keyboard")
        sent = len(self.fake.calls("/api/v1/auth/verify-login"))
        self.ime_type(game, EMAIL_CODE, enter=True)       # the sixth digit sends it; Done does not again
        self.finish(game)
        self.assertTrue(self.svc.is_logged_in(),
                        f"code sent as {self.fake.calls('/api/v1/auth/verify-login')}")
        self.assertEqual(len(self.fake.calls("/api/v1/auth/verify-login")) - sent, 1, "the code was sent twice")
        self.assertFalse(self.keyboard, "the keyboard stayed open over OK!")
        self.assertTrue(until_routed(self.env, game), "login did not route onward")
        self.assertFalse(self.keyboard, "the keyboard stayed open over the next scene")

    def test_leaving_a_form_closes_the_keyboard(self):
        env = self.env
        game = env.game("login")
        env.frames(game, 2)
        env.tap(game, game.scene.inp_email.rect.center)
        env.frames(game, 1)
        self.assertTrue(self.keyboard)
        closed = self.closed
        login_tab(env, game, "LINK")                       # another form
        self.assertEqual(game.scene.phase, "link_device")
        self.assertGreater(self.closed, closed, "the e-mail field left its keyboard open")
        self.assertTrue(self.keyboard, "the pairing code's boxes open it again")
        tap_button(env, game, "FREE MODE")                 # out of the scene
        env.frames(game, 2)
        self.assertNotEqual(scene_name(game), "SceneLogin")
        self.assertFalse(self.keyboard, "the keyboard stayed open over the next scene")

    def test_back_from_the_mail_app_the_verify_screen_is_still_there(self):
        from services import android_progress
        acc = self.fake.add_account("Mailer", coins=7)
        game = self.to_verify(acc)
        android_progress.enter_background()               # the player opens the mail
        android_progress.enter_foreground()
        android_progress.refresh_scene(game)
        self.env.frames(game, 2)
        self.assertEqual(scene_name(game), "SceneLogin")
        self.assertEqual(game.scene.phase, "verify")
        self.ime_type(game, EMAIL_CODE, enter=True)
        self.finish(game)
        self.assertTrue(self.svc.is_logged_in())
        self.assertTrue(until_routed(self.env, game), "login did not route onward")
        self.assertEqual(self.env.gg.coins, 7)


if __name__ == "__main__":
    unittest.main()
