"""
Scene Error (UI rework 3.0, 2026-11-21: system_mockups.py, ERROR).

The frame without EXIT (this screen has no way out but its answers): a plate
with what went wrong, and its answers as real buttons instead of a line of
"A: ... B: ..." text. A presses the focused button, B is the second action.

Supports dual-button actions (A/B for different outcomes) and a confirmation
flow for destructive operations like switching game modes.
"""

import pygame

from core import game_globals, runtime_globals
from scenes.base_scene import BaseScene
from ui import library_kit as kit
from ui import pixel_art
from ui.components.component import UIComponent
from ui.components.frame_button import FrameButton
from utils.scene_utils import change_scene


class ErrorPlate(UIComponent):
    """The skull, the error in the title colour and what to do about it."""

    RECT = (10, 40, 220, 124)

    def __init__(self):
        super().__init__(*self.RECT)
        self.head = ""
        self.body = ""

    def set_text(self, head, body):
        self.head, self.body = head, body or ""
        self.needs_redraw = True

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        width, height = self.RECT[2:]
        canvas = pygame.Surface((width, height), pygame.SRCALPHA)
        if self.manager:
            P = kit.palette(self.manager)
            kit.plate(canvas, (0, 0, width, height), P)
            skull = pygame.transform.scale(kit.icon("skull", P["title"]), (21, 21))
            head = kit.wrap(self.head, width - 20)
            body = kit.wrap(self.body, width - 20)
            lines = 13 * len(head) + (6 + 12 * len(body) if body else 0)
            top = max(36, (height + 28 - lines) // 2)
            canvas.blit(skull, (width // 2 - 10, max(8, top - 28)))
            for k, line in enumerate(head):
                kit.T(canvas, line, width // 2, top + k * 13, P["title"], "c")
            y = top + 13 * len(head) + 6
            for k, line in enumerate(body):
                kit.T(canvas, line, width // 2, y + k * 12, P["text"], "c")
        return pixel_art.upscale(canvas, scale)


class SceneError(BaseScene):
    """
    Error scene with configurable actions.

    Configuration (set via set_error before transitioning):

        Simple mode (backward-compatible):
            return_scene → A/START returns to that scene.

        Dual-action mode:
            action_a → (target, label) for the A button.
            action_b → (target, label) for the B button.
            Targets can be scene names ("boot", "setup") or special actions:
                "switch_free" — confirmation flow to switch to Free Mode.
    """

    THEME = "RED_DARK_VARIANT"
    TITLE = "ERROR"
    #: The buttons' row (1x)
    BUTTONS_Y = 176

    # Class-level parameters set before scene transition
    error_message = "An error has occurred."
    bottom_message = None  # Custom bottom message (optional)
    return_scene = None    # Scene to return to (simple mode)
    action_a = None        # (target, label) for A button
    action_b = None        # (target, label) for B button

    @classmethod
    def set_error(cls, message: str, return_scene: str = None,
                  bottom_message: str = None,
                  action_a: tuple = None, action_b: tuple = None):
        """
        Set the error parameters before transitioning to this scene.

        Args:
            message: The error message to display.
            return_scene: The scene to return to on A press (simple mode).
            bottom_message: What to do about it, under the error (optional).
            action_a: (target, label) for A button, or None.
            action_b: (target, label) for B button, or None.
        """
        cls.error_message = message
        cls.return_scene = return_scene
        cls.bottom_message = bottom_message
        cls.action_a = action_a
        cls.action_b = action_b

    def __init__(self) -> None:
        """Initialize the error scene."""
        # Read class-level config
        self.message = SceneError.error_message
        self.return_scene = SceneError.return_scene
        self.custom_bottom_message = SceneError.bottom_message
        self.action_a = SceneError.action_a
        self.action_b = SceneError.action_b

        # State machine: "error" (main screen) or "confirm" (confirmation prompt)
        self.state = "error"
        self.confirm_message = ""
        self.confirm_body = ""
        self.pending_action = None  # Callable for confirmed action

        self.plate = None
        self.buttons = []
        super().__init__()
        self.ui_manager.set_input_manager(runtime_globals.game_input)
        # No way out but the answers
        self.exit_button.visible = self.exit_button.focusable = False
        self._build_ui()
        runtime_globals.game_console.log(f"[SceneError] Initialized: {self.message}")

    # -----------------------------------------------------------------
    # UI construction
    # -----------------------------------------------------------------

    def setup_content(self):
        self.plate = ErrorPlate()
        self.ui_manager.add_component(self.plate)

    def _answers(self):
        """(label, what it does, what the bar says) of the screen's buttons."""
        if self.state == "confirm":
            return [("CONFIRM", self._confirm, "Switch to Free Mode"),
                    ("CANCEL", self._cancel_confirm, "Stay here")]
        answers = []
        for action in (self.action_a, self.action_b):
            if action:
                answers.append((str(action[1]).upper(), (lambda target=action[0]: self._execute_action(target)),
                                self._describe(action)))
        if not answers and self.return_scene:
            name = self.return_scene.replace("_", " ").title()
            answers.append(("OK", lambda: change_scene(self.return_scene), f"Return to {name}"))
        return answers

    @staticmethod
    def _describe(action):
        target, label = action
        if target == "switch_free":
            return "Play without an account"
        return "Try again" if str(label).lower() == "retry" else str(label)

    def _build_ui(self):
        """The plate and buttons for the current state."""
        for button in self.buttons:
            self.ui_manager.remove_component(button)
        self.buttons = []
        confirming = self.state == "confirm"
        self.set_title("CONFIRM" if confirming else "ERROR")
        if confirming:
            self.plate.set_text(self.confirm_message, self.confirm_body)
        else:
            self.plate.set_text(self.message, self.custom_bottom_message)

        answers = self._answers()
        count = len(answers)
        width = 220 if count <= 1 else 106
        for index, (label, action, words) in enumerate(answers):
            button = FrameButton(10 + index * 114, self.BUTTONS_Y, width, label, callback=action)
            button.centered = True
            button.label_role = "icon"
            button.description = words
            self.buttons.append(button)
            self.ui_manager.add_component(button)
        if self.buttons:
            self.ui_manager.set_focused_component(self.buttons[0])
        else:
            self.set_description("Restart the game")
        self.ui_manager.master_ui_dirty = True

    # -----------------------------------------------------------------
    # Input handling
    # -----------------------------------------------------------------

    def handle_event(self, event) -> bool:
        """Handle input events based on current state."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, _data = event

        if event_type == "B":
            return self._on_b()
        if event_type == "START":
            event = ("A", None)
        return bool(self.ui_manager.handle_event(event))

    def _on_b(self) -> bool:
        """B: cancels the confirmation, or is the second action (the simple
        mode's return)."""
        if self.state == "confirm":
            self._press(1)
            return True
        if self.action_b:
            self._press(1 if self.action_a else 0)
            return True
        if not self.action_a and self.return_scene:
            self._press(0)
            return True
        return False

    def _press(self, index):
        if 0 <= index < len(self.buttons):
            self.buttons[index].activate()

    def _confirm(self):
        if self.pending_action:
            runtime_globals.game_console.log("[SceneError] Confirmation accepted")
            self.pending_action()

    def _cancel_confirm(self):
        runtime_globals.game_console.log("[SceneError] Confirmation cancelled")
        self.state = "error"
        self._build_ui()

    # -----------------------------------------------------------------
    # Action execution
    # -----------------------------------------------------------------

    def _execute_action(self, target: str) -> None:
        """Execute an action by target string.

        Args:
            target: A scene name string (routes there directly) or a
                    special action keyword like "switch_free".
        """
        if target == "switch_free":
            self._prompt_switch_to_free()
        else:
            change_scene(target)

    def _prompt_switch_to_free(self) -> None:
        """Show confirmation prompt for switching to Free Mode."""
        self.state = "confirm"
        self.confirm_message = "Switch to Free Mode?"
        self.confirm_body = "Progress data will not be deleted."
        self.pending_action = self._do_switch_to_free
        self._build_ui()
        runtime_globals.game_console.log(
            "[SceneError] Prompting switch to Free Mode")

    def _do_switch_to_free(self) -> None:
        """Execute the switch to Free Mode and reboot."""
        game_globals.game_mode = game_globals.GAME_MODE_FREE
        game_globals.save_game_mode_preference()
        game_globals.player_id = None
        runtime_globals.game_console.log("[SceneError] Switched to Free Mode")
        # Load the Free Mode save, as the login scene's switch does: the boot
        # only routes, so the Progress Mode party stayed in memory (and would
        # have been saved into the Free folder).
        try:
            import os
            from utils import display_utils
            game_globals.skip_tutorial_on_mode_switch = False
            game_globals.migrate_legacy_saves()
            os.makedirs(game_globals.get_save_dir(), exist_ok=True)
            display_utils.load_preserving_display()
        except Exception as exc:
            runtime_globals.game_console.log(f"[SceneError] Free Mode save load failed: {exc}")
        # Reboot to route from the Default save folder
        change_scene("boot")
