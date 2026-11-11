"""
Minigame Grid - training's minigame menu (UI rework 3.0, 2026-11-07): a
Grid (ui.components.grid: its items, pages, cursor and selection) of
minigame tiles, every one whole on screen, eight to a page.

Each tile is the minigame's art whole and at 1x (the Training sprites' 53x53
frame: three rows of it do not fit above the Digimon strip at 240x240, so a
page is two rows of four) on a chamfered, bevelled plate.
The party's own minigames (``Card.featured``: their modules battle with them,
the iC's games with an iC Digimon) come first, a gold star and the Digimon whose
favourites they are in a row along the top, the art under it (owner,
2026-11-07: not a gold edge, and the star says "favourite": the Digimon shown
are not the only ones that can play; then, a test: the row at the top, as the
empty footer of the other tiles did not look good). The others have their art
in the middle.
The tile under the cursor lifts, lights (its _Highlight art, or plays its
``Card.frames`` while it stays there: still everywhere else) and is framed by
the cursor's corners, which slide from tile to tile. A tile that cannot start
now is dimmed (``Card.disabled``, the bar says why).

Input, every mode reaching everything with few presses:
    keyboard  arrows move the cursor; past the left or right edge, or with
              L/R, the page turns (round from the last to the first); past
              the top or the bottom the focus leaves (the header, the strip);
              A starts the tile
    mouse     hovering moves the cursor (the bar describes the tile); a
              click starts it; the wheel turns the page
    touch     a tap starts the tile; a sideways swipe turns the page
Starting flashes and swells the tile before ``on_start(card)``;
``on_change(card)`` follows every move of the cursor and ``on_page(page,
pages)`` every page.

Drawn at 1x and scaled whole, opaque, dynamic: rendered only when something
moved (the cursor's slide, a page sliding in, the tiles popping in, the
lifted tile's bob).
"""
import math

import pygame

from ui.components.component import UIComponent
from ui.components.grid import Grid, GridItem
from ui.scene_palette import scene_palette, dim
from ui import pixel_art, scene_backdrop
from core import runtime_globals
from core import constants

#: The party's own minigames: their star
GOLD = (255, 214, 92)
WHITE = (255, 255, 255)
#: The canvas's colour key over a scene's backdrop
KEY = (255, 0, 255)

_STAR = (
    "..#..",
    ".###.",
    "#####",
    ".###.",
    ".#.#.",
)


class Card:
    """One minigame tile."""

    def __init__(self, key, name, art, art_lit=None, description="", featured=False, pets=(),
                 disabled=None, frames=None, frame_ms=100):
        self.key = key
        self.name = name
        #: The art at 1x (ART square), and its lit version for the tile under the cursor
        self.art = art
        self.art_lit = art_lit or art
        self.description = description
        self.featured = featured
        #: The party Digimon that play it (the footer shows the first PETS)
        self.pets = list(pets)
        #: Why it cannot be played now, or None
        self.disabled = disabled
        #: An animation (ART squares, from the still art's look) played while
        #: the tile is under the cursor, frame_ms each, round and round
        self.frames = list(frames or [])
        self.frame_ms = max(16, int(frame_ms))


def _ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


