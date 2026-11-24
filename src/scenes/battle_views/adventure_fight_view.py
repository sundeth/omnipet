"""
Adventure fight (UI rework 3.0, 2026-11-17) - the adventure's battle in the
reworked Battle scene: AdventureBattleView (adventure_battle_view.py, its
base: the battle itself) with its choices between rounds redrawn, as the owner
approved them from mockups on 2026-11-17
(utilities/claude/ui_rework/adventure_mockups.py, screens 7-9):

    REST AREA   a feeding stop (DMX): FOOD feeds the party (each fills its
                hunger, the food dropping on them, its eating frames), NEXT
                goes on; the band carries the DMX rest area's mountains
    CONTINUE?   a Digimon can no longer fight: the rest go on (CONTINUE), or
                RETIRE keeps what was won
    ITEMS       the module's battle items before a round ("round" timing,
                the iC's coliseum: one weapon a round) or, for a battle not
                started from the adventure's screen (an event's), before the
                battle; FIGHT goes on. One item a module at a time
                (battle_items.refusal)

Each is a word on a band over the battle's background, the party at the
field's size (48, 32 for five or six) and two big buttons, the way on gold.
B moves the cursor to the way on (or to RETIRE) and never acts at once
(owner, 2026-11-17). Every control is a tap in touch mode, hovers in mouse
mode. Drawn at 1x on the UI's 240 square and scaled whole.

From the adventure's screen (adventure_trail_view, ``items_chosen``) the
items were chosen in its drawer: no list before the first round.
"""
import math
import os

import pygame

from core import constants, game_globals, runtime_globals
from models.animation import PetFrame
from scenes.battle_views.adventure_battle_view import AdventureBattleView
from scenes.battle_views.adventure_trail_view import _short_effect, block_note, rest_art
from scenes.battle_views.battle_tabs_view import GOLD, KEY, SHADOW, WHITE, _mix, _plate_colors, _text, _title
from ui import pixel_art
from ui.scene_palette import dim, scene_palette
from utils import battle_items
from utils.asset_utils import image_load
from utils.pet_utils import get_battle_continue_targets, get_battle_targets, stat_hearts

#: The prompts' parts (1x, the UI's 240 square)
BAND = (0, 18, 240, 26)
PETS_Y = 62
PANEL = (0, 178, 240, 62)
BUTTONS = ((8, 186, 92, 32), (104, 186, 128, 32))
ITEMS_PANEL = (0, 140, 240, 100)
ITEM_CELL = (42, 34)
ITEM_CELLS = 3
ITEM_FIGHT = (150, 150, 82, 34)
RED = (255, 96, 84)
#: The protein's fall, the eating frames (ms)
DROP_MS, EAT_MS = 500, 300


def _heart_sprites():
    if "hearts" not in _cache:
        hearts = {}
        for kind, path in (("full", constants.HEART_FULL_ICON_PATH), ("half", constants.HEART_HALF_ICON_PATH),
                           ("empty", constants.HEART_EMPTY_ICON_PATH)):
            try:
                # The main screen's hearts at 8 px (PetSelector's _hearts)
                hearts[kind] = pygame.transform.scale(image_load(path).convert_alpha(), (8, 8))
            except Exception:
                hearts[kind] = None
        _cache["hearts"] = hearts
    return _cache["hearts"]


_cache = {}


class Prompt:
    """One choice between rounds: its kind, its buttons, its moment."""

    def __init__(self, kind, keys, way_on, start_ms):
        self.kind = kind
        self.keys = list(keys)
        self.focus = self.keys.index(way_on) if way_on in self.keys else 0
        self.way_on = way_on
        self.start = start_ms
        self.offset = 0                 # the first item cell shown
        self.note = None                # (text, until ms)
        self.drops = []                 # (pet index, start ms): protein falling
        self.reacts = {}                # pet index -> (kind, start ms)
        self.pressed = None             # (key, ms)

    def key(self):
        return self.keys[self.focus] if self.keys else None


