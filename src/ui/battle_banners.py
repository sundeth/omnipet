"""
Battle Banners - the battle's steps (BATTLE, OK, WARNING, WIN, LOSE, CLEAR,
CHAMPION, ERROR, DRAW) drawn from the device's own battle screens (UI rework
3.0, 2026-11-18; the mockup and its rounds: utilities/claude/ui_rework/
battle_banners.py, docs/battle-scene-plan.md "The battle itself").

Owner, round 2: new animations inspired by the minigames' banners (never
theirs reused), built from each device's own screens; no CONNECT (the scene's
UI shows the waiting); OK in place of BATTLE in a PvP battle that is not
local.

Each device picture (assets/ui/battle_banners/, written at 1x by
utilities/claude/build_battle_banner_art.py from the Database gathering) is
split into its pieces: the border rows over and under the word (the device's
teeth, stripes, hazards), the letters (one piece a letter) and a frame round
the whole screen. A step the device has no screen for gets one made in its
motif: its border rows tiled round our 5x7 word.

    BATTLE, OK  clash   the band's halves slam together, the border rows run
                        in from opposite ends, the letters stamp down one by
                        one; speed lines; OK sends one ring out
    WARNING     drop    the band falls in from above with a bounce; the
                        screen pulses red with the device's two pictures
    WIN, DRAW   rise    the band opens from its middle line, the letters
                        jump up into it; rays, sparkles, a hop along them
    LOSE        fall    the letters fall in without a bounce and sag a dot;
                        the colour drains, the screen dims
    CLEAR       wipe    the band unrolls from the left, each letter pops as
                        the edge passes it; a shine, sparkles
    CHAMPION    crown   the letters stamp in, a crown drops on the band;
                        confetti, rays
    RETIRE      fall    as LOSE: the party leaves the adventure (no device
                        has a screen for it: always made in its motif)
    ERROR       glitch  the band arrives cut in slices that settle in two
                        0.2 s steps; now and then one more glitch

Afterwards the device's own movement: a picture and its negative, or its
two pictures, in turn at 2 Hz; border rows that repeat run a dot every
0.25 s. Nothing alternates faster than 0.2 s (flash safety). With Flashy
Effects off a step is the device's screen settled, its own two states in
turn and nothing else (no arrival, no effects).

Colours: the colour screens keep the device's; a black-and-white one is
coloured by us (MONO: band and ink per device; the letters by step, TINT).

Everything is drawn at 1x on a canvas the size of the screen at 1x and
scaled up whole (UI_SCALE). Pieces, the background and its stripes are made
once and blitted; nothing per pixel happens a frame.
"""
import math
import os
import random
from collections import Counter

import pygame

from ui.components.minigame_banners import GLYPHS, MinigameBanners, trim
from ui.fx_settings import flashy

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
NAVY = (0, 16, 35)
GOLD = (255, 214, 92)
KEY = (255, 0, 255)
#: A device's two-state movement: the game's 2 Hz
FLIP = 0.5
#: A black-and-white screen's paper and ink as the pictures are stored (only
#: markers: MONO colours them)
LCD_PAPER = (156, 168, 140)
LCD_INK = (22, 26, 18)
#: The device pictures, at 1x
ART = os.path.join("assets", "ui", "battle_banners")

#: A battle's steps: OK (a PvP that is not local: in place of BATTLE),
#: BATTLE, WARNING (a boss is next), WIN or LOSE, CLEAR (an area), CHAMPION
#: (the adventure completed), ERROR (a PvP link failed); DRAW on a result;
#: RETIRE (the party leaves an adventure: chosen, or nobody can fight on)
STEPS = ("OK", "BATTLE", "WARNING", "WIN", "LOSE", "CLEAR", "CHAMPION", "ERROR", "DRAW", "RETIRE")


def _own(*names, how="still"):
    return (names, how, "")


