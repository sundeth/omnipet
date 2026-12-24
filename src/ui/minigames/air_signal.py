"""The Digivice Burst's Air Signal: a hand waved over the light while a
shadow crosses the middle of the screen.

**On the device** (the owner's recordings, 2026-12-02: utilities/IC/burst
minigame/, one video a result, 0.mp4-14.mp4; read dot by dot in
docs/minigames.md, "Air Signal") the Burst's light sensor is pointed at a
light and a hand waved over it. Its 32 x 24 dots:

  * **the top**: two still pictures in the corners (left, rays of light;
    right, the hand over the sensor) and, at the centre, the answer to each
    wave, shown for a moment: "OK" for a point, a bar for a wave in the light
    (silent);
  * **the field**: dark pillars (the "shadows") hanging from row 8, moving
    left to right at a steady 5.4 dots a second. Always the same stream:
    eight pillars, the first wide (8-10 dots), the last narrow (3-4), the
    light between them 3-5 dots (``STREAM``, measured at the middle in
    12.mp4). A wave while a pillar covers the middle scores;
  * **the band**: the bottom seven rows, dark, holding the meter: fifteen
    bars, the centre one (2 dots wide) lit from the start, then one a point
    from the middle out, right first: right, left, right, left... (heights
    ``BAR_HEIGHTS``, 7 a side). The band inverts (light, the bars dark)
    while the count is exactly 8. A point sounds a rising run (1st-8th),
    from the 9th a held chord;
  * **the end**: once the last pillar has passed the middle the play is
    over, unless the count is 8 or more: then the hand waves freely a moment
    longer (``TAIL_MS``) and every wave scores (how the owner reached 14).
    The result stands: 0-3 nothing, 4-8 Aura, 9-11 Burst Evolution 1,
    12-14 Burst Evolution 2, 15 the F-Burst (the Full Burst and an Aura;
    utils.burst_utils). Fourteen points light the meter's fourteen bars; at
    15 they all take the F-Burst's colour (ours: the device's 15 is unfilmed).

**In a battle** (owner, 2026-12-02) a prompt comes first (``prompt``): a
block (the hand over the sensor) starts the Air Signal; A, or nothing for
``PROMPT_MS``, skips it, and the battle charges as usual (the iC's RPM).
``skipped`` tells the battle which. How long the device waits is unread
(ASSUMED 3 s).

The stream's pillars give at most 13 points (``per_shadow``: a pillar of w
dots takes (w + 2) // 4); the 14th and 15th need the free waving. That cap
and the least time between two points (``MIN_GAP_MS``) are ASSUMED from the
recordings (a fast hand scored twice in a wide pillar, never in a narrow
one); the hand's lock after a wave in the light (``MISS_LOCK_MS``) is ours,
so that pressing a button nonstop does not play itself.

**Here** the hand is a wave: A, a click or a tap; SHAKE (the Pi's
accelerometer, Android's) or Y (the keyboard's shake); WAVE (Android's
light sensor: a hand over the phone's top shades it,
input_manager.want_light). At the prompt A skips, so the block is Y, a
shake, a shadow on the sensor, or a click or tap anywhere but SKIP. B or the
SKIP button skips in play too (in a battle: nothing is spent, the RPM
follows; training's EXIT is its own).

**The look**: the device's dot screen on the iC's LCD (ui.minigames.rpm's
motif) in the Burst's own colours (``BURST_TONES``: warm light, violet
darkness, gold rays; the iC's minigames share the navy and pale blue) at its
own pitch (7.5 layout pixels a dot), drawn solid: a dot fills its
whole cell, so the pillars, the band and the bars are plain shapes and the
pictures plain pixel art (no gaps between dots: a checkered grid is never
used, owner 2026-12-02); violet bands above and below it hold ours: the middle's two marks (lit
while a pillar covers it, Flashy on), the button that plays, SKIP. The meter's
bars wear their outcome's colour (nothing, Aura, Burst Evolution 1 and 2).
Flashy on adds the pillar over the middle lit, sparks from a new bar and a
ring where a click lands; off, the device's screen alone.

Drawn at 1x on the 240x240 layout and scaled whole (UIManager.ui_scale and
its offset): the still screen, the band per count and the field's dots are
pictures made once a size; a frame is a few blits. Flash rule: an answer
holds at least 0.2 s and so does the blank between two (``Marks``); pillars
change a column no faster than every 3 dots (0.55 s); the band's inversion
lasts until the next point, 0.25 s or more.
"""
import math

