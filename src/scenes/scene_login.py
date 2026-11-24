"""
Scene Login (UI rework 3.0) - the Omninet sign-in. CYAN theme.

The owner's pick of 2026-11-20, the TABS mockup
(utilities/claude/ui_rework/login_mockups.py): the frame (OMNINET, BACK while
a code is asked, EXIT, the description bar), SIGN IN | REGISTER | LINK as the
Battle scene's tabs (L / R, the arrows past a field's edge, a click or a
tap), each form on one plate under them; the e-mail code takes the tab's
plate (BACK returns to the form). The on-screen keyboard (touch, GamePi) is
TextInput's / CodeEntry's own in the frame's look (``frame_style``), above
the description bar, and the plate slides up so the field being typed stays
above it; its OK goes to the next field and sends on the last. Messages
(errors red, notes yellow, waits in the title colour) are the description
bar's. The code sends itself at the sixth digit; a wrong one shakes and
empties. A sign-in that went through shows OK! for 1.5 s, then the game goes
on as before.

Every request, answer and message is LoginFlow's (the 1.0 scene's, kept as
they were): the scene inherits it and draws its own way. The phone fixes
of 2026-10-31 (state.md, "Mobile login reports") stay: the fields open and
close the phone's keyboard themselves, the form's fields are removed (closing
it) before the next form, a late answer goes on to the code with RESEND open,
the wait is counted.
"""

import os
import threading
import time

import pygame

from core import game_globals, runtime_globals
from scenes.base_scene import BaseScene
from scenes.battle_views.battle_tabs_view import TabStrip
from services.omninet_service import omninet_service, TIMED_OUT, LOGIN_UNCONFIRMED
from ui import frame_fields, library_kit as kit, pixel_art, press
from ui.components.button import Button
from ui.components.code_entry import CodeEntry
from ui.components.component import UIComponent
from ui.components.frame_button import FrameButton
from ui.components.text_input import TextInput
from utils import navigation_utils
from utils.scene_utils import change_scene

#: Omninet answers a login, a registration and a resend only once the code's
#: e-mail is sent; a late answer means the request got there (2026-10-31:
#: players far from the server timed out while their code was being sent).
SLOW_CODE_NOTE = "Omninet is slow: your code may still arrive. If it does not, tap Resend."
#: A verification that got no answer in time may have spent the code.
SLOW_VERIFY = "Omninet took too long to answer. If this code is now refused, tap Resend."
SLOW_PAIRING = "Omninet took too long to answer. If this code is now refused, make a new one."
UNCONFIRMED_VERIFY = "Signed in, but Omninet did not confirm it in time. Tap Verify to try again."
UNCONFIRMED_LINK = "Linked, but Omninet did not confirm it in time. Tap Confirm to try again."
UNREACHABLE = ("Cannot reach Omninet. Check your connection, or use "
               "'Change to Free Play' to play without an account.")
NOTE_COLOR = (255, 200, 80)
ERROR_COLOR = (255, 80, 80)
STATUS_COLOR = (190, 190, 190)

#: The tabs: (label, the old scene's phase)
TABS = [("SIGN IN", "login"), ("REGISTER", "create_account"), ("LINK", "link_device")]
#: The plate under the tabs (1x)
PLATE = (4, 52, 232, 170)
#: Seconds of OK! before the game goes on
OK_SECONDS = 1.5
#: The text the old scene's messages read as here (they named its buttons)
WORDING = {
    "Login required. Use 'Change to Free Play' to exit.":
        "Sign in, or press FREE MODE to play without an account",
    UNREACHABLE: "Cannot reach Omninet. Check your connection, or press FREE MODE to play without an account",
    "Code expired - tap Resend": "The code expired: RESEND for a new one",
}
OK_COLOR = (120, 220, 140)


