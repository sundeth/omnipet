"""
Tutorial Main Game Scene
The main screen under the tutorial's control: only the icon a step asks for
answers, and the arrows move the menu's cursor.

A press on the asked icon is the main menu's own press (WindowMenu.press: ui.
press's white swell, 0.2 s; UI rework 3.0) and the tutorial is told when it is
over, as the game opens a scene then; Clean (index 4) runs the real wash on
this screen. Another icon shakes (WindowMenu.refuse) with "cancel", as an icon
that cannot open now does in the game.
"""

from scenes.scene_maingame import SceneMainGame
from core import runtime_globals

#: The icons (WindowMenu): the top row 0-4, the bottom row 5-8, the call sign 9
CLEAN = 4
CALL_SIGN = 9


class TutorialMainGame(SceneMainGame):
    """
    Tutorial-controlled version of SceneMainGame.
    Overrides input handling to give tutorial full control.
    """

    def __init__(self) -> None:
        """Initialize the tutorial main game scene."""
        super().__init__()

        # Tutorial control flags
        self.allow_menu_selection = False
        self.allowed_menu_index = None  # Which menu index is allowed (None = any)
        self.on_menu_selected_callback = None
        self.allow_navigation = True
        self.on_cleaning_complete_callback = None  # Callback when cleaning animation finishes
        # The clock screensaver must never kick in mid-tutorial.
        self._screensaver_disabled = True

        runtime_globals.game_console.log("[TutorialMainGame] Tutorial main game scene initialized")

    def set_allow_menu_selection(self, allow: bool, allowed_index=None, callback=None):
        """
        Set whether menu selection is allowed.

        Args:
            allow: Whether any menu selection is allowed
            allowed_index: If set, only this menu index can be selected
            callback: Called when valid menu is selected (its press over)
        """
        self.allow_menu_selection = allow
        self.allowed_menu_index = allowed_index
        self.on_menu_selected_callback = callback

    def set_on_cleaning_complete(self, callback):
        """Set callback for when cleaning animation completes."""
        self.on_cleaning_complete_callback = callback

    def _refuse(self, index=-1):
        runtime_globals.game_sound.play("cancel")
        if 0 <= index < CALL_SIGN:
            self.menu.refuse(index)
        return True

    def _chosen(self, index):
        callback = self.on_menu_selected_callback
        if callback:
            callback(index)

    def handle_event(self, event) -> bool:
        """
        Handle input events with tutorial control.
        Only allows actions that the tutorial has enabled.
        """
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, event_data = event

        # Handle A button or click - menu selection
        if event_type in ["A", "LCLICK"]:
            if not self.allow_menu_selection:
                return True
            if self.menu.pressing:
                return True                     # one press at a time
            # A click or tap selects the icon under it (only the mouse's
            # hover sets the index, so a tap left it at -1); one off the
            # icons selects nothing and is refused below.
            if event_type == "LCLICK" and isinstance(event_data, dict) and "pos" in event_data:
                runtime_globals.main_menu_index = self.menu.get_menu_index_at(event_data["pos"])
            index = runtime_globals.main_menu_index
            if self.allowed_menu_index is not None and index != self.allowed_menu_index:
                return self._refuse(index)
            if index == CLEAN:
                # The wash runs here, on the main screen (its own press)
                result = super().handle_event(event)
                self._chosen(index)
                return result
            if not 0 <= index < CALL_SIGN:
                return self._refuse(index)
            # Every other icon would open its scene: the tutorial opens its
            # own once the press is over
            self.menu.press(index, lambda: self._chosen(index))
            return True

        # Handle B button - typically does nothing in main game
        if event_type == "B":
            return True

        # Handle navigation
        if event_type in ["UP", "DOWN", "LEFT", "RIGHT"]:
            if self.allow_navigation:
                return super().handle_event(event)
            return True

        return True

    def update_cleaning(self) -> None:
        """Override cleaning update to notify tutorial when complete."""
        was_cleaning = self.cleaning
        super().update_cleaning()

        # Detect when cleaning just finished
        if was_cleaning and not self.cleaning:
            if self.on_cleaning_complete_callback:
                runtime_globals.game_console.log("[TutorialMainGame] Cleaning complete, notifying tutorial")
                self.on_cleaning_complete_callback()
