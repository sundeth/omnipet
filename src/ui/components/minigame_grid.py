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
A free layout (opt-in, ``set_layout``: the battle menu) gives every tile of a
page its own rectangle; the arrows then go to the nearest tile that way,
coming back down to the column they came from, and the cursor's corners
take each tile's size as they slide.
Opt-ins for the Battle scene's tabs (2026-11-14): ``on_turn(step)`` takes
the turns (L/R, the arrows past the left or right edge, a sideways swipe)
instead of the pages, the wheel and an upright swipe then move the cursor a
row; ``slide(direction)`` slides the next content in (set it after);
``decor(canvas, x, ms)`` paints moving pictures under the tiles (a header),
repainted when ``decor_key(ms)`` changes; ``set_layout(rects,
scroll_area)`` lets the layout run below the grid: the tiles show only in
that area, which scrolls to keep the cursor's tile whole (``scroll_span()``
for a scroll bar). ``tile_swell``: a press's swell for small tiles (the
Debug scene's, a row of text high).
Starting flashes and swells the tile before ``on_start(card)``;
``on_change(card)`` follows every move of the cursor and ``on_page(page,
pages)`` every page.

Drawn at 1x and scaled whole, opaque, dynamic: rendered only when something
moved (the cursor's slide, a page sliding in, the tiles popping in, the
lifted tile's bob).
"""
import pygame

from ui.components.component import UIComponent
from ui.components.grid import Grid, GridItem
from ui.scene_palette import scene_palette, dim
from ui import pixel_art, scene_backdrop
from ui import press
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
                 disabled=None, frames=None, frame_ms=100, plate=None, art_box=False):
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
        #: Opt-in (the battle menu): the tile's own plate, plate(w, h, lit,
        #: pressed) -> a 1x picture, or False for none (the art is its own
        #: plate); None: the grid's bevelled plate
        self.plate = plate
        #: Opt-in: the art centred in the tile as (size - art) // 2, as the
        #: old Button placed its decorators
        self.art_box = art_box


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
    SLIDE_FRAMES, POP_FRAMES, LAUNCH_FRAMES = 8, 10, press.FRAMES
    #: How far a tile and the cursor's corners may reach past the grid (1x):
    #: the lift (2) and the corners (1 outside the tile)
    OVERHANG = 3

    def __init__(self, x, y, width, height):
        super().__init__(x, y, width, height, rows=self.ROWS, columns=self.COLUMNS)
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
        self._rim = None                # render: the canvas with what reaches past the grid
        self._cache = {}
        self._anim_index = None         # the card whose animation plays
        self._anim_start = 0
        self._layout = None             # set_layout: a rectangle per tile of a page
        #: Opt-in: a still picture (1x, the grid's size) under the tiles (the
        #: battle menu's frame art)
        self.underlay = None
        self._anchor_x = None           # the column the arrows come back to
        #: Opt-in (the Battle scene's tabs): on_turn(step) -> bool takes the
        #: page turns; decor(canvas, x, ms) paints under the tiles, again
        #: whenever decor_key(ms) changes
        self.on_turn = None
        self.decor = None
        self.decor_key = None
        self._scroll_area = None        # set_layout: where the tiles show
        self._scroll = 0.0              # how far the layout is scrolled (1x)
        #: A finger moved the scroll: it stays where it was left until the
        #: cursor moves (touch, owner 2026-11-18)
        self._free_scroll = False
        self._drag_scroll = None        # the scroll when a drag along it began
        #: How far an enabled tile swells when pressed (1x): a tile's; opt-in
        #: a small button's (ui.press.SWELL) for tiles a row of text high
        #: (the Debug scene's)
        self.tile_swell = press.TILE_SWELL

    # ------------------------------------------------------------ layout
    def set_layout(self, rects, scroll_area=None):
        """Opt-in: every tile of a page in its own rectangle (1x, inside the
        grid; *rects* in card order), or None for the rows and columns. Set
        before the cards. *scroll_area* (1x, inside the grid): the tiles show
        only there, the layout scrolling up to keep the cursor's whole."""
        self._layout = [pygame.Rect(r) for r in rects] if rects else None
        self.rows, self.columns = (1, len(self._layout)) if self._layout else (self.ROWS, self.COLUMNS)
        self.items_per_page = max(1, self.rows * self.columns)
        self._scroll_area = pygame.Rect(scroll_area) if (scroll_area and self._layout) else None
        self._scroll = 0.0
        self._free_scroll = False
        self._cursor_xy = None
        self._anchor_x = None
        self.needs_redraw = True

    def slide(self, direction):
        """Opt-in: the content shown now slides out towards -*direction* as
        the content set next (set_layout, set_cards) slides in."""
        self._previous = (self.current_page, self._compose_page(self.current_page, cursor=False))
        self._slide_start = self._tick
        self._slide_dir = direction
        self._launch = -1
        self.needs_redraw = True

    def skip_pop(self):
        """The tiles shown at once, without popping in (after a slide)."""
        self._pop_start = self._tick - 99

    def _scroll_goal(self):
        """The scroll that shows the cursor's tile whole (by whole rows in a
        layout of rows)."""
        area = self._scroll_area
        local = self.cursor_row * self.columns + self.cursor_col
        if area is None or not 0 <= local < len(self._layout):
            return 0.0
        rect = self._layout[local]
        goal = self._scroll
        if rect.top - goal < area.top:
            goal = rect.top - area.top
        elif rect.bottom - goal > area.bottom:
            goal = rect.bottom - area.bottom
        bottom = max(r.bottom for r in self._layout)
        return float(max(0, min(goal, bottom - area.bottom)))

    def scroll_to_cursor(self):
        """The scroll jumps to the cursor's tile (no slide)."""
        self._scroll = self._scroll_goal()
        self._free_scroll = False
        self._cursor_xy = None
        self.needs_redraw = True

    def _max_scroll(self):
        area = self._scroll_area
        if area is None or not self._layout:
            return 0.0
        return float(max(0, max(r.bottom for r in self._layout) - area.bottom))

    def scroll_span(self):
        """(how far the layout is scrolled, how far it can scroll, the scroll
        area) for a scroll bar (1x), or None without a scroll area."""
        if self._scroll_area is None:
            return None
        return self._scroll, self._max_scroll(), pygame.Rect(self._scroll_area)

    def scroll_marks(self):
        """(rows above, rows below) hidden by the scroll area."""
        area = self._scroll_area
        if area is None:
            return False, False
        top = int(round(self._scroll))
        return (any(r.top - top < area.top for r in self._layout),
                any(r.bottom - top > area.bottom for r in self._layout))

    def _shown(self, local):
        """Whether tile *local* is in the scroll area (always, without one)."""
        if self._scroll_area is None:
            return True
        return self._scroll_area.contains(self._cell_rect(local))

    def _tile_clip(self):
        """Where tiles are drawn: the scroll area with room above for the
        lifted tile and the cursor's corners (None: anywhere)."""
        area = self._scroll_area
        if area is None:
            return None
        w = self._size()[0]
        return pygame.Rect(-w, area.top - 3, 3 * w, area.height + 3)

    def _move_in_layout(self, dx, dy):
        """The arrows in a free layout: the nearest tile that way; down or up,
        the one under the column the cursor came from."""
        count = len(self.get_current_page_items())
        here = self._cell_rect(self.cursor_col)
        anchor = here.centerx if self._anchor_x is None else self._anchor_x
        ahead = []
        for local in range(count):
            rect = self._cell_rect(local)
            if local == self.cursor_col:
                continue
            if dx and (rect.left >= here.right if dx > 0 else rect.right <= here.left)                     and min(rect.bottom, here.bottom) > max(rect.top, here.top):
                ahead.append((abs(rect.centerx - here.centerx), 0, local))
            elif dy and (rect.top >= here.bottom if dy > 0 else rect.bottom <= here.top):
                under = 0 if rect.left <= anchor < rect.right else 1
                ahead.append((abs(rect.centery - here.centery), (under, abs(rect.centerx - anchor)), local))
        if not ahead:
            return None
        if dy:
            # The nearest row, then the tile under the column
            row = min(a[0] for a in ahead)
            local = min((a for a in ahead if a[0] == row), key=lambda a: a[1])[2]
        else:
            local = min(ahead)[2]
        target = self._cell_rect(local)
        if dx or not target.left <= anchor < target.right:
            anchor = target.centerx
        self._anchor_x = anchor
        self.cursor_col = local
        return True

    # ------------------------------------------------------------ cards
    def set_cards(self, cards, index=0):
        self.set_items([GridItem(card) for card in cards])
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

    def replace_card(self, card):
        """Opt-in (the adventure's screen): the card with *card*'s key takes
        *card*'s place (new art, a new state) where it stands, without the
        tiles popping in again. Whether it was there."""
        for item in self.items:
            if item.data.key == card.key:
                item.data = card
                self._cache = {k: v for k, v in self._cache.items()
                               if not (isinstance(k, tuple) and len(k) > 1 and k[1] == card.key)}
                self._render_key = None
                self.needs_redraw = True
                return True
        return False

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
            self._free_scroll = False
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
        goes to *row*/*column* (its own by default), or the nearest tile.
        With on_turn set, the turn is its own (the Battle scene's tabs)."""
        if self.on_turn is not None:
            return False if self._launch >= 0 else bool(self.on_turn(step))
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
        if self._layout is not None:
            moved = self._move_in_layout(dx, dy)
            if moved is None:
                if dx and self.on_turn is not None:
                    return self.turn_page(dx)
                if dx and self.get_total_pages() > 1:
                    return self.turn_page(dx)
                return False
            runtime_globals.game_sound.play("menu")
            self.needs_redraw = True
            self._moved()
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

    def press_rect(self, pos=None):
        """ui.press: an enabled tile shows its own press (its art flashes and
        swells before on_start); a disabled one is where the shake goes."""
        card = self.current()
        if card is None or not card.disabled or not self.manager:
            return None
        scale = self.manager.ui_scale
        cell = self._cell_rect(self.cursor_row * self.columns + self.cursor_col)
        return pygame.Rect(self.rect.x + cell.x * scale, self.rect.y + cell.y * scale, cell.w * scale, cell.h * scale)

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
            if self.on_turn is not None:
                # Turns are the tabs': the wheel goes along the rows
                self.move_cursor(0, -1 if data.get("direction") == "UP" else 1)
                return True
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
        area = self._scroll_area
        for local in range(count):
            if not self._cell_rect(local).collidepoint(lx, ly):
                continue
            # A tile a drag left cut by the scroll area: its part in sight
            if self._shown(local) or (area is not None and area.collidepoint(lx, ly)):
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
                if self._cell_rect(local).collidepoint(lx, ly) and self._shown(local):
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
                self._drag = self._local(pos)
                self._drag_scroll = None
                return True
            return False
        if self._drag is None:
            return False
        area = self._scroll_area
        if pos and area is not None and event_type in ("DRAG_MOTION", "DRAG_END"):
            # Along a scrolling layout the list follows the finger
            dx = self._local(pos)[0] - self._drag[0]
            dy = self._local(pos)[1] - self._drag[1]
            if self._drag_scroll is None and abs(dy) >= 4 and abs(dy) > abs(dx) and area.collidepoint(self._drag):
                self._drag_scroll = self._scroll
            if self._drag_scroll is not None:
                self._scroll = max(0.0, min(self._max_scroll(), self._drag_scroll - dy))
                self._free_scroll = True
                self._cursor_xy = None
                self.needs_redraw = True
                if event_type == "DRAG_END":
                    self._drag = self._drag_scroll = None
                return True
        if event_type == "DRAG_END":
            if pos:
                dx = self._local(pos)[0] - self._drag[0]
                dy = self._local(pos)[1] - self._drag[1]
                if max(abs(dx), abs(dy)) < self.cell_width / 4:
                    # A tap whose finger slid a little (past the input
                    # manager's few pixels) before it lifted: the tap, on the
                    # tile where it lifted (2026-12-21: such a tap started
                    # nothing; tests/game/training/test_minigame_input_modes.py)
                    self._drag = None
                    return self.handle_mouse_click(pos)
                if self.on_turn is not None and abs(dy) > abs(dx) and abs(dy) >= 20:
                    # The tabs: an upright swipe goes along the rows
                    self.move_cursor(0, -1 if dy > 0 else 1)
                elif abs(dx) >= self.cell_width / 2 or (self.on_turn is not None and abs(dx) >= 40):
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
        if self._scroll_area is not None and not self._free_scroll:
            goal = self._scroll_goal()
            if abs(goal - self._scroll) < 0.5:
                self._scroll = goal
            else:
                self._scroll += (goal - self._scroll) * min(1.0, 0.45 * self._speed())
        target = self._cell_rect(self.cursor_row * self.columns + self.cursor_col)
        # x, y, width, height: in a free layout the corners take each tile's size
        goal = (float(target.x), float(target.y), float(target.w), float(target.h))
        if self._cursor_xy is None:
            self._cursor_xy = goal
        elif self._cursor_xy != goal:
            k = min(1.0, 0.45 * self._speed())
            moved = tuple(c + (g - c) * k for c, g in zip(self._cursor_xy, goal))
            self._cursor_xy = goal if all(abs(m - g) < 0.5 for m, g in zip(moved, goal)) else moved
        if self.index() != self._anim_index:
            self._anim_index = self.index()
            self._anim_start = self._tick
        key = (self.current_page, self.cursor_row, self.cursor_col, self.focus_visible(),
               tuple(int(v) for v in self._cursor_xy), self._slide_offset(), self._pop_step(),
               int(self._launch) if self._launch >= 0 else -1, self._bob(),
               tuple((c.disabled, len(c.pets)) for c in self.cards), self._anim_frame(self.current()),
               int(round(self._scroll)), self.decor_key(self._ms()) if self.decor_key else None)
        if key != self._render_key:
            self._render_key = key
            self.needs_redraw = True

    def _ms(self):
        """The grid's clock (ms), for the decor."""
        return self._tick * 1000 // max(1, constants.FRAME_RATE)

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
        if self._layout is not None:
            rect = self._layout[local].copy()
            if self._scroll_area is not None:
                rect.y -= int(round(self._scroll))
            return rect
        row, col = divmod(local, self.columns)
        x = self.PADDING + col * (self.cell_width + self.PADDING)
        y = self.PADDING + row * (self.cell_height + self.PADDING)
        return pygame.Rect(x, y, self.cell_width, self.cell_height)

    def card_rect(self, index):
        """Card *index*'s tile on screen (on the page shown), or None."""
        if not 0 <= index < len(self.items) or index // self.items_per_page != self.current_page:
            return None
        if not self._shown(index % self.items_per_page):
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

    def _draw_tile(self, canvas, palette, local, card, page_now, offset_x=0, pop=None, origin=(0, 0)):
        rect = self._cell_rect(local).move(offset_x + origin[0], origin[1])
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
        # The press (ui.press): a flash, once, and a swell
        phase = min(1.0, self._launch / self.LAUNCH_FRAMES) if launching else None
        swell = press.swell(phase, self.tile_swell)
        plate_rect = rect.inflate(2 * swell, 2 * swell)
        if card.plate is None:
            canvas.blit(self._plate(plate_rect.w, plate_rect.h, colors), plate_rect.topleft)
        elif card.plate:
            canvas.blit(card.plate(plate_rect.w, plate_rect.h, lit, launching), plate_rect.topleft)
        flash = press.flash(phase)
        frame = self._anim_frame(card) if under else None
        art = self._art(card, under, card.disabled is not None, flash, swell, frame)
        if art is not None and card.art_box:
            canvas.blit(art, (rect.x + (rect.w - art.get_width()) // 2, rect.y + (rect.h - art.get_height()) // 2))
        elif art is not None:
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
        if self.underlay is not None:
            canvas.blit(self.underlay, (0, 0))
        if self.decor is not None:
            self.decor(canvas, 0, self._ms())
        canvas.set_clip(self._tile_clip())
        start = page * self.items_per_page
        for local, item in enumerate(self.items[start:start + self.items_per_page]):
            self._draw_tile(canvas, palette, local, item.data, page_now=cursor and page == self.current_page)
        canvas.set_clip(None)
        return canvas

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        w, h = self._size()
        self._rim = None
        if not self.manager:
            return pixel_art.upscale(pygame.Surface((w, h)), scale)
        palette = scene_palette(self.manager.theme, self.manager.get_theme_colors())
        # The tiles on a canvas OVERHANG wider all round: a lifted (or
        # swelling) tile and the cursor's corners reach past the grid's edge
        # (a tile along it lost its top row and its corners, owner
        # 2026-11-18). Inside the grid it is drawn as before; what reaches
        # past it is drawn as the rim (draw), keyed.
        o = self.OVERHANG
        big = pygame.Surface((w + 2 * o, h + 2 * o))
        big.fill(KEY)
        big.set_colorkey(KEY)
        canvas = big.subsurface((o, o, w, h))
        # Over the scene's backdrop where it has one (ui.scene_backdrop): the
        # canvas keyed, its background the backdrop's own piece
        ground = scene_backdrop.area(self)
        if ground is None:
            canvas.fill(palette["background"])
        if self.underlay is not None:
            canvas.blit(self.underlay, (0, 0))
        offset = self._slide_offset()
        if offset and self._previous is not None:
            # The page before slides out as this one slides in.
            canvas.blit(self._previous[1], (offset - self._slide_dir * w, 0))
        if self.decor is not None:
            self.decor(canvas, offset, self._ms())
        clip = self._tile_clip()
        big.set_clip(clip.move(o, o) if clip is not None else None)
        start = self.current_page * self.items_per_page
        pop_step = self._pop_step()
        for local, item in enumerate(self.items[start:start + self.items_per_page]):
            # Popping in, one after another, when the menu opens
            t = (pop_step - local) / self.POP_FRAMES
            pop = int(round(10 * (1 - _ease(t)))) if t < 1 else None
            if t <= 0:
                continue
            self._draw_tile(big, palette, local, item.data, page_now=True, offset_x=offset, pop=pop,
                            origin=(o, o))
        # Which page: a pip each, the one shown lit
        pages = self.get_total_pages()
        if pages > 1 and self.on_turn is None:
            gap = 9
            x0 = w // 2 - ((pages - 1) * gap + 7) // 2
            for page in range(pages):
                lit_pip = page == self.current_page
                canvas.fill(palette["highlight"] if lit_pip else palette["panel_light"],
                            (x0 + page * gap + (0 if lit_pip else 2), h - 4, 7 if lit_pip else 3, 3))
        # The cursor's corners, sliding from tile to tile
        if self._cursor_xy is not None and self.current() is not None and self._launch < 0 \
                and (self.focus_visible() or runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE):
            x, y = int(self._cursor_xy[0]) + offset + o, int(self._cursor_xy[1]) - 1 - self._bob() + o
            cw, ch = int(round(self._cursor_xy[2])), int(round(self._cursor_xy[3]))
            color = palette["highlight"]
            arm = 6
            for cx, cy, sx, sy in ((x - 1, y - 1, 1, 1), (x + cw, y - 1, -1, 1),
                                   (x - 1, y + ch, 1, -1), (x + cw, y + ch, -1, -1)):
                big.fill(color, (min(cx, cx + sx * arm), cy, arm + 1, 1))
                big.fill(color, (cx, min(cy, cy + sy * arm), 1, arm + 1))
        big.set_clip(None)
        self.needs_redraw = False
        scaled_big = pixel_art.upscale(big, scale)
        scaled_big.set_colorkey(KEY)
        s = o * scale
        self._rim = scaled_big
        scaled = scaled_big.subsurface((s, s, w * scale, h * scale))
        if ground is not None and ground.get_size() == scaled.get_size():
            ground.blit(scaled, (0, 0))
            return ground
        scaled = scaled.copy()
        scaled.set_colorkey(None)
        return scaled

    def draw(self, surface, ui_local=False):
        """The grid, then its rim: what reaches past its edge (render)."""
        UIComponent.draw(self, surface, ui_local)
        rim = self._rim
        if rim is None or not self.visible:
            return
        if ui_local and self.manager:
            x, y = self.rect.x - self.manager.ui_offset_x, self.rect.y - self.manager.ui_offset_y
        else:
            x, y = self.rect.topleft
        s = self.OVERHANG * (self.manager.ui_scale if self.manager else 1)
        rw, rh = rim.get_size()
        for area in ((0, 0, rw, s), (0, rh - s, rw, s), (0, s, s, rh - 2 * s), (rw - s, s, s, rh - 2 * s)):
            surface.blit(rim, (x - s + area[0], y - s + area[1]), area)
