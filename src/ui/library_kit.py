"""
Library kit - what the Library's panes draw with (UI rework 3.0, the TABS
mockup the owner chose on 2026-11-20: utilities/claude/ui_rework/
library_mockups.py). Everything draws at 1x on the view's canvas, which is
scaled whole.

The Library's palette is the frame's with the plates dark and nearly neutral
and ordinary labels grey (owner: "too yellow, its quite heavy"; then "make
some labels grey instead of yellow"): yellow is kept for the title, the open
tab, values and what is chosen.
"""
import math

import pygame

from ui import lcd_font, pixel_art
from ui import press
from ui.components import frame_button
from ui.scene_palette import scene_palette
from ui.ui_constants import TEXT_FONT
from utils.asset_utils import base_font

GOLD = (255, 214, 92)
GREEN = (120, 220, 140)
#: A quest's colour by its state, the old panels' (QuestPanel.get_border_color)
QUEST_COLORS = {"new": (226, 84, 84), "open": (255, 214, 60), "claim": (90, 220, 110), "done": (120, 120, 126)}

ICONS = {
    "quests": (".##########.", "#..........#", "#.#.#####..#", "#..........#", "#.#.#####..#", "#..........#",
               "#.#.###....#", "#..........#", ".##########."),
    "cards": ("...#######..", "...#.....#..", ".#######.#..", ".#.....#.#..", ".#.###.#.#..", ".#.###.#.#..",
              ".#.....#.#..", ".#.###.###..", ".#.....#....", ".#######...."),
    "dex": (".####..####.", "#....##....#", "#.##.##.##.#", "#....##....#", "#.##.##.##.#", "#....##....#",
            "#....##....#", ".####..####.", "....####...."),
    "box": (".....##.....", "..#..##..#..", "...#.##.#...", "....####....", "############", "....####....",
            "...#.##.#...", "..#..##..#..", ".....##....."),
    "set": ("....####....", ".##.####.##.", ".##########.", "..###..###..", "####....####", "####....####",
            "..###..###..", ".##########.", ".##.####.##.", "....####...."),
    "secrets": ("...######...", "..##....##..", "..##....##..", ".##########.", ".##########.", ".####..####.",
                ".####..####.", ".##########.", ".##########."),
    "check": ("......#", ".....##", "#...##.", "##.##..", ".###...", "..#...."),
    "star": ("..#..", "..#..", "#####", ".###.", "#...#"),
    "plus": ("..#..", "..#..", "#####", "..#..", "..#.."),
    "skull": (".#####.", "#######", "#.###.#", "#######", ".##.##.", ".#####.", ".#.#.#."),
    "lock": ("..###..", ".#...#.", ".#...#.", "#######", "###.###", "###.###", "#######"),
}

_cache = {}

lcd_font.GLYPHS.setdefault("/", ("....#", "...#.", "...#.", "..#..", "..#..", ".#...", ".#...", "#...."))
lcd_font.GLYPHS.setdefault(":", (".", ".", "#", ".", ".", "#", ".", "."))


def lerp(a, b, t):
    return a + (b - a) * t


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def palette(manager):
    """The Library's palette (see the module's note)."""
    key = ("palette", manager.theme)
    if key not in _cache:
        P = dict(scene_palette(manager.theme, manager.get_theme_colors()))
        grey = (58, 58, 62)
        P["yellow"] = P["line"]
        P["panel_light"] = mix(mix(P["panel_light"], grey, 0.55), P["background"], 0.25)
        P["panel"] = mix(mix(P["panel"], grey, 0.6), P["background"], 0.35)
        P["panel_shadow"] = mix(mix(P["panel_shadow"], grey, 0.6), P["background"], 0.45)
        P["line"] = mix(mix(P["line"], (150, 150, 150), 0.6), P["background"], 0.45)
        P["text"] = (206, 206, 200)
        P["dim"] = (122, 122, 124)
        _cache[key] = P
    return _cache[key]


def quest_palette(P, color):
    """*P* with the plate tinted and rimmed in a quest's colour."""
    key = ("quest", id(P), color)
    if key not in _cache:
        out = dict(P)
        out["line"] = out["highlight"] = color
        for role in ("panel_light", "panel", "panel_shadow"):
            out[role] = mix(P[role], color, 0.14)
        _cache[key] = out
    return _cache[key]


# ---------------------------------------------------------------- text
def _font():
    if "font" not in _cache:
        font = base_font(TEXT_FONT, 16)
        cap = pixel_art.ink_rect(font.render("A", False, (255, 255, 255)))
        _cache["font"] = (font, cap.y, cap.h)
    return _cache["font"]


def cap_height():
    return _font()[2]


