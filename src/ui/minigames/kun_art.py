"""
The RakuRaku DinoKun's minigame art: Jokenpo and Study (DINOKUN plan §5,
D10 and D11; 2026-12-18).

The device's own dots, read off the Dinostalgia captures
(utilities/DINOKUN/sprites_dinostalgia/dino/: rock, paper, scissors,
dino_rock, dino_paper, dino_scissors, child_study_*, baby_study_*), kept here
dot for dot because utilities/ is not shipped:

    HANDS     the player's big hand: an outline open at its left edge,
              where the arm leaves the screen (rows 2 and 8 are the wrist)
    PAWS      the pet's small paw, solid
    DESK      the desk every form from Mochikun on studies behind
    BOOK      Babykun's open book, its two lines of text a page

The colours are ours (the device is black on green): the hand in skin tones
inside its outline, each finger lit along its top and shaded along its
bottom, the arm carried off the screen's edge; the paw in its pet's own
colour (``paw_colour``) with a thin dark rim; the desk in wood; the book's
pages white in a red cover. Study's book is the device's book widened to
hold its quiz, three by three dots a page (``quiz_book``, ours).

Every picture is built at 1x, *dot* pixels a dot, once, colour-keyed, for
the caller to scale whole (ui.pixel_art.upscale) and keep: a frame is blits.
"""
import pygame

KEY = (255, 0, 255)

ROCK, PAPER, SCISSORS = "rock", "paper", "scissors"

#: The player's hand at (0, 3) of the device's 19 x 16 screen
HANDS = {
    ROCK: (
        "..##...",
        ".#..##.",
        "##....#",
        ".....##",
        "......#",
        ".....##",
        "......#",
        ".....##",
        "##....#",
        "..####.",
    ),
    PAPER: (
        "..##.....",
        ".#..####.",
        "##......#",
        ".....####",
        "........#",
        ".....####",
        "........#",
        ".....####",
        "##......#",
        "..######.",
    ),
    SCISSORS: (
        "..##......",
        ".#..#.....",
        "##...#####",
        ".........#",
        ".....####.",
        ".........#",
        ".....#####",
        ".....#....",
        "##...#....",
        ".####.....",
    ),
}
HAND_AT = (0, 3)
#: The rows where the hand's outline meets the screen's left edge: between
#: them the hand is open to the arm
WRIST = (2, 8)

#: The pet's paw, and where the device draws it (dots from the screen's top
#: left)
PAWS = {
    ROCK: (
        ".##.",
        "####",
        "####",
        "####",
        "####",
        "####",
        ".##.",
    ),
    PAPER: (
        ".##....",
        ".##....",
        "....##.",
        "##.####",
        "##.####",
        "...####",
        "##.####",
        "##.####",
        "....##.",
        ".##....",
        ".##....",
    ),
    SCISSORS: (
        "....##.",
        "##.####",
        "##.####",
        "...####",
        "##.####",
        "##.####",
        "....##.",
    ),
}
PAW_AT = {ROCK: (15, 5), PAPER: (12, 3), SCISSORS: (12, 5)}
#: The device's screen, in dots
SCREEN = (19, 16)

#: Study: the desk (every form from Mochikun on, at (2, 10)) and the
#: Babykun's open book (at (2, 8))
DESK = ("###############",) + ("#......#......#",) * 5
DESK_AT = (2, 10)
BOOK = (
    "###############",
    "#......#......#",
    "#.####.#.####.#",
    "#......#......#",
    "#.####.#.####.#",
    "#......#......#",
    "#......#......#",
    "###############",
)
BOOK_AT = (2, 8)

#: Our colours
INK = (40, 40, 52)
SKIN = ((255, 228, 200), (246, 198, 156), (222, 160, 120))      # lit, body, shade
HAND_INK = (96, 52, 44)
PAW_FALLBACK = (255, 108, 0)                                    # the background's orange paw
WOOD = ((214, 150, 92), (178, 112, 62), (132, 80, 44))           # lit, body, shade
COVER = ((226, 70, 62), (186, 40, 40), (120, 24, 30))            # the device's red shell
PAGE = ((255, 255, 248), (236, 236, 226))                        # page, its shaded edge
PAGE_LINE = (176, 180, 196)