#: Each device's own battle screens (the Database's gathering; "TWIN:" the
#: Twin module's own animation): step -> (pictures, how, note). how: "still";
#: "pair" its two pictures in turn; "negative" the picture and its negative
SCREENS = {
    "DMOG": {"BATTLE": _own("DMOG/battle_banner", how="negative"), "OK": _own("DMOG/ok")},
    "DM20": {"BATTLE": _own("DM20/14", how="negative")},
    "PENOG": {"BATTLE": _own("PENOG/battle_banner", how="negative"), "OK": _own("PENOG/ok"),
              "ERROR": _own("PENOG/error")},
    # The PEN20's are not gathered: the PENOG's
    "PEN20": {"BATTLE": _own("PENOG/battle_banner", how="negative"), "OK": _own("PENOG/ok"),
              "ERROR": _own("PENOG/error")},
    "PENPROG": {"OK": _own("PENPROG/ok")},
    # The DMX's BOSS is not gathered: the PENZ's
    "DMX": {"BATTLE": _own("DMX/battle_banner", how="negative"), "OK": _own("DMX/ok"),
            "WARNING": _own("PENZ/boss_banner", how="negative")},
    "PENZ": {"BATTLE": _own("PENZ/battle_banner", how="negative"), "OK": _own("PENZ/ok"),
             "WARNING": _own("PENZ/boss_banner", how="negative"), "CLEAR": _own("PENZ/area_clear")},
    "DMM": {"OK": _own("DMM/ok"), "WIN": _own("DMM/win"), "LOSE": _own("DMM/lose")},
    # The Twin's WIN! and LOSE... are the owner's drawings (utilities/TWIN/ui/1x)
    "TWIN": {"OK": _own("TWIN:event_ok"), "WIN": _own("TWIN:win"), "LOSE": _own("TWIN:lose")},
    "IC": {"OK": _own("IC/ok"), "BATTLE": _own("IC/battle"), "WIN": _own("IC/win"), "LOSE": _own("IC/lose"),
           "ERROR": _own("IC/error")},
    "DMC": {"BATTLE": _own("DMC/119"), "OK": _own("DMC/120"), "WARNING": _own("DMC/125", "DMC/126", how="pair"),
            "CLEAR": _own("DMC/127", "DMC/128", how="pair"), "ERROR": _own("DMC/129")},
    "DMH": {"BATTLE": _own("DMH/119"), "OK": _own("DMH/120"), "WARNING": _own("DMH/125", "DMH/126", how="pair"),
            "CLEAR": _own("DMH/127", "DMH/128", how="pair"), "ERROR": _own("DMH/129")},
    "DMGZ": {"BATTLE": _own("DMGZ/119"), "WARNING": _own("DMGZ/125", "DMGZ/126", how="pair"),
             "CLEAR": _own("DMGZ/127", "DMGZ/128", how="pair"), "ERROR": _own("DMGZ/129")},
    "PENC": {"BATTLE": _own("PENC/119", "PENC/120", how="pair"), "WARNING": _own("PENC/124", "PENC/125", how="pair"),
             "CLEAR": _own("PENC/126", "PENC/127", how="pair"), "ERROR": _own("PENC/128"),
             "CHAMPION": _own("PENC/140")},
    "PENGZ": {"BATTLE": _own("PENGZ/119", "PENGZ/120", how="pair"),
              "WARNING": _own("PENGZ/124", "PENGZ/125", how="pair"),
              "CLEAR": _own("PENGZ/126", "PENGZ/127", how="pair"), "ERROR": _own("PENGZ/128"),
              "CHAMPION": _own("PENGZ/140")},
    "DMXW": {"BATTLE": _own("DMXW/119", "DMXW/120", how="pair"), "WARNING": _own("DMXW/124", "DMXW/125", how="pair"),
             "CLEAR": _own("DMXW/126", "DMXW/127", how="pair"), "ERROR": _own("DMXW/128"),
             "CHAMPION": _own("DMXW/240")},
}
#: The game's own (a module with no screens and no theme that has them)
OMNIPET = "OMNIPET"
#: A module with no screens of its own -> the device whose screens it uses
SHARES = {"DMVR": "DM20", "DW1": "DM20", "D-3": "PENC"}

#: A black-and-white screen's colours (ours): (band, ink)
MONO = {
    OMNIPET: ((24, 92, 156), (236, 248, 255)),
    "DMOG": ((44, 66, 150), (234, 240, 255)),
    "DM20": ((172, 34, 62), (255, 238, 242)),
    "PENOG": ((0, 110, 102), (236, 255, 228)),
    "PEN20": ((30, 96, 62), (250, 246, 206)),
    "PENPROG": ((104, 48, 150), (255, 236, 255)),
    "DMX": ((206, 82, 22), (255, 248, 232)),
    "PENZ": ((26, 104, 196), (236, 250, 255)),
    "DMM": ((24, 128, 82), (250, 255, 226)),
    "TWIN": ((190, 58, 126), (255, 240, 250)),
    "IC": ((36, 38, 74), (134, 226, 255)),
    "DMC": ((0, 0, 0), (0, 231, 58)),        # its OK (#120) is an LCD picture: its colour screens' green
    "DMH": ((0, 0, 0), (0, 231, 58)),
}
#: A black-and-white screen's letters, by step (else the ink)
TINT = {"WIN": (255, 222, 86), "LOSE": (176, 182, 206), "ERROR": (255, 118, 96), "WARNING": (255, 204, 64),
        "CLEAR": (128, 232, 255), "CHAMPION": (255, 222, 86), "DRAW": (220, 224, 236),
        "RETIRE": (255, 150, 150)}
#: Our words on a colour screen, by step (the colours its own screens use)
WORD_COLOUR = {"OK": (0, 231, 58), "BATTLE": (0, 231, 58), "WARNING": (255, 215, 0), "WIN": (255, 215, 0),
               "LOSE": (150, 160, 196), "CLEAR": (0, 190, 230), "CHAMPION": (255, 255, 16),
               "ERROR": (255, 45, 16), "DRAW": (220, 224, 236), "RETIRE": (255, 120, 120)}
SHOWN = {"OK": "OK!", "WIN": "WIN!", "CLEAR": "CLEAR!"}
STYLE = {"OK": "clash", "BATTLE": "clash", "WARNING": "drop", "WIN": "rise", "LOSE": "fall", "CLEAR": "wipe",
         "CHAMPION": "crown", "ERROR": "glitch", "DRAW": "rise", "RETIRE": "fall"}
SHINE = {"OK", "BATTLE", "WIN", "CLEAR", "CHAMPION"}
SPARKLE = {"WIN", "CLEAR", "CHAMPION"}
MARQUEE = {"OK", "BATTLE", "WARNING", "CLEAR"}
#: The game's own border pieces, when a device has none to borrow: teeth
#: pointing at the word
OWN_TOP = ("######", ".####.", "..##..")
OWN_BOTTOM = ("..##..", ".####.", "######")
CROWN = ("#...#...#", "##.###.##", "#########", "#########", "#.#.#.#.#")

_CACHE = {}


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a[:3], b[:3]))


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_back(t):
    t = max(0.0, min(1.0, t))
    c = 1.7
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def device_for(module_name):
    """The device whose screens a battle on *module_name* shows: its own,
    the one its battle theme names (battle.battle_theme), else the game's."""
    name = str(module_name or "")
    name = SHARES.get(name, name)
    if name in SCREENS:
        return name
    from battle.battle_theme import theme_name
    theme = theme_name(name)
    return theme if theme in SCREENS else OMNIPET


