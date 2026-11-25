"""
Item List - the vertical list of items: the inventory, the module shop and
armor evolution. Reworked for UI rework 3.0 (2026-11-07); the interface the
scenes use is unchanged (set_items, items, selected_index, set_selected_index,
on_item_activated(item, index, use_immediately), amount_cuts, an item's
amount_text).

Drawn in the scene palette's colours, every part at a whole scale. Each row is
an amount block, a chevron pointing at the item, and an item block with the
notch it fits in, both bevelled (pixel_art.bevel_shape); then the item's art
in a square box (pixel_art.fit_icon: a whole multiple of the art's own pixel
grid, 16 px art and more filling the box, smaller art a proportional share)
and its name on one or two lines (a longer one scrolls while its row is
selected). The selected row is lit: its amount block filled, its item block
edged in the title colour, its art hopping when chosen.

A larger screen shows more rows rather than the same three bigger (owner,
2026-11-07): ``DENSITY`` gives, per UI scale, the unit the frames and text are
drawn at and the art's box, both whole and growing slower than the screen.
The frames and text are laid out on a canvas of the list's size in units and
scaled by the unit; the art is drawn afterwards at screen size.

Opt-ins (the inventory uses them all):
    set_filters(filters, item_filter, key)
        a column of tabs on the left, one per filter (key, icon, description);
        ``item_filter(item, key)`` says whether a filter shows an item. A tab
        with nothing to show is dimmed and skipped.
    use_label, item_has_use, item_usable
        a USE chip on the selected row for the pointer: a tap on it uses the
        item (on_item_activated with use_immediately). No chip for an item
        ``item_has_use(item)`` says cannot be used here at all (a battle
        item); dimmed while ``item_usable(item)`` is False. A, or a second tap
        on the row without a chip, uses the item as before.
    item_dimmed
        ``item_dimmed(item)`` True dims a row (nobody can take the item now);
        call refresh() when the answer may have changed.
    on_selection_changed_callback(item, index)
    filter_callback(key)

Input: UP and DOWN move through the rows (and through the tabs); LEFT goes to
the tabs, RIGHT or A back to the rows; past the first or last row the focus
leaves the list (UIManager). The pointer taps tabs, rows and USE, drags the
rows (they settle on a row), turns the wheel or taps the scrollbar's track to
page. Animations (30 fps on the Pi Zero 2W): rows slide in on a filter change,
eased scrolling, the chosen item's hop and bob, the chip sliding in and
pressing, the active tab reaching out. The list is a dynamic component drawn
opaque, rendered again only when something in it moved.
"""
import pygame

from ui.components.base_list import BaseList
from ui.components.component import UIComponent
from ui.components import frame_button
from ui.scene_palette import scene_palette, dim
from ui.ui_constants import TEXT_FONT, BLACK
from ui import pixel_art, scene_backdrop
from ui import press
from utils.asset_utils import base_font
from core import runtime_globals
from core import constants
from utils.inventory_utils import get_inventory_value

WHITE = (255, 255, 255)
#: The canvas's colour key over a scene's backdrop
KEY = (255, 0, 255)

#: (id of the item's art, box) -> (art, fitted)
_icon_cache = {}

#: The infinity sign of the endless default items, as pixels (ProggySmall
#: draws it in half pixels).
_INFINITY = (
    ".##...##.",
    "#..#.#..#",
    "#...#...#",
    "#..#.#..#",
    ".##...##.",
)


def item_icon(surface, box):
    """An item's art at the list's size (pixel_art.fit_icon), cached."""
    if surface is None:
        return None
    key = (id(surface), box)
    cached = _icon_cache.get(key)
    if cached is not None and cached[0] is surface:
        return cached[1]
    fitted = pixel_art.fit_icon(surface, box)
    if len(_icon_cache) > 512:
        _icon_cache.clear()
    _icon_cache[key] = (surface, fitted)
    return fitted


def _ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) * (1 - t)


