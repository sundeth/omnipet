"""
The Discord relay's client (Omninet's /api/v1/discord routes): the linked
account and the battle rooms. The Battle scene's DISCORD screen
(battle_views.link_net_views) keeps one a scene, and the DiscordView core
(connect_views.discord_view) is given it.

Moved 2026-11-21 out of the old Connect scene (scene_connect.py, backed up
under utilities/backups/src/scenes/), unchanged.
"""
import os

from core import runtime_globals


class DiscordModule:
    """Simple Discord client for online battles."""
    
    def __init__(self):
        """Initialize Discord client."""
        import json
        import os
        import core.constants as constants
        
        # The relay is part of Omninet (its /api/v1/discord routes exist where
        # the server has a bot token); it was http://localhost:5000
        from services.omninet_service import omninet_service
        self.bot_url = (omninet_service._get_base_url().rstrip('/')
                        + getattr(constants, 'DISCORD_API_PATH', '/api/v1/discord'))
        self.client = self
        self.is_connected = False
        self.linked_account = None
        self.account_name = None
        self.user_id = None
        self.current_room_id = None
        self.last_error = None
        
        # Load saved data
        self._load_data()
        runtime_globals.game_console.log(f"[DiscordModule] Initialized with bot URL: {self.bot_url}")
    
    #: Where the linked account is kept when set (the test harness points it
    #: at each run's temporary save folder). None: discord_data.json in the
    #: base save folder, beside Omninet's device credentials -- the app's
    #: storage on Android, where a cwd-relative "save" is not.
    SAVE_PATH = None

    def _get_save_path(self):
        if DiscordModule.SAVE_PATH:
            return DiscordModule.SAVE_PATH
        from core.game_globals import _get_base_save_dir
        return os.path.join(_get_base_save_dir(), "discord_data.json")
    
    def _save_data(self):
        """Save linked account data."""
        import json
        import os
        try:
            path = self._get_save_path()
            folder = os.path.dirname(path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            data = {
                "linked_account": self.linked_account,
                "account_name": self.account_name,
                "user_id": self.user_id
            }
            with open(path, 'w') as f:
                json.dump(data, f)
            runtime_globals.game_console.log("[DiscordModule] Saved account data")
        except Exception as e:
            runtime_globals.game_console.log(f"[DiscordModule] Failed to save: {e}")
    
    def _load_data(self):
        """Load linked account data."""
        import json
        import os
        try:
            path = self._get_save_path()
            if os.path.exists(path):
                with open(path, 'r') as f:
                    data = json.load(f)
                    self.linked_account = data.get("linked_account")
                    self.account_name = data.get("account_name")
                    self.user_id = data.get("user_id")
                    if self.linked_account:
                        runtime_globals.game_console.log(f"[DiscordModule] Loaded saved login: {self.account_name}")
        except Exception as e:
            runtime_globals.game_console.log(f"[DiscordModule] Failed to load: {e}")
    
    def check_connection(self) -> bool:
        """Check if Discord bot is reachable."""
        import requests
        try:
            response = requests.get(f"{self.bot_url}/health", timeout=2)
            is_ok = response.status_code == 200
            runtime_globals.game_console.log(f"[DiscordModule] Connection check: {is_ok}")
            return is_ok
        except Exception as e:
            runtime_globals.game_console.log(f"[DiscordModule] Connection failed: {e}")
            return False
    
    def get_account_name(self):
        """Get linked Discord account name."""
        return self.account_name
    
    def login(self, pairing_code: str) -> bool:
        """Link account with Discord. On failure ``last_error`` says why:
        "offline" (the server has no Discord relay, or cannot be reached) or
        "invalid" (the relay does not know the code)."""
        import requests
        self.last_error = None
        try:
            runtime_globals.game_console.log(f"[DiscordModule] Linking with code: {pairing_code}")
            response = requests.post(
                f"{self.bot_url}/link",
                json={"code": pairing_code},
                timeout=5
            )
            if response.status_code != 200:
                # The relay answers an unknown code with its own {"error"};
                # a server without the relay (no bot token) has no such
                # route at all, and FastAPI's {"detail": "Not Found"} comes
                # back instead.
                try:
                    relay_answer = "error" in response.json()
                except ValueError:
                    relay_answer = False
                self.last_error = "invalid" if relay_answer else "offline"
            if response.status_code == 200:
                data = response.json()
                self.linked_account = pairing_code.upper()
                self.account_name = data.get('username')
                self.user_id = data.get('user_id')
                self._save_data()
                runtime_globals.game_console.log(f"[DiscordModule] Linked as: {self.account_name}")
                return True
            else:
                runtime_globals.game_console.log(f"[DiscordModule] Link failed: {response.text}")
                return False
        except Exception as e:
            runtime_globals.game_console.log(f"[DiscordModule] Link exception: {e}")
            self.last_error = "offline"
            return False
    
    # -- Battle rooms (the relay's game rooms) ------------------------------
    def _request(self, method, path, payload=None):
        """(status, JSON or None); (0, None) when the relay cannot be reached."""
        import requests
        try:
            response = requests.request(method, f"{self.bot_url}{path}", json=payload, timeout=5)
            try:
                return response.status_code, response.json()
            except ValueError:
                return response.status_code, None
        except Exception as e:
            runtime_globals.game_console.log(f"[DiscordModule] {method} {path} failed: {e}")
            return 0, None

    def get_available_rooms(self):
        """The rooms open on the relay: [{id, room_id, name, host, status, ...}]."""
        status, data = self._request("GET", "/rooms")
        return data if status == 200 and isinstance(data, list) else []

    def create_room(self, room_name):
        """A new room hosted by this account: {room_id, room_code} or None."""
        status, data = self._request("POST", "/room", {
            "host": self.account_name or "Tamer", "name": room_name, "user_id": self.user_id})
        if status == 200 and isinstance(data, dict) and data.get("success"):
            self.current_room_id = data.get("room_id")
            return data
        return None

    def join_room(self, room_id):
        status, data = self._request("POST", f"/room/{room_id}/join", {
            "player": self.account_name or "Tamer", "user_id": self.user_id})
        if status == 200 and isinstance(data, dict) and data.get("success"):
            self.current_room_id = room_id
            return True
        return False

    def poll_room(self):
        """The current room's status ({status, host, guests, opponent,
        data_queue}), or None."""
        if not self.current_room_id:
            return None
        status, data = self._request("GET", f"/room/{self.current_room_id}/status")
        return data if status == 200 and isinstance(data, dict) else None

    def send_room_data(self, data):
        if not self.current_room_id:
            return False
        status, _ = self._request("POST", f"/room/{self.current_room_id}/data", data)
        return status == 200

    def room_link(self, room_id, is_host):
        """A battle link through room *room_id* (battle.relay_link)."""
        from battle.relay_link import RelayLink

        def post(data):
            status, _ = self._request("POST", f"/room/{room_id}/data", data)
            return status == 200

        def fetch():
            status, data = self._request("GET", f"/room/{room_id}/status")
            if status == 200 and isinstance(data, dict):
                return data.get("data_queue") or []
            # A room the relay no longer has is gone; anything else (the
            # network) is tried again.
            return None if status == 404 else []

        return RelayLink(post, fetch, "host" if is_host else "guest", peer=room_id)

    def logout(self):
        """Unlink account."""
        import os
        self.linked_account = None
        self.account_name = None
        self.user_id = None
        try:
            path = self._get_save_path()
            if os.path.exists(path):
                os.remove(path)
                runtime_globals.game_console.log("[DiscordModule] Saved data deleted")
        except Exception as e:
            runtime_globals.game_console.log(f"[DiscordModule] Failed to delete data: {e}")
