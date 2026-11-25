"""
Scene Setup
First-time setup scene for configuring input and graphics settings.

UI rework 3.0 (2026-11-21, system_mockups.py, SETUP): the BLUE frame without
EXIT over the boot screen's background, a rail of the steps and each step's
page (ui.components.setup_board); its buttons are FrameButtons. What each step
does is as it was, but the welcome no longer moves on by itself: it waits for
START or SKIP SETUP.
"""

import pygame
import random
import os
import platform

import threading


def _is_desktop_platform() -> bool:
    """True on Windows / macOS; False on Linux (incl. Pi, Batocera) and Android."""
    if runtime_globals.IS_ANDROID:
        return False
    return platform.system() in ("Windows", "Darwin")

from ui.components.frame_button import FrameButton
from ui.components.setup_board import ModeChooser, SetupBoard
from ui.windows.window_background import WindowBackground
from core import game_globals, runtime_globals
from scenes.base_scene import BaseScene
from input.input_manager import GPIO_RELEASE_EVENT
from models.game_configuration import GameConfiguration
from services.omninet_service import omninet_service
from utils.scene_utils import change_scene
from utils.asset_utils import image_load
from utils import navigation_utils


class SceneSetup(BaseScene):
    """
    Setup scene for first-time configuration.
    Guides users through input and graphics setup for optimal performance.
    """
    
    THEME = "BLUE"
    TITLE = "SETUP"
    MOTIF = None
    #: The row of a step's buttons (1x)
    BUTTONS_Y = 200

    # Input buttons to configure (in order)
    INPUT_BUTTONS = ["UP", "DOWN", "LEFT", "RIGHT", "A", "B", "X", "Y", "L", "R", "START", "SELECT"]

    def __init__(self) -> None:
        """
        Initializes the setup scene with UI elements.
        """
        # Phase management
        # Order: welcome -> input_intro -> input_detect -> input_mapping -> graphics_test -> complete
        self.phase = "welcome"
        self.phase_timer = int(5 * game_globals.configuration.frame_rate)  # 5 seconds per phase
        #: What the step's page says (update_labels)
        self.heading = "Welcome to Omnipet!"
        self.subheading = ""
        #: The rail of steps; not when Settings > Change Mode opens the mode alone
        self.show_rail = True
        self.board = None

        # Input setup variables
        self.detected_input_type = None  # "keyboard", "gpio", "joystick"
        self.current_button_index = 0
        self.temp_keyboard_map = {}
        self.temp_gpio_map = {}
        self.temp_joystick_map = {}
        self.input_wait_timer = 0
        self.last_raw_input = None  # Store last detected raw input for mapping
        
        # Graphics test variables
        self.test_surface = None
        self.test_sprite = None
        self.test_sprite_scaled = None
        self.test_frame_count = 0
        self.test_fps_samples = []
        self.test_start_time = 0
        self.test_current_multiplier = 1.0
        self.test_stable_frames = 0
        self.test_required_stable_frames = int(2 * game_globals.configuration.frame_rate)
        self.test_completed = False
        self.test_message_timer = 0
        self.real_screen_width = 0
        self.real_screen_height = 0
        self.graphics_accepted = None  # None = waiting, True = accepted, False = rejected
        
        # Game mode selector (created on demand)
        self.game_mode_selector = None
        #: The step's buttons (mouse and touch can't press gamepad buttons)
        self._phase_buttons = []
        # Async-result handoff: set by the validate_device worker thread,
        # consumed on the main thread inside update() so any UI mutation
        # happens on the same thread the UIManager is iterated on.
        # Values: None = no result yet, ("ok", username) = good, ("fail", None) = login.
        self._account_check_result = None
        self.checking_account = False

        self._build_scene()

        if game_globals.setup_game_mode:
            game_globals.setup_game_mode = False
            runtime_globals.game_console.log("[SceneSetup] Jumping directly to mode selection")
            self.show_rail = False
            self.set_title("GAME MODE")
            self.start_game_mode_selection()
        else:
            self._enter_welcome_phase()
            runtime_globals.game_console.log("[SceneSetup] Initialized in welcome phase")

    def _build_scene(self) -> None:
        """The frame at the screen's current scale (again after the graphics
        test changes the resolution)."""
        BaseScene.__init__(self)
        self.window_background = WindowBackground(True)
        self.ui_manager.show_external_border = False
        self.background.visible = False
        self.exit_button.visible = self.exit_button.focusable = False
        self._phase_buttons = []
        self.game_mode_selector = None

    def setup_content(self) -> None:
        self.board = SetupBoard(self)
        self.ui_manager.add_component(self.board)

    # ------------------------------------------------------------------
    # Phase entry helpers
    # ------------------------------------------------------------------

    def _enter_welcome_phase(self) -> None:
        """The welcome's two buttons."""
        self._set_actions([("START", self._on_welcome_start, "A few questions, then your egg"),
                           ("SKIP SETUP", self._on_skip_entire_setup, "Keep default controls and screen")],
                          wide_first=True)

    def _on_welcome_start(self) -> None:
        self._clear_phase_buttons()
        self.transition_from_welcome()

    def _on_skip_entire_setup(self) -> None:
        """Equivalent of the START-press skip from the welcome phase."""
        runtime_globals.game_sound.play("cancel")
        game_globals.setup_input = False
        game_globals.setup_graphics = False
        self._clear_phase_buttons()
        self.complete_setup()

    def _on_skip_input_setup(self) -> None:
        """Skip-button callback for the input-phase trio."""
        self._clear_phase_buttons()
        self.skip_input_setup()

    def _on_skip_graphics(self) -> None:
        """Skip-button callback for the graphics test phase."""
        self._clear_phase_buttons()
        self._restore_pre_test_graphics()
        game_globals.setup_graphics = False
        self.complete_setup()

    def update_labels(self, title: str, subtitle: str) -> None:
        """What the step's page says."""
        self.heading = title
        self.subheading = subtitle

    # ------------------------------------------------------------------
    # Input-mode helpers
    # ------------------------------------------------------------------

    def _is_touch_mode(self) -> bool:
        """True when the player can't realistically press gamepad keys."""
        return (
            runtime_globals.IS_ANDROID
            or runtime_globals.INPUT_MODE in (
                runtime_globals.MOUSE_MODE, runtime_globals.TOUCH_MODE,
            )
        )

    def _has_mappable_input_device(self) -> bool:
        """True if there's something to remap besides a touchscreen / mouse.

        On Android we assume there's never a physical gamepad worth
        mapping at first-run; on desktop we count attached joysticks via
        pygame.  On the Pi the GPIO buttons aren't joysticks, but the
        existing input-detect phase handles them — we only need this
        helper to decide whether to *skip past* the input intro for
        pure touch / mouse devices.
        """
        try:
            import pygame
            return pygame.joystick.get_count() > 0
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Per-phase action buttons (Skip / Confirm / Cancel)
    # ------------------------------------------------------------------

    def _clear_phase_buttons(self) -> None:
        """Remove the buttons left over from a phase."""
        for button in self._phase_buttons:
            try:
                self.ui_manager.remove_component(button)
            except Exception:
                pass
        self._phase_buttons = []
        self.ui_manager.master_ui_dirty = True

    def _set_actions(self, actions, focus=0, wide_first=False) -> None:
        """The step's buttons along the bottom: (label, callback, what the
        bar says), a callback of None for one that cannot be pressed yet."""
        self._clear_phase_buttons()
        if len(actions) == 1:
            places = [(60, 120)]
        elif wide_first:
            places = [(6, 136), (150, 84)]
        else:
            places = [(6, 110), (124, 110)]
        for (label, callback, words), (x, width) in zip(actions, places):
            self._add_button(x, self.BUTTONS_Y, width, label, callback, words)
        self.ui_manager.set_focused_component(self._phase_buttons[min(focus, len(self._phase_buttons) - 1)])

    def _add_button(self, x, y, width, label, callback, words) -> None:
        button = FrameButton(x, y, width, label, callback=callback)
        button.centered = True
        button.label_role = "icon"
        button.description = words
        if callback is None:
            button.set_enabled(False)
        self.ui_manager.add_component(button)
        self._phase_buttons.append(button)

    def _show_skip_button(self, callback) -> None:
        """A Skip button, for a phase whose skip a touch or mouse player
        could not reach with a key."""
        self._set_actions([("SKIP", callback, "Keep the defaults")])

    def _show_confirm_cancel_buttons(self, on_confirm, on_cancel) -> None:
        """KEEP and DEFAULT (graphics_confirm)."""
        self._set_actions([("KEEP", on_confirm, "Keep this graphics setting"),
                           ("DEFAULT", on_cancel, "Use the default graphics")])

    def update(self) -> None:
        """Updates the setup scene based on current phase."""
        self.set_description(self.board.describe())
        BaseScene.update(self)

        # Drain any pending result from the saved-account validate worker.
        # Done on the main thread so the Menu component / change_scene
        # call below runs on the same thread the UIManager is iterated on.
        if self._account_check_result is not None:
            self._consume_account_check_result()
        
        # Route to phase-specific update method
        if self.phase == "welcome":
            self.update_welcome()
        elif self.phase == "input_intro":
            self.update_input_intro()
        elif self.phase == "input_detect":
            self.update_input_detect()
        elif self.phase == "input_mapping":
            self.update_input_mapping()
        elif self.phase == "input_complete":
            self.update_input_complete()
        elif self.phase == "graphics_test":
            self.update_graphics_test()
        elif self.phase == "graphics_confirm":
            self.update_graphics_confirm()
        elif self.phase == "game_mode":
            pass  # Game mode selector handles its own input
        elif self.phase == "account_select":
            pass  # Menu component handles its own input

    def update_welcome(self) -> None:
        """The welcome waits for START or SKIP SETUP."""

    def transition_from_welcome(self) -> None:
        """Transition from welcome to next phase.

        Input setup is meaningful only on devices with mappable physical
        controls — Android and any other touchscreen-only device have
        nothing to map, so skip straight past it.
        """
        touch_only = (
            runtime_globals.IS_ANDROID
            or runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE
        )
        if game_globals.setup_input and not touch_only:
            self.start_input_intro()
        elif game_globals.setup_graphics:
            self.start_graphics_test()
        else:
            self.complete_setup()

    # =========================================================================
    # INPUT SETUP PHASES
    # =========================================================================
    
    def start_input_intro(self) -> None:
        """Show input setup introduction message.

        Touch / mouse sessions with no joystick attached have nothing to
        map — skip straight to the graphics test (or the rest of setup
        if graphics is already done) instead of timing the player out
        on a useless animation.
        """
        self._clear_phase_buttons()
        if self._is_touch_mode() and not self._has_mappable_input_device():
            runtime_globals.game_console.log(
                "[SceneSetup] No physical input device on touch/mouse — "
                "skipping input setup")
            self.skip_input_setup()
            return

        self.phase = "input_intro"
        self.update_labels("Setting up input", "Press any button to configure")
        self.phase_timer = int(5 * game_globals.configuration.frame_rate)  # 5 seconds

        # Touch / mouse can't press gamepad buttons — give them a Skip
        # affordance so they aren't trapped on this step.
        if self._is_touch_mode():
            self._show_skip_button(self._on_skip_input_setup)

        runtime_globals.game_console.log("[SceneSetup] Input intro started")

    def update_input_intro(self) -> None:
        """Update input intro phase."""
        self.phase_timer -= 1
        
        if self.phase_timer <= 0:
            self.start_input_detect()

    def start_input_detect(self) -> None:
        """Start detecting input type."""
        self._clear_phase_buttons()
        self.phase = "input_detect"
        if self._is_touch_mode():
            self.update_labels("Press any button", "on your input device")
            self._show_skip_button(self._on_skip_input_setup)
        else:
            self.update_labels(
                "Press any button",
                "on your input device (START/B to skip)",
            )
        self.detected_input_type = None
        self.temp_keyboard_map = {}
        self.temp_gpio_map = {}
        self.temp_joystick_map = {}
        self.input_wait_timer = int(30 * game_globals.configuration.frame_rate)  # 30 second timeout

        runtime_globals.game_console.log("[SceneSetup] Input detection started")

    def update_input_detect(self) -> None:
        """Wait for any input to detect input type."""
        self.input_wait_timer -= 1
        
        if self.input_wait_timer <= 0:
            # Timeout - skip input setup
            runtime_globals.game_console.log("[SceneSetup] Input detection timed out")
            self.skip_input_setup()

    def start_input_mapping(self, first_button: int = 0) -> None:
        """Start mapping individual buttons, from *first_button*: the detect
        step has already mapped what comes before it (it used to be reset
        here, so the player was asked for UP a second time)."""
        self._clear_phase_buttons()
        self.phase = "input_mapping"
        self.current_button_index = first_button

        # Copy F-keys to temp map (not remappable)
        for i in range(1, 13):
            self.temp_keyboard_map[f"F{i}"] = f"K_F{i}"

        # Touch / mouse can't map gamepad buttons — give them an out.
        if self._is_touch_mode():
            self._set_actions([("USE DEFAULT", self.use_default_for_current_button, "Keep this button's default"),
                               ("SKIP", self._on_skip_input_setup, "Keep the default controls")])

        self.prompt_next_button()

    def prompt_next_button(self) -> None:
        """Prompt for the next button to map."""
        if self.current_button_index >= len(self.INPUT_BUTTONS):
            # All buttons mapped
            self.complete_input_mapping()
            return
        
        button = self.INPUT_BUTTONS[self.current_button_index]
        input_type_name = self.detected_input_type.capitalize() if self.detected_input_type else "Input"
        
        self.update_labels(f"Press {button}", f"on {input_type_name}")
        self.input_wait_timer = int(15 * game_globals.configuration.frame_rate)  # 15 second timeout per button

    def update_input_mapping(self) -> None:
        """Update input mapping phase."""
        self.input_wait_timer -= 1
        
        if self.input_wait_timer <= 0:
            # Timeout for this button - use default
            self.use_default_for_current_button()
    
    def update_input_complete(self) -> None:
        """Update input complete phase - wait for another device or continue."""
        self.input_wait_timer -= 1
        
        if self.input_wait_timer <= 0:
            # Timeout - continue to next phase
            self.finalize_input_setup()

    def use_default_for_current_button(self) -> None:
        """Use default mapping for current button if no input received."""
        if self.current_button_index < len(self.INPUT_BUTTONS):
            button = self.INPUT_BUTTONS[self.current_button_index]
            
            if self.detected_input_type == "keyboard":
                self.temp_keyboard_map[button] = GameConfiguration.DEFAULT_KEYBOARD_MAP.get(button, "K_SPACE")
            elif self.detected_input_type == "gpio":
                # Find default GPIO for this button
                for pin, action in GameConfiguration.DEFAULT_GPIO_MAP.items():
                    if action == button:
                        self.temp_gpio_map[pin] = button
                        break
            elif self.detected_input_type == "joystick":
                # the pad's own layout (an Xbox-style pad's differs); a
                # direction its D-pad or stick gives needs no button
                if not (button in self.INPUT_BUTTONS[:4] and getattr(self, "_pad_directions", False)):
                    defaults = runtime_globals.game_input.pad_default_map(getattr(self, "_mapping_joy", None))
                    for btn_idx, action in defaults.items():
                        if action == button and btn_idx not in self.temp_joystick_map:
                            self.temp_joystick_map[btn_idx] = button
                            break

            self.current_button_index += 1
            self.prompt_next_button()

    def complete_input_mapping(self) -> None:
        """Complete input mapping and prompt for additional device or continue."""
        config = game_globals.configuration
        
        if self.detected_input_type == "keyboard":
            config.keyboard_map = self.temp_keyboard_map
            config.configured_input_type = "keyboard"
        elif self.detected_input_type == "gpio":
            config.gpio_map = self.temp_gpio_map
            config.configured_input_type = "gpio"
        elif self.detected_input_type == "joystick":
            config.joystick_map = self.temp_joystick_map
            config.configured_input_type = "joystick"
        
        # Reload input mappings in the input manager
        from input.input_manager import reload_input_mappings
        reload_input_mappings(runtime_globals.game_input)
        
        runtime_globals.game_console.log(f"[SceneSetup] Input mapping complete. Type: {self.detected_input_type}")
        
        # Show option to configure another device or continue
        self.phase = "input_complete"
        self.update_labels("Input configured!", "Press button on another device or A/START to continue")
        self.input_wait_timer = int(10 * game_globals.configuration.frame_rate)  # 10 second timeout
        self._set_actions([("CONTINUE", self.finalize_input_setup, "On to the next step")])
        
    def finalize_input_setup(self) -> None:
        """Finalize input setup and move to next phase."""
        game_globals.setup_input = False
        self._clear_phase_buttons()
        
        # Move to graphics test if needed
        if game_globals.setup_graphics:
            self.start_graphics_test()
        else:
            self.complete_setup()

    def skip_input_setup(self) -> None:
        """Skip input setup and use defaults."""
        game_globals.setup_input = False
        self._clear_phase_buttons()
        
        runtime_globals.game_console.log("[SceneSetup] Input setup skipped")
        
        if game_globals.setup_graphics:
            self.start_graphics_test()
        else:
            self.complete_setup()

    # =========================================================================
    # GRAPHICS TEST PHASES
    # =========================================================================
    
    def start_graphics_test(self) -> None:
        """Initialize and start the graphics test phase."""
        self._clear_phase_buttons()
        self.phase = "graphics_test"
        if self._is_touch_mode():
            self.update_labels("Graphics Setup", "Testing graphics performance...")
        else:
            self.update_labels("Graphics Setup", "Testing... Press B to skip")
        self._set_actions([("KEEP", None, "Wait for the test"),
                           ("SKIP", self._on_skip_graphics, "Keep the default graphics")], focus=1)

        # Get real screen resolution
        display_info = pygame.display.Info()
        self.real_screen_width = display_info.current_w
        self.real_screen_height = display_info.current_h
        
        runtime_globals.game_console.log(f"[SceneSetup] Real screen: {self.real_screen_width}x{self.real_screen_height}")
        
        # Load test sprite (JumboPoop1.png - 48x48)
        sprite_path = "assets/pet/jumbo_poop1.png"
        if os.path.exists(sprite_path):
            self.test_sprite = image_load(sprite_path)
            self.test_sprite_scaled = self.test_sprite.copy()
        else:
            runtime_globals.game_console.log(f"[SceneSetup] Warning: Test sprite not found at {sprite_path}")
            self.test_sprite = pygame.Surface((48, 48))
            self.test_sprite.fill((255, 0, 255))
            self.test_sprite_scaled = self.test_sprite.copy()
        
        # Create test surface (hidden from player)
        base_width = game_globals.configuration.base_resolution_width
        base_height = game_globals.configuration.base_resolution_height
        self.test_surface = pygame.Surface((base_width, base_height))
        
        self.test_start_time = pygame.time.get_ticks()
        self.test_phase_start_time = self.test_start_time
        self.test_frame_count = 0
        self.test_fps_samples = []
        self.test_stable_frames = 0
        self.test_current_multiplier = 1.0
        self.test_completed = False
        # What the test may raise, kept so declining its result restores it.
        self._pre_test_frame_rate = game_globals.configuration.frame_rate
        self._pre_test_multiplier = getattr(game_globals.configuration, "resolution_multiplyer_max", 1.0)

        runtime_globals.game_console.log("[SceneSetup] Graphics test started")

    def update_graphics_test(self) -> None:
        """Update graphics test phase."""
        if self.test_completed:
            return

        # Hard timeout — guarantees the phase always exits even if FPS
        # never stabilises (common on slow Android devices).
        if pygame.time.get_ticks() - self.test_phase_start_time > 8000:
            self.complete_graphics_test()
            return
        
        # Blit 12 test sprites at random locations on test surface
        if self.test_surface and self.test_sprite_scaled:
            self.test_surface.fill((0, 0, 0))
                        
            for _ in range(12):
                max_x = max(1, self.test_surface.get_width() - self.test_sprite_scaled.get_width())
                max_y = max(1, self.test_surface.get_height() - self.test_sprite_scaled.get_height())
                x = random.randint(0, max_x)
                y = random.randint(0, max_y)
                self.test_surface.blit(self.test_sprite_scaled, (x, y))
        
        # Calculate current FPS
        self.test_frame_count += 1
        current_time = pygame.time.get_ticks()
        elapsed = (current_time - self.test_start_time) / 1000.0
        
        if elapsed > 0:
            current_fps = self.test_frame_count / elapsed
            self.test_fps_samples.append(current_fps)
            
            if len(self.test_fps_samples) > 30:
                self.test_fps_samples.pop(0)
            
            if len(self.test_fps_samples) >= 10:
                avg_fps = sum(self.test_fps_samples) / len(self.test_fps_samples)
                target_fps = game_globals.configuration.frame_rate
                
                if avg_fps >= target_fps * 0.95:
                    self.test_stable_frames += 1

                    if self.test_stable_frames >= self.test_required_stable_frames:
                        # Resolution upscaling is desktop-only — phones, Pi
                        # and Batocera devices stay at the base resolution
                        # to avoid stalling on slow GPUs.
                        if game_globals.configuration.fullscreen and _is_desktop_platform():
                            new_multiplier = self.test_current_multiplier * 1.2
                            new_width = int(game_globals.configuration.base_resolution_width * new_multiplier)
                            new_height = int(game_globals.configuration.base_resolution_height * new_multiplier)

                            if new_width <= self.real_screen_width and new_height <= self.real_screen_height:
                                self.increase_test_resolution(new_multiplier)
                            else:
                                self.complete_graphics_test()
                        else:
                            new_fps = game_globals.configuration.frame_rate * 2
                            if new_fps <= 60:
                                game_globals.configuration.frame_rate = new_fps
                                self.test_stable_frames = 0
                                self.test_fps_samples = []
                            else:
                                self.complete_graphics_test()
                else:
                    if self.test_stable_frames > 0:
                        self.complete_graphics_test()
                    else:
                        self.test_stable_frames = 0

    def increase_test_resolution(self, new_multiplier: float) -> None:
        """Increase test resolution and scale test sprite accordingly."""
        self.test_current_multiplier = new_multiplier
        
        new_width = int(game_globals.configuration.base_resolution_width * new_multiplier)
        new_height = int(game_globals.configuration.base_resolution_height * new_multiplier)
        self.test_surface = pygame.Surface((new_width, new_height))
        
        if self.test_sprite:
            new_sprite_width = int(48 * new_multiplier)
            new_sprite_height = int(48 * new_multiplier)
            self.test_sprite_scaled = pygame.transform.scale(self.test_sprite, (new_sprite_width, new_sprite_height))
        
        self.test_stable_frames = 0
        self.test_fps_samples = []
        self.test_frame_count = 0
        self.test_start_time = pygame.time.get_ticks()
        
        runtime_globals.game_console.log(f"[SceneSetup] Resolution multiplier: {new_multiplier:.2f} ({new_width}x{new_height})")

    def complete_graphics_test(self) -> None:
        """Complete graphics test and show confirmation."""
        self.test_completed = True
        game_globals.configuration.resolution_multiplyer_max = self.test_current_multiplier
        
        # Show confirmation message — Android only ever tunes FPS, not resolution
        if game_globals.configuration.fullscreen and not runtime_globals.IS_ANDROID:
            new_width = int(game_globals.configuration.base_resolution_width * self.test_current_multiplier)
            new_height = int(game_globals.configuration.base_resolution_height * self.test_current_multiplier)
            message = f"Recommended: {new_width}x{new_height}"
        else:
            message = f"Recommended: {game_globals.configuration.frame_rate} FPS"
        
        self.phase = "graphics_confirm"
        # Always render Confirm / Cancel as real buttons (works in every
        # input mode), so the user isn't decoding A=/B= hint text.
        self._clear_phase_buttons()
        self.update_labels("Graphics Complete", message)
        self._show_confirm_cancel_buttons(
            on_confirm=self._on_graphics_confirm,
            on_cancel=self._on_graphics_cancel,
        )
        self.graphics_accepted = None
        self.test_message_timer = int(10 * game_globals.configuration.frame_rate)  # 10 seconds auto-accept

        runtime_globals.game_console.log(f"[SceneSetup] Graphics test complete. Multiplier: {self.test_current_multiplier:.2f}")

    def _on_graphics_confirm(self) -> None:
        if self.phase != "graphics_confirm":
            return                      # its timer got there during the press
        self._clear_phase_buttons()
        self.accept_graphics_settings()

    def _on_graphics_cancel(self) -> None:
        if self.phase != "graphics_confirm":
            return
        self._clear_phase_buttons()
        self.reject_graphics_settings()

    def update_graphics_confirm(self) -> None:
        """Wait for user to accept or reject graphics settings."""
        self.test_message_timer -= 1
        
        if self.test_message_timer <= 0:
            # Auto-accept after timeout
            self.accept_graphics_settings()

    def accept_graphics_settings(self) -> None:
        """Accept and apply graphics settings."""
        # On Android, the offscreen surface and display scaling are fixed at
        # startup (main_android.py). Changing SCREEN_WIDTH/HEIGHT here would
        # shrink the render area without resizing the offscreen, so skip it.
        # The test only adjusts FPS on Android anyway — resolution stays at base.
        if game_globals.configuration.fullscreen and not runtime_globals.IS_ANDROID:
            game_globals.configuration.screen_width = int(
                game_globals.configuration.base_resolution_width * game_globals.configuration.resolution_multiplyer_max
            )
            game_globals.configuration.screen_height = int(
                game_globals.configuration.base_resolution_height * game_globals.configuration.resolution_multiplyer_max
            )

            # Update runtime globals
            runtime_globals.update_resolution_constants(
                game_globals.configuration.screen_width,
                game_globals.configuration.screen_height
            )

            # The canvas was created at the pre-test resolution, so it
            # has to follow: drawing more pixels than it holds clips the
            # game into the top-left of the screen until the next restart.
            from utils import display_utils
            display_utils.ensure_render_surface_matches()
            # The frame and the board follow it at their whole scale
            self._build_scene()

        game_globals.setup_graphics = False
        runtime_globals.game_console.log("[SceneSetup] Graphics settings accepted and applied")
        self.complete_setup()

    def _restore_pre_test_graphics(self) -> None:
        """Undo what the graphics test raised (the frame rate it doubled
        while testing, the resolution it recommends): CANCEL, B or Skip kept
        the raised frame rate."""
        if hasattr(self, "_pre_test_frame_rate"):
            game_globals.configuration.frame_rate = self._pre_test_frame_rate
            game_globals.configuration.resolution_multiplyer_max = self._pre_test_multiplier

    def reject_graphics_settings(self) -> None:
        """Reject graphics settings and use defaults."""
        self._restore_pre_test_graphics()
        game_globals.setup_graphics = False
        runtime_globals.game_console.log("[SceneSetup] Graphics settings rejected, using defaults")
        self.complete_setup()

    # =========================================================================
    # COMPLETION
    # =========================================================================
    
    def complete_setup(self) -> None:
        """Complete setup and transition to game mode selection.

        If a game mode is already set (e.g. re-entered setup for remapping),
        skip mode selection and route directly to the next scene.
        """
        if game_globals.has_game_mode_preference():
            runtime_globals.game_console.log("[SceneSetup] Game mode already set, skipping mode selection")
            game_globals.setup_input = False
            game_globals.setup_graphics = False
            game_globals.save()
            navigation_utils.route_to_next_scene(check_tutorial=True)
            return
        # Show game mode selection before going to the game
        self.start_game_mode_selection()

    def start_game_mode_selection(self) -> None:
        """Show the game mode selection screen (Progression vs Free)."""
        self.phase = "game_mode"
        self._clear_phase_buttons()

        # Create and add the game mode selector
        self.game_mode_selector = ModeChooser(on_select_callback=self._on_game_mode_selected)
        self.ui_manager.add_component(self.game_mode_selector)
        self.ui_manager.set_focused_component(self.game_mode_selector)
        
        runtime_globals.game_console.log("[SceneSetup] Game mode selection started")

    def _on_game_mode_selected(self, index: int) -> None:
        """Handle game mode selection.

        Args:
            index: 0 = Progression Mode, 1 = Free Mode
        """
        if self.checking_account:
            return                      # the saved account is being checked
        if index == 0:
            game_globals.game_mode = game_globals.GAME_MODE_PROGRESS
            runtime_globals.game_console.log("[SceneSetup] Progression Mode selected")
        else:
            game_globals.game_mode = game_globals.GAME_MODE_FREE
            runtime_globals.game_console.log("[SceneSetup] Free Mode selected")

        # Persist the mode preference so next launch reads the right subfolder
        game_globals.save_game_mode_preference()

        if game_globals.is_progress_mode():
            # If this device already has a valid linked account, give
            # the player the choice between keeping that one and signing
            # in to a different one.  Otherwise fall through to the
            # standard SceneLogin flow.
            if omninet_service.has_saved_credentials():
                self._start_account_selection_async()
                return
            change_scene("login")
            runtime_globals.game_console.log("[SceneSetup] → SceneLogin (Progress Mode)")
            return

        # Free Mode: migrate saves, create save dir, load, finalize.
        # Carry the current screen/render resolution across the save switch so
        # pets/poops from the Free save don't end up off-screen/misplaced.
        game_globals.migrate_legacy_saves()
        save_dir = game_globals.get_save_dir()
        os.makedirs(save_dir, exist_ok=True)
        from utils import display_utils
        display_utils.load_preserving_display()
        self.finalize_setup()

    # ------------------------------------------------------------------
    # Existing-account chooser (Progress Mode entry shortcut)
    # ------------------------------------------------------------------

    def _start_account_selection_async(self) -> None:
        """Validate the saved device key with the server, then either
        open the account-select menu (on success) or fall through to
        SceneLogin (on failure).

        The validate call hits the network so it runs on a background
        thread.  The worker only writes ``self._account_check_result``;
        the main update() loop reads that and performs the UI mutation
        on the same thread the UIManager is iterated on.
        """
        # The bar says so while we wait for the validate call — don't tear
        # down the mode selector yet in case the server rejects the saved key.
        self.checking_account = True
        self._account_check_result = None

        def _worker():
            try:
                ok, _msg, _user_info = omninet_service.validate_device()
            except Exception as exc:
                runtime_globals.game_console.log(
                    f"[SceneSetup] validate_device raised: {exc}")
                ok = False
            username = omninet_service.get_username() if ok else None
            self._account_check_result = (
                ("ok", username) if ok and username else ("fail", None)
            )

        threading.Thread(target=_worker, daemon=True).start()

    def _consume_account_check_result(self) -> None:
        """Main-thread sink for the validate_device worker's result."""
        result = self._account_check_result
        if result is None:
            return
        self._account_check_result = None
        self.checking_account = False
        outcome, username = result
        if outcome == "ok" and username:
            # Mirror player id immediately so save dir / routing pick it up
            pid = omninet_service.get_player_id()
            if pid:
                game_globals.set_player_id(pid)
            self._open_account_menu(username)
        else:
            runtime_globals.game_console.log(
                "[SceneSetup] Saved device key invalid — handing off to login")
            change_scene("login")

    def _open_account_menu(self, username: str) -> None:
        """Show the two-option chooser: keep this account / sign in to another."""
        # Tear down the mode selector before showing the two buttons
        if self.game_mode_selector:
            try:
                self.ui_manager.remove_component(self.game_mode_selector)
            except Exception:
                pass
            self.game_mode_selector = None

        self.phase = "account_select"
        self._clear_phase_buttons()
        self._add_button(30, 84, 180, f"USE {username}".upper(), lambda: self._on_account_selected(0),
                         "Keep this Omninet account")
        self._add_button(30, 118, 180, "ANOTHER ACCOUNT", lambda: self._on_account_selected(1),
                         "Sign in to a different one")
        self.ui_manager.set_focused_component(self._phase_buttons[0])
        runtime_globals.game_console.log(
            f"[SceneSetup] Account chooser open for '{username}'")

    def _on_account_selected(self, index: int) -> None:
        """Handle the chooser pick — 0 keeps the saved account, 1 opens login."""
        self._clear_phase_buttons()

        if index == 1:
            # "Another account" — wipe credentials and bounce to login
            try:
                omninet_service.logout()
            except Exception as exc:
                runtime_globals.game_console.log(
                    f"[SceneSetup] logout raised: {exc}")
            runtime_globals.game_console.log(
                "[SceneSetup] User picked 'Another account' → SceneLogin")
            change_scene("login")
            return

        # Stay on the existing account: ensure player_id is set,
        # load that save folder, and route straight to the main game.
        pid = omninet_service.get_player_id()
        if pid:
            game_globals.set_player_id(pid)

        game_globals.migrate_legacy_saves()
        save_dir = game_globals.get_save_dir()
        os.makedirs(save_dir, exist_ok=True)
        # Carry the current resolution across the save switch (keep-account).
        from utils import display_utils
        display_utils.load_preserving_display()

        # Clear setup flags (if any) before routing
        if game_globals.setup_input or game_globals.setup_graphics:
            game_globals.setup_input = False
            game_globals.setup_graphics = False
            game_globals.save()

        runtime_globals.game_console.log(
            "[SceneSetup] Reusing saved account, routing to game")
        # Skip the tutorial — the player already has an established account
        navigation_utils.route_to_next_scene(check_tutorial=False)

    def finalize_setup(self) -> None:
        """Finalize setup after game mode is chosen and transition to next scene."""
        runtime_globals.game_console.log("[SceneSetup] Setup complete")

        # Clear setup flags so we don't re-enter setup on next boot
        game_globals.setup_input = False
        game_globals.setup_graphics = False
        game_globals.save()

        # If player switched modes mid-game (had pets), skip the tutorial
        skip_tutorial = game_globals.skip_tutorial_on_mode_switch
        game_globals.skip_tutorial_on_mode_switch = False
        navigation_utils.route_to_next_scene(check_tutorial=not skip_tutorial)

    def handle_event(self, event) -> bool:
        """Handle input events."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, event_data = event

        # Welcome phase - START / B skip the entire setup; SELECT starts it;
        # A, a click or a tap press the buttons.
        if self.phase == "welcome":
            if event_type in ["START", "B"]:
                self._on_skip_entire_setup()
                return True
            elif event_type == "SELECT":
                self._on_welcome_start()
                return True
                
        # Input intro - ESC/B skips
        elif self.phase == "input_intro":
            if event_type in ["B", "START", "SELECT"]:
                self.skip_input_setup()
                return True
            if event_type == "LCLICK" and self.ui_manager.handle_event(event):
                return True             # its SKIP
            if event_type in ["A", "LCLICK"]:
                self.start_input_detect()
                return True
        
        # Input detection - detect input type
        elif self.phase == "input_detect":
            if event_type in ["B"]:
                self.skip_input_setup()
                return True
            # Handle in handle_raw_input instead
        
        # Input mapping - map buttons
        elif self.phase == "input_mapping":
            if event_type in ["B"] and not self._mapping_button_b():
                self.skip_input_setup()
                return True
            # Handle in handle_raw_input instead
        
        # Input complete - wait for another device or continue
        elif self.phase == "input_complete":
            if event_type in ["A", "START"]:
                self.finalize_input_setup()
                return True
            # Other buttons restart detection for new device
        
        # Graphics test - B skips
        elif self.phase == "graphics_test":
            if event_type in ["B"]:
                # Skip graphics test and use defaults
                self._restore_pre_test_graphics()
                game_globals.setup_graphics = False
                self.complete_setup()
                return True
        
        # Graphics confirmation — A accepts and proceeds to mode selection,
        # B rejects and falls back to default graphics.  (There used to be
        # a duplicate branch above this one that called
        # ``finalize_input_setup`` — but setup_graphics was still True at
        # that point, so it bounced straight back to graphics_test and
        # the A press never escaped the loop.)
        elif self.phase == "graphics_confirm":
            if event_type == "A" and self.ui_manager.handle_event(event):
                return True             # the button in focus: KEEP or DEFAULT
            if event_type in ["A", "START"]:
                self._clear_phase_buttons()
                self.accept_graphics_settings()
                return True
            elif event_type == "B":
                self._clear_phase_buttons()
                self.reject_graphics_settings()
                return True
        
        # Game mode selection - delegate to the selector component
        elif self.phase == "game_mode":
            if self.game_mode_selector:
                return self.game_mode_selector.handle_event(event)

        # Account chooser - its buttons; B keeps the saved account
        elif self.phase == "account_select":
            if event_type == "B":
                self._on_account_selected(0)
                return True
            return self.ui_manager.handle_event(event)

        return self.ui_manager.handle_event(event)

    def handle_raw_pygame_event(self, pygame_event) -> bool:
        """Handle raw pygame events for input detection/mapping.
        This should be called from the main game loop before normal event processing.
        """
        if self.phase == "input_detect":
            return self.detect_input_type(pygame_event)
        elif self.phase == "input_mapping":
            return self.map_input_button(pygame_event)
        elif self.phase == "input_complete":
            # Check if user wants to configure another input device
            # If it's a different type, restart detection
            current_type = self.detected_input_type
            if current_type == "keyboard" and hasattr(pygame_event, 'gpio_pin') and pygame_event.type == GPIO_RELEASE_EVENT:
                self.detected_input_type = None
                self.start_input_detect()
                return True
            elif current_type == "keyboard" and pygame_event.type == pygame.JOYBUTTONDOWN:
                self.detected_input_type = None
                self.start_input_detect()
                return True
            elif current_type == "gpio" and pygame_event.type == pygame.KEYDOWN:
                if pygame_event.key != pygame.K_RETURN and pygame_event.key != pygame.K_BACKSPACE:  # Ignore A/START
                    self.detected_input_type = None
                    self.start_input_detect()
                    return True
            elif current_type == "gpio" and pygame_event.type == pygame.JOYBUTTONDOWN:
                self.detected_input_type = None
                self.start_input_detect()
                return True
            elif current_type == "joystick" and pygame_event.type == pygame.KEYDOWN:
                if pygame_event.key != pygame.K_RETURN and pygame_event.key != pygame.K_BACKSPACE:  # Ignore A/START
                    self.detected_input_type = None
                    self.start_input_detect()
                    return True
            elif current_type == "joystick" and hasattr(pygame_event, 'gpio_pin') and pygame_event.type == GPIO_RELEASE_EVENT:
                self.detected_input_type = None
                self.start_input_detect()
                return True
        return False

    def detect_input_type(self, pygame_event) -> bool:
        """Detect which input type the user is using."""
        # Keyboard
        if pygame_event.type == pygame.KEYDOWN:
            # Check for skip keys
            if pygame_event.key == pygame.K_ESCAPE:
                self.skip_input_setup()
                return True
            
            # If keyboard not yet detected, detect it and prompt for UP
            if self.detected_input_type != "keyboard":
                self.detected_input_type = "keyboard"
                self.update_labels("Keyboard detected", "Now press UP")
                self.last_raw_input = None
                self.input_wait_timer = int(30 * game_globals.configuration.frame_rate)  # Reset timer
                runtime_globals.game_console.log("[SceneSetup] Keyboard detected, waiting for UP")
                return True
            
            # Keyboard already detected, this is the UP button
            key_str = self._key_constant(pygame_event.key)

            self.temp_keyboard_map["UP"] = key_str

            runtime_globals.game_console.log(f"[SceneSetup] Keyboard detected, UP mapped to {key_str}")
            self.start_input_mapping(first_button=1)
            return True
        
        # GPIO (only react to release events to match fire-on-release debounce)
        if hasattr(pygame_event, 'gpio_pin') and pygame_event.type == GPIO_RELEASE_EVENT:
            pin = pygame_event.gpio_pin
            if pin in GameConfiguration.VALID_GPIO_PINS:
                if pin == 20:  # Skip pin (B button default)
                    self.skip_input_setup()
                    return True
                
                # If GPIO not yet detected, detect it and prompt for UP
                if self.detected_input_type != "gpio":
                    self.detected_input_type = "gpio"
                    self.update_labels("GPIO detected", "Now press UP")
                    self.last_raw_input = None
                    self.input_wait_timer = int(30 * game_globals.configuration.frame_rate)  # Reset timer
                    runtime_globals.game_console.log("[SceneSetup] GPIO detected, waiting for UP")
                    return True
                
                # GPIO already detected, this is the UP button
                self.temp_gpio_map[pin] = "UP"

                runtime_globals.game_console.log(f"[SceneSetup] GPIO detected, UP mapped to pin {pin}")
                self.start_input_mapping(first_button=1)
                return True
        
        # Joystick button
        if pygame_event.type == pygame.JOYBUTTONDOWN:
            if pygame_event.button == 1:  # Button 1 skips (B button default)
                self.skip_input_setup()
                return True
            
            # If joystick not yet detected, detect it and prompt for UP
            if self.detected_input_type != "joystick":
                self._detect_pad(pygame_event)
                self.update_labels("Joystick detected", "Now press UP")
                self.last_raw_input = None
                self.input_wait_timer = int(30 * game_globals.configuration.frame_rate)  # Reset timer
                runtime_globals.game_console.log("[SceneSetup] Joystick detected, waiting for UP")
                return True
            
            # Joystick already detected, this is the UP button
            self.temp_joystick_map[pygame_event.button] = "UP"

            runtime_globals.game_console.log(f"[SceneSetup] Joystick detected, UP mapped to button {pygame_event.button}")
            self.start_input_mapping(first_button=1)
            return True
        
        # Joystick hat (a D-pad most pads report as one) or the left stick:
        # they always give the directions (input_manager), so the mapping
        # goes on to A. (It used to map buttons 11-14 for them, which such
        # pads do not have.)
        if self._pad_direction(pygame_event):
            self._detect_pad(pygame_event)
            self._pad_directions = True
            runtime_globals.game_console.log("[SceneSetup] Joystick D-pad / stick detected: it gives the directions")
            self.start_input_mapping(first_button=4)  # On to the A button
            return True

        return False

    # ------------------------------------------------------------ pads
    @staticmethod
    def _key_constant(key) -> str:
        """The pygame constant's name of *key* ("K_PAGEUP"): what the
        keyboard map holds. (Built from the key's spoken name it gave
        "K_PAGE_UP" for Page Up, a name pygame does not have.)"""
        names = getattr(SceneSetup, "_KEY_NAMES", None)
        if names is None:
            names = {}
            for name in sorted(n for n in dir(pygame) if n.startswith("K_")):
                names.setdefault(getattr(pygame, name), name)
            # the usual spellings where pygame has two (K_RETURN, not K_KP_ENTER's twin)
            for name in ("K_RETURN", "K_ESCAPE", "K_BACKSPACE", "K_LCTRL", "K_LSHIFT", "K_PAGEUP", "K_PAGEDOWN"):
                if hasattr(pygame, name):
                    names[getattr(pygame, name)] = name
            SceneSetup._KEY_NAMES = names
        if key in names:
            return names[key]
        return "K_" + pygame.key.name(key).upper().replace(" ", "_")

    def _detect_pad(self, pygame_event) -> None:
        """The pad that answered: its id (for its own default layout) and
        where its axes rest (a trigger rests at -1, a stick at 0)."""
        self.detected_input_type = "joystick"
        self._pad_directions = False
        self._axis_held = set()
        jid = getattr(pygame_event, "instance_id", getattr(pygame_event, "joy", None))
        self._mapping_joy = jid
        self._axis_rest = {}
        joy = getattr(runtime_globals.game_input, "joysticks", {}).get(jid)
        if joy is not None:
            try:
                self._axis_rest = {axis: joy.get_axis(axis) for axis in range(joy.get_numaxes())}
            except Exception:
                self._axis_rest = {}

    @staticmethod
    def _pad_direction(pygame_event) -> bool:
        """Whether the event is a press of the pad's D-pad (hat) or a push
        of its left stick: what gives the directions on every pad."""
        if pygame_event.type == pygame.JOYHATMOTION:
            return tuple(pygame_event.value) != (0, 0)
        if pygame_event.type == pygame.JOYAXISMOTION:
            return pygame_event.axis in (0, 1) and abs(pygame_event.value) > 0.6
        return False

    def _pad_axis_press(self, pygame_event):
        """A trigger (or another axis past the left stick) pressed: its key
        in the joystick map ("axis:5+"), once a press; None otherwise. A
        trigger resting at -1 reads as pressed only past the middle."""
        from input.input_manager import AXIS_PRESS, AXIS_RELEASE, axis_key
        if pygame_event.type != pygame.JOYAXISMOTION or pygame_event.axis in (0, 1):
            return None
        axis, value = pygame_event.axis, pygame_event.value
        held = getattr(self, "_axis_held", set())
        self._axis_held = held
        rest = getattr(self, "_axis_rest", {}).get(axis)
        if axis in held:
            if abs(value - (rest or 0.0)) < AXIS_RELEASE or (rest is None and value < AXIS_RELEASE):
                held.discard(axis)
            return None
        sign = None
        if value > AXIS_PRESS and (rest is None or rest < AXIS_RELEASE):
            sign = "+"
        elif value < -AXIS_PRESS and rest is not None and rest > -AXIS_RELEASE:
            sign = "-"
        if sign is None:
            return None
        held.add(axis)
        return axis_key(axis, sign)

    def _mapping_button_b(self) -> bool:
        """Whether the mapping prompt is asking for B."""
        index = getattr(self, "current_button_index", 0)
        return 0 <= index < len(self.INPUT_BUTTONS) and self.INPUT_BUTTONS[index] == "B"

    def map_input_button(self, pygame_event) -> bool:
        """Map individual input buttons."""
        if self.current_button_index >= len(self.INPUT_BUTTONS):
            return False
        
        current_button = self.INPUT_BUTTONS[self.current_button_index]
        
        # Each device's skip key is its default B, so at the "Press B" prompt
        # it maps B like any other key; it used to abort the whole mapping
        # there, dropping the buttons already set.
        mapping_b = current_button == "B"

        if self.detected_input_type == "keyboard":
            if pygame_event.type == pygame.KEYDOWN:
                if pygame_event.key == pygame.K_ESCAPE and not mapping_b:
                    self.skip_input_setup()
                    return True
                
                key_str = self._key_constant(pygame_event.key)

                self.temp_keyboard_map[current_button] = key_str
                runtime_globals.game_console.log(f"[SceneSetup] {current_button} mapped to {key_str}")
                
                self.current_button_index += 1
                self.prompt_next_button()
                return True
        
        elif self.detected_input_type == "gpio":
            if hasattr(pygame_event, 'gpio_pin') and pygame_event.type == GPIO_RELEASE_EVENT:
                pin = pygame_event.gpio_pin
                if pin in GameConfiguration.VALID_GPIO_PINS:
                    if pin == 20 and not mapping_b:  # Skip
                        self.skip_input_setup()
                        return True
                    
                    self.temp_gpio_map[pin] = current_button
                    runtime_globals.game_console.log(f"[SceneSetup] {current_button} mapped to GPIO {pin}")
                    
                    self.current_button_index += 1
                    self.prompt_next_button()
                    return True
        
        elif self.detected_input_type == "joystick":
            if pygame_event.type == pygame.JOYBUTTONDOWN:
                if pygame_event.button == 1 and not mapping_b:  # Skip
                    self.skip_input_setup()
                    return True
                
                self.temp_joystick_map[pygame_event.button] = current_button
                runtime_globals.game_console.log(f"[SceneSetup] {current_button} mapped to button {pygame_event.button}")

                self.current_button_index += 1
                self.prompt_next_button()
                return True

            # The D-pad (a hat) or the stick asked for a direction: they give
            # all four, on to A
            if current_button in self.INPUT_BUTTONS[:4] and self._pad_direction(pygame_event):
                self._pad_directions = True
                runtime_globals.game_console.log("[SceneSetup] Directions from the D-pad / stick")
                self.current_button_index = self.INPUT_BUTTONS.index("A")
                self.prompt_next_button()
                return True

            # A trigger (an axis) for a button: L and R on most pads
            key = self._pad_axis_press(pygame_event)
            if key is not None and current_button not in self.INPUT_BUTTONS[:4]:
                self.temp_joystick_map[key] = current_button
                runtime_globals.game_console.log(f"[SceneSetup] {current_button} mapped to {key}")
                self.current_button_index += 1
                self.prompt_next_button()
                return True

        return False

