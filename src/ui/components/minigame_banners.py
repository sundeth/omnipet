"""
Minigame Banners - a minigame's own READY and result banners, animated
(UI rework 3.0, 2026-11-07).

The training minigames show their READY and their result (BAD, GOOD, GREAT,
EXCELLENT, MEGAHIT; the iC's READY, START, CLEAR) on the full-screen
``AnimatedSprite``. Owner, 2026-11-07: slight animations instead of a fixed
sprite, each minigame its own banners in the motifs of its device's screens
(made by us, colours free); READY in step with its sound's beeps. The device
screens per minigame are listed in utilities/claude/docs/minigames.md.

``MinigameBanners`` is an AnimatedSprite that plays a minigame's own set for
the banners in it and leaves everything else (the impact screen) to
AnimatedSprite. A minigame names its set (``Training.BANNERS``, a module of
``ui.banners``: ``ui/banners/<name>.py`` with ``SET = {name: banner}``), so
each set is a file of its own:

    class DummyTraining(Training):
        BANNERS = "dm20_oem"

A banner is any object with ``draw(player, surface, t)`` (``t`` seconds since
it started; the player gives the scale, the 1x screen size, a cache, the
beats, the shared sparkles); two kinds are here:

    Banner       a word on a band, drawn in code: the band opens from the
                 middle, chevrons run in from its ends, the letters (a 5x7
                 pixel font) drop in one after another and settle with a
                 bounce, a ripple and a shine run across them; sparkles
                 (GREAT, EXCELLENT), a slump (BAD)
    StripBanner  frames drawn by us in a device's motif (a PNG strip, frames
                 side by side, 1x), on a background colour; played in a loop
                 or stepped on the beats; the shared shine and sparkles

READY's beats: the READY sound's beeps (``utils.sound_beats``, as fractions of
its length, scaled to the READY's duration; muted, the same fractions) reach
the banner as ``player.beats``: a Banner pulses on each (its edges flash, the
chevrons step, the word jolts) and bursts on the last (GO). Other banners get
no beats.

Cheap for a Pi Zero 2W: backgrounds, bands and letters are made once per
size; a frame is one full-screen blit, a blit a letter, a few small fills.
"""
import importlib
import math

import pygame

from core import runtime_globals
from ui.components.animated_sprite import AnimatedSprite
from ui.fx_settings import flashy

#: A 5x7 pixel font for the banners' words
GLYPHS = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", ".#.#.", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "-": (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("#####", "...#.", "..#..", "...#.", "....#", "#...#", ".###."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": ("..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."),
}
#: A letter's pixel (1x; a long word's smaller, to fit), the gap between
#: letters, the outline
BLOCK, LONG_BLOCK, GAP, OUTLINE = 5, 4, 2, 2
#: The band (1x): its height
BAND_H = 64
KEY = (255, 0, 255)
WHITE = (255, 255, 255)

_SPARKLE = (
    ("...#...", "...#...", "..###..", "#######", "..###..", "...#...", "...#..."),
    ("...#...", "..###..", "#######", "..###..", "...#..."),
    ("..#..", ".###.", "..#.."),
)


def mix(a, b, t):
    """*a* moved *t* of the way to *b*."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def trim(glyph):
    """*glyph*'s rows cut to the columns that have ink."""
    cols = [i for i in range(len(glyph[0])) if any(row[i] == "#" for row in glyph)]
    first, last = (cols[0], cols[-1]) if cols else (0, 0)
    return tuple(row[first:last + 1] for row in glyph)


