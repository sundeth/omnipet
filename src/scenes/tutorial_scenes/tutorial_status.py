"""
Tutorial Status Scene
The Status scene under the tutorial's control: EXIT and B only when it allows
them, no jogress, and where each part is drawn for its focus box.
"""

import pygame

from core import runtime_globals
from scenes.party_strip import RECT as STRIP_RECT
from scenes.scene_status import SceneStatus
from ui.components.status_board import BODY, HEADER, RECT as BOARD_RECT


class TutorialStatus(SceneStatus):
    """Tutorial-controlled version of SceneStatus."""

    def __init__(self) -> None:
        self.allow_exit = False
        self.allow_pet_selection = False
        self.on_exit_callback = None
        super().__init__()
        runtime_globals.game_console.log("[TutorialStatus] Tutorial status scene initialized")

    def set_allow_exit(self, allow: bool, callback=None):
        """Set whether exiting is allowed and optional callback when exit happens."""
        self.allow_exit = allow
        self.on_exit_callback = callback
        if allow:
            self.ui_manager.set_focused_component(self.exit_button)  # the button the box lights

    def set_allow_pet_selection(self, allow: bool):
        """Set whether pet selection is allowed."""
        self.allow_pet_selection = allow

    def on_exit(self):
        """EXIT and B: the tutorial changes the scene itself."""
        if self.allow_exit:
            runtime_globals.game_console.log("[TutorialStatus] Exit allowed - calling callback")
            if self.on_exit_callback:
                self.on_exit_callback()
        else:
            runtime_globals.game_console.log("[TutorialStatus] Exit blocked by tutorial")
            if getattr(runtime_globals, "game_sound", None):
                runtime_globals.game_sound.play("cancel")

    def open_jogress(self):
        """No jogress in the tutorial."""

    def handle_event(self, event) -> bool:
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        if event[0] in ("L", "R") and not self.allow_pet_selection:
            return True
        return super().handle_event(event)

    def _group_rect(self, index, fallback):
        """Group *index* of the board (the plate, each column), in base 240 coordinates."""
        groups = self.board.groups
        rect = groups[index][0] if index < len(groups) else pygame.Rect(fallback)
        return (BOARD_RECT[0] + rect.x, BOARD_RECT[1] + rect.y, rect.w, rect.h)

    def get_pet_list_rect(self):
        """The party strip along the foot."""
        return tuple(STRIP_RECT)

    def get_basic_info_rect(self):
        """The plate with the name, stage and age."""
        return self._group_rect(0, HEADER)

    def get_care_info_rect(self):
        """The main stats' column."""
        return self._group_rect(1, BODY)

    def get_battle_info_rect(self):
        """The battle column."""
        return self._group_rect(2, BODY)

    def get_exit_button_rect(self):
        """The frame's EXIT button."""
        return tuple(self.exit_button.base_rect)
