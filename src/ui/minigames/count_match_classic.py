"""
Count Match Classic Minigame

A minigame similar to DummyCharge but uses SHAKE/Y events to charge from 0 to 40.
Success result depends on shake number (exactly like DummyCharge): the raw
count 0-40, banded by ``minigame_session.minigame_result`` (29 GOOD, 35
GREAT, 40 EXCELLENT).

The screen (UI rework 3.0; owner 2026-11-08: the original Pendulum has its
own COUNT!, READY! and MEGAHIT!, "the colors look great"): the PENOG's own
COUNT! (Database PENOG misc/count, its 32 x 16 dots: the top edge's
trapezoids, the word in the device's own letters, the bottom edge's
trapezoids) drawn as an LCD -- navy dots on a cream panel, a dot DOT pixels
at 1x with the dot grid showing -- over the sky of its backgrounds (the sun,
clouds). The 32 dots are centred and the edges carried on across a wide
screen (the top repeats every 17 dots, the bottom every 32, as the device's
own do). Under it a meter of the forty shakes on the same LCD (owner,
2026-11-08: no Count Match Color motifs, "USE PENOG"): navy ink on the cream,
navy ticks where GOOD (29), GREAT (35) and MAX (40) begin; the small
Pendulum under it is mono too, its screen the LCD's cream. Each shake jolts
the edges and turns them a notch (the top one way, the bottom the other),
kicks the letters and hops one, inks the next segment (it pops in a lighter
navy) with sparks and rattles the Pendulum; a new grade lights its tick in
the sun's orange and the word once, MAX bursts. Flash safety (minigame-rework.md):
nothing alternates faster than 0.2 s a state, the word lights at most once
in 1/3 s. Drawn at 1x, scaled whole, full screen at any size; the pictures
made once a size (ui.minigames.count_match.CountScreen). The battle's Count
Match Classic charge draws the same screen. With Gameplay > Flashy
Effects off (ui.fx_settings) the screen is still, as before 1.1: COUNT! in place, the
meter simply filled, no jolts, pops, lights or particles; with Animated BGs
off (Gameplay) the edges no longer drift by themselves when idle.
"""
import random

import pygame

from ui.ui_manager import UIManager
from core import runtime_globals
from ui.minigames.count_match import KEY, WHITE, CountScreen, Scenery, ease_back, mix, paint_ridge, upscale
from ui.fx_settings import animated_backgrounds, flashy

#: The sky behind (the PENOG's backgrounds): its gradient, clouds, the sun
SKY = ((58, 116, 206), (172, 214, 248))
CLOUD = ((255, 255, 255), (226, 238, 252), (186, 210, 238))
SUN = ((255, 246, 196), (255, 196, 84), (250, 128, 46))
#: The device's dots in navy on a cream LCD: (highlight, base, shadow, deep)
CREAM = ((255, 255, 250), (246, 240, 222), (214, 204, 180), (160, 146, 120))
NAVY = (18, 30, 78)
NAVY_LIGHT = (52, 80, 160)
LETTERS = ((86, 136, 226), (38, 66, 152), (20, 36, 96))
LETTER_OUTLINE = (10, 16, 46)
#: The hint's Pendulum, the original's grey-blue
HINT_BODY = ((236, 240, 250), (190, 198, 218), (120, 130, 160))

