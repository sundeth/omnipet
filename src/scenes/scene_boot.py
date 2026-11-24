"""Scene Boot
Initial boot scene responsible for setting up the game start.
Shows the Omnipet logo, plays optional sounds, then routes to the
appropriate scene based on game state.

Navigation flow:
    1. No game mode preference → SceneSetup (first-time setup)
    2. Setup flags active → SceneSetup (incomplete setup)
    3. Progress Mode + device key → validate with server; fail → SceneError
    4. No modules + no internet → SceneError
    5. Otherwise → route_to_next_scene (tutorial → game → freezer → egg)
"""

import datetime
import os
import pygame
import socket
import threading

from ui.windows.window_background import WindowBackground
from core import game_globals, runtime_globals
import core.constants as constants
from utils.data_compat import availability as read_availability
from utils.module_utils import get_module
from utils.pet_utils import fix_positions_for_current_resolution
from utils.asset_utils import image_load
from utils.pygame_utils import blit_with_cache, rle_accelerate
from utils.scene_utils import change_scene
from utils import navigation_utils

#: The logo at the game's base size, each block of the 960 px file its
#: commonest colour (utilities/claude/build_logo_240_20261121.py): the file is
#: not on a clean grid, so reducing it directly loses detail or blurs it.
LOGO_240_PATH = "assets/brand/omnipet_logo_240.png"
#: The status band along the bottom (1x): the frame's description bar, and a
#: progress line on top of it while the sprites update.
BAND_HEIGHT = 13
BAND_PROGRESS = 2
#: How far the logo stands above the middle, clear of the band (1x).
LOGO_LIFT = 8

#: The error when no module is installed and the Shop cannot be reached. A
#: lets the player try again once connected or after installing a module by
#: hand; the screen had no way out but restarting the game.
NO_MODULE_ERROR = dict(
    message="NO MODULE DETECTED",
    bottom_message="Connect to the internet or install a module.",
    action_a=("boot", "Retry"),
)


def check_internet_connection(timeout: float = 2.0) -> bool:
    """
    Check if there is an active internet connection.
    
    Args:
        timeout: Connection timeout in seconds.
        
    Returns:
        True if internet is available, False otherwise.
    """
    # Google's DNS server, then Cloudflare's. The timeout is this probe's
    # own: socket.setdefaulttimeout() gave every later socket of the process
    # (any request without a timeout of its own) a 2 s limit.
    for host in ("8.8.8.8", "1.1.1.1"):
        try:
            socket.create_connection((host, 53), timeout=timeout).close()
            return True
        except OSError:
            continue
    return False