import pygame

from core import runtime_globals
from ui import pixel_art
from ui.fx_settings import flashy
from ui.minigames.count_bar import (
    Layer, PressFx, keyed, mix, prompt_pictures, prompt_text, screen_rect,
)
from ui.minigames.rpm import AMBER, DEEP, ORANGE, WHITE, paint_lcd
from utils import burst_utils

# ---------------------------------------------------------------- the device
COLS, ROWS = 32, 24
#: Layout pixels a dot (the iC's pitch: rpm.DEVICE_SCALE) and row 0's top
PITCH = 7.5
SCREEN_TOP = 30
#: The middle the hand reads, the pillars' rows, the band's rows
MIDDLE_COLS = (15, 16)
FIELD_ROWS = (8, 17)
BAND_ROWS = (17, 24)

#: Dots a second the pillars move, left to right (12.mp4: steady)
SPEED = 5.4
#: The first pillar's leading edge at the start (column): at the middle 0.55 s on
LEAD = 13
#: The stream: (pillar, the light after it) in dots, in the order they cross
#: the middle (12.mp4: 8, 3.4 | 10.2, 4.3 | 9.4, 4.6 | 5.7, 3.6 | 2.9, 3.4 |
#: 4.1, 3.6 | 3.9, 3.0 | 4.1; the first pillar's width read in 8.mp4)
STREAM = ((8, 3), (10, 4), (9, 5), (6, 4), (3, 3), (4, 4), (4, 3), (4, 0))

#: The phases (ms): a battle's prompt (ASSUMED: unread), the device's own
#: READY (a battle has none before it), the free waving at 8 or more, the
#: result standing
PROMPT_MS = 3000
READY_MS = 1500
TAIL_MS = 2500
SETTLE_MS = 2500
#: When the outcome's word shows, after play
WORD_AT_MS = 600
#: Scoring (ASSUMED): the least time between two points; the hand held in
#: the way after a wave in the light (ours)
MIN_GAP_MS = 250
MISS_LOCK_MS = 400
#: An answer (OK, the bar) shows this long; it and the blank after it hold
#: at least MARK_HOLD_MS (flash rule)
MARK_MS = 250
MARK_HOLD_MS = 200

#: The meter's bars from the middle out (dots tall), 7 a side; the centre's
CENTRE_HEIGHT = 2
BAR_HEIGHTS = (2, 3, 4, 5, 5, 6, 6)
#: The points that light a bar (the F-Burst's 15th recolours them all)
FULL_BARS = 2 * len(BAR_HEIGHTS)

#: The corner pictures (still): the light's rays (top left), the hand over
#: the sensor (top right, columns 24-31)
LEFT_ICON = (
    "############",
    "#..#..#..#..",
    "#.##.##.##..",
    "##.##.##.##.",
    "############",
)
RIGHT_ICON = (
    "########",
    ".####..#",
    "..###..#",
    ".####..#",
    "###....#",
    "...####.",
    "....###.",
    "......#.",
)
RIGHT_ICON_COL = 24
#: The answers, centred between the two pictures (columns 12-23, as the
#: device: 12.mp4): OK (columns 13-22, rows 0-3), the miss's bar (15-20)
OK_MARK = (
    "####..#..#",
    "#..#..#.#.",
    "#..#..##..",
    "####..#.##",
)
OK_COL = 13
MISS_MARK = ((15, 1, 6, 2),)           # (column, row, width, height)

