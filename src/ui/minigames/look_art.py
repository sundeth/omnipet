"""
Look This Way!'s art (training.look_training; the Tamagotchi GEN1's game, a
training for every module, owner 2026-12-21), as the mockup the owner approved
draws it (utilities/claude/ui_rework/look_mockup.py: "1 - ok").

The device's dots, read off its running program (utilities/TAMAGOTCHI/
mechanics_classic.md 1.6), kept here dot for dot because utilities/ is not
shipped: ARROW (the device's arrow, on the buttons and over the pets), SUN
(beside its joy), CLOUD and PUFF (beside its sulk), HEART_FULL and
HEART_LINE (READY's hearts; the count's heart), FACE (the count's face).

Ours: the colours, the strip of the device's shell with the jagged white edge
of its picture, its two yellow buttons, the rounds' eggs, the big arrow over
the pets and its outline.

Every picture is built at 1x, colour-keyed on KEY, for the caller to scale
whole (ui.pixel_art.upscale) and keep: a frame is blits.
"""
import pygame

KEY = (255, 0, 255)

# ---------------------------------------------------------------- colours
SHELL, SHELL_HI, SHELL_LO, SHELL_LINE = (104, 184, 238), (150, 210, 248), (74, 150, 210), (22, 62, 118)
PAPER = (250, 250, 246)                         # the jagged frame round the device's picture
BUTTON, BUTTON_HI, BUTTON_LO, BUTTON_RIM = (255, 214, 48), (255, 240, 150), (226, 160, 16), (138, 84, 8)
DIM_BUTTON = ((176, 190, 190), (200, 212, 212), (140, 158, 166), (70, 100, 130))
ARROW_INK = (96, 52, 0)
#: YES! and NO! in the banners' letters: (top, middle, bottom), outline
GOLD = (((255, 250, 200), (255, 214, 48), (236, 160, 16)), (96, 52, 0))
BLUE = (((220, 236, 250), (150, 190, 226), (104, 144, 190)), (20, 44, 84))
#: The strip's words
STRIP_INK = (((255, 255, 255), (255, 255, 255), (222, 240, 252)), SHELL_LINE)
#: A pet's shadow on the print
SHADE = (214, 202, 164)
#: READY's hearts: lit, its fill; unlit
HEART_LIT, HEART_FILL, HEART_DARK = (236, 72, 96), (255, 222, 228), (150, 190, 226)

# ---------------------------------------------------------------- the device's dots
ARROW = ["....#...", "...##...", "..#####.", ".######.", "..#####.", "...##...", "....#..."]
SUN = ["...#....", ".#....#.", "...##...", "#.#..#..", "..#..#.#", "...##...", ".#....#.", "....#..."]
CLOUD = ["....##..", "...####.", ".#######", ".######.", "..#####.", "...##...", "........", "#......."]
PUFF = ["........", "........", "........", "......##", ".....##.", "........", "...#....", "........"]
HEART_FULL = [".##.##..", "#.#####.", "#.#####.", "#######.", ".#####..", "..###...", "...#...."]
HEART_LINE = [".##.##..", "#..#..#.", "#.....#.", "#.....#.", ".#...#..", "..#.#...", "...#...."]
FACE = [".#####..", "#######.", "#.###.#.", "#######.", "#.###.#.", "##...##.", ".#####.."]


def mirrored(rows):
    return [r[::-1] for r in rows]


def picture(rows, colour, k=1, fill=None):
    """Device dots as a picture, *k* pixels a dot; *colour* a colour or a
    function of the dot (x, y); *fill*: what they enclose."""
    w, h = len(rows[0]), len(rows)
    out = pygame.Surface((w * k, h * k))
    out.fill(KEY)
    if fill:
        outside, todo = set(), [(x, y) for x in range(-1, w + 1) for y in range(-1, h + 1)
                                if x in (-1, w) or y in (-1, h)]
        while todo:
            x, y = todo.pop()
            if (x, y) in outside or not (-1 <= x <= w and -1 <= y <= h):
                continue
            if 0 <= x < w and 0 <= y < h and rows[y][x] == "#":
                continue
            outside.add((x, y))
            todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        for y in range(h):
            for x in range(w):
                if rows[y][x] != "#" and (x, y) not in outside:
                    out.fill(fill, (x * k, y * k, k, k))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == "#":
                c = colour(x, y) if callable(colour) else colour
                out.fill(c, (x * k, y * k, k, k))
    out.set_colorkey(KEY)
    return out


