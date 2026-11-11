"""
Count Bar Minigame

The Digimon Mini's charge, and **only** the Mini's. The player presses A (or
clicks, or taps) as fast as they can for five seconds while a row of eight
bars fills one bar per four presses; then the screen changes and the count it
reached is shown. The count is the whole result -- it picks the attack
pattern.

It runs in two steps, as the device does:

  * **COUNT!** -- five seconds, the bars filling. No number on screen: the
    player is counting, not reading.
  * **the result** -- two seconds, the count shown between its brackets.
    Presses no longer register here; the count is settled.

The iC's charge is another game (`ui.minigames.rpm`). It has no ready screen
of its own; the READY banner plays first (training: the DMM set,
`ui.banners.dmm`).

**The look** (UI rework 3.0, 2026-11-07; owner: each minigame in its device's
spirit, the old green dot screens coloured; the play unchanged). The Mini's
LCD sits over a printed picture (Ver.1: a sky with streaks of cloud, sand
hills over a lake, grass and pines) and its black dots cast a faint shadow on
it. So the screen is that picture, ours, in pixel art across the whole
screen, and the LCD's parts are ink with their shadows on it, coloured: the
bars yellow to red with a highlight and a shade, COUNT! warm, the count in
its bar's colour on a dark plate between the brackets. The Mini's life bar
(its row of dashes) counts the five seconds down.

**The Mini's motif** (owner, 2026-11-11: "it just needs to use the motif of
the DMM module (ready, count, count_bars, count_result)"): COUNT! is the
device's own letters and the result its own screen -- a mark and a bracket
each side of the count, the count in the device's small digits, always two
(00, 17) -- dot for dot at WORD_DOT pixels a dot (`DMM_COUNT`, `DMM_RESULT`,
`DMM_DIGITS`). The bars are the device's row at 8 pixels a dot. Ours on top
of it: the colours, the plate under the count, the unlit cells, the quarter
fills, the life bar's dashes, the button. Against the owner's recording of a
Mini (2026-09-28): the device shows READY about 2 to 2.5 s, COUNT! 4.0 s and
the result 3.0 s (ours 5 s and 2 s: `DURATION_MS`, `RESULT_MS`, unchanged);
its bars appear whole, one every four presses, with no empty cells.

Every press shows: the next bar rises a quarter in a pale tone with a white
cap and a few sparks; a bar that fills flashes its rim, bursts and kicks
COUNT!; the button under the bars (A; CLICK or TAP for the pointer) sinks; a
click or a tap rings where it lands. The result: the plate flashes, the two
marks light, a ring bursts off the count, the brackets spark. With Gameplay >
Flashy Effects off none of that: the device's screens, still. The pressing
is the same as ever (`handle_event`), and so are the two steps' lengths.

Drawn at 1x on the 240x240 layout and scaled whole (`UIManager.ui_scale`,
centred by its offset); the picture and everything still on it are made once
per screen size (one full-screen blit a frame), the rest is small fills and
cached pictures. The effects step on the clock at 30 a second with their own
random numbers. The old screens, `CountMatch1.png` and `CountMatch2.png`, are
no longer drawn; their paths stay because the layout numbers below were
measured off them (the count's place between the brackets).
"""
import math
import random

import pygame

from core import runtime_globals
from ui.fx_settings import flashy
from ui import pixel_art
from ui.ui_constants import TITLE_FONT
from utils.asset_utils import font_load


#: How long the player has to press.
DURATION_MS = 5000
#: How long the count is then shown for, before the charge is over.
RESULT_MS = 2000

BAR_COUNT = 8
PRESSES_PER_BAR = 4
#: The counter's own limit, which is ours: enough that no player reaches it,
#: and short enough to stay inside the display box.
MAX_COUNT = 99

#: The Mini's own training screens (owner, 2026-11-11: "use the motif of the
#: DMM module (ready, count, count_bars, count_result)"; Database DMM
#: misc/ready, misc/count, misc/count_bars, misc/count_result, in
#: utilities/claude/ui_rework/references/DMM/): its LCD is 24 x 16 dots, '#'
#: a dark dot. READY is the top eight rows, a reverse box with the word cut
#: out of it (no '!'); COUNT! is rows 1-6; the bars are the bottom eight
#: rows, two dots wide and a dot apart, a dot taller each; the result is rows
#: 0-6, a mark and a bracket each side of the count's two cells (the sprite
#: has 00 there).
DMM_READY = (
    "########################",
    "###..##..#..##..##.#.###",
    "###.#.#.##.#.#.#.#.#.###",
    "###.#.#..#.#.#.#.##.####",
    "###..##.##...#.#.##.####",
    "###.#.#.##.#.#.#.##.####",
    "###.#.#..#.#.#..###.####",
    "########################",
)
DMM_COUNT = (
    ".###.###.#.#.#..#.###.#.",
    ".#.#.#.#.#.#.##.#..#..#.",
    ".#...#.#.#.#.#.##..#..#.",
    ".#...#.#.#.#.#.##..#..#.",
    ".#.#.#.#.#.#.#..#..#....",
    ".###.###.###.#..#..#..#.",
)
DMM_BARS = (
    ".....................##.",
    "..................##.##.",
    "...............##.##.##.",
    "............##.##.##.##.",
    ".........##.##.##.##.##.",
    "......##.##.##.##.##.##.",
    "...##.##.##.##.##.##.##.",
    "##.##.##.##.##.##.##.##.",
)
DMM_RESULT = (
    ".....##..........##.....",
    "..#.##..###.###...##.#..",
    "..#.##..#.#.#.#...##.#..",
    "..#.##..#.#.#.#...##.#..",
    "..#.##..#.#.#.#...##.#..",
    "..#.##..###.###...##.#..",
    ".....##..........##.....",
)
#: The result's columns: its two marks, its brackets, the count's two cells
RESULT_MARK_COLS = (2, 21)
RESULT_BRACKET_COLS = (4, 5, 6, 17, 18, 19)
RESULT_COUNT_COLS = (8, 12)
#: The Mini's small digits (3 x 5 dots). 0 is the sprite's; 1 and 7 were
#: read off the owner's recording of a Mini (a count of 17: Downloads/dmm,
#: 2026-09-28; the 1 is a single column in the middle of its cell); the rest
#: are drawn by us in the same hand. The device always writes two (00, 17).
DMM_DIGITS = {
    "0": ("###", "#.#", "#.#", "#.#", "###"),
    "1": (".#.", ".#.", ".#.", ".#.", ".#."),
    "2": ("###", "..#", "###", "#..", "###"),
    "3": ("###", "..#", "###", "..#", "###"),
    "4": ("#.#", "#.#", "###", "..#", "..#"),
    "5": ("###", "#..", "###", "..#", "###"),
    "6": ("###", "#..", "###", "#.#", "###"),
    "7": ("###", "..#", "..#", "..#", "..#"),
    "8": ("###", "#.#", "###", "#.#", "###"),
    "9": ("###", "#.#", "###", "..#", "###"),
}