def paint(rows, palette, dot):
    """*rows* of characters (``.`` nothing, else a key of *palette*) at
    *dot* pixels a dot, on the colour key."""
    h, w = len(rows), max(len(r) for r in rows)
    out = pygame.Surface((w * dot, h * dot))
    out.fill(KEY)
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != ".":
                out.fill(palette[ch], (i * dot, j * dot, dot, dot))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def interior(rows, wrist=WRIST):
    """The cells inside the hand's outline: every empty cell that cannot
    reach the picture's edge, the left edge closed between the wrist rows
    (the arm goes on there)."""
    h, w = len(rows), max(len(r) for r in rows)
    grid = [row.ljust(w, ".") for row in rows]
    outside = set()
    todo = []
    for j in range(h):
        for i in range(w):
            if grid[j][i] != ".":
                continue
            edge = j in (0, h - 1) or i == w - 1 or (i == 0 and not wrist[0] < j < wrist[1])
            if edge:
                outside.add((i, j))
                todo.append((i, j))
    while todo:
        i, j = todo.pop()
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = i + di, j + dj
            if 0 <= a < w and 0 <= b < h and grid[b][a] == "." and (a, b) not in outside:
                outside.add((a, b))
                todo.append((a, b))
    return {(i, j) for j in range(h) for i in range(w) if grid[j][i] == "." and (i, j) not in outside}


def hand_rows(hand, arm=0, closed=False):
    """The hand's rows in our colour keys: ``I`` its outline, ``L``/``B``/
    ``S`` the skin (a cell under the outline lit, one over it shaded).
    *arm* dots of arm go on to its left (the outline's wrist rows and the
    skin between); *closed* shuts the wrist instead (a tile's icon)."""
    rows = HANDS[hand]
    inside = interior(rows)
    w = max(len(r) for r in rows)
    grid = [row.ljust(w, ".") for row in rows]
    out = []
    for j, row in enumerate(grid):
        line = []
        for i, ch in enumerate(row):
            if ch == "#":
                line.append("I")
            elif (i, j) in inside:
                if closed and i == 0:
                    line.append("I")
                elif j > 0 and grid[j - 1][i] == "#":
                    line.append("L")
                elif j + 1 < len(grid) and grid[j + 1][i] == "#":
                    line.append("S")
                else:
                    line.append("B")
            else:
                line.append(".")
        if arm:
            if j in WRIST:
                lead = "I" * arm
            elif WRIST[0] < j < WRIST[1]:
                lead = ("L" if j == WRIST[0] + 1 else "S" if j == WRIST[1] - 1 else "B") * arm
            else:
                lead = "." * arm
            line.insert(0, lead)
        out.append("".join(line))
    return out


def hand_picture(hand, dot, arm=0, closed=False):
    """The player's hand at *dot* pixels a dot (see ``hand_rows``)."""
    lit, body, shade = SKIN
    return paint(hand_rows(hand, arm, closed), {"I": HAND_INK, "L": lit, "B": body, "S": shade}, dot)


def shaded(base, amount):
    """*base* toward white (amount > 0) or black (< 0)."""
    target = 255 if amount > 0 else 0
    k = abs(amount)
    return tuple(int(round(c + (target - c) * k)) for c in base[:3])


