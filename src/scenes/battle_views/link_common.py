"""
What the Battle scene's LINK and ARENA screens share (UI rework 3.0,
2026-11-17), as the owner approved them from mockups
(utilities/claude/ui_rework/battle_scene_mockups.py; the plan's "The rest of
the scene" in utilities/claude/docs/battle-scene-plan.md):

    FramedScreen   a screen on the frame: a MinigameGrid in a free layout
                   (the tiles arriving in turn, the cursor's corners
                   sliding, the focused tile lifting, a press swelling it),
                   a moving picture under the tiles (decor), a note in the
                   description bar for a moment, BACK to the tab it came
                   from
    PickStrip      the party along the bottom picking who fights: exactly
                   (or up to) N, in the order chosen, the count in the
                   strip's mode cell (PetSelector's "pick" mode); a Digimon
                   that cannot is dimmed and says why
    LinePick       the device line a link battle uses: every line in release
                   order (protocol_constants.menu_entries), those without a
                   battle locked
    line_button    the gold button a battle starts from with the device
                   line INSIDE it (owner, 2026-11-17: "make the device
                   selector the fight button, remove 'rules', instead
                   <module> DigiROM"): its row of devices on top, the word
                   and "<line> DigiROM" under it. Left/right, L/R, a swipe or
                   a tap on a device choose the line; A or a tap below it
                   starts

A real device is a device, never a toy (owner, 2026-11-17). Everything is
drawn at 1x on the UI's 240 square and scaled whole; nothing alternates
faster than 0.2 s a state.
"""
import os

import pygame

from core import game_globals, runtime_globals
from ui.battle_kit import (GOLD, SHADOW, WHITE, fonts as _fonts, mix as _mix, picture as _picture,
                           plate_colors as _plate_colors, sprite_crop as _sprite_crop, text as _text,
                           title as _title)
from ui import pixel_art
from ui.components.minigame_grid import Card, MinigameGrid
from ui.components.pet_selector import PetSelector
from ui.scene_palette import dim, scene_palette

#: The tiles' area (1x, on screen): under the title bar, over the strip
GRID = (4, 26, 232, 154)
#: The whole content when there is no strip
GRID_TALL = (4, 26, 232, 196)
#: The party strip (1x)
STRIP = (4, 182, 232, 42)
RED = (255, 96, 84)
GREEN = (120, 230, 140)
BLUE = (140, 210, 255)
INK = (24, 10, 18)
#: How long a note stays in the description bar (ms)
NOTE_MS = 2000
#: The device row inside a line button: its height, a device's step, the
#: slide from one line to the next (ms)
ROW_H, LINE_STEP, SLIDE_MS = 34, 44, 220

_art_cache = {}


# ---------------------------------------------------------------- pictures
def device_art(line, scale=2, dim_it=False):
    """The device of a line: its module's device_icon.png, at *scale*; a line
    whose module is not installed (or has none) gets a plain case with its
    screen. Cached."""
    key = (line, scale, dim_it)
    if key in _art_cache:
        return _art_cache[key]
    art = _device_icon(line)
    if art is None:
        art = pygame.Surface((16, 12), pygame.SRCALPHA)
        art.fill((24, 16, 22), (0, 0, 16, 12))
        art.fill((150, 150, 166), (1, 1, 14, 10))
        art.fill((210, 226, 200), (3, 2, 10, 6))
        for i in range(3):
            art.fill((60, 60, 70), (4 + i * 3, 9, 2, 1))
    art = pygame.transform.scale(art, (art.get_width() * scale, art.get_height() * scale))
    if dim_it:
        art = pixel_art.tint(art, (80, 80, 90))
    _art_cache[key] = art
    return art


def _device_icon(line):
    """The module's device_icon.png (the device alone, 18x18: owner,
    2026-11-24), or None. Flag.png, whose top right it was cut from before,
    is retired (2026-12-15)."""
    module = runtime_globals.game_modules.get(line)
    folder = getattr(module, "folder_path", None) or os.path.join("modules", line)
    icon = os.path.join(folder, "device_icon.png")
    if not os.path.exists(icon):
        return None
    try:
        return pygame.image.load(icon).convert_alpha()
    except Exception:
        return None


