"""Omninet login against a slow server (players far from it, 2026-10-31).

Omninet runs in Brazil behind Cloudflare and answers a login, a registration
and a resend only once the code's e-mail is sent. Players far away waited past
the client's old 5 s timeout and met, on the released 1.0.1 (reproduced on
BlueStacks with a delaying fake server):

  - "Connection timeout" while their code was being e-mailed; each retry made
    a new code, refusing the one already in the mail;
  - a verification whose answer came late had spent the code: the same code
    was then refused, with Resend locked for five minutes;
  - a code accepted but the account's confirmation late: "Connecting..."
    forever, the key saved but nothing on screen to finish with;
  - a cancelled request's answer still acted on the form left behind;
  - after any answer the buttons kept their disabled look (a frozen screen);
  - the login menu called a slow server "No internet connection".

Here the fake answers late (`slow_after`: the request takes effect, the answer
comes after the delay) with the service's timeout shortened to keep it quick.
"""
import os
import sys
import time
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, HERE)
MODULES = os.path.join(REPO_ROOT, "modules")

from fake_omninet import EMAIL_CODE, FakeOmninet, isolate_client, reset_service, wait_for  # noqa: E402
from online_ui import (button, login_messages, progress_mode, scene_name, tap_button,  # noqa: E402
                       type_into, until_routed)

TIMEOUT = 1.0       # the service's timeout here (margin for a loaded machine:
LATE = 2.0          # the suite runs four files at once); an answer after it


