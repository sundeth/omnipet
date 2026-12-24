"""
Scene Debug (UI rework 3.0, 2026-11-29) - the testing tools, F12 on the main
screen in debug mode. LIME theme (no other scene's), the frame: DEBUG, BACK
inside ADD, EXIT, the description bar.

    tabs    CARE | STATS | BATTLE | WORLD | ADD (ui.components.tab_strip, as
            the Battle scene's)
    tools   a tile a tool (ui.components.minigame_grid, the Battle scene's
            free layout): its name and, once used, how often (the device's
            multiplier, x3). A tool that cannot act now is dimmed and the bar
            says why; the bar describes the tile under the cursor, then what
            it did and to whom.
    ADD     any module's Digimon into the party (the old Add Pet picker): the
            modules, a module's versions with an egg to hatch, the version's
            Digimon with their art (loaded a few a frame), each step sliding
            in from the right; BACK (or B) steps back.
    strip   the party (scenes.party_strip): who the Digimon tools change,
            chosen here as in every scene (ALL, or SEL by hand). NAP and POOP
            act on the whole party, as before.

Input as in the Battle scene's tabs: the arrows move the cursor, past the left
or right edge (or L/R, a sideways swipe) the tab turns, A, a click or a tap
uses the tile; the wheel and a drag go along the rows (a scroll bar shows when
they do not all fit); a tap opens a tab; SELECT switches the strip's mode.
The tab and each tab's tile last used are remembered for the session.
"""
import random
import time

import pygame

from core import constants, game_globals, runtime_globals
from models.game_digidex import register_digidex_entry
from models.game_pet import GamePet
from scenes.base_scene import BaseScene
from scenes.party_strip import PartyStrip
from ui import library_kit as kit
from ui import pixel_art, press
from ui.components.minigame_grid import Card, MinigameGrid
from ui.components.tab_strip import TabStrip
from ui.scene_palette import scene_palette
from utils import ailments
from utils.data_compat import availability as read_availability
from utils.module_utils import get_module
from utils.pet_utils import distribute_pets_evenly, get_selected_pets, refresh_pet_sizes
from utils.quest_event_utils import force_complete_quest, generate_daily_quests, get_hourly_random_event
from utils.utils_unlocks import is_unlocked

#: The tabs: (key, label)
TABS = (("care", "CARE"), ("stats", "STATS"), ("battle", "BATTLE"), ("world", "WORLD"), ("add", "ADD"))
TAB_KEYS = tuple(key for key, _label in TABS)
#: The tools on each tab, by their names in SceneDebug.debug_options (Add
#: Pet is the ADD tab)
TOOLS = {
    "care": ("+60min", "Sick", "Injury", "Mistake", "Overfeed", "Weight Res", "Sleep Dist", "NAP", "POOP", "KILL"),
    "stats": ("Effort", "+100 EXP", "+1 Lv", "+1000VV", "+Trophy", "+Quest Count"),
    "battle": ("DP", "+Battle Win", "+Battle Lose", "+Stage5", "Sp Enc ON", "Sp Enc OFF"),
    "world": ("Traited", "G-Fragment", "Quest Reset", "Complete Quests", "Try Event", "+All Items",
              "+1k Currency", "+Card Packs"),
}
#: Tools that act on the whole party; the WORLD tab's act on no Digimon
PARTY_TOOLS = ("NAP", "POOP")
GAME_TOOLS = TOOLS["world"]
#: A tile's label where its name does not fit beside its count
LABELS = {"Complete Quests": "Finish Quests"}

#: The grid under the tabs (1x) and, inside it, the tiles: two columns, five
#: rows in sight, the rest scrolled to by whole rows; the scroll bar right of
#: them
GRID_RECT = (4, 53, 232, 124)
TILE_W, TILE_H = 113, 21
STEP_X, STEP_Y = 115, 24
TOP = 3
SCROLL_AREA = (0, TOP, 232, 5 * STEP_Y - 3)
BAR_X = 230
#: A Digimon's art on its tile (1x)
ICON = 16


