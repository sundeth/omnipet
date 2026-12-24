"""
HIGHER OR LOWER's art (training.higher_lower_training; the Tamagotchi GEN2's
game, a training for every module, owner 2026-12-22), as its mockup draws it
(utilities/claude/ui_rework/number_mockup.py; "go on with the coding").

The device's dots, read off its running program (utilities/TAMAGOTCHI/
sprites/p2_chi.json, its digits), kept here dot for dot because utilities/ is
not shipped: DIGITS 0-9, 8 x 8. The rest is Look This Way!'s
(ui.minigames.look_art): the strip, the eggs, the device's arrow (turned up
and down here), the sun and the cloud, READY's hearts, the count.

Ours: the cards and their question mark, the arrows on the buttons turned.

Every picture is built at 1x, colour-keyed on look_art.KEY, for the caller to
scale whole and keep: a frame is blits.
"""
import pygame

from ui.minigames import look_art

KEY = look_art.KEY

# ---------------------------------------------------------------- the device's dots
DIGITS = [
    ["........", "...##...", "..#..#..", "..#..#..", "..#..#..", "..#..#..", "..#..#..", "...##..."],
    ["........", "....#...", "...##...", "....#...", "....#...", "....#...", "....#...", "....#..."],
    ["........", "...##...", "..#..#..", "..#..#..", "....#...", "...#....", "..#.....", "..####.."],
    ["........", "...##...", "..#..#..", ".....#..", "....#...", ".....#..", "..#..#..", "...##..."],
    ["........", "...##...", "..#.#...", "..#.#...", "..#.#...", "..####..", "....#...", "....#..."],
    ["........", "..####..", "..#.....", "..#.....", "..###...", ".....#..", ".....#..", "..###..."],
    ["........", "...##...", "..#..#..", "..#.....", "..###...", "..#..#..", "..#..#..", "...##..."],
    ["........", "..####..", "..#..#..", ".....#..", "....#...", "...#....", "...#....", "...#...."],
    ["........", "...##...", "..#..#..", "..#..#..", "...##...", "..#..#..", "..#..#..", "...##..."],
    ["........", "...##...", "..#..#..", "..#..#..", "...###..", ".....#..", "..#..#..", "...##..."],
]
#: Ours: the card of the number still to come
QUESTION = ["........", "..###...", ".#...#..", ".....#..", "....#...", "...#....", "........", "...#...."]

# ---------------------------------------------------------------- the cards
#: A card's size (1x)
CARD_W, CARD_H = 40, 44
CARD = ((250, 250, 246), (220, 214, 196), (120, 110, 90))          # face, its shade, its rim
CARD_LIT = ((255, 246, 196), (236, 214, 120), (150, 110, 20))      # a right guess's card
DIGIT_INK = (54, 50, 66)
DIGIT_DOT = 4


def arrow_rows(up):
    """The device's arrow (look_art.ARROW, pointing left) turned to point up,
    or down."""
    left = look_art.ARROW
    rows = ["".join(left[len(left) - 1 - x][y] if x < len(left) else "." for x in range(8)) for y in range(8)]
    return rows if up else rows[::-1]


def button(guess, state):
    """The device's yellow button (look_art.button) with an arrow down
    (LOWER) or up (HIGHER): "up", "down" (pressed) or "dim"."""
    out = look_art.button("left", state).copy()
    body = look_art.DIM_BUTTON[0] if state == "dim" else look_art.BUTTON
    dy = 3 if state == "down" else 0
    out.fill(body, (13, 9 + dy, 26, 24))
    ink = (86, 104, 120) if state == "dim" else look_art.ARROW_INK
    arrow = look_art.picture(arrow_rows(guess == "higher"), ink, 3)
    out.blit(arrow, (26 - arrow.get_width() // 2, 11 + dy))
    out.set_colorkey(KEY)
    return out


def card(number, lit=False):
    """A number card, the device's digit at DIGIT_DOT px a dot (None: the
    question mark); *lit*: gold, a right guess's."""
    face, shade, rim = CARD_LIT if lit else CARD
    out = pygame.Surface((CARD_W, CARD_H))
    out.fill(KEY)
    pygame.draw.rect(out, rim, (0, 0, CARD_W, CARD_H), border_radius=6)
    pygame.draw.rect(out, shade, (2, 2, CARD_W - 4, CARD_H - 4), border_radius=5)
    pygame.draw.rect(out, face, (2, 2, CARD_W - 6, CARD_H - 7), border_radius=5)
    rows = QUESTION if number is None else DIGITS[number]
    dots = look_art.picture(rows, DIGIT_INK, DIGIT_DOT)
    out.blit(dots, ((CARD_W - 2 - dots.get_width()) // 2 + 1, (CARD_H - 3 - dots.get_height()) // 2 + 1))
    out.set_colorkey(KEY)
    return out