def egg_lamp(state):
    """A round's egg, 12 x 14: not played (None), right (True, gold, the
    device's happy face) or wrong (False, blue, cracked)."""
    body, hi, lo, rim = {None: ((250, 244, 222), (255, 255, 248), (226, 214, 178), (176, 160, 118)),
                         True: ((255, 214, 48), (255, 246, 170), (236, 164, 16), (138, 84, 8)),
                         False: ((122, 156, 200), (168, 194, 226), (88, 120, 168), (34, 58, 102))}[state]
    out = pygame.Surface((12, 14))
    out.fill(KEY)
    rows = [4, 6, 8, 10, 10, 12, 12, 12, 12, 12, 12, 10, 8, 6]
    for y, w in enumerate(rows):
        out.fill(rim, ((12 - w) // 2, y, w, 1))
    for y, w in enumerate(rows):
        if 0 < y < 13:
            w = min(w, rows[y - 1] + 2, (rows + [0])[y + 1] + 2) - 2
            x = (12 - w) // 2
            out.fill(body, (x, y, w, 1))
            out.fill(lo, (x + w - 2, y, 2, 1))
    out.fill(hi, (4, 3, 2, 3))
    if state is False:                          # it never hatched: a crack
        for x, y in ((3, 7), (4, 8), (5, 7), (6, 8), (7, 7), (8, 8)):
            out.fill(rim, (x, y, 1, 1))
    if state is True:                           # the device's happy face
        for x, y in ((4, 7), (7, 7), (4, 10), (5, 11), (6, 11), (7, 10)):
            out.fill(rim, (x, y, 1, 1))
    out.set_colorkey(KEY)
    return out


#: A button's size (1x)
BUTTON_W, BUTTON_H = 52, 48


def button(side, state):
    """A yellow button of the device with its arrow, 52 x 48: "up", "down"
    (pressed) or "dim" (the other one, once a side is pressed)."""
    body, hi, lo, rim = DIM_BUTTON if state == "dim" else (BUTTON, BUTTON_HI, BUTTON_LO, BUTTON_RIM)
    out = pygame.Surface((BUTTON_W, BUTTON_H))
    out.fill(KEY)
    dy = 3 if state == "down" else 0
    pygame.draw.ellipse(out, SHELL_LINE, (0, 4, 52, 44))            # the hole in the shell
    if not dy:
        pygame.draw.ellipse(out, lo, (2, 5, 48, 40))                # its side
    pygame.draw.ellipse(out, rim, (2, 1 + dy, 48, 40))
    pygame.draw.ellipse(out, body, (4, 3 + dy, 44, 36))
    pygame.draw.ellipse(out, hi, (10, 5 + dy, 20, 8))
    pygame.draw.ellipse(out, body, (12, 7 + dy, 20, 8))
    ink = (86, 104, 120) if state == "dim" else ARROW_INK
    rows = ARROW if side == "left" else mirrored(ARROW)
    arrow = picture(rows, ink, 3)
    out.blit(arrow, (26 - 12, 11 + dy))
    out.set_colorkey(KEY)
    return out


#: The strip's height (1x)
STRIP_H = 72


def strip(width=240):
    """The foot of the screen, *width* wide: the shell, its jagged white edge
    over it, two light bands across it."""
    out = pygame.Surface((width, STRIP_H))
    out.fill(KEY)
    out.fill(SHELL, (0, 10, width, 62))
    for x in range(-60, width, 2):                                  # the shell's two light bands
        for y in range(10, 72, 2):
            k = (x + y) // 2
            if 30 <= k < 44 or 92 <= k < 98:
                out.fill(SHELL_HI, (x, y, 2, 2))
    out.fill(SHELL_LO, (0, 68, width, 4))
    out.fill(PAPER, (0, 5, width, 5))
    for x in range(0, width, 8):
        out.fill(PAPER, (x + 2, 2, 4, 3))
        out.fill(PAPER, (x + 2, 10, 4, 3))
    out.fill(SHELL_LINE, (0, 13, width, 1))
    for x in range(0, width, 8):
        out.fill(PAPER, (x + 2, 13, 4, 1))
    out.set_colorkey(KEY)
    return out


def big_arrow(side, state):
    """The arrow over the pets (4 px a dot, an outline round it): "plain"
    (where they look), "right" (gold) or "wrong" (blue)."""
    rows = ARROW if side == "left" else mirrored(ARROW)
    fill, rim = {"plain": (SHELL, SHELL_LINE), "right": (BUTTON, BUTTON_RIM),
                 "wrong": ((122, 156, 200), (34, 58, 102))}[state]
    dots = picture(rows, fill, 4)
    mask = pygame.mask.from_surface(dots)
    out = pygame.Surface((dots.get_width() + 4, dots.get_height() + 4))
    out.fill(KEY)
    edge = mask.to_surface(setcolor=rim, unsetcolor=KEY)
    edge.set_colorkey(KEY)
    for dx in (0, 2, 4):
        for dy in (0, 2, 4):
            out.blit(edge, (dx, dy))
    out.blit(dots, (2, 2))
    out.set_colorkey(KEY)
    return out


def mark(name, k):
    """Beside a pet at the verdict, *k* px a dot: "sun" (its joy), "cloud"
    and "puff" (its sulk, in turn)."""
    if name == "sun":
        return picture(SUN, (236, 140, 10), k, (255, 226, 90))
    if name == "cloud":
        return picture(CLOUD, lambda x, y: (112, 112, 140) if y < 3 else (84, 84, 112), k)
    return picture(PUFF, (84, 84, 112), k)


def heart(full, k=4):
    """READY's heart, *k* px a dot: lit (full) or its outline."""
    if full:
        return picture(HEART_FULL, HEART_LIT, k, HEART_FILL)
    return picture(HEART_LINE, HEART_DARK, k)


def hearts(lit, k=4, gap=7):
    """READY's four hearts in a row, the first *lit* of them full."""
    one = heart(True, k)
    w, h = one.get_size()
    out = pygame.Surface((4 * w + 3 * gap, h))
    out.fill(KEY)
    for n in range(4):
        out.blit(heart(n < lit, k), (n * (w + gap), 0))
    out.set_colorkey(KEY)
    return out


def score(right, wrong, text):
    """The device's count under the result's band, 160 x 40: its face, the
    right guesses, VS, the wrong ones, a heart. *text*(string, dot) gives
    the devices' digits (ui.lcd_font.lcd_text)."""
    out = pygame.Surface((160, 40))
    out.fill(KEY)
    out.blit(picture(FACE, BUTTON, 4), (8, 6))
    out.blit(picture(HEART_LINE, HEART_LIT, 4, HEART_FILL), (124, 6))
    for words, cx in ((str(right), 54), ("VS", 80), (str(wrong), 108)):
        t = text(words, 3 if words != "VS" else 2)
        out.blit(t, (cx - t.get_width() // 2, 20 - t.get_height() // 2))
    out.set_colorkey(KEY)
    return out