class LoginFlow:
    """Every request, answer and message of the sign-in, without a screen:
    the forms' checks, registration, login with its e-mail code (a code
    request answered late goes on to the code with RESEND open; an account
    never activated gets a new code), the pairing code, RESEND locked for the
    code's five minutes, background requests of which only the newest answer
    counts, the wait counted, and the hand-over (the player id, the save, the
    coins, the purchases' sync, the next scene). The scene supplies the
    fields, ``_show_status`` and ``_clear_error``."""

    def _check_connection_async(self):
        """Background connectivity check; updates _conn_label with result."""
        def _worker():
            ok = omninet_service.check_availability()
            if not ok:
                if hasattr(self, '_conn_label') and self._conn_label:
                    self._conn_label.set_text(UNREACHABLE)
                    self._conn_label.color_override = (255, 140, 80)
            else:
                if hasattr(self, '_conn_label') and self._conn_label:
                    self._conn_label.set_text("")
        threading.Thread(target=_worker, daemon=True).start()

    def _on_create_account_submit(self):
        """Validate fields and call register endpoint."""
        nickname = self.inp_nickname.get_text().strip()
        email = self.inp_email.get_text().strip()
        password = self.inp_password.get_text()

        # Client-side validation
        if len(nickname) < 3:
            self._show_error("Nickname must be 3+ characters")
            return
        if "@" not in email or "." not in email:
            self._show_error("Enter a valid email address")
            return
        if len(password) < 6:
            self._show_error("Password must be 6+ characters")
            return

        self._email = email
        self._nickname = nickname
        self._verify_action = "register"
        self._async_call(
            lambda: omninet_service.register(nickname, email, password),
            self._on_register_response,
        )

    def _on_register_response(self, result):
        success, message = result
        if success:
            runtime_globals.game_console.log("[SceneLogin] Registration sent, show verify")
            self._build_verify()
        elif message == TIMED_OUT:
            self._verify_despite_slow_answer()
        else:
            self._show_error(message)

    def _verify_despite_slow_answer(self):
        """A code request (login, registration) answered too late: it reached
        Omninet, which answers once the e-mail is sent, so the code is likely
        on its way. Go on to the code screen with Resend open."""
        runtime_globals.game_console.log("[SceneLogin] Code request answered late, show verify")
        self._build_verify()
        self._resend_open = True
        self.resend_button.set_enabled(True)
        self._show_note(SLOW_CODE_NOTE)

    def _on_login_submit(self):
        """Validate and send login request."""
        email = self.inp_email.get_text().strip()
        password = self.inp_password.get_text()

        if "@" not in email or "." not in email:
            self._show_error("Enter a valid email address")
            return
        if not password:
            self._show_error("Enter your password")
            return

        self._email = email
        self._verify_action = "login"
        self._async_call(
            lambda: omninet_service.login_request(email, password),
            self._on_login_response,
        )

    def _on_login_response(self, result):
        success, message = result
        if success:
            runtime_globals.game_console.log("[SceneLogin] Login sent, show verify")
            self._build_verify()
        elif message == TIMED_OUT:
            self._verify_despite_slow_answer()
        elif self._is_inactive_account_error(message):
            # The account exists but was never activated — the server
            # refuses login until the emailed code is verified.  Instead of
            # dead-ending the player (whose only recourse was re-registering
            # with the same details), send a fresh activation code and drop
            # them into the verify screen as a registration verification.
            runtime_globals.game_console.log(
                "[SceneLogin] Login blocked (inactive account); resending code")
            self._verify_action = "register"
            self._async_call(
                lambda: omninet_service.resend_code(self._email),
                self._on_resend_for_activation,
            )
        else:
            self._show_error(message)

    @staticmethod
    def _is_inactive_account_error(message) -> bool:
        """True when a login failure is due to an unactivated account."""
        msg = (message or "").lower()
        return ("not active" in msg or "not activated" in msg
                or "not verified" in msg)

    def _on_resend_for_activation(self, result):
        """Code (re)sent after an inactive-account login attempt.

        Move the player to the verify screen so they can finish activating;
        the verify action is already set to ``register`` so a correct code
        marks the account verified + active.
        """
        success, message = result
        self._build_verify()
        if success:
            self._show_note("Account not activated. New code sent.")
        elif message == TIMED_OUT:
            self._resend_open = True
            self.resend_button.set_enabled(True)
            self._show_note(SLOW_CODE_NOTE)
        else:
            self._show_error(message)

    def _format_timer(self):
        """Format remaining seconds as M:SS."""
        m = self._verify_seconds // 60
        s = self._verify_seconds % 60
        return f"Expires in {m}:{s:02d}"

    def _on_verify_submit(self):
        """Submit verification code."""
        if omninet_service.has_unconfirmed_login():
            # The code already bought a key; only the account's confirmation
            # is missing, and the code is spent: finish without it.
            self._async_call(omninet_service.finish_login, self._on_verify_response)
            return
        code = self.code_entry.get_text()
        if len(code) != 6:
            self._show_error("Enter the 6-digit code")
            return

        if self._verify_action == "register":
            self._async_call(
                lambda: omninet_service.verify_registration(self._email, code),
                self._on_verify_response,
            )
        else:
            self._async_call(
                lambda: omninet_service.verify_login(self._email, code),
                self._on_verify_response,
            )

    def _on_verify_response(self, result):
        success, message = result
        if success:
            runtime_globals.game_console.log("[SceneLogin] Verification successful")
            runtime_globals.game_sound.play("evolution")
            self._complete_login()
        elif message == LOGIN_UNCONFIRMED:
            self._show_error(UNCONFIRMED_VERIFY)
        elif message == TIMED_OUT:
            # The code may be spent (Omninet took it, the answer came late):
            # a new one must not wait for the five-minute timer.
            self._verify_timed_out = True
            self._resend_open = True
            self._show_error(SLOW_VERIFY)
        else:
            # Refused after a late answer: spent, so Resend opens. A plain
            # wrong code keeps it locked (the resend endpoint rate-limits).
            if self._verify_timed_out:
                self._resend_open = True
            self._show_error(message)

    def _on_code_expired(self):
        """Called once the verification code's 5-minute window elapses.

        The timer stops at 0:00 and never auto-restarts — the only way to get
        a new countdown is to request a fresh code via Resend, which is now
        unlocked.
        """
        if hasattr(self, 'timer_label') and self.timer_label:
            self.timer_label.color_override = (255, 140, 80)
            self.timer_label.set_text("Code expired - tap Resend")
        if hasattr(self, 'resend_button') and self.resend_button:
            self.resend_button.set_enabled(True)
        self.ui_manager.master_ui_dirty = True

    def _on_resend_code(self):
        """Resend verification code (once the prior code expired, or could not
        be used)."""
        if hasattr(self, 'resend_button') and self.resend_button \
                and not self.resend_button.enabled:
            return
        self._async_call(
            lambda: omninet_service.resend_code(self._email),
            self._on_resend_response,
        )

    def _on_resend_response(self, result):
        success, message = result
        if success:
            # Restart the expiry countdown and clear the input so the player
            # can type the new code.
            self._verify_seconds = 5 * 60
            self._verify_frame_counter = 0
            if hasattr(self, 'timer_label') and self.timer_label:
                self.timer_label.color_override = (150, 150, 150)
                self.timer_label.set_text(self._format_timer())
            if hasattr(self, 'code_entry') and self.code_entry:
                self.code_entry.reset()
            if hasattr(self, 'resend_button') and self.resend_button:
                self.resend_button.set_enabled(False)
            self._resend_open = False
            self._show_error("")  # Clear error
            # Force an immediate rebuild of the cached UI so the cleared boxes
            # and reset timer show right away (otherwise they only refresh when
            # the field is next focused / hovered).
            self.ui_manager.master_ui_dirty = True
            runtime_globals.game_sound.play("menu")
            # (suppressed) runtime_globals.game_message.add_slide("Code resent!", (0, 231, 58), 90)
        elif message == TIMED_OUT:
            self._show_note(SLOW_CODE_NOTE)     # Resend stays open
        else:
            self._show_error(message)

    def _on_link_submit(self):
        """Validate pairing code."""
        if omninet_service.has_unconfirmed_login():
            # The pairing code already bought a key (and is spent).
            self._async_call(omninet_service.finish_login, self._on_link_response)
            return
        code = self.code_entry.get_text()
        if len(code) != 4:
            self._show_error("Enter 4-character code")
            return

        self._async_call(
            lambda: omninet_service.validate_pairing_code(code),
            self._on_link_response,
        )

    def _on_link_response(self, result):
        # validate_pairing_code returns (success, message, user_info) but
        # _async_call's exception fallback returns (False, str(exc)).  Be
        # tolerant of either shape so a thrown error doesn't crash here.
        if not isinstance(result, tuple):
            self._show_error("Invalid code")
            return
        success = result[0]
        raw_message = result[1] if len(result) > 1 else ""
        user_info = result[2] if len(result) > 2 else None
        if success:
            username = user_info.get('nickname', 'User') if user_info else 'User'
            runtime_globals.game_console.log(f"[SceneLogin] Linked as: {username}")
            runtime_globals.game_sound.play("evolution")
            self._complete_login()
        elif raw_message == LOGIN_UNCONFIRMED:
            self._show_error(UNCONFIRMED_LINK)
        elif raw_message == TIMED_OUT:
            self._show_error(SLOW_PAIRING)
        else:
            # Map any technical error into a single user-friendly message.
            msg = str(raw_message).lower()
            if not raw_message or "unpack" in msg or "exception" in msg \
                    or "traceback" in msg or "error" in msg and len(msg) > 32:
                friendly = "Invalid code"
            else:
                friendly = str(raw_message)[:32]
            self._show_error(friendly)

    def _build_loading(self):
        """Show a simple loading indicator over current UI."""
        self._loading = True
        # Disable all buttons while loading (set_enabled redraws them)
        for comp in self._components:
            if isinstance(comp, Button):
                comp.set_enabled(False)
        self._shown_wait = 0
        self._show_status("Connecting...", STATUS_COLOR)

    def _end_loading(self):
        """Re-enable UI after async operation completes."""
        self._loading = False
        # set_enabled, not .enabled: assigned directly the buttons kept their
        # disabled look after an answer, and the screen looked frozen.
        for comp in self._components:
            if isinstance(comp, Button):
                comp.set_enabled(True)
        # The verify Resend button is gated on the code-expiry timer, not on
        # the loading state, so restore its real state after the blanket
        # re-enable above (otherwise a resend would immediately unlock it).
        if self.phase == "verify" and hasattr(self, 'resend_button') \
                and self.resend_button:
            self.resend_button.set_enabled(self._verify_seconds == 0 or self._resend_open)
        self.ui_manager.master_ui_dirty = True

    def _async_call(self, func, on_complete):
        """Run *func* in a background thread, then call *on_complete(result)*
        on the next update cycle.

        Only the newest call's answer is applied: a far player's request can
        take most of a minute, long enough to cancel and start another, and
        the old answer used to reach the new request's callback.

        Args:
            func:        Callable that returns a result (runs on bg thread).
            on_complete: Callable(result) invoked on the main thread.
        """
        self._build_loading()
        self._async_token += 1
        token = self._async_token
        self._async_result = None
        self._async_callback = on_complete
        self._async_started = time.monotonic()

        def _worker():
            try:
                result = func()
            except Exception as e:
                runtime_globals.game_console.log(f"[SceneLogin] Async error: {e}")
                result = (False, str(e))
            if token == self._async_token:
                self._async_result = result
            else:
                runtime_globals.game_console.log("[SceneLogin] Stale answer dropped")

        threading.Thread(target=_worker, daemon=True).start()

    def _drop_pending(self):
        """Forget a request still on its way: its answer is for a form the
        player left. (A login it completes is still finished: update().)"""
        self._async_token += 1
        self._async_result = None
        self._async_callback = None
        self._loading = False

    def _go_back(self):
        """Exit the login scene.

        In mandatory mode (Progress Mode, not logged in) the exit is blocked —
        the player must log in or switch to Free Play via the dedicated button.

        If entering from setup (first-time), go back to setup.
        If entering from connect menu, go back to connect.
        """
        if self._mandatory and not omninet_service.is_logged_in():
            self._show_error("Login required. Use 'Change to Free Play' to exit.")
            return
        runtime_globals.game_sound.play("cancel")
        # If game mode preference hasn't been saved yet, go back to setup
        if not game_globals.has_game_mode_preference():
            change_scene("setup")
        else:
            change_scene("shop")
        runtime_globals.game_console.log("[SceneLogin] Back")

    def _sync_purchases_async(self):
        """Reconcile coins, purchases and owned modules with the server in a
        background thread.

        Without this, ``GamePurchases`` only knows about purchases made on this
        device — so on a fresh login from a different machine every module
        shows up as Free, and owned modules can't be used until their files are
        downloaded and their local names recorded.  ``download_missing=True``
        also fetches owned modules absent on this device.
        """
        def _worker():
            try:
                from utils.module_utils import sync_account_data
                sync_account_data(download_missing=True)
            except Exception as exc:
                runtime_globals.game_console.log(
                    f"[SceneLogin] account sync failed: {exc}")

        threading.Thread(target=_worker, daemon=True).start()

    def _switch_to_free(self):
        """Switch to Free Play mode and route accordingly.

        Escape hatch when the player was forced into login by Progress Mode
        but does not want to create an Omninet account.
        """
        runtime_globals.game_sound.play("cancel")
        runtime_globals.game_console.log("[SceneLogin] Switching to Free Play")
        game_globals.game_mode = game_globals.GAME_MODE_FREE
        game_globals.save_game_mode_preference()
        game_globals.skip_tutorial_on_mode_switch = False
        game_globals.migrate_legacy_saves()
        save_dir = game_globals.get_save_dir()
        os.makedirs(save_dir, exist_ok=True)
        # Carry the current resolution across the save switch (→ Free Mode).
        from utils import display_utils
        display_utils.load_preserving_display()
        navigation_utils.route_to_next_scene(check_tutorial=True)

    def _complete_login(self):
        """Post-login finalisation: sync player_id, migrate saves, load, route.

        This is the critical path that bridges authentication to gameplay.
        After a successful register/login/link the OmninetService already
        holds the device key and player_id.
        """
        runtime_globals.game_console.log("[SceneLogin] Completing login")
        self._login_completed = True

        # 1. Sync player_id into game_globals
        player_id = omninet_service.get_player_id()
        if player_id:
            game_globals.set_player_id(player_id)
            runtime_globals.game_console.log(
                f"[SceneLogin] Player ID synced: {player_id[:8]}…")
        else:
            runtime_globals.game_console.log(
                "[SceneLogin] WARNING: No player_id from service!")

        # 2. Ensure the save directory exists (creates save/<player_id>/)
        save_dir = game_globals.get_save_dir()
        os.makedirs(save_dir, exist_ok=True)

        # 3. Migrate any legacy save data into the correct directory
        game_globals.migrate_legacy_saves()

        # 4. Load save data from the (now-correct) directory.  Carry the
        # current screen/render resolution across the save switch so the
        # Progress save's pets/poops aren't left off-screen/misplaced.
        from utils import display_utils
        display_utils.load_preserving_display()

        # 4a. Mirror the server coin balance into the local total.  load()
        # above set coins from the local save; in Progress Mode the server is
        # authoritative (rewards can be earned on other devices), so overwrite
        # with the balance fetched during device validation.
        try:
            ui = omninet_service.get_user_info()
            if ui and ui.get('coins') is not None:
                game_globals.coins = int(ui['coins'])
                if ui.get('contribution_points') is not None:
                    game_globals.contribution_points = int(ui['contribution_points'])
                game_globals.save()
        except Exception:
            pass

        # 4b. Sync purchases from the server so the shop knows what the
        # player already owns (otherwise modules would all appear as
        # "Free" even on accounts with prior purchases).
        self._sync_purchases_async()

        # 5. If still in first-time setup, clear setup flags and save
        if game_globals.setup_input or game_globals.setup_graphics:
            game_globals.setup_input = False
            game_globals.setup_graphics = False
            game_globals.save()

        # 6. Route to next scene (skip tutorial if mid-game mode switch)
        skip_tutorial = game_globals.skip_tutorial_on_mode_switch
        game_globals.skip_tutorial_on_mode_switch = False
        navigation_utils.route_to_next_scene(check_tutorial=not skip_tutorial)
        runtime_globals.game_console.log("[SceneLogin] Login complete, routed to next scene")

    def _show_error(self, text):
        """Display an error message in the current phase."""
        self._show_status(text, ERROR_COLOR)
        if text:
            runtime_globals.game_sound.play("cancel")

    def _show_note(self, text):
        """Display a notice (not an error) in the current phase."""
        self._show_status(text, NOTE_COLOR)

    def update(self) -> None:
        """Called every frame."""
        self.ui_manager.update()

        # A slow answer: say how long it has been, so a far player waits
        # instead of taking a still screen for a frozen game.
        if self._loading:
            waited = int(time.monotonic() - self._async_started)
            if waited >= 5 and waited != self._shown_wait:
                self._shown_wait = waited
                self._show_status(f"Connecting... {waited}s" if waited < 15 else
                                  f"Omninet is slow, still waiting... {waited}s", STATUS_COLOR)

        # A login finished by an answer the scene dropped (the player
        # cancelled while it was on its way): go on as after a verification.
        if (not self._loading and not self._login_completed and not self._started_logged_in
                and self._async_result is None and omninet_service.is_logged_in()):
            runtime_globals.game_console.log("[SceneLogin] Logged in by an earlier request")
            self._complete_login()

        # Process async result if available — always re-enable buttons even
        # if the callback raises, so the user is never left stuck staring at
        # disabled controls.
        if self._async_result is not None:
            result = self._async_result
            callback = self._async_callback
            self._async_result = None
            self._async_callback = None
            try:
                if callback is not None:
                    callback(result)
            except Exception as exc:
                runtime_globals.game_console.log(
                    f"[SceneLogin] async callback raised: {exc}")
                self._show_error("Invalid code")
            finally:
                self._end_loading()

        # Verify phase countdown
        if self.phase == "verify" and hasattr(self, '_verify_seconds'):
            # Tick once per second (approximate via frame rate)
            if not hasattr(self, '_verify_frame_counter'):
                self._verify_frame_counter = 0
            self._verify_frame_counter += 1
            fps = getattr(game_globals.configuration, 'frame_rate', 30)
            if self._verify_frame_counter >= fps:
                self._verify_frame_counter = 0
                if self._verify_seconds > 0:
                    self._verify_seconds -= 1
                    if hasattr(self, 'timer_label') and self.timer_label:
                        self.timer_label.set_text(self._format_timer())
                    # On hitting zero, stop the timer and unlock Resend.  It
                    # does not auto-restart — only a successful resend does.
                    if self._verify_seconds == 0:
                        self._on_code_expired()


