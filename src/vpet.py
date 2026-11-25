"""
Virtual Pet - Game Logic
Handles the Virtual Pet game logic, scene management, and game state.
Display and audio initialization is handled by main.py
"""

import pygame
import time

# Scenes
from core import game_globals, runtime_globals
from input.system_stats import get_system_stats
from utils.module_utils import load_modules
from utils.pygame_utils import blit_with_cache, load_misc_sprites
from utils.asset_utils import image_load
from scenes.scene_away_evolutions import SceneAwayEvolutions
from scenes.scene_battle import SceneBattle
from scenes.scene_battle_pvp import SceneBattlePvP
from scenes.scene_boot import SceneBoot
from scenes.scene_shop import SceneShop
from scenes.scene_eggselection import SceneEggSelection
from scenes.scene_evolution import SceneEvolution
from scenes.scene_codes import SceneCodes
from scenes.scene_library import (SceneLibrary, SceneLibraryCards, SceneLibraryDigidex, SceneLibrarySecrets,
                                  SceneLibraryFreezer, SceneLibrarySettings)
from scenes.scene_setup import SceneSetup
from scenes.scene_tutorial import SceneTutorial
from scenes.scene_error import SceneError
from scenes.scene_login import SceneLogin
from scenes.scene_sleep import SceneSleep
from scenes.scene_healing import SceneHealing
from scenes.scene_status import SceneStatus
from scenes.scene_maingame import SceneMainGame
from scenes.scene_inventory import SceneInventory
from scenes.scene_training import SceneTraining
from scenes.scene_debug import SceneDebug

from core.version import VERSION

runtime_globals.VERSION = VERSION

# Global timing variable for system stats updates
last_stats_update = time.time()
cached_stats = get_system_stats()  # Initialize with actual values


