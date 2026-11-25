"""
iC: the Digivice iC's banners (the six iC games and RPM).

READY, START and CLEAR! are the device's own screens, dot for dot (owner,
2026-11-11: READY's animation "doesnt have the feel of the original"), read
from the game's coloured copies of them (assets/ui/combat/ic20_ready, start,
clear: 32 x 32 dots, 6 pixels a dot, the owner's colours and his to
recolour) and played as the device plays them (his recordings read frame by
frame: utilities/IC/10.mp4 and 11.mp4, the 20X's games; IC 2 and IC 5, the
charge of a 20X and a 10X; the 10X and the 20X show the same two pictures):

    device     READY comes up whole (the LCD takes a frame or two to darken)
               and stands still for 3.06 s, three beeps a second apart;
               START, READY's picture turned inside out, cuts in with a
               higher tone and stands 0.5 s; then the play. CLEAR! (the
               20X, a stage cleared) stands 0.67 s before READY. Nothing
               slides, wipes, blinks or moves in any of them.
    ready      the word and its rules from the first moment, the arrows
               and their speed lines barely there; the beeps light the
               picture's own parts (owner, 2026-11-11): the first the
               speed line of each arrow nearer the word, the second the
               outer line of each, the third the arrows, and the fourth is the
               colour change: the training READY's fourth, long beep is
               the device's START tone, the card cuts to START with GO's
               burst. One big change, nothing alternating (flash safety)
    start      START as its own banner (the 20X's games, 0.55 s): the card
               cut in whole, GO's burst
    clear      CLEAR! (0.73 s, between stages): the card, a few stars
    shuffle    Shuffle's SHUFFLE (2 s): magenta scallops rolling above and
               below, the yellow letters dropping in and hopping in a wave
               (the buckets' shuffle), the magenta band of the device's
               second frame opening behind them at 1 s
    select     Shuffle's SELECT! (3 s): on cream, the orange bars and pink
               stripes slide in, the letters drop, the "!" bounces and
               arrows nudge in from both sides; the orange band (the
               second frame) opens at 1.2 s, the word cream on it
    bad, good, great, excellent, megahit
               the results, ours in the iC's motifs (the device shows no
               grade, only "nP GET!"): the word between the GET! panel's
               brackets, which clamp shut on it; GOOD on READY's rules,
               GREAT! on CLEAR!'s band, EXCELLENT on START's panels and
               band with the arrows turning, MEGA HIT in the Shuffle
               title's magenta; BAD greyed, its letters sagging

With Flashy Effects off (owner: "very close to the originals") every banner
is the device's alone: READY's picture still, then START's on the fourth
beep; START and CLEAR! still; SHUFFLE and SELECT! the device's two frames
taking turns every half second (Combat_ShuffleTitle1/2, ShuffleSelect1/2);
a result settled, no ripple, shine or stars.

A card fills the screen: the LCD's 192 pixels in the middle, each row
carried on to the edges of a wider screen (rules, bands, START's dark
panels), the paper above and below.

Cheap for a Pi Zero 2W: a card is made once per size and is one full-screen
blit a frame (READY's three steps are three such cards);
the results' arrows are a prebuilt strip (assets/ui/banners/ic/swoosh_*.png,
a frame a rotation step: utilities/claude/ui_rework/ic/build_banner_art.py)
scaled once per step, their letters once per banner.
"""
import json

import pygame

from core import runtime_globals
from ui.components.minigame_banners import GLYPHS, WHITE, ease_back, ease_out, mix, trim
from ui.fx_settings import flashy
from utils.asset_utils import image_load, resolve_path, ui_sprite_path

KEY = (255, 0, 255)
#: The iC's screens: its paper, the LCD's dot grid on it
PAPER = (231, 236, 255)
GRID = (216, 223, 249)
GRID_PITCH = 6
#: READY's colours (Combat_IC20Ready): the letters' blues, the rules' reds
BLUES = ((0, 162, 255), (0, 106, 199), (0, 61, 155))
RULE = ((255, 123, 0), (239, 76, 0), (193, 80, 70))
#: START's: the panels' blue, the band's reds
PANEL = ((26, 98, 196), (0, 61, 155), (0, 38, 104))
REDS = ((255, 132, 132), (234, 81, 81), (193, 80, 70), (148, 59, 69), (104, 38, 50))
#: CLEAR!'s: the band's yellows, the stripes' orange
YELLOWS = ((255, 236, 120), (255, 216, 0), (255, 183, 35), (255, 169, 16), (226, 130, 0))
STRIPE = (255, 169, 16)
CLEAR_OUTLINE, CLEAR_SHADOW = (200, 98, 0), (170, 70, 0)
#: The Shuffle title's magenta (MEGA HIT)
MAGENTA = ((255, 150, 246), (255, 75, 238), (214, 40, 198), (160, 20, 150), (110, 10, 104))
WHITES = ((255, 255, 255), (238, 242, 255), (204, 214, 244))
GOLDS = ((255, 252, 196), (255, 216, 0), (255, 169, 16))
GREYS = ((206, 212, 228), (159, 175, 195), (122, 134, 162))
SHADOW = 2

SWOOSH = "assets/ui/banners/ic/swoosh_{}.png"
SWOOSH_META = "assets/ui/banners/ic/swoosh.json"

# ---------------------------------------------------------------- caches
_scope = {"key": None, "items": {}}
_strips = {}


def _cache(player):
    """This screen size's pictures (dropped when the size or scale changes)."""
    s = player.scale()
    key = (s, runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT)
    if _scope["key"] != key:
        _scope["key"] = key
        _scope["items"] = {}
    return _scope["items"]