class AdventureFightView(AdventureBattleView):
    """AdventureBattleView with the reworked choices between rounds."""

    def __init__(self, ui_manager, change_view_callback, module, area, round_num,
                 is_special_encounter=False, encounter_name=None, journey=None, items_chosen=False):
        self.items_chosen = items_chosen
        self._prompt = None
        self._ms = 0
        self.palette = scene_palette(ui_manager.theme, ui_manager.get_theme_colors())
        super().__init__(ui_manager, change_view_callback, module, area, round_num,
                         is_special_encounter=is_special_encounter, encounter_name=encounter_name, journey=journey)

    # ------------------------------------------------------------ the prompts
    def _open(self, kind, keys, way_on):
        self._prompt = Prompt(kind, keys, way_on, self._ms)
        if self.battle_encounter is not None:
            self.battle_encounter.ui_manager.show_external_border = False

    def _close(self):
        self._prompt = None
        if self.battle_encounter is not None:
            self.battle_encounter.ui_manager.show_external_border = True

    def _pets(self):
        if self.battle_encounter is None:
            return get_battle_targets()
        return list(self.battle_encounter.battle_player.team1)

    def _item_keys(self, pets):
        return [f"item:{item.id}" for item, _q in self._item_rows(pets)] + ["fight"]

    def _open_pre_battle_items(self):
        """Before the first round: nothing when the adventure's screen had
        the items (its drawer), else the items prompt (an event's battle)."""
        if self.items_chosen or not self._item_rows(get_battle_targets()):
            self._start_battle()
            return
        self._open("items", self._item_keys(get_battle_targets()), "fight")

    def _enter_feeding(self):
        self._open("rest", ["food", "next"], "next")

    def _enter_battle_items(self):
        pets = get_battle_continue_targets()
        if not self._item_rows(pets):
            self.battle_encounter.end_battle_items_and_proceed()
            return
        self._open("items", self._item_keys(pets), "fight")

    def _enter_retire_check(self):
        self._open("continue", ["retire", "continue"], "continue")

    def _close_menu(self):
        # The old view's Menu is never opened here: closing is the prompt's
        if self._prompt is not None and (self.battle_encounter is None or
                                         self.battle_encounter.phase not in ("feeding", "battle_items",
                                                                             "retire_check")):
            self._close()

    def _sync_phase(self):
        before = self._tracked_phase
        super()._sync_phase()
        if before != self._tracked_phase and before in ("feeding", "battle_items", "retire_check"):
            if self._tracked_phase not in ("feeding", "battle_items", "retire_check"):
                self._close()

    # ------------------------------------------------------------ actions
    def _act(self, key):
        prompt = self._prompt
        if prompt is None or key is None:
            return
        prompt.pressed = (key, self._ms)
        if key == "food":
            self.battle_encounter.feed_team()
            for i, _pet in enumerate(self._pets()):
                prompt.drops.append((i, self._ms + i * 80))
                prompt.reacts[i] = ("eat", self._ms + DROP_MS + i * 80)
            prompt.note = ("Hunger +1", self._ms + 2000)
        elif key == "next":
            self._close()
            self.battle_encounter.end_feeding_and_proceed()
        elif key == "continue":
            self._close()
            self.battle_encounter.do_continue_battle()
        elif key == "retire":
            self._close()
            self.battle_encounter.do_retire()
        elif key == "fight":
            self._close()
            if self.battle_encounter is None:
                self._start_battle()
            else:
                self.battle_encounter.end_battle_items_and_proceed()
        elif key.startswith("item:"):
            self._use(key)

    def _row(self, key):
        pets = self._item_pets()
        return next(((item, q) for item, q in self._item_rows(pets) if f"item:{item.id}" == key), (None, 0))

    def _item_pets(self):
        return get_battle_targets() if self.battle_encounter is None else get_battle_continue_targets()

    def _use(self, key):
        prompt = self._prompt
        item, _quantity = self._row(key)
        if item is None:
            return
        refused = battle_items.refusal(item)
        if refused:
            runtime_globals.game_sound.play("cancel")
            prompt.note = (refused, self._ms + 2000)
            return
        pets = self._item_pets()
        notes = battle_items.use_battle_item(item, pets)
        if notes is None:
            runtime_globals.game_sound.play("cancel")
            return
        runtime_globals.game_sound.play("happy2")
        prompt.drops.append((("item", item.id), self._ms))
        for i, _pet in enumerate(self._pets()):
            prompt.reacts[i] = ("happy", self._ms + DROP_MS)
        prompt.note = (f"{item.name} used!", self._ms + 2000)
        for line in notes or []:
            runtime_globals.game_message.add_slide(line, (255, 255, 0), 56 * runtime_globals.UI_SCALE,
                                                   runtime_globals.FONT_SIZE_SMALL)
        # The cells again (one used up goes); the cursor on the way on
        prompt.keys = self._item_keys(pets)
        prompt.offset = 0
        prompt.focus = prompt.keys.index("fight")

    # ------------------------------------------------------------ geometry
    def _rects(self):
        """(key, rect 1x) of the prompt's buttons on show."""
        prompt = self._prompt
        if prompt is None:
            return []
        if prompt.kind != "items":
            return list(zip(prompt.keys, (pygame.Rect(r) for r in BUTTONS)))
        items = [k for k in prompt.keys if k != "fight"]
        out = []
        for slot, key in enumerate(items[prompt.offset:prompt.offset + ITEM_CELLS]):
            out.append((key, pygame.Rect(8 + slot * (ITEM_CELL[0] + 4), ITEM_FIGHT[1], *ITEM_CELL)))
        out.append(("fight", pygame.Rect(ITEM_FIGHT)))
        return out

    def _to_ui(self, pos):
        manager = self.ui_manager
        scale = max(1, int(manager.ui_scale))
        return ((pos[0] - manager.ui_offset_x) / scale, (pos[1] - manager.ui_offset_y) / scale)

    def _keep_in_view(self):
        """The item cells scroll to keep the focused one on show."""
        prompt = self._prompt
        if prompt.kind != "items":
            return
        key = prompt.key()
        items = [k for k in prompt.keys if k != "fight"]
        if key in items:
            i = items.index(key)
            if i < prompt.offset:
                prompt.offset = i
            elif i >= prompt.offset + ITEM_CELLS:
                prompt.offset = i - ITEM_CELLS + 1

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        if self._prompt is None:
            return super().handle_event(event)
        if not isinstance(event, tuple) or len(event) != 2:
            return
        event_type, data = event
        prompt = self._prompt
        pos = (data or {}).get("pos") if isinstance(data, dict) else None
        if event_type in ("LEFT", "RIGHT", "UP", "DOWN"):
            step = -1 if event_type in ("LEFT", "UP") else 1
            target = prompt.focus + step
            if 0 <= target < len(prompt.keys):
                prompt.focus = target
                self._keep_in_view()
                runtime_globals.game_sound.play("menu")
            return
        if event_type in ("A", "ENTER"):
            self._press(prompt.key())
            return
        if event_type == "B":
            # B moves the cursor to the way on (or out): it never acts at once
            if prompt.key() != prompt.way_on and prompt.kind != "continue":
                prompt.focus = prompt.keys.index(prompt.way_on)
            elif prompt.kind == "continue" and prompt.key() != "retire":
                prompt.focus = prompt.keys.index("retire")
            runtime_globals.game_sound.play("cancel")
            self._keep_in_view()
            return
        if pos is not None and event_type in ("LCLICK", "MOUSE_MOTION"):
            ux, uy = self._to_ui(pos)
            for key, rect in self._rects():
                if rect.collidepoint(ux, uy):
                    if event_type == "MOUSE_MOTION":
                        if prompt.key() != key:
                            prompt.focus = prompt.keys.index(key)
                    else:
                        prompt.focus = prompt.keys.index(key)
                        self._press(key)
                    return
            if event_type == "LCLICK" and prompt.kind == "items" and uy >= ITEM_FIGHT[1]:
                # Past the cells shown: the row scrolls
                items = [k for k in prompt.keys if k != "fight"]
                if ux < 8 and prompt.offset > 0:
                    prompt.offset -= 1
                elif ITEM_CELLS * (ITEM_CELL[0] + 4) + 8 <= ux < ITEM_FIGHT[0] \
                        and prompt.offset + ITEM_CELLS < len(items):
                    prompt.offset += 1

    def _press(self, key):
        if key is None:
            return
        if key.startswith("item:"):
            self._act(key)
            return
        runtime_globals.game_sound.play("menu")
        self._act(key)

    # ------------------------------------------------------------ loop
    def update(self):
        self._ms += 1000 // max(1, constants.FRAME_RATE)
        super().update()
        if self._prompt is not None and self._prompt.note and self._ms > self._prompt.note[1]:
            self._prompt.note = None

    def cleanup(self):
        self._close()
        super().cleanup()

    def draw(self, surface):
        if self._prompt is None:
            super().draw(surface)
            return
        canvas = pygame.Surface((240, 240))
        canvas.fill(KEY)
        canvas.set_colorkey(KEY)
        self._draw_prompt(canvas)
        manager = self.ui_manager
        scale = max(1, int(manager.ui_scale))
        surface.blit(pixel_art.upscale(canvas, scale), (manager.ui_offset_x, manager.ui_offset_y))

    # ------------------------------------------------------------ drawing
    def _focus_shown(self):
        return runtime_globals.INPUT_MODE != runtime_globals.TOUCH_MODE

    def _word(self):
        kind = self._prompt.kind
        if kind == "rest":
            return "REST AREA"
        if kind == "continue":
            return "CONTINUE?"
        return "BEFORE THE BATTLE" if self.battle_encounter is None else "NEXT ROUND"

    def _description(self):
        prompt = self._prompt
        if prompt.note:
            return prompt.note[0]
        key = prompt.key()
        if key == "food":
            return "Food for every Digimon"
        if key == "next":
            return "On to the next battle"
        if key == "fight":
            return "Fight the round" if self.battle_encounter is not None else "Start the battle"
        if key == "retire":
            return "Leave and keep what you won"
        if key == "continue":
            out = [p for p in self._pets() if not p.can_continue_battle()]
            left = len(self._pets()) - len(out)
            first = block_note(out[0], entering=False) if out else ""
            return f"{first}: fight on with {left}" if first else f"Fight on with {left}"
        if key and key.startswith("item:"):
            item, _q = self._row(key)
            if item is None:
                return ""
            return battle_items.refusal(item) or f"{item.name}: {_short_effect(item)}"
        return ""

    def _pet_art(self, pet, frame, size, dimmed=False):
        key = ("pet", id(pet), frame, size, dimmed)
        try:
            sprite = pet.get_sprite(frame.value)
        except Exception:
            sprite = None
        cached = _cache.get(key)
        if cached is not None and cached[0] is sprite:
            return cached[1]
        if sprite is None:
            return None
        art = pixel_art.native_pixels(sprite)
        w, h = art.get_size()
        if size % h == 0:
            art = pygame.transform.scale(art, (w * size // h, size))
        else:
            art = pygame.transform.smoothscale(art.convert_alpha(), (max(1, w * size // h), size))
        if dimmed:
            art = pixel_art.tint(art, (110, 110, 110))
        _cache[key] = (sprite, art)
        return art

    def _item_art(self, item):
        key = ("item", item.module, item.id)
        if key not in _cache:
            art = None
            name = getattr(item, "sprite_name", "") or ""
            module = runtime_globals.game_modules.get(item.module)
            if name and module is not None:
                if not name.lower().endswith(".png"):
                    name += ".png"
                try:
                    art = pixel_art.fit_icon(image_load(os.path.join(module.folder_path, "items", name))
                                             .convert_alpha(), 24)
                except Exception:
                    art = None
            _cache[key] = art
        return _cache[key]

    def _protein(self):
        if "protein" not in _cache:
            try:
                art = image_load(os.path.join("assets", "items", "protein.png")).convert_alpha()
                small = pixel_art.native_pixels(art, tolerance=0.01)
                box = small.get_bounding_rect()
                small = small.subsurface(box).copy() if box.w else small
                _cache["protein"] = pygame.transform.scale(small, (small.get_width() * 3, small.get_height() * 3))
            except Exception:
                _cache["protein"] = None
            try:
                strip = image_load(os.path.join("assets", "items", "protein_anim.png")).convert_alpha()
                small = pygame.transform.scale(strip, (strip.get_width() // 3, strip.get_height() // 3))
                size = small.get_height()
                _cache["protein_eat"] = [pygame.transform.scale(small.subsurface((i * size, 0, size, size)),
                                                                (size * 2, size * 2))
                                         for i in range(small.get_width() // size)]
            except Exception:
                _cache["protein_eat"] = []
        return _cache["protein"], _cache["protein_eat"]

    def _plate(self, w, h, lit, main, pressed=False, line=None, fill=None, cut=6):
        palette = self.palette
        key = ("plate", w, h, lit, main, pressed, line, fill, cut)
        if key not in _cache:
            if main:
                amount = 0.35 if pressed else (0.22 if lit else 0.1)
                colors = _plate_colors(palette, lit, line=line or (GOLD if lit else None),
                                       fill=fill or _mix(palette["panel_shadow"], GOLD, amount))
            else:
                colors = _plate_colors(palette, lit, line=line, fill=fill)
            _cache[key] = pixel_art.bevel_shape(w, h, colors, left="point", right="point", cut=cut)
        return _cache[key]

    def _draw_prompt(self, s):
        prompt = self._prompt
        palette = self.palette
        ms = self._ms
        age = ms - prompt.start
        # the band, sliding in
        k = 1 - (1 - min(1.0, age / 350)) ** 3
        band = pygame.Rect(BAND).move(int(-240 * (1 - k)), 0)
        s.fill(_mix(palette["panel_shadow"], (0, 0, 0), 0.2), band)
        s.fill(palette["highlight"], (band.x, band.y, band.w, 1))
        s.fill(palette["highlight"], (band.x, band.bottom - 1, band.w, 1))
        if prompt.kind == "rest":
            hills = rest_art("rest_mountains")
            if hills is not None:
                hills = pixel_art.tint(pygame.transform.scale(hills, (hills.get_width() * 2, hills.get_height() * 2)),
                                       palette["line"])
                s.blit(hills, (band.x + 2, band.bottom - hills.get_height() - 1))
                s.blit(pygame.transform.flip(hills, True, False),
                       (band.right - hills.get_width() - 2, band.bottom - hills.get_height() - 1))
        word = self._word()
        text = _text(word, GOLD, True)
        _title(s, word, (band.centerx - text.get_width() // 2, band.centery - text.get_height() // 2), GOLD)
        # the party
        pets = self._pets()
        n = max(1, len(pets))
        size = 48 if n <= 4 else 32
        step = 240 // n
        protein, eating = self._protein()
        using = battle_items.active_item(self.module)
        for i, pet in enumerate(pets):
            if age < 300 + i * 80:
                continue
            cx = step // 2 + i * step
            y = PETS_Y if prompt.kind != "items" else 54
            out = prompt.kind == "continue" and not pet.can_continue_battle()
            frame = PetFrame.LOSE if out else (PetFrame.IDLE1 if ((ms + i * 400) // 500) % 2 == 0 else PetFrame.IDLE2)
            hop = 0
            eat_frame = None
            react = prompt.reacts.get(i)
            if react is not None and not out and 0 <= ms - react[1] < 1200:
                since = ms - react[1]
                if react[0] == "eat":
                    frame = PetFrame.EAT1 if (since // EAT_MS) % 2 == 0 else PetFrame.EAT2
                    eat_frame = min(len(eating) - 1, since // EAT_MS) if eating else None
                else:
                    frame = PetFrame.HAPPY
                    hop = -round(4 * abs(math.sin(since / 1000 * math.pi * 2.5))) if since < 800 else 0
            pygame.draw.ellipse(s, SHADOW, (cx - size // 2 + 4, y + size - 2, size - 8, 6))
            art = self._pet_art(pet, frame, size, dimmed=out)
            if art is None and frame is not PetFrame.IDLE1:      # a set without that frame
                art = self._pet_art(pet, PetFrame.IDLE1, size, dimmed=out)
            if art is not None:
                s.blit(art, (cx - art.get_width() // 2, y + hop))
            if eat_frame is not None:
                bite = eating[eat_frame]
                s.blit(bite, (cx - size // 2 - bite.get_width() // 2 + 4, y + size // 2 - bite.get_height() // 2))
            under = y + size + 7
            if prompt.kind == "rest":
                hearts = stat_hearts(pet, "hunger") or []
                sprites = _heart_sprites()
                x = cx - len(hearts) * 7 // 2
                for kind in hearts:
                    art = sprites.get(kind)
                    if art is not None:
                        s.blit(art, (x, under))
                    x += 7
            elif prompt.kind == "continue":
                label = _text("OUT" if out else "READY", RED if out else GOLD)
                s.blit(label, (cx - label.get_width() // 2, under))
            elif using is not None:
                icon = self._item_art(using)
                if icon is not None:
                    s.blit(icon, (cx + size // 2 - 6, y - 6))
        # food (or an item) arriving
        for what, start in list(prompt.drops):
            since = ms - start
            if since > DROP_MS + 1200:
                prompt.drops.remove((what, start))
                continue
            if since < 0 or since > DROP_MS:
                continue
            t = 1 - (1 - since / DROP_MS) ** 3
            if isinstance(what, tuple):
                item = next((it for it, _q in self._item_rows(self._item_pets()) if it.id == what[1]), None) or using
                art = self._item_art(item) if item is not None else None
                if art is None:
                    continue
                for i in range(len(pets)):
                    cx = step // 2 + i * step
                    x0, y0 = 30, ITEM_FIGHT[1] + 10
                    s.blit(art, (int(x0 + (cx - x0) * t) - art.get_width() // 2,
                                 int(y0 + (70 - y0) * t - 30 * math.sin(t * math.pi)) - art.get_height() // 2))
            elif protein is not None:
                cx = step // 2 + what * step
                s.blit(protein, (cx - size // 2 - protein.get_width() // 2 + 4, int(10 + 60 * t)))
        # the buttons
        panel = pygame.Rect(ITEMS_PANEL if prompt.kind == "items" else PANEL)
        s.fill(_mix(palette["panel_shadow"], (0, 0, 0), 0.35), panel)
        s.fill(palette["line"], (0, panel.y, 240, 1))
        bob = (ms // 500) % 2
        focus_key = prompt.key()
        for key, rect in self._rects():
            if age < 350:
                continue
            lit = key == focus_key and self._focus_shown()
            pressed = prompt.pressed is not None and prompt.pressed[0] == key and ms - prompt.pressed[1] < 150
            r = rect.move(0, -1 - bob) if key == focus_key else rect
            if key.startswith("item:"):
                self._draw_item_cell(s, key, r, lit, using)
            else:
                self._draw_button(s, key, r, lit, pressed, ms)
            if lit:
                self._corners(s, r)
        if prompt.kind == "items":
            items = [k for k in prompt.keys if k != "fight"]
            ink = palette["line"]
            if prompt.offset > 0:
                pygame.draw.lines(s, ink, False, [(5, 163), (2, 167), (5, 171)], 2)
            if prompt.offset + ITEM_CELLS < len(items):
                x = 8 + ITEM_CELLS * (ITEM_CELL[0] + 4) - 2
                pygame.draw.lines(s, ink, False, [(x, 163), (x + 3, 167), (x, 171)], 2)
        line = _text(self._description(), palette["text"])
        s.blit(line, (8, 224 if prompt.kind != "items" else 196))

    def _draw_button(self, s, key, r, lit, pressed, ms):
        palette = self.palette
        main = key in ("next", "continue", "fight")
        s.blit(self._plate(r.w, r.h, lit, main, pressed), r)
        label = {"food": "FOOD", "next": "NEXT", "continue": "CONTINUE", "retire": "RETIRE", "fight": "FIGHT"}[key]
        ink = (GOLD if main else palette["highlight"]) if lit else palette["text"]
        if key == "food":
            protein, _eating = self._protein()
            if protein is not None:
                s.blit(protein, (r.x + 16 - protein.get_width() // 2, r.centery - protein.get_height() // 2))
            text = _text(label, ink)
            s.blit(text, (r.x + 32, r.centery - text.get_height() // 2))
            return
        text = _text(label, ink, main)
        s.blit(text, (r.centerx - (6 if main else 0) - text.get_width() // 2, r.centery - text.get_height() // 2))
        if main:
            for i in range(2):
                on = lit and (ms // 250) % 3 == i
                x = r.right - 18 + i * 6
                pygame.draw.lines(s, WHITE if on else (GOLD if lit else palette["line"]), False,
                                  [(x, r.centery - 4), (x + 3, r.centery), (x, r.centery + 4)], 2)

    def _draw_item_cell(self, s, key, r, lit, using):
        palette = self.palette
        item, quantity = self._row(key)
        if item is None:
            return
        mine = using is not None and using.id == item.id
        off = using is not None and not mine
        fill = _mix(palette["panel_shadow"], GOLD, 0.2) if mine else (
            _mix(palette["panel_shadow"], (0, 0, 0), 0.4) if off else None)
        s.blit(self._plate(r.w, r.h, lit, False, line=GOLD if mine else None, fill=fill, cut=4), r)
        art = self._item_art(item)
        if art is not None:
            if off:
                art = pixel_art.tint(art, (110, 110, 110))
            s.blit(art, (r.centerx - art.get_width() // 2, r.y + 15 - art.get_height() // 2))
        tail = _text("ON" if mine else f"x{quantity}", GOLD if not off else palette["line"])
        s.blit(tail, (r.right - 3 - tail.get_width(), r.bottom - tail.get_height()))

    def _corners(self, s, rect):
        """The reworked menus' cursor: four corners."""
        color = self.palette["highlight"]
        r = rect.inflate(2, 2)
        arm = 6
        for cx, cy, sx, sy in ((r.left, r.top, 1, 1), (r.right - 1, r.top, -1, 1),
                               (r.left, r.bottom - 1, 1, -1), (r.right - 1, r.bottom - 1, -1, -1)):
            s.fill(color, (min(cx, cx + sx * arm), cy, arm + 1, 1))
            s.fill(color, (cx, min(cy, cy + sy * arm), 1, arm + 1))
