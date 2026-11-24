"""
Scene Battle (UI rework 3.0) - the Battle scene rebuilt on
scenes.base_scene.

Started 2026-11-12 as scene_battle_new.py beside the old scene, which it
replaced on 2026-11-21 (the old scene and its menu, adventure, versus and
protocol views are backed up under utilities/backups/src/scenes/).

The scene still hosts views (scenes.battle_views), one level each, and
changes between them with _change_view(name, **kwargs) as the old scene did.
Two kinds:

    reworked   on the frame (FRAMED_VIEWS): the title bar names the level,
               BACK steps back a level (the view's on_back(); a view with
               HAS_BACK False, the menu, has none and B leaves), EXIT leaves, the description bar describes
               the focused control. Built as view_class(scene, change_view,
               **kwargs). The tabs (battle_views.battle_tabs_view), a
               module's adventure (battle_views.adventure_trail_view,
               2026-11-17: in place of the journey and area choices, so a
               view going to either lands there), and since the same day
               the LINK screens (link_local_view, link_event_view,
               link_device_views, link_net_views) and the ARENA's
               (arena_screens; the tab reads arena_data). The networking,
               the serial exchange and the WiFiCom service stay in the
               connect_views (the old Connect scene's), driven through
               link_core (their "core"); an old name or "pet_selection"
               lands on the new screen (REPLACED, _route)
    old        not reworked yet (VIEWS): shown exactly as before, the frame
               hidden; their own title, buttons and B. The battles
               themselves (adventure_battle, versus_battle, event_link) fill
               the screen as ever; the adventure's battle is
               adventure_fight_view's (its choices between rounds reworked)

The first level is three tabs, ADVENTURE | ARENA | LINK
(battle_views.battle_tabs_view, 2026-11-14; utilities/claude/docs/
battle-scene-plan.md): the ADVENTURE tab is the old module choice, so a view
going back to "adventure_module_selection" lands there. JOGRESS moved to the
Status scene; ARMOR is on no tab until it has a new home (owner, 2026-11-14).
The Specials hub is gone (2026-11-21): codes are in the Library's SECRETS, a
device's shops in the Shop, its Event on LINK, its Bonus games in Training.
"""
import pygame

from core import runtime_globals
from scenes.base_scene import BaseScene
from scenes.battle_views import (
    JogressView,
    ArmorView,
    VersusBattleView,
    EventCommunicationView,
)
from scenes.battle_views.battle_tabs_view import BattleTabsView
from scenes.battle_views.adventure_trail_view import AdventureTrailView
from scenes.battle_views.adventure_fight_view import AdventureFightView
from scenes.battle_views.arena_screens import (HistoryView, MatchView, RanksView, ResultsView, RulesView,
                                               TeamView)
from scenes.battle_views.link_device_views import (DComFrontView, DComLinkView, WiFiComFrontView,
                                                   WiFiComOnlineView)
from scenes.battle_views.link_event_view import EventView
from scenes.battle_views.link_net_views import DiscordScreen, VersusScreen, WifiView
from scenes.battle_views.link_local_view import LocalView
# An Event Communication with a real Twin runs through the DCom view.
from scenes.connect_views.dcom_view import DComView
# The DigiXros chooser before a D-Com or WiFiCom battle, as it was
from scenes.connect_views.xros_view import XrosView
# Discord's code entry, as it was
from scenes.connect_views.link_dialog_view import LinkDialogView