def paw_picture(hand, dot, colour=None):
    """The pet's paw at *dot* pixels a dot in *colour* (its pet's own; the
    background's orange without one), lit on the cells with nothing over
    them, shaded on those with nothing under, and a one-pixel dark rim."""
    colour = tuple(colour or PAW_FALLBACK)[:3]
    rows = PAWS[hand]
    w = max(len(r) for r in rows)
    grid = [row.ljust(w, ".") for row in rows]
    keyed = []
    for j, row in enumerate(grid):
        line = []
        for i, ch in enumerate(row):
            if ch == ".":
                line.append(".")
            elif j == 0 or grid[j - 1][i] == ".":
                line.append("L")
            elif j == len(grid) - 1 or grid[j + 1][i] == ".":
                line.append("S")
            else:
                line.append("B")
        keyed.append("".join(line))
    art = paint(keyed, {"L": shaded(colour, 0.35), "B": colour, "S": shaded(colour, -0.25)}, dot)
    rim = shaded(colour, -0.65)
    out = pygame.Surface((art.get_width() + 2, art.get_height() + 2))
    out.fill(KEY)
    mask = pygame.mask.from_surface(art)
    silhouette = mask.to_surface(setcolor=rim + (255,), unsetcolor=(0, 0, 0, 0))
    for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2)):
        out.blit(silhouette, (dx, dy))
    out.blit(art, (1, 1))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def paw_colour(frame):
    """The commonest colour of a pet's *frame* (not near black, grey or
    white), or None: the paw it throws is its own colour (a Dot set's black
    and white leave it the background's orange)."""
    if frame is None:
        return None
    from training.training import palette_of
    picks = palette_of(frame, 4)
    for colour in (picks or ())[1:]:
        if 200 <= sum(colour) < 690 and max(colour) - min(colour) >= 40:
            return colour
    return None


def desk_rows(width):
    """The device's desk *width* dots wide (ours: wider than its 15, to
    hold the book): its top and the legs at its ends and middle."""
    width = max(5, int(width))
    middle = width // 2
    leg = "".join("#" if i in (0, middle, width - 1) else "." for i in range(width))
    return ("#" * width,) + (leg,) * (len(DESK) - 1)


def desk_picture(width, dot):
    """The desk in wood: its top lit along the upper edge, the legs shaded."""
    rows = desk_rows(width)
    keyed = ["B" * len(rows[0])] + [row.replace("#", "S") for row in rows[1:]]
    out = paint(keyed, {"B": WOOD[1], "S": WOOD[2]}, dot)
    out.fill(WOOD[0], (0, 0, out.get_width(), max(1, dot // 3)))
    return out


#: Study's book (ours): the device's book widened to two pages of seven
#: dots, a quiz's three by three dots on each
QUIZ_PAGE = 7
QUIZ_ROWS = 9
#: The spots a page's dots stand on: columns and rows inside a page
QUIZ_SPOTS = (1, 3, 5)


def quiz_book_rows():
    """The book's rows: ``C`` its cover's edge and spine, ``P`` page."""
    width = 2 * QUIZ_PAGE + 3
    spine = QUIZ_PAGE + 1
    rows = ["C" * width]
    for _ in range(QUIZ_ROWS - 2):
        rows.append("".join("C" if i in (0, spine, width - 1) else "P" for i in range(width)))
    rows.append("C" * width)
    return rows


def quiz_spots():
    """Every place a quiz dot may stand, (column, row) in the book's dots:
    the left page's nine, then the right page's."""
    spots = []
    for page in range(2):
        x0 = 1 + page * (QUIZ_PAGE + 1)
        for row in QUIZ_SPOTS:
            for col in QUIZ_SPOTS:
                spots.append((x0 + col, 1 + row))
    return spots


def quiz_book_picture(dot, lines=False):
    """The open book, blank (or with the device's two lines of text a page,
    *lines*), at *dot* pixels a dot: a red cover's edge and spine, white
    pages shaded toward the spine."""
    rows = quiz_book_rows()
    out = paint(rows, {"C": COVER[1], "P": PAGE[0]}, dot)
    width = len(rows[0])
    spine = QUIZ_PAGE + 1
    for j in range(1, QUIZ_ROWS - 1):
        for i in (spine - 1, spine + 1):
            out.fill(PAGE[1], (i * dot, j * dot, dot, dot))
    out.fill(COVER[0], (0, 0, width * dot, max(1, dot // 3)))
    out.fill(COVER[2], (0, (QUIZ_ROWS * dot) - max(1, dot // 3), width * dot, max(1, dot // 3)))
    if lines:
        for page in range(2):
            x0 = (2 + page * (QUIZ_PAGE + 1)) * dot
            for row in (2, 4, 6):
                out.fill(PAGE_LINE, (x0, row * dot, (QUIZ_PAGE - 2) * dot, dot))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out