def _keyed(pic, s):
    if s > 1:
        pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
    pic.set_colorkey(KEY, pygame.RLEACCEL)
    return pic


def _fill(surface, s, colour, x, y, w, h):
    if w > 0 and h > 0:
        surface.fill(colour, (int(x) * s, int(y) * s, int(w) * s, int(h) * s))


def paper(player):
    """The iC's paper over the whole screen, the LCD's dot grid on it."""
    items = _cache(player)
    pic = items.get("paper")
    if pic is None:
        s = player.scale()
        sw, sh = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
        w, h = -(-sw // s), -(-sh // s)
        out = pygame.Surface((w, h))
        out.fill(PAPER)
        ox, oy = (w // 2) % GRID_PITCH, (h // 2) % GRID_PITCH
        for y in range(oy, h, GRID_PITCH):
            for x in range(ox, w, GRID_PITCH):
                out.fill(GRID, (x, y, 1, 1))
        pic = pygame.transform.scale(out, (w * s, h * s)) if s > 1 else out
        pic = pic.convert() if pygame.display.get_surface() else pic
        items["paper"] = pic
    return pic


def glyph(rows, bw, bh, tones, shadow, outline=None):
    """A trimmed glyph in *bw* x *bh* blocks at 1x: its pixel rows in the
    three *tones* (top two font rows, middle three, bottom two), a hard
    *shadow* SHADOW down and right, a 1-pixel *outline* if given; keyed on
    KEY (its top-left the letter's, the outline reaching one pixel out of
    it on the left and the top)."""
    cols = len(rows[0])
    pad = 1 if outline else 0
    out = pygame.Surface((cols * bw + SHADOW + 2 * pad, 7 * bh + SHADOW + 2 * pad))
    out.fill(KEY)
    cells = [(i, j) for j, row in enumerate(rows) for i, c in enumerate(row) if c == "#"]
    if shadow:
        for i, j in cells:
            out.fill(shadow, (i * bw + SHADOW + pad, j * bh + SHADOW + pad, bw, bh))
    if outline:
        for i, j in cells:
            out.fill(outline, (i * bw, j * bh, bw + 2, bh + 2))
    top, mid, bottom = tones
    for i, j in cells:
        out.fill(top if j < 2 else (mid if j < 5 else bottom), (i * bw + pad, j * bh + pad, bw, bh))
    return out


def letters(player, name, text, bw, bh, gap, tones, shadow, dy=0, outline=None):
    """*text*'s letters centred on the screen (*dy* 1x pixels lower) at
    screen scale: [(surface, x, y)] at rest; a space leaves three blocks;
    *outline* a 1-pixel outline round them."""
    items = _cache(player)
    key = ("letters", name)
    found = items.get(key)
    if found is None:
        s = player.scale()
        w, h = player.size()
        glyphs = [trim(GLYPHS[ch]) if ch in GLYPHS else None for ch in text.upper()]
        widths = [len(g[0]) * bw if g else 3 * bw for g in glyphs]
        total = sum(widths) + gap * (len(glyphs) - 1)
        x = (w - total) // 2
        y = h // 2 - (7 * bh) // 2 + dy
        found = []
        pad = 1 if outline else 0
        for g, width in zip(glyphs, widths):
            if g:
                found.append((_keyed(glyph(g, bw, bh, tones, shadow, outline), s), (x - pad) * s, (y - pad) * s))
            x += width + gap
        items[key] = found
    return found


def word_span(found, s):
    """The 1x left, right, top and bottom of a word's letters (their
    outline included)."""
    left = found[0][1] // s
    right = (found[-1][1] + found[-1][0].get_width()) // s - SHADOW
    top = found[0][2] // s
    bottom = top + found[0][0].get_height() // s - SHADOW
    return left, right, top, bottom


def swoosh(player, variant, step):
    """The arrow of rotation *step* in *variant* ("yellow": the only strip
    shipped; build_banner_art.py's SHIPPED) at
    screen scale and its top-left from the middle (screen pixels)."""
    items = _cache(player)
    key = ("swoosh", variant, step)
    found = items.get(key)
    if found is None:
        strip = _strips.get(variant)
        if strip is None:
            with open(resolve_path(SWOOSH_META), encoding="utf-8") as fh:
                meta = json.load(fh)
            pic = image_load(SWOOSH.format(variant)).convert_alpha()
            strip = _strips[variant] = (pic, meta)
        pic, meta = strip
        frames = meta["frames"]
        x, y, w, h, dx, dy = frames[step % len(frames)]
        frame = pygame.Surface((w, h))
        frame.fill(KEY)
        frame.blit(pic, (0, 0), (x, y, w, h))
        s = player.scale()
        found = items[key] = (_keyed(frame, s), dx * s, dy * s)
    return found


def swoosh_steps():
    meta = _strips.get("yellow", (None, None))[1]
    if meta:
        return meta["steps"]
    try:
        with open(resolve_path(SWOOSH_META), encoding="utf-8") as fh:
            return json.load(fh)["steps"]
    except (OSError, ValueError, KeyError):
        return 16


def draw_arrows(player, surface, variant, turn, clips=None):
    """The pair of arrows *turn* steps on (a float; clockwise), clipped to
    *clips* (screen rects) if given."""
    steps = swoosh_steps()
    k = int(round(turn)) % steps
    w, h = player.size()
    s = player.scale()
    cx, cy = (w // 2) * s, (h // 2) * s
    pics = [swoosh(player, variant, k), swoosh(player, variant, k + steps // 2)]
    old = surface.get_clip()
    for clip in clips or (None,):
        if clip is not None:
            surface.set_clip(clip.clip(old) if old else clip)
        for pic, dx, dy in pics:
            surface.blit(pic, (cx + dx, cy + dy))
    surface.set_clip(old)


def whirl(t, start, length=0.3, steps=8):
    """Steps turned by a whirl of *steps* starting at *start*, easing out."""
    if t < start:
        return 0.0
    return steps * ease_out((t - start) / length)


def drop(t, start, length=0.24, height=30):
    """A letter's height above its place, dropping in from *start*."""
    if t < start:
        return None
    return -height * (1 - ease_back((t - start) / length))


def shine(surface, found, lit, s, x0):
    """A band of *lit* letters over *found* at screen x *x0*."""
    for (pic, x, y), (lpic, _x, _y) in zip(found, lit):
        band = pygame.Rect(x0, 0, 6 * s, pic.get_height())
        area = band.move(-x, 0).clip(pygame.Rect(0, 0, pic.get_width(), pic.get_height()))
        if area.w > 0:
            surface.blit(lpic, (x + area.x, y), area)


def shine_x(found, s, phase, length=0.3):
    """The shine's screen x at *phase* (0..length) across the word."""
    first, last = found[0], found[-1]
    span = last[1] + last[0].get_width() - first[1]
    return first[1] - 10 * s + int((span + 20 * s) * phase / length)


def rules(surface, s, cx, y, half, colours):
    """A rule 4 pixels thick *half* either side of *cx* from 1x row *y*."""
    top, base, bottom = colours
    _fill(surface, s, top, cx - half, y, 2 * half, 1)
    _fill(surface, s, base, cx - half, y + 1, 2 * half, 2)
    _fill(surface, s, bottom, cx - half, y + 3, 2 * half, 1)


def band(surface, s, w, y, height, colours, open_width=None):
    """A band *height* tall from 1x row *y* across the screen (or
    *open_width* wide in the middle): a light edge, three tones, a dark
    edge."""
    light, top, mid, bottom, dark = colours
    if open_width is not None and open_width < 2:
        return
    width = w if open_width is None else int(open_width)
    x = w // 2 - width // 2
    third = (height - 2) // 3
    _fill(surface, s, light, x, y, width, 1)
    _fill(surface, s, top, x, y + 1, width, third)
    _fill(surface, s, mid, x, y + 1 + third, width, third)
    _fill(surface, s, bottom, x, y + 1 + 2 * third, width, height - 2 - 2 * third)
    _fill(surface, s, dark, x, y + height - 1, width, 1)


def bracket(surface, s, x, top, bottom, colour, shade, left):
    """The GET! panel's bracket: a bar with serifs pointing in."""
    bar, serif, thick = 4, 9, 4
    _fill(surface, s, shade, x + 1, top + 1, bar, bottom - top)
    _fill(surface, s, colour, x, top, bar, bottom - top)
    sx = x if left else x + bar - serif
    for y in (top, bottom - thick):
        _fill(surface, s, shade, sx + 1, y + 1, serif, thick)
        _fill(surface, s, colour, sx, y, serif, thick)


def lamp(surface, s, x, y, colour, rim):
    """A diamond lamp, 7 pixels across, centred on (x, y)."""
    for j in range(-3, 4):
        half = 3 - abs(j)
        _fill(surface, s, rim, x - half - 1, y + j, 2 * half + 3, 1)
    for j in range(-2, 3):
        half = 2 - abs(j)
        _fill(surface, s, colour, x - half, y + j, 2 * half + 1, 1)


# ---------------------------------------------------------------- the device's cards
#: The iC's own full screens as the game keeps them (assets/ui/combat, 240
#: square: the 32 x 32 LCD at 6 pixels a dot, 24 in from the edges, paper round
#: it; the owner's colouring, and his to recolour: a card is read from its file)
CARD_ORIGIN, CARD_DOT, CARD_DOTS = 24, 6, 32
#: A card's word rows (first, last) and whether its letters are ink on the
#: paper ("ink") or the paper showing through a band ("clear"): what a word
#: row is carried on with across a wider screen (its ground, not a letter)
CARDS = {
    "IC20Ready": ((11, 19), "ink"), "IC20Start": ((11, 19), "clear"), "IC20Clear": ((10, 21), "clear"),
    "ShuffleTitle1": ((10, 20), "ink"), "ShuffleTitle2": ((10, 20), "clear"),
    "ShuffleSelect1": ((10, 21), "ink"), "ShuffleSelect2": ((10, 21), "clear"),
}
#: The ink's shadow on the paper (the LCD's dots stand off their ground), 1x
CARD_SHADOW = 2
#: The LCD's response: how long a card shows faint as it comes up (the
#: recordings: one or two frames of a 30 a second film)
CARD_RISE = 0.05
_dots = {}


def clock(player, t):
    """(seconds into the banner, whether it stands still). With Flashy
    Effects off the player draws every banner at one settled moment; a
    banner that shows the device's own changes (READY giving way to START,
    Shuffle's two frames) reads the time itself."""
    if flashy():
        return t, False
    start = getattr(player, "start_time", None)
    if start is None:
        return t, True
    return (pygame.time.get_ticks() - start) / 1000.0, True


def card_dots(name):
    """The card *name*'s dots: (rows of 32 colours, the paper's colour), or
    None when its file cannot be read."""
    if name not in _dots:
        found = None
        try:
            pic = image_load(ui_sprite_path(f"Combat_{name}"))
            half = CARD_DOT // 2
            ground = tuple(pic.get_at((0, 0)))[:3]
            rows = [[tuple(pic.get_at((CARD_ORIGIN + i * CARD_DOT + half, CARD_ORIGIN + j * CARD_DOT + half)))[:3]
                     for i in range(CARD_DOTS)] for j in range(CARD_DOTS)]
            found = (rows, ground)
        except (pygame.error, FileNotFoundError, OSError, IndexError):
            pass
        _dots[name] = found
    return _dots[name]


def _carries(name, rows, ground):
    """How each row goes on beyond the LCD's 32 dots on a wider screen:
    ("fill", colour) a word row's ground; ("tile", 8) a row that repeats
    (Shuffle's scallops); ("edge", None) its own end dots (rules, bands,
    stripes, START's panels; the paper's where a row ends on paper)."""
    (first, last), kind = CARDS.get(name, ((0, -1), "ink"))
    out = []
    for j, row in enumerate(rows):
        if first <= j <= last:
            colour = ground
            if kind == "clear":
                counts = {}
                for c in row:
                    if c != ground:
                        counts[c] = counts.get(c, 0) + 1
                colour = max(counts, key=counts.get) if counts else ground
            out.append(("fill", colour))
        elif len(set(row)) > 1 and all(row[i] == row[i + 8] for i in range(CARD_DOTS - 8)):
            out.append(("tile", 8))
        else:
            out.append(("edge", None))
    return out


def card_origin(player):
    """The LCD's top left on the screen at 1x."""
    w, h = player.size()
    half = CARD_DOTS * CARD_DOT // 2
    return w // 2 - half, h // 2 - half


def compose(player, name, faint=False, swap=None):
    """The card *name* over the whole screen at 1x: its paper with the
    LCD's dot grid, its dots as flat blocks (a light mark on each, as the
    grid marks the paper) with their shadow on the paper, each row carried
    on to the screen's edges. *faint*: the ink barely up (the LCD's
    response); *swap*: {(column, row): colour} dots drawn in another colour
    (the paper's: left out). Drawn a run of dots at a time (a few hundred
    fills a card: it is made while READY plays)."""
    s = player.scale()
    w, h = -(-runtime_globals.SCREEN_WIDTH // s), -(-runtime_globals.SCREEN_HEIGHT // s)
    x0, y0 = card_origin(player)
    found = card_dots(name)
    rows, ground = found if found else ([], PAPER)
    d = CARD_DOT
    out = pygame.Surface((w, h))
    out.fill(ground)
    # The paper's grid: a row of marks, laid down every dot row
    strip = pygame.Surface((w, 1))
    strip.fill(ground)
    mark = GRID if ground == PAPER else mix(ground, (120, 60, 40), 0.07)
    for x in range(x0 % d, w, d):
        strip.fill(mark, (x, 0, 1, 1))
    for y in range(y0 % d, h, d):
        out.blit(strip, (0, y))
    before, after = -(-x0 // d), -(-(w - x0 - CARD_DOTS * d) // d)
    runs = []                               # (x, y, dots, colour)
    for j, (row, (how, value)) in enumerate(zip(rows, _carries(name, rows, ground))):
        last, start = ground, 0
        for i in range(-before, CARD_DOTS + after + 1):
            if i == CARD_DOTS + after:
                colour = ground             # past the end: close the last run
            elif 0 <= i < CARD_DOTS:
                colour = row[i]
            elif how == "fill":
                colour = value
            elif how == "tile":
                colour = row[i % value]
            else:
                colour = row[0] if i < 0 else row[-1]
            if swap and i < CARD_DOTS + after:
                colour = swap.get((i, j), colour)
            if colour != last:
                if last != ground:
                    runs.append((x0 + start * d, y0 + j * d, i - start, last))
                last, start = colour, i
    if faint:
        for x, y, n, colour in runs:
            out.fill(mix(colour, ground, 0.62), (x, y, n * d, d))
        return out
    shade = mix(ground, (70, 84, 160), 0.2)
    for x, y, n, _colour in runs:
        out.fill(shade, (x + CARD_SHADOW, y + CARD_SHADOW, n * d, d))
    marks = {}
    for x, y, n, colour in runs:
        out.fill(colour, (x, y, n * d, d))
        dots = marks.get(colour)
        if dots is None:                    # a light mark a dot, a strip a colour
            dots = marks[colour] = pygame.Surface((w + d, 1))
            dots.fill(KEY)
            lit = mix(colour, WHITE, 0.22)
            for k in range(0, w + d, d):
                dots.fill(lit, (k, 0, 1, 1))
            dots.set_colorkey(KEY)
        out.blit(dots, (x, y), (0, 0, n * d, 1))
    return out


def card(player, name, faint=False):
    """The card *name* over the whole screen at screen scale, made once a
    size: one blit a frame."""
    items = _cache(player)
    key = ("card", name, faint)
    pic = items.get(key)
    if pic is None:
        s = player.scale()
        pic = compose(player, name, faint)
        if s > 1:
            pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
        pic = pic.convert() if pygame.display.get_surface() else pic
        items[key] = pic
    return pic


def streaks():
    """READY's speed lines, the short strokes behind each arrow: [dots of
    the upper arrow's, dots of the lower one's] as (column, row). They
    stand on the same dots in START."""
    found = card_dots("IC20Ready")
    if not found:
        return [], []
    rows, ground = found
    first, last = CARDS["IC20Ready"][0]
    counts = {}
    for j, row in enumerate(rows):
        if not first <= j <= last and len(set(row)) > 1:
            for c in row:
                if c != ground:
                    counts[c] = counts.get(c, 0) + 1
    if len(counts) < 2:
        return [], []
    arrows = max(counts, key=counts.get)
    dots = [(i, j) for j, row in enumerate(rows) for i, c in enumerate(row)
            if not first <= j <= last and len(set(row)) > 1 and c not in (ground, arrows)]
    middle = CARD_DOTS // 2
    return [p for p in dots if p[1] < middle], [p for p in dots if p[1] >= middle]


#: READY counts its beeps with the picture's own parts (owner, 2026-11-11:
#: "light the first on the first beep, the second on the second, the arrows
#: main sprite on the third and the color change on the fourth"): a part
#: not lit yet is drawn this far toward the paper
UNLIT = 0.72


def ready_parts():
    """READY's parts in the order they light (the owner's marked picture,
    2026-11-11): each arrow has two speed lines; first the line of each
    arrow nearer the word (his red), then the outer line of each (his green),
    then the two arrows themselves (his blue); each a list of (column, row)
    dots. Empty when the card cannot be read."""
    found = card_dots("IC20Ready")
    upper, lower = streaks()
    if not found or not upper or not lower:
        return []
    rows, ground = found
    first, last = CARDS["IC20Ready"][0]
    lines = set(upper) | set(lower)
    arrows = [(i, j) for j, row in enumerate(rows) for i, c in enumerate(row)
              if not first <= j <= last and len(set(row)) > 1 and c != ground and (i, j) not in lines]
    # The upper arrow's lines are above the word: its nearer line is its
    # lowest row; the lower arrow's is its highest
    near_upper, near_lower = max(j for _i, j in upper), min(j for _i, j in lower)
    near = [p for p in upper if p[1] == near_upper] + [p for p in lower if p[1] == near_lower]
    outer = [p for p in upper if p[1] != near_upper] + [p for p in lower if p[1] != near_lower]
    return [near, outer, arrows]


def step_card(player, lit):
    """READY with its first *lit* parts lit and the rest barely there, over
    the whole screen at screen scale; made once a size (three of them, a
    frame apart while READY stands: ``warm``)."""
    parts = ready_parts()
    if lit >= len(parts):
        return card(player, "IC20Ready")
    items = _cache(player)
    key = ("card-step", lit)
    pic = items.get(key)
    if pic is None:
        rows, ground = card_dots("IC20Ready")
        swap = {(i, j): mix(rows[j][i], ground, UNLIT) for part in parts[lit:] for i, j in part}
        s = player.scale()
        pic = compose(player, "IC20Ready", swap=swap)
        if s > 1:
            pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
        pic = pic.convert() if pygame.display.get_surface() else pic
        items[key] = pic
    return pic


def warm(player, still):
    """Make one of the pictures READY and START will need, if one is still
    to make: called a frame at a time while READY stands, so a beep's step
    and the cut to START cost a blit, not a card (a Pi Zero 2W takes tens of
    milliseconds to draw one)."""
    items = _cache(player)
    todo = [("card", "IC20Start", False)]
    if not still:
        todo = [("card-step", 1), ("card-step", 2), ("card", "IC20Ready", False)] + todo
    for key in todo:
        if key in items:
            continue
        if key[0] == "card":
            card(player, key[1], key[2])
        elif card_dots("IC20Ready"):
            step_card(player, key[1])
        else:
            items[key] = None
        return


def start_card(player, surface, since, still, counted=True):
    """START, the device's: READY's picture turned inside out (the LCD dark,
    the word and the rules clear), cut in whole and standing: the colour
    change is READY's fourth step. Ours on it (not with Flashy Effects off):
    GO's burst."""
    surface.blit(card(player, "IC20Start"), (0, 0))
    if still:
        return
    player.burst(surface, since, GOLDS[1])


# ---------------------------------------------------------------- READY
class Ready:
    """The iC's READY as the device plays it (the owner's recordings read
    frame by frame, 2026-11-11: utilities/IC/10.mp4 and 11.mp4, the 20X's
    games; IC 2 and IC 5, the charge of a 20X and of a 10X): the READY
    picture comes up whole on the first beep and stands, nothing on it
    moving, through its three beeps a second apart; a second after the third
    the picture turns inside out -- START, with the higher tone -- and half
    a second later the play is on the LCD. No slide, no wipe, no blink.

    Ours follows it, and counts the beeps with the picture's own parts
    (owner, 2026-11-11): the word and its rules from the first moment, the
    arrows and their speed lines barely there; the first beep lights the
    speed line of each arrow nearer the word, the second the outer line of
    each, the third the arrows themselves, and the fourth is the colour
    change: the card cuts to
    START with GO's burst (the training READY's fourth, long beep is the
    device's START tone; the 20X's games play START as a banner of its own
    after READY's three notes). Nothing else moves. With Flashy Effects off:
    the device's pictures alone, READY whole and then START. Nothing
    alternates and the one big change is the cut to START (flash safety)."""

    word = "READY"

    def go(self, player, beats):
        """When this READY gives way to START itself: its fourth beep, or
        None when START follows as its own banner (the 20X's three notes)."""
        if getattr(player, "ic_start_follows", False):
            return None
        if beats:
            return beats[3] if len(beats) > 3 else None
        from utils.sound_beats import ready_beats
        found = ready_beats(getattr(player, "animation_duration", 4.0))
        return found[3] if len(found) > 3 else None

    def draw(self, player, surface, t):
        t, still = clock(player, t)
        beats = tuple(player.beats)
        go = self.go(player, beats)
        if go is not None and t >= go:
            start_card(player, surface, t - go, still)
            return
        warm(player, still)
        if still:
            surface.blit(card(player, "IC20Ready"), (0, 0))
            return
        counts = (beats or (0.0, 1.0, 2.0))[:3]
        surface.blit(step_card(player, sum(1 for b in counts if t >= b)), (0, 0))


def _hop(k):
    k = max(0.0, min(1.0, k))
    return 4 * k * (1 - k)


# ---------------------------------------------------------------- SHUFFLE, SELECT!
def scallops(player, name, colours, down, period=24):
    """A strip of half-discs (domes up, or cups down with *down*) across
    the screen and a period more, made once per size: (picture, 1x height)."""
    items = _cache(player)
    key = ("scallops", name)
    found = items.get(key)
    if found is None:
        w, _h = player.size()
        light, base, dark = colours
        r = period // 2 - 1
        height = r + 3
        out = pygame.Surface((w + 2 * period, height))
        out.fill(KEY)
        for k in range((w + 2 * period) // period + 1):
            cx = k * period + period // 2
            for j in range(r + 1):
                half = int((r * r - j * j) ** 0.5 + 0.5)
                y = (height - 2 - j) if not down else (1 + j)
                out.fill(dark, (cx - half - 1, y, 2 * half + 2, 1))
                if half > 1:
                    out.fill(base, (cx - half, y, 2 * half, 1))
                    out.fill(light, (cx - half, y, 2, 1))
            out.fill(dark, (cx - r - 1, height - 1 if not down else 0, 2 * r + 2, 1))
        s = player.scale()
        found = items[key] = (_keyed(out, s), height)
    return found


class ShuffleTitle:
    """Shuffle's SHUFFLE (the device's misc/shuffle_title, the owner's
    colouring: yellow on the paper between magenta scallops): the scallops
    roll in opposite ways, the letters drop in and hop in a wave, as the
    buckets will; from a second in, the device's second frame -- the magenta
    band behind the word -- opens from the middle."""

    word = "SHUFFLE"
    #: The device's two frames, half a second each (Flashy Effects off)
    FRAMES, FRAME_S = ("ShuffleTitle1", "ShuffleTitle2"), 0.5

    def draw(self, player, surface, t):
        t, still = clock(player, t)
        if still:
            surface.blit(card(player, self.FRAMES[int(max(0.0, t) / self.FRAME_S) % 2]), (0, 0))
            return
        s = player.scale()
        w, h = player.size()
        cy = h // 2
        surface.blit(paper(player), (0, 0))
        roll = int(t * 30) % 24
        top, th = scallops(player, "shuffle-top", (MAGENTA[0], MAGENTA[1], MAGENTA[3]), False)
        bottom, _bh = scallops(player, "shuffle-bottom", (MAGENTA[0], MAGENTA[1], MAGENTA[3]), True)
        enter = 1 - ease_out(t / 0.25)
        surface.blit(top, ((-24 + roll) * s, int((cy - 62 - th - enter * 60) * s)))
        surface.blit(bottom, ((-roll) * s, int((cy + 62 + enter * 60) * s)))
        opening = ease_out((t - 1.0) / 0.25) if t > 1.0 else 0
        if opening > 0:
            band(surface, s, w, cy - 30, 60, MAGENTA, None if opening >= 1 else w * opening)
        found = letters(player, "shuffle", self.word, 6, 8, 3, YELLOWS[:3], MAGENTA[4], outline=MAGENTA[4])
        for i, (pic, x, y) in enumerate(found):
            dy = drop(t, 0.03 * i, 0.2, 28)
            if dy is None:
                continue
            wave = (t - 0.45 - 0.07 * i) % 0.9
            lift = 6 * _hop(wave / 0.3) if t > 0.45 and wave < 0.3 else 0
            surface.blit(pic, (x, y + int((dy - lift) * s)))
        if t > 0.4:
            player.sparkles(surface, 4, t, YELLOWS[1])


class ShuffleSelect:
    """Shuffle's SELECT! (misc/shuffle_select, the owner's colouring: pink
    on cream between orange bars and pink stripes): the bars and stripes
    slide in from both sides, the letters drop in, the "!" bounces, arrows
    each side nudge in on the half seconds (pick one!); from 1.2 s the
    device's second frame -- the orange band, the word in cream -- opens."""

    word = "SELECT!"
    CREAM, CREAM_DOT = (255, 239, 217), (246, 224, 198)
    ORANGE_BAR = ((255, 183, 35), (253, 130, 63), (193, 80, 70))
    PINKS = ((255, 218, 218), (246, 135, 205), (214, 40, 198))

    def background(self, player):
        items = _cache(player)
        pic = items.get("select-paper")
        if pic is None:
            s = player.scale()
            w, h = player.size()
            out = pygame.Surface((w, h))
            out.fill(self.CREAM)
            for y in range((h // 2) % GRID_PITCH, h, GRID_PITCH):
                for x in range((w // 2) % GRID_PITCH, w, GRID_PITCH):
                    out.fill(self.CREAM_DOT, (x, y, 1, 1))
            pic = pygame.transform.scale(out, (w * s, h * s)) if s > 1 else out
            pic = pic.convert() if pygame.display.get_surface() else pic
            items["select-paper"] = pic
        return pic

    #: The device's two frames, half a second each (Flashy Effects off)
    FRAMES, FRAME_S = ("ShuffleSelect1", "ShuffleSelect2"), 0.5

    def draw(self, player, surface, t):
        t, still = clock(player, t)
        if still:
            surface.blit(card(player, self.FRAMES[int(max(0.0, t) / self.FRAME_S) % 2]), (0, 0))
            return
        s = player.scale()
        w, h = player.size()
        cy = h // 2
        surface.blit(self.background(player), (0, 0))
        light, base, dark = self.ORANGE_BAR
        for k, (y, height, colour) in enumerate(((cy - 74, 18, base), (cy - 50, 3, self.PINKS[1]),
                                                (cy - 44, 3, self.PINKS[1]), (cy + 41, 3, self.PINKS[1]),
                                                (cy + 47, 3, self.PINKS[1]), (cy + 56, 18, base))):
            slide = 1 - ease_out((t - 0.03 * k) / 0.2) if t > 0.03 * k else 1
            x = int(w * slide) * (1 if k % 2 else -1)
            _fill(surface, s, colour, x, y, w, height)
            if height > 3:
                _fill(surface, s, light, x, y, w, 2)
                _fill(surface, s, dark, x, y + height - 2, w, 2)
        opening = ease_out((t - 1.2) / 0.25) if t > 1.2 else 0
        if opening > 0:
            band(surface, s, w, cy - 30, 60, (light, light, base, base, dark),
                 None if opening >= 1 else w * opening)
        tones = self.PINKS if opening < 1 else ((255, 255, 255), self.CREAM, (255, 218, 218))
        name = "select" if opening < 1 else "select-band"
        found = letters(player, name, self.word, 5, 8, 3, tones, MAGENTA[4], outline=MAGENTA[4])
        for i, (pic, x, y) in enumerate(found):
            dy = drop(t, 0.03 * i, 0.2, 28)
            if dy is None:
                continue
            lift = 0
            if i == len(found) - 1 and t > 0.5:
                lift = 5 * _hop(((t - 0.5) % 0.5) / 0.25) if (t - 0.5) % 0.5 < 0.25 else 0
            surface.blit(pic, (x, y + int((dy - lift) * s)))
        if t > 0.35 and found:
            left, right, top, bottom = word_span(found, s)
            nudge = 3 * _hop(((t - 0.35) % 0.5) / 0.25) if (t - 0.35) % 0.5 < 0.25 else 0
            mid = (top + bottom) // 2
            for side, x in ((1, left - 14 + nudge), (-1, right + 14 - nudge)):
                for j in range(-4, 5):
                    width = 5 - abs(j)
                    _fill(surface, s, self.PINKS[2], x if side > 0 else x - width, mid + j, width, 1)


# ---------------------------------------------------------------- START
class Start:
    """The iC's START as a banner of its own (the 20X's games, after
    READY's three notes; half a second): the device's picture cut in whole,
    standing (``start_card``)."""

    word = "START"

    def draw(self, player, surface, t):
        t, still = clock(player, t)
        start_card(player, surface, t, still)


# ---------------------------------------------------------------- CLEAR!
class Clear:
    """The iC 20X's CLEAR! between stages (the recordings: 0.67 s, a still
    picture cut in whole with the success jingle, then READY): the device's
    picture, standing; ours on it a few stars twinkling (none with Flashy
    Effects off)."""

    word = "CLEAR!"

    def draw(self, player, surface, t):
        t, still = clock(player, t)
        surface.blit(card(player, "IC20Clear"), (0, 0))
        if not still and t > 0.1:
            player.sparkles(surface, 4, t, YELLOWS[1])


# ---------------------------------------------------------------- results
class Result:
    """A result between the GET! panel's brackets, on one of the iC's
    screens: *stage* "rules" (READY's), "band" (CLEAR!'s), "panels"
    (START's, the arrows turning) or "magenta" (the Shuffle title's)."""

    def __init__(self, word, stage, tones, shadow, lit, bracket_colours, block=(7, 8), gap=4,
                 accent=RULE, sparkles=0, sparkle_colour=WHITE, slump=False, spin=0.0, outline=None):
        self.word = word
        self.outline = outline
        self.stage = stage
        self.tones = tones
        self.shadow = shadow
        self.lit = lit
        self.bracket_colours = bracket_colours
        self.block = block
        self.gap = gap
        self.accent = accent
        self.sparkles = sparkles
        self.sparkle_colour = sparkle_colour
        self.slump = slump
        #: half turns of the arrows a second (panels, magenta)
        self.spin = spin

    def _stage(self, player, surface, t, s, w, h):
        cy = h // 2
        open_t = ease_out(t / 0.2)
        if self.stage == "rules":
            half = int((w // 2) * open_t)
            rules(surface, s, w // 2, cy - 40, half, self.accent)
            rules(surface, s, w // 2, cy + 36, half, self.accent)
        elif self.stage in ("band", "magenta"):
            colours = YELLOWS if self.stage == "band" else MAGENTA
            stripe = STRIPE if self.stage == "band" else MAGENTA[1]
            for k, (y, height) in enumerate(((cy - 66, 10), (cy - 50, 4), (cy + 46, 4), (cy + 56, 10))):
                slide = 1 - ease_out((t - 0.03 * k) / 0.2) if t > 0.03 * k else 1
                _fill(surface, s, stripe, int(w * slide) * (1 if k % 2 else -1), y, w, height)
            if self.spin:
                clips = [pygame.Rect(0, 0, w * s, (cy - 40) * s), pygame.Rect(0, (cy + 40) * s, w * s, h * s)]
                turn = -8 + whirl(t, 0.0, 0.5) + self._kicks(t)
                draw_arrows(player, surface, "yellow", turn, clips)
            band(surface, s, w, cy - 40, 80, colours, None if open_t >= 1 else w * open_t)
        elif self.stage == "panels":
            slide = 1 - open_t
            panels = (pygame.Rect(-int(w * slide), cy - 96, w, 54), pygame.Rect(int(w * slide), cy + 42, w, 54))
            for rect in panels:
                _fill(surface, s, PANEL[0], rect.x, rect.y, rect.w, 2)
                _fill(surface, s, PANEL[1], rect.x, rect.y + 2, rect.w, rect.h - 4)
                _fill(surface, s, PANEL[2], rect.x, rect.bottom - 2, rect.w, 2)
            clips = [pygame.Rect(r.x * s, (r.y + 2) * s, r.w * s, (r.h - 4) * s) for r in panels]
            turn = -8 + whirl(t, 0.0, 0.5) + self._kicks(t)
            draw_arrows(player, surface, "yellow", turn, clips)
            band(surface, s, w, cy - 36, 72, REDS, None if open_t >= 1 else w * open_t)

    def _kicks(self, t):
        """The arrows' half turns, *spin* a second after the first."""
        if not self.spin or not flashy():
            return 0.0
        period = 1.0 / self.spin
        if t < 0.8:
            return 0.0
        n, phase = divmod(t - 0.8, period)
        return 8 * n + whirl(phase, 0.0, min(0.35, period * 0.8))

    def _time(self, player, t):
        """*t*, carried on when the same result is played again as the last
        play ends (a result phase that outlasts the banner plays it again:
        it goes on rather than dropping in anew)."""
        start = getattr(player, "start_time", None)
        memo = getattr(player, "_ic_result", None)
        if memo is None or memo[0] is not self or start is None:
            player._ic_result = (self, start, 0.0)
            return t
        _banner, last, offset = memo
        if start != last:
            gap = (start - last) / 1000.0
            offset = offset + gap if gap <= getattr(player, "animation_duration", 3.0) + 0.25 else 0.0
            player._ic_result = (self, start, offset)
        return t + offset

    def draw(self, player, surface, t):
        # Flashy Effects off: the result settled and still (no ripple, shine
        # or stars caught mid-way; the same picture when it is played again)
        still = not flashy()
        if not still:
            t = self._time(player, t)
        s = player.scale()
        w, h = player.size()
        surface.blit(paper(player), (0, 0))
        self._stage(player, surface, t, s, w, h)
        bw, bh = self.block
        name = id(self)
        found = letters(player, ("result", name), self.word, bw, bh, self.gap, self.tones, self.shadow,
                        outline=self.outline)
        lit = letters(player, ("result-lit", name), self.word, bw, bh, self.gap, self.lit, self.shadow,
                      outline=self.outline)
        dim = None
        if self.slump:
            dim = letters(player, ("result-dim", name), self.word, bw, bh, self.gap,
                          tuple(mix(c, (80, 88, 110), 0.35) for c in self.tones), self.shadow, outline=self.outline)
        n = len(found)
        landed = 0.15 + 0.06 * n + 0.24
        shining = None
        if not self.slump and not still and t > landed + 0.3:
            phase = (t - landed - 0.3) % 1.4
            if phase < 0.35:
                shining = shine_x(found, s, phase, 0.35)
        for i, (pic, x, y) in enumerate(found):
            dy = drop(t, 0.15 + 0.06 * i)
            if dy is None:
                continue
            dy = int(dy * s)
            if self.slump:
                sag = t - (landed + 0.2 + 0.14 * i)
                if sag > 0:
                    pic = dim[i][0]
                    dy += int(min(1.0, sag / 0.18) * 5 * s)
            elif not still and t > landed and ((t - landed) * 8 - i) % 12 < 1:
                dy -= s                                 # the ripple
            surface.blit(pic, (x, y + dy))
        if shining is not None:
            shine(surface, found, lit, s, shining)
        # The brackets clamp shut on the word
        left, right, top, bottom = word_span(found, s)
        close = ease_back((t - 0.3) / 0.3) if t > 0.3 else 0.0
        if self.slump:
            close = ease_out((t - 0.3) / 0.9) if t > 0.3 else 0.0
        colour, shade = self.bracket_colours
        gap = 8
        lx = int(-12 + (left - gap - 4 + 12) * close)
        rx = int(w + 4 - (w + 4 - (right + gap)) * close)
        if close > 0:
            bracket(surface, s, lx, top - 8, bottom + 8, colour, shade, True)
            bracket(surface, s, rx, top - 8, bottom + 8, colour, shade, False)
        if self.sparkles and t > 0.3 and not still:
            player.sparkles(surface, self.sparkles, t, self.sparkle_colour)
        if not self.slump and 0.3 <= t < 0.62 and self.sparkles:
            player.burst(surface, t - 0.3, self.sparkle_colour)


SET = {
    "ready": Ready(),
    "start": Start(),
    "clear": Clear(),
    "shuffle": ShuffleTitle(),
    "select": ShuffleSelect(),
    "bad": Result("BAD", "rules", GREYS, (190, 198, 222), GREYS, ((140, 150, 178), (110, 118, 146)),
                  block=(8, 8), accent=((196, 204, 224), (159, 175, 195), (122, 134, 162)), slump=True),
    "good": Result("GOOD", "rules", BLUES, (176, 188, 228), tuple(mix(c, WHITE, 0.7) for c in BLUES),
                   ((0, 106, 199), (0, 50, 128)), block=(8, 8)),
    "great": Result("GREAT!", "band", ((255, 255, 255), (255, 252, 236), (255, 238, 196)), CLEAR_SHADOW,
                    ((255, 252, 196),) * 3, ((255, 255, 255), CLEAR_OUTLINE), block=(6, 8), sparkles=4,
                    sparkle_colour=YELLOWS[1], outline=CLEAR_OUTLINE),
    "excellent": Result("EXCELLENT", "panels", WHITES, REDS[4], GOLDS, ((255, 216, 0), (148, 59, 69)),
                        block=(4, 8), gap=3, sparkles=7, sparkle_colour=(255, 216, 0), spin=1.0),
    "megahit": Result("MEGA HIT", "magenta", GOLDS, MAGENTA[4], ((255, 255, 230),) * 3,
                      ((255, 216, 0), (110, 10, 104)), block=(4, 8), gap=3, sparkles=7,
                      sparkle_colour=(255, 216, 0), spin=2.0),
}
