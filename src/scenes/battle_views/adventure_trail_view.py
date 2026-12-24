"""
Adventure (UI rework 3.0, 2026-11-17) - the module's one screen, opened by a
module card of the Battle scene's ADVENTURE tab, in place of the old journey
choice and area choice (adventure_journey_selection_view,
adventure_area_selection_view; removed 2026-11-21, backed up under
utilities/backups/src/scenes/battle_views/, their helpers start_journey and
pay_entry_or_refuse moved here).

The owner approved it from mockups on 2026-11-17
(utilities/claude/ui_rework/adventure_mockups.py; the plan's section "the
adventure screens" in utilities/claude/docs/battle-scene-plan.md). From the
tab: A (the card), A (FIGHT) and the battle starts.

    journeys a module with several opens on their list first (owner,
             2026-11-17: "it should select the journey"): a row each with
             the journey's icon (else its current area's icon, else that
             area's boss as a shadow on the LCD paper), its name, where it
             stands and a bar of its areas; the last one entered under the
             cursor, so A, A, A from the tab still fights. Choosing one
             slides its screen in; BACK returns to the list
    header   the journey (a module with several: L/R, the arrows past the
             pane's edge or a swipe turn it, the pane sliding in; A or a tap
             opens the list), VIEW (the trail or the board, remembered for
             the module this session)
    trail    the areas as a road through the ADVENTURE header's dusk
             country: a flag on each cleared area, the current one a ring,
             the ones not reached dark; the party's leader stands on the
             chosen one and hops along the road to another; that area's
             boss waits beside it (a silhouette until beaten); a tag over it
             with the area's icon (battle.json area `icon`), AREA n and a
             pip a round (the boss red, a rest stop the DMX's R). Focused,
             left/right choose the area, A fights; a tap on a stop chooses
             it, a sideways swipe walks the road
    board    the same choice as numbered plates, six a row
    FIGHT    the chosen area (NEXT on a Next and Reset journey, which has
             no choice; RESET beside it asks a second press); an entry fee
             shows here, and dims it when the money does not reach
    ITEMS    the module's battle items, a drawer over the trail: one item a
             module at a time (owner, 2026-11-17: never two buffs), the one
             in use shown on ITEMS (IN USE) until it wears off, so a player
             who left mid-area sees it when back
    strip    the party (PartyStrip, no NEED mode): who fights, lit

Built on MinigameGrid (a free layout; the trail and the board are its decor,
repainted as they move), so the motions are the other menus': the tiles
arriving in turn, the cursor's corners sliding, the focused tile lifting, a
press swelling it. Everything at 1x, scaled whole.
"""
import math
import os
import random

import pygame

from core import constants, game_globals, runtime_globals
from models import journey as journey_model
from models.animation import PetFrame
from scenes.battle_views.battle_tabs_view import AdventureHeader
from scenes.party_strip import PartyStrip, cost_icon
from ui.battle_kit import (GOLD, KEY, SHADOW, WHITE, fonts as _fonts, mix as _mix, picture as _picture,
                           plate_colors as _plate_colors, sprite_crop as _sprite_crop, text as _text,
                           title as _title)
from ui import pixel_art
from ui.components.minigame_grid import Card, MinigameGrid
from ui.minigame_icons import BATTLE_FOLDER
from ui.scene_palette import dim, scene_palette
from utils import battle_items, currency_utils, journey_progress
from utils.asset_utils import image_load
from utils.pet_utils import field_limit_note, get_battle_targets, get_selected_pets, over_field_limit, stat_hearts


def no_money():
    """The iC's "No Money": the player cannot pay an area's entry fee."""
    runtime_globals.game_sound.play("fail")
    runtime_globals.game_message.add_slide(
        "No Money", (255, 80, 80), 56 * runtime_globals.UI_SCALE,
        runtime_globals.FONT_SIZE_SMALL)


def pay_entry_or_refuse(module, area, round_num, journey=None) -> bool:
    """Charge the entry fee when a battle enters *area* of *journey* (its
    first round). False, with "No Money", when the balance does not cover
    it."""
    found = module.resolve_journey(journey)
    first = found.area_at(area) if found else None
    first_round = first.rounds[0].round if first and first.rounds else 1
    if int(round_num or 1) != first_round:
        return True
    if currency_utils.pay_entry(module, area, get_battle_targets(), found):
        return True
    no_money()
    return False


def start_journey(module, journey, change_view):
    """Go into *journey*: a "Random" one fights a random round at once, drawn
    by its areas' weights (its entry fee paid), any other opens its screen
    ("adventure")."""
    if journey.style == "Random":
        spot = journey.random_spot()
        if spot is None:
            runtime_globals.game_sound.play("cancel")
            return
        area, round_num = spot
        if not pay_entry_or_refuse(module, area, round_num, journey):
            return
        game_globals.last_adventure_module = module.name
        game_globals.save()
        change_view("adventure_battle", module=module, area=area, round_num=round_num, journey=journey.id)
        return
    change_view("adventure", module=module, journey=journey.id)


#: The grid (1x, on screen): the header, the pane, the FIGHT row
GRID = (4, 26, 232, 154)
#: Inside the grid (1x)
HEAD = (0, 0, 170, 24)
VIEW = (172, 0, 60, 24)
PANE = (0, 26, 232, 88)
ROW = (0, 116, 232, 36)
SIDE_W = 56
#: The item drawer over the pane and the row, its rows where they scroll
DRAWER = (0, 26, 232, 126)
DRAWER_ROWS = (0, 44, 232, 106)
ITEM_ROW = (220, 32)
#: The journey list: a row each, taller when there are only two; more than
#: three scroll
PICK_H, PICK_H_TWO, PICK_SHOWN = 50, 62, 3
#: The LCD's paper an area's icon is drawn on (the game's palette:
#: utilities/claude/area_icons_20261117.py)
PAPER = (255, 218, 218)
RED = (255, 96, 84)
#: The road: between areas, between rounds, the sign before an area's rounds
STEP_AREA, STEP_ROUND, SIGN_GAP, ROAD_START = 58, 34, 14, 30
#: The board: six plates a row, three rows shown
BOARD_COLS, BOARD_W, BOARD_H = 6, 36, 25
#: Times (ms): a walk along the road, the view flipping, a charge at FIGHT
WALK_MS, FLIP_MS, CHARGE_MS = 450, 220, 900
#: How long a note stays in the description bar (ms)
NOTE_MS = 2000

MODE_NOTES = {"all": "ALL: every {one} that can battle", "sel": "SEL: the {many} you chose"}


# ---------------------------------------------------------------- helpers
def _fit_text(text, room, big=False):
    """*text* cut to *room* pixels in the small font (the big one when it fits)."""
    big_font, small_font = _fonts()
    if big and big_font.size(text)[0] <= room:
        return text, True
    while small_font.size(text)[0] > room and len(text) > 1:
        text = text[:-1]
    return text, False