# ---------------------------------------------------------------- colours
#: The Burst's own screen: the iC's LCD and its bands (rpm.paint_lcd), in
#: the Burst's colours, as it is all light and darkness: warm light, violet
#: darkness, gold rays (owner, 2026-12-02: "the IC ones share one and the
#: burst minigames could use a distinct one in the same motif as ic, but
#: distinct colors"; the Air Signal is the Burst's one, in battle and in
#: training)
CREAM, CREAM_LOW, CREAM_GRID = (255, 243, 222), (247, 225, 198), (240, 218, 192)
VIOLET, ORCHID, PLUM = (70, 26, 104), (150, 72, 176), (40, 12, 62)
GOLD = (236, 152, 20)
#: rpm.IC_TONES' order: the light, lower down, the faint dots, the bands, their edge
BURST_TONES = (CREAM, CREAM_LOW, CREAM_GRID, VIOLET, ORCHID)
#: The speed lines of training's attack screen
BURST_LINES = ((240, 214, 186), (232, 200, 170))
#: Dots on: the pillars, the band, the hand; the rays; the pillar over the middle
DOT_ON = VIOLET
RAYS = GOLD
LIT_PILLAR = (124, 58, 160)
OK_COLOR = DEEP
MISS_COLOR = PLUM
#: READY, and the word of a result that gives nothing
WORD_COLOR = ORCHID
#: A point's bar, by its outcome (on the dark band; deepened on the light one)
NOTHING_INK = CREAM
OUTCOME_COLORS = {burst_utils.NOTHING: NOTHING_INK, burst_utils.AURA: AMBER,
                  burst_utils.BURST_1: ORANGE, burst_utils.BURST_2: (235, 40, 40),
                  burst_utils.FULL_BURST: (236, 72, 170)}
#: The violet margins (layout y): above the screen, below it
TOP_MARGIN = 27
BOTTOM_MARGIN = 213
MARKER_DIM, MARKER_LIT = ORCHID, GOLD
#: The buttons in the bottom margin: the hand's, SKIP's (centres)
PROMPT_CENTER = (44, 226)
SKIP_CENTER = (196, 226)
#: The battle prompt's wait, a row of dots under AIR SIGNAL
PROMPT_ROW = 15


def block_text():
    """The block at a battle's prompt, as its button says it: TAP or CLICK
    for the pointer, else Y (the keyboard's shake; a shake or a shadow on
    the sensor works too)."""
    from ui.minigames.count_bar import pointer_mode
    if pointer_mode():
        return "TAP" if runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE else "CLICK"
    return "Y"


def dot_box(col, row):
    """Dot (*col*, *row*)'s cell on the 1x layout, whole (7 or 8 pixels a
    side): dots side by side join into solid shapes. Never a gap between
    them: that reads as a checkered grid (owner, 2026-12-02: "we dont use
    sprites like that")."""
    x0, x1 = round(col * PITCH), round((col + 1) * PITCH)
    y0, y1 = SCREEN_TOP + round(row * PITCH), SCREEN_TOP + round((row + 1) * PITCH)
    return pygame.Rect(x0, y0, x1 - x0, y1 - y0)


def row_y(row):
    return SCREEN_TOP + round(row * PITCH)


def col_x(col):
    return round(max(0, min(COLS, col)) * PITCH)


def per_shadow(width):
    """The points a pillar *width* dots wide can give (ASSUMED)."""
    return (int(width) + 2) // 4


def bar_column(k):
    """Point *k*'s bar (k >= 1), as (first column, width, height): odd points
    light the right side, even the left, from the middle out; 0 is the
    centre's."""
    if k <= 0:
        return MIDDLE_COLS[0], 2, CENTRE_HEIGHT
    k = min(k, FULL_BARS - k % 2)           # past the 14th: the last bar its side
    step = (k + 1) // 2
    height = BAR_HEIGHTS[step - 1]
    if k % 2:
        return MIDDLE_COLS[1] + 2 * step, 1, height
    return MIDDLE_COLS[0] - 2 * step, 1, height


def bar_color(k, light_band=False):
    """Point *k*'s bar colour (its outcome's); on the light band, deepened."""
    color = OUTCOME_COLORS[burst_utils.outcome(k)] if k > 0 else NOTHING_INK
    if light_band:
        return DOT_ON if color == NOTHING_INK else mix(color, PLUM, 0.35)
    return color


def bar_top(k):
    """The top centre of point *k*'s bar (layout): where its sparks start."""
    col, width, height = bar_column(k)
    x = (col_x(col) + col_x(col + width)) // 2
    return x, row_y(BAND_ROWS[1] - height)


# ---------------------------------------------------------------- pictures
_layers = {}


def _cached(key, build):
    picture = _layers.get(key)
    if picture is None:
        if len(_layers) > 40:
            _layers.clear()
        picture = _layers[key] = build()
    return picture


def _lcd():
    """The pale LCD at 1x, layout-sized (the band and the field are cut from it)."""
    def build():
        canvas = pygame.Surface((240, 240))
        paint_lcd(canvas, 0, 0, BURST_TONES)
        return canvas
    return _cached("air-lcd", build)