# ================================================================ the pictures
def screen_file(name):
    """The file a device picture is stored in (ART)."""
    return name.replace("TWIN:", "TWIN/").replace("/", "_").lower() + ".png"


def load_screen(name):
    """A device screen at 1x, or None when it is not installed."""
    key = ("screen", name)
    if key not in _CACHE:
        path = os.path.join(ART, screen_file(name))
        try:
            _CACHE[key] = pygame.image.load(path).convert()
        except (pygame.error, FileNotFoundError):
            _CACHE[key] = None
    return _CACHE[key]


def dots(picture):
    """{(x, y): colour} of a picture."""
    w, h = picture.get_size()
    return {(x, y): tuple(picture.get_at((x, y)))[:3] for y in range(h) for x in range(w)}


def is_mono(pixels):
    return set(pixels.values()) <= {LCD_PAPER, LCD_INK}


def strips(pixels, w, h):
    """A screen's border rows: (top rows, bottom rows) as lists of rows of
    colours (None: the band), over the first empty row and under the last;
    ([], []) when it has none."""
    band = Counter(pixels.values()).most_common(1)[0][0]
    empty = [y for y in range(h) if all(pixels[(x, y)] == band for x in range(w))]
    top = next((y for y in reversed(empty) if 1 <= y <= 4), None)
    bottom = next((y for y in empty if h - 5 <= y <= h - 2), None)

    def rows(ys):
        return [[None if pixels[(x, y)] == band else pixels[(x, y)] for x in range(w)] for y in ys]
    return (rows(range(0, top)) if top else [],
            rows(range(bottom + 1, h)) if bottom else [])