#: The original Pendulum's own screens (Database PENOG misc/ready, misc/count,
#: misc/megahit; utilities/claude/ui_rework/references/PENOG/): 32 x 16 dots,
#: '#' a dark dot
PENOG_READY = (
    "#######.#.#.#.####.#.#.#.#######",
    "#######.#.#.#.####.#.#.#.#######",
    "................................",
    "................................",
    ".####..####..###..####..#...#.#.",
    ".#...#.#....#...#.#...#.#...#.#.",
    ".#...#.#....#...#.#...#.#...#.#.",
    ".####..####.#####.#...#.#...#.#.",
    ".#...#.#....#...#.#...#..###..#.",
    ".#...#.#....#...#.#...#...#.....",
    ".#...#.####.#...#.####....#...#.",
    "................................",
    "................................",
    "#.#.#.#.################.#.#.#.#",
    "#.#.#.#.################.#.#.#.#",
    "#.#.#.#.################.#.#.#.#",
)
PENOG_COUNT = (
    "...#########...##...#########...",
    "#...#######...####...#######...#",
    "##...#####...######...#####...##",
    "................................",
    "................................",
    "..###..####.#...#.#..#.#####.##.",
    ".#....#...#.#...#.#..#...#...##.",
    ".#....#...#.#...#.##.#...#...##.",
    ".#....#...#.#...#.#.##...#...##.",
    ".#....#...#.#...#.#..#...#......",
    "..###.####...###..#..#...#...##.",
    "................................",
    "................................",
    "##...####...########...####...##",
    "#...######...######...######...#",
    "...########...####...########...",
)
PENOG_MEGAHIT = (
    "####..###..##..##..##..###..####",
    ".####..###..##....##..###..####.",
    "..####..###..##..##..###..####..",
    "................................",
    "#...#.###.####.####.#..#.#.###.#",
    "##.##.#...#....#..#.#..#.#..#..#",
    "#.#.#.#...#....#..#.#..#.#..#..#",
    "#...#.###.#.##.####.####.#..#..#",
    "#...#.#...#..#.#..#.#..#.#..#..#",
    "#...#.#...#..#.#..#.#..#.#..#...",
    "#...#.###.####.#..#.#..#.#..#..#",
    "................................",
    "..####..###..##..##..###..####..",
    ".####..###..##....##..###..####.",
    "####..###..##..##..##..###..####",
    "###..###..##..####..##..###..###",
)
#: The device's dots across its screen
DEVICE_W = 32

#: The LCD (1x): a dot's pitch (a dot and its gap), the panel's top, its rows
DOT = 6
PANEL_TOP = 44
ROWS = 16
PANEL_H = ROWS * DOT
#: COUNT!'s rows: the top edge (0-2), the word (5-10), the bottom edge (13-15)
EDGE_ROWS, WORD_ROW, BOTTOM_ROW = 3, 5, 13
#: The edges carried on past the 32 dots: the top repeats every 17, the
#: bottom every 32 (the device's own patterns)
TOP_PERIOD, BOTTOM_PERIOD = 17, 32
#: The LCD's dot grid, an ink dot's lit top and the line joining two ink dots
GRID = mix(CREAM[1], CREAM[2], 0.4)
INK_TOP = mix(NAVY, NAVY_LIGHT, 0.65)
INK_JOIN = mix(NAVY, CREAM[2], 0.3)

#: The meter: forty segments, where each grade begins (minigame_result's
#: bands: 28 or less loses), the segment and casing sizes (1x); its ink
#: and the faint unlit dots of the LCD
SEGMENTS = 40
GOOD_FROM, GREAT_FROM = 29, 35
SEG_W, SEG_GAP, SEG_H, MAX_W = 4, 1, 10, 7
SLOT = mix(CREAM[1], NAVY, 0.1)
#: Effect lengths (steps)
KICK, POP, FLASH, RATTLE = 3, 6, 3, 6
IDLE_STEPS = 30


def segment_color(i):
    """Segment *i*'s ink (0 the first shake's): the LCD's navy, all of
    them (the grades are the ticks, not colours)."""
    return NAVY


def paint_sun(surface, cx=22, cy=24):
    """The PENOG's sun at 1x, its rays round it."""
    for r, color in ((13, SUN[2]), (11, SUN[1]), (7, SUN[0])):
        pygame.draw.circle(surface, color, (cx, cy), r)
    for k in range(8):
        dx, dy = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))[k]
        for d in (16, 17, 18) if k % 2 == 0 else (15, 16):
            surface.fill(SUN[1], (cx + dx * d - (1 if dx < 0 else 0), cy + dy * d, 2, 2))


