"""
Tutorial Training Scene
The training menu the game opens (scenes.scene_training, UI rework 3.0:
a MinigameGrid of tiles, the party strip, the frame's EXIT) with its inputs
gated by the tutorial:

    menu      one page of tiles, the Dummy first and under the cursor; the
              others dimmed (the bar says they come after the tutorial).
              Only the tiles answer: LOOP, EXIT and the strip take no focus,
              B, SELECT and L/R are refused, A and a tap start nothing until
              the tutorial allows it
    minigame  the Dummy is the tutorial's (TutorialDummyTraining: the charge
              waits for the target strength); no EXIT button and no B while
              it is played; when it is over it tells the tutorial instead of
              leaving for the main screen

The player's remembered tile (runtime_globals.training_focus) is left as it
was. Ported 2026-11-20 from the old scene_training.SceneTraining.
"""

import pygame

from scenes.scene_training import SceneTraining
from core import runtime_globals


class TutorialTraining(SceneTraining):
    """The training menu under the tutorial's control."""

    #: What the bar says of a tile the tutorial does not play
    NOT_NOW = "After the tutorial"

    def __init__(self) -> None:
        # Tutorial control flags (set before the scene builds its tiles)
        self.allow_exit = False
        self.allow_button_selection = False
        self.on_training_selected_callback = None
        self.on_training_complete_callback = None
        self.on_charge_phase_started_callback = None
        self.on_training_animation_complete_callback = None
        self.tutorial_training_mode = False  # When True, the Dummy is TutorialDummyTraining
        self.tutorial_controlled = False  # When True, no way out of the Dummy and no scene change after it
        self.target_strength = 14
        self._last_phase = None
        # The cursor opens on the Dummy; the player's own tile stays theirs
        self._saved_focus = runtime_globals.training_focus
        runtime_globals.training_focus = "dummy"
        try:
            super().__init__()
        finally:
            runtime_globals.training_focus = self._saved_focus
        # Only the tiles take the focus (the arrows never reach LOOP, EXIT or
        # the strip, whose taps would leave or change the party's selection)
        for component in (self.loop_button, self.exit_button, self.back_button, self.pet_selector):
            if component is not None:
                component.focusable = False
        if self.grid:
            self.ui_manager.set_focused_component(self.grid)
        runtime_globals.game_console.log("[TutorialTraining] Tutorial training scene initialized")

    # ------------------------------------------------------------ the tiles
    def _cards(self):
        """One page: the Dummy first, then the others (dimmed by _playable)."""
        cards = super()._cards()
        dummy = [card for card in cards if card.key == "dummy"]
        rest = [card for card in cards if card.key not in ("dummy", "random")]
        per = getattr(self.grid, "items_per_page", 8) or 8
        return (dummy + rest)[:per]

    def _playable(self, key, targets=None):
        if key != "dummy":
            return self.NOT_NOW
        return super()._playable(key, targets)

    def _on_card(self, card):
        super()._on_card(card)
        runtime_globals.training_focus = self._saved_focus

    def _dummy_index(self):
        cards = self.grid.cards if self.grid else []
        return next((i for i, card in enumerate(cards) if card.key == "dummy"), 0)

    def get_dummy_training_rect(self):
        """The Dummy's tile in base 240 coordinates (the focus highlight)."""
        grid = self.grid
        if grid is None:
            return (8, 28, 53, 74)
        local = grid._cell_rect(self._dummy_index() % grid.items_per_page)
        base = grid.base_rect or pygame.Rect(self.GRID_RECT)
        return (base.x + local.x, base.y + local.y, local.w, local.h)

    # ------------------------------------------------------------ the tutorial's settings
    def set_allow_exit(self, allow: bool):
        self.allow_exit = allow

    def set_allow_button_selection(self, allow: bool, callback=None):
        """Let A or a tap start the Dummy; *callback* when it started."""
        self.allow_button_selection = allow
        self.on_training_selected_callback = callback
        if allow and self.grid:
            self.grid.go_to(self._dummy_index())
            self.ui_manager.set_focused_component(self.grid)

    def set_on_training_complete(self, callback):
        """*callback* when the charge reached the target strength."""
        self.on_training_complete_callback = callback

    def set_on_charge_phase_started(self, callback):
        self.on_charge_phase_started_callback = callback

    def set_tutorial_training_mode(self, enabled: bool, target_strength: int = 14):
        """The Dummy waits for the player's charge (TutorialDummyTraining)."""
        self.tutorial_training_mode = enabled
        self.target_strength = target_strength

    def set_tutorial_controlled(self, enabled: bool):
        self.tutorial_controlled = enabled

    def set_on_training_animation_complete(self, callback):
        """*callback* when the Dummy is over (it would leave for the main screen)."""
        self.on_training_animation_complete_callback = callback

    # ------------------------------------------------------------ the minigame
    def make_mode(self, key, spec):
        if key == "dummy" and self.tutorial_training_mode:
            from scenes.tutorial_scenes.tutorial_dummy_training import TutorialDummyTraining
            mode = TutorialDummyTraining(self.ui_manager, tutorial_mode=True,
                                         target_strength=self.target_strength)
            mode.set_on_charge_complete(self._on_charge_complete)
            if self.tutorial_controlled:
                mode.set_on_leave(self._on_training_left)
            runtime_globals.game_console.log("[TutorialTraining] Using TutorialDummyTraining")
            return mode
        return super().make_mode(key, spec)

    def start_training(self, key):
        started = super().start_training(key)
        if started and self.on_training_selected_callback:
            self.on_training_selected_callback()
        return started

    def _create_training_exit_button(self):
        """No EXIT on the tutorial's Dummy: there is no leaving it."""
        if not self.tutorial_controlled:
            super()._create_training_exit_button()

    def _on_charge_complete(self):
        if self.on_training_complete_callback:
            self.on_training_complete_callback()

    def _on_training_left(self):
        runtime_globals.game_console.log("[TutorialTraining] Training finished, waiting for tutorial")
        if self.on_training_animation_complete_callback:
            self.on_training_animation_complete_callback()

    def _watch_phase(self):
        """Tell the tutorial when READY gives way to the charge."""
        phase = getattr(self.mode, "phase", None) if self.mode is not None else None
        if self._last_phase == "alert" and phase == "charge" and self.on_charge_phase_started_callback:
            self.on_charge_phase_started_callback()
        self._last_phase = phase

    def update(self):
        self._watch_phase()
        super().update()
        self._watch_phase()

    # ------------------------------------------------------------ input
    def _refuse(self):
        runtime_globals.game_sound.play("cancel")
        return True

    def handle_event(self, event) -> bool:
        """Only what the tutorial has enabled gets through."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, _data = event
        mode = self.mode
        if mode is not None:
            # The Dummy: B would leave it for the menu while it is played
            if (event_type == mode.CANCEL and self.tutorial_controlled
                    and getattr(mode, "phase", None) in mode.PLAY_PHASES):
                return self._refuse()
            return super().handle_event(event)
        if event_type == "B":
            if self.allow_exit:
                return super().handle_event(event)
            return self._refuse()
        if event_type in ("SELECT", "L", "R"):
            return self._refuse()
        if event_type in ("A", "ENTER", "LCLICK") and not self.allow_button_selection:
            return self._refuse()
        return super().handle_event(event)

    def on_exit(self):
        """EXIT (pressed by hand, if it ever is): only when the tutorial allows it."""
        if self.allow_exit:
            super().on_exit()
        else:
            self._refuse()