#: The old green screens (no longer drawn): step 1 said COUNT!, step 2 had
#: the brackets the number sits in, and the layout below was measured off
#: them.
COUNTING_PATH = "assets/CountMatch1.png"
RESULT_PATH = "assets/CountMatch2.png"

#: The gap between the brackets, measured off `CountMatch2.png`: the left
#: bracket ends at x 83 and the right begins at 156, and the row of marks
#: they sit in runs from y 56 to 97. The count is centred in that space by
#: its own ink, not by the font's padded box.
LABEL_CENTER_X = 120
LABEL_CENTER_Y = 77
#: The count was drawn from DigimonBasic (a 12-pixel font, three layout
#: pixels a pixel: digits 24 tall) until 2026-11-11; it is the Mini's own
#: digits now (DMM_DIGITS, WORD_DOT pixels a dot: 25 tall). The size stays
#: for the font check that lists it (tests/unit/ui/test_pixel_text.py).
LABEL_FONT_SIZE = 36
LABEL_GRID = 3

#: COUNT! and the result are the device's dots, this many layout pixels a
#: dot: its 24 dots are the middle 120 of the 240 (WORD_LEFT), the result's
#: rows from RESULT_TOP, so the count's row (1-5) is centred on
#: LABEL_CENTER_Y. The count itself is centred between the brackets by its
#: ink (LABEL_CENTER_X), half a dot right of the device's cells: the device
#: keeps it a half dot left of its brackets' middle.
WORD_DOT = 5
WORD_LEFT = 60
RESULT_TOP = 60

#: Bars are 12 wide with 12 between them, bottom-aligned, the first 8 tall and
#: each one 8 taller than the last: the device's row at 8 pixels a dot (a bar
#: every three dots, a dot taller each), but a dot and a half wide where the
#: device's are two (a dot between them).
BAR_LEFT = 30
BAR_BOTTOM = 230
BAR_WIDTH = 12
BAR_GAP = 12
BAR_STEP = 8
BAR_FIRST_COLOR = (255, 210, 0)
BAR_LAST_COLOR = (255, 0, 0)

#: The effects step at 30 a second.
STEP_MS = 33

# ---------------------------------------------------------------- colours
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
#: The LCD's ink, its lit edge, and the shadow it casts (a multiply)
INK = (22, 26, 46)
INK_LIGHT = (70, 82, 122)
SHADOW = (150, 156, 184)
#: An unlit bar's cell
SLOT, SLOT_TOP = (40, 48, 78), (26, 31, 54)
#: The printed picture (Ver.1): sky, clouds, sand hills, the lake, grass, pines
SKY = ((84, 138, 210), (108, 160, 222), (136, 182, 230), (166, 202, 238), (196, 220, 244))
CLOUD, CLOUD_SHADE = (242, 247, 252), (200, 218, 240)
HILL_LIGHT, HILL, HILL_SHADE, HILL_FOOT = (246, 210, 152), (226, 176, 116), (196, 138, 90), (164, 108, 76)
LAKE, LAKE_LIGHT = (98, 82, 170), (150, 132, 216)
GRASS = ((104, 200, 108), (84, 184, 96), (68, 166, 86), (54, 148, 78), (44, 130, 70))
TUFT = (36, 108, 62)
PINE, PINE_LIGHT, PINE_DARK, TRUNK = (42, 124, 74), (78, 162, 96), (26, 88, 58), (104, 66, 44)
#: Where the hills meet the lake (layout y)
HORIZON = 112
#: COUNT!'s three tones (the banners' font), the life bar's lit dash
TITLE_TONES = ((255, 252, 230), (255, 214, 92), (246, 150, 58))
DASH, DASH_LIGHT = (255, 232, 140), (255, 250, 214)
#: The A button
BUTTON_FACE, BUTTON_DOWN = (240, 98, 74), (190, 62, 50)
#: The count's plate
PLATE, PLATE_LIGHT = (30, 36, 64), (72, 84, 126)

#: The Mini's life bar: five dashes, a second each
DASHES = 5
DASH_W, DASH_H, DASH_GAP, DASH_Y = 16, 5, 6, 74
#: COUNT!'s top (layout), the A button's middle
TITLE_TOP = 30
PROMPT_CENTER = (66, 138)
#: The result: the plate under the count (ours; inside the brackets' hooks,
#: three pixels clear of them each side), where the hooks are (sparks)
PLATE_RECT = pygame.Rect(LABEL_CENTER_X - 21, RESULT_TOP + 2, 42, 7 * WORD_DOT - 4)
HOOKS = (WORD_LEFT + 6 * WORD_DOT, WORD_LEFT + 18 * WORD_DOT)

