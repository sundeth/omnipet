"""
LCD font - the dot-matrix hand the real devices write their scores in
(UI rework 3.0, 2026-11-10).

Owner, 2026-11-10: "the score system seems really bad, real devices use
sprites like the annexed [the Pendulum Color's "Super Hit"], we do want to
preserve that feel". The glyphs here are the Pendulum Color's own dots, read
from the Digimon Database's gathering (PENC misc/663 "Super Hit", misc/665
"Condition", misc/664 the multiplier cross, misc/147-156 the digits, the 4x5
capitals); the few letters those screens lack (a, c, g, m, D, M and the
punctuation) are drawn by us in the same hand. Eight rows a glyph: capitals
and digits stand on rows 0-6, small letters on rows 2-6, row 7 is the
descender's.

    picture = lcd_text("Super Hit x3", dot=2, ink=(16, 20, 24))
    width = lcd_width("Super Hit x3")           # in dots

A letter is as wide as its ink, a dot apart from the next; a space leaves
two dots between words, as the device's "Super Hit" does (lcd_text("Super
Hit") is that sprite dot for dot). Pictures are drawn at 1x (``dot`` pixels
a dot), keyed on KEY, for the caller to scale whole and cache.
"""
import pygame

KEY = (255, 0, 255)
ROWS = 8

#: Glyphs as eight rows of dots. "x" is the device's multiplier cross.
GLYPHS = {
    # -- the device's own (PENC misc/663 "Super Hit")
    "S": (".##.", "#..#", "#...", ".##.", "...#", "#..#", ".##.", "...."),
    "u": ("...", "...", "#.#", "#.#", "#.#", "#.#", "###", "..."),
    "p": ("...", "...", "###", "#.#", "#.#", "###", "#..", "#.."),
    "e": ("...", "...", "###", "#.#", "###", "#..", "###", "..."),
    "r": ("...", "...", "#.#", "##.", "#..", "#..", "#..", "..."),
    "H": ("#..#", "#..#", "#..#", "####", "#..#", "#..#", "#..#", "...."),
    "i": (".", ".", "#", ".", "#", "#", "#", "."),
    "t": ("...", "...", ".#.", "###", ".#.", ".#.", ".##", "..."),
    # -- the device's own (PENC misc/665 "Condition")
    "C": (".#.", "#.#", "#..", "#..", "#..", "#.#", ".#.", "..."),
    "o": ("...", "...", ".#.", "#.#", "#.#", "#.#", ".#.", "..."),
    "n": ("...", "...", "...", "##.", "#.#", "#.#", "#.#", "..."),
    "d": ("...", "..#", "..#", ".##", "#.#", "#.#", ".##", "..."),
    # -- the device's multiplier cross (PENC misc/664)
    "x": (".....", ".....", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "....."),
    # -- the device's digits (PENC misc/147-156)
    "0": (".###", "#..#", "#..#", "#..#", "#..#", "#..#", "###.", "...."),
    "1": (".##.", "..#.", "..#.", "..#.", "..#.", "..#.", ".###", "...."),
    "2": ("####", "...#", "...#", ".##.", "#...", "#...", "####", "...."),
    "3": ("####", "...#", "...#", ".##.", "...#", "...#", "###.", "...."),
    "4": ("#..#", "#..#", "#..#", "####", "...#", "...#", "...#", "...."),
    "5": (".###", "#...", "#...", "####", "...#", "...#", "###.", "...."),
    "6": (".###", "#...", "#...", "####", "#..#", "#..#", "###.", "...."),
    "7": (".###", "#..#", "#..#", "#..#", "...#", "...#", "...#", "...."),
    "8": (".###", "#..#", "#..#", ".##.", "#..#", "#..#", "###.", "...."),
    "9": (".###", "#..#", "#..#", "####", "...#", "...#", "###.", "...."),
    # -- ours, in the same hand
    "a": ("...", "...", "##.", "..#", ".##", "#.#", ".##", "..."),
    "c": ("...", "...", ".##", "#..", "#..", "#..", ".##", "..."),
    "g": ("...", "...", ".##", "#.#", "#.#", ".##", "..#", "##."),
    "y": ("...", "...", "#.#", "#.#", "#.#", ".##", "..#", "##."),      # ours, in g's hand ("Hyper x3")
    "m": (".....", ".....", "##.#.", "#.#.#", "#.#.#", "#.#.#", "#.#.#", "....."),
    "s": ("...", "...", ".##", "#..", ".#.", "..#", "##.", "..."),
    "l": ("#", "#", "#", "#", "#", "#", "#", "."),
    "D": ("###.", "#..#", "#..#", "#..#", "#..#", "#..#", "###.", "...."),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#", "....."),
    "P": ("###.", "#..#", "#..#", "###.", "#...", "#...", "#...", "...."),
    "R": ("###.", "#..#", "#..#", "###.", "#.#.", "#..#", "#..#", "...."),
    "!": ("#", "#", "#", "#", "#", ".", "#", "."),
    "+": ("...", "...", "...", ".#.", "###", ".#.", "...", "..."),
    "-": ("...", "...", "...", "...", "###", "...", "...", "..."),
    ".": (".", ".", ".", ".", ".", ".", "#", "."),
    "/": ("...", "..#", "..#", ".#.", ".#.", "#..", "#..", "..."),
    ":": (".", ".", "#", ".", ".", "#", ".", "."),
    # ours: the degree sign (the Sleep scene's room temperature, 2026-12-18)
    "°": (".#.", "#.#", ".#.", "...", "...", "...", "...", "..."),
}