def glyph_surface(glyph, colors, outline, block):
    """One trimmed glyph at 1x: its blocks in their rows' tones (top two,
    the middle, bottom two; a glyph is seven rows unless a set brings its
    device's own), an outline and a drop shadow; keyed on KEY."""
    rows = len(glyph)
    size_w, size_h = len(glyph[0]) * block + 2 * OUTLINE, rows * block + 2 * OUTLINE + 2
    out = pygame.Surface((size_w, size_h))
    out.fill(KEY)
    cells = [(i, j) for j, row in enumerate(glyph) for i, c in enumerate(row) if c == "#"]
    for i, j in cells:
        out.fill(outline, (i * block, j * block + 2, block + 2 * OUTLINE, block + 2 * OUTLINE))
    for i, j in cells:
        out.fill(outline, (i * block, j * block, block + 2 * OUTLINE, block + 2 * OUTLINE))
    top, mid, bottom = colors
    for i, j in cells:
        color = top if j < 2 else (mid if j < rows - 2 else bottom)
        out.fill(color, (OUTLINE + i * block, OUTLINE + j * block, block, block))
    return out


def render_word(text, block, colors, outline, gap=GAP):
    """*text* in the banners' pixel font at 1x: letters as wide as their ink,
    *colors* (top, middle, bottom rows), an *outline* and a drop shadow. A
    character the font lacks (a space too) leaves a letter's gap. Returns a
    surface keyed on KEY."""
    glyphs = [trim(GLYPHS[ch]) if ch in GLYPHS else None for ch in text.upper()]
    widths = [len(g[0]) * block if g else 3 * block for g in glyphs]
    total = sum(widths) + gap * (len(glyphs) - 1)
    out = pygame.Surface((max(1, total + 2 * OUTLINE), 7 * block + 2 * OUTLINE + 2))
    out.fill(KEY)
    x = 0
    for glyph, width in zip(glyphs, widths):
        if glyph:
            out.blit(glyph_surface(glyph, colors, outline, block), (x, 0))
        x += width + gap
    out.set_colorkey(KEY)
    return out


def ease_back(t):
    """0..1 with a small overshoot at the end (a landing)."""
    t = max(0.0, min(1.0, t))
    c = 1.7
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def letter_timing(beats):
    """When a banner's letters drop in: (the first's start, the gap between
    letters, a letter's drop), in seconds. READY (it has beats) has its word
    on screen from its first beep: the letters start on it and land within
    about 0.35 s (owner, 2026-11-08: READY showing only on the second beep
    "looks weird"). The results take their time."""
    if beats:
        return beats[0], 0.03, 0.17
    return 0.15, 0.06, 0.22


def beat_steps(beats, t, steps=3):
    """How many of READY's *steps* are lit at *t*: one on each beep, the
    first on the first beep (owner, 2026-11-08: "1 per beep"), all of them
    from the last (GO). 0 before the first beep or without beats."""
    if not beats:
        return 0
    passed = sum(1 for b in beats if t >= b)
    return steps if passed >= len(beats) else min(steps, passed)


# ---------------------------------------------------------------- GO
_SPARKLE_CACHE = {}


def sparkle_picture(size, color, scale):
    """A twinkle star (*size* 0 the largest, 2 the smallest) in *color* at
    screen *scale*, keyed; made once."""
    key = (size, tuple(color), scale)
    pic = _SPARKLE_CACHE.get(key)
    if pic is None:
        rows = _SPARKLE[size]
        pic = pygame.Surface((len(rows[0]), len(rows)))
        pic.fill(KEY)
        for j, row in enumerate(rows):
            for i, c in enumerate(row):
                if c == "#":
                    pic.fill(color, (i, j, 1, 1))
        if scale > 1:
            pic = pygame.transform.scale(pic, (pic.get_width() * scale, pic.get_height() * scale))
        pic.set_colorkey(KEY, pygame.RLEACCEL)
        if len(_SPARKLE_CACHE) > 96:
            _SPARKLE_CACHE.clear()
        _SPARKLE_CACHE[key] = pic
    return pic


#: GO's burst: how long it lasts (s), its stars, its reach (1x pixels)
GO_BURST_S = 0.6
GO_BURST_STARS = 10
GO_BURST_REACH = (20, 110)