@unittest.skipUnless(os.path.isdir(MODULES), "modules folder not present")
class SlowOmninetLogin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", network="local")
        cls.fake = FakeOmninet().start()
        cls._iso = isolate_client(cls.env, cls.fake, timeout=TIMEOUT)
        cls.svc = cls._iso.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._iso.__exit__(None, None, None)
        cls.fake.stop()

    def setUp(self):
        env = self.env
        env.reset(input_mode=env.rg.TOUCH_MODE)
        self.fake.clear_faults()
        self.fake.reset_log()
        reset_service(self.svc)
        progress_mode(env)

    def tearDown(self):
        self.fake.clear_faults()
        tracebacks = [l for l in self.env.logs if "Traceback" in l]
        self.assertEqual(tracebacks, [], "a scene or view logged a traceback")

    # ------------------------------------------------------------ helpers
    def settle(self, game, seconds=15):
        """Frames until the scene's request answered and was applied."""
        scene = game.scene
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.env.frames(game, 1)
            if not getattr(scene, "_loading", False):
                break
            time.sleep(0.02)
        self.env.frames(game, 2)

    def login_form(self, acc):
        env = self.env
        game = env.game("login")
        env.frames(game, 2)
        self.assertEqual(game.scene.phase, "login", "SIGN IN is the first tab")
        type_into(env, game, game.scene.inp_email, acc["email"])
        type_into(env, game, game.scene.inp_password, acc["password"])
        return game

    def to_verify(self, acc):
        game = self.login_form(acc)
        tap_button(self.env, game, "SIGN IN", frames=0)
        self.settle(game)
        self.assertEqual(game.scene.phase, "verify")
        return game

    def verify(self, game, code=EMAIL_CODE):
        """The e-mailed code: it sends itself at the sixth digit."""
        game.scene.code_entry.reset()
        type_into(self.env, game, game.scene.code_entry, code, release=False)
        self.settle(game)

    def close_keyboard(self, game):
        """A tap beside the form: the on-screen keyboard closes (it covers
        RESEND and VERIFY while it is open)."""
        self.env.tap(game, (3, 40))
        self.env.frames(game, 1)

    def routed(self, game):
        """Signed in: OK! for a moment, then the game goes on."""
        return until_routed(self.env, game)

    # ------------------------------------------------------------ tests
    def test_a_late_login_answer_goes_on_to_the_code(self):
        from scenes.scene_login import SLOW_CODE_NOTE
        acc = self.fake.add_account("Far")
        self.fake.fault("/api/v1/auth/login", mode="slow_after", delay=LATE, times=1)
        game = self.to_verify(acc)
        self.assertIn(SLOW_CODE_NOTE, login_messages(game))
        self.assertTrue(button(game, "RESEND").enabled, "Resend opens: the mail may not arrive")
        self.assertEqual(len(self.fake.calls("/api/v1/auth/login")), 1, "no second code was asked for")
        self.verify(game)
        self.assertTrue(self.svc.is_logged_in())
        self.assertTrue(self.routed(game))

    def test_a_late_verification_opens_resend_and_a_new_code_works(self):
        from scenes.scene_login import SLOW_VERIFY
        acc = self.fake.add_account("Spent")
        game = self.to_verify(acc)
        self.fake.fault("/api/v1/auth/verify-login", mode="slow_after", delay=LATE, times=1)
        self.verify(game)
        self.assertIn(SLOW_VERIFY, login_messages(game))
        self.assertFalse(self.svc.is_logged_in())
        self.verify(game)                                    # the same code: spent
        self.assertTrue(button(game, "RESEND").enabled, "a spent code must not wait 5 minutes")
        self.close_keyboard(game)
        tap_button(self.env, game, "RESEND", frames=0)
        self.settle(game)
        self.verify(game)
        self.assertTrue(self.svc.is_logged_in())

    def test_a_late_confirmation_is_asked_again_not_left_connecting(self):
        acc = self.fake.add_account("Confirm", coins=9)
        game = self.to_verify(acc)
        self.fake.fault("/api/v1/auth/validate-device", mode="slow_after", delay=LATE, times=1)
        self.verify(game)
        self.assertTrue(self.svc.is_logged_in())
        self.assertTrue(self.routed(game))
        self.assertEqual(self.env.gg.coins, 9)

    def test_a_confirmation_that_never_comes_keeps_the_key_and_finishes_later(self):
        from scenes.scene_login import UNCONFIRMED_VERIFY
        acc = self.fake.add_account("Later")
        game = self.to_verify(acc)
        self.fake.fault("/api/v1/auth/validate-device", mode="slow_after", delay=LATE)
        self.verify(game)
        self.assertIn(UNCONFIRMED_VERIFY, login_messages(game))
        self.assertTrue(self.svc.has_unconfirmed_login(), "the key the code bought is kept")
        self.assertTrue(button(game, "VERIFY").enabled)
        self.fake.clear_faults()
        verifies = len(self.fake.calls("/api/v1/auth/verify-login"))
        self.close_keyboard(game)
        tap_button(self.env, game, "VERIFY", frames=0)       # no code needed now
        self.settle(game)
        self.assertEqual(len(self.fake.calls("/api/v1/auth/verify-login")), verifies,
                         "the spent code was sent again")
        self.assertTrue(self.svc.is_logged_in())
        self.assertTrue(self.routed(game))

    def test_a_cancelled_request_does_not_act_on_the_menu(self):
        acc = self.fake.add_account("Cancel")
        self.fake.fault("/api/v1/auth/login", mode="slow_after", delay=LATE, times=1)
        game = self.login_form(acc)
        tap_button(self.env, game, "SIGN IN", frames=0)
        self.env.frames(game, 1)
        self.assertTrue(game.scene._loading)
        self.env.press(game, "B")                            # leave the form: the request is dropped
        self.env.frames(game, 1)
        self.assertEqual((scene_name(game), game.scene.phase), ("SceneLogin", "login"))
        self.assertFalse(game.scene._loading)
        time.sleep(LATE + 0.3)
        self.env.frames(game, 3)
        self.assertEqual(game.scene.phase, "login", "the old answer moved the player on")

    def test_buttons_come_back_and_the_wait_is_counted(self):
        acc = self.fake.add_account("Wait")
        self.fake.fault("/api/v1/auth/login", mode="slow", delay=TIMEOUT * 0.6, times=1)
        game = self.login_form(dict(acc, password="wrong-password"))
        login = tap_button(self.env, game, "SIGN IN", frames=0)
        self.env.frames(game, 1)
        self.assertFalse(login.enabled)
        game.scene._async_started -= 20                    # as if 20 s had passed
        self.env.frames(game, 1)
        self.assertTrue(any("still waiting" in l for l in login_messages(game)), login_messages(game))
        self.settle(game)
        self.assertEqual(game.scene.phase, "login")
        self.assertIn("Invalid email or password", login_messages(game))
        # set_enabled (which redraws and restores focus), not a bare
        # .enabled: the buttons kept their disabled look after an answer.
        self.assertTrue(login.enabled and login.focusable)

    def test_resend_sends_a_plus_address_whole(self):
        acc = self.fake.add_account("Plus", email="name+omnipet@example.com")
        game = self.to_verify(acc)
        game.scene._verify_seconds = 0                      # the code expired
        game.scene._on_code_expired()
        self.close_keyboard(game)
        tap_button(self.env, game, "RESEND", frames=0)
        self.settle(game)
        self.assertNotIn("Email not found", login_messages(game))
        self.verify(game)
        self.assertTrue(self.svc.is_logged_in())

    def test_boot_does_not_wait_on_omninet(self):
        from scenes import scene_boot
        from scenes.scene_boot import SceneBoot
        acc = self.fake.add_account("Boot")
        key = self.fake.add_device(acc)
        self.svc._device_key = key
        self.svc._save_credentials()
        # An answer 3 s late, inside a 5 s timeout: it succeeds, and a boot
        # that waited for it could not return before it came.
        self.fake.fault("/api/v1/auth/validate-device", mode="slow", delay=3.0, times=1)
        gg = self.env.gg
        gg.setup_input = gg.setup_graphics = False
        game = self.env.game("boot")
        boot = game.scene
        with patch.object(scene_boot, "check_internet_connection", lambda: True), \
                patch.object(self.svc, "_timeout", 5.0):
            boot.transition_to_next_scene()
            self.assertEqual(boot._progress_phase, "validate")
            self.assertIsNone(boot._progress_result, "boot waited on the request")
            self.assertTrue(wait_for(lambda: boot._progress_phase is None or
                                     boot._progress_result is not None, timeout=10))
            deadline = time.monotonic() + 10
            while boot._progress_phase is not None and time.monotonic() < deadline:
                boot._poll_progress_mode()
                time.sleep(0.02)
        self.assertTrue(self.svc.is_logged_in())
        self.assertTrue(self.env.rg.game_state_update, "boot routed on")


if __name__ == "__main__":
    unittest.main()