class ItemList(BaseList):
    #: UI scale -> (unit, art box): the frames and text drawn at *unit* screen
    #: px a pixel, the art in a box of *art box* screen px. Both whole, both
    #: slower than the screen: 3 rows at 240x240, 5 at 480, 4 at 720 (larger
    #: art), 5 at 960. The boxes stay multiples of 48, where 16 px art (3x3
    #: blocks) and the iC's 24 px art (2x2) both stay whole. Beyond the
    #: table: unit (s + 2) // 2, box 48 * ((s + 1) // 2).
    DENSITY = {1: (1, 48), 2: (2, 48), 3: (2, 96), 4: (3, 96)}
    #: Between rows
    ROW_GAP = 3
    #: Depth of the amount block's point and the item block's notch
    CUT = 6
    #: The rows' outer corners, cut (owner, 2026-11-10: the list was "a little
    #: too bland ... less blocky"), like the training menu's tiles
    CHAMFER = 4
    #: The well the art sits in: its margin inside the art's box, its corners
    WELL_MARGIN, WELL_CUT = 2, 5
    #: The cursor's corners round the row in focus (the training menu's):
    #: their arms; they slide from row to row and breathe a pixel
    CURSOR_ARM = 7
    #: Between the amount block and the item block
    BLOCK_GAP = 2
    #: Filter tabs: width, height, gap; how far the active one reaches
    #: toward the rows; the gap from the tabs to the rows
    TAB_W, TAB_H, TAB_GAP = 22, 24, 2
    TAB_CUT = 4
    TAB_TONGUE = 2
    TABS_GAP = 4
    #: The scrollbar's width and its gap to the rows
    BAR_W, BAR_GAP = 3, 2
    #: The USE chip's width
    USE_W = 32
    #: The chip at a unit of 1 (240x240, 320x240): (width, height) in units,
    #: bigger for a finger or a mouse there (owner, 2026-11-24: "Use button
    #: should be a little bigger on smaller resolutions"); taller by repeating
    #: the frame's plain rows, so the art stays whole. Its tap reaches a few
    #: pixels round it (USE_REACH)
    USE_BIG = {1: (40, 29)}
    USE_REACH = 3
    #: The art's left margin in the item block, and art to name
    ART_X = 3
    NAME_GAP = 5
    #: Rows sliding in on a filter change: distance, frames, frames between rows
    SLIDE_PX, SLIDE_FRAMES, SLIDE_STAGGER = 28, 6, 2
    #: The chosen item's hop (pixels up, frame by frame)
    HOP = (1, 2, 3, 3, 2, 1)
    #: Frames of the USE chip sliding in and being pressed
    CHIP_FRAMES, PRESS_FRAMES = 4, press.FRAMES
    #: A name too long for two lines scrolls after this many frames, a pixel
    #: every MARQUEE_STEP frames
    MARQUEE_DELAY, MARQUEE_STEP, MARQUEE_GAP = 30, 2, 24

    def __init__(self, x, y, width, height, on_item_activated=None):
        """Initialize the item list with vertical orientation"""
        super().__init__(x, y, width, height, orientation="vertical")
        self.on_item_activated_callback = on_item_activated
        self.on_selection_changed_callback = None
        #: The amount block's width in 8 px steps (a shop's prices need more)
        self.amount_cuts = 3
        self.empty_text = "No items"

        # Filters (set_filters)
        self.all_items = []
        self.filters = []
        self.item_filter = None
        self.filter_key = None
        self.filter_callback = None
        self._counts = {}
        self.tab_focus = False
        self.tab_cursor = 0
        self.hover_tab = -1

        # USE chip
        self.use_label = None
        self.item_has_use = None
        self.item_usable = None
        self.item_dimmed = None
        self.hover_use = False
        self._dim_cache = {}

        # Scrolling, in units
        self.scroll = 0.0
        self.scroll_target = 0.0
        self._drag_last = None

        # Animation
        self.is_dynamic = True
        self._tick = 0
        self._slide_start = -100
        self._hop_start = -100
        self._chip_start = -100
        self._press_start = -100
        self._tab_start = -100
        self._marquee_start = 0
        self._cursor_y = None           # the cursor's corners, sliding (units, content)
        self._render_key = None
        self._text_cache = {}
        self._layout_cache = {}
        self._tinted = {}

    # ------------------------------------------------------------ items
    def set_items(self, items):
        """Set the items (all of them; a filter shows its share)."""
        keep = self.selected_item()
        self.all_items = list(items)
        self._counts = {}
        self._dim_cache = {}
        if self.filters and self.item_filter:
            for key, _icon, _description in self.filters:
                self._counts[key] = sum(1 for it in self.all_items if self.item_filter(it, key))
        self._apply_filter(keep)

    def _apply_filter(self, keep=None):
        if self.filters and self.item_filter and self.filter_key is not None:
            self.items = [it for it in self.all_items if self.item_filter(it, self.filter_key)]
        else:
            self.items = list(self.all_items)
        index = next((i for i, it in enumerate(self.items) if it is keep), 0)
        self.selected_index = self.active_index = index if self.items else -1
        self.mouse_over_index = -1
        self.scroll = self.scroll_target = 0.0
        self._ensure_row_visible(self.selected_index, instant=True)
        self._marquee_start = self._tick
        self.needs_redraw = True

    def selected_item(self):
        if 0 <= self.selected_index < len(self.items):
            return self.items[self.selected_index]
        return None

    def select_item(self, predicate):
        """Select the first item for which *predicate* holds; True if found."""
        for i, it in enumerate(self.items):
            if predicate(it):
                self.set_selected_index(i, instant_scroll=True)
                return True
        return False

    def refresh(self):
        """Ask item_dimmed and item_usable again (the Digimon chosen changed)."""
        self._dim_cache = {}
        self._render_key = None
        self.needs_redraw = True

    def set_selected_index(self, index, instant_scroll=False):
        """Select *index* (clamped), scrolling to it."""
        if not self.items:
            self.selected_index = self.active_index = -1
            return
        index = max(0, min(index, len(self.items) - 1))
        changed = index != self.selected_index
        self.selected_index = self.active_index = index
        self._ensure_row_visible(index, instant=instant_scroll)
        if changed:
            self._chosen(announce=False)
        self.needs_redraw = True

    # ------------------------------------------------------------ filters
    def set_filters(self, filters, item_filter, key=None):
        """Tabs for *filters* [(key, icon, description)], *item_filter(item,
        key)* deciding what each shows; *key* the one shown (the first by
        default)."""
        self.filters = list(filters or [])
        self.item_filter = item_filter
        keys = [f[0] for f in self.filters]
        self.filter_key = key if key in keys else (keys[0] if keys else None)
        self.tab_cursor = keys.index(self.filter_key) if self.filter_key in keys else 0
        self.set_items(self.all_items)

    def filter_count(self, key):
        return self._counts.get(key, 0)

    def set_filter(self, key, sound=True):
        """Show filter *key*: its rows slide in, the first one chosen."""
        keys = [f[0] for f in self.filters]
        if key not in keys:
            return False
        self.tab_cursor = keys.index(key)
        if key == self.filter_key:
            return True
        if sound:
            runtime_globals.game_sound.play("menu")
        self.filter_key = key
        self._apply_filter()
        self._slide_start = self._tick
        self._tab_start = self._tick
        if self.filter_callback:
            self.filter_callback(key)
        self._chosen(announce=True)
        return True

    def step_filter(self, step):
        """The next filter with items in direction *step* (L/R, the tabs'
        UP/DOWN); False when there is none."""
        keys = [f[0] for f in self.filters]
        if not keys:
            return False
        i = keys.index(self.filter_key) if self.filter_key in keys else 0
        j = i + step
        while 0 <= j < len(keys):
            if self.filter_count(keys[j]) > 0:
                return self.set_filter(keys[j])
            j += step
        return False

    # ------------------------------------------------------------ geometry (units)
    def density(self):
        """(unit, art box in screen px) for the UI scale (``DENSITY``)."""
        scale = self.manager.ui_scale if self.manager else 1
        if scale in self.DENSITY:
            return self.DENSITY[scale]
        return (scale + 2) // 2, 48 * ((scale + 1) // 2)

    def _unit(self):
        return self.density()[0]

    def _box(self):
        """The art's box in units (rounded up: the art may take any size now
        that it scales smoothly where a whole factor does not fit)."""
        unit, box = self.density()
        return -(-box // unit)

    def _size(self):
        """The list's size in units."""
        if self.manager and self.base_rect:
            unit = self._unit()
            return self.rect.width // unit, self.rect.height // unit
        base = self.base_rect if self.base_rect else self.rect
        return base.width, base.height

    def _row_h(self):
        return self._box() + 2

    def _pitch(self):
        return self._row_h() + self.ROW_GAP

    def _rows_x(self):
        return self.TAB_W + self.TABS_GAP if self.filters else 0

    def _bar_x(self):
        return self._size()[0] - self.BAR_W

    def _rows_w(self):
        return self._bar_x() - self.BAR_GAP - self._rows_x()

    def _amount_w(self):
        return 8 * self.amount_cuts + 4

    def _max_scroll(self):
        content = len(self.items) * self._pitch() - self.ROW_GAP
        return max(0, content - self._size()[1])

    def _ensure_row_visible(self, index, instant=False):
        if index < 0:
            return
        top = index * self._pitch()
        bottom = top + self._row_h()
        height = self._size()[1]
        target = self.scroll_target
        if top < target:
            target = top
        elif bottom > target + height:
            target = bottom - height
        self.scroll_target = float(max(0, min(target, self._max_scroll())))
        if instant:
            self.scroll = self.scroll_target

    def ensure_visible(self, index):
        self._ensure_row_visible(index)

    def get_visible_item_count(self):
        return max(1, (self._size()[1] + self.ROW_GAP) // self._pitch())

    def _tab_rect(self, k):
        return pygame.Rect(0, k * (self.TAB_H + self.TAB_GAP), self.TAB_W, self.TAB_H)

    def _row_rect(self, i):
        y = i * self._pitch() - int(round(self.scroll))
        return pygame.Rect(self._rows_x(), y, self._rows_w(), self._row_h())

    def _use_size(self):
        """The USE chip's (width, height) in units at this screen's unit."""
        return self.USE_BIG.get(self._unit(), (self.USE_W, frame_button.HEIGHT))

    def _use_rect(self, row):
        """The USE chip on *row* (a row rect)."""
        w, h = self._use_size()
        x = row.right - 3 - w
        y = row.y + (row.height - h) // 2
        return pygame.Rect(x, y, w, h)

    @staticmethod
    def _tall(picture, height):
        """The frame button's *picture* made *height* high: its plain rows
        above and below the label repeated (whole pixels)."""
        h = picture.get_height()
        extra = height - h
        if extra <= 0:
            return picture
        w = picture.get_width()
        top, bottom = extra // 2, extra - extra // 2
        out = pygame.Surface((w, height), pygame.SRCALPHA)
        out.blit(picture, (0, 0), (0, 0, w, 5))
        for k in range(top):
            out.blit(picture, (0, 5 + k), (0, 4, w, 1))
        out.blit(picture, (0, 5 + top), (0, 5, w, h - 10))
        for k in range(bottom):
            out.blit(picture, (0, h - 5 + top + k), (0, h - 6, w, 1))
        out.blit(picture, (0, height - 5), (0, h - 5, w, 5))
        return out

    def _shows_chip(self, index):
        """Whether row *index* shows USE: the chosen row of an item that can
        be used here at all."""
        return (bool(self.use_label) and index == self.selected_index
                and 0 <= index < len(self.items) and self._states(self.items[index])[2])

    def _to_screen(self, local):
        unit = self._unit()
        return pygame.Rect(self.rect.x + local.x * unit, self.rect.y + local.y * unit,
                           local.width * unit, local.height * unit)

    def use_chip_rect(self):
        """The selected row's USE chip on screen (where a tap uses the item),
        or None without a chip."""
        if not self._shows_chip(self.selected_index):
            return None
        return self._to_screen(self._use_rect(self._row_rect(self.selected_index)))

    def _local(self, pos):
        unit = self._unit()
        return ((pos[0] - self.rect.x) // unit, (pos[1] - self.rect.y) // unit)

    def _hit(self, pos):
        """("tab", k), ("bar", y), ("use", i), ("row", i) or None for the
        screen position *pos*."""
        lx, ly = self._local(pos)
        width, height = self._size()
        if not (0 <= lx < width and 0 <= ly < height):
            return None
        if self.filters and lx < self.TAB_W + self.TAB_TONGUE:
            for k in range(len(self.filters)):
                if self._tab_rect(k).collidepoint(lx, ly):
                    return ("tab", k)
            return None
        if lx >= self._bar_x() - self.BAR_GAP and self._max_scroll() > 0:
            return ("bar", ly)
        if self._rows_x() <= lx < self._bar_x() - self.BAR_GAP:
            i = int((ly + round(self.scroll)) // self._pitch())
            if 0 <= i < len(self.items) and self._row_rect(i).collidepoint(lx, ly):
                row = self._row_rect(i)
                reach = self._use_rect(row).inflate(2 * self.USE_REACH, 2 * self.USE_REACH).clip(row)
                if self._shows_chip(i) and reach.collidepoint(lx, ly):
                    return ("use", i)
                return ("row", i)
        return None

    # ------------------------------------------------------------ choosing
    def _chosen(self, announce=True):
        """The selection moved: hop, chip, marquee; tell the scene."""
        self._hop_start = self._tick
        self._chip_start = self._tick
        self._marquee_start = self._tick
        self.needs_redraw = True
        if announce and self.on_selection_changed_callback:
            item = self.selected_item()
            self.on_selection_changed_callback(item, self.selected_index)

    def _move(self, step):
        """UP/DOWN in the rows; False at the end (the focus moves on)."""
        index = self.selected_index + step
        if not self.items or not 0 <= index < len(self.items):
            return False
        self.selected_index = self.active_index = index
        if self.manager:
            self.manager.keyboard_navigation_mode = True
            self.manager.last_keyboard_action_time = pygame.time.get_ticks()
        self._ensure_row_visible(index)
        runtime_globals.game_sound.play("menu")
        self._chosen()
        return True

    def select_previous(self):
        self._move(-1)

    def select_next(self):
        self._move(1)

    def _use(self, index=None):
        """Use the selected item (A, the USE chip)."""
        index = self.selected_index if index is None else index
        if not 0 <= index < len(self.items):
            return False
        self._press_start = self._tick
        self.needs_redraw = True
        if self.on_item_activated_callback:
            item = self.items[index]

            def use():
                self.on_item_activated_callback(item, index, use_immediately=True)
            # The use comes when the press is over (ui.press): using an item
            # often leaves the scene, and the press would never be seen
            chip = self.use_chip_rect() if index == self.selected_index else None
            if chip is None or not press.running(self.manager):
                use()
            elif not press.play(self.manager, chip, callback=use, sound="menu"):
                pass                   # that chip's press is still showing: one use a press
        return True

    def activate_current_item(self):
        self._use()

    def scroll_by_items(self, count):
        """The wheel and the scrollbar: move the view *count* rows."""
        target = self.scroll_target + count * self._pitch()
        target = max(0, min(target, self._max_scroll()))
        if target == self.scroll_target:
            return False
        self.scroll_target = float(target)
        self.needs_redraw = True
        return True

    # ------------------------------------------------------------ input
    def _wheel_elsewhere(self):
        """The pointer is over another component that scrolls (the Digimon
        strip under the list): the wheel is that one's."""
        try:
            pos = runtime_globals.game_input.get_mouse_position()
        except AttributeError:
            return False
        if not pos or self.rect.collidepoint(pos) or not self.manager:
            return False
        return any(c is not self and getattr(c, "visible", False) and hasattr(c, "handle_scroll")
                   and c.rect.collidepoint(pos) for c in self.manager.components)

    def handle_scroll(self, event):
        if not self.items or not isinstance(event, tuple) or len(event) != 2:
            return False
        if self._wheel_elsewhere():
            return False
        event_type, data = event
        if event_type != "SCROLL" or not data:
            return False
        step = {"UP": -1, "DOWN": 1}.get(data.get("direction"))
        if step is None:
            return False
        if self.scroll_by_items(step):
            runtime_globals.game_sound.play("menu")
        return True

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type == "SCROLL":
            return self.handle_scroll(event)
        if event_type == "MOUSE_MOTION":
            if data and "pos" in data:
                return self.handle_mouse_motion(data["pos"])
            return False
        if event_type == "LCLICK":
            if data and "pos" in data and self.rect.collidepoint(data["pos"]):
                return self.handle_mouse_click(data["pos"], event_type)
            return False
        if not self.focused:
            return False

        if self.tab_focus and self.filters:
            if event_type in ("UP", "DOWN"):
                return self.step_filter(-1 if event_type == "UP" else 1)
            if event_type in ("RIGHT", "A"):
                self.tab_focus = False
                runtime_globals.game_sound.play("menu")
                self.needs_redraw = True
                return True
            if event_type == "LEFT":
                return True
            return False

        if event_type in ("UP", "DOWN"):
            return self._move(-1 if event_type == "UP" else 1)
        if event_type == "LEFT" and self.filters:
            self.tab_focus = True
            keys = [f[0] for f in self.filters]
            self.tab_cursor = keys.index(self.filter_key) if self.filter_key in keys else 0
            runtime_globals.game_sound.play("menu")
            self.needs_redraw = True
            return True
        if event_type in ("A", "ENTER"):
            return self._use()
        return False

    def handle_mouse_motion(self, pos):
        if hasattr(runtime_globals.game_input, 'is_dragging') and runtime_globals.game_input.is_dragging():
            return False
        hit = self._hit(pos) if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE else None
        hover = (hit[1] if hit and hit[0] in ("row", "use") else -1,
                 hit[1] if hit and hit[0] == "tab" else -1,
                 bool(hit and hit[0] == "use"))
        if hover != (self.mouse_over_index, self.hover_tab, self.hover_use):
            self.mouse_over_index, self.hover_tab, self.hover_use = hover
            self.needs_redraw = True
        return hit is not None

    def _handle_mouse_hover(self):
        """BaseList's per-frame hover: the motion events do it here."""

    def handle_mouse_click(self, pos, button="LCLICK"):
        if button != "LCLICK":
            return False
        hit = self._hit(pos)
        if hit is None:
            return self.rect.collidepoint(pos)
        self.tab_focus = False
        kind, value = hit
        if kind == "tab":
            key = self.filters[value][0]
            if self.filter_count(key) <= 0:
                runtime_globals.game_sound.play("cancel")
            elif key != self.filter_key:
                self.set_filter(key)
            return True
        if kind == "bar":
            thumb = self._thumb()
            if thumb:
                step = -self.get_visible_item_count() if value < thumb[0] else self.get_visible_item_count()
                if self.scroll_by_items(step):
                    runtime_globals.game_sound.play("menu")
            return True
        if kind == "use":
            return self._use(value)
        # A row: the first tap chooses it; without a USE chip a second one
        # uses it, as it always did.
        if value != self.selected_index:
            self.selected_index = self.active_index = value
            self._ensure_row_visible(value)
            runtime_globals.game_sound.play("menu")
            self._chosen()
            if self.on_item_activated_callback and not self.use_label:
                self.on_item_activated_callback(self.items[value], value, use_immediately=False)
        elif not self.use_label:
            self._use(value)
        else:
            self._hop_start = self._tick
            self.needs_redraw = True
        return True

    def handle_drag(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if runtime_globals.INPUT_MODE not in (runtime_globals.MOUSE_MODE, runtime_globals.TOUCH_MODE):
            return False
        scale = self._unit()
        if event_type == "DRAG_START":
            pos = data.get("pos") if data else None
            if pos and self.rect.collidepoint(pos) and self._local(pos)[0] >= self._rows_x():
                self.dragging = True
                self.drag_start_pos = pos
                self.drag_start_scroll = self.scroll
                self._drag_last = (pos[1], self._tick, 0.0)
                return True
            return False
        if event_type == "DRAG_MOTION" and self.dragging:
            pos = data.get("pos") if data else None
            if not pos:
                return True
            target = self.drag_start_scroll + (self.drag_start_pos[1] - pos[1]) / scale
            target = max(0.0, min(float(self._max_scroll()), target))
            last_y, last_tick, _ = self._drag_last
            frames = max(1, self._tick - last_tick)
            self._drag_last = (pos[1], self._tick, (last_y - pos[1]) / scale / frames)
            self.scroll = self.scroll_target = target
            self.needs_redraw = True
            return True
        if event_type == "DRAG_END" and self.dragging:
            self.dragging = False
            # A flick carries on a little; the view settles on a row.
            velocity = self._drag_last[2] if self._drag_last else 0.0
            target = self.scroll + velocity * 4
            pitch = self._pitch()
            target = round(target / pitch) * pitch
            self.scroll_target = float(max(0, min(target, self._max_scroll())))
            self.needs_redraw = True
            return True
        return False

    def on_focus_gained(self):
        self.tab_focus = False
        self.needs_redraw = True

    def on_focus_lost(self):
        self.tab_focus = False
        self.needs_redraw = True

    @property
    def description(self):
        """What the description bar says while the list has the focus."""
        if self.tab_focus and self.filters and 0 <= self.tab_cursor < len(self.filters):
            key, _icon, text = self.filters[self.tab_cursor]
            count = self.filter_count(key)
            return f"{text} ({count})" if count else f"{text}: none"
        item = self.selected_item()
        if item is None:
            return self.empty_text
        return getattr(item.game_item, "description", "") or item.game_item.name

    def get_focused_sub_rect(self):
        if self.tab_focus and self.filters:
            return self._to_screen(self._tab_rect(self.tab_cursor))
        if self.selected_item() is not None:
            return self._to_screen(self._row_rect(self.selected_index))
        return self.rect

    def get_mouse_sub_rect(self, mouse_pos):
        base = self.base_rect if self.base_rect else self.rect
        if base.collidepoint(mouse_pos):
            return self.rect
        return None

    # ------------------------------------------------------------ animation
    def update(self):
        UIComponent.update(self)
        self._tick += 1
        if not self.dragging and self.scroll != self.scroll_target:
            gap = self.scroll_target - self.scroll
            self.scroll = self.scroll_target if abs(gap) < 0.6 else self.scroll + gap * 0.4
        row = self._cursor_row()
        if row < 0:
            self._cursor_y = None
        else:
            goal = float(row * self._pitch())
            if self._cursor_y is None:
                self._cursor_y = goal
            elif self._cursor_y != goal:
                y = self._cursor_y + (goal - self._cursor_y) * 0.45
                self._cursor_y = goal if abs(y - goal) < 0.5 else y
        key = self._state_key()
        if key != self._render_key:
            self._render_key = key
            self.needs_redraw = True

    def _since(self, start):
        return self._tick - start

    def _cursor_row(self):
        """The row the cursor's corners frame: the one in focus, or the one
        under the mouse; -1 for none."""
        if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE and 0 <= self.mouse_over_index < len(self.items):
            return self.mouse_over_index
        if self.focus_visible() and not self.tab_focus and 0 <= self.selected_index < len(self.items):
            return self.selected_index
        return -1

    def _cursor_breath(self):
        """The corners drawn a pixel in, every other half second."""
        return (self._tick // max(1, constants.FRAME_RATE // 2)) % 2

    def _slide_dx(self, j):
        """The j-th row shown sliding in after a filter change."""
        t = (self._since(self._slide_start) - j * self.SLIDE_STAGGER) / self.SLIDE_FRAMES
        if t >= 1:
            return 0
        return int(round(self.SLIDE_PX * (1 - _ease_out(t))))

    def _hop_dy(self):
        t = self._since(self._hop_start)
        if 0 <= t < len(self.HOP):
            return -self.HOP[t]
        # A slow bob while chosen: a pixel up every other half second.
        return -1 if (t // max(1, constants.FRAME_RATE // 2)) % 2 else 0

    def _chip_dx(self):
        t = self._since(self._chip_start) / self.CHIP_FRAMES
        return 0 if t >= 1 else int(round(10 * (1 - _ease_out(t))))

    def _pressed(self):
        """Whether USE was just pressed (it stays lit; ui.press shows the press)."""
        return 0 <= self._since(self._press_start) < self.PRESS_FRAMES

    def press_rect(self, pos=None):
        """ui.press: A (or a tap on it) presses the chosen row's USE chip; a
        tab, the tab; a row without a chip, the row. A tap that only chooses
        a row presses nothing."""
        chip = self.use_chip_rect()
        if pos is None:
            return chip or self.get_focused_sub_rect()
        hit = self._hit(pos)
        if hit and hit[0] == "use":
            return chip
        if hit and hit[0] == "tab":
            return self._to_screen(self._tab_rect(hit[1]))
        return None

    def _tongue(self):
        t = self._since(self._tab_start)
        return min(self.TAB_TONGUE, max(0, t))

    def _marquee(self):
        t = self._since(self._marquee_start) - self.MARQUEE_DELAY
        return max(0, t // self.MARQUEE_STEP)

    def _state_key(self):
        visible = self.get_visible_item_count() + 1
        return (
            int(round(self.scroll)), self.selected_index, len(self.items), self.filter_key,
            self.focus_visible(), self.tab_focus, self.tab_cursor, self.mouse_over_index,
            self.hover_tab, self.hover_use,
            tuple(self._slide_dx(j) for j in range(visible)),
            self._hop_dy(), self._chip_dx(), self._pressed(), self._tongue(),
            self._marquee() if self._name_scrolls() else 0,
            None if self._cursor_y is None else int(self._cursor_y), self._cursor_breath(),
        )

    # ------------------------------------------------------------ drawing
    def _palette(self):
        return scene_palette(self.manager.theme, self.manager.get_theme_colors())

    def _text(self, text, color):
        key = (text, color)
        surface = self._text_cache.get(key)
        if surface is None:
            if len(self._text_cache) > 256:
                self._text_cache.clear()
            surface = base_font(TEXT_FONT, 16).render(text, False, color)
            self._text_cache[key] = surface
        return surface

    @staticmethod
    def _infinity(color):
        surface = pygame.Surface((len(_INFINITY[0]), len(_INFINITY)), pygame.SRCALPHA)
        for y, row in enumerate(_INFINITY):
            for x, ch in enumerate(row):
                if ch == "#":
                    surface.set_at((x, y), color)
        return surface

    def _amount_text(self, item):
        text = getattr(item, "amount_text", None)
        if text is not None:
            return str(text)
        amount = getattr(item, "quantity", 0)
        if not amount and hasattr(item, "id"):
            amount = get_inventory_value(item.id)
        if amount < 0:
            return None                     # endless: the infinity sign
        return f"{amount}x" if amount <= 99 else "99+"

    def _name_width(self, index):
        width = self._rows_w() - self._amount_w() - self.BLOCK_GAP - self.ART_X - self._box() \
            - self.NAME_GAP - 4
        if self._shows_chip(index):
            width -= self._use_size()[0] + 2
        return max(8, width)

    def _name_layout(self, name, width):
        """("one", text) when it fits, ("two", first, second) when two lines
        do, ("scroll", text) otherwise."""
        key = (name, width)
        layout = self._layout_cache.get(key)
        if layout is not None:
            return layout
        font = base_font(TEXT_FONT, 16)
        if font.size(name)[0] <= width:
            layout = ("one", name)
        else:
            words = name.split()
            best = None
            for k in range(1, len(words)):
                first, second = " ".join(words[:k]), " ".join(words[k:])
                widest = max(font.size(first)[0], font.size(second)[0])
                if widest <= width and (best is None or widest < best[0]):
                    best = (widest, first, second)
            layout = ("two", best[1], best[2]) if best else ("scroll", name)
        if len(self._layout_cache) > 512:
            self._layout_cache.clear()
        self._layout_cache[key] = layout
        return layout

    def _name_scrolls(self):
        item = self.selected_item()
        if item is None:
            return False
        name = getattr(item.game_item, "name", "") or ""
        return self._name_layout(name, self._name_width(self.selected_index))[0] == "scroll"

    def _states(self, item):
        """(dimmed, usable, has a use here) of *item*, asked once until
        refresh()."""
        key = id(item)
        states = self._dim_cache.get(key)
        if states is None:
            states = (bool(self.item_dimmed(item)) if self.item_dimmed else False,
                      bool(self.item_usable(item)) if self.item_usable else True,
                      bool(self.item_has_use(item)) if self.item_has_use else True)
            self._dim_cache[key] = states
        return states

    def _is_dimmed(self, item):
        return self._states(item)[0]

    def _is_usable(self, item):
        return self._states(item)[1]

    def _row_colors(self, index, item, palette):
        """((amount line, light, fill, shadow), amount text colour,
        (item line, light, fill, shadow), name colour, art brightness)."""
        line, light, fill, shadow = palette["line"], palette["panel_light"], palette["panel"], palette["panel_shadow"]
        selected = index == self.selected_index
        dimmed = self._is_dimmed(item)
        lit = (selected and self.focus_visible() and not self.tab_focus) \
            or (index == self.mouse_over_index and runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE)
        amount = (line, light, fill, shadow)
        amount_text = palette["title"]
        block = (line, light, fill, shadow)
        name = palette["text"]
        if selected:
            lit_fill = palette["line"]
            amount = (lit_fill, dim(lit_fill, 0.3, WHITE), lit_fill, dim(lit_fill, 0.45, BLACK))
            amount_text = palette["background"]
            block = (palette["title"], dim(light, 0.25, palette["title"]), dim(fill, 0.15, palette["title"]), shadow)
            name = palette["title"]
        if dimmed:
            name = dim(name, 0.5, palette["panel"])
            if not selected:
                amount_text = dim(amount_text, 0.5, palette["panel"])
        if lit and not selected:
            name = palette["highlight"]
        brightness = 130 if dimmed else 255
        return amount, amount_text, block, name, brightness

    def _block(self, kind, width, colors):
        key = (kind, width, self._row_h(), colors)
        surface = self._text_cache.get(key)
        if surface is None:
            if kind == "amount":
                surface = pixel_art.bevel_shape(width, self._row_h(), colors, left="point", right="point",
                                                cut=(self.CHAMFER, self.CUT))
            elif kind == "item":
                surface = pixel_art.bevel_shape(width, self._row_h(), colors, left="notch", right="point",
                                                cut=(self.CUT, self.CHAMFER))
            elif kind == "well":
                surface = pixel_art.bevel_shape(width, width, colors, left="point", right="point",
                                                cut=self.WELL_CUT)
            else:
                surface = pixel_art.bevel_shape(width, self.TAB_H, colors, right="point", cut=self.TAB_CUT,
                                                left="point")
            self._text_cache[key] = surface
        return surface

    def _art_x(self):
        """The art box's left edge in a row (units)."""
        return self._amount_w() + self.BLOCK_GAP + self.ART_X

    def _art(self, item, brightness):
        """The item's art at screen size (darkened for a dimmed row), cached."""
        icon = item_icon(getattr(item, "icon", None), self.density()[1])
        if icon is None or brightness >= 255:
            return icon
        key = (id(icon), brightness)
        cached = self._tinted.get(key)
        if cached is None or cached[0] is not icon:
            if len(self._tinted) > 128:
                self._tinted.clear()
            cached = (icon, pixel_art.tint(icon, (brightness, brightness, brightness)))
            self._tinted[key] = cached
        return cached[1]

    def _draw_art(self, surface, placed, clip):
        """The art of the rows *placed* [(index, x, y) in units] on the
        screen-size *surface*, within *clip* (screen px)."""
        unit, box = self.density()
        surface.set_clip(clip)
        for index, x, y in placed:
            item = self.items[index]
            art = self._art(item, 130 if self._is_dimmed(item) else 255)
            if art is None:
                continue
            dy = self._hop_dy() * unit if index == self.selected_index else 0
            surface.blit(art, ((x + self._art_x()) * unit + (box - art.get_width()) // 2,
                               (y + 1) * unit + (box - art.get_height()) // 2 + dy))
        surface.set_clip(None)

    def _draw_row(self, canvas, index, item, x, y, palette):
        amount_colors, amount_color, block_colors, name_color, brightness = \
            self._row_colors(index, item, palette)
        selected = index == self.selected_index
        amount_w = self._amount_w()
        block_x = amount_w + self.BLOCK_GAP - self.CUT
        block_w = self._rows_w() - block_x
        canvas.blit(self._block("amount", amount_w, amount_colors), (x, y))
        canvas.blit(self._block("item", block_w, block_colors), (x + block_x, y))

        # The amount, centred left of the point
        middle = y + self._row_h() // 2
        text = self._amount_text(item)
        center = x + (amount_w - self.CUT) // 2 + 1
        if text is None:
            sign = self._infinity(amount_color)
            canvas.blit(sign, (center - sign.get_width() // 2, middle - sign.get_height() // 2))
        else:
            surface = self._text(text, amount_color)
            ink = pixel_art.ink_rect(surface)
            canvas.blit(surface, (center - ink.width // 2 - ink.x, middle - ink.height // 2 - ink.y))

        # The art is drawn at screen size afterwards (_draw_art), in a well
        # sunk into the block (dark above and to the left, light below)
        art_x = x + self._art_x()
        _line, light, fill, shadow = block_colors
        well = self._box() - 2 * self.WELL_MARGIN
        floor = dim(fill, 0.45, palette["background"])
        canvas.blit(self._block("well", well, (shadow, dim(shadow, 0.35, palette["background"]), floor, light)),
                    (art_x + self.WELL_MARGIN, y + 1 + self.WELL_MARGIN))

        # The name
        name = getattr(getattr(item, "game_item", None), "name", "") or ""
        name_x = art_x + self._box() + self.NAME_GAP
        width = self._name_width(index)
        layout = self._name_layout(name, width)
        if layout[0] == "two":
            first, second = self._text(layout[1], name_color), self._text(layout[2], name_color)
            line_h = base_font(TEXT_FONT, 16).get_linesize()
            top = middle - line_h
            canvas.blit(first, (name_x, top))
            canvas.blit(second, (name_x, top + line_h + 1))
        else:
            surface = self._text(layout[1], name_color)
            ink = pixel_art.ink_rect(surface)
            top = middle - ink.height // 2 - ink.y
            if layout[0] == "scroll":
                clip = canvas.get_clip()
                canvas.set_clip(pygame.Rect(name_x, y, width, self._row_h()).clip(clip))
                offset = 0
                if selected:
                    span = surface.get_width() + self.MARQUEE_GAP
                    offset = self._marquee() % span
                    canvas.blit(surface, (name_x - offset + span, top))
                canvas.blit(surface, (name_x - offset, top))
                canvas.set_clip(clip)
            else:
                canvas.blit(surface, (name_x, top))

        # USE on the chosen row
        if self._shows_chip(index):
            chip = self._use_rect(pygame.Rect(x, y, self._rows_w(), self._row_h()))
            usable = self._is_usable(item)
            picture = frame_button.compose(
                palette, chip.width, self.use_label, label_role="title",
                lit=self.hover_use or self._pressed(), enabled=usable, centered=True)
            if picture is not None:
                picture = self._tall(picture, chip.height)
                canvas.blit(picture, (chip.x + self._chip_dx(), chip.y))

    def _draw_tabs(self, canvas, palette):
        line, light, fill, shadow = palette["line"], palette["panel_light"], palette["panel"], palette["panel_shadow"]
        for k, (key, icon_name, _text) in enumerate(self.filters):
            rect = self._tab_rect(k)
            active = key == self.filter_key
            empty = self.filter_count(key) <= 0
            cursor = (self.tab_focus and self.focus_visible() and k == self.tab_cursor) \
                or (k == self.hover_tab and runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE)
            colors = (line, light, fill, shadow)
            icon_color = palette["icon"]
            width = rect.width
            if active:
                lit_fill = palette["line"]
                colors = (lit_fill, dim(lit_fill, 0.3, WHITE), lit_fill, dim(lit_fill, 0.45, BLACK))
                icon_color = palette["background"]
                width += self._tongue()
            elif empty:
                colors = (dim(line, 0.6, palette["panel"]), light, fill, shadow)
                icon_color = dim(palette["icon"], 0.6, palette["panel"])
            if cursor:
                colors = (palette["highlight"],) + colors[1:]
                if not active:
                    icon_color = palette["highlight"]
            canvas.blit(self._block("tab", width, colors), rect.topleft)
            icon = pixel_art.base_sprite(icon_name) if icon_name else None
            if icon is not None:
                icon = pixel_art.recolor(icon, {palette["icon"][0]: icon_color})
                canvas.blit(icon, (rect.x + (rect.width - icon.get_width()) // 2,
                                   rect.y + (rect.height - icon.get_height()) // 2))

    def _draw_cursor(self, canvas, palette, rows):
        """The cursor's corners round the row in focus (or under the
        mouse), as the training menu's tiles have them: they slide from row
        to row and breathe a pixel."""
        if self._cursor_y is None or not self.items:
            return
        breath = self._cursor_breath()
        x = rows.x + breath
        y = int(round(self._cursor_y)) - int(round(self.scroll)) + breath
        w, h = rows.width - 2 * breath, self._row_h() - 2 * breath
        color = palette["highlight"]
        arm = self.CURSOR_ARM
        for cx, cy, sx, sy in ((x, y, 1, 1), (x + w - 1, y, -1, 1),
                               (x, y + h - 1, 1, -1), (x + w - 1, y + h - 1, -1, -1)):
            canvas.fill(color, (min(cx, cx + sx * (arm - 1)), cy, arm, 1))
            canvas.fill(color, (cx, min(cy, cy + sy * (arm - 1)), 1, arm))

    def _thumb(self):
        """(top, height) of the scrollbar's thumb, or None."""
        maximum = self._max_scroll()
        if maximum <= 0:
            return None
        height = self._size()[1]
        content = maximum + height
        size = max(8, height * height // content)
        top = int(round((height - size) * self.scroll / maximum))
        return top, size

    def render(self):
        """The frames and text on a canvas in units, scaled by the unit; then
        the art at screen size over it."""
        unit = self._unit()
        width, height = self._size()
        if not self.manager:
            return pygame.Surface((self.rect.width, self.rect.height))
        palette = self._palette()
        # Over the scene's backdrop where it has one (ui.scene_backdrop): the
        # canvas keyed, its background the backdrop's own piece
        ground = scene_backdrop.area(self)
        canvas = pygame.Surface((width, height))
        canvas.fill(KEY if ground is not None else palette["background"])

        if self.filters:
            self._draw_tabs(canvas, palette)

        rows = pygame.Rect(self._rows_x(), 0, self._rows_w(), height)
        placed = []
        canvas.set_clip(rows)
        if self.items:
            pitch = self._pitch()
            first = max(0, int(self.scroll // pitch))
            last = min(len(self.items), first + self.get_visible_item_count() + 2)
            for j, i in enumerate(range(first, last)):
                row = self._row_rect(i)
                if row.bottom < 0 or row.top >= height:
                    continue
                x = row.x + self._slide_dx(j)
                self._draw_row(canvas, i, self.items[i], x, row.y, palette)
                placed.append((i, x, row.y))
        else:
            text = self._text(self.empty_text, dim(palette["text"], 0.4, palette["background"]))
            ink = pixel_art.ink_rect(text)
            canvas.blit(text, (rows.centerx - ink.width // 2 - ink.x, rows.centery - ink.height // 2 - ink.y))
        self._draw_cursor(canvas, palette, rows)
        canvas.set_clip(None)

        thumb = self._thumb()
        if thumb:
            bar_x = self._bar_x()
            canvas.fill(palette["panel_shadow"], (bar_x, 0, self.BAR_W, height))
            canvas.fill(palette["line"], (bar_x, thumb[0], self.BAR_W, thumb[1]))

        scaled = pixel_art.upscale(canvas, unit)
        if ground is not None:
            scaled.set_colorkey(KEY)
            ground.blit(scaled, (0, 0))
            scaled = ground
        elif scaled.get_size() != self.rect.size:
            # The list's size is not a whole number of units: the rest stays
            # background.
            surface = pygame.Surface(self.rect.size)
            surface.fill(palette["background"])
            surface.blit(scaled, (0, 0))
            scaled = surface
        self._draw_art(scaled, placed, pygame.Rect(rows.x * unit, 0, rows.width * unit, height * unit))
        self.needs_redraw = False
        return scaled

    # BaseList's own drawing is not used.
    def _render_to_cache(self):
        return self.render()

    def _draw_items(self, surface):
        pass