class VirtualPetGame:
    """
    Main Virtual Pet Game class.
    Handles scene management, updating, drawing, and event handling.
    """

    def __init__(self) -> None:
        runtime_globals.misc_sprites = load_misc_sprites()
        load_modules()
        # Only load save data if game mode preference exists;
        # otherwise setup scene will handle mode selection first.
        if game_globals.load_game_mode_preference():
            # For Progress Mode, load the cached player ID from omninet
            # credentials so get_save_dir() returns the correct folder.
            if game_globals.is_progress_mode():
                game_globals.load_player_id()
            # Migrate legacy save folder structure (Type0→Default, Type1→<player_id>)
            game_globals.migrate_legacy_saves()
            if runtime_globals.IS_ANDROID:
                # The phone's render resolution was settled from the device
                # screen before this point; a save's own display fields
                # describe whatever wrote it, so they are carried across
                # rather than applied.  Desktop wants the saved window size
                # and reconciles it just below.
                from utils import display_utils
                display_utils.load_keeping_device_display()
            else:
                game_globals.load()

        # The window was created at launch with default config (the save wasn't
        # loaded yet); now that the configuration is in, resize the window to
        # the saved size so a restart honours it.  No-op fullscreen / Android.
        if not runtime_globals.IS_ANDROID:
            try:
                from utils import display_utils
                display_utils.reconcile_window_from_config()
            except Exception as exc:
                runtime_globals.game_console.log(
                    f"[VirtualPetGame] window reconcile failed: {exc}")

        # Pet size comes from how many pets are in the party, and the party is
        # only known once the save has been read — the sprites loaded above
        # used the pre-load estimate. Resize them now that both the party and
        # the final window size are settled (a no-op if the estimate was right).
        try:
            from utils.pet_utils import refresh_pet_sizes
            refresh_pet_sizes()
        except Exception as exc:
            runtime_globals.game_console.log(
                f"[VirtualPetGame] pet resize after load failed: {exc}")

        # Take the evolution routes from the modules as they are NOW. A pet
        # keeps the routes it was created with, so without this a module fix
        # can never reach a pet already in the save — updating the module and
        # restarting is how a player repairs one. Only the evolution lists are
        # touched; nothing else about the pet is overwritten.
        try:
            from utils.pet_utils import refresh_pet_evolutions
            n = refresh_pet_evolutions()
            if n:
                runtime_globals.game_console.log(
                    f"[Init] Refreshed evolution data on {n} pet(s) from their modules")
        except Exception as exc:
            runtime_globals.game_console.log(
                f"[VirtualPetGame] evolution refresh failed: {exc}")

        # Reload input mappings after configuration is loaded
        from input.input_manager import reload_input_mappings
        reload_input_mappings(runtime_globals.game_input)

        self.scene = SceneBoot()
        print("[Init] Omnibot initialized with SceneBoot")
        self.rotated = False
        from utils.asset_utils import font_load
        from ui.ui_constants import TEXT_FONT
        self.stat_font = font_load(TEXT_FONT, 16)
        
        # Load mouse pointer sprite (only on desktop)
        self.mouse_pointer = None
        self._mouse_pointer_orig = None
        self._mouse_pointer_size = None
        if not runtime_globals.IS_ANDROID:
            try:
                pointer_path = "assets/system/pointer.png"
                self._mouse_pointer_orig = image_load(pointer_path).convert_alpha()
                self._update_mouse_pointer_scale()
                print(f"[Init] Mouse pointer sprite loaded: {pointer_path}")
            except (pygame.error, FileNotFoundError) as e:
                print(f"[Init] Could not load mouse pointer sprite: {e}")
                self.mouse_pointer = None
        else:
            # Hide mouse cursor on Android
            try:
                pygame.mouse.set_visible(False)
            except Exception:
                pass
        # Clock is now managed by main.py
        if runtime_globals.IS_ANDROID:
            try:
                from plyer import accelerometer # type: ignore
                accelerometer.enable()
                self._accel_enabled = True
                print("[Input] Android accelerometer enabled")
            except Exception as e:
                self._accel_enabled = False
                print("[Input] Failed to enable accelerometer:", e)

    def _update_mouse_pointer_scale(self):
        """Scale the pointer for the current render scale so it stays a
        constant on-screen size.

        The pointer is drawn on the render canvas, which is then scaled to the
        window.  ``16 * UI_SCALE`` canvas pixels works out to a constant
        fraction of the window after that scaling, so the pointer looks the
        same regardless of render resolution (it was previously fixed at the
        startup scale and went tiny at 4x)."""
        if self._mouse_pointer_orig is None:
            return
        size = max(8, int(16 * runtime_globals.UI_SCALE))
        if self._mouse_pointer_size == size and self.mouse_pointer is not None:
            return
        self.mouse_pointer = pygame.transform.scale(
            self._mouse_pointer_orig, (size, size))
        self._mouse_pointer_size = size

    def update(self) -> None:
        """
        Updates the current scene and handles scene transitions if needed.
        """
        self.scene.update()
        # A card pack being opened plays over the scene (ui.card_reveal); one
        # waiting for a scene does not start on a scene being left (the main
        # screen leaving for an evolution's cutscene).
        from ui.card_reveal import REVEAL
        if REVEAL.pending():
            REVEAL.update(None if runtime_globals.game_state_update else type(self.scene).__name__)

        # Poll joystick actions (including analog stick directions)
        #for action in runtime_globals.game_input.get_just_pressed_joystick():
        #    self.scene.handle_event(action)

        if runtime_globals.game_state_update:
            self.change_scene()

        if game_globals.configuration.rotated:
            game_globals.configuration.rotated = False
            self.rotated = not self.rotated

        # Handle shake detection
        # On Raspberry Pi: check I2C accelerometer via shake_detector
        # On Android: poll plyer accelerometer via input_manager
        if runtime_globals.IS_ANDROID:
            shake_action = runtime_globals.game_input.poll_accelerometer()
            if shake_action:
                from input.input_event import create_simple_event
                self.scene.handle_event(create_simple_event(shake_action))
        else:
            if runtime_globals.shake_detector.check_for_shake():
                from input.input_event import create_simple_event
                self.scene.handle_event(create_simple_event("SHAKE"))
            
        # Handle autosave
        game_globals.autosave()

    def draw(self, surface: pygame.Surface, clock: pygame.time.Clock = None) -> None:
        """
        Draws the current scene to the given surface.
        """
        self.scene.draw(surface)
        from ui.card_reveal import REVEAL
        if REVEAL.active:
            REVEAL.draw(surface)

        global last_stats_update, cached_stats

        # Draw debug stats if DEBUG_MODE is enabled and clock is provided
        if game_globals.configuration.show_fps and clock is not None:
            now = time.time()
            if now - last_stats_update >= 3:  # Update stats every 3 seconds
                cached_stats = get_system_stats()
                last_stats_update = now
            draw_system_stats(clock, surface, cached_stats, self.stat_font)

        # Keep the pointer a constant on-screen size as the render scale
        # changes (e.g. after a Render Res change).
        self._update_mouse_pointer_scale()

        # Draw mouse pointer only when in mouse mode AND the cursor is
        # actually over the game window — pygame.mouse.get_focused() is False
        # once the pointer leaves the window, so we stop drawing the icon then.
        if (runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE and
            self.mouse_pointer is not None and pygame.mouse.get_focused()):
            mouse_pos = runtime_globals.game_input.get_mouse_position()
            if mouse_pos != (0, 0):  # Only draw if mouse position is valid
                # Draw pointer slightly offset so the tip points to the actual position
                pointer_x = mouse_pos[0] - 2
                pointer_y = mouse_pos[1] - 2
                # Ensure pointer stays within screen bounds
                #pointer_x = max(0, min(pointer_x, runtime_globals.SCREEN_WIDTH - self.mouse_pointer.get_width()))
                #pointer_y = max(0, min(pointer_y, runtime_globals.SCREEN_HEIGHT - self.mouse_pointer.get_height()))
                blit_with_cache(surface, self.mouse_pointer, (pointer_x, pointer_y))

        if self.rotated:
            rotated_surface = pygame.transform.rotate(surface, 180)  # Rotate only the surface
            surface.blit(rotated_surface, (0, 0))

    def handle_event(self, event: pygame.event.Event) -> None:
        """
        Delegates event handling to the current scene.
        """
        # Special handling for setup scene raw input detection
        if hasattr(self.scene, 'handle_raw_pygame_event'):
            if self.scene.handle_raw_pygame_event(event):
                return  # Setup scene consumed the raw event

        # Physical Backspace must edit a focused text field (delete a char)
        # before the input manager maps it to the game action it's bound to
        # (Backspace → START by default).  The scene only consumes the key
        # when a text component is focused, so gameplay scenes are unaffected
        # and fall through to the normal mapping below.
        # Only offered while a text field has focus: most scenes take input
        # tuples only, and handing them the raw event raised TypeError in 8 of
        # 21 scenes, so START never arrived from the keyboard there.
        # On Android Return can only come from a keyboard (the phone's own:
        # its Enter/Done key), so it goes to the field too: mapped to A it
        # stepped the selected code box instead, and a login code typed and
        # confirmed with Done was sent one higher (135790 as 135791). On
        # other platforms Return may be a handheld's A button.
        field_keys = (pygame.K_BACKSPACE, pygame.K_RETURN) if runtime_globals.IS_ANDROID else (pygame.K_BACKSPACE,)
        if event.type == pygame.KEYDOWN and event.key in field_keys and self._text_field_focused():
            try:
                if self.scene.handle_event(event):
                    return
            except (TypeError, ValueError, AttributeError):
                pass

        input_event = runtime_globals.game_input.process_event(event)

        # The attention sounds are calls for the player — once they respond,
        # whatever they pressed, the call has been answered and the sound has
        # no reason to keep going. Silenced here because this is the one place
        # every player input passes through, whatever the scene.
        # (guarded on sounds_loaded so the first press doesn't trigger the
        # lazy load just to ask whether anything is playing)
        if input_event:
            self._answer_calls()

        # Pass the input event tuple to the scene if we got one
        if input_event:
            if self.dispatch_input(input_event):
                return

        # Forward raw text-input events to the scene so a focused
        # TextInput / CodeEntry can capture physical keyboard input.
        # TEXTINPUT events are always forwarded (printable characters never
        # double as game actions).  KEYDOWN events are only forwarded when
        # the input manager didn't already convert them into a game action,
        # to avoid double-handling things like UP / DOWN.
        if event.type == pygame.TEXTINPUT or (
            event.type == pygame.KEYDOWN and not input_event
        ):
            try:
                self.scene.handle_event(event)
            except Exception:
                pass
        
        # A gamepad's D-pad (a hat), its left stick and its triggers return no
        # action of their own (one hat event can press two directions): what
        # they pressed is handed on here, once each. Joystick buttons are not
        # queued (process_event returned their action above). On Android the
        # axes never press anything (input_manager ignores them there).
        pressed = runtime_globals.game_input.get_just_pressed_joystick()
        if pressed:
            from input.input_event import create_simple_event
            self._answer_calls()
            for action in pressed:
                self.dispatch_input(create_simple_event(action))

    def _answer_calls(self):
        """A player input stops the attention sounds (guarded on
        sounds_loaded so the first press doesn't load them to ask)."""
        if runtime_globals.game_sound.sounds_loaded:
            for _call in ("need_attention", "alarm"):
                if runtime_globals.game_sound.is_playing(_call):
                    runtime_globals.game_sound.stop(_call)

    #: Presses and taps that must answer with a sound (owner rule, 2026-10-13):
    #: "menu" when something was selected or switched, "cancel" when nothing
    #: happened. Pointer motion, scrolling, drags and the debug F-keys are not
    #: presses.
    SOUNDED_INPUTS = frozenset({"UP", "DOWN", "LEFT", "RIGHT", "A", "B", "START", "SELECT",
                                "X", "Y", "L", "R", "LCLICK", "RCLICK"})

    def dispatch_input(self, input_event):
        """Hand an input action to the scene; make sure a press is heard.

        Scenes play their own sounds. When a press reached a scene and nothing
        played, this answers for it: "menu" if the press changed the screen
        (a scene or view switch, focus, a phase or selection), "cancel" if it
        did nothing. A scene running gameplay of its own (a minigame, a
        battle) says so through ``plays_own_input_sounds()`` and is left alone.
        Returns what the scene's handler returned.
        """
        event_type = input_event[0] if isinstance(input_event, tuple) else None
        from ui.card_reveal import REVEAL
        if REVEAL.active:
            # A card pack reveal holds the input until it is done.
            return REVEAL.handle_event(input_event)
        sound = runtime_globals.game_sound
        watch = (event_type in self.SOUNDED_INPUTS
                 and not self._scene_plays_own_input_sounds())
        if watch:
            before_sounds = getattr(sound, "play_requests", 0)
            before_state = self._input_fingerprint()
        handled = self.scene.handle_event(input_event)
        if watch and getattr(sound, "play_requests", 0) == before_sounds:
            changed = self._input_fingerprint() != before_state
            sound.play("menu" if changed else "cancel")
        return handled

    def _text_field_focused(self):
        """Whether a text field (a sticky-focus TextInput / CodeEntry) has focus
        in the scene or its view."""
        scene = self.scene
        for owner in (scene, getattr(scene, "current_view", None)):
            manager = getattr(owner, "ui_manager", None) if owner is not None else None
            components = getattr(manager, "focusable_components", None) or []
            index = getattr(manager, "focused_index", -1)
            if 0 <= index < len(components):
                focused = components[index]
                if getattr(focused, "sticky_focus", False) and getattr(focused, "focused", False):
                    return True
        return False

    def _scene_plays_own_input_sounds(self):
        check = getattr(self.scene, "plays_own_input_sounds", None)
        try:
            return bool(check()) if callable(check) else False
        except Exception:
            return False

    def _input_fingerprint(self):
        """What a press can visibly change: the scene, its view and phase, focus,
        an open menu, the focused component's selection."""
        scene = self.scene
        parts = [id(scene), runtime_globals.game_state_update, runtime_globals.game_state,
                 getattr(runtime_globals, "main_menu_index", None), getattr(runtime_globals, "show_hearts", None)]
        for owner in (scene, getattr(scene, "current_view", None)):
            if owner is None:
                continue
            parts.append(id(owner))
            for attr in ("phase", "mode", "state", "current_view_name", "page", "current_page",
                         "selected_index", "current_index", "selection", "view_focus"):
                value = getattr(owner, attr, None)
                parts.append(value if value is None or isinstance(value, (str, int, float, bool))
                             else id(value))
            manager = getattr(owner, "ui_manager", None)
            if manager is None:
                continue
            menu = getattr(manager, "active_menu", None)
            parts += [getattr(manager, "focused_index", None),
                      id(menu) if menu is not None and getattr(menu, "visible", False) else None,
                      getattr(menu, "selected_index", None) if menu is not None else None]
            focusables = getattr(manager, "focusable_components", [])
            index = getattr(manager, "focused_index", -1)
            if 0 <= index < len(focusables):
                focused = focusables[index]
                for attr in ("selected_index", "active_index", "current_page", "page", "scroll_offset",
                             "value", "checked", "selected", "cursor", "text"):
                    value = getattr(focused, attr, None)
                    if isinstance(value, (str, int, float, bool)):
                        parts.append((attr, value))
        return tuple(parts)

    def change_scene(self) -> None:
        """
        Handles changing the current scene based on runtime_globals.game_state.
        """
        runtime_globals.game_state_update = False
        state = runtime_globals.game_state
        # Android: evolutions while the game was away are offered before the
        # main screen ever draws the evolved pets (scenes.scene_away_evolutions).
        if state == "game" and runtime_globals.away_evolutions:
            state = runtime_globals.game_state = "away_evolutions"

        scene_mapping = {
            # The error screen's Retry, and its switch to Free Mode, start
            # the boot again; without it here they did nothing.
            "boot": SceneBoot,
            "egg": SceneEggSelection,       # UI rework 3.0
            "game": SceneMainGame,
            "settings": SceneLibrarySettings,   # UI rework 3.0: the Library's tabs
            "setup": SceneSetup,
            "tutorial": SceneTutorial,
            "error": SceneError,
            "login": SceneLogin,            # UI rework 3.0
            "status": SceneStatus,          # UI rework 3.0
            "feeding": SceneInventory,
            "training": SceneTraining,      # UI rework 3.0
            "sleepmenu": SceneSleep,
            "healing": SceneHealing,        # UI rework 3.0
            "battle": SceneBattle,          # UI rework 3.0
            "battle_pvp": SceneBattlePvP,
            "shop": SceneShop,              # UI rework 3.0
            "digidex": SceneLibraryDigidex,
            "evolution": SceneEvolution,
            "away_evolutions": SceneAwayEvolutions,
            "freezer": SceneLibraryFreezer,
            "library": SceneLibrary,
            "secrets": SceneLibrarySecrets,     # UI rework 3.0: back from a device's codes
            "codes": SceneCodes,                # UI rework 3.0: a device's codes (from SECRETS)
            "collection": SceneLibraryCards,
            "debug": SceneDebug,
        }

        scene_class = scene_mapping.get(state)
        if scene_class and type(self.scene) is not scene_class:  # Prevent redundant scene switches
            print(f"[Scene] Switching to {scene_class.__name__}")
            if runtime_globals.IS_ANDROID:
                # A text field focused in the scene being left would keep the
                # phone's keyboard open over the next one (after a login, over
                # the game). A field the new scene focuses opens it again.
                try:
                    pygame.key.stop_text_input()
                except Exception:
                    pass
            # The Digimon's size follows who the scene fields: a battle's
            # fighters, elsewhere the party.
            try:
                from utils.pet_utils import set_field_scene
                set_field_scene(state)
            except Exception as exc:
                runtime_globals.game_console.log(f"[Scene] pet resize for {state} failed: {exc}")
            self.scene = scene_class()

    def save(self) -> None:
        """
        Saves the current game state.
        """
        game_globals.save()
        runtime_globals.game_console.log("[VirtualPetGame] Game state saved.")