#: Small 3x5 letters for the button
SMALL = {
    "A": (".#.", "#.#", "###", "#.#", "#.#"),
    "C": (".##", "#..", "#..", "#..", ".##"),
    "I": ("###", ".#.", ".#.", ".#.", "###"),
    "K": ("#.#", "#.#", "##.", "#.#", "#.#"),
    "L": ("#..", "#..", "#..", "#..", "###"),
    "P": ("##.", "#.#", "##.", "#..", "#.."),
    "T": ("###", ".#.", ".#.", ".#.", ".#."),
}
KEY = (255, 0, 255)


def bars_for_count(count):
    """How many bars a count lights: one per four presses, up to all eight."""
    return max(0, min(BAR_COUNT, int(count) // PRESSES_PER_BAR))


def bar_rect(index):
    """Bar *index*'s rect on the 240x240 layout, 0 being the shortest."""
    height = BAR_STEP * (index + 1)
    return pygame.Rect(BAR_LEFT + index * (BAR_WIDTH + BAR_GAP),
                       BAR_BOTTOM - height, BAR_WIDTH, height)


def bar_color(index):
    """Bar *index*'s colour, running evenly from yellow to pure red."""
    t = index / (BAR_COUNT - 1)
    return tuple(round(a + (b - a) * t) for a, b in zip(BAR_FIRST_COLOR, BAR_LAST_COLOR))


def label_color(count):
    """The counter wears the colour of the bar it is filling: yellow at 0,
    red once the last bar is under way."""
    return bar_color(min(BAR_COUNT - 1, max(0, int(count)) // PRESSES_PER_BAR))


def mix(a, b, t):
    """*a* moved *t* of the way to *b*."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def bar_tones(color):
    """A lit bar's tones: (base, highlight, shade, top). The base fills its
    middle, so a lit bar's centre is always its own colour."""
    return (color, mix(color, WHITE, 0.45), mix(color, BLACK, 0.28), mix(color, WHITE, 0.62))


def pointer_mode():
    return runtime_globals.INPUT_MODE in (runtime_globals.MOUSE_MODE, runtime_globals.TOUCH_MODE)


def prompt_text():
    """What plays, as the button says it: A, or CLICK or TAP for the pointer."""
    if not pointer_mode():
        return "A"
    return "TAP" if runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE else "CLICK"


# ---------------------------------------------------------------- drawing helpers
def screen_rect(origin, s, x, y, w, h):
    """A layout rect (1x) on the screen."""
    return pygame.Rect(origin[0] + x * s, origin[1] + y * s, w * s, h * s)


def draw_lit_bar(surface, rect, s, tones, cap=None):
    """A lit bar at its screen *rect*: the base, a highlight down its left,
    a shade down its right, its top lit (or *cap*)."""
    base, light, shade, top = tones
    surface.fill(base, rect)
    surface.fill(light, (rect.x, rect.y, 2 * s, rect.h))
    surface.fill(shade, (rect.right - 2 * s, rect.y, 2 * s, rect.h))
    surface.fill(cap or top, (rect.x, rect.y, rect.w, min(rect.h, 2 * s)))


def draw_rim(surface, rect, s, color):
    """A one-pixel (layout) rim just outside *rect*: a flash round a bar."""
    surface.fill(color, (rect.x - s, rect.y - s, rect.w + 2 * s, s))
    surface.fill(color, (rect.x - s, rect.bottom, rect.w + 2 * s, s))
    surface.fill(color, (rect.x - s, rect.y, s, rect.h))
    surface.fill(color, (rect.right, rect.y, s, rect.h))


def cast_shadow(canvas, picture, pos, offset=(2, 2), multiply=SHADOW):
    """Darken *canvas* where *picture*'s ink would cast its shadow (the
    LCD's on the printed picture): a multiply through its mask, once."""
    area = pygame.Rect(pos[0] + offset[0], pos[1] + offset[1], picture.get_width(), picture.get_height())
    if not canvas.get_rect().contains(area):
        return
    dark = canvas.subsurface(area).copy()
    dark.fill(multiply, special_flags=pygame.BLEND_RGB_MULT)
    pygame.mask.from_surface(picture).to_surface(canvas, setsurface=dark, unsetcolor=None, dest=area.topleft)


def keyed(picture, s):
    """*picture* (1x, keyed on KEY) scaled whole and colour-keyed (RLE)."""
    out = pixel_art.upscale(picture, s)
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


class Layer:
    """A full-screen picture made at 1x and scaled whole, the layout's (0, 0)
    landing on the UI manager's offset: `canvas` is the 1x surface, `L`, `T`
    the layout origin in it."""

    def __init__(self, ui, width, height, keyed=False):
        s = max(1, int(ui.ui_scale))
        #: Keyed: nothing under what is painted (KEY shows through as the
        #: screen behind), the battle's version of a training screen
        self.keyed = keyed
        ox, oy = ui.ui_offset_x, ui.ui_offset_y
        self.s = s
        self.L = -(-ox // s)
        self.T = -(-oy // s)
        self.x0 = ox - self.L * s
        self.y0 = oy - self.T * s
        w1 = -(-(width - self.x0) // s)
        h1 = -(-(height - self.y0) // s)
        self.canvas = pygame.Surface((w1, h1))
        if keyed:
            self.canvas.fill(KEY)
        self.size = (width, height)

    def rect(self, x, y, w, h):
        """A layout rect on the canvas."""
        return pygame.Rect(self.L + x, self.T + y, w, h)

    def finish(self):
        out = pygame.Surface(self.size)
        if self.keyed:
            out.fill(KEY)
        out.blit(pixel_art.upscale(self.canvas, self.s), (self.x0, self.y0))
        self.canvas = None
        out = out.convert() if pygame.display.get_surface() else out
        if self.keyed:
            out.set_colorkey(KEY, pygame.RLEACCEL)
        return out


def paint_backdrop(canvas, L, T):
    """The Mini's printed picture (Ver.1, ours) on *canvas* at 1x, the
    layout's (0, 0) at (L, T): the sky in bands, streaks of cloud, sand hills
    lit from the left, the lake, grass in bands with tufts, pines on the
    right. Features repeat every 240 across a wide screen."""
    W, H = canvas.get_size()

    def banded(ly, stops):
        k = sum(1 for stop in stops if ly >= stop)
        return k

    # The sky, in plain bands (no checker between them: owner, 2026-11-11,
    # "no checkered patterns anywhere")
    sky_stops = (18, 40, 62, 84)
    for cy in range(H):
        ly = cy - T
        if ly >= HORIZON:
            break
        canvas.fill(SKY[banded(ly, sky_stops)], (0, cy, W, 1))
    tiles = range(-(L // 240) - 2, (W - L) // 240 + 2)
    # Streaks of cloud
    for tile in tiles:
        for cx, cy, cw in ((22, 24, 46), (128, 16, 62), (196, 44, 40), (70, 52, 54), (164, 70, 30)):
            x = L + tile * 240 + cx
            y = T + cy
            canvas.fill(CLOUD_SHADE, (x - 8, y + 1, 8, 1))
            canvas.fill(CLOUD, (x + cw // 4, y - 1, cw // 2, 1))
            canvas.fill(CLOUD, (x, y, cw, 1))
            canvas.fill(CLOUD, (x + 2, y + 1, cw - 6, 1))
            canvas.fill(CLOUD_SHADE, (x + cw // 6, y + 2, cw - cw // 3, 1))
    # The hills: a ridge lit from the left
    def ridge(lx):
        height = 15 + 9 * math.sin(lx * 0.043) + 6 * math.sin(lx * 0.107 + 1.3) + 3 * math.sin(lx * 0.29 + 0.4)
        return HORIZON - max(3, int(height))

    for cx in range(W):
        lx = cx - L
        top = ridge(lx)
        rising = ridge(lx + 2) - ridge(lx - 2)
        body = HILL if rising <= 0 else HILL_SHADE
        y = T + top
        canvas.fill(HILL_LIGHT, (cx, y, 1, 1))
        canvas.fill(body, (cx, y + 1, 1, max(0, HORIZON - top - 1)))
        if rising < -1:
            canvas.fill(HILL_LIGHT, (cx, y + 1, 1, 2))
        canvas.fill(HILL_FOOT, (cx, T + HORIZON - 3, 1, 3))
        # Strata: a darker fleck now and then
        if (lx * 7) % 13 == 0 and HORIZON - top > 8:
            canvas.fill(HILL_SHADE if body == HILL else HILL_FOOT, (cx, y + 4 + (lx % 5), 1, 2))
    # The lake
    canvas.fill(LAKE, (0, T + HORIZON, W, 6))
    for cx in range(W):
        lx = cx - L
        if (lx * 7) % 11 < 3:
            canvas.fill(LAKE_LIGHT, (cx, T + HORIZON + 2 + (lx // 11) % 2, 1, 1))
    # The grass, in plain bands
    grass_stops = (132, 156, 182, 210)
    for cy in range(max(0, T + HORIZON + 6), H):
        canvas.fill(GRASS[banded(cy - T, grass_stops)], (0, cy, W, 1))
    # Tufts
    for tile in tiles:
        for i in range(26):
            tx = L + tile * 240 + (i * 89 + 31) % 240
            ty = T + HORIZON + 10 + (i * 53 + 7) % (240 - HORIZON - 12)
            color = TUFT if i % 3 else GRASS[0]
            canvas.fill(color, (tx, ty, 1, 2))
            canvas.fill(color, (tx + 2, ty, 1, 2))
            canvas.fill(color, (tx + 1, ty + 1, 1, 2))
    # Pines along the lake
    for tile in tiles:
        for px, height in ((206, 30), (219, 42), (232, 26), (10, 24)):
            base_x = L + tile * 240 + px
            base_y = T + HORIZON + 8
            canvas.fill(TRUNK, (base_x - 1, base_y - 3, 2, 4))
            tier = max(3, height // 3)
            for r in range(height - 3):
                half = 1 + r // tier + (r % tier) // 2
                y = base_y - height + r
                canvas.fill(PINE, (base_x - half, y, 2 * half, 1))
                canvas.fill(PINE_LIGHT, (base_x - half, y, max(1, half // 2), 1))
                canvas.fill(PINE_DARK, (base_x + half - max(1, half // 2), y, max(1, half // 2), 1))


def small_word(canvas, text, x, y, color, size=1):
    for ch in text:
        for j, row in enumerate(SMALL.get(ch, ())):
            for i, c in enumerate(row):
                if c == "#":
                    canvas.fill(color, (x + i * size, y + j * size, size, size))
        x += 4 * size


def small_width(text, size=1):
    return (len(text) * 4 - 1) * size


_prompt_cache = {}


def prompt_pictures(text, s, face=BUTTON_FACE, down=BUTTON_DOWN, outline=INK):
    """The button that plays (up, down, idle), scaled whole, keyed."""
    key = (text, s, face, down, outline)
    pictures = _prompt_cache.get(key)
    if pictures is None:
        width = max(15, small_width(text, 2) + 8)
        height = 15
        pictures = []
        for state in ("up", "down", "idle"):
            canvas = pygame.Surface((width, height + 1))
            canvas.fill(KEY)
            sunk = state == "down"
            color = down if sunk else (mix(face, WHITE, 0.3) if state == "idle" else face)
            top = 1 if sunk else 0
            if not sunk:
                canvas.fill(outline, (1, height, width - 2, 1))
            canvas.fill(outline, (1, top, width - 2, height))
            canvas.fill(outline, (0, top + 1, width, height - 2))
            canvas.fill(color, (1, top + 1, width - 2, height - 2))
            canvas.fill(mix(color, WHITE, 0.4), (2, top + 1, width - 4, 1))
            canvas.fill(mix(color, BLACK, 0.25), (2, top + height - 2, width - 4, 1))
            small_word(canvas, text, width // 2 - small_width(text, 2) // 2, top + 3, WHITE, 2)
            pictures.append(keyed(canvas, s))
        if len(_prompt_cache) > 24:
            _prompt_cache.clear()
        _prompt_cache[key] = pictures
    return pictures


_ring_cache = {}


def ring_picture(radius, s, color=WHITE):
    """A ring of *radius* (layout pixels), keyed (no per-pixel alpha)."""
    key = (radius, s, color)
    ring = _ring_cache.get(key)
    if ring is None:
        size = 2 * radius + 3
        small = pygame.Surface((size, size))
        small.fill(KEY)
        pygame.draw.circle(small, color, (size // 2, size // 2), radius, 1)
        ring = keyed(small, s)
        if len(_ring_cache) > 64:
            _ring_cache.clear()
        _ring_cache[key] = ring
    return ring


class PressFx:
    """The effects a press sets off (sparks, timed flashes, rings), stepped
    on the clock at 30 a second with their own random numbers. With Display >
    Flashy Effects off (``ui.fx_settings.flashy``) a press sets off nothing:
    no sparks, rings, pops or kicks, the button still."""

    def __init__(self, seed, ripple_color=(255, 214, 92)):
        self.rng = random.Random(seed)
        self.ripple_color = ripple_color
        self.last_press = -99
        self.last = pygame.time.get_ticks()
        self.tick = 0
        self.sparks = []
        self.ripples = []
        self.timers = {}

    def advance(self):
        now = pygame.time.get_ticks()
        steps = (now - self.last) // STEP_MS
        if steps <= 0:
            return
        self.last += steps * STEP_MS
        for _ in range(min(steps, 6)):
            self.step()

    def step(self):
        self.tick += 1
        for spark in self.sparks:
            spark[0] += spark[2]
            spark[1] += spark[3]
            spark[3] += 0.3
            spark[4] -= 1
        self.sparks = [spark for spark in self.sparks if spark[4] > 0]
        self.timers = {name: n - 1 for name, n in self.timers.items() if n > 1}
        for ripple in self.ripples:
            ripple[2] += 1
        self.ripples = [r for r in self.ripples if r[2] < 8]

    def pressed(self):
        """A press now: the button sinks."""
        self.advance()
        self.set("press", 3)
        self.last_press = self.tick

    def idle(self):
        """Nothing pressed for a while: the button blinks for attention."""
        return self.tick - self.last_press > 36 and (self.tick // 8) % 2 == 0 and flashy()

    def set(self, name, steps):
        if not flashy():
            return
        self.timers[name] = steps

    def get(self, name):
        return self.timers.get(name, 0)

    def burst(self, x, y, count, color, spread=1.6, up=2.6, life=(6, 11)):
        """*count* sparks from (x, y) (layout), up and out."""
        if not flashy():
            return
        for k in range(count):
            vx = self.rng.uniform(-spread, spread)
            vy = -self.rng.uniform(0.6, up)
            self.sparks.append([x + self.rng.uniform(-2, 2), y, vx, vy,
                                self.rng.randint(*life), WHITE if k % 3 == 0 else color])
        del self.sparks[:-56]

    def ripple(self, pos):
        if pos and flashy():
            self.ripples.append([pos[0], pos[1], 0])

    def draw_sparks(self, surface, origin, s):
        for x, y, _vx, _vy, life, color in self.sparks:
            size = 2 if life > 4 else 1
            surface.fill(color, (origin[0] + int(x) * s, origin[1] + int(y) * s, size * s, size * s))

    def draw_ripples(self, surface, s):
        for x, y, age in self.ripples:
            ring = ring_picture(3 + age, s, mix(WHITE, self.ripple_color, age / 8))
            surface.blit(ring, (x - ring.get_width() // 2, y - ring.get_height() // 2))


# ---------------------------------------------------------------- the pictures
_layers = {}


def _cached(key, build):
    picture = _layers.get(key)
    if picture is None:
        if len(_layers) > 12:
            _layers.clear()
        picture = _layers[key] = build()
    return picture


def title_picture():
    """COUNT! at 1x: the Mini's own letters (DMM_COUNT, WORD_DOT pixels a
    dot), warm, in ink with a drop shadow as the banners' letters are (keyed
    on KEY)."""
    from ui.components.minigame_banners import glyph_surface, trim
    out = glyph_surface(trim(DMM_COUNT), TITLE_TONES, INK, WORD_DOT)
    out.set_colorkey(KEY)
    return out


def _brackets():
    """The Mini's two brackets at 1x (DMM_RESULT's dots, WORD_DOT pixels a
    dot, the device's 24 columns wide): ink, lit along their left edges."""
    d = WORD_DOT
    pic = pygame.Surface((len(DMM_RESULT[0]) * d, len(DMM_RESULT) * d))
    pic.fill(KEY)
    for r, row in enumerate(DMM_RESULT):
        for c in RESULT_BRACKET_COLS:
            if row[c] != "#":
                continue
            pic.fill(INK, (c * d, r * d, d, d))
            if c == 0 or row[c - 1] != "#":
                pic.fill(INK_LIGHT, (c * d + 1, r * d + 1, 1, d - 2))
    pic.set_colorkey(KEY)
    return pic


#: The result's marks: five a side (owner, 2026-11-11: "the original
#: implementation had more bars in the count (result) sprite with some nice
#: color effects, recover that"). The innermost is the device's own (its
#: column 2 or 21, rows 1-5); ours run out from it, a mark's width apart, and
#: light from the outside in, in the bars' run of colours.
MARKS = 5
MARK_PITCH = 12


def mark_rect(side, k=MARKS - 1):
    """The result's mark *k* on *side* (0 left, 1 right), layout; *k* 0 the
    outermost, MARKS - 1 the device's own."""
    d = WORD_DOT
    out = (MARKS - 1 - k) * MARK_PITCH * (-1 if side == 0 else 1)
    return pygame.Rect(WORD_LEFT + RESULT_MARK_COLS[side] * d + out, RESULT_TOP + d, d, 5 * d)


def _slot(canvas, rect, ghost=None, shadow=True):
    """An unlit LCD cell at *rect* (canvas pixels): its shadow (on the
    picture: none on a keyed layer), its ink rim, its dark inside, a ghost of
    the colour it lights in."""
    if shadow:
        canvas.fill(SHADOW, rect.inflate(2, 2).move(2, 2), special_flags=pygame.BLEND_RGB_MULT)
    canvas.fill(INK, rect.inflate(2, 2))
    canvas.fill(SLOT, rect)
    canvas.fill(SLOT_TOP, (rect.x, rect.y, rect.w, 1))
    if ghost is not None and rect.h > 3:
        canvas.fill(mix(ghost, SLOT, 0.72), (rect.x, rect.y + 1, 1, rect.h - 1))


def backdrop(ui, step, scenery=True):
    """The full screen with everything still on it, for *step* ("count" or
    "result"): made once per screen size. Without *scenery* (a battle: the
    Mini's printed picture is training's only, owner 2026-11-08) the LCD's
    parts alone, keyed, over the battle's own background, no shadows."""
    width, height = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
    key = ("bg", step, scenery, width, height, ui.ui_scale, ui.ui_offset_x, ui.ui_offset_y)

    def build():
        layer = Layer(ui, width, height, keyed=not scenery)
        canvas = layer.canvas
        if scenery:
            paint_backdrop(canvas, layer.L, layer.T)
        for i in range(BAR_COUNT):
            r = bar_rect(i)
            _slot(canvas, layer.rect(r.x, r.y, r.w, r.h), bar_color(i), shadow=scenery)
        if step == "count":
            title = title_picture()
            pos = (layer.L + 120 - title.get_width() // 2, layer.T + TITLE_TOP)
            if scenery:
                cast_shadow(canvas, title, pos, (3, 3))
            x0 = 120 - (DASHES * DASH_W + (DASHES - 1) * DASH_GAP) // 2
            for k in range(DASHES):
                _slot(canvas, layer.rect(x0 + k * (DASH_W + DASH_GAP), DASH_Y, DASH_W, DASH_H), shadow=scenery)
        else:
            # The device's result: a mark and a bracket each side of the
            # count (ours: the plate the count stands on)
            pic = _brackets()
            pos = (layer.L + WORD_LEFT, layer.T + RESULT_TOP)
            if scenery:
                cast_shadow(canvas, pic, pos, (3, 3))
            plate = layer.rect(*PLATE_RECT)
            if scenery:
                canvas.fill(SHADOW, plate.inflate(2, 2).move(3, 3), special_flags=pygame.BLEND_RGB_MULT)
            canvas.blit(pic, pos)
            canvas.fill(INK, plate.inflate(2, 2))
            canvas.fill(PLATE, plate)
            canvas.fill(PLATE_LIGHT, (plate.x, plate.y, plate.w, 1))
            canvas.fill(PLATE_LIGHT, (plate.x, plate.y, 1, plate.h))
            for side in (0, 1):
                for k in range(MARKS):
                    _slot(canvas, layer.rect(*mark_rect(side, k)), shadow=scenery)
        return layer.finish()

    return _cached(key, build)


def scenery(ui):
    """The Mini's picture alone (no LCD on it): training's attack plays on
    it. Made once per screen size."""
    width, height = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
    key = ("scenery", width, height, ui.ui_scale, ui.ui_offset_x, ui.ui_offset_y)

    def build():
        layer = Layer(ui, width, height)
        paint_backdrop(layer.canvas, layer.L, layer.T)
        return layer.finish()

    return _cached(key, build)


def dash_rect(k):
    x0 = 120 - (DASHES * DASH_W + (DASHES - 1) * DASH_GAP) // 2
    return pygame.Rect(x0 + k * (DASH_W + DASH_GAP), DASH_Y, DASH_W, DASH_H)


def mark_color(k):
    """The result's marks, outside (0) to inside (4): the bars' run, lit."""
    return mix(bar_color((0, 2, 4, 6, 7)[k]), WHITE, 0.25)


def count_digits(count):
    """The count as the Mini writes it: two digits (00, 06, 17)."""
    return "%02d" % max(0, min(MAX_COUNT, int(count)))


class CountBar:
    """Press A or click as many times as possible before the time runs out."""

    def __init__(self, ui_manager) -> None:
        self.ui_manager = ui_manager
        #: Training draws the Mini's printed picture behind the LCD; a battle
        #: (the default) shows its own background (owner, 2026-11-08: the
        #: minigames' backgrounds are training's only)
        self.in_training = False
        self.count = 0
        self.start_ticks = None
        # The count is the Mini's own digits now (DMM_DIGITS); the font it
        # was drawn from stays loaded for whoever reads it
        self.font = font_load(TITLE_FONT, LABEL_FONT_SIZE // LABEL_GRID)
        self._label_cache = None
        self._landed = False
        self.fx = PressFx(31)
        # The still pictures are made now, not on the play's first frames
        # (nor at the five seconds' mark)
        for step in ("count", "result"):
            backdrop(ui_manager, step)

    def start(self):
        """Start the clock. Called when the charge begins, not when READY does."""
        self.count = 0
        self._landed = False
        self.start_ticks = pygame.time.get_ticks()

    def _elapsed(self):
        if self.start_ticks is None:
            return 0
        return pygame.time.get_ticks() - self.start_ticks

    def is_counting(self):
        """Whether presses still register. False for the whole result step."""
        return self.start_ticks is not None and self._elapsed() < DURATION_MS

    def is_showing_result(self):
        """Whether the count is being shown rather than made."""
        return self.start_ticks is not None and self._elapsed() >= DURATION_MS

    def is_time_up(self):
        """True only once the result has been shown too, so the session does
        not finish the charge the instant the pressing stops."""
        return (self.start_ticks is not None
                and self._elapsed() >= DURATION_MS + RESULT_MS)

    def update(self):
        self.fx.advance()

    #: What counts as a press: A, a click or a tap, and a drag's end (a
    #: pointer that moves over five pixels while mashing makes a drag, not a
    #: click: twin_charge.TwinCharge.PRESSES, round 13)
    PRESSES = ("A", "LCLICK", "DRAG_END")
    #: A press's sound: the game's key; the training sets the Mini's own
    #: (``press_sound``, CountBarTraining) -- Count Bar battles are several
    #: devices' (ACCEL, PENX, XWM besides the Mini)
    PRESS_SOUND = "menu"

    def handle_event(self, event):
        """Count a press. Returns True when the event was one.

        A press during the result step is swallowed rather than counted: the
        number on screen is what the battle will use, and letting it climb
        after the bars stopped is how a player ends up with a charge they did
        not see themselves make.
        """
        event_type, event_data = event
        if event_type not in self.PRESSES:
            return False
        if not self.is_counting():
            return True
        runtime_globals.game_sound.play(self.__dict__.get("press_sound") or self.PRESS_SOUND)
        before = self.get_bars()
        self.count = min(self.count + 1, MAX_COUNT)
        self._show_press(before, event_type, event_data)
        return True

    def _show_press(self, before, event_type, event_data):
        fx = self.fx
        fx.pressed()
        bars = self.get_bars()
        if bars > before:
            # A bar filled: its rim flashes, it bursts, COUNT! kicks
            r = bar_rect(bars - 1)
            fx.set(("pop", bars - 1), 5)
            fx.set("kick", 3)
            fx.burst(r.centerx, r.y - 1, 10, mix(bar_color(bars - 1), WHITE, 0.3))
        elif bars >= BAR_COUNT:
            # Past the last bar: the row shimmers, the last bar sparks
            r = bar_rect(BAR_COUNT - 1)
            fx.set("shimmer", 8)
            fx.burst(r.centerx, r.y - 1, 4, mix(bar_color(BAR_COUNT - 1), WHITE, 0.3))
        else:
            # Its sparks leave from the top of the cell, clear of the bars
            r = bar_rect(bars)
            fx.set("cap", 2)
            fx.burst(r.centerx, r.y - 1, 3, mix(bar_color(bars), WHITE, 0.4), spread=1.0, up=1.8)
        if event_type == "LCLICK" and event_data and "pos" in event_data:
            fx.ripple(event_data["pos"])

    def get_count(self):
        return self.count

    def scenery(self):
        """The screen's picture without the LCD (training's attack plays on it)."""
        return scenery(self.ui_manager)

    def get_bars(self):
        return bars_for_count(self.count)

    # ------------------------------------------------------------ drawing
    def _label(self, s):
        """The count at 1x in the Mini's own digits (two of them, each in its
        cell of three dots, a dot between; WORD_DOT pixels a dot), in its
        bar's colour with an ink rim and a drop shadow, scaled whole:
        (picture, layout x, y). Centred between the brackets by its ink, on
        the device's rows 1-5."""
        key = (self.count, s)
        if self._label_cache is None or self._label_cache[0] != key:
            color = label_color(self.count)
            d = WORD_DOT
            cells = [(4 * n + i, j) for n, ch in enumerate(count_digits(self.count))
                     for j, row in enumerate(DMM_DIGITS[ch]) for i, c in enumerate(row) if c == "#"]
            first = min(c for c, _r in cells)
            width = (max(c for c, _r in cells) - first + 1) * d
            height = 5 * d
            pad = 2
            pic = pygame.Surface((width + 2 * pad, height + 2 * pad + 3))
            pic.fill(KEY)
            spots = [((c - first) * d + pad, r * d + pad) for c, r in cells]
            for x, y in spots:                              # the drop shadow
                pic.fill((8, 10, 22), (x, y + 3, d, d))
            for x, y in spots:                              # the ink rim
                pic.fill(INK, (x - 2, y - 1, d + 4, d + 2))
                pic.fill(INK, (x - 1, y - 2, d + 2, d + 4))
            for x, y in spots:
                pic.fill(color, (x, y, d, d))
            x = round(LABEL_CENTER_X - width / 2) - pad
            y = RESULT_TOP + d - pad
            self._label_cache = (key, keyed(pic, s), x, y)
        return self._label_cache[1:]

    def label_position(self, text=None):
        """Where the count's picture lands on the screen (its top-left)."""
        ui = self.ui_manager
        s = max(1, int(ui.ui_scale))
        _pic, x, y = self._label(s)
        return ui.ui_offset_x + x * s, ui.ui_offset_y + y * s

    def _title(self, s):
        return _cached(("title", s), lambda: keyed(title_picture(), s))

    def draw(self, surface):
        ui = self.ui_manager
        s = max(1, int(ui.ui_scale))
        origin = (ui.ui_offset_x, ui.ui_offset_y)
        fx = self.fx
        fx.advance()
        showing = self.is_showing_result()
        surface.blit(backdrop(ui, "result" if showing else "count", self.in_training), (0, 0))
        if showing:
            self._draw_result(surface, origin, s)
        else:
            self._draw_counting(surface, origin, s)
        self._draw_bars(surface, origin, s, showing)
        fx.draw_sparks(surface, origin, s)
        fx.draw_ripples(surface, s)

    def _draw_counting(self, surface, origin, s):
        fx = self.fx
        title = self._title(s)
        kick = -2 if fx.get("kick") else 0
        surface.blit(title, (origin[0] + (120 - title.get_width() // s // 2) * s,
                             origin[1] + (TITLE_TOP + kick) * s))
        # The life bar: a dash a second, the one going off once near its end
        # (it blinked 5 times a second: flash safety, minigame-rework.md)
        elapsed = self._elapsed() if self.start_ticks is not None else 0
        left = max(0, DASHES - elapsed // 1000)
        ending = elapsed % 1000 > 750
        for k in range(DASHES):
            if k >= left or (k == left - 1 and ending and self.start_ticks is not None):
                continue
            r = screen_rect(origin, s, *dash_rect(k))
            surface.fill(DASH, r)
            surface.fill(DASH_LIGHT, (r.x, r.y, r.w, s))
        # The button that plays
        pictures = prompt_pictures(prompt_text(), s)
        picture = pictures[1] if fx.get("press") else (pictures[2] if fx.idle() else pictures[0])
        cx, cy = PROMPT_CENTER
        surface.blit(picture, (origin[0] + (cx - picture.get_width() // s // 2) * s, origin[1] + (cy - 8) * s))

    def _draw_result(self, surface, origin, s):
        fx = self.fx
        t = self._elapsed() - DURATION_MS
        # Flashy Effects off: the device's screen, still (the marks, the
        # brackets, the count: nothing flashes, rings or sparks)
        flair = flashy()
        # The plate flashes as the count lands
        if flair and t < 130:
            surface.fill(WHITE, screen_rect(origin, s, *PLATE_RECT))
        # The marks light from both sides inward, each white as it lights,
        # then a light runs in along them now and then (small elements, a
        # mark at a time: flash safety). Flashy Effects off: all lit, still.
        run = (t // 70) % 18 if (flair and t > 600) else -1
        for k in range(MARKS):
            if flair and t < 70 * (k + 1):
                continue
            color = WHITE if (flair and (run == k or t < 70 * (k + 1) + 70)) else mark_color(k)
            for side in (0, 1):
                r = screen_rect(origin, s, *mark_rect(side, k))
                surface.fill(color, r)
                surface.fill(mix(color, WHITE, 0.5), (r.x, r.y, s, r.h))
                surface.fill(mix(color, BLACK, 0.25), (r.right - s, r.y, s, r.h))
        # A ring bursts off the count (behind it), the brackets spark
        if flair and 0 <= t < 300:
            age = int(t) // 35
            ring = ring_picture(22 + 2 * age, s, mix(WHITE, label_color(self.count), age / 14))
            cx, cy = origin[0] + LABEL_CENTER_X * s, origin[1] + LABEL_CENTER_Y * s
            surface.blit(ring, (cx - ring.get_width() // 2, cy - ring.get_height() // 2))
        if not self._landed:
            self._landed = True
            for x0 in HOOKS:
                fx.burst(x0, RESULT_TOP + 2, 5, mix(label_color(self.count), WHITE, 0.3))
        pic, x, y = self._label(s)
        surface.blit(pic, (origin[0] + x * s, origin[1] + y * s))

    def _draw_bars(self, surface, origin, s, showing):
        fx = self.fx
        lit = self.get_bars()
        # Now and then a light runs along the lit bars
        run = (fx.tick % 45) // 2 if flashy() else -1
        shimmer = fx.get("shimmer")
        for i in range(lit):
            r = screen_rect(origin, s, *bar_rect(i))
            tones = bar_tones(bar_color(i))
            cap = WHITE if (run == i or (shimmer and (fx.tick + i) % 3 == 0)) else None
            draw_lit_bar(surface, r, s, tones, cap)
            if fx.get(("pop", i)):
                draw_rim(surface, r, s, WHITE if fx.get(("pop", i)) > 2 else mix(bar_color(i), WHITE, 0.5))
        # The bar being filled rises a quarter a press, pale
        if not showing and lit < BAR_COUNT:
            part = self.count % PRESSES_PER_BAR
            if part:
                base = bar_rect(lit)
                fill = base.h * part // PRESSES_PER_BAR
                r = screen_rect(origin, s, base.x, base.bottom - fill, base.w, fill)
                color = mix(bar_color(lit), SLOT, 0.42)
                surface.fill(color, r)
                surface.fill(mix(color, WHITE, 0.3), (r.x, r.y, 2 * s, r.h))
                surface.fill(WHITE if fx.get("cap") else mix(color, WHITE, 0.45), (r.x, r.y, r.w, s))