def _text(text, color):
    key = ("t", text, color)
    pic = _cache.get(key)
    if pic is None:
        if len(_cache) > 4000:
            for k in [k for k in _cache if k[0] in ("t", "w")]:
                del _cache[k]
        raw = _font()[0].render(text, False, color)
        pic = _cache[key] = (raw, pixel_art.ink_rect(raw))
    return pic


def twidth(text):
    key = ("w", text)
    if key not in _cache:
        _cache[key] = _text(text, (255, 255, 255))[1].w if text else 0
    return _cache[key]


def T(canvas, text, x, y, color, align="l", maxw=None):
    """*text* with the top of its capitals at *y*; *align* l, c or r about *x*;
    cut with ".." to *maxw*. Returns its width."""
    text = str(text)
    if not text:
        return 0
    if maxw:
        while len(text) > 2 and twidth(text) > maxw:
            text = text[:-3] + ".."
    pic, ink = _text(text, tuple(color))
    if align == "c":
        x -= ink.w // 2
    elif align == "r":
        x -= ink.w
    canvas.blit(pic, (x - ink.x, y - _font()[1]))
    return ink.w


def wrap(text, maxw):
    lines, line = [], ""
    for word in str(text).split():
        trial = (line + " " + word).strip()
        if line and twidth(trial) > maxw:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line] if line else lines


def lcd(text, ink, dot=1):
    key = ("lcd", str(text), tuple(ink), dot)
    if key not in _cache:
        _cache[key] = lcd_font.lcd_text(str(text), dot=dot, ink=ink)
    return _cache[key]


def L(canvas, text, x, y, ink, align="l", dot=1):
    pic = lcd(text, ink, dot)
    if align == "c":
        x -= pic.get_width() // 2
    elif align == "r":
        x -= pic.get_width()
    canvas.blit(pic, (x, y))
    return pic.get_width()


# ---------------------------------------------------------------- shapes
def icon(name, color):
    key = ("icon", name, tuple(color))
    if key not in _cache:
        rows = ICONS[name]
        s = pygame.Surface((len(rows[0]), len(rows)), pygame.SRCALPHA)
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch == "#":
                    s.set_at((i, j), color)
        _cache[key] = s
    return _cache[key]


