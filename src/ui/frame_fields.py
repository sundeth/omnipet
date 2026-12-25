"""
Frame fields - the reworked frame's look for text fields, code boxes and
their on-screen keyboards (UI rework 3.0, the login scene, 2026-11-20: the
TABS mockup of utilities/claude/ui_rework/login_mockups.py, owner-approved).

TextInput and CodeEntry draw this way only when their ``frame_style`` is on
(opt-in: every other scene keeps the old look). Everything is drawn at 1x in
the scene's palette (ui.scene_palette) and scaled whole:

    well(...)            a field or a box: sunk, cut corners, a rim
    keyboard_rect(...)   the keyboard's place: the UI square's width, its
                         bottom on the description bar's line (the old
                         keyboard covered the bar and its messages)
    draw_keyboard(...)   cut-corner keys on the frame's panel, the chosen key
                         under the standard cursor's four corners
    key_at(...)          the key under a click or a tap
    lcd_caps(text)       an LCD word in one height (the devices' small caps)
"""
import pygame

from ui import lcd_font, pixel_art
from ui.scene_palette import scene_palette
from ui.ui_constants import BASE_RESOLUTION

#: The description bar's line (1x): the keyboard ends above it
BOTTOM = 224

_cache = {}


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def palette(manager):
    """The scene's frame palette with the fields' own roles."""
    key = (manager.theme, tuple(manager.get_theme_colors().get("fg", (0, 0, 0))))
    if key not in _cache:
        P = dict(scene_palette(manager.theme, manager.get_theme_colors()))
        P["ink"] = (238, 238, 238)
        P["dim"] = (128, 130, 136)
        P["error"] = (255, 98, 98)
        P["well"] = mix(P["background"], P["panel_shadow"], 0.65)
        _cache[key] = P
    return _cache[key]


def cut_points(rect, cut):
    x, y, w, h = rect
    return [(x + cut, y), (x + w - 1 - cut, y), (x + w - 1, y + cut), (x + w - 1, y + h - 1 - cut),
            (x + w - 1 - cut, y + h - 1), (x + cut, y + h - 1), (x, y + h - 1 - cut), (x, y + cut)]


def well(canvas, P, rect, rim, cut=3):
    """A sunk plate with cut corners: dark, a shadow along its top, *rim*."""
    r = pygame.Rect(rect)
    pygame.draw.polygon(canvas, P["well"], cut_points(r, cut))
    canvas.fill(mix(P["well"], (0, 0, 0), 0.35), (r.x + cut, r.y + 1, r.w - 2 * cut, 1))
    pygame.draw.polygon(canvas, rim, cut_points(r, cut), 1)
    return r


def rim(P, focused, error=False):
    if error:
        return P["error"]
    return P["highlight"] if focused else mix(P["line"], P["background"], 0.45)


def scale_of(manager):
    return max(1, int(manager.ui_scale)) if manager else 1


def keyboard_rect(manager, height):
    """The keyboard on screen: the UI square's width, *height* (1x) tall,
    ending on the description bar's line."""
    scale = scale_of(manager)
    return pygame.Rect(manager.ui_offset_x, manager.ui_offset_y + (BOTTOM - height) * scale,
                       BASE_RESOLUTION * scale, height * scale)


def key_rects(rows, height):
    """(rect at 1x in the keyboard, row, col, label, action) of every key;
    *rows* are lists of (label, action, span)."""
    out = []
    row_h = height // len(rows)
    for r, row in enumerate(rows):
        span = sum(k[2] for k in row)
        unit = (BASE_RESOLUTION - 4) / span
        acc = 2.0
        for c, (label, action, s) in enumerate(row):
            x0, x1 = int(round(acc)), int(round(acc + s * unit))
            out.append((pygame.Rect(x0 + 1, 3 + r * row_h, x1 - x0 - 2, row_h - 3), r, c, label, action))
            acc += s * unit
    return out


