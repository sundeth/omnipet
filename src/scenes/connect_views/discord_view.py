"""
DiscordView - Discord online battles
Handles room browsing, hosting, and Discord-based matchmaking
"""
import time
import threading

from ui.ui_manager import UIManager
from core import runtime_globals
from scenes.connect_views import Line


class DiscordView:
    """Discord battle view for online matchmaking."""

    def __init__(self, ui_manager: UIManager, change_view_callback,
                 selected_pets=None, is_online_mode=True, discord_module=None):
        """Initialize the Discord view.

        Args:
            ui_manager: The UI manager instance
            change_view_callback: Callback to change to another view
            selected_pets: List of selected pets for battle
            is_online_mode: Whether this is online mode
            discord_module: Reference to the Discord module
        """
        self.ui_manager = ui_manager
        self.change_view = change_view_callback
        self.selected_pets = selected_pets or []
        self.discord = discord_module

        # State
        self.phase = "host_join"  # host_join, browsing, hosting, polling
        self.is_host = False
        self.current_room_id = None
        self.available_rooms = []

        # Polling state
        self._polling = False
        self._poll_thread = None

        # What the screen reads (battle_views.link_net_views.DiscordScreen):
        # the phase, the rooms found and these lines
        self.browser_status = Line("Searching...")
        self.host_status = Line("Creating Room...")

        self._show_phase("host_join")

    def _show_phase(self, phase):
        """Go to *phase*: the browser asks for the rooms again."""
        self.phase = phase
        if phase == "browsing":
            self._refresh_rooms()

    def _start_hosting(self):
        """Start hosting a Discord room."""
        self.is_host = True
        self._show_phase("hosting")

        # Create room in background
        threading.Thread(target=self._create_room_async, daemon=True).start()

    def _create_room_async(self):
        """Background thread to create a room."""
        try:
            if self.discord:
                room_name = f"{self.discord.get_account_name()}'s Room"

                result = self.discord.create_room(room_name)
                if result:
                    self.current_room_id = result.get('room_id', result.get('id'))
                    self._hosting_created = True
                else:
                    self._hosting_error = "Failed to create room"
            else:
                self._hosting_error = "Discord not connected"
        except Exception as e:
            self._hosting_error = str(e)

    def _refresh_rooms(self):
        """Refresh the room list."""
        self.browser_status.set_text("Searching...")
        threading.Thread(target=self._fetch_rooms_async, daemon=True).start()

    def _fetch_rooms_async(self):
        """Background thread to fetch rooms."""
        try:
            if self.discord:
                rooms = self.discord.get_available_rooms()
                self._fetched_rooms = rooms or []
                self._rooms_updated = True
            else:
                self._fetched_rooms = []
                self._rooms_updated = True
        except Exception as e:
            runtime_globals.game_console.log(f"[DiscordView] Room fetch error: {e}")
            self._fetched_rooms = []
            self._rooms_updated = True

    def _on_room_select(self, index):
        """Room selected from list."""
        if index < len(self.available_rooms):
            room = self.available_rooms[index]
            runtime_globals.game_sound.play("menu")
            self._join_room(room)

    def _join_room(self, room):
        """Join a Discord room."""
        self.is_host = False
        self.current_room_id = room.get('room_id', room.get('id'))

        try:
            if self.discord and self.discord.join_room(self.current_room_id):
                runtime_globals.game_console.log(f"[DiscordView] Joined room {self.current_room_id}")
                self._start_polling()
                self.change_view("battle_confirm",
                                 connection_mode="discord",
                                 is_host=False,
                                 enemy_name=room.get('host', ''),
                                 selected_pets=self.selected_pets,
                                 is_online_mode=True,
                                 discord_room_id=self.current_room_id)
            else:
                runtime_globals.game_console.log("[DiscordView] Failed to join room")
                self.browser_status.set_text("Failed to join room")
        except Exception as e:
            runtime_globals.game_console.log(f"[DiscordView] Join error: {e}")
            self.browser_status.set_text(f"Error: {str(e)}")

    def _start_polling(self):
        """Start polling for room updates."""
        self._polling = True
        self._poll_thread = threading.Thread(target=self._poll_room_async, daemon=True)
        self._poll_thread.start()

    def _poll_room_async(self):
        """Background thread to poll room for updates."""
        while self._polling:
            try:
                if self.discord and self.current_room_id:
                    data = self.discord.poll_room()
                    if data:
                        # Check for opponent
                        if data.get('opponent') or data.get('player2'):
                            self._opponent_name = data.get('opponent') or data.get('player2')
                            self._discord_opponent_found = True
            except Exception as e:
                runtime_globals.game_console.log(f"[DiscordView] Poll error: {e}")
            time.sleep(1.0)

    def _on_refresh(self):
        """Refresh button clicked."""
        runtime_globals.game_sound.play("menu")
        self._refresh_rooms()

    def _on_host_cancel(self):
        """Host cancel button clicked."""
        runtime_globals.game_sound.play("cancel")
        self._polling = False
        self._show_phase("host_join")

    def update(self):
        """Update the view."""
        # Handle room fetch result
        if getattr(self, '_rooms_updated', False):
            self._rooms_updated = False
            rooms = getattr(self, '_fetched_rooms', [])
            self.available_rooms = rooms

            if not rooms:
                self.browser_status.set_text("No rooms found")
            else:
                self.browser_status.set_text(f"Found {len(rooms)} room(s)")

        # Handle hosting creation result
        if getattr(self, '_hosting_created', False):
            self._hosting_created = False
            self.host_status.set_text("Room Created!\nWaiting for opponent...")
            self._start_polling()

        if getattr(self, '_hosting_error', None):
            error = self._hosting_error
            self._hosting_error = None
            self.host_status.set_text(f"Error: {error}")

        # Handle opponent found
        if getattr(self, '_discord_opponent_found', False):
            self._discord_opponent_found = False
            self.change_view("battle_confirm",
                             connection_mode="discord",
                             is_host=self.is_host,
                             enemy_name=getattr(self, '_opponent_name', '') or '',
                             selected_pets=self.selected_pets,
                             is_online_mode=True,
                             discord_room_id=self.current_room_id)

    def draw(self, surface):
        """Draw view-specific elements."""
        pass

    def handle_event(self, event):
        """Nothing: its screen takes the input (link_core.CoreScreen passes
        presses to a core only while its charge minigame runs, and this one
        has none)."""
        return False

    def cleanup(self):
        """Cleanup when view is destroyed."""
        self._polling = False
        runtime_globals.game_console.log("[DiscordView] Cleanup complete")