def go_burst(surface, since, color, scale, cx, cy):
    """READY's last beep, GO, in every minigame (owner, 2026-11-10: "the
    last beep of ready particle effects seem to differ"; one for all): ten
    stars flying out from (*cx*, *cy*) (1x) on a flat ring, white and the
    minigame's *color* in turn, large then small, *since* seconds after the
    beep. Nothing else bursts at GO: a minigame's own READY (the Count
    Matches') calls this too. Ten small blits; no state."""
    if since < 0 or since > GO_BURST_S or not flashy():
        return
    near, far = GO_BURST_REACH
    r = near + int(far * ease_out(since / GO_BURST_S))
    for k in range(GO_BURST_STARS):
        angle = k * 2 * math.pi / GO_BURST_STARS + 0.3
        x = cx + int(math.cos(angle) * r)
        y = cy + int(math.sin(angle) * r * 0.55)
        pic = sparkle_picture(0 if since < 0.3 else 1, WHITE if k % 2 else color, scale)
        surface.blit(pic, (x * scale - pic.get_width() // 2, y * scale - pic.get_height() // 2))


# ---------------------------------------------------------------- banners
class Banner:
    """A word on a band, drawn in code (see the module docstring)."""

    def __init__(self, word, band, letters, outline, sparkles=0, slump=False, shine=True,
                 background=((12, 14, 30), (28, 22, 50)), stripes=(34, 36, 62), rivets=True, glyphs=None):
        self.word = word
        #: The letters' shapes: the banners' 5x7 font, or a device's own
        #: ({character: rows}; owner, 2026-11-10: READY "using the correct
        #: font", the devices' standard READY!)
        self.glyphs = glyphs or GLYPHS
        #: The band's colour; the letters' (top, middle, bottom) rows; their outline
        self.band = band
        self.letters = letters
        self.outline = outline
        self.sparkles = sparkles
        self.slump = slump
        self.shine = shine
        #: The screen behind: a gradient (top, bottom), faint diagonal stripes
        self.background = background
        self.stripes = stripes
        self.rivets = rivets

    # -- pictures
    def _background(self, player, open_width=None):
        s = player.scale()
        w, h = player.size()
        key = ("bg", id(self), open_width, s, w, h)
        picture = player.cache.get(key)
        if picture is None:
            out = pygame.Surface((w, h))
            top, bottom = self.background
            for y in range(h):
                out.fill(mix(top, bottom, y / max(1, h - 1)), (0, y, w, 1))
            if self.stripes:
                for x in range(-h, w, 12):
                    for y in range(0, h, 2):
                        out.fill(self.stripes, (x + y, y, 1, 1))
            self._band(out, w, h, open_width)
            picture = pygame.transform.scale(out, (w * s, h * s)) if s > 1 else out
            player.remember(key, picture)
        return picture

    def _band(self, out, w, h, open_width=None):
        y0 = h // 2 - BAND_H // 2
        width = w if open_width is None else max(2, int(open_width))
        x0 = w // 2 - width // 2
        base = self.band
        rows = (
            (2, (8, 10, 20)),
            (2, mix(base, WHITE, 0.55)),
            (BAND_H // 2 - 6, mix(base, WHITE, 0.12)),
            (BAND_H // 2 - 2, base),
            (2, mix(base, (0, 0, 0), 0.4)),
            (2, (8, 10, 20)),
        )
        y = y0
        for height, color in rows:
            out.fill(color, (x0, y, width, height))
            y += height
        if self.rivets:
            rivet = mix(base, (0, 0, 0), 0.5)
            for x in range(x0 + 6, x0 + width - 4, 16):
                out.fill(rivet, (x, y0 + 6, 2, 2))
                out.fill(rivet, (x, y0 + BAND_H - 8, 2, 2))

    def _letters(self, player, kind="plain"):
        """The word's letters at screen scale: [(surface, x, y)] at rest,
        *kind* plain, lit (the shine) or dim (BAD's slump)."""
        s = player.scale()
        w, h = player.size()
        key = ("letters", id(self), kind, s, w, h)
        letters = player.cache.get(key)
        if letters is None:
            colors = self.letters
            if kind == "lit":
                colors = tuple(mix(c, WHITE, 0.75) for c in colors)
            elif kind == "dim":
                colors = tuple(mix(c, self.band, 0.45) for c in colors)
            block = BLOCK if len(self.word) <= 6 else LONG_BLOCK
            # Each letter as wide as its ink (D, B and ! leave columns empty:
            # a fixed cell left the word off-centre)
            glyphs = [trim(self.glyphs[ch]) for ch in self.word if ch in self.glyphs]
            widths = [len(g[0]) * block for g in glyphs]
            total = sum(widths) + GAP * (len(glyphs) - 1)
            x = (w - total) // 2
            y = (h - max(len(g) for g in glyphs) * block) // 2
            letters = []
            for glyph, width in zip(glyphs, widths):
                pic = glyph_surface(glyph, colors, self.outline, block)
                pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s)) if s > 1 else pic
                pic.set_colorkey(KEY, pygame.RLEACCEL)
                letters.append((pic, (x - OUTLINE) * s, (y - OUTLINE) * s))
                x += width + GAP
            player.remember(key, letters)
        return letters

    # -- drawing
    def draw(self, player, surface, t):
        s = player.scale()
        w, h = player.size()
        beats = player.beats
        # The band opens from a third of the screen (held before READY's
        # sound starts, it shows as a band, not a sliver)
        opening = min(1.0, max(0.0, t) / 0.18)
        width = None if opening >= 1 else max(2, int(w * (0.35 + 0.65 * (1 - (1 - opening) ** 2))))
        surface.blit(self._background(player, width), (0, 0))
        y0 = (h // 2 - BAND_H // 2) * s
        # A beat (or the band opening) flashes its edges; the last is GO
        flash = 0.18 <= t < 0.28 or any(0 <= t - b < 0.1 for b in beats[1:])
        go = bool(beats) and 0 <= t - beats[-1] < 0.22
        if flash or go:
            thick = 4 if go else 2
            surface.fill(WHITE, (0, y0, w * s, thick * s))
            surface.fill(WHITE, (0, y0 + (BAND_H - thick) * s, w * s, thick * s))
        self._chevrons(player, surface, t, w, h, s)
        letters = self._letters(player)
        dim = self._letters(player, "dim") if self.slump else None
        lit = self._letters(player, "lit") if self.shine else None
        start0, stagger, drop_time = letter_timing(beats)
        n = len(letters)
        landed_all = start0 + stagger * n + drop_time
        shine_x = None
        if lit is not None and t > landed_all:
            phase = (t - landed_all) % 1.4
            if phase < 0.35:
                first, last = letters[0], letters[-1]
                span = last[1] + last[0].get_width() - first[1]
                shine_x = first[1] - 10 * s + int((span + 20 * s) * phase / 0.35)
        jolt = any(0 <= t - b < 0.08 for b in beats[2:])
        for i, (pic, x, y) in enumerate(letters):
            start = start0 + stagger * i
            if t < start:
                continue
            drop = 1 - ease_back((t - start) / drop_time)
            dy = int(-36 * s * drop)
            if not self.slump and t > landed_all and ((t - landed_all) * 8 - i) % 12 < 1:
                dy -= s                                 # the ripple
            if jolt:
                dy -= 2 * s
            if self.slump:
                sag = t - (landed_all + 0.15 + 0.12 * i)
                if sag > 0:
                    pic = dim[i][0]
                    dy += int(min(1.0, sag / 0.15) * 4 * s)
            surface.blit(lit[i][0] if go and lit else pic, (x, y + dy))
            if shine_x is not None and not go:
                band = pygame.Rect(shine_x, 0, 6 * s, pic.get_height())
                area = band.move(-x, 0).clip(pygame.Rect(0, 0, pic.get_width(), pic.get_height()))
                if area.w > 0:
                    surface.blit(lit[i][0], (x + area.x, y + dy), area)
        if self.sparkles and t > 0.2:
            player.sparkles(surface, self.sparkles, t, mix(self.band, WHITE, 0.6))
        if beats and t >= beats[-1]:
            player.burst(surface, t - beats[-1], mix(self.band, WHITE, 0.6))

    def _chevrons(self, player, surface, t, w, h, s):
        """Three chevrons at each end of the band. READY: they light from the
        outside in, one more on each beep from the first, white from GO.
        Otherwise a light runs inward, each chevron lit 0.2 s (flash safety:
        nothing alternates faster, minigame-rework.md)."""
        beats = player.beats
        color = mix(self.band, WHITE, 0.7)
        dark = mix(self.band, (0, 0, 0), 0.35)
        if beats:
            lit_n = beat_steps(beats, t)
            go = t >= beats[-1]
            lit = set(range(lit_n))
            if go:
                color = mix(color, WHITE, 0.6)
        else:
            if t < 0.18:
                return
            lit = {int(t * 5) % 3}
        cy = h // 2
        for k in range(3):
            c = color if k in lit else dark
            for side in (-1, 1):
                x0 = (6 + k * 7) if side < 0 else (w - 8 - k * 7)      # mirrored
                for j in range(-4, 5):
                    dx = (4 - abs(j)) * (1 if side < 0 else -1)
                    surface.fill(c, ((x0 + dx) * s, (cy + j) * s, 2 * s, s))


class StripBanner:
    """Frames drawn by us in a device's motif: a PNG strip of *frames* frames
    side by side (1x), centred on a *background* colour, played every
    *frame_ms* (looping) or, given *beat_frames* (a frame per beat), stepped
    on READY's beats; it slides in from above at the start. *shine* and
    *sparkles* as a Banner's."""

    def __init__(self, path, frames=1, frame_ms=250, background=(0, 0, 0), beat_frames=None,
                 sparkles=0, sparkle_color=WHITE, slide=True):
        self.path = path
        self.count = max(1, frames)
        self.frame_ms = frame_ms
        self.background = background
        self.beat_frames = beat_frames
        self.sparkles = sparkles
        self.sparkle_color = sparkle_color
        self.slide = slide

    def _frames(self, player):
        s = player.scale()
        key = ("strip", self.path, s)
        frames = player.cache.get(key)
        if frames is None:
            from utils.asset_utils import image_load
            strip = image_load(self.path).convert_alpha()
            width = strip.get_width() // self.count
            frames = []
            for i in range(self.count):
                frame = strip.subsurface((i * width, 0, width, strip.get_height())).copy()
                if s > 1:
                    frame = pygame.transform.scale(frame, (frame.get_width() * s, frame.get_height() * s))
                frames.append(frame)
            player.remember(key, frames)
        return frames

    def draw(self, player, surface, t):
        frames = self._frames(player)
        beats = player.beats
        if self.beat_frames and beats:
            passed = max(0, sum(1 for b in beats if t >= b) - 1)
            index = self.beat_frames[min(passed, len(self.beat_frames) - 1)]
        else:
            index = int(t * 1000 / self.frame_ms) % len(frames)
        frame = frames[index % len(frames)]
        surface.fill(self.background)
        sw, sh = surface.get_size()
        dy = int(-(1 - ease_back(t / 0.25)) * frame.get_height() * 0.5) if self.slide else 0
        surface.blit(frame, ((sw - frame.get_width()) // 2, (sh - frame.get_height()) // 2 + dy))
        if self.sparkles and t > 0.25:
            player.sparkles(surface, self.sparkles, t, self.sparkle_color)
        if beats and t >= beats[-1]:
            player.burst(surface, t - beats[-1], self.sparkle_color)


class ImpactBanner:
    """The impact screen: the device's two pictures (``Combat_Impact1`` and
    ``2``: a yellow blast round a skull on black, then the same inverted)
    alternating every 1/3 s, as they always have (owner, 2026-11-08: faster
    blinking drew complaints of epilepsy risk; this is the speed kept).

    Our part is its arrival only (owner, 2026-11-10: the impact animation
    shared between the modes is "too much"; 2026-11-08, round 3, it was
    already "a little too much"): the skull (cut out of the pictures, 7x7
    dots of 6 px) punches in big and lands with a squash and a stretch, a
    few pieces fly off in the target's colours (``player.impact_colors``).
    After that the two pictures alternate as on the device and nothing else
    moves: no opening square, jolts, rings, stars or squashes on the changes
    (all removed 2026-11-10).

    Cheap: the two pictures, without their skulls, are made once a size (one
    full-screen blit a frame); the skull a blit; the pieces small fills,
    their paths worked out from the time (no state).
    """

    #: Each picture's time on screen
    PERIOD = 1 / 3
    #: The skull's box in the pictures (1x): its left, top; its dots and their size
    SKULL_X, SKULL_Y, SKULL_DOTS, DOT = 99, 99, 7, 6
    #: The skull's landing: (until, dot width, dot height); then DOT square
    LANDING = ((0.05, 0, 0), (0.10, 8, 8), (0.14, 7, 7), (0.18, 7, 5), (0.22, 5, 7))
    #: The pieces that fly off as the screen opens
    DEBRIS = 6

    def __init__(self, names=("Impact1", "Impact2")):
        self.names = names

    # -- pictures
    def _parts(self, player):
        """[(field, skull dots, background)] a picture: the picture without
        its skull at screen scale, the skull's dot colours (None where the
        field shows through), the colour round the picture."""
        s = player.scale()
        key = ("impact", self.names, s)
        parts = player.cache.get(key)
        if parts is None:
            from utils.asset_utils import image_load, ui_sprite_path
            parts = []
            n, d = self.SKULL_DOTS, self.DOT
            box = pygame.Rect(self.SKULL_X, self.SKULL_Y, n * d, n * d)
            for name in self.names:
                art = image_load(ui_sprite_path(f"Combat_{name}")).convert()
                ground = tuple(art.get_at((box.x - 3, box.centery)))[:3]
                dots = [[None] * n for _ in range(n)]
                for j in range(n):
                    for i in range(n):
                        c = tuple(art.get_at((box.x + i * d + d // 2, box.y + j * d + d // 2)))[:3]
                        dots[j][i] = None if c == ground else c
                field = art.copy()
                field.fill(ground, box)
                if s > 1:
                    field = pygame.transform.scale(field, (field.get_width() * s, field.get_height() * s))
                parts.append((field, dots, tuple(art.get_at((0, 0)))[:3]))
            player.remember(key, parts)
        return parts

    def _skull(self, player, index, dots, dw, dh):
        s = player.scale()
        key = ("impact_skull", self.names, index, dw, dh, s)
        picture = player.cache.get(key)
        if picture is None:
            n = len(dots)
            out = pygame.Surface((n * dw, n * dh))
            out.fill(KEY)
            for j, row in enumerate(dots):
                for i, c in enumerate(row):
                    if c is not None:
                        out.fill(c, (i * dw, j * dh, dw, dh))
            if s > 1:
                out = pygame.transform.scale(out, (out.get_width() * s, out.get_height() * s))
            out.set_colorkey(KEY, pygame.RLEACCEL)
            picture = out
            player.remember(key, picture)
        return picture

    @classmethod
    def _debris(cls):
        """The pieces' paths: (start, angle, speed, size, colour index, life)
        -- one small burst as the screen opens."""
        import random
        rng = random.Random(31)
        return [(0.04, rng.uniform(0, 2 * math.pi), rng.uniform(2.0, 4.5), 2, k % 4, rng.randint(11, 16))
                for k in range(cls.DEBRIS)]

    # -- drawing
    def draw(self, player, surface, t):
        s = player.scale()
        w, h = player.size()
        t = max(0.0, t)
        parts = self._parts(player)
        n = int(t / self.PERIOD)
        index = n % len(parts)
        field, dots, ground = parts[index]
        ox, oy = (w - 240) // 2, (h - 240) // 2
        surface.fill(ground)
        surface.blit(field, (ox * s, oy * s))
        cx, cy = ox + 120, oy + 120
        # The pieces, while the first picture shows
        if n == 0:
            colors = getattr(player, "impact_colors", None) or ((255, 255, 255), (255, 150, 40), (120, 50, 10),
                                                                (255, 236, 160))
            debris = player.cache.get("impact_debris")
            if debris is None:
                debris = self._debris()
                player.remember("impact_debris", debris)
            for start, angle, speed, size, c, life in debris:
                a = (t - start) * 30
                if not 0 <= a < life:
                    continue
                x = cx + math.cos(angle) * speed * a * (1 - a / (2.5 * life))
                y = cy + math.sin(angle) * speed * a * (1 - a / (2.5 * life)) + 0.11 * a * a
                size = size if a < life - 3 else 1
                surface.fill(colors[c % len(colors)], (int(x) * s, int(y) * s, size * s, size * s))
        # The skull: punched in and landing, then as the device draws it
        dw = dh = self.DOT
        if n == 0:
            for until, lw, lh in self.LANDING:
                if t < until:
                    dw, dh = lw, lh
                    break
        if dw:
            skull = self._skull(player, index, dots, dw, dh)
            surface.blit(skull, ((cx * s) - skull.get_width() // 2,
                                 cy * s - skull.get_height() // 2 + (dh - self.DOT) * s))


#: The impact screen of every set that has none of its own
DEFAULT_IMPACT = ImpactBanner()
#: With Flashy Effects off a banner is drawn at this moment of it, still
STILL_AT = 2.0


# ---------------------------------------------------------------- the player
def load_set(name):
    """The banner set *name* (``ui/banners/<name>.py``'s SET), or None."""
    if not name:
        return None
    if isinstance(name, dict):
        return name
    try:
        return importlib.import_module(f"ui.banners.{name}").SET
    except (ImportError, AttributeError):
        return None


class MinigameBanners(AnimatedSprite):
    """An AnimatedSprite that plays a minigame's own banners (*banners*: a set
    or its name); what the set lacks, AnimatedSprite plays."""

    #: play_<method> -> the set's banner name
    NAMES = {"ready": "ready", "bad": "bad", "good": "good", "great": "great",
             "excellent": "excellent", "megahit": "megahit", "ic20_ready": "ready",
             "ic20_start": "start", "ic20_clear": "clear", "shuffle_title": "shuffle",
             "shuffle_select": "select"}

    def __init__(self, ui_manager, banners):
        super().__init__(ui_manager)
        self.banners = load_set(banners) or {}
        self._banner = None
        self.cache = {}
        self.beats = ()
        #: The impact screen's hit (1-3) and debris colours, set by the training
        self.impact_power = 2
        self.impact_colors = None

    # ------------------------------------------------------------ playing
    def play_banner(self, name, duration_seconds, beats=()):
        """Play the set's *name* for *duration_seconds*; False when the set
        has none."""
        banner = self.banners.get(name)
        if banner is None:
            return False
        self._start(banner, duration_seconds, beats)
        return True

    def _start(self, banner, duration_seconds, beats=()):
        self._banner = banner
        self.beats = tuple(beats)
        self.sprites = [None]                 # AnimatedSprite's "something to show"
        self.background_colors = [(0, 0, 0)]
        self.is_playing = True
        self.manual_mode = False
        self.animation_duration = duration_seconds
        self.start_time = pygame.time.get_ticks()

    def play_impact(self, duration_seconds=1.0):
        """The impact screen: the set's own, or the shared ImpactBanner
        (the device's two pictures with weight round them); with Flashy
        Effects off, the two pictures alone, as before 1.1."""
        if not flashy():
            self._banner = None
            self.beats = ()
            super().play_impact(duration_seconds)
            return
        self._start(self.banners.get("impact") or DEFAULT_IMPACT, duration_seconds)

    def _play_or_default(self, method, duration_seconds, beats=()):
        if not self.play_banner(self.NAMES[method], duration_seconds, beats):
            self._banner = None
            getattr(super(), "play_" + method)(duration_seconds)

    def play_ready(self, duration_seconds=1.0, sound="training_ready"):
        """READY, on the beats of *sound* (a device's own READY: the Twin's)."""
        from utils.sound_beats import ready_beats
        self._play_or_default("ready", duration_seconds, ready_beats(duration_seconds, sound))

    def play_ic20_ready(self, duration_seconds=1.0):
        from utils.sound_beats import ready_beats
        self._play_or_default("ic20_ready", duration_seconds, ready_beats(duration_seconds, "ic20_ready"))

    def play_ic20_start(self, duration_seconds=1.0):
        self._play_or_default("ic20_start", duration_seconds)

    def play_ic20_clear(self, duration_seconds=1.0):
        self._play_or_default("ic20_clear", duration_seconds)

    def play_shuffle_title(self, duration_seconds=1.0):
        self._play_or_default("shuffle_title", duration_seconds)

    def play_shuffle_select(self, duration_seconds=1.0):
        self._play_or_default("shuffle_select", duration_seconds)

    def play_bad(self, duration_seconds=1.0):
        self._play_or_default("bad", duration_seconds)

    def play_good(self, duration_seconds=1.0):
        self._play_or_default("good", duration_seconds)

    def play_great(self, duration_seconds=1.0):
        self._play_or_default("great", duration_seconds)

    def play_excellent(self, duration_seconds=1.0):
        self._play_or_default("excellent", duration_seconds)

    def play_megahit(self, duration_seconds=1.0):
        self._play_or_default("megahit", duration_seconds)

    def set_animation_data(self, sprites, background_colors=None, frame_rate=3):
        # Any other screen (the impact) is AnimatedSprite's own
        self._banner = None
        self.beats = ()
        super().set_animation_data(sprites, background_colors, frame_rate)

    def update(self):
        if self._banner is None:
            super().update()
            return
        # A banner holds (its idle motion going on) until it is stopped or
        # another one plays: its duration is a guide, not an end. The phase
        # around it is counted in frames, so on a slow frame rate it outlasts
        # the banner's seconds, and READY used to vanish to a blank screen
        # (and a result played again where a minigame replays a stopped one).
        # Every training flow stops it itself: READY's end, START after the
        # iC's READY, the reward screen.

    # ------------------------------------------------------------ for the banners
    def scale(self):
        return max(1, int(runtime_globals.UI_SCALE))

    def size(self):
        """The screen at 1x."""
        s = self.scale()
        return runtime_globals.SCREEN_WIDTH // s, runtime_globals.SCREEN_HEIGHT // s

    def remember(self, key, value):
        if len(self.cache) > 60:
            self.cache = {}
        self.cache[key] = value

    def sparkle_picture(self, size, color):
        return sparkle_picture(size, color, self.scale())

    def sparkles(self, surface, count, t, color):
        """*count* stars twinkling above and below the middle band."""
        s = self.scale()
        w, h = self.size()
        spots = ((0.18, -1), (0.42, 1), (0.66, -1), (0.86, 1), (0.30, 1), (0.55, -1), (0.76, -1))
        for k in range(count):
            fx, side = spots[k % len(spots)]
            phase = (t * 3 + k * 0.37) % 1.0
            size = 0 if phase < 0.25 else (1 if phase < 0.5 else (2 if phase < 0.7 else None))
            if size is None:
                continue
            pic = self.sparkle_picture(size, WHITE if size == 0 else color)
            x = int(w * fx) * s - pic.get_width() // 2
            y = (h // 2 + side * (BAND_H // 2 + 10)) * s - pic.get_height() // 2
            surface.blit(pic, (x, y))

    def burst(self, surface, since, color, center=None):
        """GO: the stars every minigame's READY ends on (``go_burst``), from
        the screen's middle or *center* (1x), *since* seconds after it."""
        w, h = self.size()
        cx, cy = center or (w // 2, h // 2)
        go_burst(surface, since, color, self.scale(), cx, cy)

    # ------------------------------------------------------------ drawing
    def draw(self, surface, ui_local=False):
        banner = self._banner
        if banner is None:
            super().draw(surface, ui_local)
            return
        if not self.is_playing:
            return
        if not flashy():
            # Flashy Effects off: the banner still, at its settled moment
            # (the word in place, nothing stepping, dropping or bursting), as
            # the fixed sprites were before 1.1
            beats, self.beats = self.beats, ()
            try:
                banner.draw(self, surface, STILL_AT)
            finally:
                self.beats = beats
            return
        banner.draw(self, surface, (pygame.time.get_ticks() - self.start_time) / 1000.0)
