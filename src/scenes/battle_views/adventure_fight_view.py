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

The buttons and item cells are tiles of a MinigameGrid (2026-11-24, the UI
audit: they were painted and hit-tested by hand, with a copy of the cursor's
corners): the standard cursor sliding between them, the lift, the press, the
hover and the taps are the grid's. The arrows keep the prompt's own order
(the item row scrolls past its third cell), and a choice acts at once, as
before.

From the adventure's screen (adventure_trail_view, ``items_chosen``) the
items were chosen in its drawer: no list before the first round.
"""
import math
import os

import pygame

from core import constants, runtime_globals
from models.animation import PetFrame
from scenes.battle_views.adventure_battle_view import AdventureBattleView
from scenes.battle_views.adventure_trail_view import _short_effect, block_note, rest_art
from ui.battle_kit import (GOLD, KEY, SHADOW, WHITE, mix as _mix, picture as _picture,
                           plate_colors as _plate_colors, text as _text, title as _title)
from ui import pixel_art
from ui.components.minigame_grid import Card, MinigameGrid
from ui.scene_palette import scene_palette
from utils import art_overrides, battle_items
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
LABELS = {"food": "FOOD", "next": "NEXT", "continue": "CONTINUE", "retire": "RETIRE", "fight": "FIGHT"}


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

    def key(self):
        return self.keys[self.focus] if self.keys else None


class PromptGrid(MinigameGrid):
    """The prompt's buttons on the training's grid, with three hooks of the
    prompt's own (the grid itself is unchanged for every other screen):

        before_move(dx, dy)  the arrows, in the prompt's order (True: taken)
        on_press(card)       A, a click or a tap acts at once; the tile
                             still flashes and swells (ui.press)
        on_miss(x, y)        a click or a tap beside the tiles (1x, local):
                             the item row scrolls
    """

    def __init__(self, x, y, width, height):
        super().__init__(x, y, width, height)
        self.before_move = None
        self.on_press = None
        self.on_miss = None

    def move_cursor(self, dx, dy):
        if self.before_move is not None:
            return bool(self.before_move(dx, dy))
        return super().move_cursor(dx, dy)

    def start(self):
        card = self.current()
        if card is None:
            return False
        self._launch = -1               # a press still showing gives way
        started = super().start()
        if started and card.disabled is None and self.on_press is not None:
            self.on_press(card)
        return started

    def handle_mouse_click(self, pos, button="LCLICK"):
        if button == "LCLICK" and self._cell_at(pos) is None and self.on_miss is not None \
                and self.rect.collidepoint(pos):
            self.on_miss(*self._local(pos))
            return True
        return super().handle_mouse_click(pos, button)


class AdventureFightView(AdventureBattleView):
    """AdventureBattleView with the reworked choices between rounds."""

    def __init__(self, ui_manager, change_view_callback, module, area, round_num,
                 is_special_encounter=False, encounter_name=None, journey=None, items_chosen=False):
        self.items_chosen = items_chosen
        self._prompt = None
        self._grid = None
        self._shown = None              # the keys the grid shows
        self._ms = 0
        self.palette = scene_palette(ui_manager.theme, ui_manager.get_theme_colors())
        super().__init__(ui_manager, change_view_callback, module, area, round_num,
                         is_special_encounter=is_special_encounter, encounter_name=encounter_name, journey=journey)

    # ------------------------------------------------------------ the prompts
    def _open(self, kind, keys, way_on):
        self._close()
        self._prompt = Prompt(kind, keys, way_on, self._ms)
        if self.battle_encounter is not None:
            self.battle_encounter.ui_manager.show_external_border = False
        panel = pygame.Rect(ITEMS_PANEL if kind == "items" else PANEL)
        grid = PromptGrid(*panel)
        grid.before_move = self._arrow
        grid.on_press = lambda card: self._press(card.key)
        grid.on_miss = self._miss
        grid.on_change = self._on_card
        grid.on_turn = self._scroll
        grid.decor = self._decor
        grid.decor_key = self._decor_key
        self._grid = grid
        self._shown = None
        self.ui_manager.add_component(grid)
        self.ui_manager.set_focused_component(grid)
        self._sync_grid()

    def _close(self):
        self._prompt = None
        grid, self._grid = self._grid, None
        if grid is not None:
            self.ui_manager.remove_component(grid)
            self.ui_manager.master_ui_dirty = True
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
        # The phase is over: its prompt goes (a prompt before the battle stays)
        if self._prompt is not None and self.battle_encounter is not None and \
                self.battle_encounter.phase not in ("feeding", "battle_items", "retire_check"):
            self._close()

    # ------------------------------------------------------------ actions
    def _act(self, key):
        prompt = self._prompt
        if prompt is None or key is None:
            return
        if key == "food":
            self.battle_encounter.feed_team()
            for i, _pet in enumerate(self._pets()):
                prompt.drops.append((i, self._ms + i * 80))
                prompt.reacts[i] = ("eat", self._ms + DROP_MS + i * 80)
            prompt.note = ("Hunger +1", self._ms + 2000)
            self._refresh_grid()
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
            self._refresh_grid()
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
        self._shown = None
        self._sync_grid()

    # ------------------------------------------------------------ the grid
    def _rects(self):
        """(key, rect 1x on the UI's square) of the prompt's buttons on show."""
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

    def _sync_grid(self):
        """The grid shows the prompt's buttons on show, the cursor on its
        focus: new tiles when the shown ones changed, else the cursor moved."""
        prompt, grid = self._prompt, self._grid
        if prompt is None or grid is None:
            return
        self._keep_in_view()
        rects = self._rects()
        keys = [key for key, _rect in rects]
        focus = keys.index(prompt.key()) if prompt.key() in keys else len(keys) - 1
        if keys != self._shown:
            top = grid.base_rect.y if grid.base_rect else grid.rect.y
            first = self._shown is None
            self._shown = keys
            grid.set_layout([rect.move(0, -top) for _key, rect in rects])
            grid.set_cards([self._card(key, rect.size) for key, rect in rects], focus)
            if not first:
                grid.skip_pop()             # the row scrolled, or a cell went
        elif grid.index() != focus:
            grid.go_to(focus)

    def _refresh_grid(self):
        """The cells' faces again (a count, the item in use), in place."""
        grid = self._grid
        if grid is None:
            return
        for key, rect in self._rects():
            grid.replace_card(self._card(key, rect.size))

    def _on_card(self, card):
        """The cursor moved by itself (hover, a tap): the prompt follows."""
        prompt = self._prompt
        if prompt is not None and card.key in prompt.keys:
            prompt.focus = prompt.keys.index(card.key)

    def _arrow(self, dx, dy):
        """The arrows go along the prompt's buttons in order, the item row
        scrolling to keep the focused cell on show."""
        prompt = self._prompt
        if prompt is None:
            return False
        target = prompt.focus + (dx or dy)
        if 0 <= target < len(prompt.keys):
            prompt.focus = target
            self._sync_grid()
            runtime_globals.game_sound.play("menu")
        return True

    def _scroll(self, step):
        """A sideways swipe on the item row: the cells shown move along."""
        prompt = self._prompt
        if prompt is None or prompt.kind != "items":
            return False
        items = [k for k in prompt.keys if k != "fight"]
        offset = max(0, min(len(items) - ITEM_CELLS, prompt.offset + step))
        if offset == prompt.offset or offset < 0:
            return False
        prompt.offset = offset
        shown = items[offset:offset + ITEM_CELLS]
        if prompt.key() != "fight" and prompt.key() not in shown:
            prompt.focus = prompt.keys.index(shown[0] if step < 0 else shown[-1])
        self._shown = None
        self._sync_grid()
        runtime_globals.game_sound.play("menu")
        return True

    def _miss(self, x, y):
        """A click or a tap past the cells shown scrolls the row."""
        prompt = self._prompt
        if prompt is None or prompt.kind != "items" or y < ITEM_FIGHT[1] - ITEMS_PANEL[1]:
            return
        if x < 8:
            self._scroll(-1)
        elif ITEM_CELLS * (ITEM_CELL[0] + 4) + 8 <= x < ITEM_FIGHT[0]:
            self._scroll(1)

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

    def _card(self, key, size):
        """A button or an item cell as the grid's tile: its own plate (gold
        for the way on), its face the label or the item."""
        main = key in ("next", "continue", "fight")
        if key.startswith("item:"):
            using = battle_items.active_item(self.module)
            item, quantity = self._row(key)
            mine = item is not None and using is not None and using.id == item.id
            off = item is not None and using is not None and not mine
            fill = _mix(self.palette["panel_shadow"], GOLD, 0.2) if mine else (
                _mix(self.palette["panel_shadow"], (0, 0, 0), 0.4) if off else None)
            face = _picture(size, lambda s: self._item_face(s, item, quantity, mine, off))

            def plate(w, h, lit, pressed):
                return self._plate(w, h, lit, False, line=GOLD if mine else None, fill=fill, cut=4)
            return Card(key, item.name if item is not None else "", face, face, plate=plate, art_box=True)

        def plate(w, h, lit, pressed):
            return self._plate(w, h, lit, main, pressed)
        still = _picture(size, lambda s: self._button_face(s, key, False, -1))
        lit = _picture(size, lambda s: self._button_face(s, key, True, -1))
        frames = [_picture(size, lambda s, i=i: self._button_face(s, key, True, i)) for i in range(3)] \
            if main else []
        return Card(key, LABELS[key], still, lit, plate=plate, art_box=True, frames=frames, frame_ms=250)

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        if self._prompt is None:
            return super().handle_event(event)
        if not isinstance(event, tuple) or len(event) != 2:
            return
        event_type, _data = event
        prompt = self._prompt
        grid = self._grid
        if event_type in ("LEFT", "RIGHT", "UP", "DOWN"):
            # Normally the grid's (the focused component); here when the
            # focus was elsewhere
            step = -1 if event_type in ("LEFT", "UP") else 1
            self._arrow(step, 0)
            return
        if event_type in ("A", "ENTER"):
            if grid is not None:
                grid.start()
            else:
                self._press(prompt.key())
            return
        if event_type == "B":
            # B moves the cursor to the way on (or out): it never acts at once
            if prompt.key() != prompt.way_on and prompt.kind != "continue":
                prompt.focus = prompt.keys.index(prompt.way_on)
            elif prompt.kind == "continue" and prompt.key() != "retire":
                prompt.focus = prompt.keys.index("retire")
            runtime_globals.game_sound.play("cancel")
            self._sync_grid()
            return

    def _press(self, key):
        if key is None:
            return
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
        # The buttons (the battle's scene draws no UI of its own)
        if self._grid is not None and self._ms - self._prompt.start >= 350:
            self._grid.draw(surface)

    # ------------------------------------------------------------ drawing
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

    def _protein(self, pet=None):
        """The Food: the button's icon (assets/items/protein.png) and the
        frames *pet* eats it in, its own (utils.art_overrides: its module's
        override, else the game's in its sprite format; the game's Color
        without a pet), 32 px, one pixel grid for the four; an empty frame
        None."""
        if "protein" not in _cache:
            try:
                art = image_load(os.path.join("assets", "items", "protein.png")).convert_alpha()
                small = pixel_art.native_pixels(art, tolerance=0.01)
                box = small.get_bounding_rect()
                small = small.subsurface(box).copy() if box.w else small
                _cache["protein"] = pygame.transform.scale(small, (small.get_width() * 3, small.get_height() * 3))
            except Exception:
                _cache["protein"] = None
        base = art_overrides.pet_set("food", pet) if pet is not None else art_overrides.set_for("food")
        key = ("food_eat", base)
        if key not in _cache:
            eat = []
            try:
                frames = art_overrides.load_frames(base)
                first = next((f for f in frames if f is not None), None)
                plan = pixel_art.icon_plan(first, 32) if first is not None else None
                if plan:
                    block = max(1, first.get_width() // plan[0].get_width())
                    eat = [None if f is None else pixel_art.draw_icon(
                        pygame.transform.scale(f, (f.get_width() // block, f.get_height() // block)), plan)
                        for f in frames]
            except Exception:
                eat = []
            _cache[key] = eat
        return _cache["protein"], _cache[key]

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
        """The band, the party and what arrives on them, the panel under the
        buttons (the buttons are the grid's)."""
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
        protein = self._protein()[0]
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
                    eating = self._protein(pet)[1]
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
            bite = eating[eat_frame] if eat_frame is not None else None
            if bite is not None:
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
        if age < 350:
            # the panel arrives with its buttons (the grid, drawn after)
            panel = pygame.Rect(ITEMS_PANEL if prompt.kind == "items" else PANEL)
            s.fill(_mix(palette["panel_shadow"], (0, 0, 0), 0.35), panel)
            s.fill(palette["line"], (0, panel.y, 240, 1))

    def _decor_key(self, ms):
        prompt = self._prompt
        if prompt is None:
            return None
        return (self._description(), prompt.offset, len(prompt.keys))

    def _decor(self, canvas, x, ms):
        """Under the grid's tiles: the panel, the item row's arrows, the line
        that describes the focused button (1x, the grid's own coordinates)."""
        prompt = self._prompt
        if prompt is None:
            return
        palette = self.palette
        top = ITEMS_PANEL[1] if prompt.kind == "items" else PANEL[1]
        canvas.fill(_mix(palette["panel_shadow"], (0, 0, 0), 0.35))
        canvas.fill(palette["line"], (0, 0, 240, 1))
        if prompt.kind == "items":
            items = [k for k in prompt.keys if k != "fight"]
            ink = palette["line"]
            if prompt.offset > 0:
                pygame.draw.lines(canvas, ink, False, [(5, 163 - top), (2, 167 - top), (5, 171 - top)], 2)
            if prompt.offset + ITEM_CELLS < len(items):
                ax = 8 + ITEM_CELLS * (ITEM_CELL[0] + 4) - 2
                pygame.draw.lines(canvas, ink, False, [(ax, 163 - top), (ax + 3, 167 - top), (ax, 171 - top)], 2)
        line = _text(self._description(), palette["text"])
        canvas.blit(line, (8, (224 if prompt.kind != "items" else 196) - top))

    def _button_face(self, s, key, lit, arrow):
        """A button's label (and FOOD's protein) on its tile; the way on's
        arrows chase while it is lit (*arrow*: the white one, or -1)."""
        palette = self.palette
        w, h = s.get_size()
        r = pygame.Rect(0, 0, w, h)
        main = key in ("next", "continue", "fight")
        label = LABELS[key]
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
                on = lit and arrow == i
                ax = r.right - 18 + i * 6
                pygame.draw.lines(s, WHITE if on else (GOLD if lit else palette["line"]), False,
                                  [(ax, r.centery - 4), (ax + 3, r.centery), (ax, r.centery + 4)], 2)

    def _item_face(self, s, item, quantity, mine, off):
        """An item cell's face: its picture, and x<count> (ON while in use)."""
        if item is None:
            return
        palette = self.palette
        w, h = s.get_size()
        art = self._item_art(item)
        if art is not None:
            if off:
                art = pixel_art.tint(art, (110, 110, 110))
            s.blit(art, (w // 2 - art.get_width() // 2, 15 - art.get_height() // 2))
        tail = _text("ON" if mine else f"x{quantity}", GOLD if not off else palette["line"])
        s.blit(tail, (w - 3 - tail.get_width(), h - tail.get_height()))