class _Shim:
    """Stands for a Label LoginFlow writes to (the code's timer, the
    message, the connection check): keeps the text; the scene draws it its
    own way."""

    def __init__(self, on_change=None):
        self.text = ""
        self.color_override = None
        self.on_change = on_change

    def set_text(self, text):
        self.text = text or ""
        if self.on_change:
            self.on_change(self.text)


class LoginPlate(UIComponent):
    """The plate under the tabs and what is written on it (the fields' names,
    where the code went and its time, Omninet's state, OK!), drawn by the
    scene at 1x and scaled whole. Not focusable; redrawn when its key
    changes."""

    def __init__(self, scene):
        super().__init__(0, 24, 240, 200)
        self.scene = scene
        self.focusable = False
        self.key = None

    def set_key(self, key):
        if key != self.key:
            self.key = key
            self.needs_redraw = True

    def render(self):
        canvas = pygame.Surface((240, 200), pygame.SRCALPHA)
        if self.manager:
            self.scene.paint_plate(canvas, frame_fields.palette(self.manager))
        return pixel_art.upscale(canvas, frame_fields.scale_of(self.manager))


class SceneLogin(BaseScene, LoginFlow):
    THEME = "CYAN"
    TITLE = "OMNINET"
    MOTIF = "dots"
    HAS_BACK = True

    def __init__(self) -> None:
        runtime_globals.game_console.log("[SceneLogin] Initializing")
        # LoginFlow's state
        self.phase = "login"
        self._email = ""
        self._nickname = ""
        self._verify_action = None
        self._loading = False
        self._error_text = ""
        self._async_token = 0
        self._async_result = None
        self._async_callback = None
        self._async_started = 0.0
        self._shown_wait = 0
        self._resend_open = False
        self._verify_timed_out = False
        self._started_logged_in = omninet_service.is_logged_in()
        self._login_completed = False
        self._components = []
        self._from_connect = runtime_globals.game_state in ("connect", "shop", "login")
        self._mandatory = game_globals.is_progress_mode() and not omninet_service.is_logged_in()
        # This scene's
        self.error_label = _Shim()
        self.timer_label = _Shim()
        self._conn_label = None
        self._message = None             # (text, colour or None)
        self._texts = []                 # (text, x, y, role, align) on the plate
        self._base = {}                  # component -> its (x, y) before the lift
        self._lift = 0
        self._tab = 0
        self._values = {"name": "", "email": "", "password": ""}
        self._ok_at = None
        self._routed = False
        self.tabs = None
        self.plate = None
        self.inp_nickname = self.inp_email = self.inp_password = None
        self.code_entry = self.resend_button = self.submit_button = self.free_button = None
        super().__init__()
        self._sync_frame()

    # =================================================================== building
    def setup_content(self):
        self.plate = LoginPlate(self)
        self.ui_manager.add_component(self.plate)
        self.tabs = TabStrip([label for label, _phase in TABS], self._pick_tab)
        self.ui_manager.add_component(self.tabs)
        if self._mandatory:
            self._conn_label = _Shim(self._on_connection)
            self._conn_label.set_text("Checking connection...")
            self._check_connection_async()
        self._build_login()

    def _focused(self):
        manager = self.ui_manager
        if 0 <= manager.focused_index < len(manager.focusable_components):
            return manager.focusable_components[manager.focused_index]
        return None

    def _clear_ui(self):
        """The form's components go (a focused field closes the phone's
        keyboard first, as the old scene's did); the plate and tabs stay."""
        self._keep_values()
        focused = self._focused()
        if focused is not None and hasattr(focused, "on_focus_lost"):
            focused.on_focus_lost()
        for comp in list(self._components):
            self.ui_manager.remove_component(comp)
        self._components.clear()
        self._base.clear()
        self._texts = []
        self._lift = 0
        self._message = None
        self._error_text = ""
        self.inp_nickname = self.inp_email = self.inp_password = None
        self.code_entry = self.resend_button = self.submit_button = self.free_button = None
        if self.tabs is not None:
            self.tabs.visible = True
        self.ui_manager.master_ui_dirty = True

    def _keep_values(self):
        for key, field in (("name", self.inp_nickname), ("email", self.inp_email), ("password", self.inp_password)):
            if field is not None:
                self._values[key] = field.get_text()

    def _add(self, comp):
        self.ui_manager.add_component(comp)
        self._components.append(comp)
        base = comp.base_rect or comp.rect
        self._base[comp] = (base.x, base.y)
        return comp

    def _text(self, text, x, y, role="dim", align="l"):
        self._texts.append((text, x, y, role, align))

    def _field(self, key, x, y, placeholder, kind, description, max_length, password=False, on_confirm=None):
        field = TextInput(x, y, 212, placeholder=placeholder, max_length=max_length, keyboard_type=kind,
                          is_password=password, on_confirm=on_confirm)
        field.frame_style = True
        field.description = description
        field.set_text(self._values.get(key, ""))
        return self._add(field)

    def _button(self, x, y, text, callback, description, width=64):
        button = FrameButton(x, y, width, text, callback=callback)
        button.description = description
        return self._add(button)

    def _begin(self, phase, tab=None):
        self._clear_ui()
        self.phase = phase
        if tab is not None:
            self._tab = tab
            self.tabs.set_index(tab)

    def _finish(self, focus):
        if self._mandatory and self.phase != "verify":
            self.free_button = self._button(14, 194, "FREE MODE", self._switch_to_free,
                                            "Play without an account (Free Mode)", width=76)
        if isinstance(focus, TextInput) and runtime_globals.use_virtual_keyboard() \
                and not runtime_globals.IS_ANDROID and self.submit_button is not None:
            # Our on-screen keyboard (touch, GamePi) would cover the form at
            # once: it opens when a field is chosen. (A real keyboard types
            # at once; on a phone the old scene opened its keyboard too.)
            focus = self.submit_button
        if focus is not None:
            self.ui_manager.set_focused_component(focus)
        self._sync_frame()
        self.ui_manager.master_ui_dirty = True

    # The menu is gone: the forms are the tabs
    def _build_menu(self):
        [self._build_login, self._build_create_account, self._build_link_device][self._tab]()

    def _build_login(self):
        self._begin("login", 0)
        self._text("E-MAIL", 16, 58)
        self.inp_email = self._field("email", 14, 68, "email@example.com", "email", "Your Omninet e-mail", 255,
                                     on_confirm=lambda _t: self._next_field(self.inp_email))
        self._text("PASSWORD", 16, 94)
        self.inp_password = self._field("password", 14, 104, "", "default", "Your Omninet password", 100,
                                        password=True, on_confirm=lambda _t: self._next_field(self.inp_password))
        self.submit_button = self._button(162, 132, "SIGN IN", self._on_login_submit,
                                          "Omninet e-mails a code to sign in")
        self._finish(self.inp_email)

    def _build_create_account(self):
        self._begin("create_account", 1)
        self._text("NICKNAME", 16, 56)
        self.inp_nickname = self._field("name", 14, 66, "Your name", "default", "The name other Tamers see", 100,
                                        on_confirm=lambda _t: self._next_field(self.inp_nickname))
        self._text("E-MAIL", 16, 90)
        self.inp_email = self._field("email", 14, 100, "email@example.com", "email",
                                     "Omninet e-mails a code to it", 255,
                                     on_confirm=lambda _t: self._next_field(self.inp_email))
        self._text("PASSWORD", 16, 124)
        self.inp_password = self._field("password", 14, 134, "6 characters or more", "default",
                                        "6 characters or more", 100, password=True,
                                        on_confirm=lambda _t: self._next_field(self.inp_password))
        self.submit_button = self._button(162, 162, "REGISTER", self._on_create_account_submit,
                                          "Make the account: Omninet e-mails a code")
        self._finish(self.inp_nickname)

    def _build_link_device(self):
        self._begin("link_device", 2)
        self._text("THE PAIRING CODE", 120, 60, align="c")
        self._text("the Module Editor shows", 120, 72, align="c")
        self.code_entry = self._add(CodeEntry(36, 88, length=4, char_w=36, char_h=34, spacing=8, blank=True,
                                              callback=lambda _t: self._on_link_submit(),
                                              on_focus_callback=self._clear_error))
        self.code_entry.frame_style = True
        self.code_entry.description = "The 4 letters and digits the Module Editor shows"
        self.submit_button = self._button(162, 162, "LINK", self._on_link_submit, "Sign in with the pairing code")
        self._finish(self.code_entry)

    def _build_verify(self):
        """The e-mail code on the tab's plate (the old scene's verify phase:
        the same state, the same five-minute timer, RESEND locked until it
        runs out or an answer came late)."""
        self._begin("verify")
        self._text("CODE SENT TO", 120, 58, align="c")
        self._text(self._email, 120, 70, role="title", align="c")
        self.code_entry = self._add(CodeEntry(21, 84, length=6, numeric=True, char_w=28, char_h=34, spacing=6,
                                              blank=True, auto_submit=True,
                                              callback=lambda _t: self._on_verify_submit(),
                                              on_focus_callback=self._clear_error))
        self.code_entry.frame_style = True
        self.code_entry.description = "The 6 digits in the e-mail"
        self._verify_seconds = 5 * 60
        self._verify_frame_counter = 0
        self.timer_label.set_text(self._format_timer())
        self.resend_button = self._button(14, 162, "RESEND", self._on_resend_code, "A new code by e-mail")
        self.submit_button = self._button(162, 162, "VERIFY", self._on_verify_submit, "Send the code")
        self.resend_button.set_enabled(False)
        self._resend_open = False
        self._verify_timed_out = False
        self._finish(self.code_entry)
        self._message = ("Code sent to " + self._email, None)

    # =================================================================== the old logic, as shown here
    def _show_status(self, text, color):
        """The old scene's message line is the description bar."""
        self._error_text = text
        text = WORDING.get(text, text)
        if text:
            self._message = (text, None if color == STATUS_COLOR else tuple(color))
        else:
            self._message = None
        if color == ERROR_COLOR and text:
            self._refuse_field(text)
        self.ui_manager.master_ui_dirty = True

    def _clear_error(self):
        self._error_text = ""
        self._message = None

    def _refuse_field(self, text):
        """A field the message is about shakes and turns red."""
        lowered = text.lower()
        field = None
        if "nickname" in lowered:
            field = self.inp_nickname
        elif "email" in lowered or "e-mail" in lowered:
            field = self.inp_email
        elif "password" in lowered:
            field = self.inp_password
        elif ("code" in lowered or "character" in lowered) and self.code_entry is not None:
            field = self.code_entry
        if field is not None and field.manager is not None and field.visible:
            field.frame_error = True
            field.needs_redraw = True
            press.refuse(self.ui_manager, field.rect)
            if not runtime_globals.IS_ANDROID and field is not self._focused():
                # back to the field to mend it (not on a phone: its keyboard
                # would open over the message); the field's focus callback
                # clears the message, so it is put back after
                message, error_text = self._message, self._error_text
                self.ui_manager.set_focused_component(field)
                self._message, self._error_text = message, error_text

    def _on_verify_submit(self):
        """As the old scene, but not twice: the sixth digit sends the code
        and a phone's Done (or ENTER) right after would send it again, and
        only the newest answer counts."""
        if self._loading:
            return
        LoginFlow._on_verify_submit(self)

    def _on_link_submit(self):
        if self._loading:
            return
        LoginFlow._on_link_submit(self)

    def _on_code_expired(self):
        LoginFlow._on_code_expired(self)
        self._show_note("The code expired: RESEND for a new one")

    def _on_verify_response(self, result):
        """As the old scene; a wrong code also shakes and empties the boxes."""
        LoginFlow._on_verify_response(self, result)
        success, message = result
        if not success and message not in (TIMED_OUT, LOGIN_UNCONFIRMED) and self.code_entry is not None:
            self.code_entry.reset()
            self.code_entry.frame_error = True
            press.refuse(self.ui_manager, self.code_entry.rect)
            self.ui_manager.master_ui_dirty = True

    def _on_link_response(self, result):
        LoginFlow._on_link_response(self, result)
        if not (isinstance(result, tuple) and result and result[0]) and self.code_entry is not None \
                and self.phase == "link_device":
            self.code_entry.frame_error = True
            self.code_entry.needs_redraw = True
            press.refuse(self.ui_manager, self.code_entry.rect)

    def _on_connection(self, text):
        """The connection check (first run only) answered."""
        if text == UNREACHABLE:
            self._message = (WORDING[UNREACHABLE], tuple(NOTE_COLOR))

    def _go_back(self):
        """Where the old Back went (the setup's mode choice on a first run
        without one, else the Shop); a first run in Progress Mode cannot
        leave but by FREE MODE."""
        if self._mandatory and not omninet_service.is_logged_in():
            self._show_error("Login required. Use 'Change to Free Play' to exit.")
            return
        LoginFlow._go_back(self)

    def _complete_login(self):
        """OK! for a moment first (owner, 2026-11-20), then the old scene's
        hand-over: the player id, the save, the coins, the sync, the next
        scene."""
        if self._ok_at is None:
            self._ok_at = pygame.time.get_ticks()
            self._login_completed = True
            self._clear_ui()
            # a wrong code's shake still running would dim the OK! where the
            # boxes were
            effects = getattr(self.ui_manager, "_press_effects", None)
            if effects:
                effects[:] = [e for e in effects if e.kind != "refuse"]
            self.phase = "done"
            name = omninet_service.get_username() if hasattr(omninet_service, "get_username") else ""
            self._ok_name = name or self._nickname or "Tamer"
            self._message = (f"Signed in as {self._ok_name}", OK_COLOR)
            self._sync_frame()
            return
        LoginFlow._complete_login(self)

    def _next_field(self, field):
        """OK / ENTER in a field: the next field; the last one sends."""
        order = [f for f in (self.inp_nickname, self.inp_email, self.inp_password) if f is not None]
        if field in order and order.index(field) < len(order) - 1:
            runtime_globals.game_sound.play("menu")
            self.ui_manager.set_focused_component(order[order.index(field) + 1])
            return
        self._submit()

    def _submit(self):
        """Send the form (its button takes the focus: the keyboard closes and
        the wait shows in the description bar)."""
        if self._loading or self.submit_button is None:
            return
        if self.phase in ("login", "create_account") and self.submit_button.focusable:
            self.ui_manager.set_focused_component(self.submit_button)
        {"login": self._on_login_submit, "create_account": self._on_create_account_submit,
         "link_device": self._on_link_submit, "verify": self._on_verify_submit}.get(self.phase, lambda: None)()

    # =================================================================== the tabs
    def _pick_tab(self, index):
        """A click or a tap on a tab."""
        self._open_tab(index)

    def _open_tab(self, index):
        if index == self._tab and self.phase in ("login", "create_account", "link_device"):
            return
        if self.phase in ("verify", "done"):
            press.refuse(self.ui_manager, self.tabs.screen_rect(index))
            runtime_globals.game_sound.play("cancel")
            return
        if self._loading:
            self._drop_pending()           # as the old Cancel: the answer is for a form left
        runtime_globals.game_sound.play("menu")
        self._tab = index
        self._build_menu()

    def _turn_tab(self, step):
        self._open_tab((self._tab + step) % len(TABS))

    # =================================================================== leaving
    def on_back(self):
        """BACK and B: from the code, the form it came from (a request on its
        way is dropped, as the old Cancel); from a form, leave."""
        if self.phase == "done":
            return
        if self.phase == "verify" or self._loading:
            runtime_globals.game_sound.play("cancel")
            self._drop_pending()
            self._build_menu()
            return
        self._go_back()

    def on_exit(self):
        if self.phase == "done":
            return
        self._drop_pending()
        self._go_back()

    def _sync_frame(self):
        shown = self.phase == "verify"
        button = self.back_button
        if button is not None and (button.visible, button.focusable) != (shown, shown):
            button.visible = button.focusable = shown
            self.ui_manager.master_ui_dirty = True

    # =================================================================== the loop
    def update(self):
        self.window_background.update()
        LoginFlow.update(self)          # the UI, the request's answer, the code's timer
        if self._ok_at is not None and not self._routed \
                and pygame.time.get_ticks() - self._ok_at >= OK_SECONDS * 1000:
            self._routed = True
            LoginFlow._complete_login(self)
            return
        self._sync_frame()
        self._apply_lift()
        self.plate.set_key((self.phase, self._lift, getattr(self, "_verify_seconds", 0),
                            self._conn_label.text if self._conn_label else None,
                            self._ok_frame(), tuple(self._texts)))
        self._show_description()

    def _ok_frame(self):
        if self._ok_at is None:
            return None
        return min(4, (pygame.time.get_ticks() - self._ok_at) // 150)

    def _show_description(self):
        bar = self.description_bar
        if not bar:
            return
        if self._message:
            text, color = self._message
            if bar.text_color != color:
                bar.text_color = color
                bar.needs_redraw = True
            bar.set_text(text)
            return
        if bar.text_color is not None:
            bar.text_color = None
            bar.needs_redraw = True
        super()._show_description()

    def _keyboard_top(self):
        """The on-screen keyboard's top (1x) while one shows, else None."""
        if runtime_globals.IS_ANDROID or not runtime_globals.use_virtual_keyboard():
            return None
        focused = self._focused()
        if isinstance(focused, (TextInput, CodeEntry)) and focused.frame_style and focused.focused:
            return frame_fields.BOTTOM - focused.VK_HEIGHT
        return None

    def _apply_lift(self):
        """The plate slides up (8 px a frame) until the field being typed is
        above the keyboard; what would rise under the frame's header hides."""
        top = self._keyboard_top()
        target = 0
        focused = self._focused()
        if top is not None and focused in self._base:
            bottom = self._base[focused][1] + (focused.base_rect or focused.rect).height
            target = max(0, bottom + 4 - top)
        if target == self._lift:
            return
        step = 8
        self._lift = min(target, self._lift + step) if target > self._lift else max(target, self._lift - step)
        for comp, (x, y) in self._base.items():
            comp.set_position(x, y - self._lift)
            comp.visible = y - self._lift >= 26
        self.tabs.visible = self._lift == 0
        self.ui_manager.master_ui_dirty = True

    def paint_plate(self, canvas, P):
        """The plate and its words, at 1x on the content's canvas (y 24)."""
        oy = 24 + self._lift
        kit.plate(canvas, (PLATE[0], PLATE[1] - oy, PLATE[2], PLATE[3]), P)
        for text, x, y, role, align in self._texts:
            kit.T(canvas, text, x, y - oy, P.get(role, P["dim"]), align, maxw=212)
        if self.phase == "verify":
            seconds = getattr(self, "_verify_seconds", 0)
            color = P["title"] if seconds > 0 else P["error"]
            kit.bar(canvas, 60, 131 - oy, 90, 3, seconds / 300.0, P, color)
            kit.L(canvas, f"{seconds // 60}:{seconds % 60:02d}", 180, 128 - oy, color, "r")
        if self._conn_label is not None and self.phase in ("login", "create_account", "link_device"):
            text = self._conn_label.text
            if text == UNREACHABLE:
                dot, word = P["error"], "OMNINET UNREACHABLE"
            elif text:
                dot, word = P["dim"], "CHECKING OMNINET..."
            else:
                dot, word = OK_COLOR, "OMNINET ONLINE"
            canvas.fill(dot, (98, 201 - oy, 4, 4))
            kit.T(canvas, word, 106, 200 - oy, P["dim"])
        if self.phase == "done":
            self._paint_ok(canvas, P, PLATE[1] - oy)

    def _paint_ok(self, canvas, P, top):
        """OK! in the LCD dots, then who signed in."""
        frame = self._ok_frame() or 0
        dot = 4 if frame >= 1 else 3
        word = frame_fields.lcd_caps("OK!")
        kit.L(canvas, word, 120, top + 44 - (5 * dot) // 2 - 2 * dot, OK_COLOR, "c", dot)
        if frame >= 2:
            kit.T(canvas, "SIGNED IN AS", 120, top + 84, P["dim"], "c")
            kit.T(canvas, getattr(self, "_ok_name", ""), 120, top + 98, P["title"], "c", maxw=200)

    def draw(self, surface):
        BaseScene.draw(self, surface)
        # The on-screen keyboard of the field being typed (not on Android:
        # the phone's own opens there)
        if not runtime_globals.IS_ANDROID:
            focused = self._focused()
            if isinstance(focused, (TextInput, CodeEntry)) and focused.visible:
                focused.draw_keyboard_overlay(surface)

    # =================================================================== input
    def _column(self):
        """The form top to bottom, as UP / DOWN walk it (the shared
        navigation went from SIGN IN straight up to EXIT); RESEND stands
        beside VERIFY (LEFT / RIGHT)."""
        if self.phase == "verify":
            items = [self.code_entry, self.submit_button]
        else:
            items = [self.inp_nickname, self.inp_email, self.inp_password, self.code_entry,
                     self.submit_button, self.free_button]
        return [c for c in items if c is not None and c.visible]

    def _column_step(self, focused, step):
        """UP / DOWN in the form: a field takes the key first (its keyboard's
        rows, a code's digits), then the next control in the column; above
        the column, the frame's BACK / EXIT."""
        header = [b for b in (self.back_button, self.exit_button) if b is not None and b.visible]
        column = self._column()
        if focused in header:
            if step > 0 and column:
                self.ui_manager.set_focused_component(column[0])
                runtime_globals.game_sound.play("menu")
                return True
            return False
        here = self.submit_button if focused is self.resend_button else focused
        if here not in column:
            return False
        if isinstance(focused, (TextInput, CodeEntry)) and focused.handle_event(("UP" if step < 0 else "DOWN", None)):
            return True
        index = column.index(here) + step
        if index >= len(column):
            return True
        target = column[index] if index >= 0 else (header[0] if header else None)
        if target is not None:
            self.ui_manager.set_focused_component(target)
            runtime_globals.game_sound.play("menu")
        return True

    def handle_event(self, event):
        """The player's input. An error or a note is about what was focused:
        it goes when the player moves the focus on (not when a wait or an
        answer moves it)."""
        before = self._focused()
        handled = self._route(event)
        if self._focused() is not before and not self._loading and self._message \
                and self._message[1] not in (None, OK_COLOR):
            self._message = None
        return handled

    def _route(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            # A real keyboard's keys (and the phone's) go to the focused field
            if hasattr(event, "type") and self.phase != "done":
                focused = self._focused()
                if isinstance(focused, (TextInput, CodeEntry)):
                    return focused.handle_event(event)
            return False
        if self.phase == "done":
            return True                    # OK! for a moment
        event_type, event_data = event
        focused = self._focused()
        typing = isinstance(focused, (TextInput, CodeEntry))
        on_screen = typing and runtime_globals.use_virtual_keyboard() and not runtime_globals.IS_ANDROID

        if event_type in ("B", "CANCEL"):
            # On the on-screen keyboard B deletes while there is text; on an
            # empty field it closes the keyboard (the form's button takes the
            # focus); then B is BACK / EXIT
            if on_screen and isinstance(focused, TextInput):
                if focused.get_text():
                    return self.ui_manager.handle_event(("B", event_data))
                if self.submit_button is not None and self.submit_button.visible:
                    runtime_globals.game_sound.play("cancel")
                    self.ui_manager.set_focused_component(self.submit_button)
                    return True
            button = self.back_button if (self.back_button is not None and self.back_button.visible) \
                else self.exit_button
            if button is not None and button.enabled:
                button.activate()
            return True

        if event_type == "SELECT" and self.phase in ("login", "create_account"):
            order = [f for f in (self.inp_nickname, self.inp_email, self.inp_password) if f is not None]
            index = order.index(focused) + 1 if focused in order else 0
            self.ui_manager.set_focused_component(order[index % len(order)])
            runtime_globals.game_sound.play("menu")
            return True

        if event_type in ("L", "R"):
            # Left Shift is R on a keyboard: not while typing on one
            if not typing or on_screen:
                self._turn_tab(-1 if event_type == "L" else 1)
            return True

        if event_type == "MOUSE_MOTION":
            self.ui_manager.handle_event(event)
            return False

        # A click or a tap on the on-screen keyboard first
        if event_type == "LCLICK" and event_data and "pos" in event_data and on_screen:
            screen = self.ui_manager.get_scaled_resolution()
            if focused.handle_keyboard_click(event_data["pos"], screen):
                return True

        if event_type in ("UP", "DOWN") and self._column_step(focused, -1 if event_type == "UP" else 1):
            return True

        if self.ui_manager.handle_event(event):
            return True

        # The arrows past the form's edge: the code's buttons, or the tabs
        if event_type in ("LEFT", "RIGHT"):
            if focused is self.code_entry and self.code_entry is not None:
                target = self.resend_button if event_type == "LEFT" else self.submit_button
                if target is not None and target.visible:
                    self.ui_manager.set_focused_component(target)
                    runtime_globals.game_sound.play("menu")
                return True
            if self.phase in ("login", "create_account", "link_device") and not self._loading \
                    and focused in self._column():
                self._turn_tab(-1 if event_type == "LEFT" else 1)
                return True
        if event_type == "START":
            self._submit()
            return True
        return False