class MinigameGrid(Grid):
    ROWS, COLUMNS = 2, 4
    #: The art's square: the Training sprites' frame (1x)
    ART = 53
    #: Between tiles and round the edge (1x)
    PADDING = 2
    #: The page pips' row under the tiles (1x)
    PIPS = 6
    #: The footer's Digimon (16x16 each, whole scale)
    PETS = 3
    #: Frames: a page sliding in, the tiles popping in, a start
    SLIDE_FRAMES, POP_FRAMES, LAUNCH_FRAMES = 8, 10, 12

    def __init__(self, x, y, width, height):
        super().__init__(x, y, width, height, rows=self.ROWS, columns=self.COLUMNS)
        self.cell_padding = self.PADDING
        self.cell_width = (width - self.PADDING * (self.COLUMNS + 1)) // self.COLUMNS
        self.cell_height = (height - self.PIPS - self.PADDING * (self.ROWS + 1)) // self.ROWS
        self.is_dynamic = True
        self.on_change = None
        self.on_start = None
        self.on_page = None
        self._tick = 0
        self._cursor_xy = None          # the cursor's corners, sliding (1x)
        self._slide_start = -100
        self._slide_dir = 0
        self._previous = None           # the page sliding out
        self._pop_start = 0
        self._launch = -1
        self._last_index = None
        self._drag = None
        self._render_key = None
        self._cache = {}
        self._anim_index = None         # the card whose animation plays
        self._anim_start = 0

    # ------------------------------------------------------------ cards
    def set_cards(self, cards, index=0):
        self.set_items([GridItem(card.art, "", card) for card in cards])
        self._cache = {}
        index = max(0, min(index, len(cards) - 1)) if cards else 0
        self.current_page = index // self.items_per_page
        local = index % self.items_per_page
        self.cursor_row, self.cursor_col = divmod(local, self.columns)
        self._cursor_xy = None
        self._pop_start = self._tick
        self._last_index = self.index()
        if self.on_page:
            self.on_page(self.current_page, self.get_total_pages())

    @property
    def cards(self):
        return [item.data for item in self.items]

    def index(self):
        return self.current_page * self.items_per_page + self.cursor_row * self.columns + self.cursor_col

    def current(self):
        item = self.get_selected_item()
        return item.data if item is not None else None

    @property
    def description(self):
        card = self.current()
        if card is None:
            return ""
        return card.disabled or card.description or card.name

    def go_to(self, index):
        """Put the cursor on card *index* (its page)."""
        if not self.items:
            return
        index = max(0, min(index, len(self.items) - 1))
        page = index // self.items_per_page
        if page != self.current_page:
            self._turn_to(page, 1 if page > self.current_page else -1)
        self.cursor_row, self.cursor_col = divmod(index % self.items_per_page, self.columns)
        self.needs_redraw = True
        self._moved()

    def _moved(self):
        index = self.index()
        if index != self._last_index:
            self._last_index = index
            if self.on_change and self.current() is not None:
                self.on_change(self.current())

    # ------------------------------------------------------------ pages
    def _turn_to(self, page, direction):
        self._previous = (self.current_page, self._compose_page(self.current_page))
        self.current_page = page
        self._slide_start = self._tick
        self._slide_dir = direction
        self.needs_redraw = True
        if self.on_page:
            self.on_page(self.current_page, self.get_total_pages())

    def turn_page(self, step, row=None, column=None):
        """Turn *step* pages, round from the last to the first; the cursor
        goes to *row*/*column* (its own by default), or the nearest tile."""
        pages = self.get_total_pages()
        if pages <= 1 or self._launch >= 0:
            return False
        row = self.cursor_row if row is None else row
        column = self.cursor_col if column is None else column
        self._turn_to((self.current_page + step) % pages, step)
        count = len(self.get_current_page_items())
        local = min(row * self.columns + column, count - 1)
        if row * self.columns + column >= count:
            # A short page: the last tile of that row, else the last one
            row_end = min(count, (row + 1) * self.columns) - 1
            local = row_end if row_end >= row * self.columns else count - 1
        self.cursor_row, self.cursor_col = divmod(max(0, local), self.columns)
        runtime_globals.game_sound.play("menu")
        self._moved()
        return True

    # ------------------------------------------------------------ input
    def move_cursor(self, dx, dy):
        """Arrows: past the left/right edge the page turns; past the top or
        the bottom (or onto an empty cell below) the focus leaves."""
        if self._launch >= 0:
            return True
        count = len(self.get_current_page_items())
        row, col = self.cursor_row + dy, self.cursor_col + dx
        if dx and (col < 0 or col >= self.columns or row * self.columns + col >= count):
            if self.get_total_pages() > 1:
                return self.turn_page(dx, row=self.cursor_row, column=0 if dx > 0 else self.columns - 1)
            return False
        if dy and (row < 0 or row >= self.rows or row * self.columns + col >= count):
            if dy > 0 and 0 <= row < self.rows and row * self.columns < count:
                # Below is a short row: its last tile
                self.cursor_row, self.cursor_col = row, count - 1 - row * self.columns
            else:
                return False
        else:
            self.cursor_row, self.cursor_col = row, col
        runtime_globals.game_sound.play("menu")
        self.needs_redraw = True
        self._moved()
        return True

    def start(self):
        """A, a click or a tap: flash, swell, then on_start."""
        card = self.current()
        if card is None or self._launch >= 0:
            return False
        if card.disabled:
            runtime_globals.game_sound.play("cancel")
            return True
        runtime_globals.game_sound.play("menu")
        self._launch = 0
        self.needs_redraw = True
        return True

    def handle_event(self, event):
        if not self.visible or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type == "SCROLL" and data:
            return self.turn_page(-1 if data.get("direction") == "UP" else 1)
        if event_type == "LCLICK":
            if data and "pos" in data and self.rect.collidepoint(data["pos"]):
                return self.handle_mouse_click(data["pos"], event_type)
            return False
        if not self.focused:
            return False
        if event_type in ("UP", "DOWN", "LEFT", "RIGHT"):
            dx = {"LEFT": -1, "RIGHT": 1}.get(event_type, 0)
            dy = {"UP": -1, "DOWN": 1}.get(event_type, 0)
            return self.move_cursor(dx, dy)
        if event_type in ("L", "R"):
            if not self.turn_page(-1 if event_type == "L" else 1):
                runtime_globals.game_sound.play("cancel")
            return True
        if event_type in ("A", "ENTER"):
            return self.start()
        return False

    def handle_scroll(self, event):
        return self.handle_event(event)

    def _local(self, pos):
        scale = self.manager.ui_scale if self.manager else 1
        return ((pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale)

    def _cell_at(self, pos):
        lx, ly = self._local(pos)
        count = len(self.get_current_page_items())
        for local in range(count):
            if self._cell_rect(local).collidepoint(lx, ly):
                return local
        return None

    def handle_mouse_click(self, pos, button="LCLICK"):
        if button != "LCLICK":
            return False
        local = self._cell_at(pos)
        if local is None:
            return self.rect.collidepoint(pos)
        self.cursor_row, self.cursor_col = divmod(local, self.columns)
        self._moved()
        return self.start()

    def get_mouse_sub_rect(self, mouse_pos):
        """Hover moves the cursor (Grid's); the whole grid counts as under
        the pointer."""
        base = self.base_rect if self.base_rect else self.rect
        if not base.collidepoint(mouse_pos):
            return None
        if self._launch < 0 and runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE:
            lx, ly = mouse_pos[0] - base.x, mouse_pos[1] - base.y
            for local in range(len(self.get_current_page_items())):
                if self._cell_rect(local).collidepoint(lx, ly):
                    if divmod(local, self.columns) != (self.cursor_row, self.cursor_col):
                        self.cursor_row, self.cursor_col = divmod(local, self.columns)
                        self.needs_redraw = True
                        self._moved()
                    break
        return self.rect

    def handle_drag(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        pos = (data or {}).get("pos")
        if event_type == "DRAG_START":
            if pos and self.rect.collidepoint(pos):
                self._drag = self._local(pos)[0]
                return True
            return False
        if self._drag is None:
            return False
        if event_type == "DRAG_END":
            if pos:
                dx = self._local(pos)[0] - self._drag
                if abs(dx) >= self.cell_width / 2:
                    self.turn_page(-1 if dx > 0 else 1)
            self._drag = None
            return True
        return event_type == "DRAG_MOTION"

    # ------------------------------------------------------------ animation
    def _speed(self):
        return 30 / max(1, constants.FRAME_RATE)

    def update(self):
        UIComponent.update(self)
        self._tick += 1
        if self._launch >= 0:
            self._launch += self._speed()
            if self._launch >= self.LAUNCH_FRAMES:
                self._launch = -1
                card = self.current()
                if self.on_start and card is not None:
                    self.on_start(card)
        target = self._cell_rect(self.cursor_row * self.columns + self.cursor_col)
        goal = (float(target.x), float(target.y))
        if self._cursor_xy is None:
            self._cursor_xy = goal
        elif self._cursor_xy != goal:
            cx, cy = self._cursor_xy
            k = min(1.0, 0.45 * self._speed())
            nx, ny = cx + (goal[0] - cx) * k, cy + (goal[1] - cy) * k
            self._cursor_xy = goal if abs(nx - goal[0]) < 0.5 and abs(ny - goal[1]) < 0.5 else (nx, ny)
        if self.index() != self._anim_index:
            self._anim_index = self.index()
            self._anim_start = self._tick
        key = (self.current_page, self.cursor_row, self.cursor_col, self.focus_visible(),
               tuple(int(v) for v in self._cursor_xy), self._slide_offset(), self._pop_step(),
               int(self._launch) if self._launch >= 0 else -1, self._bob(),
               tuple((c.disabled, len(c.pets)) for c in self.cards), self._anim_frame(self.current()))
        if key != self._render_key:
            self._render_key = key
            self.needs_redraw = True

    def _frames_since(self, start):
        return (self._tick - start) * self._speed()

    def _slide_offset(self):
        t = self._frames_since(self._slide_start) / self.SLIDE_FRAMES
        if t >= 1:
            self._previous = None
            return 0
        width = self._size()[0]
        return int(round(self._slide_dir * width * (1 - _ease(t))))

    def _pop_step(self):
        return min(99, int(self._frames_since(self._pop_start)))

    def _bob(self):
        return int(self._tick * 2 / max(1, constants.FRAME_RATE)) % 2

    def _lit(self):
        return self.focus_visible() or runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE

    def _anim_frame(self, card):
        """The frame of *card*'s animation shown now (it is under the lit
        cursor, can start, is not starting), or None for its still art."""
        if (card is None or not card.frames or card.disabled is not None or self._launch >= 0
                or self._slide_offset() or not self._lit()):
            return None
        ms = (self._tick - self._anim_start) * 1000 / max(1, constants.FRAME_RATE)
        return int(ms // card.frame_ms) % len(card.frames)

    # ------------------------------------------------------------ geometry
    def _size(self):
        base = self.base_rect if self.base_rect else self.rect
        return base.width, base.height

    def _cell_rect(self, local):
        row, col = divmod(local, self.columns)
        x = self.PADDING + col * (self.cell_width + self.PADDING)
        y = self.PADDING + row * (self.cell_height + self.PADDING)
        return pygame.Rect(x, y, self.cell_width, self.cell_height)

    def card_rect(self, index):
        """Card *index*'s tile on screen (on the page shown), or None."""
        if not 0 <= index < len(self.items) or index // self.items_per_page != self.current_page:
            return None
        local = self._cell_rect(index % self.items_per_page)
        scale = self.manager.ui_scale if self.manager else 1
        return pygame.Rect(self.rect.x + local.x * scale, self.rect.y + local.y * scale,
                           local.width * scale, local.height * scale)

    # ------------------------------------------------------------ drawing
    def _plate(self, w, h, colors):
        key = ("plate", w, h, colors)
        surface = self._cache.get(key)
        if surface is None:
            surface = pixel_art.bevel_shape(w, h, colors, left="point", right="point", cut=4)
            self._cache[key] = surface
        return surface

    def _art(self, card, lit, dimmed, flash=False, swell=0, frame=None):
        if frame is not None:
            return card.frames[frame]
        key = ("art", card.key, lit, dimmed, flash, swell)
        surface = self._cache.get(key)
        if surface is None:
            surface = card.art_lit if lit else card.art
            if surface is None:
                return None
            if swell:
                # Only while a start swells the tile, for a few frames
                surface = pygame.transform.scale(
                    surface, (surface.get_width() + 2 * swell, surface.get_height() + 2 * swell))
            if flash:
                surface = pygame.mask.from_surface(surface).to_surface(setcolor=WHITE, unsetcolor=(0, 0, 0, 0))
            elif dimmed:
                surface = pixel_art.tint(surface, (110, 110, 110))
            if len(self._cache) > 300:
                self._cache = {}
            self._cache[key] = surface
        return surface

    def _pet_icon(self, pet, dimmed=False):
        try:
            frame = pet.get_sprite(0)
        except Exception:
            frame = None
        if frame is None:
            return None
        key = ("pet", id(frame), dimmed)
        cached = self._cache.get(key)
        if cached is None or cached[0] is not frame:
            icon = pixel_art.fit_whole(pixel_art.native_pixels(frame), 16)
            if dimmed:
                icon = pixel_art.tint(icon, (110, 110, 110))
            cached = self._cache[key] = (frame, icon)
        return cached[1]

    def _draw_tile(self, canvas, palette, local, card, page_now, offset_x=0, pop=None):
        rect = self._cell_rect(local).move(offset_x, 0)
        under = page_now and local == self.cursor_row * self.columns + self.cursor_col
        lit = under and self._lit()
        launching = under and self._launch >= 0
        if pop is not None:
            rect = rect.move(0, pop)
        if under and not launching:
            rect = rect.move(0, -1 - self._bob())
        line = palette["line"]
        if card.disabled:
            line = dim(line, 0.5, palette["panel"])
        if lit:
            line = palette["highlight"]
        fill = palette["panel_shadow"] if not under else dim(palette["panel"], 0.3, palette["panel_shadow"])
        colors = (line, palette["panel_light"] if under else palette["panel"], fill,
                  dim(palette["panel_shadow"], 0.45, (0, 0, 0)))
        swell = int(6 * math.sin(math.pi * min(1.0, self._launch / self.LAUNCH_FRAMES))) if launching else 0
        plate_rect = rect.inflate(2 * swell, 2 * swell)
        canvas.blit(self._plate(plate_rect.w, plate_rect.h, colors), plate_rect.topleft)
        flash = launching and int(self._launch) % 4 < 2
        frame = self._anim_frame(card) if under else None
        art = self._art(card, under, card.disabled is not None, flash, swell, frame)
        if art is not None:
            if card.featured:
                # The favourites' row at the top, the art's square under it
                top = rect.bottom - 2 - self.ART + (self.ART - art.get_height()) // 2
            else:
                # Nobody's favourite: the art in the middle, no empty row
                top = rect.centery - art.get_height() // 2
            canvas.blit(art, (rect.centerx - art.get_width() // 2, top))
        if card.featured:
            self._draw_favourite(canvas, rect, card)

    def _draw_favourite(self, canvas, rect, card):
        """A party favourite's row along the top of its tile: a gold star,
        then the Digimon whose favourite it is (closer together when three
        do not fit)."""
        dimmed = card.disabled is not None
        icons = [i for i in (self._pet_icon(p, dimmed) for p in card.pets[:self.PETS]) if i is not None]
        n = len(icons)
        step = 17 if n < 2 else min(17, (rect.width - 6 - 7 - 16) // (n - 1))
        width = 5 + (2 + 16 + step * (n - 1) if n else 0)
        x, y = rect.centerx - width // 2, rect.y + 2
        star = dim(GOLD, 0.5, (0, 0, 0)) if dimmed else GOLD
        for j, row in enumerate(_STAR):
            for i, ch in enumerate(row):
                if ch == "#":
                    canvas.fill(star, (x + i, y + 5 + j, 1, 1))
        x += 7
        for icon in icons:
            canvas.blit(icon, (x, y))
            x += step

    def _compose_page(self, page, palette=None, cursor=False):
        w, h = self._size()
        canvas = pygame.Surface((w, h))
        if not self.manager:
            return canvas
        palette = palette or scene_palette(self.manager.theme, self.manager.get_theme_colors())
        # Keyed: it slides out over the scene's backdrop (render)
        canvas.fill(KEY)
        canvas.set_colorkey(KEY)
        start = page * self.items_per_page
        for local, item in enumerate(self.items[start:start + self.items_per_page]):
            self._draw_tile(canvas, palette, local, item.data, page_now=cursor and page == self.current_page)
        return canvas

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        w, h = self._size()
        canvas = pygame.Surface((w, h))
        if not self.manager:
            return pixel_art.upscale(canvas, scale)
        palette = scene_palette(self.manager.theme, self.manager.get_theme_colors())
        # Over the scene's backdrop where it has one (ui.scene_backdrop): the
        # canvas keyed, its background the backdrop's own piece
        ground = scene_backdrop.area(self)
        canvas.fill(KEY if ground is not None else palette["background"])
        offset = self._slide_offset()
        if offset and self._previous is not None:
            # The page before slides out as this one slides in.
            canvas.blit(self._previous[1], (offset - self._slide_dir * w, 0))
        start = self.current_page * self.items_per_page
        pop_step = self._pop_step()
        for local, item in enumerate(self.items[start:start + self.items_per_page]):
            # Popping in, one after another, when the menu opens
            t = (pop_step - local) / self.POP_FRAMES
            pop = int(round(10 * (1 - _ease(t)))) if t < 1 else None
            if t <= 0:
                continue
            self._draw_tile(canvas, palette, local, item.data, page_now=True, offset_x=offset, pop=pop)
        # Which page: a pip each, the one shown lit
        pages = self.get_total_pages()
        if pages > 1:
            gap = 9
            x0 = w // 2 - ((pages - 1) * gap + 7) // 2
            for page in range(pages):
                lit_pip = page == self.current_page
                canvas.fill(palette["highlight"] if lit_pip else palette["panel_light"],
                            (x0 + page * gap + (0 if lit_pip else 2), h - 4, 7 if lit_pip else 3, 3))
        # The cursor's corners, sliding from tile to tile
        if self._cursor_xy is not None and self.current() is not None and self._launch < 0 \
                and (self.focus_visible() or runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE):
            x, y = int(self._cursor_xy[0]) + offset, int(self._cursor_xy[1]) - 1 - self._bob()
            cw, ch = self.cell_width, self.cell_height
            color = palette["highlight"]
            arm = 6
            for cx, cy, sx, sy in ((x - 1, y - 1, 1, 1), (x + cw, y - 1, -1, 1),
                                   (x - 1, y + ch, 1, -1), (x + cw, y + ch, -1, -1)):
                canvas.fill(color, (min(cx, cx + sx * arm), cy, arm + 1, 1))
                canvas.fill(color, (cx, min(cy, cy + sy * arm), 1, arm + 1))
        self.needs_redraw = False
        scaled = pixel_art.upscale(canvas, scale)
        if ground is not None and ground.get_size() == scaled.get_size():
            scaled.set_colorkey(KEY)
            ground.blit(scaled, (0, 0))
            return ground
        return scaled