#=====================================================================
# SceneBoot
#=====================================================================
class SceneBoot:
    """
    Boot scene for the Virtual Pet game.
    Shows background while initializing the next scene.
    """

    def __init__(self) -> None:
        """
        Initializes the boot scene with a temporary timer.
        """
        self.background = WindowBackground(True)
        self.band_scale = max(1, int(runtime_globals.UI_SCALE))
        self.logo = self._load_logo()
        self.logo_pos = self.logo.get_rect(center=(
            runtime_globals.SCREEN_WIDTH // 2,
            runtime_globals.SCREEN_HEIGHT // 2 - LOGO_LIFT * self.band_scale)).topleft
        self._band = None           # (what it shows, its picture)
        self._band_palette = None

        self.boot_timer = int(120 * (game_globals.configuration.frame_rate / 30))
        self.f12_press_count = 0  # Track F12 presses for debug toggle

        # Sprite-database sync state (background thread updates these).
        self._sync_active = False
        self._sync_current = ""
        self._sync_name = ""        # the module being checked
        self._sync_index = 0        # how many modules are done
        self._sync_count = 0
        self._sync_part = 0.0       # how far into the current module
        self._sync_thread = None
        self._sync_skipped = False  # Set when the user skips the sync wait
        self._sync_abort = False    # Cooperative stop flag for the worker
        self._sync_started_ms = 0
        # Hard cap on how long boot waits for the sprite DB.  A slow/hanging
        # server (responsive enough to pass the availability probe but then
        # stalling on sprite requests) must never freeze the boot screen — we
        # give up after this and continue (sprites just aren't refreshed).
        self._sync_max_ms = 12000

        # Progress Mode account check: its requests run in a worker, one step
        # at a time ("validate", then "sync"), and update() goes on when each
        # answers. On the main thread they froze this screen for as long as
        # Omninet took: three requests in a row for a player far from it.
        self._progress_phase = None
        self._progress_result = None
        self._progress_started_ms = 0

        # Eagerly load sound effects now that the Android environment
        # (IS_ANDROID / APP_ROOT) is configured.  GameSound was
        # instantiated when runtime_globals was first imported — too
        # early to safely resolve paths on Android — so we defer the
        # preload to here.  No-op on subsequent boot scene re-entries.
        try:
            runtime_globals.game_sound.load_sounds()
        except Exception as exc:
            runtime_globals.game_console.log(
                f"[SceneBoot] sound preload failed: {exc}")

        # Kick off the sprite-database sync for all installed modules. Runs in
        # the background; the scene shows progress and waits for it to finish
        # before transitioning. Skipped entirely if the DB / internet is down.
        self._start_sprite_sync()

        runtime_globals.game_console.log("[SceneBoot] Initialized")

    @staticmethod
    def _load_logo() -> pygame.Surface:
        """The logo fitted to the screen's shorter side at a whole multiple:
        of the 960 px file on a screen that large, else of its 240 px
        reduction. Encoded: on the Pi, blending a 240 px alpha picture costs
        about 17 ms, and this one is drawn every frame."""
        side = min(runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT)
        picture = None
        if side >= 960:
            art = image_load(constants.OMNIPET_LOGO_PATH).convert_alpha()
            whole = side // art.get_width()
            picture = pygame.transform.scale(art, (art.get_width() * whole, art.get_height() * whole))
        elif side >= 240:
            try:
                art = image_load(LOGO_240_PATH).convert_alpha()
                whole = side // art.get_width()
                picture = pygame.transform.scale(art, (art.get_width() * whole, art.get_height() * whole))
            except (pygame.error, OSError) as exc:
                runtime_globals.game_console.log(f"[SceneBoot] {LOGO_240_PATH}: {exc}")
        if picture is None:
            art = image_load(constants.OMNIPET_LOGO_PATH).convert_alpha()
            picture = pygame.transform.smoothscale(art, (side, side))
        return rle_accelerate(picture)

    @staticmethod
    def _sprite_sync_marker_path() -> str:
        """Path of the file recording the last completed sprite-sync date."""
        from core import game_globals
        return os.path.join(game_globals._get_base_save_dir(), "sprite_sync.date")

    def _sprite_synced_today(self) -> bool:
        try:
            with open(self._sprite_sync_marker_path(), "r") as f:
                return f.read().strip() == datetime.date.today().isoformat()
        except Exception:
            return False

    def _record_sprite_sync_done(self) -> None:
        try:
            with open(self._sprite_sync_marker_path(), "w") as f:
                f.write(datetime.date.today().isoformat())
        except Exception as exc:
            runtime_globals.game_console.log(
                f"[SceneBoot] could not record sprite sync date: {exc}")

    def _start_sprite_sync(self) -> None:
        """Start the background sprite-database update for every module.

        Runs at most once per calendar day: a completed pass writes a marker
        file, and later boots on the same day skip the sync entirely (no
        availability probe, no wait). Aborted/offline runs don't write the
        marker, so the next boot retries.
        """
        modules = list(runtime_globals.game_modules.values()) if runtime_globals.game_modules else []
        if not modules:
            return
        if self._sprite_synced_today():
            runtime_globals.game_console.log(
                "[SceneBoot] Sprite database already checked today; skipping")
            return

        self._sync_active = True
        self._sync_started_ms = pygame.time.get_ticks()

        def worker():
            completed = False
            try:
                from services.sprite_sync_service import sprite_sync_service
                # Quick availability probe (short timeout); if the database is
                # offline/unreachable we skip the sync entirely rather than
                # stalling on it.
                if not sprite_sync_service.is_available():
                    runtime_globals.game_console.log(
                        "[SceneBoot] Sprite database unavailable; skipping sync")
                    return
                def progress(text, done=None, total=None):
                    # Boot shows several modules in a row, so the module name
                    # the service prefixes is worth keeping; the count is what
                    # the shop's single-module view spends instead.
                    if total:
                        self._sync_current = f"{text} ({done * 100 // total}%)"
                        self._sync_part = done / total
                    else:
                        self._sync_current = text

                completed = True
                self._sync_count = len(modules)
                for number, module in enumerate(modules):
                    # Stop promptly once boot has given up waiting (slow server).
                    if self._sync_abort:
                        runtime_globals.game_console.log(
                            "[SceneBoot] Sprite sync aborted (boot continued)")
                        completed = False
                        break
                    name = getattr(module, "name", "")
                    self._sync_name, self._sync_index, self._sync_part = name, number, 0.0
                    self._sync_current = f"{name}: checking..."
                    try:
                        n = sprite_sync_service.update_module(module, progress_cb=progress)
                        if n:
                            runtime_globals.game_console.log(
                                f"[SceneBoot] {name}: {n} sprite(s) updated")
                    except Exception as e:
                        runtime_globals.game_console.log(
                            f"[SceneBoot] sync error for {name}: {e}")
            except Exception as e:
                completed = False
                runtime_globals.game_console.log(f"[SceneBoot] sprite sync failed: {e}")
            finally:
                if completed:
                    self._record_sprite_sync_done()
                self._sync_active = False

        self._sync_thread = threading.Thread(target=worker, daemon=True)
        self._sync_thread.start()

    def update(self) -> None:
        """
        Updates the boot scene, transitioning to the appropriate next scene after the timer expires.
        """
        self.boot_timer -= 1

        if self._progress_phase is not None:
            self._poll_progress_mode()
            return

        # Hold the boot scene while the sprite database is being updated,
        # unless the user chose to skip the wait.
        if self._sync_active and not self._sync_skipped:
            # Bail out if the sync has run past its cap — a slow/hanging server
            # must not freeze boot.  We tell the worker to stop and continue;
            # if the game server is also down, _validate_progress_mode will
            # surface the error screen (with a switch-to-Free-Mode option).
            if pygame.time.get_ticks() - self._sync_started_ms > self._sync_max_ms:
                runtime_globals.game_console.log(
                    "[SceneBoot] Sprite sync exceeded time budget; continuing")
                self._sync_abort = True
                self._sync_skipped = True
            else:
                return

        if self.boot_timer <= 0:
            self.transition_to_next_scene()

    def draw(self, surface: pygame.Surface) -> None:
        """
        Draws the boot background + logo, plus the sprite-update status below it
        while syncing.
        """
        self.background.draw(surface)
        blit_with_cache(surface, self.logo, self.logo_pos)
        if self._sync_active:
            self._draw_sync_status(surface)
        elif self._progress_phase is not None:
            self._draw_progress_status(surface)

    def _draw_progress_status(self, surface: pygame.Surface) -> None:
        """'Connecting to Omninet' and the seconds waited, in the band."""
        waited = (pygame.time.get_ticks() - self._progress_started_ms) // 1000
        text = "Connecting to Omninet..." if waited < 10 else "Omninet is slow..."
        if waited >= 3:
            text += f" {waited}s"
        self._draw_band(surface, text)

    def _draw_sync_status(self, surface: pygame.Surface) -> None:
        """The module being updated, how far the update is, and the skip."""
        name = self._sync_name
        text = f"Updating {name}" if name else "Updating sprites..."
        part = None
        if self._sync_count:
            part = min(1.0, (self._sync_index + self._sync_part) / self._sync_count)
        self._draw_band(surface, text, part, "ANY: SKIP")

    def _draw_band(self, surface: pygame.Surface, text: str, part=None, hint: str = "") -> None:
        """The description bar's look along the bottom, composed at 1x and
        scaled whole; rebuilt only when what it shows changes."""
        scale = self.band_scale
        width = -(-runtime_globals.SCREEN_WIDTH // scale)
        filled = None if part is None else int(width * part)
        key = (text, filled, hint)
        if self._band is None or self._band[0] != key:
            from ui import library_kit as kit
            from ui.scene_palette import scene_palette
            from ui.ui_manager import UIManager
            if self._band_palette is None:
                self._band_palette = scene_palette("BLUE", UIManager("BLUE").get_theme_colors())
            palette = self._band_palette
            top = BAND_PROGRESS if filled is not None else 0
            picture = pygame.Surface((width, BAND_HEIGHT + top))
            picture.fill(palette["panel"])
            if filled is not None:
                picture.fill(palette["panel_shadow"], (0, 0, width, BAND_PROGRESS))
                picture.fill(palette["title"], (0, 0, filled, BAND_PROGRESS))
            picture.fill(palette["line"], (0, top, width, 1))
            room = width - 6
            if hint:
                room -= kit.T(picture, hint, width - 3, top + 4, palette["icon"], align="r") + 6
            kit.T(picture, text, 3, top + 4, palette["title"], maxw=room)
            if scale > 1:
                picture = pygame.transform.scale(picture, (picture.get_width() * scale, picture.get_height() * scale))
            self._band = (key, picture)
        picture = self._band[1]
        surface.blit(picture, (0, runtime_globals.SCREEN_HEIGHT - picture.get_height()))

    def handle_event(self, event) -> None:
        """Handle key press events. A/B/START/LCLICK skips boot. F12 x3 toggles debug."""

        event_type, event_data = event

        if event_type in ["A", "B", "START", "LCLICK"]:
            runtime_globals.game_sound.play("menu")
            if self._sync_active and not self._sync_skipped:
                self._sync_skipped = True
                runtime_globals.game_console.log("[SceneBoot] Skipped sprite database update")
            runtime_globals.game_console.log("[SceneBoot] Skipped boot timer")
            self.boot_timer = 0
        elif event_type == "F12":
            self.f12_press_count += 1
            runtime_globals.game_console.log(f"[SceneBoot] F12 pressed ({self.f12_press_count}/3)")
            if self.f12_press_count >= 3:
                game_globals.configuration.debug_mode = not game_globals.configuration.debug_mode
                status = "enabled" if game_globals.configuration.debug_mode else "disabled"
                runtime_globals.game_sound.play("attack_fail")
                runtime_globals.game_console.log(f"[SceneBoot] Debug mode {status}")
                self.f12_press_count = 0

    def transition_to_next_scene(self) -> None:
        """Route to the appropriate next scene based on game state.

        Priority:
            1. No game mode → setup
            2. Setup flags → setup
            3. Progress Mode + device key → validate on server
            4. No modules + no internet → error
            5. Refresh pets → route_to_next_scene
        """
        # 1. No game mode chosen yet → first-time setup
        if not game_globals.has_game_mode_preference():
            change_scene("setup")
            runtime_globals.game_console.log("[SceneBoot] → Setup (no game mode)")
            return

        # 2. Setup flags still pending (input or graphics)
        if game_globals.setup_input or game_globals.setup_graphics:
            change_scene("setup")
            runtime_globals.game_console.log("[SceneBoot] → Setup (setup flags)")
            return

        # 3. Progress Mode: validate device credentials with server
        if game_globals.is_progress_mode() and navigation_utils.has_device_key():
            self._validate_progress_mode()
            return

        # 4. No modules + no internet → error
        if not navigation_utils.has_modules_installed():
            if not check_internet_connection():
                from scenes.scene_error import SceneError
                SceneError.set_error(**NO_MODULE_ERROR)
                change_scene("error")
                runtime_globals.game_console.log("[SceneBoot] → Error (no modules, no internet)")
                return

        # 5. Refresh pets and route to next scene
        self._refresh_pets()
        navigation_utils.route_to_next_scene(check_tutorial=True)

    def _validate_progress_mode(self) -> None:
        """Validate server credentials for Progress Mode.

        The request runs in a worker; _poll_progress_mode goes on with
        _on_device_validated when it answers.
        On success, syncs player_id and continues to normal routing.
        On failure, shows SceneError with retry / switch-to-free-mode options.
        """
        from services.omninet_service import omninet_service

        runtime_globals.game_console.log("[SceneBoot] Validating device credentials")
        self._progress_started_ms = pygame.time.get_ticks()
        self._run_progress_step("validate", omninet_service.validate_device)

    def _run_progress_step(self, phase, func) -> None:
        """Run *func* in a worker; update() hands its result on."""
        self._progress_phase = phase
        self._progress_result = None

        def worker():
            try:
                result = func()
            except Exception as exc:
                runtime_globals.game_console.log(f"[SceneBoot] {phase} failed: {exc}")
                result = None
            self._progress_result = (result,)

        threading.Thread(target=worker, daemon=True).start()

    def _poll_progress_mode(self) -> None:
        """Main thread: go on from a finished account-check step."""
        if self._progress_result is None:
            return
        (result,) = self._progress_result
        phase = self._progress_phase
        self._progress_phase = None
        if phase == "validate":
            self._on_device_validated(result or (False, "Omninet request failed, try again later", None))
        else:
            self._on_account_synced(bool(result))

    def _on_device_validated(self, result) -> None:
        from services.omninet_service import omninet_service

        success, message, user_info = result

        if success:
            # Sync player_id into game_globals (server may have refreshed it)
            server_id = omninet_service.get_player_id()
            if server_id:
                game_globals.set_player_id(server_id)
            # A refreshed player id, or one the cache did not hold at start,
            # is another save folder than the one loaded: load it, since
            # saving never writes one folder's state into another.
            if not game_globals.holds_save_dir():
                from utils import display_utils
                display_utils.load_preserving_display()
            runtime_globals.game_console.log("[SceneBoot] Server validation OK")

            # Reconcile coins / purchases / installed-module names with the
            # server so routing recognises modules the player owns (otherwise a
            # no-pets load wrongly bounces to the shop). After the load above,
            # which would replace them; in a worker, like the validation.
            def sync():
                try:
                    from utils.module_utils import sync_account_data
                    sync_account_data(download_missing=False)
                except Exception as exc:
                    runtime_globals.game_console.log(
                        f"[SceneBoot] account sync failed: {exc}")
                # Still check modules
                return navigation_utils.has_modules_installed() or check_internet_connection()

            self._run_progress_step("sync", sync)
        else:
            runtime_globals.game_console.log(
                f"[SceneBoot] Server validation failed: {message}")
            from scenes.scene_error import SceneError
            SceneError.set_error(
                message=f"SERVER: {message}",
                action_a=("boot", "Retry"),
                action_b=("switch_free", "Free Mode"),
            )
            change_scene("error")

    def _on_account_synced(self, can_continue: bool) -> None:
        """The account is reconciled: route on (fetching any owned module
        missing locally in the background, so boot isn't blocked)."""
        try:
            from utils.module_utils import sync_owned_modules
            threading.Thread(
                target=lambda: sync_owned_modules(download_missing=True),
                daemon=True).start()
        except Exception as exc:
            runtime_globals.game_console.log(
                f"[SceneBoot] account sync failed: {exc}")

        if not can_continue:
            from scenes.scene_error import SceneError
            SceneError.set_error(**NO_MODULE_ERROR)
            change_scene("error")
            return

        self._refresh_pets()
        navigation_utils.route_to_next_scene(check_tutorial=True)

    def _refresh_pets(self) -> None:
        """Refresh pet data from modules before entering the game scene.

        Reloads evolution data and states, then re-places pets and poops so
        their (absolute pixel) positions are consistent with the current render
        resolution — important when a save written at another resolution is
        loaded (e.g. after a game-mode switch).
        """
        for pet in game_globals.pet_list:
            module = get_module(pet.module)
            pet_data = module.get_monster(pet.name, pet.version)
            if pet_data:
                pet.evolve = pet_data.get("evolve", [])
                pet.temp_evolve = pet_data.get("temporary-evolution") or []
                pet.availability = read_availability(pet_data)
            if pet.state not in ["dead", "hatch", "nap"]:
                pet.set_state("idle")
            pet.patch()
        # Re-place pets (resting Y depends on scale) + scale poops from the
        # resolution the save was written at to the current one.  Runs even
        # with no pets so stray poops are still corrected.
        fix_positions_for_current_resolution()
