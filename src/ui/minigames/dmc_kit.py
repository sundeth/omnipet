"""
The Digital Monster Color's training screens: their shared pieces (Classic
Shuffle, 2026-11-11).

    art(name)        a picture of assets/minigames/dmc (the device's own
                     colour sprites, three pixels a dot: the bag, the wall,
                     the rock, the tree, what is left of each, the Ver.1
                     guard) at the screen's whole scale, colour-keyed
    POWER, POW, DIGITS, PERCENT
                     the device's letters, dot for dot (Database DMC
                     misc/ver5_583 "Power", misc/ver3_609 "Pow",
                     misc/digit_0-9, misc/percent): rows of dots
    ink(...)         rows of dots painted on a surface
    casing(...)      the Dummy bar's steel casing round a dark well
                     (ui.minigames.dummy_charge's colours), any size
    prompt(...)      the button that plays, under a casing: A, or CLICK / TAP
                     for the pointer, as the Dummy bar's and the tag meter's

Everything is drawn at 1x by its users, scaled whole and kept a state
(ui.pixel_art.upscale): a frame is a blit.
"""
import pygame

from core import runtime_globals
from ui.minigames import dummy_charge as bar
from utils.asset_utils import image_load

ART = "assets/minigames/dmc/"
KEY = (255, 0, 255)
#: A dot of the device, in 1x pixels (a Digimon's 16 dots are 48 px at 240)
DOT = 3

#: "Power" and "Pow" (Database DMC misc/ver5_583, misc/ver3_609), 21 and 15
#: dots wide, seven rows
POWER = (
    "###..................",
    "#..#.................",
    "#..#.###.#...#.###.#.#",
    "###..#.#.#.#.#.#.#.##.",
    "#....#.#.#.#.#.###.#..",
    "#....#.#.#.#.#.#...#..",
    "#....###..#.#..###.#..",
)
POW = tuple(row[:14] for row in POWER)
#: The device's digits (misc/digit_0-9: four dots by seven) and its percent
#: sign (misc/percent: seven by seven)
DIGITS = {
    "0": (".##.", "#..#", "#..#", "#..#", "#..#", "#..#", ".##."),
    "1": ("..#.", ".##.", "..#.", "..#.", "..#.", "..#.", "..#."),
    "2": (".##.", "#..#", "...#", "..#.", ".#..", "#...", "####"),
    "3": (".##.", "#..#", "...#", ".##.", "...#", "#..#", ".##."),
    "4": ("..#.", ".##.", "#.#.", "#.#.", "#.#.", "####", "..#."),
    "5": ("####", "#...", "#...", "###.", "...#", "...#", "###."),
    "6": (".##.", "#..#", "#...", "###.", "#..#", "#..#", ".##."),
    "7": ("####", "#..#", "...#", "..#.", "..#.", "..#.", "..#."),
    "8": (".##.", "#..#", "#..#", ".##.", "#..#", "#..#", ".##."),
    "9": (".##.", "#..#", "#..#", ".###", "...#", "#..#", ".##."),
}
PERCENT = (
    ".#....#",
    "#.#..#.",
    "#.#.#..",
    ".#.#.#.",
    "..#.#.#",
    ".#..#.#",
    "#....#.",
)
#: The bar: fourteen ticks (the device draws each one dot wide and two tall,
#: a dot apart: misc/bar_short), a mark over its middle
TICKS = 14

_ART = {}


def art(name):
    """assets/minigames/dmc/<name>.png at the screen's whole scale, keyed;
    kept for the session a scale."""
    scale = max(1, int(runtime_globals.UI_SCALE))
    key = (name, scale)
    picture = _ART.get(key)
    if picture is None:
        source = image_load(ART + name + ".png").convert_alpha()
        w, h = source.get_size()
        picture = pygame.Surface((w, h))
        picture.fill(KEY)
        picture.blit(source, (0, 0))
        if scale > 1:
            picture = pygame.transform.scale(picture, (w * scale, h * scale))
        picture.set_colorkey(KEY, pygame.RLEACCEL)
        _ART[key] = picture
    return picture


