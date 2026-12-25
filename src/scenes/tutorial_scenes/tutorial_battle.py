"""
Tutorial Battle Scene
The Battle scene the game opens (scenes.scene_battle, UI rework 3.0)
with its way to the Tutorial module's adventure gated by the tutorial:

    tabs       the ADVENTURE tab, the cursor on the Tutorial's card; every
               other card dimmed (the bar says it comes after the tutorial),
               the tabs do not turn (TutorialTabsView)
    adventure  the Tutorial's screen: FIGHT only; the trail, VIEW and the
               rest dimmed, BACK and the journey list refused
               (TutorialTrailView)
    battle     the adventure's battle as ever (adventure_fight_view); its
               return to the main screen tells the tutorial instead (the
               battle encounter's change_scene is patched while it runs;
               SceneTutorial puts it back on its end or a skip)

EXIT, BACK and B never leave. The views keep their own session memory (the
tab, the card and area last used) apart from the game's.
Ported 2026-11-20 from the old Battle scene (before UI rework 3.0).
"""

from scenes.scene_battle import SceneBattle
from scenes.battle_views.battle_tabs_view import TABS, BattleTabsView
from scenes.battle_views.adventure_trail_view import AdventureTrailView
from scenes.tutorial_scenes.tutorial_focus import to_base
from core import game_globals, runtime_globals

#: The tutorial's module, and its card on the ADVENTURE tab
TUTORIAL = "Tutorial"
TUTORIAL_CARD = f"adv:{TUTORIAL}"
#: What the bar says of what the tutorial does not open
NOT_NOW = "After the tutorial"


def _refuse():
    runtime_globals.game_sound.play("cancel")
    return True


class TutorialTabsView(BattleTabsView):
    """The ADVENTURE tab with only the Tutorial's card to open."""

    #: Its own session memory (the game's tab and cards are left as they were)
    _tab = "adventure"
    _focus = {}

    def __init__(self, scene, change_view_callback, tab=None, **kwargs):
        super().__init__(scene, change_view_callback, tab="adventure", **kwargs)
        self.show_card(TUTORIAL_CARD)
        self.scene.set_description(self.grid.description)

    def _build_adventure(self):
        cards, rects, area, header = super()._build_adventure()
        for card in cards:
            if card.key != TUTORIAL_CARD:
                card.disabled = NOT_NOW
        return cards, rects, area, header

    def _turn(self, step):
        """The tabs stay on ADVENTURE."""
        return _refuse()

    def _pick_tab(self, index):
        if index != [key for key, _label in TABS].index(self.tab):
            _refuse()


class TutorialTrailView(AdventureTrailView):
    """The Tutorial's adventure screen with only FIGHT to press."""

    _boards = set()
    _picked = {}
    _journeys = {}
    #: What the bar says of the tiles that are not FIGHT
    NOTES = {"trail": "Press FIGHT to battle here"}

    def __init__(self, scene, change_view_callback, **kwargs):
        super().__init__(scene, change_view_callback, **kwargs)
        # The strip's taps would choose who fights: the arrows never reach it
        self.strip.selector.focusable = False

    def _card(self, key, size):
        card = super()._card(key, size)
        if key != "fight":
            card.disabled = self.NOTES.get(key, NOT_NOW)
        return card

    def _act(self, card):
        if card.key == "fight" or card.key.startswith("pick:"):
            super()._act(card)
        else:
            _refuse()

    def fight(self):
        # The adventure the player last fought stays theirs
        last = getattr(game_globals, "last_adventure_module", None)
        super().fight()
        game_globals.last_adventure_module = last

    def on_back(self):
        _refuse()
        return True