def period(rows):
    """The smallest repeat of *rows* across (None: they do not repeat)."""
    if not rows:
        return None
    w = len(rows[0])
    for p in range(2, w // 2 + 1):
        if all(row[x] == row[x - p] for row in rows for x in range(p, w)):
            return p
    return None


def _first(device, step):
    own = SCREENS.get(device, {}).get(step)
    return load_screen(own[0][0]) if own else None


def base_screen(device):
    """The device's screen whose border rows a made screen borrows: its
    BATTLE first, else the first that has them; None (the game's own)."""
    for step in ("BATTLE", "WARNING", "CLEAR", "WIN", "OK", "ERROR", "LOSE"):
        picture = _first(device, step)
        if picture is None or picture.get_height() > 16:
            continue
        pixels = dots(picture)
        top, bottom = strips(pixels, *picture.get_size())
        if top and bottom:
            band = Counter(pixels.values()).most_common(1)[0][0]
            return picture.get_width(), band, top, bottom
    return None


def colour_device(device):
    """A colour device's border colour (its BATTLE's third commonest), or
    None (black and white, or no screens)."""
    picture = _first(device, "BATTLE")
    if picture is None:
        return None
    pixels = dots(picture)
    if is_mono(pixels):
        return None
    common = Counter(pixels.values()).most_common(3)
    return common[2][0] if len(common) > 2 else common[-1][0]


def made_screen(device, step):
    """A screen for *step* in *device*'s motif: its border rows (tiled) round
    our word (the minigames' 5x7 letters)."""
    key = ("made", device, step)
    if key in _CACHE:
        return _CACHE[key]
    glyphs = dict(GLYPHS)
    glyphs["I"] = ("###", ".#.", ".#.", ".#.", ".#.", ".#.", "###")
    word = SHOWN.get(step, step)
    shapes = [trim(glyphs[ch]) for ch in word if ch in glyphs]
    width = sum(len(s[0]) for s in shapes) + len(shapes) - 1
    base = base_screen(device)
    if base:
        bw, band, top, bottom = base
        mono = band in (LCD_PAPER, LCD_INK)
        ink = (LCD_INK if band == LCD_PAPER else LCD_PAPER) if mono else WORD_COLOUR.get(step, WHITE)
    else:
        bw, band, ink, teeth = 32, LCD_PAPER, LCD_INK, LCD_INK
        colour = colour_device(device)
        if colour:
            band, ink, teeth = BLACK, WORD_COLOUR.get(step, WHITE), colour
        top = [[teeth if c == "#" else None for c in (row * 6)[:32]] for row in OWN_TOP]
        bottom = [[teeth if c == "#" else None for c in (row * 6)[:32]] for row in OWN_BOTTOM]
    cw = max(bw, width + 4)
    out = pygame.Surface((cw, 16))
    out.fill(band)
    for rows, y0 in ((top, 0), (bottom, 16 - len(bottom))):
        p = period(rows) or len(rows[0])
        for j, row in enumerate(rows):
            for x in range(cw):
                c = row[x % p]
                if c is not None:
                    out.set_at((x, y0 + j), c)
    x = (cw - width) // 2
    for shape in shapes:
        for j, row in enumerate(shape):
            for i, c in enumerate(row):
                if c == "#":
                    out.set_at((x + i, 4 + j), ink)
        x += len(shape[0]) + 1
    _CACHE[key] = out
    return out


# ================================================================ the pieces
def analyse(picture):
    """A screen split into its pieces: (band colour, [piece]); a piece is
    {kind: top | bottom | frame | letter, pixels, box, period}."""
    key = ("analyse", id(picture))
    if key in _CACHE:
        return _CACHE[key]
    w, h = picture.get_size()
    pixels = dots(picture)
    band = Counter(pixels.values()).most_common(1)[0][0]
    ink = {p: c for p, c in pixels.items() if c != band}
    seen, comps = set(), []
    for start in ink:
        if start in seen:
            continue
        seen.add(start)
        stack, comp = [start], {}
        while stack:
            x, y = stack.pop()
            comp[(x, y)] = ink[(x, y)]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    q = (x + dx, y + dy)
                    if q in ink and q not in seen:
                        seen.add(q)
                        stack.append(q)
        comps.append(comp)
    edge = max(1, h * 3 // 16)
    groups = {"top": {}, "bottom": {}, "frame": {}}
    letters = []
    for comp in comps:
        xs = [p[0] for p in comp]
        ys = [p[1] for p in comp]
        top, bottom = min(ys) < edge, max(ys) >= h - edge
        flat = max(ys) - min(ys) + 1 <= max(2, h // 4) or max(xs) - min(xs) + 1 >= w // 2
        if (top or bottom) and flat:
            groups["frame" if top and bottom else "top" if top else "bottom"].update(comp)
        else:
            letters.append(comp)
    # A letter's parts (the dot of a !) belong together: overlapping across,
    # near each other down
    merged = True
    while merged:
        merged = False
        for i in range(len(letters)):
            for j in range(i + 1, len(letters)):
                a, b = letters[i], letters[j]
                ax = (min(p[0] for p in a), max(p[0] for p in a))
                bx = (min(p[0] for p in b), max(p[0] for p in b))
                ay = (min(p[1] for p in a), max(p[1] for p in a))
                by = (min(p[1] for p in b), max(p[1] for p in b))
                if ax[0] <= bx[1] and bx[0] <= ax[1] and ay[0] <= by[1] + 2 and by[0] <= ay[1] + 2:
                    a.update(b)
                    del letters[j]
                    merged = True
                    break
            if merged:
                break
    letters.sort(key=lambda c: (min(p[0] for p in c), min(p[1] for p in c)))
    pieces = []
    for kind in ("top", "bottom", "frame"):
        if groups[kind]:
            pieces.append(_piece(kind, groups[kind], w))
    pieces += [_piece("letter", comp, w) for comp in letters]
    _CACHE[key] = (band, pieces)
    return band, pieces


def _piece(kind, pixels, w):
    xs = [p[0] for p in pixels]
    ys = [p[1] for p in pixels]
    box = (min(xs), min(ys), max(xs), max(ys))
    piece = {"kind": kind, "pixels": pixels, "box": box, "period": None}
    if kind in ("top", "bottom"):
        rows = [[pixels.get((x, y)) for x in range(w)] for y in range(box[1], box[3] + 1)]
        piece["period"] = period(rows)
        piece["box"] = (0, box[1], w - 1, box[3])
    return piece


def render_piece(piece, colour, k, band, extend=0):
    """A piece at *k* px a dot: each dot in *colour(c)*, lighter in its top
    rows and darker in its bottom ones, outlined, with a drop shadow;
    *extend* more columns repeated (a running border). Keyed on KEY."""
    x0, y0, x1, y1 = piece["box"]
    pixels = dict(piece["pixels"])
    if extend:
        p = piece["period"]
        for x in range(x1 + 1, x1 + 1 + extend):
            for y in range(y0, y1 + 1):
                c = pixels.get((x - p, y))
                if c is not None:
                    pixels[(x, y)] = c
        x1 += extend
    o = max(1, k // 3)
    sh = max(1, k // 3)
    rows = y1 - y0 + 1
    out = pygame.Surface(((x1 - x0 + 1) * k + 2 * o, rows * k + 2 * o + sh))
    out.fill(KEY)
    dark = mix(band, BLACK, 0.62)
    shadow = mix(band, BLACK, 0.4)
    for x, y in pixels:
        out.fill(shadow, ((x - x0) * k, (y - y0) * k + sh, k + 2 * o, k + 2 * o))
    for x, y in pixels:
        out.fill(dark, ((x - x0) * k, (y - y0) * k, k + 2 * o, k + 2 * o))
    for (x, y), c in pixels.items():
        c = colour(c)
        r = (y - y0) / rows
        if rows >= 4 and r < 0.25:
            c = mix(c, WHITE, 0.35)
        elif rows >= 4 and r >= 0.75:
            c = mix(c, BLACK, 0.22)
        out.fill(c, (o + (x - x0) * k, o + (y - y0) * k, k, k))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


class Look:
    """One step's banner on one device, for a canvas *w* x *h* (1x)."""

    def __init__(self, device, step, w, h):
        self.device, self.step = device, step
        self.w, self.h = w, h
        own = SCREENS.get(device, {}).get(step) if step != "DRAW" else None
        pictures = [load_screen(n) for n in own[0]] if own else []
        if own and all(p is not None for p in pictures):
            self.how = own[1]
            self.pictures = pictures
            self.own = True
        else:
            self.how = "still"
            self.pictures = [made_screen(device, step)]
            self.own = False
        self.style = STYLE[step]
        pw, ph = self.pictures[0].get_size()
        self.size = (pw, ph)
        self.k = max(1, min(7, (w - 16) // pw, (h * 7 // 10) // ph))
        self.mono = is_mono(dots(self.pictures[0]))
        self.palette = MONO.get(device, MONO[OMNIPET])
        pieces = analyse(self.pictures[0])[1]
        n = max(1, sum(1 for p in pieces if p["kind"] == "letter"))
        self.letters = n
        self.settle = {
            "clash": 0.2 + 0.06 * (n - 1) + 0.14,
            "crown": 0.2 + 0.06 * (n - 1) + 0.14,
            "rise": 0.18 + 0.06 * (n - 1) + 0.22,
            "fall": 0.25 + 0.1 * (n - 1) + 0.35,
            "wipe": 0.45,
            "drop": 0.3,
            "glitch": 0.4,
        }[self.style]
        self.accent = self._accent()
        # A screen with no border keeps its word where the device puts it
        # (the DMC's OK! at the top): centred down the band here
        self.lift = 0
        if pieces and all(p["kind"] == "letter" for p in pieces):
            top = min(p["box"][1] for p in pieces)
            bottom = max(p["box"][3] for p in pieces)
            self.lift = (ph - 1 - bottom - top) // 2

    def _accent(self):
        if self.mono:
            return TINT.get(self.step, self.palette[1]) if self.palette[0] != BLACK else self.palette[1]
        _band, pieces = analyse(self.pictures[0])
        found = Counter(c for p in pieces if p["kind"] == "letter" for c in p["pixels"].values())
        if not found:
            found = Counter(c for p in pieces for c in p["pixels"].values())
        return found.most_common(1)[0][0] if found else WHITE

    def state(self, t):
        """0, or 1 (the negative / the second picture) once settled."""
        if self.how == "still" or t < self.settle + FLIP:
            return 0
        return int((t - self.settle) / FLIP) % 2

    def parts(self, state, k):
        """(band colour, [(piece, surface, lit, dim)]) for *state* at *k*."""
        key = ("parts", self.device, self.step, state, k)
        if key in _CACHE:
            return _CACHE[key]
        picture = self.pictures[1] if self.how == "pair" and state else self.pictures[0]
        band_src, pieces = analyse(picture)
        if self.mono:
            band_c, ink_c = self.palette
            letter_c = TINT.get(self.step, ink_c) if band_c != BLACK else ink_c
            if self.how == "negative" and state:
                band_c, ink_c, letter_c = ink_c, band_c, band_c
            band = band_c
        else:
            band = band_src
        out = []
        for piece in pieces:
            if self.mono:
                fixed = letter_c if piece["kind"] == "letter" else ink_c

                def colour(_c, fixed=fixed):
                    return fixed
            else:
                def colour(c):
                    return c
            extend = piece["period"] if piece["period"] and self.step in MARQUEE else 0
            surf = render_piece(piece, colour, k, band, extend)
            lit = render_piece(piece, lambda c, f=colour: mix(f(c), WHITE, 0.7), k, band, extend)
            dim = render_piece(piece, lambda c, f=colour: mix(f(c), (90, 92, 104), 0.55), k, band, extend)
            out.append((piece, surf, lit, dim))
        _CACHE[key] = (band, out)
        return _CACHE[key]

    def warm(self):
        """Make every state's pieces and backgrounds now (on play), not on
        the frames of its arrival."""
        if ("warm",) in self.__dict__:
            return
        self.__dict__[("warm",)] = True
        scratch = pygame.Surface((self.w, self.h))
        S = self.settle
        for t in (0.0, S, S + FLIP, S + 0.2, S + 0.4, S + 0.6, S + 0.8, S + 1.0):
            paint(scratch, self, t)


def get_look(device, step, w, h):
    key = ("look", device, step, w, h)
    if key not in _CACHE:
        _CACHE[key] = Look(device, step, w, h)
    return _CACHE[key]


# ================================================================ drawing
def draw_band(out, colour, rect):
    """The band: dark rims, a light line under the top one, the colour (its
    upper half a little lighter), a shade over the bottom rim."""
    x, y, w, h = (int(v) for v in rect)
    if w <= 0 or h <= 0:
        return
    out.fill((8, 10, 20), (x, y, w, h))
    if h > 10:
        body = h - 8
        out.fill(mix(colour, WHITE, 0.45), (x, y + 2, w, 2))
        out.fill(mix(colour, WHITE, 0.08), (x, y + 4, w, body // 2))
        out.fill(colour, (x, y + 4 + body // 2, w, body - body // 2))
        out.fill(mix(colour, BLACK, 0.4), (x, y + h - 4, w, 2))


def _gradient(top, bottom, w, h):
    key = ("gradient", top, bottom, w, h)
    if key not in _CACHE:
        out = pygame.Surface((w, h))
        for y in range(0, h, 4):
            out.fill(mix(top, bottom, y / max(1, h)), (0, y, w, 4))
        _CACHE[key] = out
    return _CACHE[key]


def _stripes(colour, w, h):
    """Faint diagonal stripes, 12 px apart, one pixel every other row, on a
    canvas 12 px wider (drifted by blitting it further left)."""
    key = ("stripes", colour, w, h)
    if key not in _CACHE:
        out = pygame.Surface((w + 12, h))
        out.fill(KEY)
        for x in range(-h, w + 12, 12):
            for y in range(0, h, 2):
                out.fill(colour, (x + y, y, 1, 1))
        out.set_colorkey(KEY, pygame.RLEACCEL)
        _CACHE[key] = out
    return _CACHE[key]


def background(out, look, t, state):
    """The screen behind: a dark gradient tinted by the step's colour, faint
    diagonal stripes drifting; WARNING red with the device's states; LOSE
    dimming (in four steps, so the gradients are few)."""
    w, h = out.get_size()
    accent = look.accent
    top, bottom = mix(accent, NAVY, 0.84), mix(accent, NAVY, 0.94)
    if look.step == "WARNING":
        lit = state or (t >= look.settle and int((t - look.settle) / FLIP) % 2)
        red = (150, 20, 24) if lit else (90, 12, 20)
        top, bottom = mix(red, NAVY, 0.35), mix(red, NAVY, 0.7)
    stripe = mix(top, accent, 0.12)
    if look.step == "LOSE":
        k = int(min(1.0, max(0.0, t - look.settle) / 0.8) * 4) / 4
        top, bottom = mix(top, (6, 6, 10), 0.5 * k), mix(bottom, (4, 4, 8), 0.5 * k)
    out.blit(_gradient(top, bottom, w, h), (0, 0))
    out.blit(_stripes(stripe, w, h), (int(t * 10) % 12 - 12, 0))


def speed_lines(out, look, t, band_rect):
    w, h = out.get_size()
    rng = random.Random(7)
    colour = mix(look.accent, NAVY, 0.45)
    for i in range(14):
        y = rng.randrange(8, h - 8)
        if band_rect.top - 2 <= y <= band_rect.bottom + 2:
            y = band_rect.top - 10 - rng.randrange(0, 40) if i % 2 else band_rect.bottom + 10 + rng.randrange(0, 40)
        length = rng.randrange(18, 60)
        speed = rng.randrange(260, 460) * (1 if i % 2 else -1)
        x = (rng.randrange(0, w) + speed * t) % (w + length) - length
        out.fill(colour, (int(x), y, length, 1))


def rays(out, look, t, cy):
    if t < 0.15:
        return
    w, h = out.get_size()
    reach = w + h
    colour = mix(mix(look.accent, NAVY, 0.84), WHITE, 0.06)
    turn = t * 0.35
    for i in range(0, 16, 2):
        a0 = turn + i * math.pi / 8
        a1 = a0 + math.pi / 8
        pygame.draw.polygon(out, colour, [(w // 2, cy), (w // 2 + reach * math.cos(a0), cy + reach * math.sin(a0)),
                                          (w // 2 + reach * math.cos(a1), cy + reach * math.sin(a1))])


def star(out, x, y, size, colour):
    """A twinkle: a plus, larger with *size*."""
    out.fill(colour, (x - size, y, 2 * size + 1, 1))
    out.fill(colour, (x, y - size, 1, 2 * size + 1))
    if size >= 2:
        out.fill(colour, (x - 1, y - 1, 3, 3))


def sparkles(out, look, t, band_rect):
    w = out.get_width()
    rng = random.Random(11)
    colour = mix(look.accent, WHITE, 0.6)
    for i in range(9):
        x = rng.randrange(14, w - 14)
        y = (band_rect.top - rng.randrange(8, 34)) if i % 2 else (band_rect.bottom + rng.randrange(8, 34))
        phase = int(((t - look.settle) + i * 0.27) / 0.2) % 5      # 0.2 s a state
        size = (1, 3, 1, 0, 0)[phase]
        if size:
            star(out, x, y, size, colour if i % 3 else WHITE)


def confetti(out, look, t):
    if t < look.settle - 0.1:
        return
    w, h = out.get_size()
    rng = random.Random(5)
    colours = (GOLD, look.accent, WHITE, (255, 120, 170), (120, 220, 255))
    since = t - look.settle + 0.1
    for i in range(30):
        x0 = rng.randrange(0, w)
        speed = rng.uniform(40, 80)
        delay = rng.uniform(0, 0.8)
        if since < delay:
            continue
        y = -6 + (since - delay) * speed
        if y > h:
            y = (y + 6) % (h + 6) - 6
        x = x0 + 6 * math.sin((since - delay) * 3 + i)
        tall = int((since - delay) / 0.25 + i) % 2         # tumbling, 0.25 s a side
        out.fill(colours[i % len(colours)], (int(x), int(y), 2 if tall else 4, 4 if tall else 2))


def crown(out, look, t, band_rect, k):
    since = t - look.settle
    if since < 0:
        return
    w = out.get_width()
    unit = max(3, k - 2)
    cw, ch = len(CROWN[0]) * unit, len(CROWN) * unit
    rest = band_rect.top - ch - 6
    y = int(rest - (1 - ease_back(since / 0.3)) * (rest + ch))
    x = w // 2 - cw // 2
    for j, row in enumerate(CROWN):
        for i, c in enumerate(row):
            if c == "#":
                out.fill((60, 30, 0), (x + i * unit - 1, y + j * unit - 1, unit + 2, unit + 2))
    for j, row in enumerate(CROWN):
        for i, c in enumerate(row):
            if c == "#":
                tone = mix(GOLD, WHITE, 0.4) if j < 2 else GOLD if j < 4 else mix(GOLD, BLACK, 0.25)
                out.fill(tone, (x + i * unit, y + j * unit, unit, unit))
    for i in (2, 4, 6):
        out.fill((230, 40, 70), (x + i * unit, y + 3 * unit, unit, unit))


def ring(out, look, t):
    since = t - look.settle
    if not 0 <= since < 0.6:
        return
    w, h = out.get_size()
    e = ease_out(since / 0.6)
    pygame.draw.circle(out, mix(look.accent, WHITE, 0.5), (w // 2, h // 2), int(30 + 150 * e),
                       max(1, int(4 * (1 - e)) + 1))


def _scaled(pic, scale):
    big = pygame.transform.scale(pic, (int(pic.get_width() * scale), int(pic.get_height() * scale)))
    big.set_colorkey(KEY)
    return big


def paint(out, look, t, cy=None, full=True):
    """*look* at *t* on *out*, its band centred at *cy* (the middle);
    *full* with its arrival and the effects round it, else the device's
    screen settled with its own two states only (Flashy Effects off)."""
    w, h = out.get_size()
    cy = h // 2 if cy is None else cy
    k = look.k
    if not full:
        # Settled from the start, its own two states in turn from the first
        t = look.settle + 2 * FLIP + t
    state = look.state(t)
    band, parts = look.parts(state, k)
    style, step = look.style, look.step
    pw, ph = look.size
    pad = max(4, k)
    bh = ph * k + 2 * pad
    band_rect = pygame.Rect(0, cy - bh // 2, w, bh)
    px, py = (w - pw * k) // 2, cy - ph * k // 2 + look.lift * k
    S = look.settle
    o = max(1, k // 3)
    if step in ("LOSE", "RETIRE") and t > S and full:
        band = mix(band, (70, 72, 84), 0.5 * int(min(1.0, (t - S) / 0.6) * 4) / 4)
    if full:
        background(out, look, t, state)
        if style == "clash":
            speed_lines(out, look, t, band_rect)
        if step in ("WIN", "CHAMPION"):
            rays(out, look, t, cy)
        if step == "CHAMPION":
            confetti(out, look, t)
    else:
        out.fill(mix(look.accent, NAVY, 0.9))
    if style == "glitch" and full:
        layer = _CACHE.get(("layer", w, h))
        if layer is None:
            layer = _CACHE[("layer", w, h)] = pygame.Surface((w, h))
            layer.set_colorkey(KEY)
        layer.fill(KEY)
        _settled(layer, look, band, parts, band_rect, px, py, k)
        since = t - S
        if t < 0.2:
            offsets = (-14, 10, -6, 16, -10, 4)
        elif t < 0.4:
            offsets = (5, -4, 3, -6, 2, -3)
        elif 1.4 <= since % 1.8 < 1.6:
            offsets = (0, 4, -3, 0, 3, 0)
        else:
            offsets = None
        if offsets is None:
            out.blit(layer, (0, 0))
        else:
            n = len(offsets)
            for i, dx in enumerate(offsets):
                y0 = band_rect.top + i * bh // n
                y1 = band_rect.top + (i + 1) * bh // n
                out.blit(layer, (dx, y0), (0, y0, w, y1 - y0))
        return
    # -- the band
    dy_all = 0
    letters = [p for p in parts if p[0]["kind"] == "letter"]
    n = len(letters)
    if full and style == "drop":
        dy_all = int(-(1 - ease_back(t / 0.28)) * (cy + bh))
    if full and style == "clash":
        for i in range(n):
            if 0 <= t - (0.2 + 0.06 * i + 0.14) < 0.05:
                dy_all = max(1, k // 3)
    if full and style == "clash" and t < 0.16:
        e = ease_out(t / 0.16)
        half = w // 2
        draw_band(out, band, (-(1 - e) * half, band_rect.y, half, bh))
        draw_band(out, band, (half + (1 - e) * half, band_rect.y, w - half, bh))
    elif full and style in ("rise", "crown", "fall") and t < (0.3 if style == "fall" else 0.18):
        e = ease_out(t / (0.3 if style == "fall" else 0.18))
        bar = max(2, int(bh * e))
        draw_band(out, band, (0, cy - bar // 2, w, bar))
        return
    elif full and style == "wipe" and t < 0.45:
        draw_band(out, band, (0, band_rect.y, w * ease_out(t / 0.4), bh))
    else:
        draw_band(out, band, band_rect.move(0, dy_all))
    wipe_x = w * ease_out(t / 0.4) if full and style == "wipe" else None
    # -- the border rows and the frame
    for piece, surf, _lit, _dim in parts:
        kind = piece["kind"]
        if kind == "letter":
            continue
        x0, y0 = piece["box"][:2]
        x, y = px + x0 * k - o, py + y0 * k - o + dy_all
        if full and style == "clash" and kind in ("top", "bottom"):
            e = ease_out((t - 0.06) / 0.24)
            x += int((1 - e) * w * (-1 if kind == "top" else 1))
        if full and style in ("clash", "rise", "crown") and kind == "frame" and t < 0.3:
            big = _scaled(surf, 1 + 0.4 * (1 - ease_out(t / 0.3)))
            out.blit(big, (x + surf.get_width() // 2 - big.get_width() // 2,
                           y + surf.get_height() // 2 - big.get_height() // 2))
            continue
        area = pygame.Rect(0, 0, pw * k + 2 * o, surf.get_height())
        if full and piece["period"] and step in MARQUEE and t > S:
            shift = int((t - S) / 0.25) % piece["period"]
            area.x = (piece["period"] - shift if kind == "top" else shift) % piece["period"] * k
        if wipe_x is not None:
            area.width = max(0, min(area.width, int(wipe_x - x)))
        out.blit(surf, (x, y), area)
    # -- the letters
    first = letters[0][0]["box"][0] if letters else 0
    last = letters[-1][0]["box"][2] if letters else 0
    shine_x = None
    if full and step in SHINE and t > S and state == 0:
        phase = (t - S) % 1.6
        if phase < 0.4:
            span = (last - first + 1) * k + 24
            shine_x = px + first * k - 12 + int(span * phase / 0.4)
    for i, (piece, surf, lit, dim) in enumerate(letters):
        x0, y0, x1, _y1 = piece["box"]
        x, y = px + x0 * k - o, py + y0 * k - o + dy_all
        pic = surf
        scale = 1.0
        if full:
            if style in ("clash", "crown"):
                start = 0.2 + 0.06 * i
                if t < start:
                    continue
                scale = 1 + 0.7 * (1 - ease_out((t - start) / 0.14))
                if 0 <= t - start - 0.14 < 0.08:
                    pic = lit
            elif style == "rise":
                start = 0.18 + 0.06 * i
                if t < start:
                    continue
                y += int((1 - ease_back((t - start) / 0.22)) * bh * 0.9)
            elif style == "fall":
                start = 0.25 + 0.1 * i
                if t < start:
                    continue
                y -= int((1 - ease_out((t - start) / 0.35)) * bh * 0.7)
                if t - (S + 0.2 + 0.12 * i) > 0:
                    y += int(min(1.0, (t - (S + 0.2 + 0.12 * i)) / 0.2) * k)
                    pic = dim
            elif style == "wipe":
                cx = px + (x0 + x1 + 1) * k // 2
                if wipe_x < cx:
                    continue
                passed = 0.4 * (1 - (1 - cx / w) ** (1 / 3))
                scale = 1 + 0.3 * (1 - ease_out((t - passed) / 0.12))
            if step in ("WIN", "CHAMPION") and t > S:
                beat = (t - S) % 1.6 - 0.6 - 0.06 * i
                if 0 <= beat < 0.12:
                    y -= max(1, k // 2)
        elif step in ("LOSE", "RETIRE"):
            y += k
            pic = dim
        if state == 1 and pic is not dim:
            pic = surf
        if scale > 1.001:
            big = _scaled(pic, scale)
            out.blit(big, (x + pic.get_width() // 2 - big.get_width() // 2,
                           y + pic.get_height() // 2 - big.get_height() // 2))
            continue
        out.blit(pic, (x, y))
        if shine_x is not None:
            bar = pygame.Rect(shine_x - x, 0, 6, pic.get_height()).clip(pic.get_rect())
            if bar.w > 0:
                out.blit(lit, (x + bar.x, y), bar)
    if full:
        if step in SPARKLE and t > S:
            sparkles(out, look, t, band_rect)
        if step == "CHAMPION":
            crown(out, look, t, band_rect, k)
        if step == "OK":
            ring(out, look, t)


def _settled(out, look, band, parts, band_rect, px, py, k):
    """The band and its pieces at rest (ERROR's layer)."""
    draw_band(out, band, band_rect)
    o = max(1, k // 3)
    for piece, surf, _lit, _dim in parts:
        x0, y0 = piece["box"][:2]
        width = look.size[0] * k + 2 * o if piece["kind"] in ("top", "bottom") else surf.get_width()
        out.blit(surf, (px + x0 * k - o, py + y0 * k - o), (0, 0, width, surf.get_height()))


# ================================================================ the player
class BattleBanners(MinigameBanners):
    """The battle's banner player: its steps from the device's own screens
    (*device*: device_for(module)); READY and every other screen as the
    MinigameBanners / AnimatedSprite it extends (*banners*: the device's
    training set, or None for the game's sprites)."""

    def __init__(self, ui_manager, banners, device):
        super().__init__(ui_manager, banners)
        self.device = device if device in SCREENS or device == OMNIPET else OMNIPET
        self._step = None
        self._canvas = None

    # ------------------------------------------------------------ playing
    def play_step(self, step, duration_seconds):
        """Play *step* (STEPS) for *duration_seconds*; it ends by itself."""
        w, h = self.size()
        look = get_look(self.device, step, w, h)
        look.warm()
        self._banner = None
        self._step = look
        self.beats = ()
        self.sprites = [None]                 # AnimatedSprite's "something to show"
        self.background_colors = [(0, 0, 0)]
        self.is_playing = True
        self.animation_duration = duration_seconds
        self.start_time = pygame.time.get_ticks()

    def play_battle(self, duration_seconds=1.0):
        self.play_step("BATTLE", duration_seconds)

    def play_ok(self, duration_seconds=1.0):
        self.play_step("OK", duration_seconds)

    def play_warning(self, duration_seconds=1.0):
        self.play_step("WARNING", duration_seconds)

    def play_win(self, duration_seconds=1.0):
        self.play_step("WIN", duration_seconds)

    def play_lose(self, duration_seconds=1.0):
        self.play_step("LOSE", duration_seconds)

    def play_clear(self, duration_seconds=1.0):
        self.play_step("CLEAR", duration_seconds)

    def play_champion(self, duration_seconds=1.0):
        self.play_step("CHAMPION", duration_seconds)

    def play_error(self, duration_seconds=1.0):
        self.play_step("ERROR", duration_seconds)

    def play_draw(self, duration_seconds=1.0):
        self.play_step("DRAW", duration_seconds)

    def play_retire(self, duration_seconds=1.0):
        self.play_step("RETIRE", duration_seconds)

    @property
    def step(self):
        """The step playing (STEPS), or None."""
        return self._step.step if self._step is not None and self.is_playing else None

    def _start(self, banner, duration_seconds, beats=()):
        self._step = None
        super()._start(banner, duration_seconds, beats)

    def set_animation_data(self, sprites, background_colors=None, frame_rate=3):
        self._step = None
        super().set_animation_data(sprites, background_colors, frame_rate)

    def stop(self):
        super().stop()
        self._step = None

    def update(self):
        if self._step is None:
            super().update()
            return
        # A step ends after its time (the encounter waits for it to end)
        if (pygame.time.get_ticks() - self.start_time) / 1000.0 >= self.animation_duration:
            self.stop()

    # ------------------------------------------------------------ drawing
    def draw(self, surface, ui_local=False):
        look = self._step
        if look is None:
            super().draw(surface, ui_local)
            return
        if not self.is_playing:
            return
        s = self.scale()
        w, h = self.size()
        if s == 1 and surface.get_size() == (w, h):
            canvas = surface
        else:
            if self._canvas is None or self._canvas.get_size() != (w, h):
                self._canvas = pygame.Surface((w, h))
            canvas = self._canvas
        paint(canvas, look, (pygame.time.get_ticks() - self.start_time) / 1000.0, full=flashy())
        if canvas is not surface:
            if s == 1:
                surface.blit(canvas, (0, 0))
            else:
                pygame.transform.scale(canvas, (w * s, h * s), surface.subsurface((0, 0, w * s, h * s)))