class SceneDebug(BaseScene):
    """The debug tools on the reworked frame."""

    THEME = "LIME"
    TITLE = "DEBUG"
    #: BACK shows inside ADD (a module's versions, a version's Digimon)
    HAS_BACK = True
    #: Seconds a frame may spend loading the ADD tiles' art
    ART_BUDGET = 0.006
    #: What the bar says of the strip's modes
    MODE_NOTES = {
        "all": "ALL: the Digimon tools change every {one}",
        "sel": "SEL: the Digimon tools change the {many} you chose",
    }
    #: The tab open last and each listing's tile last used (this session)
    _tab = "care"
    _focus = {}

    def __init__(self) -> None:
        # Counter for each debug action
        self.action_counters = {}

        # The tools: (name, what it does, the description bar's line). The
        # tabs (TOOLS) place them; Add Pet is the ADD tab.
        self.debug_options = [
            ("+60min", self._add_60min, "Add 60 minutes to pet timers"),
            ("Sick", self._add_sickness, "Add a dose of sickness (Dots) and one to its count"),
            ("Injury", self._add_injury, "Add a dose of injury (Skull) and one to its count"),
            ("Mistake", self._add_mistake, "Add care mistake or remove condition heart"),
            ("Effort", self._add_effort, "Add to effort counter"),
            ("Overfeed", self._add_overfeed, "Add to overfeed counter"),
            ("Sp Enc ON", self._special_encounter_on, "Turn special encounter ON"),
            ("Sp Enc OFF", self._special_encounter_off, "Turn special encounter OFF"),
            ("+100 EXP", self._add_experience, "Add 100 experience points"),
            ("+1 Lv", self._add_level, "Add 1 level (max 10)"),
            ("+Quest Count", self._add_quest_count, "Add to quest completed counter"),
            ("Weight Res", self._reset_weight, "Reset weight to minimum"),
            ("+Trophy", self._add_trophy, "Add a trophy"),
            ("+1000VV", self._add_vital_values, "Add 1000 vital values (max 9999)"),
            ("+Stage5", self._add_stage5_kill, "Add to stage 5 enemy kills"),
            ("Sleep Dist", self._add_sleep_disturbance, "Add sleep disturbance"),
            ("+Battle Win", self._add_battle_win, "Add battle and win"),
            ("+Battle Lose", self._add_battle_lose, "Add battle loss"),
            ("DP", self._reset_dp, "Reset DP to energy value"),
            ("NAP", self._force_nap, "Force all pets to nap"),
            ("POOP", self._force_poop, "Force all pets to poop"),
            ("KILL", self._kill_pets, "Kill selected pets"),
            ("Traited", self._add_traited_egg, "Add random traited egg"),
            ("G-Fragment", self._add_gcell_fragment, "Add G-Cell fragment for DMGZ v1"),
            ("Quest Reset", self._reset_quests, "Reset daily quests"),
            ("Complete Quests", self._complete_quests, "Complete all available quests"),
            ("Try Event", self._try_event, "Attempt to trigger an event"),
            ("+All Items", self._add_all_items, "Add 1 of each item from all modules"),
            ("+1k Currency", self._add_currency, "Add 1000 of every module currency"),
            ("+Card Packs", self._add_card_packs, "Open one of every module's card packs"),
            # Temporary, for testing the holo (owner, 2026-10-21); kept for later tests.
            # ("+Shiny Card", self._add_shiny_card, "Add a random shiny card to every module with cards"),
            ("Add Pet", self._add_pet, "Pick any pet from any module and add it to the party"),
        ]
        self._options = {name: (action, text) for name, action, text in self.debug_options}
        for option_name, _, _ in self.debug_options:
            self.action_counters[option_name] = 0

        # The Add Pet picker (the ADD tab): module -> version -> pet
        self.picker_step = 0                # 0 the modules, 1 a module's versions, 2 a version's Digimon
        self.picker_modules = []
        self.picker_module_index = 0
        self.picker_versions = []
        self.picker_version_index = 0
        self.picker_monsters = []
        #: (module, version, name) -> times added this visit
        self.added = {}

        self.tabs = None
        self.grid = None
        self.strip = None
        self.palette = None
        self._builders = {}                 # card key -> what builds it again (the listing shown)
        self._notes = {}                    # card key -> the bar's line after it acted
        self._icons = {}                    # (module, name) -> the Digimon's art at 1x, or None
        self._art_queue = []                # [(card key, module, name)] still to load
        self._world_counts = None
        self._pets_seen = None
        super().__init__()
        self.ui_manager.set_input_manager(runtime_globals.game_input)
        self._sync_frame()
        self.ui_manager.set_focused_component(self.grid)
        runtime_globals.game_console.log("[SceneDebug] Debug scene (UI rework).")

    # ------------------------------------------------------------ building
    def setup_content(self):
        self.palette = scene_palette(self.THEME, self.ui_manager.get_theme_colors())
        self.tabs = TabStrip([label for _key, label in TABS], self._pick_tab)
        self.grid = MinigameGrid(*GRID_RECT)
        self.grid.tile_swell = press.SWELL
        self.grid.on_change = self._on_card
        self.grid.on_start = self._on_start
        self.grid.on_turn = self._turn
        self.grid.decor = self._draw_scroll_bar
        self.ui_manager.add_component(self.tabs)
        self.ui_manager.add_component(self.grid)

        # The party: who the Digimon tools change (ALL, or SEL by hand)
        self.strip = PartyStrip(takers=lambda chosen: chosen, mode_notes=self.MODE_NOTES, verb="be changed",
                                note=self._pet_note, scene="debug", need=False)
        self.strip.on_refresh = self._refresh_tools
        self.ui_manager.add_component(self.strip.selector)
        self._pets_seen = self._party_ids()
        self.strip.start()
        self._show(self.tab)

    @property
    def tab(self):
        return type(self)._tab

    @staticmethod
    def _party_ids():
        return tuple(id(pet) for pet in game_globals.pet_list)

    def _where(self):
        """The listing shown: a tab, or the ADD tab's step."""
        return ("add", self.picker_step) if self.tab == "add" else (self.tab, 0)

    def _show(self, tab, direction=0):
        """Open *tab* (or the ADD step set): its tiles, the cursor on the one
        last used there; *direction* slides it in from that side."""
        if direction:
            self.grid.slide(direction)
        type(self)._tab = tab
        self._builders = {}
        self._art_queue = []
        if tab == "add":
            builders = self._picker_builders()
        else:
            builders = [(name, (lambda name=name: self._tool_card(name))) for name in TOOLS[tab]]
        cards = []
        for key, build in builders:
            self._builders[key] = build
            cards.append(build())
        if not cards:
            cards = [Card("none", "NONE", self._tile_art("No module installed", width=228), None,
                          disabled="No module installed", art_box=True)]
        rects = [pygame.Rect(i % 2 * STEP_X, TOP + i // 2 * STEP_Y, TILE_W, TILE_H) for i in range(len(cards))]
        if len(cards) == 1 and cards[0].key == "none":
            rects = [pygame.Rect(0, TOP, 228, TILE_H)]
        self.grid.set_layout(rects, SCROLL_AREA)
        keys = [card.key for card in cards]
        remembered = type(self)._focus.get(self._where())
        index = keys.index(remembered) if remembered in keys else 0
        self.grid.set_cards(cards, index)
        self.grid.scroll_to_cursor()
        if direction:
            self.grid.skip_pop()
        self.tabs.set_index(TAB_KEYS.index(tab))
        self._queue_art(index)
        self._sync_frame()

    def _rebuild(self, key):
        """Card *key* again, where it stands (its count, its state, its art)."""
        build = self._builders.get(key)
        if build is not None:
            self.grid.replace_card(build())

    def _sync_frame(self):
        """BACK inside ADD; the title names the picker's step."""
        if self.back_button is None:
            return
        deep = self.tab == "add" and self.picker_step > 0
        if (self.back_button.visible, self.back_button.focusable) != (deep, deep):
            self.back_button.visible = self.back_button.focusable = deep
            self.ui_manager.master_ui_dirty = True
        title = self.TITLE
        if deep and self.picker_modules:
            title = self.picker_modules[self.picker_module_index]
            if self.picker_step == 2 and self.picker_versions:
                title += f" VER.{self.picker_versions[self.picker_version_index]}"
        if title != self.title:
            self.set_title(title)

    # ------------------------------------------------------------ tabs
    def _turn(self, step):
        """L/R, the arrows past the grid's edge, a sideways swipe."""
        index = (TAB_KEYS.index(self.tab) + step) % len(TAB_KEYS)
        runtime_globals.game_sound.play("menu")
        self._show(TAB_KEYS[index], 1 if step > 0 else -1)
        return True

    def _pick_tab(self, index):
        here = TAB_KEYS.index(self.tab)
        if index != here and self.grid._launch < 0:
            runtime_globals.game_sound.play("menu")
            self._show(TAB_KEYS[index], 1 if index > here else -1)

    # ------------------------------------------------------------ the tiles
    def _tile_art(self, label, count=0, lit=False, icon=None, tail=None, width=TILE_W):
        """A tile's picture at 1x: the Digimon's art, the label, and at the
        right how often it was used (x3) or *tail*, in the device's dots."""
        P = self.palette
        surface = pygame.Surface((width, TILE_H), pygame.SRCALPHA)
        x = 7
        if icon is not None:
            surface.blit(icon, (4 + (ICON - icon.get_width()) // 2, (TILE_H - icon.get_height()) // 2))
            x = ICON + 8
        room = width - x - 6
        tail = f"x{count}" if count else tail
        if tail:
            dots = kit.lcd(tail, P["highlight"] if lit else P["title"])
            surface.blit(dots, (width - 6 - dots.get_width(), (TILE_H - 7) // 2))
            room -= dots.get_width() + 4
        kit.T(surface, label, x, (TILE_H - kit.cap_height()) // 2, P["highlight"] if lit else P["text"], maxw=room)
        return surface

    def _tool_card(self, name):
        _action, description = self._options[name]
        label, count = LABELS.get(name, name), self.action_counters.get(name, 0)
        return Card(name, name, self._tile_art(label, count), self._tile_art(label, count, lit=True),
                    self._notes.get(name) or description, disabled=self._why_not(name), art_box=True)

    def _why_not(self, name):
        """Why tool *name* cannot act now, or None."""
        if name in PARTY_TOOLS:
            return None if game_globals.pet_list else "No Digimon in the party"
        if name not in GAME_TOOLS:
            return None if get_selected_pets() else "No Digimon to change"
        counts = self._counts()
        if name == "Traited" and not runtime_globals.game_modules:
            return "No module installed"
        if name == "G-Fragment" and "DMGZ@1" in getattr(game_globals, "gcell_fragments", []):
            return "DMGZ v1's G-Cell fragment is held already"
        if name == "Complete Quests" and not game_globals.quests:
            return "No quests to complete"
        if name == "+All Items" and not counts["items"]:
            return "No module has items"
        if name == "+1k Currency" and not counts["currencies"]:
            return "No module has a currency"
        if name == "+Card Packs" and not counts["packs"]:
            return "No module has card packs"
        return None

    def _counts(self):
        """The modules' items, currencies and card packs (the WORLD tools)."""
        if self._world_counts is None:
            modules = runtime_globals.game_modules.values()
            try:
                from utils import card_utils
                packs = sum(len(data.get("packs") or []) for _name, data in card_utils.modules_with_cards())
            except Exception:  # pylint: disable=broad-except
                packs = 0
            self._world_counts = {
                "items": sum(len(getattr(m, "items", None) or []) for m in modules),
                "currencies": sum(1 for m in modules for c in getattr(m, "currencies", None) or [] if c.get("name")),
                "packs": packs,
            }
        return self._world_counts

    def _refresh_tools(self):
        """The tools' states again (the strip's choice changed, a tool acted)."""
        if self.grid is not None and self.tab != "add":
            for name in TOOLS[self.tab]:
                self._rebuild(name)

    def _on_card(self, card):
        type(self)._focus[self._where()] = card.key

    def _on_start(self, card):
        key = card.key
        if key in self._options:
            self._use(key)
        elif key.startswith("mod:"):
            self._on_picker_module(int(key[4:]))
        elif key.startswith("ver:"):
            self._on_picker_version(int(key[4:]))
        elif key.startswith("pet:"):
            self._on_picker_monster(int(key[4:]))

    def _use(self, name):
        """Tool *name*: what it does, its count, the bar's line on it."""
        action, description = self._options[name]
        pets = list(game_globals.pet_list) if name in PARTY_TOOLS else get_selected_pets()
        if action():
            self.action_counters[name] += 1
            runtime_globals.game_console.log(f"[SceneDebug] Executed: {name} - {description}")
            self._notes[name] = self._done_line(name, pets)
        else:
            runtime_globals.game_sound.play("cancel")
            press.refuse(self.ui_manager, self.grid.card_rect(self.grid.index()))
            self._notes[name] = self._failed_line(name)
        # The strip shows what changed; its refresh rebuilds the tools (on_refresh)
        self.strip.refresh()

    def _done_line(self, name, pets):
        """The bar's line after tool *name* acted."""
        count = self.action_counters[name]
        if name not in GAME_TOOLS:
            who = ", ".join(pet.name for pet in pets) or "nobody"
            return f"{name} x{count}: {who}"
        counts = self._counts()
        lines = {
            "Traited": f"Traited eggs held: {len(game_globals.traited)}",
            "G-Fragment": "DMGZ v1's G-Cell fragment is held",
            "Quest Reset": f"{len(game_globals.quests or [])} new daily quests",
            "Complete Quests": f"{len(game_globals.quests or [])} quests completed",
            "Try Event": f"Event: {getattr(game_globals.event, 'name', '?')}",
            "+All Items": f"One more of each of {counts['items']} items",
            "+1k Currency": f"1000 more of {counts['currencies']} currencies",
            "+Card Packs": f"{counts['packs']} packs opened: the cards show on the main screen",
        }
        return f"{lines.get(name, name)} (x{count})"

    @staticmethod
    def _failed_line(name):
        return {"Try Event": "No event came this time", "Traited": "That module has no egg: try again",
                "G-Fragment": "DMGZ v1's G-Cell fragment is held already"}.get(name, f"{name}: nothing done")

    # ------------------------------------------------------------ the ADD tab
    def _picker_builders(self):
        """The ADD tab's step: [(card key, builder)]."""
        if self.picker_step == 0 or not self.picker_modules:
            self.picker_step = 0
            self.picker_modules = sorted(runtime_globals.game_modules.keys())
            return [(f"mod:{i}", (lambda i=i: self._module_card(i))) for i in range(len(self.picker_modules))]
        if self.picker_step == 1:
            return [(f"ver:{i}", (lambda i=i: self._version_card(i))) for i in range(len(self.picker_versions))]
        return [(f"pet:{i}", (lambda i=i: self._pet_card(i))) for i in range(len(self.picker_monsters))]

    def _module_card(self, index):
        name = self.picker_modules[index]
        versions = self._get_hatchable_versions(get_module(name))
        if versions:
            span = f"Ver. {versions[0]}" if len(versions) == 1 else f"Ver. {versions[0]}-{versions[-1]}"
            text = f"{name}: {len(versions)} version{'s' if len(versions) > 1 else ''} with an egg ({span})"
        else:
            text = None
        return Card(f"mod:{index}", name, self._tile_art(name), self._tile_art(name, lit=True), text or "",
                    disabled=None if versions else f"{name} has no egg to hatch", art_box=True)

    def _version_card(self, index):
        module_name = self.picker_modules[self.picker_module_index]
        version = self.picker_versions[index]
        module = get_module(module_name)
        monsters = [m for m in module.get_all_monsters() if m.get("version") == version]
        egg = next((m for m in monsters if m.get("stage") == 0), None)
        icon = self._art(f"ver:{index}", module_name, egg["name"]) if egg else None
        label, tail = f"VER. {version}", str(len(monsters))
        return Card(f"ver:{index}", label, self._tile_art(label, icon=icon, tail=tail),
                    self._tile_art(label, lit=True, icon=icon, tail=tail),
                    f"{module_name} Ver. {version}: {len(monsters)} Digimon", art_box=True)

    def _pet_card(self, index):
        module_name = self.picker_modules[self.picker_module_index]
        monster = self.picker_monsters[index]
        name = monster.get("name", "?")
        icon = self._art(f"pet:{index}", module_name, name)
        count = self.added.get((module_name, monster.get("version"), name), 0)
        full = len(game_globals.pet_list) >= game_globals.configuration.max_pets
        key = f"pet:{index}"
        text = self._notes.get(key) or f"{name} ({constants.stage_name(monster.get('stage', 0))}): A adds it"
        return Card(key, name, self._tile_art(name, count, icon=icon), self._tile_art(name, count, lit=True, icon=icon),
                    text, disabled=f"The party is full ({game_globals.configuration.max_pets})" if full else None,
                    art_box=True)

    def _art(self, key, module_name, name):
        """A Digimon's art for card *key*: loaded, or queued (a few a frame)."""
        art_key = (module_name, name)
        if art_key in self._icons:
            return self._icons[art_key]
        if all(entry[0] != key for entry in self._art_queue):
            self._art_queue.append((key, module_name, name))
        return None

    def _queue_art(self, index):
        """The art nearest the cursor first."""
        def distance(entry):
            try:
                return abs(int(entry[0].split(":")[1]) - index)
            except (IndexError, ValueError):
                return 0
        self._art_queue.sort(key=distance)

    def _load_icon(self, module_name, name):
        """A Digimon's first frame at its own pixels, fitted to ICON."""
        icon = None
        module = get_module(module_name)
        if module is not None and name:
            try:
                from utils.sprite_utils import load_pet_sprites
                sprites = load_pet_sprites(
                    name, module.folder_path, getattr(module, "name_format", "$_dmc"),
                    primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
                    secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"))
                frame = (sprites.get(0) or sprites.get("0")) if sprites else None
                if frame is not None:
                    icon = pixel_art.fit_whole(pixel_art.native_pixels(frame.convert_alpha()), ICON)
            except Exception as exc:  # pylint: disable=broad-except
                runtime_globals.game_console.log(f"[SceneDebug] art of {name}: {exc}")
        self._icons[(module_name, name)] = icon

    def _load_art(self):
        """Some of the queued art (ART_BUDGET a frame), each tile redrawn
        with it."""
        if not self._art_queue:
            return
        deadline = time.perf_counter() + self.ART_BUDGET
        while self._art_queue:
            key, module_name, name = self._art_queue.pop(0)
            if (module_name, name) not in self._icons:
                self._load_icon(module_name, name)
            self._rebuild(key)
            if time.perf_counter() >= deadline:
                break

    def _step_to(self, step, direction):
        self.picker_step = step
        self._show("add", direction)

    # Add Pet picker: module -> version -> pet
    def _add_pet(self) -> bool:
        """Open the picker that adds any module's pet to the party: the ADD
        tab, on its modules."""
        if not runtime_globals.game_modules:
            return False
        self.picker_step = 0
        self._show("add", 1 if self.tab != "add" else 0)
        return True

    def _on_picker_module(self, index):
        if not 0 <= index < len(self.picker_modules):
            return
        self.picker_module_index = index
        module = get_module(self.picker_modules[index])
        self.picker_versions = self._get_hatchable_versions(module)
        if not self.picker_versions:
            # Nothing to pick (its tile is dimmed): stay on the modules
            runtime_globals.game_console.log(f"[SceneDebug] {module.name} has no hatchable eggs")
            runtime_globals.game_sound.play("cancel")
            return
        self.picker_version_index = 0
        type(self)._focus.pop(("add", 1), None)
        self._step_to(1, 1)

    def _on_picker_version(self, index):
        if not 0 <= index < len(self.picker_versions):
            return
        self.picker_version_index = index
        version = self.picker_versions[index]
        module = get_module(self.picker_modules[self.picker_module_index])
        self.picker_monsters = [monster for monster in module.get_all_monsters()
                                if monster.get("version") == version
                                and read_availability(monster) not in self.NOT_RAISED]
        if not self.picker_monsters:
            runtime_globals.game_sound.play("cancel")
            return
        type(self)._focus.pop(("add", 2), None)
        self._step_to(2, 1)

    #: Records no player raises, kept out of ADD (owner, 2026-12-17: "block
    #: the option of adding unobtainable digimon into the party like enemies
    #: or xros materials/friends"): an Adventure or Coliseum enemy, an XWM
    #: DigiXros material, a DMXW Friend, a Burst Evolution form. The egg
    #: list, the Digidex and the DigiXros code read the same field.
    NOT_RAISED = ("Unobtainable", "Friend")

    def _on_picker_monster(self, index):
        if not 0 <= index < len(self.picker_monsters):
            return
        monster = self.picker_monsters[index]
        before = len(game_globals.pet_list)
        self._spawn_pet(monster)
        if len(game_globals.pet_list) > before:
            self.action_counters["Add Pet"] += 1
            pet = game_globals.pet_list[-1]
            added = (pet.module, monster.get("version"), monster.get("name"))
            self.added[added] = self.added.get(added, 0) + 1
            self._notes[f"pet:{index}"] = f"{pet.name} joined the party ({len(game_globals.pet_list)})"
        else:
            press.refuse(self.ui_manager, self.grid.card_rect(self.grid.index()))
        # The party changed: every tile (a full party dims them) and the strip
        for key in list(self._builders):
            self._rebuild(key)
        self._party_changed()

    def on_back(self):
        """BACK and B: a step back inside ADD; at the first level, EXIT."""
        if self.tab == "add" and self.picker_step > 0:
            runtime_globals.game_sound.play("cancel")
            self._step_to(self.picker_step - 1, -1)
            return
        self.on_exit()

    def _get_hatchable_versions(self, module) -> list:
        """Versions of ``module`` that currently have an obtainable egg (or
        a device's first Digimon, utils.egg_rules.starting_forms: the Mini
        Xros Wars has no egg).

        Same availability rules as the egg selector: a special egg only counts
        once its unlock — or its G-Cell fragment — is held.
        """
        from utils.egg_rules import starting_forms
        versions = []
        for egg in starting_forms(module):
            if egg.get("special", False):
                special_key = egg.get("special_key", "")
                module_name = egg.get("module", module.name)
                if special_key == "gcell_fragment":
                    fragment_key = f"{module_name}@{egg.get('version', 1)}"
                    if fragment_key not in getattr(game_globals, "gcell_fragments", []):
                        continue
                elif special_key and not is_unlocked(module_name, None, special_key):
                    continue
            version = egg.get("version")
            if version is not None and version not in versions:
                versions.append(version)
        return sorted(versions)

    def _spawn_pet(self, monster) -> None:
        """Create the chosen monster and put it in the party."""
        if len(game_globals.pet_list) >= game_globals.configuration.max_pets:
            runtime_globals.game_console.log("[SceneDebug] Party is full, pet not added")
            runtime_globals.game_sound.play("cancel")
            return

        # get_all_monsters returns the raw records, which carry no module.
        pet_data = dict(monster)
        pet_data["module"] = self.picker_modules[self.picker_module_index]

        pet = GamePet(pet_data)
        game_globals.pet_list.append(pet)
        register_digidex_entry(pet.name, pet.module, pet.version)

        # Pet size depends on how many are in the party, so the whole row is
        # resized when one joins.
        refresh_pet_sizes()
        distribute_pets_evenly()

        runtime_globals.game_console.log(
            f"[SceneDebug] Added {pet.name} (v{pet.version}) from {pet.module}")

    # ------------------------------------------------------------ the strip
    def _pet_note(self, pet):
        """The bar's line for a chosen Digimon: what the tools change."""
        return (f"{pet.name}: Lv {getattr(pet, 'level', 0)}, {getattr(pet, 'weight', 0)}G, "
                f"{getattr(pet, 'mistakes', 0)} mistakes, effort {getattr(pet, 'effort', 0)}, "
                f"{getattr(pet, 'win', 0)}/{getattr(pet, 'battles', 0)} wins")

    def _party_changed(self):
        """A Digimon joined or left: the strip shows the party again."""
        ids = self._party_ids()
        if ids != self._pets_seen:
            self._pets_seen = ids
            self.strip.selector.set_pets(game_globals.pet_list)
        self.strip.refresh()

    # ------------------------------------------------------------ drawing
    def _draw_scroll_bar(self, canvas, x, _ms):
        """Right of the tiles, while they do not all fit: the track and
        where the view is."""
        span = self.grid.scroll_span() if self.grid is not None else None
        if not span or span[1] <= 0:
            return
        scroll, most, area = span
        P = self.palette
        track = pygame.Rect(x + BAR_X + 1, area.top, 1, area.height)
        canvas.fill(P["panel_light"], track)
        thumb = max(6, track.h * area.height // (area.height + int(most)))
        y = track.y + int((track.h - thumb) * min(1.0, scroll / most))
        canvas.fill(P["title"], (x + BAR_X, y, 2, thumb))

    # ------------------------------------------------------------ loop
    def update(self):
        if self.strip:
            self.strip.update()
        self._load_art()
        super().update()
        self.set_description(self.grid.description)
        self._sync_frame()

    def handle_event(self, event) -> bool:
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type = event[0]
        if event_type == "SELECT" and self.strip:
            self.strip.switch_mode()
            return True
        if super().handle_event(event):
            return True
        if event_type in ("L", "R") and self.grid._launch < 0:
            # From the strip or the header too
            return self._turn(-1 if event_type == "L" else 1)
        return False

    # Debug action methods
    def _add_60min(self) -> bool:
        """Add 60 minutes to pet timers WITHOUT gameplay events.

        Shifting only _rt_origin used to make the per-minute tick see 60
        elapsed minutes at once, so pets instantly lost hunger/strength and
        pooped. Instead: advance the real-time clocks (hatch timers), swallow
        the jump in the minute tick (no hunger/poop/care/death events), and
        credit the evolution clock directly so evolution still progresses.
        """
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet._rt_origin -= 60 * 60      # real-time clocks move forward
            pet._rt_last_minute += 60      # minute tick skips the jump: no events

            # Evolution time still advances (same conditions as the tick)
            module = get_module(pet.module)
            counts_asleep = getattr(module, 'count_evolution_while_sleeping', True)
            if pet.state not in ("nap", "dead") or (pet.state == "nap" and counts_asleep):
                pet._evol_minutes += 60
                pet.update_evolution()

            pet.edited = True
        return True

    def _add_sickness(self) -> bool:
        """A dose of sickness (Dots), and one to the sicknesses count."""
        return self._add_ailment("sick")

    def _add_injury(self) -> bool:
        """A dose of injury (Skull), and one to the injuries count."""
        return self._add_ailment("injury")

    def _add_ailment(self, kind) -> bool:
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            setattr(pet, kind, ailments.doses(pet, kind) + 1)
            total = ailments.TOTALS[kind]
            setattr(pet, total, int(getattr(pet, total, 0) or 0) + 1)
            pet.edited = True
        return True

    def _add_mistake(self) -> bool:
        """Add care mistake or remove condition heart."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            if get_module(pet.module).use_condition_hearts:
                if pet.condition_hearts > 0:
                    pet.condition_hearts -= 1
            else:
                pet.mistakes += 1
            pet.edited = True
        return True

    def _add_effort(self) -> bool:
        """Add to effort counter."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.effort += 1
            pet.edited = True
        return True

    def _add_overfeed(self) -> bool:
        """Add to overfeed counter."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.overfeed += 1
            pet.edited = True
        return True

    def _special_encounter_on(self) -> bool:
        """Turn special encounter ON."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.special_encounter = True
            pet.edited = True
        return True

    def _special_encounter_off(self) -> bool:
        """Turn special encounter OFF."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.special_encounter = False
            pet.edited = True
        return True

    def _add_experience(self) -> bool:
        """Add 100 experience points."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.add_experience(100)
            pet.edited = True
        return True

    def _add_level(self) -> bool:
        """Add 1 level (max 10)."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            if pet.level < 10:
                pet.level += 1
            pet.edited = True
        return True

    def _add_quest_count(self) -> bool:
        """Add to quest completed counter."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.quests_completed += 1
            pet.edited = True
        return True

    def _reset_weight(self) -> bool:
        """Reset weight to minimum."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.weight = pet.min_weight
            pet.edited = True
        return True

    def _add_trophy(self) -> bool:
        """Add a trophy."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.trophies += 1
            pet.edited = True
        return True

    def _add_vital_values(self) -> bool:
        """Add 1000 vital values (max 9999)."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.vital_values = min(9999, pet.vital_values + 1000)
            pet.edited = True
        return True

    def _add_stage5_kill(self) -> bool:
        """Add to stage 5 enemy kills."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.enemy_kills[5] += 1
            pet.edited = True
        return True

    def _add_sleep_disturbance(self) -> bool:
        """Add sleep disturbance."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.sleep_disturbances += 1
            pet.edited = True
        return True

    def _add_battle_win(self) -> bool:
        """Add battle and win."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.battles += 1
            pet.totalBattles += 1
            pet.win += 1
            pet.totalWin += 1
            pet.edited = True
        return True

    def _add_battle_lose(self) -> bool:
        """Add battle loss."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.battles += 1
            pet.totalBattles += 1
            pet.edited = True
        return True

    def _reset_dp(self) -> bool:
        """Reset DP to energy value."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.dp = pet.energy
            pet.edited = True
        return True

    def _force_nap(self) -> bool:
        """Force all pets to nap."""
        if not game_globals.pet_list:
            return False

        for pet in game_globals.pet_list:
            pet.set_state("nap")
            pet.edited = True
        return True

    def _force_poop(self) -> bool:
        """Force all pets to poop."""
        if not game_globals.pet_list:
            return False

        for pet in game_globals.pet_list:
            pet.force_poop()
            pet.edited = True
        return True

    def _kill_pets(self) -> bool:
        """Kill selected pets."""
        selected_pets = get_selected_pets()
        if not selected_pets:
            return False

        for pet in selected_pets:
            pet.set_state("dead")
            pet.edited = True
        return True

    def _add_traited_egg(self) -> bool:
        """Add random traited egg."""
        if not runtime_globals.game_modules:
            return False

        # Get a random module
        module_names = list(runtime_globals.game_modules.keys())
        random_module_name = random.choice(module_names)
        random_module = runtime_globals.game_modules[random_module_name]

        # Get random egg from that module
        eggs = random_module.get_monsters_by_stage(0)
        if not eggs:
            return False

        random_egg = random.choice(eggs)
        key = f"{random_module_name}@{random_egg['version']}"
        if key not in game_globals.traited:
            game_globals.traited.append(key)

        runtime_globals.game_console.log(f"[SceneDebug] Added traited egg: {random_egg['name']} from {random_module_name}")
        return True

    def _add_gcell_fragment(self) -> bool:
        """Add G-Cell fragment for DMGZ v1."""
        fragment_key = "DMGZ@1"

        # Initialize gcell_fragments if it doesn't exist
        if not hasattr(game_globals, 'gcell_fragments'):
            game_globals.gcell_fragments = []

        # Add fragment if not already present
        if fragment_key not in game_globals.gcell_fragments:
            game_globals.gcell_fragments.append(fragment_key)
            runtime_globals.game_console.log(f"[SceneDebug] Added G-Cell fragment: {fragment_key}")
            return True
        else:
            runtime_globals.game_console.log(f"[SceneDebug] G-Cell fragment already exists: {fragment_key}")
            return False

    def _reset_quests(self) -> bool:
        """Reset daily quests."""
        game_globals.quests = generate_daily_quests()
        runtime_globals.game_console.log("[SceneDebug] Daily quests reset")
        return True

    def _complete_quests(self) -> bool:
        """
        Complete all currently available quests.
        """
        if not game_globals.quests:
            runtime_globals.game_console.log("[SceneDebug] No quests available to complete.")
            return False

        for quest in game_globals.quests:
            force_complete_quest(quest.id)

        runtime_globals.game_console.log("[SceneDebug] All quests forcibly completed.")
        return True

    def _try_event(self) -> bool:
        """Attempt to trigger an event."""
        event = get_hourly_random_event()
        if event:
            game_globals.event = event
            runtime_globals.game_console.log(f"[SceneDebug] Triggered event: {event.name}")
            return True
        else:
            runtime_globals.game_console.log("[SceneDebug] No event triggered")
            return False

    def _add_all_items(self) -> bool:
        """Add 1 of each item from all modules to the inventory."""
        from utils.inventory_utils import add_to_inventory

        items_added = 0
        for module in runtime_globals.game_modules.values():
            if hasattr(module, 'items') and module.items:
                for item in module.items:
                    add_to_inventory(item.id, 1)
                    items_added += 1

        runtime_globals.game_console.log(f"[SceneDebug] Added {items_added} items to inventory.")
        return items_added > 0

    def _add_currency(self) -> bool:
        """Add 1000 of every currency a module declares (shop.json), up to
        the currency's cap where it has one (the iC's 9,999)."""
        from utils.currency_utils import add_currency

        currencies = 0
        for module_name, module in runtime_globals.game_modules.items():
            for currency in getattr(module, "currencies", None) or []:
                if currency.get("name"):
                    add_currency(module_name, currency["name"], 1000)
                    currencies += 1

        runtime_globals.game_console.log(f"[SceneDebug] Added 1000 to {currencies} currencies.")
        return currencies > 0

    def _add_card_packs(self) -> bool:
        """Open one of every card pack each module declares (cards.json), as
        a bought one is: the cards join the collection, and the pack reveal
        plays back on the main screen. Packs are never held unopened."""
        from utils import card_utils

        opened = 0
        for module_name, data in card_utils.modules_with_cards():
            for pack in data.get("packs") or []:
                drawn = card_utils.open_pack(module_name, pack.get("id"))
                if drawn:
                    card_utils.announce_cards(drawn, module_name, pack.get("id"), wait_for_main=True)
                    opened += 1

        runtime_globals.game_console.log(f"[SceneDebug] Opened {opened} card packs.")
        return opened > 0

    # Temporary, for testing the holo (owner, 2026-10-21): off for the release.
    # def _add_shiny_card(self) -> bool:
    #     """A shiny copy of one random card of each module with cards (Soul
    #     Plates are never shiny), for testing the holo."""
    #     import random
    #     from utils import card_utils
    #
    #     added = 0
    #     for module_name, data in card_utils.modules_with_cards():
    #         cards = [card for card in data["cards"]
    #                  if card_utils.card_can_be_shiny(module_name, card.get("id"))]
    #         if not cards:
    #             continue
    #         card = random.choice(cards)
    #         if card_utils.add_card_copy(module_name, card["id"], shiny=True):
    #             card_utils.announce_cards([(card, True)], module_name, wait_for_main=True)
    #             added += 1
    #
    #     runtime_globals.game_console.log(f"[SceneDebug] Added {added} shiny cards.")
    #     return added > 0