#: Key labels the frame's keyboard writes as words
WORDS = {"backspace": "DEL", "space": "SPACE"}


def draw_keyboard(target, manager, rows, height, chosen=None, words=None):
    """The keyboard over *target* (the screen) at its place: *chosen* is the
    (row, col) of the key under the cursor, or None (a keypad tapped only)."""
    from ui import library_kit as kit
    P = palette(manager)
    canvas = pygame.Surface((BASE_RESOLUTION, height))
    canvas.fill(mix(P["background"], P["panel_shadow"], 0.5))
    canvas.fill(P["line"], (0, 0, BASE_RESOLUTION, 1))
    words = dict(WORDS, **(words or {}))
    lit_rect = None
    for rect, r, c, label, action in key_rects(rows, height):
        special = action in ("shift", "symbols", "abc", "backspace")
        fill = P["panel_shadow"] if special else P["panel"]
        if action == "confirm":
            fill = mix(P["panel"], P["title"], 0.25)
        pygame.draw.polygon(canvas, fill, cut_points(rect, 2))
        canvas.fill(P["panel"] if special else P["panel_light"], (rect.x + 2, rect.y, rect.w - 4, 1))
        text = words.get(action, label)
        if kit.twidth(text) > rect.w - 2:
            text = label
        lit = chosen == (r, c)
        if lit:
            lit_rect = rect
        ink = P["highlight"] if lit else (P["title"] if action == "confirm" else (P["dim"] if special else P["ink"]))
        kit.T(canvas, text, rect.centerx, rect.y + (rect.h - kit.cap_height()) // 2, ink, "c")
    if lit_rect is not None:
        corners(canvas, lit_rect.inflate(2, 2), P["highlight"])
    rect = keyboard_rect(manager, height)
    target.blit(pixel_art.upscale(canvas, scale_of(manager)), rect.topleft)


def corners(canvas, rect, color, n=4):
    """The standard cursor's four corners round *rect* (still)."""
    x, y, w, h = rect
    for cx, cy, sx, sy in ((x, y, 1, 1), (x + w - 1, y, -1, 1), (x, y + h - 1, 1, -1), (x + w - 1, y + h - 1, -1, -1)):
        canvas.fill(color, (min(cx, cx + sx * (n - 1)), cy, n, 1))
        canvas.fill(color, (cx, min(cy, cy + sy * (n - 1)), 1, n))


def key_at(manager, rows, height, pos):
    """(inside, key): whether *pos* (screen) is on the keyboard, and the key
    there ((rect, row, col, label, action) or None in a gap)."""
    rect = keyboard_rect(manager, height)
    if not rect.collidepoint(pos):
        return False, None
    scale = scale_of(manager)
    local = ((pos[0] - rect.x) // scale, (pos[1] - rect.y) // scale)
    for key in key_rects(rows, height):
        if key[0].inflate(2, 3).collidepoint(local):
            return True, key
    return True, None


#: A short "!" for words in small caps (lcd_font's stands seven dots tall)
_BANG = (".", ".", "#", "#", "#", ".", "#", ".")


def lcd_caps(text):
    """*text* for ui.lcd_font in one height: every letter as the devices'
    small caps (the font mixes full-height R, S, C with small-caps E, O), a
    short "!", a space two dots wide."""
    out = ""
    for ch in text:
        if ch.isalpha() and ch.upper() in lcd_font._SMALL_CAPS:
            key = chr(0xE000 + ord(ch.upper()))
            if key not in lcd_font.GLYPHS:
                rows = lcd_font._SMALL_CAPS[ch.upper()]
                blank = "." * len(rows[0])
                lcd_font.GLYPHS[key] = (blank, blank) + tuple(rows) + (blank,)
            out += key
        elif ch == "!":
            key = chr(0xE021)
            lcd_font.GLYPHS.setdefault(key, _BANG)
            out += key
        elif ch == " ":
            out += "  "
        else:
            out += ch
    return out
