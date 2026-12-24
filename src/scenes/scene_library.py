"""
Scene Library (UI rework 3.0) - quests, cards, the Digidex, secrets, the
freezer and the settings in one scene. YELLOW_BRIGHT theme.

The owner's pick of 2026-11-20, the TABS mockup
(utilities/claude/ui_rework/library_mockups.py): the frame (LIBRARY, BACK at
an inner level, EXIT, the description bar) and six tabs under the title
(ui.components.library_view.LibraryView), each already its first screen
(scenes.library_views), in place of the 1.0 scenes (the library, the card
collection, the Digidex, the freezer box and the settings menu). The game's
"library" opens here on QUESTS when a reward waits, else on the tab last
open; "collection", "digidex", "freezer" and "settings" open here on their
tab.

A party over its limit (a 1.0 save with Max Pets at 9 or 10) is stored before
the scene can be left, as the old freezer asked: the title says STORE n and
EXIT goes to the FREEZER tab.
"""
import os

import pygame

from core import game_globals, runtime_globals, constants
from scenes.base_scene import BaseScene
from scenes.library_views.digidex import Roster
from ui.components.digidex_tree import DigidexTree
from ui.components.evolution_info import EvolutionInfo
from ui.components.library_view import LibraryView, TAB_KEYS
from ui.components.library_popups import PetStats, RewardBanner
from utils.asset_utils import image_load, resolve_path
from utils.pygame_utils import sprite_load_percent


def load_module_battle_icon(module, size):
    """The module's BattleIcon.png scaled to *size* (or None)."""
    try:
        path = os.path.join(module.folder_path, "BattleIcon.png")
        if os.path.exists(resolve_path(path)):
            icon = image_load(path).convert_alpha()
            return pygame.transform.scale(icon, (size, size))
    except Exception as exc:
        runtime_globals.game_console.log(
            f"[SceneLibrary] icon load failed for {module.name}: {exc}")
    return None


