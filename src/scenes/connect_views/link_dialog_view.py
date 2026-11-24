"""
LinkDialogView - Discord account linking, on the Battle scene's frame (UI
rework 3.0, 2026-11-21: battle_rest_mockups.py, DISCORD): the pairing code's
boxes and CONFIRM (ui.components.code_form); the frame's BACK cancels.
"""
from core import runtime_globals
from ui import library_kit as kit
from ui.components.code_form import CodeForm, FormPicture

HINT = "Use !link in Discord to get code"


class LinkDialogView:
    """Discord account linking dialog view."""

    TITLE = "DISCORD"
    HAS_BACK = True

    def __init__(self, scene, change_view_callback,
                 is_online_mode=False, return_view="main_menu", discord_module=None):
        """Initialize the link dialog view.

        Args:
            scene: The Battle scene (the frame)
            change_view_callback: Callback to change to another view
            is_online_mode: Whether this is for online mode
            return_view: View to return to after linking (or cancelling)
            discord_module: Reference to the Discord module
        """
        self.scene = scene
        self.ui_manager = scene.ui_manager
        self.change_view = change_view_callback
        self.is_online_mode = is_online_mode
        self.return_view = return_view
        self.discord = discord_module

        self.picture = FormPicture(self._paint)
        self.ui_manager.add_component(self.picture)
        self.form = CodeForm(self.ui_manager, 66, 4, self._on_confirm, HINT, 158)
        self.code_entry = self.form.entry
        self.confirm_button = self.form.confirm
        runtime_globals.game_console.log("[LinkDialogView] UI setup complete")

    @staticmethod
    def _paint(canvas, P):
        kit.T(canvas, "ENTER PAIRING CODE", 120, 22, P["title"], "c")
        kit.T(canvas, HINT, 120, 102, P["text"], "c")

    def _say(self, words):
        self.form.say(words, bar=self.scene.description_bar)

    def _on_confirm(self):
        """CONFIRM, or OK on the keypad."""
        code = self.form.text()
        if len(code) != 4:
            self._say("Please enter a 4-character code")
            return

        runtime_globals.game_console.log(f"[LinkDialogView] Attempting to link with code: {code}")

        try:
            if self.discord:
                if self.discord.login(code):
                    runtime_globals.game_console.log(f"[LinkDialogView] Linked as: {self.discord.get_account_name()}")
                    runtime_globals.game_sound.play("menu")

                    # Return to appropriate view
                    if self.is_online_mode:
                        self.change_view("pet_selection", is_online_mode=True)
                    else:
                        self.change_view(self.return_view)
                elif getattr(self.discord, "last_error", None) == "offline":
                    self._say("Discord is offline")
                else:
                    self._say("Invalid or expired code")
            else:
                self._say("Discord not available")
        except Exception as e:
            runtime_globals.game_console.log(f"[LinkDialogView] Link error: {e}")
            self._say(f"Error: {str(e)}")

    def on_back(self):
        """The frame's BACK and B."""
        self.change_view(self.return_view)
        return True

    def update(self):
        pass

    def draw(self, surface):
        self.form.draw(surface)

    def handle_raw_event(self, event):
        """Physical-keyboard input forwarded by the Battle scene."""
        return self.form.handle_raw(event)

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        return self.form.handle_event(event)

    def cleanup(self):
        """Cleanup when view is destroyed."""
        self.form.remove()
        if self.picture in self.ui_manager.components:
            self.ui_manager.remove_component(self.picture)
        self.ui_manager.master_ui_dirty = True
        runtime_globals.game_console.log("[LinkDialogView] Cleanup complete")
