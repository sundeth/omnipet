"""
Tutorial Dialog - the tutorial's words (UI rework 3.0, 2026-11-29; before 1.1
a round-cornered box drawn at the screen's scale, its text fading in and out).

A plate in the frame's look (library_kit.plate: cut corners, the theme's panel
colours from ui.scene_palette, its rim in the theme colour), along the bottom
of the 240 square (on a scene's description bar, which stays whole and
readable: ``bottom``) or along its top, the width of the frame's content (4 px
from the edges). Drawn at 1x in the UI font and scaled whole.

    the words      light; a *word* (or *several words*) between asterisks in
                   the frame's bright yellow
    arriving       the plate rises from its edge of the screen (IN), then its
                   lines come in turn, each sliding a few pixels into place:
                   the reworked scenes' standard motion (tiles pop in, rows
                   slide in)
    waiting        a small arrow in the plate's last row, in the title colour,
                   bobs a pixel twice a second: A, a click or a tap reads on
                   (anywhere but the SKIP plate). A press while the lines
                   arrive shows them all at once. B does nothing, not even a
                   sound (owner, 2026-12-01; it read on until then)
    reading on     the arrow takes ui.press's press (white, swelling, 0.2 s),
                   then the next message's lines arrive on the same plate, or
                   the plate goes back off the screen (OUT)

The plate is as tall as the longest of its messages (two lines at least), so
it keeps its size while they follow one another. Its last row leaves room at
the right for the tutorial's SKIP plate (``corner``): SceneTutorial puts SKIP
there while the dialog shows. A message may be a callable, read when it is
shown (words that depend on the input mode).

It answers its presses itself (SceneTutorial.plays_own_input_sounds while it
shows): "menu" when one reads on or shows the lines, "cancel" for one that
comes while the arrow's press shows or the plate goes, nothing for B.
"""

import pygame

from core import constants
from ui import library_kit as kit
from ui import pixel_art, press
from ui.components.component import UIComponent
from ui.scene_palette import TITLE_COLORS, scene_palette
from ui.ui_constants import TEXT_FONT
from utils.asset_utils import base_font

#: The plate: its width and its gap to the 240 square's edge (1x)
WIDTH = 232
EDGE = 4
#: Inside the plate: the words' margins, the line pitch, the fewest lines
PAD_X = 7
PAD_TOP = 6
PAD_BOTTOM = 6
LINE = 11
MIN_LINES = 2
#: The words, and the *marked* ones
INK = (236, 236, 230)
EMPHASIS = TITLE_COLORS["YELLOW_BRIGHT"]
#: The arrow that waits for a press: its size, and the room left of SKIP
MARK_W, MARK_H = 5, 3
MARK_GAP = 4
#: Seconds: the plate arriving, its first line starting, the next lines
#: after it, one line's slide (and its pixels), the plate leaving
IN = 0.22
LINES_FROM = 0.12
STAGGER = 0.06
LINE_IN = 0.16
LINE_SLIDE = 6
OUT = 0.15
#: The arrow's bob: one up and down, seconds
BOB_SECONDS = 1.0


def _font():
    return base_font(TEXT_FONT, 16)


def _cap():
    """(top of the capitals in a rendered line, their height)."""
    ink = pixel_art.ink_rect(_font().render("A", False, (255, 255, 255)))
    return ink.y, ink.h


def tokens(message):
    """*message* as its words, each [(text, marked)]: what stands between
    two asterisks is marked, across spaces too ("*no effort*") and up to
    the punctuation after it ("*Status*:")."""
    out, marked = [], False
    for raw in str(message).split():
        word, text = [], ""
        for ch in raw:
            if ch == "*":
                if text:
                    word.append((text, marked))
                    text = ""
                marked = not marked
            else:
                text += ch
        if text:
            word.append((text, marked))
        if word:
            out.append(word)
    return out


def _plain(word):
    return "".join(text for text, _m in word)


def _width(words):
    return _font().size(" ".join(_plain(w) for w in words))[0] if words else 0


def wrap(message, width):
    """The lines of *message* ([(word, marked)] each) within *width* (1x)."""
    lines, line = [], []
    for token in tokens(message):
        if line and _width(line + [token]) > width:
            lines.append(line)
            line = [token]
        else:
            line.append(token)
    if line:
        lines.append(line)
    return lines