class SceneBattle(BaseScene):
    """The Battle scene on the reworked frame."""

    THEME = "RED"
    TITLE = "BATTLE"
    MOTIF = "chevron"
    HAS_BACK = True

    #: Views on the frame
    FRAMED_VIEWS = {
        "main_menu": BattleTabsView,
        "adventure": AdventureTrailView,
        "local": LocalView,
        "event": EventView,
        "arena_match": MatchView,
        "arena_team": TeamView,
        "arena_ranks": RanksView,
        "arena_history": HistoryView,
        "arena_rules": RulesView,
        "arena_results": ResultsView,
        "dcom": DComFrontView,
        "dcom_link": DComLinkView,
        "wificom": WiFiComFrontView,
        "wificom_online": WiFiComOnlineView,
        "wifi": WifiView,
        "discord": DiscordScreen,
        "battle_confirm": VersusScreen,
        "event_communication": EventCommunicationView,
        "link_dialog": LinkDialogView,
    }
    #: Views a reworked one took the place of: (view, kwargs) opened instead
    REPLACED = {
        "adventure_module_selection": ("main_menu", {"tab": "adventure"}),
        "adventure_journey_selection": ("adventure", {}),
        "adventure_area_selection": ("adventure", {}),
        "versus": ("local", {}),
        "protocol": ("local", {}),
        "arena": ("main_menu", {"tab": "arena"}),
        "arena_team_creation": ("arena_team", {}),
        "arena_standings": ("arena_ranks", {}),
        "arena_reclaim": ("arena_results", {}),
        "wificom_warning": ("wificom", {}),
        "wifi_hosting": ("wifi", {}),
    }
    #: Views not reworked yet, shown as they were
    VIEWS = {
        "jogress": JogressView,
        "armor": ArmorView,
        "versus_battle": VersusBattleView,
        "adventure_battle": AdventureFightView,
        "event_link": DComView,
        "xros": XrosView,
    }
    #: Views that are the battle itself: no UI drawn under them
    BATTLES = ("versus_battle", "adventure_battle")

    def __init__(self) -> None:
        self.current_view = None
        self.current_view_name = None
        self.view_kwargs = {}
        self._frame_parts = []
        self._frame_shown = True
        #: The Discord client (link_net_views.scene_discord), made when needed
        self.discord = None
        super().__init__()

        # Opened by an event's encounter, coming back to the view that opened
        # another scene, or on the menu
        if runtime_globals.special_encounter:
            # A 4th element names the specific enemy (Friend encounters), a
            # 5th the journey (models.journey); older callers pass only
            # module/area/round.
            enc = list(runtime_globals.special_encounter)
            module_name, area, round_num = enc[0], enc[1], enc[2]
            encounter_name = enc[3] if len(enc) > 3 else None
            journey = enc[4] if len(enc) > 4 else None
            runtime_globals.special_encounter = []
            from utils.module_utils import get_module
            module = get_module(module_name)
            self._change_view("adventure_battle", module=module, area=area, round_num=round_num,
                              is_special_encounter=True, encounter_name=encounter_name,
                              journey=journey)
        elif runtime_globals.scene_battle_initial_view:
            # Back from another scene to this view (an arena replay)
            view, kwargs = runtime_globals.scene_battle_initial_view
            runtime_globals.scene_battle_initial_view = None
            self._change_view(view, **kwargs)
        else:
            self._change_view("main_menu")
        runtime_globals.game_console.log("[SceneBattle] Battle initialized.")

    # ------------------------------------------------------------ the frame
    def _build_frame(self):
        super()._build_frame()
        self._frame_parts = [c for c in (self.background, self.title_bar, self.back_button,
                                         self.exit_button, self.description_bar) if c is not None]

    def _show_frame(self, shown):
        """The frame for a reworked view; hidden under an old one, which has
        its own background, title and buttons."""
        if shown == self._frame_shown:
            return
        self._frame_shown = shown
        for component in self._frame_parts:
            component.visible = shown
            component.focusable = shown and component in (self.back_button, self.exit_button)
        self.ui_manager.master_ui_dirty = True

    def _show_back(self, shown):
        """BACK only where there is a level to go back to (the menu has none:
        owner, 2026-11-12)."""
        button = self.back_button
        if button is not None and (button.visible, button.focusable) != (shown, shown):
            button.visible = button.focusable = shown
            self.ui_manager.master_ui_dirty = True

    def framed(self):
        """Whether the view shown is a reworked one."""
        return self.current_view_name in self.FRAMED_VIEWS

    # ------------------------------------------------------------ views
    def _change_view(self, view_name, **kwargs):
        """Change to view *view_name* (kwargs for its constructor)."""
        if self.current_view:
            try:
                self.current_view.cleanup()
            except Exception as e:
                runtime_globals.game_console.log(
                    f"[SceneBattle] Error cleaning up view {self.current_view_name}: {e}")
        view_name, kwargs = self._route(view_name, kwargs)
        if view_name in self.REPLACED:
            view_name, kwargs = self.REPLACED[view_name][0], {**self.REPLACED[view_name][1], **kwargs}
        if view_name not in self.FRAMED_VIEWS and view_name not in self.VIEWS:
            runtime_globals.game_console.log(f"[SceneBattle] ERROR: Unknown view '{view_name}'")
            return
        self.current_view_name = view_name
        self.view_kwargs = kwargs
        framed = view_name in self.FRAMED_VIEWS
        self._show_frame(framed)
        try:
            if framed:
                view_class = self.FRAMED_VIEWS[view_name]
                self.current_view = None
                self.current_view = view_class(self, self._change_view, **kwargs)
                # A view may name its level itself (the adventure: its module)
                self.set_title(getattr(self.current_view, "title", None) or getattr(view_class, "TITLE", self.TITLE))
                self._show_back(getattr(view_class, "HAS_BACK", True))
            else:
                self.current_view = self.VIEWS[view_name](self.ui_manager, self._change_view, **kwargs)
            runtime_globals.game_console.log(f"[SceneBattle] Changed to view: {view_name}")
        except Exception as e:
            runtime_globals.game_console.log(f"[SceneBattle] ERROR creating view {view_name}: {e}")
            import traceback
            runtime_globals.game_console.log(f"[SceneBattle] Traceback: {traceback.format_exc()}")
            raise
        self.ui_manager.master_ui_dirty = True

    @staticmethod
    def _route(view_name, kwargs):
        """An old view's way back to picking a Digimon ("pet_selection" and
        its mode) lands on the LINK screen of that mode."""
        if view_name == "pet_selection":
            if kwargs.get("is_dcom_mode"):
                return "dcom", {}
            if kwargs.get("is_wificom_mode"):
                return "wificom", {}
            if kwargs.get("is_online_mode"):
                return "discord", {}
            return "wifi", {}
        return view_name, kwargs

    # ------------------------------------------------------------ leaving
    def on_back(self):
        """BACK and B on a reworked view: a level back, or out at the first."""
        view = self.current_view
        if view is not None and getattr(view, "on_back", None) and view.on_back():
            runtime_globals.game_sound.play("cancel")
            return
        self.on_exit()

    # ------------------------------------------------------------ loop
    def update(self):
        if self.framed():
            super().update()
        else:
            self.ui_manager.update()
        if self.current_view:
            self.current_view.update()
        # A journey's own background behind its battle (battle.json
        # `background`), the player's behind everything else
        encounter = getattr(self.current_view, "battle_encounter", None)
        wanted = getattr(encounter, "background", None)
        self.window_background.set_override(wanted() if callable(wanted) else None)

    def draw(self, surface: pygame.Surface):
        if self.framed():
            super().draw(surface)
        else:
            self.window_background.draw(surface)
            # A battle draws its own screen; only its HP bars and menus
            if self.current_view_name not in self.BATTLES:
                self.ui_manager.draw(surface)
        if self.current_view:
            self.current_view.draw(surface)

    def plays_own_input_sounds(self):
        """A battle in progress reads presses as play (dispatch_input leaves it be)."""
        return str(self.current_view_name or "").endswith("_battle")

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            # Raw pygame events (physical keyboard) go to views that want
            # them: the password view's code entry uses TEXTINPUT/KEYDOWN.
            if hasattr(event, "type") and self.current_view and hasattr(self.current_view, "handle_raw_event"):
                return self.current_view.handle_raw_event(event)
            return False
        if self.framed():
            if self.current_view and self.current_view.handle_event(event):
                return True
            return super().handle_event(event)
        # A view not on the frame: its own components, then the view
        event_type, _data = event
        if event_type == "MOUSE_MOTION":
            # The view first (a minigame's shake), then the UI's hover
            if self.current_view:
                self.current_view.handle_event(event)
            self.ui_manager.handle_event(event)
            return True
        if self.ui_manager.handle_event(event):
            return True
        if self.current_view:
            self.current_view.handle_event(event)
        return True