class TutorialBattle(SceneBattle):
    """The Battle scene under the tutorial's control."""

    FRAMED_VIEWS = dict(SceneBattle.FRAMED_VIEWS, main_menu=TutorialTabsView, adventure=TutorialTrailView)

    def __init__(self) -> None:
        # Tutorial control flags
        self.allow_adventure_selection = False
        self.allow_fight_selection = False
        self.battle_in_progress = False
        self.on_adventure_callback = None
        self.on_fight_callback = None
        self.on_battle_complete_callback = None
        # The scene opens on its tabs: an encounter or a view the game left
        # for the Battle scene waits for the real one
        waiting = (runtime_globals.special_encounter, runtime_globals.scene_battle_initial_view)
        runtime_globals.special_encounter = []
        runtime_globals.scene_battle_initial_view = None
        try:
            super().__init__()
        finally:
            runtime_globals.special_encounter, runtime_globals.scene_battle_initial_view = waiting
        runtime_globals.game_console.log("[TutorialBattle] Tutorial battle scene initialized")

    # ------------------------------------------------------------ the tutorial's settings
    def set_allow_adventure_selection(self, allow: bool, callback=None):
        """Let the Tutorial's card open its adventure; *callback* when it did."""
        self.allow_adventure_selection = allow
        self.on_adventure_callback = callback
        if allow and self.current_view_name == "main_menu":
            self.current_view.show_card(TUTORIAL_CARD)
            self.ui_manager.set_focused_component(self.current_view.grid)

    def set_allow_fight_selection(self, allow: bool, callback=None):
        """Let FIGHT start the battle; *callback* when it started."""
        self.allow_fight_selection = allow
        self.on_fight_callback = callback
        view = self.current_view
        if allow and self.current_view_name == "adventure":
            index = next((i for i, c in enumerate(view.grid.cards) if c.key == "fight"), None)
            if index is not None:
                view.grid.go_to(index)
            self.ui_manager.set_focused_component(view.grid)

    def set_on_battle_complete(self, callback):
        self.on_battle_complete_callback = callback

    # ------------------------------------------------------------ views
    def _change_view(self, view_name, **kwargs):
        super()._change_view(view_name, **kwargs)
        name = self.current_view_name
        if name == "adventure" and self.on_adventure_callback:
            self.on_adventure_callback()
        elif name == "adventure_battle":
            self.battle_in_progress = True
            self._patch_battle_encounter()
            if self.on_fight_callback:
                self.on_fight_callback()

    def _patch_battle_encounter(self):
        """The battle's return to the main game tells the tutorial instead.

        The encounter (battle.battle_encounter) calls the change_scene it
        imported from utils.scene_utils: replacing the name in that module
        intercepts its "game"."""
        import battle.battle_encounter as battle_encounter_module
        from utils import scene_utils
        original = scene_utils.change_scene

        def patched_change_scene(scene_name: str, **kwargs):
            if scene_name != "game":
                original(scene_name, **kwargs)
                return
            runtime_globals.game_console.log("[TutorialBattle] Battle exit intercepted via patched change_scene")
            # Put back at once: the next real battle's exit must not land here
            battle_encounter_module.change_scene = original
            self.battle_in_progress = False
            if self.on_battle_complete_callback:
                self.on_battle_complete_callback()

        battle_encounter_module.change_scene = patched_change_scene
        runtime_globals.game_console.log("[TutorialBattle] Patched battle_encounter.change_scene")

    def _is_in_result_phase(self):
        encounter = getattr(self.current_view, "battle_encounter", None)
        return getattr(encounter, "phase", None) == "result"

    # ------------------------------------------------------------ leaving
    def on_back(self):
        _refuse()

    def on_exit(self):
        _refuse()

    # ------------------------------------------------------------ input
    def handle_event(self, event) -> bool:
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, _data = event
        if self.battle_in_progress:
            # The battle reads every press as play; B would quit it before
            # its result (after it, B goes on as A does)
            if event_type == "B" and not self._is_in_result_phase():
                return _refuse()
            return super().handle_event(event)
        if event_type in ("B", "SELECT"):
            return _refuse()
        if event_type in ("A", "ENTER", "LCLICK"):
            view = self.current_view_name
            allowed = ((view == "main_menu" and self.allow_adventure_selection)
                       or (view == "adventure" and self.allow_fight_selection))
            if not allowed:
                return _refuse()
        return super().handle_event(event)

    # ------------------------------------------------------------ where things are (base 240)
    def _card_base_rect(self, key):
        view = self.current_view
        rect = view.card_rect(key) if view is not None and hasattr(view, "card_rect") else None
        return to_base(self.ui_manager, rect)

    def get_tabs_rect(self):
        """The tabs ADVENTURE | ARENA | LINK."""
        tabs = getattr(self.current_view, "tabs", None)
        if tabs is None or tabs.manager is None:
            return (4, 26, 232, 24)
        return to_base(self.ui_manager, tabs.rect)

    def get_adventure_button_rect(self):
        """The Tutorial's card on the ADVENTURE tab."""
        return self._card_base_rect(TUTORIAL_CARD) or (4, 97, 115, 62)

    def get_fight_button_rect(self):
        """FIGHT on the Tutorial's adventure screen."""
        return self._card_base_rect("fight") or (4, 142, 232, 36)