#: The device's 4x5 capitals (PENC's font sprites), on rows 2-6: the fallback
#: for a letter the hand above lacks (drawn as a small capital)
_SMALL_CAPS = {
    "A": (".##.", "#..#", "####", "#..#", "#..#"), "B": ("###.", "#..#", "###.", "#..#", "###."),
    "C": (".##.", "#..#", "#...", "#..#", ".##."), "D": ("###.", "#..#", "#..#", "#..#", "###."),
    "E": ("####", "#...", "####", "#...", "####"), "F": ("####", "#...", "###.", "#...", "#..."),
    "G": (".##.", "#...", "#.##", "#..#", ".##."), "H": ("#..#", "#..#", "####", "#..#", "#..#"),
    "I": ("####", ".##.", ".##.", ".##.", "####"), "J": (".###", "...#", "...#", "#..#", ".##."),
    "K": ("#..#", "#.#.", "##..", "#.#.", "#..#"), "L": ("#...", "#...", "#...", "#...", "####"),
    "M": ("#..#", "####", "####", "####", "#..#"), "N": ("#..#", "##.#", "#.##", "#..#", "#..#"),
    "O": (".##.", "#..#", "#..#", "#..#", ".##."), "P": ("###.", "#..#", "###.", "#...", "#..."),
    "Q": (".##.", "#..#", "#..#", "#.##", ".###"), "R": ("###.", "#..#", "###.", "#..#", "#..#"),
    "S": (".##.", "#...", ".##.", "...#", ".##."), "T": ("####", ".##.", ".##.", ".##.", ".##."),
    "U": ("#..#", "#..#", "#..#", "#..#", ".##."), "V": ("#..#", "#..#", ".##.", ".##.", ".##."),
    "W": ("#..#", "####", "####", "####", "...."), "X": ("#..#", "#.##", ".##.", "##.#", "#..#"),
    "Y": ("#..#", "####", "####", ".##.", ".##."), "Z": ("####", "...#", "..#.", ".#..", "####"),
}
#: A space's own width in dots (a dot more comes with the letter before it:
#: two dots between words)
SPACE = 0


def glyph(ch):
    """*ch*'s eight rows of dots, or None for a space or a character the
    font cannot write."""
    rows = GLYPHS.get(ch)
    if rows is None:
        caps = _SMALL_CAPS.get(ch.upper())
        if caps is None:
            return None
        blank = "." * len(caps[0])
        rows = GLYPHS[ch] = (blank, blank) + caps + (blank,)
    return rows


def lcd_width(text):
    """*text*'s width in dots."""
    width = 0
    for ch in text:
        rows = glyph(ch)
        width += (len(rows[0]) if rows else SPACE) + 1
    return max(0, width - 1)


def lcd_text(text, dot=2, ink=(16, 20, 24), shade=None):
    """*text* in the devices' dots at 1x: *dot* pixels a dot, in *ink*; with
    *shade*, each dot's shadow a pixel down and right, as an LCD's dots lie
    on their glass. Keyed on KEY (the colour key is set)."""
    edge = 1 if shade else 0
    out = pygame.Surface((max(1, lcd_width(text) * dot + edge), ROWS * dot + edge))
    out.fill(KEY)
    passes = ((shade, 1), (ink, 0)) if shade else ((ink, 0),)
    for color, off in passes:
        x = 0
        for ch in text:
            rows = glyph(ch)
            if rows is None:
                x += (SPACE + 1) * dot
                continue
            for j, row in enumerate(rows):
                for i, c in enumerate(row):
                    if c == "#":
                        out.fill(color, (x + i * dot + off, j * dot + off, dot, dot))
            x += (len(rows[0]) + 1) * dot
    out.set_colorkey(KEY)
    return out