class SceneLibrary(BaseScene):
    THEME = "YELLOW_BRIGHT"
    TITLE = "LIBRARY"
    MOTIF = "rules"
    HAS_BACK = True
    #: The tab a scene name opens on (None: QUESTS when a reward waits, else
    #: the tab last open)
    START_TAB = None
    #: Seconds a frame may spend building the Digidex rosters behind the tabs
    ROSTER_BUDGET = 0.006
    #: What the Library remembers for the session
    memory = {}

    def __init__(self) -> None:
        self.view = None
        self.tree = None
        self.info = None
        self.reward_popup = None
        self.roster = Roster()
        self._icons = {}
        self._frames = 0
        self._tree_open = False
        self._title = self.TITLE
        super().__init__()
        self._show_back(False)
        runtime_globals.game_console.log(f"[SceneLibrary] Library (UI rework) on {self.view.key}.")

    # ------------------------------------------------------------ building
    def setup_content(self):
        tab = self.START_TAB
        if self.party_excess():
            tab = "box"
        elif tab is None:
            tab = "quests" if self.claimable() else self.memory.get("tab", "quests")
        self.view = LibraryView(self, tab)
        self.ui_manager.add_component(self.view)

        unknown = sprite_load_percent(constants.UNKNOWN_SPRITE_PATH,
                                      percent=(48 * runtime_globals.UI_SCALE / runtime_globals.SCREEN_HEIGHT) * 100,
                                      keep_proportion=True, base_on="height")
        self._unknown = unknown
        self.tree = DigidexTree(4, 26, 232, 196, unknown, sprite_size=int(48 * runtime_globals.UI_SCALE))
        self.tree.on_back = self.close_tree
        self.tree.on_select = self.open_info
        self.tree.visible = False
        # Zoom for the pointer (keys: L / R / SELECT; the wheel): two small buttons over the tree
        from ui.components.frame_button import FrameButton
        self.zoom_buttons = []
        for x, text, step, words in ((164, "?", 0, "How to evolve into it"), (188, "-", -1, "Zoom out"),
                                     (212, "+", 1, "Zoom in")):
            call = (lambda step=step: self.zoom_tree(step)) if step else (lambda: self.open_info(self.tree.node_at_cursor()))
            button = FrameButton(x, 200, 22, text, callback=call, icon_x=8)
            button.description = words
            button.instant = True
            button.visible = button.focusable = False
            self.zoom_buttons.append(button)
        self.ui_manager.add_component(self.tree)

        for button in self.zoom_buttons:
            self.ui_manager.add_component(button)

        # A on the tree: what it takes to become the Digimon the view is on
        self.info = EvolutionInfo()
        self.info.on_close = self._info_closed
        self.ui_manager.add_component(self.info)

        self.reward_popup = RewardBanner()
        self.ui_manager.add_component(self.reward_popup)
        self.ui_manager.set_focused_component(self.view)

    def _show_back(self, shown):
        """BACK only where there is a level to go back to."""
        button = self.back_button
        if button is not None and (button.visible, button.focusable) != (shown, shown):
            button.visible = button.focusable = shown
            self.ui_manager.master_ui_dirty = True

    # ------------------------------------------------------------ what the panes ask
    @staticmethod
    def claimable():
        from models.game_quest import QuestStatus
        return [q for q in game_globals.quests[:3] if q.status == QuestStatus.SUCCESS]

    @staticmethod
    def party_modules():
        return list(game_globals.pet_list)

    @staticmethod
    def party_excess():
        return max(0, len(game_globals.pet_list) - constants.PARTY_LIMIT)

    def module_icon(self, name, size):
        """A module's BattleIcon at *size* (1x; None when it has none)."""
        key = (name, size)
        if key not in self._icons:
            module = runtime_globals.game_modules.get(name)
            icon = load_module_battle_icon(module, 48) if module is not None else None
            if icon is not None and size != 48:
                icon = pygame.transform.smoothscale(icon, (size, size))
            self._icons[key] = icon
        return self._icons[key]

    def claim_quest(self, quest):
        from utils.quest_event_utils import complete_quest
        reward = complete_quest(quest.id)
        if reward:
            self.reward_popup.add_rewards([reward])
            for pet in game_globals.pet_list:
                pet.quests_completed += 1
            runtime_globals.game_sound.play("menu")

    def claim_all_quests(self):
        from utils.quest_event_utils import claim_all_completed_quests
        rewards = claim_all_completed_quests()
        if rewards:
            self.reward_popup.add_rewards(rewards)
            for pet in game_globals.pet_list:
                pet.quests_completed += len(rewards)
            runtime_globals.game_sound.play("menu")

    def card_outcome(self, outcome):
        """What reading a card did (card_utils.apply_card_effects): a battle,
        an unlock (shown on the main screen) or rewards."""
        if outcome["encounter"]:
            module_name, area, round_num, *journey = outcome["encounter"]
            runtime_globals.special_encounter = [module_name, area, round_num, None, journey[0] if journey else None]
            self.leave("battle")
            return
        if outcome["unlock"] == "done":
            self.leave("game")
            return
        if outcome["unlock"] == "already":
            runtime_globals.game_sound.play("cancel")
        if outcome["rewards"]:
            self.reward_popup.add_rewards(outcome["rewards"])

    def show_stats(self, pet):
        self.ui_manager.set_active_stats_panel(PetStats(pet))

    def new_egg(self):
        self.leave("egg")

    def party_changed(self):
        self._sync_title()

    def show_room(self, shown):
        """The main screen's background behind the Library (the Settings'
        background picker)."""
        self.view.room = shown
        self.background.visible = not shown
        self.ui_manager.master_ui_dirty = True
        self.view.needs_redraw = True

    # ------------------------------------------------------------ the evolution tree
    def open_tree(self, entry):
        module = runtime_globals.game_modules.get(entry.module)
        data = self.roster.module(entry.module)
        if module is None or data is None:
            return
        pets = data["entries"] + data["eggs"]
        for pet in pets:
            if not pet.known and pet.sprite is None:
                pet.sprite = self._unknown
        monsters = [m for m in module.get_all_monsters() if m.get("version") == entry.version]
        names = {m["name"] for m in monsters}
        tree = {m["name"]: [evo["to"] for evo in m.get("evolve", []) if evo.get("to") in names] for m in monsters}
        root = next((e for e in data["eggs"] if e.version == entry.version), None)
        if root is None:
            # No egg: the form the version's device gives at once (the Mini
            # Xros Wars' starter, egg_rules.starting_forms), else the entry
            from utils.egg_rules import is_egg, starting_forms
            first = {m["name"] for m in starting_forms(module)
                     if not is_egg(m) and m.get("version") == entry.version}
            root = next((e for e in data["entries"] if e.version == entry.version
                         and getattr(e, "real_name", e.name) in first), entry)
        self.tree.set_pets(pets)
        self.tree.set_root(root, tree, selected_pet=entry)
        self._tree_open = True
        self._tree_entry = entry
        self.tree.zoom_index = self.memory.get("tree_zoom", 0)
        self.tree.visible = True
        for button in self.zoom_buttons:
            button.visible = button.focusable = True
        self.view.visible = False
        self.ui_manager.set_focused_component(self.tree)
        self.ui_manager.master_ui_dirty = True
        self._tree_words()

    def zoom_tree(self, step):
        """+1 closer, -1 further (the buttons over the tree)."""
        runtime_globals.game_sound.play("menu" if self.tree.zoom_by(step) else "cancel")

    def _tree_words(self):
        """The bar under the tree: the Digimon the view is on, and the zoom's keys."""
        name = self.tree.node_at_cursor()
        data = self.roster.module(self._tree_entry.module)
        known = {e.real_name for e in data["entries"] + data["eggs"] if e.known} if data else set()
        who = (name if name in known else "????") if name else self._tree_entry.name
        if self.info.visible:
            self.set_description(self.info.describe())
            return
        self.set_description(f"{who}: A how, L/R zoom {len(self.tree.ZOOMS) - self.tree.zoom_index}x")

    def open_info(self, name):
        """The window over the tree: the ways into the Digimon the view is on
        (utils.evolution_text). Only for a Digimon already met: one not met
        yet shows its ???? and "Not met yet"."""
        from utils import evolution_text
        entry = self._tree_entry
        module = runtime_globals.game_modules.get(entry.module)
        data = self.roster.module(entry.module)
        if not name or module is None or data is None:
            runtime_globals.game_sound.play("cancel")
            return
        entries = {e.real_name: e for e in data["entries"] + data["eggs"] if e.version == entry.version}
        monsters = [m for m in module.get_all_monsters() if m.get("version") == entry.version]
        records = {m["name"]: m for m in monsters}

        def shown(who):
            e = entries.get(who)
            return who if (e is None and who not in records) or (e is not None and e.known) else "????"

        def picture(who):
            e = entries.get(who)
            return e.sprite if e is not None and e.sprite is not None else self._unknown

        target = records.get(name)
        pages = [dict(source=shown(source["name"]), picture=picture(source["name"]),
                      kind=evolution_text.route_kind(evo),
                      lines=evolution_text.route_lines(evo, source, module, target, name_of=shown))
                 for source, evo in evolution_text.routes_into(monsters, name)]
        note = "A Digitama: its line starts here" if target and not target.get("stage") else "No evolution leads to it"
        if shown(name) != name:
            # Not met yet: its requirements stay hidden (owner, 2026-11-20)
            pages, note = [], "Not met yet"
        runtime_globals.game_sound.play("menu")
        self.info.show(shown(name), picture(name), pages, note)
        self.ui_manager.master_ui_dirty = True

    def _info_closed(self):
        self.ui_manager.master_ui_dirty = True

    def close_tree(self):
        if not self._tree_open:
            return
        runtime_globals.game_sound.play("cancel")
        self._tree_open = False
        self.memory["tree_zoom"] = self.tree.zoom_index
        self.info.hide()
        self.tree.visible = False
        for button in self.zoom_buttons:
            button.visible = button.focusable = False
        self.view.visible = True
        self.view.needs_redraw = True
        self.ui_manager.set_focused_component(self.view)
        self.ui_manager.master_ui_dirty = True

    # ------------------------------------------------------------ leaving
    def on_back(self):
        if self.info.visible:
            self.info.close()
        elif self._tree_open:
            self.close_tree()
        elif not self.view.back():
            self.on_exit()

    def on_exit(self):
        if self.party_excess():
            # The party does not fit yet: to the freezer, to store the rest
            runtime_globals.game_sound.play("cancel")
            if self._tree_open:
                self.close_tree()
            self.view.open_tab(TAB_KEYS.index("box"), sound=False)
            return
        runtime_globals.game_sound.play("cancel")
        self.leave("game" if game_globals.pet_list else "egg")

    def on_leave(self):
        self.memory["tab"] = self.view.key
        self.view.leave()
        if "box" in self.view.panes:
            self._clean_pet_sprites()

    @staticmethod
    def _clean_pet_sprites():
        """Only the party's sprites stay loaded (the boxes' were loaded to
        show them); a dead Digimon keeps its gravestone."""
        runtime_globals.pet_sprites = {}
        for pet in game_globals.pet_list:
            pet.load_sprite()
            if pet.state == "dead":
                pet.show_grave()

    def _sync_title(self):
        excess = self.party_excess()
        title = f"STORE {excess}" if excess else self.TITLE
        if title != self._title:
            self._title = title
            self.set_title(title)

    # ------------------------------------------------------------ loop
    def update(self):
        # A live Render Res / Window Size change: build the scene again at the new scale
        if self.ui_manager.screen_size != (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT):
            self.view.leave()
            self.memory["tab"] = self.view.key
            start, type(self).START_TAB = type(self).START_TAB, self.view.key
            try:
                self.__init__()
            finally:
                type(self).START_TAB = start
            return
        self._frames += 1
        if not self.roster.done:
            self.roster.step(self.ROSTER_BUDGET)
        if self._frames % max(1, constants.FRAME_RATE) == 0:
            # Left open past midnight: the new day's quests
            from utils.quest_event_utils import ensure_daily_quests, roll_over_day
            if roll_over_day():
                ensure_daily_quests()
        super().update()
        self._sync_title()
        self._show_back(self._tree_open or self.view.deep)
        if self._tree_open:
            self._tree_words()
        else:
            self.set_description(self.view.describe())
            if self.description_bar and self.view.focus_visible():
                self.view.description = self.view.describe()

    def _closeup(self):
        pane = self.view.panes.get("cards")
        return pane if pane is not None and self.view.key == "cards" and pane.level == "closeup" else None

    def draw(self, surface: pygame.Surface):
        super().draw(surface)
        pane = self._closeup()
        if pane is not None:
            pane.draw_closeup(surface)

    def handle_event(self, event) -> bool:
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        if self.reward_popup and self.reward_popup.is_active():
            if self.reward_popup.handle_event(event):
                return True
        if self.info is not None and self.info.visible:
            # The window over the tree takes everything until it is closed
            self.info.handle_event(event)
            return True
        pane = self._closeup()
        if pane is not None:
            # The card fills the screen: a click on it turns it, elsewhere leaves
            event_type, data = event
            if event_type == "LCLICK":
                rect = pane._closeup_rect
                leave = getattr(pane, "_closeup_x", None)
                if leave is not None and data and "pos" in data and leave.inflate(8, 8).collidepoint(data["pos"]):
                    pane.back()
                elif rect is not None and data and "pos" in data and rect.collidepoint(data["pos"]):
                    pane.turn()
                else:
                    pane.back()
                return True
            if event_type in ("A", "LEFT", "RIGHT"):
                pane.turn()
                return True
            if event_type == "B":
                pane.back()
                return True
            return True
        if super().handle_event(event):
            return True
        # L and R change the tab from anywhere in the scene (the focus may be on EXIT)
        if event[0] in ("L", "R") and not self._tree_open:
            self.view.open_tab(self.view.tab + (1 if event[0] == "R" else -1))
            return True
        return False


class SceneLibraryCards(SceneLibrary):
    START_TAB = "cards"


class SceneLibraryDigidex(SceneLibrary):
    START_TAB = "dex"


class SceneLibrarySecrets(SceneLibrary):
    START_TAB = "secrets"


class SceneLibraryFreezer(SceneLibrary):
    START_TAB = "box"


class SceneLibrarySettings(SceneLibrary):
    START_TAB = "set"