def main() -> None:
    """
    Main loop of the Virtual Pet game.
    This function is now handled by main.py
    """
    pass


cached_stats_surface = None
last_stats_values = None

def draw_system_stats(clock, surface, stats, font):
    """Efficiently draws FPS, CPU temp, memory, and CPU usage."""
    global cached_stats_surface, last_stats_values

    # Show system stats only when DEBUG_MODE is enabled, but FPS can be shown independently
    show_system_stats = game_globals.configuration.debug_mode
    show_fps_only = game_globals.configuration.show_fps and not game_globals.configuration.debug_mode

    if not show_system_stats and not show_fps_only:
        return

    temp, cpu_usage, memory_usage = stats
    fps = int(clock.get_fps())
    stats_tuple = (fps, temp, cpu_usage, memory_usage, show_system_stats, show_fps_only)

    # Only update cached surface if stats changed or display mode changed
    if cached_stats_surface is None or stats_tuple != last_stats_values:
        surface_height = 60 if show_system_stats else 20
        cached_stats_surface = pygame.Surface((140, surface_height), pygame.SRCALPHA)
        y = 0
        
        # Always show FPS if SHOW_FPS is enabled OR if DEBUG_MODE is enabled
        if game_globals.configuration.show_fps or game_globals.configuration.debug_mode:
            cached_stats_surface.blit(font.render(f"FPS: {fps}", True, (255, 255, 255)), (0, y))
            y += 16
            
        # Only show other system stats if DEBUG_MODE is enabled
        if show_system_stats:
            if temp is not None:
                cached_stats_surface.blit(font.render(f"Temp: {temp:.1f}°C", True, (255, 255, 255)), (0, y))
                y += 16
            if cpu_usage is not None:
                cached_stats_surface.blit(font.render(f"CPU: {cpu_usage:.1f}%", True, (255, 255, 255)), (0, y))
                y += 16
            if memory_usage is not None:
                cached_stats_surface.blit(font.render(f"RAM: {memory_usage:.1f}%", True, (255, 255, 255)), (0, y))
        last_stats_values = stats_tuple

    # Blit the cached stats surface
    blit_with_cache(surface, cached_stats_surface, (4, 64))