def layout(messages, width, last_width, fewest=MIN_LINES):
    """The plate's rows and each message's lines: the longest message sets
    the rows; a message that fills them keeps its last within *last_width*
    (the room SKIP leaves), else every message gets a row more."""
    pages = [wrap(m, width) for m in messages]
    rows = max([fewest] + [len(p) for p in pages])
    while True:
        tight = [p for p in pages if len(p) == rows and _width(p[-1]) > last_width]
        if not tight:
            return rows, pages
        for p in tight:
            last = p.pop()
            head, tail = [], list(last)
            while tail and _width(head + [tail[0]]) <= last_width:
                head.append(tail.pop(0))
            if not head:
                head, tail = [tail.pop(0)], tail
            p.append(head)
            if tail:
                p.append(tail)
        rows = max(rows, max(len(p) for p in pages))


class TutorialDialog(UIComponent):
    """The professor's words (see the module's note)."""

    # Dialog states (VISIBLE is not used since 1.1; kept for old callers)
    STATE_HIDDEN = 0
    STATE_FADE_IN = 1        # arriving: the plate, then the lines in turn
    STATE_VISIBLE = 2
    STATE_FADE_OUT = 3       # read on: the arrow's press
    STATE_WAITING = 4        # waiting for A, a click or a tap
    STATE_LEAVING = 5        # the plate going

    def __init__(self, x=EDGE, y=None, width=WIDTH, height=None, use_screen_coords=False, anchor=None):
        """*anchor* "bottom" (default) or "top": the edge of the 240 square
        it stands on. (*x*, *y*, *width*, *height* are the 1.0 box's: a *y*
        in the square's upper half means the top; the rest is laid out.)"""
        if anchor is None:
            anchor = "top" if y is not None and y < 120 else "bottom"
        self.anchor = anchor
        #: Where a bottom dialog's plate ends (base y): the screen's edge, or
        #: just above a scene's description bar (SceneTutorial sets it)
        self.bottom = 240 - EDGE
        super().__init__(EDGE, self._y_for(MIN_LINES), WIDTH, self._height(MIN_LINES))
        self.use_screen_coordinates = False
        self.state = self.STATE_HIDDEN
        self.messages = []          # what is still to come
        self.current_message = ""
        self.on_complete = None
        #: () -> (width, height) of what sits in the last row's right end (SKIP)
        self.corner_size = None
        self.rows = MIN_LINES
        self._pages = []
        self._lines = []
        self._reserve = 0
        self._first = False         # this message brings the plate in
        self.t = 0.0
        self._tick = 0
        self._picture = None
        self._picture_key = None
        self.focusable = False
        self.is_dynamic = True
        # 1.0 names some callers still read
        self.alpha = 255
        self.fade_counter = 0

    # ------------------------------------------------------------ geometry
    @staticmethod
    def _height(rows):
        return PAD_TOP + (rows - 1) * LINE + _cap()[1] + PAD_BOTTOM

    def _y_for(self, rows):
        bottom = getattr(self, "bottom", 240 - EDGE)
        return EDGE if self.anchor == "top" else bottom - self._height(rows)

    def _relayout(self, messages):
        if self.corner_size is not None:
            reserve = self.corner_size()[0] + MARK_W + 2 * MARK_GAP
        else:
            reserve = MARK_W + MARK_GAP
        self._reserve = reserve
        width = WIDTH - 2 * PAD_X
        self.rows, self._pages = layout(messages, width, width - reserve + PAD_X - EDGE)
        height = self._height(self.rows)
        y = self._y_for(self.rows)
        if self.base_rect is not None:
            if (self.base_rect.y, self.base_rect.h) != (y, height):
                self.set_position(EDGE, y)
                self.set_size(WIDTH, height)
        else:
            self.rect = pygame.Rect(EDGE, y, WIDTH, height)

    def _offset(self):
        """How far the plate is from its place (1x), toward its edge."""
        travel = self._height(self.rows) + (EDGE if self.anchor == "top" else 240 - self.bottom)
        if self.state == self.STATE_FADE_IN and self._first:
            away = 1 - kit.ease(self.t / IN)
        elif self.state == self.STATE_LEAVING:
            away = kit.ease(self.t / OUT)
        else:
            away = 0.0
        shift = int(round(travel * away))
        return shift if self.anchor == "bottom" else -shift

    def _row_top(self, row):
        """The top of row *row*'s capitals in the plate (1x)."""
        return PAD_TOP + row * LINE

    def corner(self, width, height=13):
        """Where a plate *width* x *height* goes in the last row's right end
        (base 240 coordinates, the plate at rest: SKIP keeps still while the
        plate comes and goes under it), or None when the dialog does not
        show or is going."""
        if not self.is_active() or self.state == self.STATE_LEAVING:
            return None
        base = self.base_rect or self.rect
        cap = _cap()[1]
        y = base.y + self._row_top(self.rows - 1) + (cap - height) // 2
        return (base.right - EDGE - width, y)

    # ------------------------------------------------------------ showing
    def show_message(self, message, on_complete=None):
        """One message; *on_complete* once it is read."""
        self.show_messages([message], on_complete)

    def show_messages(self, messages: list, on_complete=None):
        """Messages one after another on one plate; *on_complete* once the
        last is read and the plate has gone."""
        resolved = [m() if callable(m) else str(m) for m in messages]
        self.messages = list(resolved)
        self.on_complete = on_complete
        self._relayout(resolved)
        self._first = self.state in (self.STATE_HIDDEN, self.STATE_LEAVING)
        self._start_next_message()

    def _start_next_message(self):
        if self.messages:
            index = len(self._pages) - len(self.messages)
            self.current_message = self.messages.pop(0)
            self._lines = self._pages[index] if 0 <= index < len(self._pages) else wrap(self.current_message, 200)
            self.state = self.STATE_FADE_IN
            self.t = 0.0
            self.needs_redraw = True
        else:
            self.state = self.STATE_LEAVING
            self.t = 0.0
            self.needs_redraw = True

    def _finish(self):
        self.state = self.STATE_HIDDEN
        self.needs_redraw = True
        if self.on_complete:
            callback, self.on_complete = self.on_complete, None
            callback()

    def _arrived_at(self):
        """Seconds into arriving when the last line is in place."""
        start = LINES_FROM if self._first else 0.0
        return start + max(0, len(self._lines) - 1) * STAGGER + LINE_IN

    def read_on(self):
        """The press on the arrow, then the next message (or the plate goes)."""
        if self.state != self.STATE_WAITING:
            return
        from core import runtime_globals
        if getattr(runtime_globals, "game_sound", None):
            runtime_globals.game_sound.play("menu")
        self.state = self.STATE_FADE_OUT
        self.t = 0.0
        self.needs_redraw = True

    def skip(self):
        """Arriving: every line at once. Waiting: read on."""
        if self.state == self.STATE_WAITING:
            self.state = self.STATE_FADE_OUT
            self.t = 0.0
            self.needs_redraw = True
        elif self.state == self.STATE_FADE_IN:
            self._first = False
            self.state = self.STATE_WAITING
            self.needs_redraw = True

    # ------------------------------------------------------------ each frame
    def update(self):
        super().update()
        if self.state == self.STATE_HIDDEN:
            return
        self._tick += 1
        self.t += 1.0 / max(1, constants.FRAME_RATE)
        if self.state == self.STATE_FADE_IN:
            if self.t >= self._arrived_at():
                self._first = False
                self.state = self.STATE_WAITING
        elif self.state == self.STATE_FADE_OUT:
            if self.t >= press.SECONDS:
                self._start_next_message()
        elif self.state == self.STATE_LEAVING:
            if self.t >= OUT:
                self._finish()

    def handle_event(self, event) -> bool:
        """A, a click or a tap: read on (or, while the lines arrive, show
        them all). B: taken, and nothing happens, not even a sound (owner,
        2026-12-01). True for those while the dialog shows: they never reach
        the scene behind it."""
        if self.state == self.STATE_HIDDEN or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, _data = event
        if event_type == "B":
            return True
        if event_type not in ("A", "LCLICK"):
            return False
        if self.state == self.STATE_WAITING:
            self.read_on()
        elif self.state == self.STATE_FADE_IN:
            self.skip()
            self._sound("menu")
        else:
            self._sound("cancel")                   # the arrow's press, or the plate going
        return True

    @staticmethod
    def _sound(name):
        from core import runtime_globals
        if getattr(runtime_globals, "game_sound", None):
            runtime_globals.game_sound.play(name)

    # ------------------------------------------------------------ drawing
    def _bob(self):
        frames = max(2, int(BOB_SECONDS * constants.FRAME_RATE))
        return 1 if self._tick % frames < frames // 2 else 0

    def _state_key(self):
        """What the picture shows: changes every frame only while it moves."""
        if self.state == self.STATE_FADE_IN:
            return ("in", self.current_message, round(self.t, 3), self._first)
        if self.state == self.STATE_WAITING:
            return ("wait", self.current_message, self._bob())
        if self.state == self.STATE_FADE_OUT:
            return ("press", self.current_message, press.stepped(self.t, press.SECONDS))
        return ("leave", self.current_message)

    def _palette(self):
        return scene_palette(self.manager.theme, self.manager.get_theme_colors())

    def _draw_line(self, canvas, words, x, y):
        font = _font()
        cap_y = _cap()[0]
        space = font.size(" ")[0]
        for word in words:
            for text, marked in word:
                canvas.blit(font.render(text, False, EMPHASIS if marked else INK), (x, y - cap_y))
                x += font.size(text)[0]
            x += space

    def _mark(self, color):
        mark = pygame.Surface((MARK_W, MARK_H), pygame.SRCALPHA)
        for row in range(MARK_H):
            mark.fill(color, (row, row, MARK_W - 2 * row, 1))
        return mark

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager:
            return pixel_art.upscale(canvas, scale)
        P = self._palette()
        kit.plate(canvas, (0, 0) + tuple(base.size), P)
        arriving = self.state == self.STATE_FADE_IN
        start = LINES_FROM if self._first else 0.0
        for i, words in enumerate(self._lines):
            slide = 0
            if arriving:
                k = kit.ease((self.t - start - i * STAGGER) / LINE_IN)
                if k <= 0:
                    continue
                slide = int(round((1 - k) * LINE_SLIDE))
            self._draw_line(canvas, words, PAD_X + slide, self._row_top(i))
        if self.state in (self.STATE_WAITING, self.STATE_FADE_OUT):
            x = base.w - EDGE - self._reserve + MARK_GAP
            if self.corner_size is None:
                x = base.w - PAD_X - MARK_W
            y = self._row_top(self.rows - 1) + (_cap()[1] - MARK_H) // 2
            if self.state == self.STATE_WAITING:
                canvas.blit(self._mark(P["title"]), (x, y + self._bob()))
            else:
                value = press.stepped(self.t, press.SECONDS)
                mark = self._mark(press.WHITE if press.flash(value) else P["title"])
                big = press.swollen(mark, value, amount=1)
                canvas.blit(big, (x - (big.get_width() - MARK_W) // 2, y - (big.get_height() - MARK_H) // 2))
        return pixel_art.upscale(canvas, scale)

    def draw(self, surface, ui_local=False):
        if self.state == self.STATE_HIDDEN or not self.manager:
            return
        key = self._state_key() + (self.manager.theme, self.manager.ui_scale, self.rows)
        if key != self._picture_key or self._picture is None or self.needs_redraw:
            self._picture = self.render()
            self._picture_key = key
            self.needs_redraw = False
        manager = self.manager
        square = pygame.Rect(manager.ui_offset_x, manager.ui_offset_y, manager.ui_width, manager.ui_height)
        previous = surface.get_clip()
        surface.set_clip(square.clip(previous) if previous else square)
        surface.blit(self._picture, (self.rect.x, self.rect.y + self._offset() * manager.ui_scale))
        surface.set_clip(previous)
        # 1.0's name for what was drawn last
        self.cached_surface = self._picture

    # ------------------------------------------------------------ asking
    def line_rects(self):
        """Where the current message's lines are on the screen, in place
        (what SKIP must leave clear)."""
        if not self.is_active() or self.manager is None:
            return []
        scale = self.manager.ui_scale or 1
        cap_h = _cap()[1]
        out = []
        for i, words in enumerate(self._lines):
            w = _width(words)
            if w <= 0:
                continue
            out.append(pygame.Rect(self.rect.x + PAD_X * scale, self.rect.y + self._row_top(i) * scale,
                                   w * scale, cap_h * scale))
        return out

    def is_active(self) -> bool:
        """Whether the dialog shows (arriving, waiting or going)."""
        return self.state != self.STATE_HIDDEN

    def is_waiting(self) -> bool:
        """Whether it waits for the player to read on."""
        return self.state == self.STATE_WAITING