def put_icon(canvas, name, cx, cy, color):
    pic = icon(name, color)
    canvas.blit(pic, (cx - pic.get_width() // 2, cy - pic.get_height() // 2))


def plate(canvas, rect, P, focused=False, dim=False, pressed=False, cut=4):
    """A cut-corner plate in the palette's panel colours. *pressed*: the
    press's phase (ui.press: the plate swells, its rim white while it
    flashes). Returns its rect (not the swollen one)."""
    home = pygame.Rect(rect)
    grow = press.swell(pressed)
    r = home.inflate(2 * grow, 2 * grow)
    x, y, w, h = r
    pts = [(x + cut, y), (x + w - 1 - cut, y), (x + w - 1, y + cut), (x + w - 1, y + h - 1 - cut),
           (x + w - 1 - cut, y + h - 1), (x + cut, y + h - 1), (x, y + h - 1 - cut), (x, y + cut)]
    fill = press.WHITE if press.flash(pressed) else P["panel"]
    if dim and not press.flash(pressed):
        fill = mix(fill, P["background"], 0.5)
    pygame.draw.polygon(canvas, fill, pts)
    canvas.fill(mix(P["panel_light"], P["background"], 0.5 if dim else 0), (x + cut, y + 1, w - 2 * cut, 1))
    canvas.fill(P["panel_shadow"], (x + cut, y + h - 2, w - 2 * cut, 1))
    rim = press.WHITE if press.flash(pressed) else P["highlight"] if focused or pressed else (mix(P["line"], P["background"], 0.5) if dim else P["line"])
    pygame.draw.polygon(canvas, rim, pts, 1)
    return home


def well(canvas, rect, P):
    r = pygame.Rect(rect)
    canvas.fill(P["panel_shadow"], r)
    canvas.fill(mix(P["panel_shadow"], P["background"], 0.5), (r.x, r.y, r.w, 1))
    canvas.fill(P["panel_light"], (r.x, r.bottom - 1, r.w, 1))
    return r


def bar(canvas, x, y, w, h, part, P, color=None):
    canvas.fill(P["panel_shadow"], (x, y, w, h))
    if part > 0:
        canvas.fill(color or P["title"], (x, y, max(1, int(w * min(1.0, part))), h))


def segments(canvas, x, y, w, h, n, filled, P, color):
    if n > 12 or n < 1:
        return bar(canvas, x, y, w, h, filled / max(1, n), P, color)
    sw = (w - (n - 1)) // n
    for k in range(n):
        canvas.fill(color if k < filled else P["panel_shadow"], (x + k * (sw + 1), y, sw, h))


def arrow(canvas, x, y, direction, color, size=4):
    """A small triangle pointing left (-1) or right (1), its tip at x."""
    for k in range(size):
        canvas.fill(color, (x - direction * k if direction > 0 else x + k, y - k, 1, 2 * k + 1))


def arrow_button(canvas, P, rect, direction, lit=False, dim=False):
    """An arrow on a small plate: every arrow a pointer can press is one of
    these (owner, 2026-11-20: arrows must read as buttons). Returns its rect,
    which is also what a click on it covers."""
    r = plate(canvas, rect, P, focused=lit, dim=dim, cut=2)
    ink = P["dim"] if dim else (P["highlight"] if lit else P["title"])
    size = 4 if min(r.w, r.h) >= 13 else 3
    half = size // 2
    arrow(canvas, r.centerx + (half if direction > 0 else -half), r.centery, direction, ink, size)
    return r


def chip(canvas, P, x, y, text, lit=False, pressed=False, width=44, enabled=True):
    """A frame button's picture (the item list's USE chip)."""
    key = ("chip", id(P), text, lit, pressed, width, enabled)
    if key not in _cache:
        _cache[key] = frame_button.compose(P, width, text, lit=lit, pressed=pressed, enabled=enabled, centered=True)
    if _cache[key] is not None:
        picture = _cache[key]
        if press.flash(pressed):
            picture = press.whitened(picture)
        picture = press.swollen(picture, pressed)
        canvas.blit(picture, (x - (picture.get_width() - width) // 2, y - (picture.get_height() - 21) // 2))
    return pygame.Rect(x, y, width, 21)


def pips(canvas, cx, y, pages, page, P, w=100):
    """Page pips, or a short track when there are too many."""
    if pages <= 1:
        return
    if pages * 6 <= w:
        x = cx - (pages * 6 - 2) // 2
        for k in range(pages):
            canvas.fill(P["title"] if k == page else P["panel_light"], (x + k * 6, y, 4, 3))
    else:
        canvas.fill(P["panel_light"], (cx - w // 2, y + 1, w, 1))
        tw = max(6, w // pages)
        canvas.fill(P["title"], (cx - w // 2 + int((w - tw) * page / (pages - 1)), y, tw, 3))


def fitted(surface, box):
    """*surface* reduced to its pixel grid, at the largest whole scale that
    fits *box* (cached by the surface)."""
    key = ("fit", id(surface), box)
    hit = _cache.get(key)
    if hit is None or hit[0] is not surface:
        hit = _cache[key] = (surface, pixel_art.fit_whole(pixel_art.native_pixels(surface), box))
    return hit[1]


def darkened(surface, level=110):
    key = ("dark", id(surface), level)
    hit = _cache.get(key)
    if hit is None or hit[0] is not surface:
        dark = surface.copy()
        dark.fill((level, level, level, 255), special_flags=pygame.BLEND_RGBA_MULT)
        hit = _cache[key] = (surface, dark)
    return hit[1]


def scaled(surface, size):
    """*surface* smoothly scaled to *size* (art that is not pixel art; cached)."""
    key = ("scaled", id(surface), tuple(size))
    hit = _cache.get(key)
    if hit is None or hit[0] is not surface:
        hit = _cache[key] = (surface, pygame.transform.smoothscale(surface, size))
    return hit[1]


class Cursor:
    """The standard cursor: four corners in the highlight colour that slide
    to the focused control and breathe."""

    def __init__(self):
        self.rect = None
        self.moving = False

    def draw(self, canvas, target, P, t, dt):
        target = pygame.Rect(target)
        if self.rect is None:
            self.rect = [float(v) for v in target]
        k = min(1.0, dt * 16)
        new = [lerp(a, b, k) for a, b in zip(self.rect, target)]
        self.moving = any(abs(a - b) >= 0.5 for a, b in zip(new, target))
        self.rect = new if self.moving else [float(v) for v in target]
        x, y, w, h = (int(round(v)) for v in self.rect)
        grow = 2 + (1 if math.sin(t * math.pi * 2) > 0 else 0)
        x, y, w, h = x - grow, y - grow, w + 2 * grow, h + 2 * grow
        c, n = P["highlight"], 4
        for cx, cy, sx, sy in ((x, y, 1, 1), (x + w - 1, y, -1, 1), (x, y + h - 1, 1, -1), (x + w - 1, y + h - 1, -1, -1)):
            canvas.fill(c, (min(cx, cx + sx * (n - 1)), cy, n, 1))
            canvas.fill(c, (cx, min(cy, cy + sy * (n - 1)), 1, n))