def _dots(canvas, bitmap, col, row, color, dx=0, dy=0):
    """*bitmap* ('#' on) as dots from (*col*, *row*), on a 1x *canvas* whose
    layout origin is (dx, dy)."""
    for j, line in enumerate(bitmap):
        for i, ch in enumerate(line):
            if ch == "#":
                canvas.fill(color, dot_box(col + i, row + j).move(dx, dy))


def _marker(canvas, x, y, down, color):
    """The middle's mark: a small triangle, pointing at the screen."""
    for k in range(5):
        w = 9 - 2 * k
        yy = y + (k if down else 4 - k)
        canvas.fill(color, (x - w // 2, yy, w, 1))


def backdrop(ui):
    """The still screen, once a size: the LCD, its violet margins with the
    middle's marks (unlit), the corner pictures."""
    width, height = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
    key = ("air-bg", width, height, ui.ui_scale, ui.ui_offset_x, ui.ui_offset_y)

    def build():
        layer = Layer(ui, width, height)
        canvas = layer.canvas
        L, T = layer.L, layer.T
        paint_lcd(canvas, L, T, BURST_TONES)
        W, H = canvas.get_size()
        canvas.fill(VIOLET, (0, 0, W, T + TOP_MARGIN - 1))
        canvas.fill(ORCHID, (0, T + TOP_MARGIN - 1, W, 1))
        canvas.fill(ORCHID, (0, T + BOTTOM_MARGIN, W, 1))
        canvas.fill(VIOLET, (0, T + BOTTOM_MARGIN + 1, W, H))
        _marker(canvas, L + 120, T + 19, True, MARKER_DIM)
        _marker(canvas, L + 120, T + BOTTOM_MARGIN + 4, False, MARKER_DIM)
        _dots(canvas, LEFT_ICON, 0, 0, RAYS, L, T)
        _dots(canvas, RIGHT_ICON, RIGHT_ICON_COL, 0, DOT_ON, L, T)
        return layer.finish()

    return _cached(key, build)


def band_picture(count, s):
    """The band at *s*, its meter showing *count*: dark with the lit bars,
    or light with dark bars at exactly 8 (the device's inversion); at 15
    every bar in the F-Burst's colour."""
    def build():
        top, bottom = row_y(BAND_ROWS[0]), row_y(BAND_ROWS[1])
        canvas = _lcd().subsurface((0, top, 240, bottom - top)).copy()
        light = count == burst_utils.INVERT_AT
        full = count > FULL_BARS
        lit = {}
        for k in range(min(count, FULL_BARS) + 1):
            col, width, height = bar_column(k)
            color = OUTCOME_COLORS[burst_utils.FULL_BURST] if full else bar_color(k, light)
            for c in range(col, col + width):
                for r in range(BAND_ROWS[1] - height, BAND_ROWS[1]):
                    lit[(c, r)] = color
        for r in range(*BAND_ROWS):
            for c in range(COLS):
                color = lit.get((c, r), None if light else DOT_ON)
                if color is not None:
                    canvas.fill(color, dot_box(c, r).move(0, -top))
        out = pixel_art.upscale(canvas, s)
        return out.convert() if pygame.display.get_surface() else out
    return _cached(("air-band", count, s), build)


def field_picture(color, s):
    """Every field dot on in *color* at *s*: a pillar is a cut of it."""
    def build():
        top, bottom = row_y(FIELD_ROWS[0]), row_y(FIELD_ROWS[1])
        canvas = _lcd().subsurface((0, top, 240, bottom - top)).copy()
        for r in range(*FIELD_ROWS):
            for c in range(COLS):
                canvas.fill(color, dot_box(c, r).move(0, -top))
        out = pixel_art.upscale(canvas, s)
        return out.convert() if pygame.display.get_surface() else out
    return _cached(("air-field", color, s), build)


def _mark_picture(kind, s):
    """An answer's dots (keyed): columns 13-22, rows 0-3."""
    def build():
        from ui.minigames.count_bar import KEY
        left, top = col_x(OK_COL), row_y(0)
        canvas = pygame.Surface((col_x(OK_COL + 10) - left, row_y(4) - top))
        canvas.fill(KEY)
        if kind == "ok":
            _dots(canvas, OK_MARK, OK_COL, 0, OK_COLOR, -left, -top)
        else:
            for col, row, w, h in MISS_MARK:
                _dots(canvas, ["#" * w] * h, col, row, MISS_COLOR, -left, -top)
        return keyed(canvas, s)
    return _cached(("air-mark", kind, s), build)


def _word(text, block, color):
    from ui.components.minigame_banners import render_word
    return render_word(text, block, (mix(color, WHITE, 0.55), color, mix(color, PLUM, 0.3)), PLUM)


def outcome_word(result):
    """The result's word: AURA, BURST 1, BURST 2, F-BURST (15), or the count."""
    outcome = burst_utils.outcome(result)
    if outcome == burst_utils.AURA:
        return "AURA"
    if outcome == burst_utils.BURST_1:
        return "BURST 1"
    if outcome == burst_utils.BURST_2:
        return "BURST 2"
    if outcome == burst_utils.FULL_BURST:
        return "F-BURST"
    return "%d" % result


def scenery(ui):
    """The Burst's LCD alone (training's attack plays on it): the RPM's
    scenery in the Burst's colours."""
    from ui.minigames.rpm import scenery as rpm_scenery
    return rpm_scenery(ui, BURST_TONES, BURST_LINES)


# ---------------------------------------------------------------- the play
class Shadow:
    """One pillar: its left column when the stream has not moved, its width
    in dots, the points it has given."""

    __slots__ = ("left0", "w", "points")

    def __init__(self, left0, w):
        self.left0, self.w, self.points = int(left0), int(w), 0

    def cols(self, shift):
        """The columns it covers after *shift* dots: [left, right)."""
        return self.left0 + shift, self.left0 + shift + self.w

    def covers(self, shift):
        left, right = self.cols(shift)
        return left <= MIDDLE_COLS[1] and right > MIDDLE_COLS[0]


def stream():
    """The device's stream, right to left from ``LEAD``."""
    shadows, right = [], LEAD
    for width, gap in STREAM:
        shadows.append(Shadow(right - width, width))
        right -= width + gap
    return shadows


class Marks:
    """The answer at the top centre: shown ``MARK_MS``; once on, it holds
    ``MARK_HOLD_MS`` before another replaces it, and so does the blank after
    it before the next shows (the flash rule). The same answer again keeps
    it on."""

    def __init__(self):
        self.kind, self.start, self.end, self.pending = None, -10_000, -10_000, None

    def add(self, kind, now):
        if kind == self.kind and now < self.end:
            self.end = now + MARK_MS
            return
        self.pending = kind
        self._step(now)

    def _step(self, now):
        if self.pending is None:
            return
        if now < self.end:
            if now - self.start < MARK_HOLD_MS:
                return
        elif now - self.end < MARK_HOLD_MS:
            return
        self.kind, self.start, self.end, self.pending = self.pending, now, now + MARK_MS, None

    def current(self, now):
        self._step(now)
        return self.kind if now < self.end else None


class AirSignal:
    """Wave (A, a click or a tap, SHAKE or Y, WAVE) while a pillar is over
    the middle; the result is the points scored (0-15), within *limit*.
    With *prompt* (a battle) a block must start it first."""

    #: The events that are a wave
    WAVES = ("A", "Y", "LCLICK", "SHAKE", "WAVE")
    #: The events that are a block at the prompt (A skips there; a click
    #: or tap is one unless it is on SKIP)
    BLOCKS = ("Y", "LCLICK", "SHAKE", "WAVE")

    def __init__(self, ui_manager, pet=None, limit=burst_utils.MAX_RESULT, own_ready=True, prompt=False):
        self.ui_manager = ui_manager
        self.pet = pet
        #: The best result the pet's BP can pay for (a battle) or 15
        self.limit = max(0, min(burst_utils.MAX_RESULT, int(limit)))
        #: A battle has no READY before it: the minigame shows its own
        self.own_ready = own_ready
        #: A battle's prompt before it: block to play, A or nothing skips
        self.prompt = prompt
        self.prompting = False
        self.prompt_ticks = None
        #: Training: its own EXIT and B; no SKIP here
        self.in_training = False
        self.result = 0
        self.skipped = False
        self.start_ticks = None
        self.shadows = stream()
        self.marks = Marks()
        self._last_score = -10_000
        self._locked_until = -10_000
        self._full_at = None
        self._word_sounded = False
        self._skip_rect = None
        self.fx = PressFx(73, ripple_color=GOLD)
        backdrop(ui_manager)

    # ------------------------------------------------------------ the clock
    def start(self):
        self.result = 0
        self.skipped = False
        self.start_ticks = pygame.time.get_ticks()
        self.prompting = bool(self.prompt)
        self.prompt_ticks = self.start_ticks
        self.shadows = stream()
        self.marks = Marks()
        self._last_score = -10_000
        self._locked_until = -10_000
        self._full_at = None
        self._word_sounded = False

    def _elapsed(self):
        if self.start_ticks is None:
            return 0
        return pygame.time.get_ticks() - self.start_ticks

    # ------------------------------------------------------------ the prompt
    def prompt_left_ms(self):
        """What is left of the prompt's wait (0 when none)."""
        if not self.prompting or self.prompt_ticks is None:
            return 0
        return max(0, PROMPT_MS - (pygame.time.get_ticks() - self.prompt_ticks))

    def block(self):
        """A block at the prompt: the Air Signal begins (its READY, then the
        stream)."""
        self.prompting = False
        self.start_ticks = pygame.time.get_ticks()
        runtime_globals.game_sound.play("ic_menu")

    def _ready_ms(self):
        return READY_MS if self.own_ready else 0

    def play_ms(self):
        """Time since play began (negative during READY)."""
        return self._elapsed() - self._ready_ms()

    def shift(self, at=None):
        """Dots the stream has moved, in whole dots as the device steps."""
        t = self.play_ms() if at is None else at
        return max(0, int(t * SPEED // 1000))

    def stream_ms(self):
        """When the last pillar has passed the middle."""
        last = min(s.left0 for s in self.shadows)
        return math.ceil((MIDDLE_COLS[1] + 1 - last) * 1000 / SPEED)

    def play_end_ms(self):
        """When play ends: the stream's end, then the free waving at 8 or
        more; earlier when the purse is full."""
        end = self.stream_ms()
        if self.result >= burst_utils.INVERT_AT:
            end += TAIL_MS
        if self._full_at is not None:
            end = min(end, self._full_at)
        return end

    def is_ready(self):
        return (self.start_ticks is not None and not self.skipped and not self.prompting
                and self.play_ms() < 0)

    def is_counting(self):
        """Whether a wave counts."""
        t = self.play_ms()
        return (self.start_ticks is not None and not self.skipped and not self.prompting
                and 0 <= t < self.play_end_ms() and self.result < self.limit)

    def in_tail(self):
        """The free waving: the stream over, 8 or more, play still on."""
        return self.is_counting() and self.play_ms() >= self.stream_ms()

    def is_settling(self):
        return (self.start_ticks is not None and not self.skipped and not self.prompting
                and self.play_ms() >= self.play_end_ms())

    def is_time_up(self):
        if self.skipped:
            return True
        return (self.start_ticks is not None and not self.prompting
                and self.play_ms() >= self.play_end_ms() + SETTLE_MS)

    def skip(self):
        """The player passes (A or nothing at the prompt, B or SKIP): no
        points, over now; a battle charges as usual."""
        self.skipped = True
        self.prompting = False
        self.result = 0

    def get_result(self):
        return self.result

    def outcome(self):
        return burst_utils.outcome(self.result)

    # ------------------------------------------------------------ the stream
    def at_middle(self):
        """The pillar over the middle, or None."""
        if self.play_ms() < 0:
            return None
        shift = self.shift()
        return next((s for s in self.shadows if s.covers(shift)), None)

    def would_score(self):
        """Whether a wave now scores (a pillar with points left over the
        middle, or the free waving), the hand free and the gap kept."""
        if not self.is_counting():
            return False
        now = self.play_ms()
        if now < self._locked_until or now - self._last_score < MIN_GAP_MS:
            return False
        if self.in_tail():
            return True
        shadow = self.at_middle()
        return shadow is not None and shadow.points < per_shadow(shadow.w)

    def update(self):
        """The light sensor kept on while play lasts; the outcome's sound."""
        if self.start_ticks is None or self.skipped:
            return
        if self.prompting and self.prompt_left_ms() <= 0:
            self.skip()                     # nothing done: the battle's usual charge
            return
        if self.prompting or self.is_counting() or self.is_ready():
            want = getattr(getattr(runtime_globals, "game_input", None), "want_light", None)
            if want is not None:
                want()
        if (self.is_settling() and not self._word_sounded
                and self.play_ms() - self.play_end_ms() >= WORD_AT_MS):
            self._word_sounded = True
            outcome = self.outcome()
            runtime_globals.game_sound.play("ic_fail" if outcome == burst_utils.NOTHING else "ic_success")

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        """A wave is the hand over the sensor; B or SKIP skips (not in
        training). At the prompt a block starts the play and A skips.
        Returns True for an event it took."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, event_data = event
        if event_type == "B" and not self.in_training:
            self.skip()
            return True
        pos = event_data.get("pos") if isinstance(event_data, dict) else None
        on_skip = (event_type == "LCLICK" and pos and self._skip_rect is not None
                   and not self.in_training and self._skip_rect.collidepoint(pos))
        if self.prompting:
            if event_type == "A" or on_skip:
                self.skip()
                return True
            if event_type in self.BLOCKS:
                if pos:
                    self.fx.ripple(pos)
                self.block()
                return True
            return False
        if event_type not in self.WAVES:
            return False
        if on_skip:
            self.skip()
            return True
        if event_type in ("A", "LCLICK"):
            self.fx.pressed()
            if pos:
                self.fx.ripple(pos)
        if not self.is_counting():
            return True
        self.wave()
        return True

    def wave(self):
        """The hand passes over the sensor now."""
        now = self.play_ms()
        if now < self._locked_until:
            return
        if not self.in_tail():
            shadow = self.at_middle()
            if shadow is None:
                # In the light: the bar, and the hand in the way a moment
                self._locked_until = now + MISS_LOCK_MS
                self.marks.add("miss", now)
                return
            if shadow.points >= per_shadow(shadow.w) or now - self._last_score < MIN_GAP_MS:
                return
            shadow.points += 1
        elif now - self._last_score < MIN_GAP_MS:
            return
        self._last_score = now
        self.result += 1
        if self.result >= self.limit:
            self._full_at = now
        self.marks.add("ok", now)
        x, y = bar_top(self.result)
        self.fx.burst(x, y - 2, 7, mix(bar_color(self.result), WHITE, 0.3))
        sound = runtime_globals.game_sound
        # One at a time, as the device: a new point cuts the last one's sound
        for name in ("air_signal_hit", "air_signal_high"):
            stop = getattr(sound, "stop", None)
            if stop is not None:
                stop(name)
        sound.play("air_signal_hit" if self.result <= burst_utils.INVERT_AT else "air_signal_high")

    # ------------------------------------------------------------ drawing
    def scenery(self):
        return scenery(self.ui_manager)

    def _ready_picture(self, s):
        return _cached(("air-ready", s), lambda: keyed(_word("READY", 4, WORD_COLOR), s))

    def _word_picture(self, s):
        outcome = self.outcome()
        color = OUTCOME_COLORS[outcome] if outcome != burst_utils.NOTHING else WORD_COLOR
        text = outcome_word(self.result)
        return _cached(("air-word", text, color, s), lambda: keyed(_word(text, 4, color), s))

    def draw(self, surface):
        ui = self.ui_manager
        s = max(1, int(ui.ui_scale))
        origin = (ui.ui_offset_x, ui.ui_offset_y)
        fx = self.fx
        fx.advance()
        surface.blit(backdrop(ui), (0, 0))
        if self.prompting:
            self._draw_prompt(surface, origin, s)
            fx.draw_ripples(surface, s)
            return
        playing = self.is_counting()
        shift = self.shift()
        middle = self.at_middle() if playing else None
        # The pillars: cuts of the field's dots
        top = row_y(FIELD_ROWS[0])
        dark, lit = field_picture(DOT_ON, s), field_picture(LIT_PILLAR, s)
        for shadow in self.shadows:
            left, right = shadow.cols(shift)
            if right <= 0 or left >= COLS:
                continue
            x0, x1 = col_x(left), col_x(right)
            picture = lit if (shadow is middle and flashy()) else dark
            surface.blit(picture, (origin[0] + x0 * s, origin[1] + top * s),
                         pygame.Rect(x0 * s, 0, (x1 - x0) * s, picture.get_height()))
        # The band and its meter
        surface.blit(band_picture(self.result, s), (origin[0], origin[1] + row_y(BAND_ROWS[0]) * s))
        # The middle's marks light while a pillar covers it (or the hand is free)
        if playing and flashy() and (middle is not None or self.in_tail()):
            for y, down in ((19, True), (BOTTOM_MARGIN + 4, False)):
                for k in range(5):
                    w = 9 - 2 * k
                    yy = y + (k if down else 4 - k)
                    surface.fill(MARKER_LIT, screen_rect(origin, s, 120 - w // 2, yy, w, 1))
        # The answer at the top centre
        kind = self.marks.current(self.play_ms())
        if kind is not None:
            surface.blit(_mark_picture(kind, s), (origin[0] + col_x(OK_COL) * s, origin[1] + row_y(0) * s))
        self._draw_buttons(surface, origin, s, playing)
        if self.is_ready():
            word = self._ready_picture(s)
            surface.blit(word, (origin[0] + 120 * s - word.get_width() // 2, origin[1] + 100 * s))
        elif self.is_settling() and self.play_ms() - self.play_end_ms() >= WORD_AT_MS:
            word = self._word_picture(s)
            surface.blit(word, (origin[0] + 120 * s - word.get_width() // 2, origin[1] + 100 * s))
        fx.draw_sparks(surface, origin, s)
        fx.draw_ripples(surface, s)

    def _draw_prompt(self, surface, origin, s):
        """The battle's prompt: the still screen, the meter at 0, AIR SIGNAL
        (the game says no more than that: the owner's "blocks" are a working
        word, 2026-12-03) and under it the wait running out from both ends to the middle (two
        dots a step, 0.19 s each: no faster); the block's button (left)
        and SKIP's (right)."""
        surface.blit(band_picture(0, s), (origin[0], origin[1] + row_y(BAND_ROWS[0]) * s))
        word = _cached(("air-prompt", s), lambda: keyed(_word("AIR SIGNAL", 4, WORD_COLOR), s))
        surface.blit(word, (origin[0] + 120 * s - word.get_width() // 2, origin[1] + 92 * s))
        half = math.ceil(COLS // 2 * self.prompt_left_ms() / PROMPT_MS)
        if half > 0:
            left, right = col_x(COLS // 2 - half), col_x(COLS // 2 + half)
            top, bottom = row_y(PROMPT_ROW), row_y(PROMPT_ROW + 1)
            surface.fill(DOT_ON, screen_rect(origin, s, left, top, right - left, bottom - top))
        from ui.minigames.count_bar import pointer_mode
        pictures = prompt_pictures(block_text(), s, face=ORANGE, down=DEEP, outline=PLUM)
        cx, cy = PROMPT_CENTER
        surface.blit(pictures[0], (origin[0] + cx * s - pictures[0].get_width() // 2, origin[1] + (cy - 8) * s))
        text = "SKIP" if pointer_mode() else "A SKIP"
        picture = prompt_pictures(text, s, face=ORCHID, down=VIOLET, outline=PLUM)[0]
        cx, cy = SKIP_CENTER
        pos = (origin[0] + cx * s - picture.get_width() // 2, origin[1] + (cy - 8) * s)
        surface.blit(picture, pos)
        self._skip_rect = pygame.Rect(pos, picture.get_size())

    def _draw_buttons(self, surface, origin, s, playing):
        """The button that plays (left) and SKIP (right; not in training)."""
        fx = self.fx
        if playing or self.is_ready():
            pictures = prompt_pictures(prompt_text(), s, face=ORANGE, down=DEEP, outline=PLUM)
            picture = pictures[1] if fx.get("press") else (pictures[2] if fx.idle() else pictures[0])
            cx, cy = PROMPT_CENTER
            surface.blit(picture, (origin[0] + cx * s - picture.get_width() // 2, origin[1] + (cy - 8) * s))
        self._skip_rect = None
        if self.in_training or self.is_settling() or self.skipped:
            return
        from ui.minigames.count_bar import pointer_mode
        text = "SKIP" if pointer_mode() else "B SKIP"
        picture = prompt_pictures(text, s, face=ORCHID, down=VIOLET, outline=PLUM)[0]
        cx, cy = SKIP_CENTER
        pos = (origin[0] + cx * s - picture.get_width() // 2, origin[1] + (cy - 8) * s)
        surface.blit(picture, pos)
        self._skip_rect = pygame.Rect(pos, picture.get_size())