def glyph(name, color):
    """Small pictures drawn here (16x16): a lock, a magnifier, a sword, a
    shield."""
    key = ("glyph", name, tuple(color))
    if key in _art_cache:
        return _art_cache[key]
    s = pygame.Surface((16, 16), pygame.SRCALPHA)
    if name == "lock":
        s.fill(color, (4, 7, 8, 7))
        pygame.draw.rect(s, color, (5, 2, 6, 7), 2)
    elif name == "lens":
        pygame.draw.circle(s, color, (7, 7), 5, 2)
        for i in range(4):
            s.fill(color, (10 + i, 10 + i, 2, 2))
    elif name == "sword":
        for i in range(9):
            s.fill(color, (4 + i, 11 - i, 2, 2))
        s.fill(GOLD, (2, 10, 5, 2))
        s.fill(GOLD, (4, 8, 2, 6))
    elif name == "shield":
        pygame.draw.polygon(s, color, [(3, 2), (12, 2), (12, 8), (8, 14), (7, 14), (3, 8)])
        s.fill(_mix(color, (0, 0, 0), 0.4), (7, 4, 2, 8))
    _art_cache[key] = s
    return s


def swords():
    """The FIGHT button's crossed swords (the game's own Battle_Versus)."""
    if "swords" not in _art_cache:
        _art_cache["swords"] = _sprite_crop("Battle_Versus", (13, 5, 31, 30))
    return _art_cache["swords"]


def gold_plate(palette, disabled=False, armed=False):
    """The gold plate a battle starts from (FIGHT's), a function of (w, h,
    lit, pressed) for a Card; *armed* rims it red (press again)."""
    cache = {}

    def plate(w, h, lit, pressed):
        key = (w, h, lit, pressed)
        if key not in cache:
            if disabled:
                colors = _plate_colors(palette, False, line=dim(palette["line"], 0.5, palette["panel"]),
                                       fill=_mix(palette["panel_shadow"], (0, 0, 0), 0.4))
            else:
                amount = 0.35 if pressed else (0.22 if lit else 0.1)
                colors = _plate_colors(palette, lit, line=RED if armed else (GOLD if lit else None),
                                       fill=_mix(palette["panel_shadow"], GOLD, amount))
            cache[key] = pixel_art.bevel_shape(w, h, colors, left="point", right="point", cut=8)
        return cache[key]
    return plate


def plain_plate(palette, fill=None, line=None, cut=5):
    """A plate for a tile that is not a button (a panel): its own colours."""
    cache = {}

    def plate(w, h, lit, pressed):
        key = (w, h, lit, pressed)
        if key not in cache:
            cache[key] = pixel_art.bevel_shape(w, h, _plate_colors(palette, lit, line=line, fill=fill),
                                               left="point", right="point", cut=cut)
        return cache[key]
    return plate


def arrows(s, x, y, lit, palette, arrow=-1, off=False):
    """Three chevrons chasing towards the way on (*arrow*: the one lit)."""
    if off:
        return
    for i in range(3):
        on = i == arrow
        ax = x + i * 6
        pygame.draw.lines(s, WHITE if on else (GOLD if lit else palette["line"]), False,
                          [(ax, y - 4), (ax + 3, y), (ax, y + 4)], 2)


def fit(text, room, big=False):
    """*text* cut to *room* pixels (the big font when it fits)."""
    big_font, small_font = _fonts()
    if big and big_font.size(text)[0] <= room:
        return text, True
    while small_font.size(text)[0] > room and len(text) > 1:
        text = text[:-1]
    return text, False


def wrap(text, room):
    """*text* in lines of *room* pixels (the small font)."""
    font = _fonts()[1]
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if font.size(trial)[0] > room and line:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def lamp(s, center, color, on=True, palette=None):
    pygame.draw.circle(s, _mix(color, (0, 0, 0), 0.5), center, 4)
    base = palette["panel_shadow"] if palette else (40, 20, 30)
    pygame.draw.circle(s, color if on else _mix(color, base, 0.7), center, 3)


def radar(s, center, t, color, base, rings=3, reach=26, period=1.8):
    """Waves leaving a point, one ring at a time (single pixels, slow)."""
    for n in range(rings):
        age = ((t / period) + n / rings) % 1.0
        pygame.draw.circle(s, _mix(color, base, age), center, int(4 + reach * age), 1)


def pet_art(pet, frame=0, size=32, flip=False, dimmed=False):
    """*pet*'s frame at *size* px high: its pixel grid at a whole multiple
    (HD art in proportion), or None."""
    try:
        sprite = pet.get_sprite(frame)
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
    if flip:
        art = pygame.transform.flip(art, True, False)
    if dimmed:
        art = pixel_art.tint(art, (90, 90, 96))
    return art