def _pet_art(pet, frame, size, flip=False):
    """*pet*'s *frame* at *size* px high (1x): its pixel grid at a whole
    multiple; HD art in proportion."""
    try:
        sprite = pet.get_sprite(frame.value)
    except Exception:
        sprite = None
    if sprite is None:
        return None
    art = pixel_art.native_pixels(sprite)
    w, h = art.get_size()
    if size % h == 0:
        art = pygame.transform.scale(art, (w * size // h, size))
    else:
        art = pygame.transform.smoothscale(art.convert_alpha(), (max(1, w * size // h), size))
    return pygame.transform.flip(art, True, False) if flip else art


def _short_effect(item):
    """An item's effect in a few words: the last sentence of its description
    ("Usable by any family. Attack +1." -> "Attack +1")."""
    text = (getattr(item, "description", "") or "").strip().rstrip(".")
    return text.split(". ")[-1] if text else ""


def block_note(pet, entering=True):
    """Why *pet* cannot fight, in the player's words (battle_block_reason
    gives the engine's)."""
    reason = pet.battle_block_reason(entering=entering) or ""
    name = pet.name
    if reason == "dead":
        return f"{name} is gone"
    if reason == "hungry" or reason.startswith("hunger"):
        return f"{name} is hungry"
    if reason.startswith("dp"):
        return f"{name} needs DP"
    if reason.startswith("sick"):
        return f"{name} is sick"
    if reason.startswith("injur"):
        return f"{name} is injured"
    if reason.startswith("stage"):
        return f"{name} is too young to fight"
    if reason.startswith("asleep"):
        return f"{name} is asleep"
    if reason == "misbehaving":
        return f"{name} is misbehaving"
    if reason == "non-combat":
        # A non-combat module's pet (D15) while All Pets Fight is off
        return f"{name} does not fight"
    return f"{name} cannot fight now"


def cost_short(pet):
    """"Hunger" or "DP" when *pet* cannot pay a battle's cost, else None."""
    reason = pet.battle_block_reason(entering=False) or ""
    if reason == "hungry" or reason.startswith("hunger"):
        return "Hunger"
    if reason.startswith("dp"):
        return "DP"
    return None


_art_cache = {}


def rest_art(name):
    """The rest stop's art (assets/ui/battle_icons/rest_*.png, white), or None."""
    if name not in _art_cache:
        try:
            _art_cache[name] = image_load(os.path.join(BATTLE_FOLDER, f"{name}.png")).convert_alpha()
        except Exception:
            _art_cache[name] = None
    return _art_cache[name]


# ---------------------------------------------------------------- the view
class AdventureTrailView:
    """A module's adventure: its journey, the area, FIGHT, the items, the party."""

    TITLE = "ADVENTURE"
    HAS_BACK = True
    #: The modules shown as a board, the area chosen in each journey, the
    #: journey open last in each module (this session)
    _boards = set()
    _picked = {}
    _journeys = {}

    def __init__(self, scene, change_view_callback, module=None, journey=None, **_ignored):
        self.scene = scene
        self.ui_manager = scene.ui_manager
        self.change_view = change_view_callback
        self.module = module
        self.title = module.name if module is not None else self.TITLE
        self.palette = scene_palette(self.ui_manager.theme, self.ui_manager.get_theme_colors())
        self.journeys = module.available_adventure_journeys() if module is not None else []
        self.j = self._first_journey(journey)
        self.board = module is not None and module.name in type(self)._boards
        #: The journey list shows first when there are several (unless a
        #: journey was asked for)
        self.picking = len(self.journeys) > 1 and journey is None
        self._pick_art = {}
        self.drawer = False
        self.armed = False
        self.walk = None                # (from x, to x, start ms)
        self.flip_ms = None
        self.charge_ms = None
        self.scroll = 0.0
        self._pending = None
        self._note = None               # (text, until ms)
        self._drag = None
        self._cache = {}
        self._enemies = {}
        self._icons = {}
        self._version = 0

        self.grid = MinigameGrid(*GRID)
        self.grid.on_change = self._on_card
        self.grid.on_start = self._on_start
        self.grid.decor = self._decor
        self.grid.decor_key = self._decor_key
        if len(self.journeys) > 1:
            self.grid.on_turn = self._turn
        self.ui_manager.add_component(self.grid)

        self.strip = PartyStrip(takers=self._takers, meter=self._meter, pose=self._pose, note=self._pet_note,
                                mode_notes=MODE_NOTES, verb="battle", scene="battle", need=False)
        self.strip.on_refresh = self._party_changed
        self.ui_manager.add_component(self.strip.selector)

        self._statics()
        self._load_journey()
        self._build("fight")
        self.strip.start()
        self.ui_manager.set_focused_component(self.grid)

    # ------------------------------------------------------------ journeys
    def _first_journey(self, wanted):
        if not self.journeys:
            return 0
        ids = [j.id for j in self.journeys]
        for candidate in (wanted, type(self)._journeys.get(self.module.name)):
            if candidate in ids:
                return ids.index(candidate)
        preferred = journey_progress.preferred(self.module, get_selected_pets())
        return self.journeys.index(preferred) if preferred in self.journeys else 0

    @property
    def journey(self):
        return self.journeys[self.j] if self.journeys else None

    def next_and_reset(self):
        return self.journey is not None and self.journey.style == "Next and Reset"

    def _turn(self, step):
        """Another journey (L/R, the arrows past an edge, a swipe, a tap on
        the header's arrows): its pane slides in."""
        if len(self.journeys) < 2 or self.drawer or self.picking or self.grid._launch >= 0:
            return False
        runtime_globals.game_sound.play("menu")
        self.j = (self.j + step) % len(self.journeys)
        type(self)._journeys[self.module.name] = self.journey.id
        self.grid.slide(1 if step > 0 else -1)
        self._load_journey()
        self._build(self._key(), pop=False)
        return True

    def _drop_locked(self, limits):
        """Areas a module unlock still closes to every Digimon heading in
        stay out (the old area choice's rule)."""
        journey = self.journey
        has_unlocks = any(a.unlock for a in journey.areas)
        if not self.module.get_area_locks() and not has_unlocks:
            return limits
        versions = {getattr(p, "version", None) for p in self._fighters()} - {None} or {None}
        return {area: rounds for area, rounds in limits.items()
                if any(self.module.is_area_unlocked(area, v, journey) for v in versions)}

    def _load_journey(self):
        """The journey's stops: an area each (sequential rounds, Next and
        Reset), else a round each; their state from the saved progress."""
        journey = self.journey
        self.nodes = []
        self.walk = None
        self._enemies = {}
        self._cache = {k: v for k, v in self._cache.items() if not (isinstance(k, tuple) and k[0] in ("tag", "road"))}
        if journey is None:
            self.sel = 0
            return
        limits = self._drop_locked(journey.round_counts())
        order = [a for a in journey.area_numbers() if a in limits]
        area_now, round_now = journey_progress.position(journey)
        current = order.index(area_now) if area_now in order else 0
        per_area = journey.sequential_rounds or self.next_and_reset() or journey.style == "Random"
        for i, number in enumerate(order):
            area = journey.area_at(number)
            state = "done" if i < current else "current" if i == current else "locked"
            kinds = ["feed" if r.feeding else "boss" if r.boss else "fight" for r in area.rounds]
            if per_area:
                fought = len(kinds) if state == "done" else (
                    sum(1 for r in area.rounds if r.round < round_now) if state == "current" else 0)
                boss_number = journey.boss_round(number)
                boss = area.round_at(boss_number) if boss_number is not None else next(
                    (r for r in reversed(area.rounds) if not r.feeding), None)
                self.nodes.append({"area": number, "round": None, "label": area.label, "state": state,
                                   "kinds": kinds, "fought": fought, "enemy_round": boss, "first": False})
                continue
            for rnd in area.rounds:
                if rnd.feeding:
                    continue
                st = state
                if state == "current":
                    st = "done" if rnd.round < round_now else "current" if rnd.round == round_now else "locked"
                self.nodes.append({"area": number, "round": rnd.round,
                                   "label": f"{area.label}-{area.battle_number(rnd.round)}", "state": st,
                                   "kinds": ["boss" if rnd.boss else "fight"], "fought": 1 if st == "done" else 0,
                                   "enemy_round": rnd, "first": rnd is next(r for r in area.rounds if not r.feeding)})
        now = next((i for i, n in enumerate(self.nodes) if n["state"] == "current"), max(0, len(self.nodes) - 1))
        picked = type(self)._picked.get(journey.key)
        if self.next_and_reset() or picked is None or not 0 <= picked < len(self.nodes) \
                or self.nodes[picked]["state"] == "locked":
            picked = now
        self.sel = picked
        self.scroll = self._scroll_goal()

    def node(self):
        return self.nodes[self.sel] if self.nodes else None

    # ------------------------------------------------------------ the party
    @staticmethod
    def _fighters():
        """Who would fight (before the field limit cuts them)."""
        return [pet for pet in get_selected_pets() if pet.can_battle()]

    def _leader(self):
        fighters = self._fighters()
        if fighters:
            return fighters[0]
        living = [p for p in game_globals.pet_list if p.state != "dead" and p.stage > 0]
        return living[0] if living else None

    @staticmethod
    def _takers(chosen):
        return [pet for pet in chosen if pet.can_battle()]

    @staticmethod
    def _meter(pet):
        if getattr(pet, "stage", 0) <= 0 or pet.state == "dead":
            return None
        from ui import no_fight_mark
        if no_fight_mark.shows(pet):
            # It sits battles out (a DinoKun with All Pets Fight off): the
            # crossed-out sword under it, in the battle's party only
            return ("badge", no_fight_mark.picture(1))
        cost = cost_short(pet)
        if cost:
            icon = cost_icon(cost)
            return ("badge", icon) if icon is not None else None
        hearts = stat_hearts(pet, "strength")
        return ("hearts", hearts) if hearts else None

    @staticmethod
    def _pose(pet):
        if getattr(pet, "stage", 0) > 0 and pet.state != "dead" and cost_short(pet):
            return [PetFrame.LOSE, PetFrame.ANGRY]
        return None

    @staticmethod
    def _pet_note(pet):
        return f"{pet.name} fights" if pet.can_battle() else block_note(pet)

    def _party_changed(self):
        """Who fights changed: FIGHT's state, the items they can take."""
        if getattr(self, "grid", None) is not None and self.grid.items and not self.drawer and not self.picking:
            self._refresh_row()
        self._cache.pop(("leader",), None)
        self._version += 1

    # ------------------------------------------------------------ the cards
    def _key(self):
        card = self.grid.current()
        return card.key if card is not None else "fight"

    def _side_keys(self):
        keys = []
        if self.next_and_reset():
            keys.append("reset")
        if self._item_rows() or battle_items.active_item(self.module):
            keys.append("items")
        return keys

    def _layout(self):
        """(key, rect) of the screen's tiles."""
        out = []
        if len(self.journeys) > 1:
            out.append(("journey", pygame.Rect(HEAD)))
        out.append(("view", pygame.Rect(VIEW)))
        if not self.next_and_reset():
            out.append(("trail", pygame.Rect(PANE)))
        side = self._side_keys()
        x, y, w, h = ROW
        fight_w = w - len(side) * (SIDE_W + 2)
        out.append(("fight", pygame.Rect(x, y, fight_w, h)))
        for i, key in enumerate(side):
            out.append((key, pygame.Rect(x + fight_w + 2 + i * (SIDE_W + 2), y, SIDE_W, h)))
        return out

    def _build(self, focus="fight", pop=True):
        """The tiles of the screen (or of the drawer), the cursor on *focus*."""
        if self.drawer:
            rows = self._item_rows()
            cards = [self._item_card(item, quantity) for item, quantity in rows]
            rects = [pygame.Rect(6, DRAWER_ROWS[1] + i * 34, *ITEM_ROW) for i in range(len(cards))]
            self.grid.set_layout(rects, DRAWER_ROWS)
        elif self.picking:
            rects = self._pick_rects()
            cards = [self._card_pick(journey, rects[i].size) for i, journey in enumerate(self.journeys)]
            self.grid.set_layout(rects, (0, 0, GRID[2], GRID[3]) if len(rects) > PICK_SHOWN else None)
            if focus is None or not str(focus).startswith("pick:"):
                focus = f"pick:{self.journey.id}"
        else:
            layout = self._layout()
            cards = [self._card(key, rect.size) for key, rect in layout]
            self.grid.set_layout([rect for _key, rect in layout], None)
        keys = [c.key for c in cards]
        index = keys.index(focus) if focus in keys else (keys.index("fight") if "fight" in keys else 0)
        self.grid.set_cards(cards, index)
        self.grid.scroll_to_cursor()
        if not pop:
            self.grid.skip_pop()
        self._version += 1

    def _card(self, key, size):
        return getattr(self, f"_card_{key}")(size)

    def _refresh_card(self, key):
        if self.picking or self.drawer:
            return
        rect = dict(self._layout()).get(key)
        if rect is not None:
            self.grid.replace_card(self._card(key, rect.size))

    def _refresh_row(self):
        """FIGHT and its neighbours again (a new area, the party, an item);
        the whole layout when ITEMS comes or goes."""
        keys = [c.key for c in self.grid.cards]
        wanted = [key for key, _r in self._layout()]
        if keys != wanted:
            self._build(self._key(), pop=False)
            return
        for key in ("fight", "reset", "items", "trail"):
            if key in keys:
                self._refresh_card(key)

    # the header
    def _card_journey(self, size):
        journey = self.journey
        text, big = _fit_text(journey.name.upper(), size[0] - 30, big=True)

        def paint(lit):
            ink = self.palette["highlight"] if lit else self.palette["text"]

            def draw(s):
                for x, step in ((6, -1), (size[0] - 10, 1)):
                    pygame.draw.lines(s, ink, False, [(x + 4 * (step < 0), 8), (x + 4 * (step > 0), 12),
                                                      (x + 4 * (step < 0), 16)], 2)
                label = _text(text, ink, big)
                s.blit(label, (size[0] // 2 - label.get_width() // 2, size[1] // 2 - label.get_height() // 2))
            return _picture(size, draw)
        return Card("journey", journey.name, paint(False), paint(True),
                    f"{journey.name}, area {self._progress_text()}: press for the list", art_box=True)

    # the journey list
    def _pick_rects(self):
        h = PICK_H_TWO if len(self.journeys) <= 2 else PICK_H
        return [pygame.Rect(0, i * (h + 2), GRID[2], h) for i in range(len(self.journeys))]

    @staticmethod
    def _standing(journey):
        """(the current area's place from 0, the areas, its label)."""
        numbers = journey.area_numbers()
        area_now, _round = journey_progress.position(journey)
        index = numbers.index(area_now) if area_now in numbers else 0
        found = journey.area_at(area_now)
        return index, len(numbers), (found.label if found else str(area_now))

    def _journey_art(self, journey, box):
        """A journey's picture for the list, fitting *box* px: its own icon,
        else its current area's icon, else that area's boss as a shadow."""
        if journey.key in self._pick_art:
            return self._pick_art[journey.key]
        art = None
        names = [journey.icon] if journey.icon else []
        area_now, _round = journey_progress.position(journey)
        found = journey.area_at(area_now)
        if found is not None and getattr(found, "icon", ""):
            names.append(found.icon)
        for name in names:
            try:
                art = pixel_art.native_pixels(image_load(
                    os.path.join(self.module.folder_path, "icons", name + ".png")).convert_alpha())
                break
            except Exception:
                art = None
        if art is None and found is not None:
            number = journey.boss_round(found.area)
            rnd = found.round_at(number) if number is not None else next(
                (r for r in reversed(found.rounds) if not r.feeding), None)
            leader = self._leader()
            per_area = journey.sequential_rounds or journey.style in ("Next and Reset", "Random")
            seeded = random.Random(f"{journey.key}/{(found.area, None if per_area else getattr(rnd, 'round', None))}")
            pet = None
            if rnd is not None:
                pet = journey_model.pick(journey, rnd, leader, self.module.devices, rng=seeded) \
                    if leader is not None else (rnd.pets[0] if rnd.pets else None)
            shown = self._enemy_art(pet.name) if pet is not None else None
            if shown is not None:
                art = pygame.mask.from_surface(shown).to_surface(setcolor=(55, 34, 55, 255), unsetcolor=(0, 0, 0, 0))
        if art is not None:
            w, h = art.get_size()
            if w > box or h > box:
                k = box / max(w, h)
                art = pygame.transform.scale(art, (max(1, int(w * k)), max(1, int(h * k))))
            else:
                k = max(1, min(box // w, box // h))
                art = pygame.transform.scale(art, (w * k, h * k)) if k > 1 else art
        self._pick_art[journey.key] = art
        return art

    def _card_pick(self, journey, size):
        """A journey's row: its picture on the LCD paper, its name, where it
        stands, a bar of its areas, the arrows chasing when it is under the
        cursor."""
        w, h = size
        box = h - 10
        art = self._journey_art(journey, box - 4)
        index, total, label = self._standing(journey)
        left = box + 14
        name, big = _fit_text(journey.name.upper(), w - left - 34, big=True)
        random_style = journey.style == "Random"
        where = "AT RANDOM" if random_style else f"AREA {label}"
        count = "" if random_style else f"{index + 1}/{total}"
        bar_w = w - left - 34
        palette = self.palette

        def paint(lit, arrow=-1):
            def draw(s):
                window = pygame.Rect(5, 5, box, box)
                s.fill(PAPER, window)
                if art is not None:
                    s.blit(art, (window.centerx - art.get_width() // 2, window.centery - art.get_height() // 2))
                ink = GOLD if lit else palette["text"]
                if big:
                    _title(s, name, (left, 4), ink)
                else:
                    s.blit(_text(name, ink), (left, 6))
                y = h - 22 if h > 50 else h - 21
                s.blit(_text(where, palette["highlight"] if lit else palette["line"]), (left, y))
                if count:
                    tail = _text(count, palette["line"])
                    s.blit(tail, (left + bar_w - tail.get_width(), y))
                # a segment an area (a plain bar when there are too many)
                by = h - 8
                seg = (bar_w - (total - 1)) // total if total else 0
                if seg >= 2 and not random_style:
                    for i in range(total):
                        color = GOLD if i < index else (_mix(GOLD, palette["panel_shadow"], 0.45) if i == index
                                                        else _mix(palette["line"], palette["panel_shadow"], 0.6))
                        s.fill(color, (left + i * (seg + 1), by, seg, 3))
                else:
                    s.fill(_mix(palette["line"], palette["panel_shadow"], 0.6), (left, by, bar_w, 3))
                    done = bar_w if random_style else bar_w * index // max(1, total)
                    s.fill(GOLD, (left, by, done, 3))
                for i in range(3):
                    x = w - 26 + i * 6
                    pygame.draw.lines(s, WHITE if i == arrow else (GOLD if lit else palette["line"]), False,
                                      [(x, h // 2 - 4), (x + 3, h // 2), (x, h // 2 + 4)], 2)
            return _picture(size, draw)
        frames = [paint(True, arrow=k % 4 if k % 4 < 3 else -1) for k in range(4)]
        text = f"{journey.name}: a battle at random" if random_style else \
            f"{journey.name}: area {label}, {index + 1} of {total}"
        cache = {}

        def plate(pw, ph, lit, pressed):
            key = (pw, ph, lit, pressed)
            if key not in cache:
                cache[key] = pixel_art.bevel_shape(pw, ph, _plate_colors(palette, lit), left="point", right="point",
                                                   cut=5)
            return cache[key]
        card = Card(f"pick:{journey.id}", journey.name, paint(False), paint(True), text,
                    plate=plate, frames=frames, frame_ms=110, art_box=True)
        card.journey = journey
        return card

    def _progress_text(self):
        numbers = [n["area"] for n in self.nodes]
        now = next((n for n in self.nodes if n["state"] == "current"), None)
        areas = list(dict.fromkeys(numbers))
        if now is None or now["area"] not in areas:
            return f"{len(areas)} of {len(areas)}"
        return f"{areas.index(now['area']) + 1} of {len(areas)}"

    def _card_view(self, size):
        to = "TRAIL" if self.board else "BOARD"

        def paint(lit):
            ink = self.palette["highlight"] if lit else self.palette["text"]

            def draw(s):
                if self.board:                       # a road with a flag: the trail
                    for i in range(14):
                        s.fill(ink, (4 + i, 12 + round(2 * math.sin(i / 2.2)), 1, 2))
                    s.fill(GOLD, (5, 7, 1, 5))
                    s.fill(GOLD, (6, 7, 3, 2))
                else:                                # six plates: the board
                    for j in range(2):
                        for i in range(3):
                            s.fill(ink, (4 + i * 5, 7 + j * 5, 4, 4))
                label = _text(to, ink)
                s.blit(label, (21, size[1] // 2 - label.get_height() // 2))
            return _picture(size, draw)
        return Card("view", to, paint(False), paint(True),
                    f"Area {self._progress_text()}: see it as a {'trail' if self.board else 'board'}",
                    art_box=True)

    def _card_trail(self, size):
        empty = pygame.Surface(size, pygame.SRCALPHA)
        return Card("trail", "AREA", empty, empty, self._trail_text(), plate=False, art_box=True)

    def _trail_text(self):
        node = self.node()
        if node is None:
            return "No areas to fight"
        enemy = self._enemy(node)
        boss = enemy[0] if (enemy and node["state"] == "done") else "???"
        if node["round"] is not None:
            return f"Area {node['label']}: {boss}"
        fights = len([k for k in node["kinds"] if k != "feed"])
        return f"Area {node['label']}: {fights} battle{'s' if fights != 1 else ''}, boss {boss}"

    # FIGHT
    def _fight_spot(self):
        """(area, round) FIGHT enters, or None."""
        journey, node = self.journey, self.node()
        if journey is None or node is None:
            return None
        if self.next_and_reset():
            return journey_progress.position(journey)
        return node["area"], node["round"] or 1

    def _entry(self):
        """(price text, short) of the fee FIGHT pays, or ("", False)."""
        spot = self._fight_spot()
        if spot is None or self.journey.style == "Random":
            return "", False
        area, rnd = spot
        found = self.journey.area_at(area)
        first = found.rounds[0].round if found and found.rounds else 1
        if int(rnd or 1) != first:
            return "", False
        currency, cost = currency_utils.entry_cost(self.module, area, None, self.journey)
        if cost <= 0:
            return "", False
        unit = currency_utils.currency_unit(self.module.name, currency)
        price = f"{cost}{unit}" if unit else f"{cost} {currency}"
        return price, currency_utils.get_balance(self.module.name, currency) < cost

    def _fight_refusal(self):
        fighters = self._fighters()
        if not fighters:
            return "No Digimon can battle now"
        if over_field_limit(fighters):
            return field_limit_note("battle")
        if self.node() is None:
            return "No areas to fight"
        price, short = self._entry()
        if short:
            currency, _cost = currency_utils.entry_cost(self.module, self._fight_spot()[0], None, self.journey)
            have = currency_utils.format_amount(self.module.name, currency,
                                                currency_utils.get_balance(self.module.name, currency))
            return f"Entry {price}: you have {have}"
        return None

    def _gold_plate(self, disabled):
        cache = {}
        palette = self.palette

        def plate(w, h, lit, pressed):
            key = (w, h, lit, pressed)
            if key not in cache:
                if disabled:
                    colors = _plate_colors(palette, False, line=dim(palette["line"], 0.5, palette["panel"]),
                                           fill=_mix(palette["panel_shadow"], (0, 0, 0), 0.4))
                else:
                    amount = 0.22 if lit or pressed else 0.1
                    colors = _plate_colors(palette, lit, line=GOLD if lit else None,
                                           fill=_mix(palette["panel_shadow"], GOLD, amount))
                cache[key] = pixel_art.bevel_shape(w, h, colors, left="point", right="point", cut=8)
            return cache[key]
        return plate

    def _swords(self):
        if "swords" not in self._cache:
            self._cache["swords"] = _sprite_crop("Battle_Versus", (13, 5, 31, 30))
        return self._cache["swords"]

    def _shine(self, art, pos):
        """*art* with a glint on the diagonal at *pos* (its bright pixels lit)."""
        key = ("shine", pos)
        if key not in self._cache:
            out = art.copy()
            for y in range(art.get_height()):
                for x in range(art.get_width()):
                    c = art.get_at((x, y))
                    if c.a and 0 <= x + y - pos < 4 and (c.r + c.g + c.b) > 240:
                        out.set_at((x, y), _mix(c, WHITE, 0.6) + (c.a,))
            self._cache[key] = out
        return self._cache[key]

    def _card_fight(self, size):
        refusal = self._fight_refusal()
        node = self.node()
        word = "NEXT" if self.next_and_reset() else "RANDOM" if (self.journey and self.journey.style == "Random") else "FIGHT"
        where = f"AREA {node['label']}" if node is not None else ""
        if self.next_and_reset():
            area, rnd = journey_progress.position(self.journey)
            found = self.journey.area_at(area)
            where = f"AREA {found.label if found else area}"
        price, short = self._entry()
        swords = self._swords()
        w, h = size

        def paint(lit, arrow=-1, glint=None):
            def draw(s):
                if swords is not None:
                    art = self._shine(swords, glint) if glint is not None else swords
                    if refusal:
                        art = pixel_art.tint(art, (110, 110, 110))
                    s.blit(art, (22 - art.get_width() // 2, h // 2 - art.get_height() // 2))
                ink = GOLD if (lit and not refusal) else (dim(self.palette["text"], 0.5, self.palette["panel"])
                                                          if refusal else self.palette["text"])
                _title(s, word, (42, 3), ink)
                s.blit(_text(where, self.palette["text"]), (42, 21))
                if price:
                    coin = self._coin()
                    x = 42 + _fonts()[1].size(where)[0] + 8
                    if coin is not None:
                        s.blit(coin, (x, 22))
                        x += coin.get_width() + 2
                    s.blit(_text(price, RED if short else GOLD), (x, 21))
                if not refusal:
                    for i in range(3):
                        on = i == arrow
                        x = w - 26 + i * 6
                        pygame.draw.lines(s, WHITE if on else (GOLD if lit else self.palette["line"]), False,
                                          [(x, 12), (x + 3, 16), (x, 20)], 2)
            return _picture(size, draw)
        frames = []
        if not refusal and swords is not None:
            span = swords.get_width() + swords.get_height()
            for k in range(12):
                frames.append(paint(True, arrow=k % 4 if k % 4 < 3 else -1,
                                    glint=k * 6 if k * 6 <= span else None))
        description = refusal or self._fight_text()
        return Card("fight", word, paint(False), paint(True), description, disabled=refusal,
                    plate=self._gold_plate(refusal is not None), frames=frames, frame_ms=110, art_box=True)

    def _fight_text(self):
        if self.next_and_reset():
            area, _rnd = journey_progress.position(self.journey)
            return f"The next battle: area {area}"
        if self.journey and self.journey.style == "Random":
            return "A battle somewhere at random"
        price, _short = self._entry()
        if price:
            currency, _cost = currency_utils.entry_cost(self.module, self._fight_spot()[0], None, self.journey)
            have = currency_utils.format_amount(self.module.name, currency,
                                                currency_utils.get_balance(self.module.name, currency))
            return f"Entry {price}, you have {have}"
        return self._trail_text()

    def _coin(self):
        if "coin" not in self._cache:
            coin = pixel_art.base_sprite("Shop_Coin")
            self._cache["coin"] = pixel_art.fit_whole(pixel_art.native_pixels(coin), 8) if coin is not None else None
        return self._cache["coin"]

    # RESET
    def _card_reset(self, size):
        loop = pixel_art.base_sprite("Icon_Loop") if hasattr(pixel_art, "base_sprite") else None
        armed = self.armed

        def paint(lit):
            ink = RED if armed else (self.palette["highlight"] if lit else self.palette["text"])

            def draw(s):
                if loop is not None:
                    icon = pixel_art.tint(pygame.transform.scale(loop, (loop.get_width() * 2, loop.get_height() * 2)),
                                          ink)
                    s.blit(icon, (size[0] // 2 - icon.get_width() // 2, 4))
                label = _text("SURE?" if armed else "RESET", ink)
                s.blit(label, (size[0] // 2 - label.get_width() // 2, size[1] - 14))
            return _picture(size, draw)
        cache = {}
        palette = self.palette

        def plate(w, h, lit, pressed):
            key = (w, h, lit, pressed)
            if key not in cache:
                cache[key] = pixel_art.bevel_shape(w, h, _plate_colors(palette, lit, line=RED if armed else None),
                                                   left="point", right="point", cut=5)
            return cache[key]
        text = "Press again: back to the first area" if armed else "Start over from the first area"
        return Card("reset", "RESET", paint(False), paint(True), text, plate=plate, art_box=True)

    # ITEMS
    def _item_rows(self):
        return battle_items.battle_items(self.module, self._fighters()[:constants.FIELD_LIMIT] or None)

    def _item_art(self, item):
        key = ("item", item.id)
        if key not in self._cache:
            art = None
            name = getattr(item, "sprite_name", "") or ""
            if name:
                if not name.lower().endswith(".png"):
                    name += ".png"
                try:
                    art = pixel_art.fit_icon(image_load(os.path.join(self.module.folder_path, "items", name))
                                             .convert_alpha(), 24)
                except Exception:
                    art = None
            self._cache[key] = art
        return self._cache[key]

    def _card_items(self, size):
        using = battle_items.active_item(self.module)
        total = sum(q for _i, q in self._item_rows())
        icon = self._item_art(using) if using is not None else pixel_art.base_sprite("Icon_Filter_Battle")
        w, h = size

        def paint(lit, spark=None):
            def draw(s):
                box = None
                if icon is not None:
                    box = icon.get_rect(center=(w // 2, 13))
                    s.blit(icon, box)
                label = _text("IN USE" if using else "ITEMS",
                              GOLD if using else (self.palette["highlight"] if lit else self.palette["text"]))
                s.blit(label, (w // 2 - label.get_width() // 2, h - 14))
                if total:
                    pygame.draw.circle(s, GOLD, (w - 9, 8), 6)
                    number = _text(str(total), SHADOW)
                    s.blit(number, (w - 9 - number.get_width() // 2, 8 - number.get_height() // 2))
                if spark is not None and box is not None:     # a spark going round the item in use
                    edge = box.inflate(4, 4)
                    p = spark % (2 * (edge.w + edge.h))
                    if p < edge.w:
                        x, y = edge.x + p, edge.y
                    elif p < edge.w + edge.h:
                        x, y = edge.right - 1, edge.y + p - edge.w
                    elif p < 2 * edge.w + edge.h:
                        x, y = edge.right - 1 - (p - edge.w - edge.h), edge.bottom - 1
                    else:
                        x, y = edge.x, edge.bottom - 1 - (p - 2 * edge.w - edge.h)
                    s.fill(WHITE, (x - 1, y, 3, 1))
                    s.fill(WHITE, (x, y - 1, 1, 3))
            return _picture(size, draw)
        cache = {}
        palette = self.palette

        def plate(pw, ph, lit, pressed):
            key = (pw, ph, lit, pressed)
            if key not in cache:
                colors = _plate_colors(palette, lit, line=GOLD if using else None,
                                       fill=_mix(palette["panel_shadow"], GOLD, 0.18) if using else None)
                cache[key] = pixel_art.bevel_shape(pw, ph, colors, left="point", right="point", cut=5)
            return cache[key]
        frames = []
        if using is not None and icon is not None:
            edge = icon.get_rect().inflate(4, 4)
            frames = [paint(True, spark=k * 3) for k in range(2 * (edge.w + edge.h) // 3)]
        if using is not None:
            text = f"{using.name} in use: {_short_effect(using) or 'until it wears off'}"
        else:
            text = f"{total} battle item{'s' if total != 1 else ''}: one before the fight"
        # In use, the spark runs round it even when the cursor is elsewhere
        # would mean redrawing the grid all the time: it runs under the cursor.
        return Card("items", "ITEMS", paint(False), paint(True), text, plate=plate, frames=frames, frame_ms=120,
                    art_box=True)

    def _item_card(self, item, quantity):
        using = battle_items.active_item(self.module)
        refused = battle_items.refusal(item)
        mine = using is not None and using.id == item.id
        art = self._item_art(item)
        name, _big = _fit_text(item.name, 140)
        effect, _big = _fit_text(_short_effect(item), 140)
        w, h = ITEM_ROW

        def paint(lit):
            def draw(s):
                if art is not None:
                    shown = pixel_art.tint(art, (110, 110, 110)) if (refused and not mine) else art
                    s.blit(shown, (18 - shown.get_width() // 2, h // 2 - shown.get_height() // 2))
                ink = self.palette["highlight"] if lit else (self.palette["line"] if refused and not mine
                                                             else self.palette["text"])
                s.blit(_text(name, ink), (36, 4))
                s.blit(_text(effect, self.palette["line"]), (36, 17))
                tail = _text("IN USE", GOLD) if mine else _text(f"x{quantity}", GOLD)
                s.blit(tail, (w - 6 - tail.get_width(), h // 2 - tail.get_height() // 2))
            return _picture(ITEM_ROW, draw)
        cache = {}
        palette = self.palette

        def plate(pw, ph, lit, pressed):
            key = (pw, ph, lit, pressed)
            if key not in cache:
                colors = _plate_colors(palette, lit, line=GOLD if mine else None,
                                       fill=_mix(palette["panel_shadow"], GOLD, 0.2) if mine else None)
                cache[key] = pixel_art.bevel_shape(pw, ph, colors, left="point", right="point", cut=4)
            return cache[key]
        description = f"{item.name}: {_short_effect(item)}" if not refused else (
            f"{item.name} is in use until it wears off" if mine else refused)
        card = Card(f"item:{item.id}", item.name, paint(False), paint(True), description,
                    disabled=refused if not mine else None, plate=plate, art_box=True)
        card.item = item
        return card

    # ------------------------------------------------------------ actions
    def _on_card(self, card):
        if card.key != "reset" and self.armed:
            self.armed = False
            self._refresh_card("reset")
        if card.key == "trail":
            card.description = self._trail_text()

    def _on_start(self, card):
        # Called from the grid's update: acted on in update()
        self._pending = card

    def _act(self, card):
        key = card.key
        if key.startswith("pick:"):
            self.choose(self.journeys.index(card.journey))
        elif key == "journey":
            self.open_journeys()
        elif key == "view":
            self.toggle_view()
        elif key in ("trail", "fight"):
            self.fight()
        elif key == "reset":
            self.reset()
        elif key == "items":
            self.open_items()
        elif key.startswith("item:"):
            self.use_item(card.item)

    def choose(self, index):
        """A journey from the list: its screen slides in."""
        self.picking = False
        self.j = index
        type(self)._journeys[self.module.name] = self.journey.id
        self.grid.slide(1)
        self._load_journey()
        self._build("fight", pop=False)

    def open_journeys(self):
        """The journey list again (BACK, or A on the header), the one open
        under the cursor."""
        if len(self.journeys) < 2:
            return False
        self.picking = True
        self.drawer = False
        self.armed = False
        self.walk = None
        self.charge_ms = None
        self._pick_art = {}
        self.grid.slide(-1)
        self._build(f"pick:{self.journey.id}", pop=False)
        return True

    def toggle_view(self):
        """VIEW: the trail or the board (remembered for the module)."""
        self.board = not self.board
        (type(self)._boards.add if self.board else type(self)._boards.discard)(self.module.name)
        self.flip_ms = self.grid._ms()
        self._refresh_card("view")
        self._version += 1

    def select(self, index):
        """Choose stop *index* (not one not reached yet): the leader walks there."""
        if not self.nodes or self.next_and_reset():
            return False
        index = max(0, min(len(self.nodes) - 1, index))
        if self.nodes[index]["state"] == "locked":
            runtime_globals.game_sound.play("cancel")
            self.note("Not reached yet")
            return False
        if index == self.sel:
            return True
        runtime_globals.game_sound.play("menu")
        self.walk = (self._node_x(self.sel), self._node_x(index), self.grid._ms())
        self.sel = index
        type(self)._picked[self.journey.key] = index
        self._cache.pop(("tag",), None)
        self._refresh_row()
        self._version += 1
        return True

    def step(self, direction):
        """The next stop that way that is reached (left/right on the trail)."""
        i = self.sel + direction
        while 0 <= i < len(self.nodes) and self.nodes[i]["state"] == "locked":
            i += direction
        if not 0 <= i < len(self.nodes):
            runtime_globals.game_sound.play("cancel")
            if direction > 0:
                self.note("Not reached yet")
            return False
        return self.select(i)

    def fight(self):
        """FIGHT (or A on the trail): the battle at the chosen area, its fee
        paid; a Random journey a round anywhere."""
        if self._fight_refusal():
            runtime_globals.game_sound.play("cancel")
            return
        journey = self.journey
        if journey.style == "Random":
            start_journey(self.module, journey, self._battle_view)
            return
        area, round_num = self._fight_spot()
        if not pay_entry_or_refuse(self.module, area, round_num, journey):
            return
        game_globals.last_adventure_module = self.module.name
        game_globals.save()
        self._battle_view("adventure_battle", module=self.module, area=area, round_num=round_num,
                          journey=journey.id)

    def _battle_view(self, name, **kwargs):
        """Into the battle: the items were chosen here, in the drawer."""
        if name == "adventure_battle":
            kwargs["items_chosen"] = True
        self.change_view(name, **kwargs)

    def reset(self):
        """RESET: a second press starts the journey over."""
        if not self.armed:
            self.armed = True
            runtime_globals.game_sound.play("menu")
            self._refresh_card("reset")
            return
        self.armed = False
        journey = self.journey
        first = journey.area_at(journey.first_area())
        first_round = first.rounds[0].round if first and first.rounds else 1
        old_x = self._node_x(self.sel)
        journey_progress.set_position(journey, first.area if first else 1, first_round)
        game_globals.save()
        runtime_globals.game_sound.play("menu")
        self._load_journey()
        self.walk = (old_x, self._node_x(self.sel), self.grid._ms())
        self._cache = {k: v for k, v in self._cache.items() if not (isinstance(k, tuple) and k[0] == "road")}
        self._refresh_row()
        self.note("Back to the first area")

    def open_items(self):
        if not self._item_rows():
            runtime_globals.game_sound.play("cancel")
            self.note("No battle items left")
            return
        self.drawer = True
        self._drawer_ms = self.grid._ms()
        using = battle_items.active_item(self.module)
        self._build(f"item:{using.id}" if using is not None else None)

    def close_items(self):
        self.drawer = False
        self._build("items", pop=False)

    def use_item(self, item):
        """An item from the drawer: one at a time (battle_items.refusal)."""
        refused = battle_items.refusal(item)
        if refused:
            runtime_globals.game_sound.play("cancel")
            self.note(refused)
            return
        fighters = self._fighters()[:constants.FIELD_LIMIT]
        notes = battle_items.use_battle_item(item, fighters)
        if notes is None:
            runtime_globals.game_sound.play("cancel")
            return
        runtime_globals.game_sound.play("happy2")
        party = game_globals.pet_list
        from utils.inventory_utils import item_fits_pet
        for i, pet in enumerate(party):
            if any(pet is f for f in fighters) and item_fits_pet(item, pet):
                self.strip.selector.react(i, "happy", delay=i * 3)
        self.note(f"{item.name} used!")
        for line in notes or []:
            runtime_globals.game_message.add_slide(line, (255, 255, 0), 56 * runtime_globals.UI_SCALE,
                                                   runtime_globals.FONT_SIZE_SMALL)
        self.close_items()

    def note(self, text):
        """A line in the description bar for a moment (the focused tile's)."""
        card = self.grid.current()
        if card is None:
            return
        if self._note is None:
            self._note = (card, card.description, self.grid._ms() + NOTE_MS)
        else:
            self._note = (self._note[0], self._note[1], self.grid._ms() + NOTE_MS)
        card.description = text

    # ------------------------------------------------------------ input
    def _local(self, pos):
        return self.grid._local(pos)

    def _pane_hit(self, pos):
        lx, ly = self._local(pos)
        return pygame.Rect(PANE).collidepoint(lx, ly), lx, ly

    def _stop_at(self, lx, ly):
        """The stop (trail) or plate (board) at a point of the grid, or None."""
        if self.board:
            first_row = self._first_row()
            inner = pygame.Rect(PANE)
            col = int(lx - inner.x - 6) // (BOARD_W + 1)
            row = int(ly - inner.y - 5) // (BOARD_H + 2)
            index = (first_row + row) * BOARD_COLS + col
            return index if 0 <= col < BOARD_COLS and 0 <= row < 3 and index < len(self.nodes) else None
        best = min(range(len(self.nodes)), key=lambda i: abs(self._screen_x(i) - lx), default=None)
        if best is not None and abs(self._screen_x(best) - lx) <= 20:
            return best
        return None

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if self.grid._launch >= 0:
            return False
        if event_type in ("L", "R") and not self.drawer:
            if len(self.journeys) > 1 and not self.grid.focused:
                return self._turn(-1 if event_type == "L" else 1)
            return False
        pos = (data or {}).get("pos") if isinstance(data, dict) else None
        if self.drawer:
            if event_type == "LCLICK" and pos is not None:
                lx, ly = self._local(pos)
                if self.grid.rect.collidepoint(pos) and not pygame.Rect(DRAWER).collidepoint(lx, ly):
                    runtime_globals.game_sound.play("cancel")
                    self.close_items()
                    return True
            return False
        if self.picking:
            return False
        # The trail and the board: a tap chooses a stop, a sideways swipe
        # walks the road (the trail), left/right and up/down move on them
        if not self.next_and_reset():
            if event_type == "LCLICK" and pos is not None and self.grid.rect.collidepoint(pos):
                hit, lx, ly = self._pane_hit(pos)
                if hit:
                    index = self._stop_at(lx, ly)
                    if index is not None:
                        self.select(index)
                    return True
            if event_type == "DRAG_START" and pos is not None and self.grid.rect.collidepoint(pos):
                hit, lx, _ly = self._pane_hit(pos)
                if hit and not self.board:
                    self._drag = lx
                    return True
            if self._drag is not None and event_type in ("DRAG_MOTION", "DRAG_END"):
                if event_type == "DRAG_END":
                    dx = (self._local(pos)[0] if pos is not None else self._drag) - self._drag
                    self._drag = None
                    steps = int(round(-dx / 40))
                    if steps:
                        self.step(1 if steps > 0 else -1)
                        for _ in range(abs(steps) - 1):
                            self.step(1 if steps > 0 else -1)
                return True
            card = self.grid.current()
            if (card is not None and card.key == "trail" and self.grid.focused
                    and self.grid.focus_visible()):
                if event_type in ("LEFT", "RIGHT"):
                    self.step(-1 if event_type == "LEFT" else 1)
                    return True
                if self.board and event_type in ("UP", "DOWN"):
                    target = self.sel + (BOARD_COLS if event_type == "DOWN" else -BOARD_COLS)
                    if 0 <= target < len(self.nodes) and self.nodes[target]["state"] != "locked":
                        self.select(target)
                        return True
        return False

    def handle_drag(self, event):
        return self.handle_event(event)

    def on_back(self):
        """B and BACK: the drawer closes; a journey's screen goes back to the
        journey list; else back to the ADVENTURE tab."""
        if self.drawer:
            self.close_items()
            return True
        if not self.picking and len(self.journeys) > 1:
            runtime_globals.game_sound.play("cancel")
            return self.open_journeys()
        self.change_view("main_menu", tab="adventure")
        return True

    # ------------------------------------------------------------ loop
    def update(self):
        if self._pending is not None:
            card, self._pending = self._pending, None
            self._act(card)
        self.strip.update()
        ms = self.grid._ms()
        if self._note is not None and ms >= self._note[2]:
            card, text, _until = self._note
            card.description = text
            self._note = None
        goal = self._scroll_goal()
        if abs(goal - self.scroll) < 0.5:
            self.scroll = goal
        else:
            self.scroll += (goal - self.scroll) * min(1.0, 0.25 * 30 / max(1, constants.FRAME_RATE))
        card = self.grid.current()
        if self.grid._launch >= 0 and card is not None and card.key in ("fight", "trail") and self.charge_ms is None:
            self.charge_ms = ms
        elif self.grid._launch < 0 and self.charge_ms is not None and ms - self.charge_ms > CHARGE_MS:
            self.charge_ms = None

    def draw(self, surface):
        pass

    def cleanup(self):
        for component in (self.grid, self.strip.selector):
            if component is not None:
                self.ui_manager.remove_component(component)

    # tests
    def card_rect(self, key):
        """Tile *key* on screen ("fight", "trail", "view", "journey",
        "items", "reset", "item:<id>", "pick:<journey id>"), or None."""
        index = next((i for i, c in enumerate(self.grid.cards) if c.key == key), None)
        return None if index is None else self.grid.card_rect(index)

    def stop_rect(self, index):
        """Stop *index* of the trail (or plate of the board) on screen, or None."""
        scale = self.ui_manager.ui_scale
        if self.board:
            first_row = self._first_row()
            row = index // BOARD_COLS - first_row
            if not 0 <= row < 3:
                return None
            x = GRID[0] + PANE[0] + 6 + (index % BOARD_COLS) * (BOARD_W + 1)
            y = GRID[1] + PANE[1] + 5 + row * (BOARD_H + 2)
            local = pygame.Rect(x, y, BOARD_W, BOARD_H)
        else:
            x = self._screen_x(index)
            if not PANE[0] <= x < PANE[0] + PANE[2]:
                return None
            local = pygame.Rect(GRID[0] + x - 6, GRID[1] + PANE[1] + 50, 12, 20)
        origin = (self.grid.rect.x - GRID[0] * scale, self.grid.rect.y - GRID[1] * scale)
        return pygame.Rect(origin[0] + local.x * scale, origin[1] + local.y * scale, local.w * scale,
                           local.h * scale)

    # ------------------------------------------------------------ geometry
    def _inner(self):
        return pygame.Rect(PANE).inflate(-6, -6)

    def _node_x(self, index):
        """Stop *index*'s place along the road (1x)."""
        x = ROAD_START
        for i, node in enumerate(self.nodes[:index + 1]):
            if i:
                x += STEP_ROUND if node["round"] is not None else STEP_AREA
                if node["first"]:
                    x += SIGN_GAP
        return x

    def _scroll_goal(self):
        if not self.nodes:
            return 0.0
        return float(max(0, self._node_x(self.sel) - int(self._inner().w * 0.4)))

    def _screen_x(self, index):
        """Stop *index*'s x in the grid (1x)."""
        return self._inner().x + self._node_x(index) - int(self.scroll)

    def _road_y(self, world_x):
        inner = self._inner()
        return inner.y + int(inner.h * 0.84 + 2 * math.sin(world_x / 37))

    def _first_row(self):
        return max(0, self.sel // BOARD_COLS - 1)

    # ------------------------------------------------------------ drawing
    def _decor_key(self, ms):
        moving = ((self.walk and ms - self.walk[2] < WALK_MS + 400) or self.charge_ms is not None
                  or (self.flip_ms is not None and ms - self.flip_ms < FLIP_MS)
                  or abs(self._scroll_goal() - self.scroll) >= 0.5)
        if self.picking:
            return ("picking", self._version)
        return (ms // (33 if moving else 50), self._version, self.board, self.drawer)

    def _statics(self):
        """The pictures drawn every frame, made once: the pane's plate, the
        sky with its sun, two hill strips that repeat."""
        palette = self.palette
        inner = self._inner()
        w, h = inner.size
        self._plate = pixel_art.bevel_shape(PANE[2], PANE[3], _plate_colors(palette), left="point", right="point",
                                            cut=5)
        self._plate_lit = pixel_art.bevel_shape(PANE[2], PANE[3], _plate_colors(palette, True), left="point",
                                                right="point", cut=5)
        self._head_plate = pixel_art.bevel_shape(HEAD[2], HEAD[3], _plate_colors(palette), left="point",
                                                 right="point", cut=4)
        sky = pygame.Surface((w, h))
        band = h * 0.5 / len(AdventureHeader.SKY)
        for i, color in enumerate(AdventureHeader.SKY):
            sky.fill(color, (0, int(i * band), w, h))
        sun = (w - 50, int(h * 0.42))
        pygame.draw.circle(sky, (255, 190, 90), sun, 9)
        pygame.draw.circle(sky, (255, 226, 150), sun, 6)
        self._sky = sky
        repeat = AdventureHeader.REPEAT
        self._hills = []
        # (colour, base, amplitude, two periods dividing REPEAT, px/s, how
        # much of the road's scroll moves it)
        for color, base, amp, p1, p2, speed, follow in (((96, 36, 52), 0.44, 6, 92, 69, 3.0, 0.15),
                                                        ((64, 26, 42), 0.58, 5, 69, 92, 6.0, 0.4)):
            strip = pygame.Surface((repeat + w, h))
            strip.fill(KEY)
            for x in range(strip.get_width()):
                y = int(h * base + amp * math.sin(2 * math.pi * x / p1) + amp * 0.5 * math.sin(2 * math.pi * x / p2))
                strip.fill(color, (x, y, 1, h - y))
            strip.set_colorkey(KEY, pygame.RLEACCEL)
            self._hills.append((strip, speed, follow))
        self._land = pygame.Surface((w, h))

    def _decor(self, canvas, x, ms):
        if self.picking:
            return
        if not self.drawer and len(self.journeys) <= 1 and self.journey is not None:
            canvas.blit(self._head_plate, (x + HEAD[0], HEAD[1]))
            text, _big = _fit_text(self.journey.name.upper(), HEAD[2] - 16, big=True)
            _title(canvas, text, (x + HEAD[0] + 8, HEAD[1] + 4), self.palette["text"])
        if self.drawer:
            self._draw_drawer(canvas, x, ms)
            return
        pane = pygame.Rect(PANE).move(x, 0)
        dy = 0
        if self.flip_ms is not None:
            t = (ms - self.flip_ms) / FLIP_MS
            if t < 1:
                dy = int(round(PANE[3] * (1 - (1 - (1 - t) ** 3))))
            else:
                self.flip_ms = None
        canvas.set_clip(pane.inflate(0, 2))
        moved = pane.move(0, dy)
        lit = self._key() == "trail" and self.grid._lit()
        canvas.blit(self._plate_lit if lit else self._plate, moved)
        if self.nodes:
            if self.board:
                self._draw_board(canvas, moved, ms)
            else:
                self._draw_trail(canvas, moved, ms)
        canvas.set_clip(None)

    # the trail
    def _road(self):
        """The road along every stop (made once a journey): reached, then not."""
        key = ("road",)
        if key not in self._cache:
            inner = self._inner()
            last = self._node_x(len(self.nodes) - 1)
            reached_index = max((i for i, n in enumerate(self.nodes) if n["state"] != "locked"), default=0)
            reached = self._node_x(reached_index)
            road = pygame.Surface((last + 40, inner.h))
            road.fill(KEY)
            for wx in range(ROAD_START - 12, last + 30):
                y = self._road_y(wx) - inner.y
                road.fill((150, 84, 70) if wx <= reached else (84, 44, 52), (wx, y - 1, 1, 3))
                road.fill((60, 26, 36), (wx, y + 2, 1, 1))
            road.set_colorkey(KEY, pygame.RLEACCEL)
            self._cache[key] = road
        return self._cache[key]

    def _label(self, text, color):
        key = ("label", text, tuple(color))
        if key not in self._cache:
            self._cache[key] = _text(text, color)
        return self._cache[key]

    def _draw_trail(self, canvas, pane, ms):
        inner = pane.inflate(-6, -6)
        land = self._land
        land.blit(self._sky, (0, 0))
        w, h = land.get_size()
        scroll = int(self.scroll)
        for strip, speed, follow in self._hills:
            land.blit(strip, (0, 0), (int(ms * speed / 1000 + scroll * follow) % AdventureHeader.REPEAT, 0, w, h))
        land.fill((40, 18, 30), (0, int(h * 0.70), w, h))
        land.blit(self._road(), (-scroll, 0))
        canvas.blit(land, inner)
        clip = canvas.get_clip()
        canvas.set_clip(inner.clip(clip) if clip else inner)
        dx = inner.x - self._inner().x                    # the pane's own slide and flip
        dy = inner.y - self._inner().y
        for i, node in enumerate(self.nodes):
            x = self._screen_x(i) + dx
            if x < inner.x - 30 or x > inner.right + 30:
                continue
            y = self._road_y(self._node_x(i)) + dy
            chosen = i == self.sel
            if node["first"] and i:                              # an area's sign before its rounds
                sx = x - 24
                canvas.fill((120, 70, 60), (sx, y - 12, 1, 12))
                canvas.fill((200, 150, 110), (sx - 4, y - 14, 9, 5))
            if node["state"] == "done":                         # a flag
                canvas.fill((210, 210, 220), (x, y - 12, 1, 12))
                wave = round(math.sin(ms / 1000 * 5 + i))
                for cx in range(5):
                    canvas.fill(GOLD, (x + 1 + cx, y - 12 + (wave if cx > 2 else 0), 1, 4 - cx // 3))
                canvas.fill((40, 18, 30), (x - 3, y + 1, 7, 2))
            elif node["state"] == "current":                    # a ring, breathing slowly
                grow = (ms // 500) % 2
                pygame.draw.circle(canvas, GOLD, (x, y), 4 + grow, 1)
                canvas.fill(GOLD, (x - 1, y - 1, 3, 3))
            else:
                pygame.draw.circle(canvas, (70, 34, 44), (x, y), 3)
                canvas.fill((110, 60, 70), (x - 1, y - 1, 2, 2))
            if node["state"] != "locked" or chosen:
                label = self._label(node["label"], self.palette["highlight"] if chosen else (190, 150, 150))
                canvas.blit(label, (x - label.get_width() // 2, inner.bottom - label.get_height()))
        node = self.node()
        x = self._screen_x(self.sel) + dx
        y = self._road_y(self._node_x(self.sel)) + dy
        walking = self.walk is not None and ms - self.walk[2] < WALK_MS
        enemy = self._enemy(node)
        if enemy is not None and not walking:                   # the boss waiting
            since = ms - (self.walk[2] + WALK_MS if self.walk else -1000)
            art = enemy[1] if node["state"] == "done" else enemy[2]
            bx = x + 30 + int(30 * (1 - min(1.0, since / 300)) ** 3)
            bob = (ms // 500) % 2 if node["state"] != "done" and self.charge_ms is None else 0
            canvas.blit(art, (bx, y - art.get_height() + 1 - bob))
            if node["state"] == "done":
                clear = self._label("CLEAR", GOLD)
                canvas.blit(clear, (bx + art.get_width() // 2 - clear.get_width() // 2, y - art.get_height() - 10))
        self._draw_leader(canvas, inner, x, y, ms, walking, dx, dy)
        self._draw_tag(canvas, inner, x)
        scroll_marks = (self.scroll > 0, self._node_x(len(self.nodes) - 1) - self.scroll > inner.w)
        ink = self.palette["line"]
        for shown, cx, step in ((scroll_marks[0], inner.x + 2, -1), (scroll_marks[1], inner.right - 6, 1)):
            if shown:
                cy = inner.y + inner.h // 2 + 6
                points = [(cx + 3, cy - 3), (cx, cy), (cx + 3, cy + 3)] if step < 0 else \
                    [(cx, cy - 3), (cx + 3, cy), (cx, cy + 3)]
                pygame.draw.lines(canvas, ink, False, points, 2)
        canvas.set_clip(clip)

    def _leader_art(self, frame, flip=True):
        key = ("leader", frame, flip)
        if key not in self._cache:
            pet = self._leader()
            self._cache[key] = _pet_art(pet, frame, 32, flip) if pet is not None else None
        return self._cache[key]

    def _draw_leader(self, canvas, inner, x, y, ms, walking, dx, dy):
        lx, hop = x - 16, 0
        frame = PetFrame.IDLE1 if (ms // 500) % 2 == 0 else PetFrame.IDLE2
        if walking:
            k = (ms - self.walk[2]) / WALK_MS
            eased = 1 - (1 - k) ** 3
            along = self.walk[0] + (self.walk[1] - self.walk[0]) * eased
            lx = self._inner().x + dx + int(along) - int(self.scroll) - 16
            hop = round(5 * abs(math.sin(k * math.pi * 2)))
            frame = PetFrame.TRAIN1 if int(k * 4) % 2 else PetFrame.IDLE1
        if self.charge_ms is not None:                            # FIGHT: a run at the boss
            age = ms - self.charge_ms
            frame = PetFrame.ATK1 if age > 250 else PetFrame.ANGRY
            lx += int(24 * min(1.0, max(0, age - 250) / 300))
        art = self._leader_art(frame)
        if art is not None:
            canvas.blit(art, (lx, y - art.get_height() + 1 - hop))
        if self.charge_ms is not None and 550 < ms - self.charge_ms < 750:   # one small spark, no flash
            for a in range(8):
                angle = a * math.tau / 8
                canvas.fill(GOLD, (x + 26 + int(7 * math.cos(angle)), y - 16 + int(7 * math.sin(angle)), 2, 2))

    def _area_icon(self, number):
        area = self.journey.area_at(number)
        name = getattr(area, "icon", "") if area else ""
        if not name:
            return None
        if name not in self._icons:
            try:
                art = image_load(os.path.join(self.module.folder_path, "icons", name + ".png")).convert_alpha()
                art = pixel_art.native_pixels(art)
                w, h = art.get_size()
                k = max(1, min(32 // max(1, h), 64 // max(1, w)))
                self._icons[name] = pygame.transform.scale(art, (w * k, h * k)) if k > 1 else art
            except Exception as e:
                runtime_globals.game_console.log(f"[AdventureTrailView] icon {name}: {e}")
                self._icons[name] = None
        return self._icons[name]

    def _tag(self):
        """The chosen area's tag (made when the choice changes)."""
        key = ("tag", self.sel, self.journey.key)
        if key not in self._cache:
            self._cache = {k: v for k, v in self._cache.items() if not (isinstance(k, tuple) and k[0] == "tag")}
            node = self.node()
            icon = self._area_icon(node["area"])
            word = self._label(f"AREA {node['label']}", self.palette["highlight"])
            pips_w = sum(8 if k == "feed" else (8 if k == "boss" else 7) for k in node["kinds"])
            text_w = max(word.get_width(), pips_w) + 4
            w = text_w + ((icon.get_width() + 6) if icon is not None else 0) + 8
            h = max(22, icon.get_height() + 6) if icon is not None else 22
            tag = pygame.Surface((w, h), pygame.SRCALPHA)
            tag.blit(pixel_art.bevel_shape(w, h, _plate_colors(self.palette, fill=_mix(self.palette["panel_shadow"],
                                                                                            (0, 0, 0), 0.2)),
                                           left="point", right="point", cut=3), (0, 0))
            left = 5
            if icon is not None:
                window = pygame.Rect(3, 2, icon.get_width() + 2, h - 4)
                tag.fill(PAPER, window)
                tag.blit(icon, (window.x + 1, window.centery - icon.get_height() // 2))
                left = window.right + 4
            top = (h - 22) // 2
            tag.blit(word, (left, top + 2))
            self._pips(tag, left + 1, top + 14, node["kinds"], node["fought"])
            self._cache[key] = tag
        return self._cache[key]

    def _pips(self, surface, x, y, kinds, fought):
        """A pip a round: a square a battle, the boss red and larger, a rest
        stop the DMX's R; those fought filled."""
        stop = rest_art("rest_stop")
        for i, kind in enumerate(kinds):
            on = i < fought
            if kind == "feed":
                if stop is not None:
                    surface.blit(pixel_art.tint(stop, GOLD if on else self.palette["line"]), (x, y - 1))
                x += 8
                continue
            size = 5 if kind == "boss" else 4
            color = RED if kind == "boss" else GOLD
            rect = (x, y - (1 if size == 5 else 0), size, size)
            if on:
                surface.fill(color, rect)
            else:
                pygame.draw.rect(surface, _mix(color, self.palette["panel_shadow"], 0.35), rect, 1)
            x += size + 3

    def _draw_tag(self, canvas, inner, x):
        tag = self._tag()
        tx = max(inner.x + 2, min(inner.right - tag.get_width() - 2, x - tag.get_width() // 2))
        canvas.blit(tag, (tx, inner.y + 2))

    def _enemy(self, node):
        """(name, art, silhouette) of the one the leader meets at *node*'s
        boss (or round), 32 px high; None without one."""
        if node is None or node.get("enemy_round") is None:
            return None
        key = (node["area"], node["round"])
        if key not in self._enemies:
            found = None
            rnd = node["enemy_round"]
            leader = self._leader()
            seeded = random.Random(f"{self.journey.key}/{key}")
            round_pet = journey_model.pick(self.journey, rnd, leader, self.module.devices, rng=seeded) \
                if leader is not None else (rnd.pets[0] if rnd.pets else None)
            if round_pet is not None:
                art = self._enemy_art(round_pet.name)
                if art is not None:
                    shadow = pygame.mask.from_surface(art).to_surface(setcolor=(30, 12, 22, 255),
                                                                      unsetcolor=(0, 0, 0, 0))
                    found = (round_pet.name, art, shadow)
            self._enemies[key] = found
        return self._enemies[key]

    def _enemy_art(self, name):
        from utils.sprite_utils import load_pet_sprites
        module = self.module
        try:
            sprites = load_pet_sprites(name, module.folder_path, getattr(module, "name_format", "$_dmc"), size=None,
                                       scale=1, primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
                                       secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"),
                                       pixel_perfect=True)
        except Exception as e:
            runtime_globals.game_console.log(f"[AdventureTrailView] {name}'s sprite: {e}")
            return None
        frame = sprites.get(0) if sprites else None
        if frame is None:
            return None
        art = pixel_art.native_pixels(frame)
        w, h = art.get_size()
        if 32 % h == 0:
            return pygame.transform.scale(art, (w * 32 // h, 32))
        return pygame.transform.smoothscale(art.convert_alpha(), (max(1, w * 32 // h), 32))

    # the board
    def _board_plate(self, state, chosen):
        key = ("plate", state, chosen)
        if key not in self._cache:
            palette = self.palette
            if state == "locked":
                colors = _plate_colors(palette, False, line=dim(palette["line"], 0.5, palette["panel_shadow"]),
                                       fill=_mix(palette["panel_shadow"], (0, 0, 0), 0.4))
            else:
                colors = _plate_colors(palette, chosen,
                                       fill=_mix(palette["panel_shadow"], GOLD, 0.25) if state == "current" else None)
            self._cache[key] = pixel_art.bevel_shape(BOARD_W, BOARD_H, colors, left="point", right="point", cut=3)
        return self._cache[key]

    def _draw_board(self, canvas, pane, ms):
        first_row = self._first_row()
        bob = (ms // 500) % 2
        for i, node in enumerate(self.nodes):
            row = i // BOARD_COLS - first_row
            if not 0 <= row < 3:
                continue
            rect = pygame.Rect(pane.x + 6 + (i % BOARD_COLS) * (BOARD_W + 1), pane.y + 5 + row * (BOARD_H + 2),
                               BOARD_W, BOARD_H)
            chosen = i == self.sel
            if chosen and node["state"] != "locked":
                rect = rect.move(0, -1 - bob)
            canvas.blit(self._board_plate(node["state"], chosen), rect)
            if node["state"] == "locked":
                ink = dim(self.palette["line"], 0.4, self.palette["panel_shadow"])
                canvas.fill(ink, (rect.centerx - 2, rect.centery - 1, 5, 4))
                pygame.draw.rect(canvas, ink, (rect.centerx - 1, rect.centery - 4, 3, 4), 1)
                continue
            label = self._label(node["label"], self.palette["highlight"] if chosen else self.palette["text"])
            canvas.blit(label, (rect.centerx - label.get_width() // 2, rect.y + 9 - label.get_height() // 2))
            if node["state"] == "done":
                canvas.fill(GOLD, (rect.centerx - 6, rect.bottom - 7, 12, 2))
            else:
                grow = (ms // 500) % 2
                canvas.fill(GOLD, (rect.centerx - 3 - grow, rect.bottom - 7, 6 + 2 * grow, 2))
        ink = self.palette["line"]
        right = pane.right - 9
        if first_row > 0:
            pygame.draw.lines(canvas, ink, False, [(right - 3, pane.y + 9), (right, pane.y + 6), (right + 3, pane.y + 9)], 2)
        if (len(self.nodes) - 1) // BOARD_COLS > first_row + 2:
            pygame.draw.lines(canvas, ink, False, [(right - 3, pane.bottom - 9), (right, pane.bottom - 6),
                                                   (right + 3, pane.bottom - 9)], 2)

    # the drawer
    def _draw_drawer(self, canvas, x, ms):
        if len(self.journeys) > 1 or self.journey is None:
            canvas.blit(self._head_plate, (x + HEAD[0], HEAD[1]))
            if self.journey is not None:
                text, _big = _fit_text(self.journey.name.upper(), HEAD[2] - 16, big=True)
                _title(canvas, text, (x + HEAD[0] + 8, HEAD[1] + 4), self.palette["line"])
        t = min(1.0, (ms - getattr(self, "_drawer_ms", ms)) / 250)
        box = pygame.Rect(DRAWER).move(x, int(DRAWER[3] * (1 - (1 - (1 - t) ** 3))))
        key = ("drawer",)
        if key not in self._cache:
            self._cache[key] = pixel_art.bevel_shape(DRAWER[2], DRAWER[3], _plate_colors(
                self.palette, fill=_mix(self.palette["panel_shadow"], (0, 0, 0), 0.25)), left="point", right="point",
                cut=6)
        canvas.blit(self._cache[key], box)
        canvas.blit(self._label("BATTLE ITEMS", self.palette["highlight"]), (box.x + 8, box.y + 5))
        # One battle item a module: "PICK ONE", or what is applied already
        # (owner, 2026-11-17: "pick one or item already applied").
        hint = self._label("ITEM APPLIED" if battle_items.active_item(self.module) is not None else "PICK ONE",
                           self.palette["line"])
        canvas.blit(hint, (box.right - 8 - hint.get_width(), box.y + 5))