def paint_sky(surface, w, h):
    """The PENOG's sky at 1x on *surface* (its gradient already there):
    the sun in the top left, clouds by the edges."""
    paint_sun(surface)
    for x, y, size in ((w - 70, 30, 1.0), (40, h - 46, 0.8), (w - 46, h - 30, 0.6),
                       (w // 2 + 30, 14, 0.7), (w // 2 - 80, h - 20, 0.7)):
        puff(surface, x, y, size)


def puff(surface, x, y, size):
    """A pixel cloud at (x, y), *size* times the usual."""
    hi, base, lo = CLOUD
    blobs = ((0, 0, 9), (12, -5, 11), (25, 0, 8), (-10, 3, 6), (34, 4, 5))
    for dx, dy, r in blobs:
        pygame.draw.circle(surface, lo, (x + int(dx * size), y + int(dy * size) + 2), max(2, int(r * size)))
    for dx, dy, r in blobs:
        pygame.draw.circle(surface, base, (x + int(dx * size), y + int(dy * size)), max(2, int(r * size)))
    for dx, dy, r in blobs[:3]:
        pygame.draw.circle(surface, hi, (x + int(dx * size) - 1, y + int(dy * size) - 2),
                           max(1, int(r * size) - 3))


# ---------------------------------------------------------------- the device's dots
def dot_at(row, c, period):
    """*row*'s dot at column *c* (any column): the device's own inside its
    width, carried on every *period* dots outside it (from its first
    *period* dots to the left, its last to the right)."""
    n = len(row)
    if 0 <= c < n:
        return row[c]
    if c < 0:
        return row[c % period]
    return row[n - period + (c - n) % period]


def device_letters(rows):
    """A device word's letters, split at its blank columns: [(first
    column, the letter's rows)]."""
    n = len(rows[0])
    ink = [any(r[c] == "#" for r in rows) for c in range(n)]
    out, c = [], 0
    while c < n:
        if not ink[c]:
            c += 1
            continue
        start = c
        while c < n and ink[c]:
            c += 1
        out.append((start, tuple(r[start:c] for r in rows)))
    return out


def lcd_tone(y, height, tones=CREAM):
    """The LCD's colour *y* rows into a panel *height* tall: lit at the top,
    shaded at the bottom."""
    hi, base, lo, _deep = tones
    if y < 8:
        return mix(base, hi, 0.8 * (1 - y / 8))
    if y >= height - 8:
        return mix(base, lo, 0.25 + 0.5 * (y - (height - 8)) / 8)
    return base


def paint_lcd(surface, x, y, width, height, x0, row0=0, rows_total=None, tones=CREAM, grid=GRID):
    """An LCD's light at 1x on *surface*: the tone by its row (the panel
    *rows_total* dots tall, these rows from *row0*), the dot grid aligned to
    the dot at *x0* (screen columns); *grid* None: no grid (the banners)."""
    total = (rows_total or height // DOT) * DOT
    for j in range(height):
        surface.fill(lcd_tone(row0 * DOT + j, total, tones), (x, y + j, width, 1))
    if grid is None:
        return
    for j in range(DOT - 1, height, DOT):
        surface.fill(mix(lcd_tone(row0 * DOT + j, total, tones), grid, 0.6), (x, y + j, width, 1))
    first = x0 - ((x0 - x) // DOT + 1) * DOT
    for gx in range(first + DOT - 1, x + width, DOT):
        if gx >= x:
            for j in range(0, height, DOT):
                tone = mix(lcd_tone(row0 * DOT + j + 2, total, tones), grid, 0.6)
                surface.fill(tone, (gx, y + j, 1, DOT - 1))


def paint_ink(surface, cells, ox, oy, ink=NAVY, top=INK_TOP, join=INK_JOIN):
    """The ink dots *cells* ({(c, r)}) at 1x, dot (c, r) at (ox + c * DOT,
    oy + r * DOT): each DOT - 1 square with a lit top, the gap between two
    ink dots filled by a joining line."""
    d = DOT - 1
    for (c, r) in cells:
        x, y = ox + c * DOT, oy + r * DOT
        surface.fill(ink, (x, y, d, d))
        surface.fill(top, (x, y, d, 1))
        if (c + 1, r) in cells:
            surface.fill(join, (x + d, y, 1, d))
        if (c, r + 1) in cells:
            surface.fill(join, (x, y + d, d, 1))
            if (c + 1, r) in cells and (c + 1, r + 1) in cells:
                surface.fill(join, (x + d, y + d, 1, 1))


def letter_picture(glyph, colors=LETTERS, outline=LETTER_OUTLINE):
    """A device letter at 1x (keyed on KEY): its dots in the letters' tones
    (top, middle, bottom thirds), outlined, a drop shadow; drawn at (x - 1,
    y - 1) for its first dot at (x, y)."""
    d = DOT - 1
    rows, cols = len(glyph), len(glyph[0])
    out = pygame.Surface((cols * DOT + 2, rows * DOT + 3))
    out.fill(KEY)
    cells = {(c, r) for r, row in enumerate(glyph) for c, ch in enumerate(row) if ch == "#"}
    for (c, r) in cells:                                        # the shadow, the outline
        out.fill(outline, (c * DOT, r * DOT + 2, d + 2, d + 2))
    for (c, r) in cells:
        out.fill(outline, (c * DOT, r * DOT, d + 2, d + 2))
    third = max(1, rows // 3)
    for (c, r) in cells:
        tone = colors[0] if r < third else (colors[1] if r < rows - third else colors[2])
        x, y = 1 + c * DOT, 1 + r * DOT
        out.fill(tone, (x, y, d, d))
        if (c, r - 1) not in cells:
            out.fill(mix(tone, WHITE, 0.35), (x, y, d, 1))
        joint = mix(tone, outline, 0.4)
        if (c + 1, r) in cells:
            out.fill(joint, (x + d, y, 1, d))
        if (c, r + 1) in cells:
            out.fill(joint, (x, y + d, d, 1))
    return out


#: COUNT!'s letters, from the device's word rows
COUNT_LETTERS = device_letters(PENOG_COUNT[WORD_ROW:WORD_ROW + 6])


class CountMatchClassic:
    """
    Count Match Classic minigame - uses shakes instead of button presses.
    Works like DummyCharge but with SHAKE/Y input instead of A button.
    """

    def __init__(self, ui_manager: UIManager, animated_sprite=None, theme: str = "GREEN") -> None:
        self.strength = 0
        #: The full shake count, not a 14-step bar. The Pendulum's own wire
        #: picks its five attack rounds straight off this number, so the
        #: meter has to keep the resolution the player actually earned --
        #: `PENOG.MAX_CHARGE`. Everything that wants a coarser figure bands
        #: it (`minigame_session.minigame_result`) or clamps it to its own
        #: field width (DM20 and PEN20 take the first 14), so widening it
        #: costs them nothing.
        self.max_strength = 40
        self.ui_manager = ui_manager

        # The animated sprite the callers share (the screen is drawn here
        # now; it is stopped as the count starts, as before)
        self.animated_sprite = animated_sprite

        # internal state
        self.phase = "charge"

        #: Whether the screen draws its own scenery behind (the PENOG sky):
        #: the training sets it; a battle's charge draws only the LCD, the
        #: meter and the hint over the battle's own background (owner,
        #: 2026-11-08: the backgrounds are training only)
        self.scenery = False
        # The screen's clock, pictures and effects
        self.view = CountScreen(seed=40, owner="classic")
        self._pops = {}
        self._kick = self._shiver = self._flash = self._rattle = 0
        self._scroll = 0
        self._idle = 0
        self._ticks_lit = {}
        if self.animated_sprite:
            self.animated_sprite.stop()

    def update(self):
        """Update the minigame state each frame."""
        self.view.advance(self._step)

    def handle_event(self, event):
        """Process input events (shake/Y presses)."""
        event_type, event_data = event

        if event_type in ["Y", "SHAKE"]:
            runtime_globals.game_sound.play("menu")
            before = self.strength
            self.strength = min(self.strength + 1, self.max_strength)
            self._shaken(before)
            self.view.tap(event_data, NAVY_LIGHT)
            return True
        return False

    def get_strength(self):
        """The raw shake count, 0-40."""
        return self.strength

    def get_result(self):
        """The banded 0-3 quality the same shake count is worth.

        Both readings are real: the band is what a module's own battles use,
        and the raw count is what the Pendulum's wire puts in its Attack
        field. Callers take whichever their protocol asks for.
        """
        from ui.minigames.minigame_session import minigame_result
        return minigame_result("Count Match Classic", self.strength, 0)

    # ------------------------------------------------------------ effects
    def _step(self):
        self._pops = {i: n - 1 for i, n in self._pops.items() if n > 1}
        self._ticks_lit = {i: n - 1 for i, n in self._ticks_lit.items() if n > 1}
        self._kick = max(0, self._kick - 1)
        self._shiver = max(0, self._shiver - 1)
        self._flash = max(0, self._flash - 1)
        self._rattle = max(0, self._rattle - 1)
        self._idle += 1
        # Idle, the edges drift a notch now and then (an animated background;
        # never on a still screen)
        if self._idle > 12 and self.view.tick % 10 == 0 and animated_backgrounds() and flashy():
            self._scroll += 1

    def _shaken(self, before):
        """A shake's show: the edges jolt and turn, the letters kick, the
        next segment pops in with sparks; a new grade lights its tick and the
        word (the word at most once in 1/3 s), MAX bursts. None with the
        flashy effects off (the meter simply fills)."""
        view = self.view
        view.advance(self._step)
        self._idle = 0
        if not flashy():
            return
        w, h = view.size()
        self._rattle = RATTLE
        self._scroll += 1
        if self.strength == before:
            self._shiver = KICK + 1                      # past MAX: it shivers
            x, y = self._segment_rect(SEGMENTS - 1, w, h).center
            view.burst(x, y, 3, (WHITE, NAVY_LIGHT), spread=1.6, rise=1.8)
            return
        self._kick = KICK
        i = self.strength - 1
        self._pops[i] = POP
        rect = self._segment_rect(i, w, h)
        color = NAVY_LIGHT
        view.burst(rect.centerx, rect.top, 4, (WHITE, color), spread=1.4, rise=2.2, life=(6, 10))
        if self.strength in (GOOD_FROM, GREAT_FROM, SEGMENTS):
            self._ticks_lit[self.strength] = FLASH
            if view.may_flash():
                self._flash = FLASH
            big = self.strength == SEGMENTS
            view.burst(rect.centerx, rect.centery, 26 if big else 12,
                       (WHITE, color, SUN[1]) if big else (WHITE, color),
                       spread=3.6 if big else 2.4, ring=True, life=(10, 16) if big else (8, 12))

    # ------------------------------------------------------------ layout
    @staticmethod
    def _device_x(w):
        """The device's first dot column's x (1x): its 32 dots centred."""
        return w // 2 - DEVICE_W * DOT // 2

    def _meter_rect(self, w, h):
        width = (SEGMENTS - 1) * (SEG_W + SEG_GAP) + MAX_W + 6
        return pygame.Rect(w // 2 - width // 2, PANEL_TOP + PANEL_H + 10, width, SEG_H + 6)

    def _segment_rect(self, i, w, h):
        meter = self._meter_rect(w, h)
        x = meter.x + 3 + i * (SEG_W + SEG_GAP)
        return pygame.Rect(x, meter.y + 3, MAX_W if i == SEGMENTS - 1 else SEG_W, SEG_H)

    # ------------------------------------------------------------ pictures
    def _paint_back(self, surface, w, h):
        """The sky, then the LCD panel across the screen."""
        paint_sky(surface, w, h)
        self._paint_panel(surface, w, PANEL_TOP)

    def _panel_picture(self):
        """The LCD panel alone at the screen's scale (no sky: a battle's
        charge), keyed round it; drawn at (PANEL_TOP - 2) 1x."""
        view = self.view

        def paint():
            w, _h = view.size()
            out = pygame.Surface((w, PANEL_H + 4))
            out.fill(KEY)
            self._paint_panel(out, w, 2)
            return view.keyed(out)
        return view.cached(("panel",), paint)

    def _paint_panel(self, surface, w, top):
        """The LCD panel at 1x, its light at row *top*: its rims, its light
        and dot grid (the edges and letters go over it)."""
        surface.fill(NAVY, (0, top - 2, w, 1))
        surface.fill(NAVY_LIGHT, (0, top - 1, w, 1))
        paint_lcd(surface, 0, top, w, PANEL_H, self._device_x(w), rows_total=ROWS)
        surface.fill(NAVY, (0, top + PANEL_H, w, 1))
        surface.fill(mix(SKY[0], NAVY, 0.45), (0, top + PANEL_H + 1, w, 1))

    def _edge(self, top):
        """COUNT!'s top or bottom edge, opaque at the screen's scale: three
        rows of the LCD with the device's ink dots, a period wider each side
        to turn (its pixel 0 is the screen's -period dots at no turn)."""
        view = self.view

        def paint():
            w, _h = view.size()
            period = TOP_PERIOD if top else BOTTOM_PERIOD
            span = period * DOT
            width = w + 2 * span + DOT
            row0 = 0 if top else BOTTOM_ROW
            out = pygame.Surface((width, EDGE_ROWS * DOT))
            x0 = self._device_x(w) + span                  # the device's first column, in the strip
            paint_lcd(out, 0, 0, width, EDGE_ROWS * DOT, x0, row0=row0, rows_total=ROWS)
            rows = PENOG_COUNT[row0:row0 + EDGE_ROWS]
            first = -(x0 // DOT) - 1
            last = (width - x0) // DOT + 1
            cells = {(c, j) for j, row in enumerate(rows) for c in range(first, last)
                     if dot_at(row, c, period) == "#"}
            paint_ink(out, cells, x0, 0)
            return upscale(out, view.scale())
        return view.cached(("edge", top), paint)

    def _letters(self, lit=False):
        """COUNT!'s letters at the screen's scale: [(picture, first column)]."""
        view = self.view

        def paint():
            colors = tuple(mix(c, WHITE, 0.35) for c in LETTERS) if lit else LETTERS
            return [(view.keyed(letter_picture(glyph, colors)), col) for col, glyph in COUNT_LETTERS]
        return view.cached(("letters", lit), paint)

    def _casing(self):
        """The meter's casing with its empty slots and grade ticks (1x, keyed)."""
        view = self.view

        def paint():
            w, h = view.size()
            meter = self._meter_rect(w, h)
            out = pygame.Surface((meter.w, meter.h + 8))
            out.fill(KEY)
            body = pygame.Rect(0, 4, meter.w, meter.h)
            # The LCD strip: a navy rim, the cream with its light, unlit dots
            out.fill(NAVY, body)
            for y in range(body.y + 1, body.bottom - 1):
                out.fill(lcd_tone(y - body.y - 1, body.h - 2), (1, y, meter.w - 2, 1))
            for i in range(SEGMENTS):
                rect = self._segment_rect(i, w, h).move(-meter.x, -meter.y + 4)
                out.fill(SLOT, rect)
            for n in (GOOD_FROM, GREAT_FROM, SEGMENTS):
                rect = self._segment_rect(n - 1, w, h).move(-meter.x, -meter.y + 4)
                out.fill(NAVY, (rect.x, 0, 1, 4))
                out.fill(NAVY, (rect.x, body.bottom, 1, 4))
            return view.keyed(out)
        return view.cached(("casing",), paint)

    # ------------------------------------------------------------ drawing
    def draw(self, surface):
        """The PENOG's COUNT! on its LCD over the sky, the meter of the
        shakes under it."""
        view = self.view
        view.advance(self._step)
        t = view.elapsed()
        s = view.scale()
        w, h = view.size()
        if self.scenery:
            surface.blit(view.backdrop("penog_count", SKY, None, self._paint_back), (0, 0))
        else:
            surface.blit(self._panel_picture(), (0, (PANEL_TOP - 2) * s))
        # The edges: jolted by a shake, a notch further each one (the top
        # one way, the bottom the other); still with the flashy effects off
        still = not flashy()
        kick = 0 if still else self._kick
        ox = (1 if view.tick % 2 else -1) if kick else 0
        top_shift = (self._scroll % TOP_PERIOD) * DOT
        bottom_shift = (-self._scroll % BOTTOM_PERIOD) * DOT
        surface.blit(self._edge(True), ((top_shift - TOP_PERIOD * DOT + ox) * s, PANEL_TOP * s))
        surface.blit(self._edge(False), ((bottom_shift - BOTTOM_PERIOD * DOT + ox) * s,
                                         (PANEL_TOP + BOTTOM_ROW * DOT) * s))
        # The device's letters drop in, kick with a shake, the newest's hops
        x0 = self._device_x(w)
        y0 = PANEL_TOP + WORD_ROW * DOT + (1 if kick > 1 else 0)
        pops = self._pops
        hop = (self.strength - 1) % len(COUNT_LETTERS) if pops.get(self.strength - 1, 0) > POP - 3 else None
        letters = self._letters(bool(self._flash) and not still)
        for i, (pic, col) in enumerate(letters):
            start = 0.03 * i
            if still:
                dy = 0
            elif t < start:
                continue
            else:
                dy = int(-18 * (1 - ease_back((t - start) / 0.18)))
                if hop == i:
                    dy -= 3
            surface.blit(pic, ((x0 + col * DOT - 1 + ox) * s, (y0 - 1 + dy) * s))
        self._draw_meter(surface, w, h, s, still)
        view.draw_hint(surface, w // 2, h - 62, CREAM[1], self._rattle, self._idle > IDLE_STEPS,
                       word_color=(255, 250, 220), line_color=NAVY, body=HINT_BODY)
        view.draw_sparks(surface)
        view.draw_rings(surface)

    def _lit_meter(self):
        """Every segment lit (1x, keyed): the filled part of it is drawn."""
        view = self.view

        def paint():
            w, h = view.size()
            meter = self._meter_rect(w, h)
            out = pygame.Surface((meter.w, meter.h))
            out.fill(KEY)
            for i in range(SEGMENTS):
                rect = self._segment_rect(i, w, h).move(-meter.x, -meter.y)
                out.fill(NAVY, rect)
                out.fill(INK_TOP, (rect.x, rect.y, rect.w, 1))
            return view.keyed(out)
        return view.cached(("lit_meter",), paint)

    def _draw_meter(self, surface, w, h, s, still=False):
        """The casing, the filled part of the lit meter over it, then the
        moment's touches: the newest segments popping, a light running up,
        MAX pulsing (0.27 s a state), a new grade's ticks lit once (none of
        them when *still*)."""
        meter = self._meter_rect(w, h)
        dx = (1 if self.view.tick % 2 else -1) if self._shiver and not still else 0
        surface.blit(self._casing(), ((meter.x + dx) * s, (meter.y - 4) * s))
        filled = min(self.strength, SEGMENTS)
        if filled:
            end = self._segment_rect(filled - 1, w, h).right - meter.x
            surface.blit(self._lit_meter(), ((meter.x + dx) * s, meter.y * s), (0, 0, end * s, meter.h * s))
        if still:
            return
        run = self.view.tick % 60
        if run < filled and run not in self._pops:
            rect = self._segment_rect(run, w, h).move(dx, 0)
            surface.fill(NAVY_LIGHT, (rect.x * s, rect.y * s, rect.w * s, rect.h * s))
        if filled == SEGMENTS and (self.view.tick // 8) % 2:
            rect = self._segment_rect(SEGMENTS - 1, w, h).move(dx, 0)
            surface.fill(NAVY_LIGHT, (rect.x * s, rect.y * s, rect.w * s, rect.h * s))
        for i, pop in self._pops.items():
            if i >= filled:
                continue
            rect = self._segment_rect(i, w, h).move(dx, 0)
            color = NAVY_LIGHT if pop > POP - 2 else NAVY
            surface.fill(color, (rect.x * s, (rect.y - 1) * s, rect.w * s, (rect.h + 2) * s))
        for n in self._ticks_lit:
            rect = self._segment_rect(n - 1, w, h)
            surface.fill(SUN[1], ((rect.x - 1 + dx) * s, (meter.y - 4) * s, 3 * s, 4 * s))
            surface.fill(SUN[1], ((rect.x - 1 + dx) * s, meter.bottom * s, 3 * s, 4 * s))


# ====================================================================== the attacks' scenery
def puff_picture(size):
    """A PENOG cloud (puff) at 1x on KEY, *size* times the usual."""
    pad = int(17 * size) + 2
    out = pygame.Surface((int(58 * size) + 4, int(30 * size) + 4))
    out.fill(KEY)
    puff(out, pad, pad, size)
    return out


def paint_classic_scene(out, w, h):
    """Count Match Classic's scenery under the training's attacks: the
    PENOG's sky (its gradient, the sun) over its landscape (its background's
    tan hills fading into the haze, a green meadow, a few pines on the left,
    away from the pets); its clouds drift over it. 1x, painted once."""
    rng = random.Random(40)
    horizon = h - 52
    for y in range(horizon):
        out.fill(mix(SKY[0], SKY[1], y / max(1, horizon - 1)), (0, y, w, 1))
    paint_sun(out, w * 2 // 5, 40)                      # clear of the hit counter at the top left
    paint_ridge(out, rng, w, horizon, horizon - 6, horizon - 36, (18, 36),
                ((238, 204, 160), (214, 174, 132), (184, 142, 108), (196, 220, 236)))
    for y in range(horizon, h):
        out.fill(mix((140, 210, 116), (76, 156, 88), (y - horizon) / max(1, h - horizon)), (0, y, w, 1))
    out.fill((92, 168, 96), (0, horizon, w, 1))
    for _ in range(w // 4):
        x, y = rng.randrange(w), rng.randrange(horizon + 4, h - 1)
        out.fill((176, 230, 138), (x, y - 1, 1, 2))
        out.fill((104, 180, 100), (x + 1, y, 1, 2))
    for x, height in ((6, 30), (20, 40), (34, 26), (46, 34)):
        base = horizon + 6
        for j in range(height):
            half = 1 + j * 7 // height
            out.fill((40, 108, 74) if j % 6 < 5 else (30, 88, 62), (x - half, base - height + j, 2 * half + 1, 1))
            out.fill((70, 140, 92), (x - half, base - height + j, 1, 1))
        out.fill((96, 70, 52), (x - 1, base, 3, 4))


def classic_scenery():
    """Count Match Classic's attack scenery (Training.make_backdrop)."""
    return Scenery("classic_scene", paint_classic_scene, (
        (lambda: puff_picture(1.0), 22, 0.25, -3.0),
        (lambda: puff_picture(0.7), 6, 0.7, -4.0),
        (lambda: puff_picture(0.6), 58, 0.95, -2.2),
    ))