def idle_frame(ms, offset=0):
    """The idle frame (0 or 1) at *ms*, half a second each."""
    return ((ms + offset) // 500) % 2


# ---------------------------------------------------------------- the device line
class LinePick:
    """The device line a link battle is fought under: every line, oldest
    release first; those without a battle yet are shown locked."""

    def __init__(self, start=None, capture=False):
        """*capture*: a line offered ahead of its battle that D-Com can
        record (TWIN in debug mode) counts as ready."""
        from battle.sim import protocol_constants
        debug = bool(getattr(game_globals.configuration, "debug_mode", False))
        entries = protocol_constants.menu_entries(debug)
        self.lines = [name for name, _label, _on in entries]
        self.labels = {name: label for name, label, _on in entries}
        self.open = {name for name, _label, on in entries if on and name in protocol_constants.BATTLE_FORMATS}
        if capture:
            self.open |= {name for name, _label, on in entries if on and protocol_constants.capture_constants(name)}
        self.i = self.lines.index(start) if start in self.lines else (
            self.lines.index("DMC") if "DMC" in self.lines else 0)
        self.prev = float(self.i)
        self.since = -10 ** 9

    @property
    def line(self):
        return self.lines[self.i]

    def ready(self, line=None):
        return (line or self.line) in self.open

    def move(self, step, ms):
        """One line along; whether it moved."""
        j = self.i + step
        if not 0 <= j < len(self.lines):
            return False
        self.prev, self.i, self.since = self.pos(ms), j, ms
        return True

    def pick(self, index, ms):
        if 0 <= index < len(self.lines) and index != self.i:
            self.prev, self.i, self.since = self.pos(ms), index, ms
            return True
        return False

    def pos(self, ms):
        k = min(1.0, max(0.0, (ms - self.since) / SLIDE_MS))
        k = 1 - (1 - k) ** 3
        return self.prev + (self.i - self.prev) * k

    def sliding(self, ms):
        return ms - self.since < SLIDE_MS

    def describe(self):
        if self.ready():
            return f"{self.line} DigiROM: {self.labels.get(self.line, self.line)}"
        return f"{self.line}: no battle yet"

    def index_at(self, x, width, ms):
        """The line under *x* (1x, inside a row *width* wide)."""
        return self.i + int(round((x - width / 2) / LINE_STEP))


def own_line(pet):
    """The device line *pet*'s module belongs to (the old grids opened on
    it: DComView._pet_battle_format), or None."""
    from battle.sim import protocol_constants
    module_name = getattr(pet, "module", "") or ""
    for battle_format in protocol_constants.BATTLE_FORMATS:
        if module_name in protocol_constants.native_modules(battle_format):
            return battle_format
    lines = [line for line, _l, _on in protocol_constants.menu_entries()]
    module = runtime_globals.game_modules.get(module_name)
    try:
        declared = protocol_constants.canonical_format(getattr(module, "battle_protocol", "") if module else "")
    except Exception:  # pylint: disable=broad-except
        declared = None
    if declared in lines:
        return declared
    return module_name if module_name in lines else None


def paint_row(s, rect, pick, ms, lit, palette):
    """The devices along *rect*: the chosen one on a gold slot, the locked
    dimmed with a lock, chevrons at the ends."""
    pos = pick.pos(ms)
    inner = rect.inflate(-16, -2)
    clip = s.get_clip()
    s.set_clip(inner)
    cy = rect.centery
    for j, line in enumerate(pick.lines):
        x = int(rect.centerx + (j - pos) * LINE_STEP)
        if x < inner.x - 30 or x > inner.right + 30:
            continue
        slot = pygame.Rect(0, 0, 40, 30)
        slot.center = (x, cy)
        if j == pick.i:
            colors = _plate_colors(palette, lit, line=GOLD if lit else None,
                                   fill=_mix(palette["panel_shadow"], GOLD, 0.3))
            s.blit(pixel_art.bevel_shape(40, 30, colors, left="point", right="point", cut=3), slot)
        art = device_art(line, 2, dim_it=not pick.ready(line))
        s.blit(art, (x - art.get_width() // 2, cy - art.get_height() // 2))
        if not pick.ready(line):
            lock = glyph("lock", (170, 150, 150))
            s.blit(lock, (x + 4, slot.bottom - 14))
    s.set_clip(clip)
    ink = palette["highlight"] if lit else palette["line"]
    if pick.i > 0:
        pygame.draw.lines(s, ink, False, [(rect.x + 7, cy - 4), (rect.x + 4, cy), (rect.x + 7, cy + 4)], 2)
    if pick.i < len(pick.lines) - 1:
        pygame.draw.lines(s, ink, False, [(rect.right - 7, cy - 4), (rect.right - 4, cy), (rect.right - 7, cy + 4)], 2)


def line_button(size, pick, ms, lit, word, palette, off=None, icon=None, arrow=-1):
    """The gold button with the device line inside it (1x picture, the
    tile's art): the row of devices on top, the word and "<line> DigiROM"
    under it. *off*: why it cannot start (dimmed)."""
    w, h = size
    off = off or (None if pick.ready() else f"{pick.line}: no battle yet")

    def draw(s):
        paint_row(s, pygame.Rect(2, 2, w - 4, ROW_H), pick, ms, lit, palette)
        y = ROW_H + 2
        x = 10
        if icon is not None:
            # Clear of the plate's chamfer (cut 8) and its rim
            art = pixel_art.tint(icon, (110, 110, 110)) if off else icon
            s.blit(art, (28 - art.get_width() // 2, y + (h - 2 - y) // 2 - art.get_height() // 2))
            x = 48
        ink = dim(palette["text"], 0.5, palette["panel"]) if off else (GOLD if lit else palette["text"])
        _title(s, word, (x, y + 2), ink)
        sub = f"{pick.line} DigiROM" if pick.ready() else f"{pick.line}: not yet"
        sx = x + _fonts()[0].size(word)[0] + 8
        s.blit(_text(sub, palette["line"] if off else palette["text"]), (sx, y + 5))
        arrows(s, w - 26, y + (h - y) // 2, lit, palette, arrow, off=bool(off))
    return _picture(size, draw)


# ---------------------------------------------------------------- the party strip
class PickStrip:
    """The party along the bottom picking who fights (PetSelector's "pick"
    mode): up to *count*, in the order chosen, the count in the mode cell.
    *reason(pet)* says why one cannot (it is dimmed), or None; *on_change()*
    follows every pick."""

    def __init__(self, count, reason=None, chosen=None, on_change=None, note=None):
        self.count = count
        self.reason = reason or (lambda pet: None)
        self.on_change = on_change
        self.note = note
        self.message = None
        selector = PetSelector(*STRIP)
        selector.pet_scale = 2
        selector.mode_cell = True
        selector.animate = True
        selector.is_dynamic = True
        selector.set_pets(game_globals.pet_list)
        selector.set_interactive(True)
        selector.max_selection = count
        selector.set_mode("pick", count)
        selector.mode_callback = self._mode
        selector.activation_callback = self._activated
        selector.disabled_callback = self._disabled
        self.selector = selector
        self.refresh()
        if chosen is None:
            # The game's own selection first (the main screen's), else the party
            from utils.pet_utils import get_selected_pets
            chosen = get_selected_pets()
        wanted = [p for p in chosen if p in selector.pets]
        picks = [selector.pets.index(p) for p in wanted if selector.pets.index(p) in selector.enabled_pets]
        selector.selected_pets = picks[:count]
        selector.settle()

    def refresh(self):
        selector = self.selector
        enabled = [i for i, pet in enumerate(selector.pets) if self.reason(pet) is None]
        if enabled != selector.enabled_pets:
            selector.set_enabled_pets(enabled)
        # A pet that sits battles out (a DinoKun with All Pets Fight off):
        # the crossed-out sword on its cell, here only (owner, 2026-12-19)
        from ui import no_fight_mark
        marked = {i for i, pet in enumerate(selector.pets) if no_fight_mark.shows(pet)}
        if marked != getattr(self, "_marked", set()):
            self._marked = marked
            selector.decorate = self._mark if marked else None
            selector.needs_redraw = True
        kept = [i for i in selector.selected_pets if i in enabled]
        if kept != selector.selected_pets:
            selector.selected_pets = kept

    def _mark(self, canvas, index, center_x, center_y, box, _phase):
        """The crossed-out sword at the lower right of a pet's cell (the
        strip has no row under the cells), steady (ui.no_fight_mark)."""
        if index in self._marked:
            from ui import no_fight_mark
            mark = no_fight_mark.picture(1)
            canvas.blit(mark, (center_x + box // 2 - mark.get_width() + 3, center_y + box // 2 - mark.get_height() + 3))

    @property
    def chosen(self):
        return self.selector.get_selected_pets()

    def _activated(self):
        selector = self.selector
        cell = selector._clicked_cell if selector._clicked_cell is not None else selector.focused_cell
        if self.count > 1 and len(selector.selected_pets) >= self.count and cell not in selector.selected_pets:
            self.message = f"Up to {self.count}: take one out first"
            runtime_globals.game_sound.play("cancel")
            return True
        selector._pick(cell)
        if self.on_change:
            self.on_change()
        return True

    def _disabled(self, cell):
        runtime_globals.game_sound.play("cancel")
        pet = self.selector.pets[cell]
        self.message = self.reason(pet) or f"{pet.name} cannot battle"

    def _mode(self):
        self.message = f"{len(self.chosen)} of {self.count} chosen"

    def update(self):
        selector = self.selector
        if 0 <= selector.focused_cell < len(selector.pets):
            pet = selector.pets[selector.focused_cell]
            why = self.reason(pet)
            if why:
                text = why
            elif selector.focused_cell in selector.selected_pets:
                text = f"{pet.name} fights: A takes it out"
            else:
                text = self.note(pet) if self.note else f"{pet.name}: A to choose"
        else:
            text = f"{len(self.chosen)} of {self.count} chosen"
        if self.message:
            text = self.message
        if selector.description != text:
            selector.description = text
            selector.needs_redraw = True

    def clear_message(self):
        self.message = None


def battle_reason(pet):
    """Why *pet* cannot fight a link battle, or None (its battle block)."""
    if getattr(pet, "stage", 0) <= 0:
        return f"{pet.name} is still an egg"
    if getattr(pet, "state", "") == "dead":
        return f"{pet.name} cannot battle"
    try:
        from scenes.battle_views.adventure_trail_view import block_note
        if pet.battle_block_reason(entering=True):
            return block_note(pet)
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- a screen
class FramedScreen:
    """A LINK or ARENA screen on the frame. Subclasses give ``layout()``
    [(key, rect)], ``card(key, size)``, ``act(key)``; optionally
    ``decor(canvas, x, ms)`` with ``moving(ms)``, a PickStrip in
    ``self.strip`` and a LinePick in ``self.pick`` whose button is
    ``LINE_KEY``."""

    TITLE = "LINK"
    HAS_BACK = True
    #: The tab BACK returns to
    TAB = "link"
    #: The tile the device line lives in (left/right, L/R, swipes, taps on
    #: its row move the line)
    LINE_KEY = None
    GRID_RECT = GRID

    def __init__(self, scene, change_view_callback, **kwargs):
        self.scene = scene
        self.ui_manager = scene.ui_manager
        self.change_view = change_view_callback
        self.palette = scene_palette(self.ui_manager.theme, self.ui_manager.get_theme_colors())
        self._pending = None
        self._note = None
        self._version = 0
        self._cache = {}
        self._slide_card = None
        self._line_drag = None          # (x where a drag on the line began, the line then)
        self.strip = None
        self.pick = None
        self.grid = None
        # setup() first (the grid is not there yet): it may set the strip,
        # the line, and the grid's own rectangle (GRID_TALL without a strip)
        self.setup(**kwargs)
        self.grid = MinigameGrid(*self.GRID_RECT)
        self.grid.on_change = self._on_card
        self.grid.on_start = self._on_start
        self.grid.on_turn = self._turn
        self.grid.decor = self._decor
        self.grid.decor_key = self._decor_key
        self.ui_manager.add_component(self.grid)
        if self.strip is not None:
            self.ui_manager.add_component(self.strip.selector)
        self.build(self.start_focus())
        self.ui_manager.set_focused_component(self.grid)
        self.scene.set_description(self.screen_text())

    # ------------------------------------------------------------ to give
    def screen_text(self):
        """The description bar's line when no tile has the focus (touch)."""
        return ""

    def setup(self, **kwargs):
        pass

    def layout(self):
        return []

    def card(self, key, size):
        raise NotImplementedError

    def act(self, key):
        pass

    def start_focus(self):
        layout = self.layout()
        return layout[0][0] if layout else None

    def decor(self, canvas, x, ms):
        pass

    def moving(self, ms):
        """Whether the decor moves now (repainted 30 times a second)."""
        return False

    def tick(self, ms):
        """Every frame (timers, polling)."""

    # ------------------------------------------------------------ the tiles
    def ms(self):
        return self.grid._ms() if self.grid is not None else 0

    def build(self, focus=None, pop=True):
        layout = self.layout()
        cards = [self.card(key, rect.size) for key, rect in layout]
        self.grid.set_layout([rect for _key, rect in layout], None)
        keys = [c.key for c in cards]
        index = keys.index(focus) if focus in keys else 0
        self.grid.set_cards(cards, index)
        if not pop:
            self.grid.skip_pop()
        self._version += 1

    def refresh(self, *keys):
        """Tiles *keys* again (all when none), where they stand; the whole
        layout when its keys changed."""
        layout = self.layout()
        wanted = [key for key, _r in layout]
        if wanted != [c.key for c in self.grid.cards]:
            self.build(self.key(), pop=False)
            return
        for key, rect in layout:
            if not keys or key in keys:
                self.grid.replace_card(self.card(key, rect.size))
        self._version += 1

    def key(self):
        card = self.grid.current()
        return card.key if card is not None else None

    def focus(self, key):
        index = next((i for i, c in enumerate(self.grid.cards) if c.key == key), None)
        if index is not None:
            self.grid.go_to(index)

    def note(self, text):
        """A line in the description bar for a moment (the focused tile's)."""
        card = self.grid.current()
        if card is None:
            return
        if self._note is None:
            self._note = (card, card.description, self.ms() + NOTE_MS)
        else:
            self._note = (self._note[0], self._note[1], self.ms() + NOTE_MS)
        card.description = text
        self.grid.needs_redraw = True

    # ------------------------------------------------------------ the line
    def line_card(self, key, size, word, off=None, icon=None, description=""):
        """The gold button with the device line inside it; its frames chase
        the arrows (or play the slide just after the line moved)."""
        pick = self.pick
        ms = self.ms()
        refusal = off or (None if pick.ready() else f"{pick.line} has no battle yet")
        frames = []
        if pick.sliding(ms):
            steps = 6
            frames = [line_button(size, pick, pick.since + SLIDE_MS * (k + 1) // steps, True, word, self.palette,
                                  off, icon) for k in range(steps)]
            frames += [frames[-1]] * 400
            self._slide_card = (key, pick.since + SLIDE_MS + 40)
        elif not refusal:
            frames = [line_button(size, pick, ms, True, word, self.palette, off, icon, arrow=k % 4 if k % 4 < 3 else -1)
                      for k in range(4)]
        art = line_button(size, pick, ms + SLIDE_MS, False, word, self.palette, off, icon)
        lit = frames[-1] if frames else line_button(size, pick, ms + SLIDE_MS, True, word, self.palette, off, icon)
        card = Card(key, word, art, lit, refusal or description or pick.describe(), disabled=None,
                    plate=gold_plate(self.palette, disabled=bool(refusal)), frames=frames,
                    frame_ms=SLIDE_MS // 6 if pick.sliding(ms) else 110, art_box=True)
        card.refusal = refusal
        return card

    def move_line(self, step):
        if self.pick is None or not self.LINE_KEY:
            return False
        if self.pick.move(step, self.ms()):
            runtime_globals.game_sound.play("menu")
            self._line_moved()
        return True

    def _line_moved(self):
        self.grid._anim_start = self.grid._tick
        self.refresh(self.LINE_KEY)
        self.line_changed()

    def line_changed(self):
        pass

    def _turn(self, step):
        """L/R, the arrows past the edge, a sideways swipe: the line."""
        return self.move_line(step) if self.LINE_KEY else False

    # ------------------------------------------------------------ input
    def _on_card(self, card):
        pass

    def _on_start(self, card):
        # Called from the grid's update: acted on in update()
        self._pending = card

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if self.grid._launch >= 0:
            return False
        line_card = self.LINE_KEY and self.pick is not None
        if line_card and event_type in ("LEFT", "RIGHT") and self.grid.focused and self.key() == self.LINE_KEY:
            return self.move_line(-1 if event_type == "LEFT" else 1)
        pos = (data or {}).get("pos") if isinstance(data, dict) else None
        if line_card and event_type in ("DRAG_START", "DRAG_MOTION", "DRAG_END"):
            return self._drag_line(event_type, pos)
        if line_card and event_type == "LCLICK" and pos is not None:
            rect = self.card_rect(self.LINE_KEY)
            if rect is not None:
                scale = self.ui_manager.ui_scale if self.ui_manager else 1
                lx, ly = (pos[0] - rect.x) / scale, (pos[1] - rect.y) / scale
                if 0 <= lx < rect.w / scale and 0 <= ly < ROW_H + 2:
                    self.focus(self.LINE_KEY)
                    index = self.pick.index_at(lx - 2, rect.w / scale - 4, self.ms())
                    if self.pick.pick(index, self.ms()):
                        runtime_globals.game_sound.play("menu")
                        self._line_moved()
                    return True
        return False

    def _drag_line(self, event_type, pos):
        """A drag along the device row moves the line with the finger, a
        device a LINE_STEP (owner 2026-11-18: touch needs it)."""
        scale = self.ui_manager.ui_scale if self.ui_manager else 1
        if event_type == "DRAG_START":
            self._line_drag = None
            rect = self.card_rect(self.LINE_KEY)
            if pos is None or rect is None:
                return False
            ly = (pos[1] - rect.y) / scale
            if not (rect.collidepoint(pos) and 0 <= ly < ROW_H + 2):
                return False
            self.focus(self.LINE_KEY)
            self._line_drag = (pos[0], self.pick.i)
            return True
        if self._line_drag is None:
            return False
        if pos is not None:
            x0, start = self._line_drag
            index = max(0, min(len(self.pick.lines) - 1, start - int(round((pos[0] - x0) / scale / LINE_STEP))))
            if self.pick.pick(index, self.ms()):
                runtime_globals.game_sound.play("menu")
                self._line_moved()
        if event_type == "DRAG_END":
            self._line_drag = None
        return True

    def handle_drag(self, event):
        return self.handle_event(event)

    def on_back(self):
        self.change_view("main_menu", tab=self.TAB)
        return True

    # ------------------------------------------------------------ loop
    def _decor_key(self, ms):
        if self.moving(ms):
            return (ms // 33, self._version)
        return (ms // 250, self._version)

    def _decor(self, canvas, x, ms):
        self.decor(canvas, x, ms)

    def update(self):
        if self._pending is not None:
            card, self._pending = self._pending, None
            refusal = getattr(card, "refusal", None)
            if refusal:
                runtime_globals.game_sound.play("cancel")
                self.note(refusal)
            else:
                self.act(card.key)
        ms = self.ms()
        if self._note is not None and ms >= self._note[2]:
            card, text, _until = self._note
            card.description = text
            self._note = None
            self.grid.needs_redraw = True
        if self._slide_card is not None and ms >= self._slide_card[1]:
            self._slide_card = None
            self.refresh(self.LINE_KEY)
        if self.strip is not None:
            self.strip.update()
            if self.strip.message and not self.strip.selector.focused:
                self.strip.clear_message()
        self.tick(ms)

    def draw(self, surface):
        pass

    def cleanup(self):
        for component in (self.grid, self.strip.selector if self.strip else None):
            if component is not None:
                self.ui_manager.remove_component(component)

    # tests
    def card_rect(self, key):
        """Tile *key* on screen, or None."""
        index = next((i for i, c in enumerate(self.grid.cards) if c.key == key), None)
        return None if index is None else self.grid.card_rect(index)


def pets_row(s, pets, x, y, ms, size=32, step=36, flip=False, align="left"):
    """Digimon side by side, each bobbing on its idle frames."""
    n = len(pets)
    for k, pet in enumerate(pets):
        art = pet_art(pet, idle_frame(ms, k * 330), size, flip=flip)
        if art is None:
            continue
        px = x + k * step if align == "left" else x - (n - 1 - k) * step - art.get_width()
        s.blit(art, (px, y))


__all__ = ["FramedScreen", "PickStrip", "LinePick", "line_button", "paint_row", "device_art", "glyph", "swords",
           "gold_plate", "plain_plate", "arrows", "fit", "wrap", "lamp", "radar", "pet_art", "idle_frame",
           "pets_row", "battle_reason", "GRID", "GRID_TALL", "STRIP", "RED", "GREEN", "BLUE", "INK", "GOLD",
           "WHITE", "SHADOW", "Card", "_text", "_title", "_mix", "_picture", "_plate_colors", "_fonts"]