def number_rows(text):
    """*text* (digits, then ``%`` if any) as rows of the device's dots: the
    digits two dots apart, the sign a dot after them."""
    rows = [""] * 7
    for n, ch in enumerate(text):
        glyph = PERCENT if ch == "%" else DIGITS[ch]
        gap = "" if n == 0 else ("." if ch == "%" else "..")
        rows = [row + gap + part for row, part in zip(rows, glyph)]
    return tuple(rows)


def rows_width(rows):
    return max(len(row) for row in rows)


def ink(surface, rows, x, y, color, dot=DOT, shade=None):
    """*rows* painted at (x, y), *dot* pixels a dot; *shade*: the colour of
    a dot's lower edge (a dot stays a flat block: one pixel row of it)."""
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != "#":
                continue
            surface.fill(color, (x + i * dot, y + j * dot, dot, dot))
            if shade is not None and dot > 1:
                surface.fill(shade, (x + i * dot, y + (j + 1) * dot - 1, dot, 1))


def outlined(surface, rows, x, y, color, outline, dot=DOT, shade=None):
    """*rows* with a one-pixel *outline* round every dot (words standing on
    the background, not on a plate)."""
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch == "#":
                surface.fill(outline, (x + i * dot - 1, y + j * dot - 1, dot + 2, dot + 2))
    ink(surface, rows, x, y, color, dot, shade)


def casing(width, height):
    """The Dummy bar's casing, *width* x *height* at 1x: a steel rim lit from
    the top left round a dark well (four pixels in)."""
    case = pygame.Surface((width, height), pygame.SRCALPHA)
    case.fill(bar.OUTLINE)
    case.fill(bar.RIM, (1, 1, width - 2, height - 2))
    case.fill(bar.RIM_LIGHT, (1, 1, width - 2, 1))
    case.fill(bar.RIM_LIGHT, (1, 1, 1, height - 2))
    case.fill(bar.RIM_DARK, (1, height - 2, width - 2, 1))
    case.fill(bar.RIM_DARK, (width - 2, 2, 1, height - 3))
    case.fill(bar.OUTLINE, (3, 3, width - 6, height - 6))
    case.fill(bar.WELL, (4, 4, width - 8, height - 8))
    return case


#: The prompt's size (1x)
PROMPT_H = 15


def prompt_text():
    pointer = runtime_globals.INPUT_MODE in (runtime_globals.MOUSE_MODE, runtime_globals.TOUCH_MODE)
    if not pointer:
        return "A"
    return "TAP" if runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE else "CLICK"


def prompt(canvas, cx, y, down=False, lit=False):
    """The button that plays, its middle at *cx*, its top at *y*: sunk while
    *down*, bright while *lit*."""
    text = prompt_text()
    width = max(15, bar._word_width(text, 2) + 8)
    height = PROMPT_H
    face = bar.PROMPT_DOWN if down else (bar._mix(bar.PROMPT_FACE, bar.WHITE, 0.3) if lit else bar.PROMPT_FACE)
    x = cx - width // 2
    top = y + (1 if down else 0)
    if not down:
        canvas.fill(bar.OUTLINE, (x + 1, y + height, width - 2, 1))
    canvas.fill(bar.OUTLINE, (x + 1, top, width - 2, height))
    canvas.fill(bar.OUTLINE, (x, top + 1, width, height - 2))
    canvas.fill(face, (x + 1, top + 1, width - 2, height - 2))
    canvas.fill(bar._mix(face, bar.WHITE, 0.4), (x + 2, top + 1, width - 4, 1))
    bar._word(canvas, text, cx - bar._word_width(text, 2) // 2, top + 3, bar.WHITE, 2)
