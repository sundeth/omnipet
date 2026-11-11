"""
TWIN: the banners of the Twin's training (Command; the Digimon Twin).

READY and the results are the game's normal banners (ui.components.
minigame_banners.Banner: a word on a band, chevrons counting the beeps, the
shared GO burst), in the two Twins' colours: READY in the L's blue, GOOD in
its blue, GREAT! in the R's orange, EXCELLENT crimson, BAD a slate grey. Owner,
2026-11-11: the first set drew the device's whole screens as a grid of LCD
dots over the screen ("the checkered ready and result phases dont look good,
use normal sprites like the rest of the game"); it is kept in
utilities/backups/src/ui/banners/twin.py.bak-20261111-device-screens.

Their letters are the Twin's own (nine rows, a stem two dots wide): R, E, A,
D, Y, S and T read off the device's READY and START screens (the owner's
drawings, utilities/TWIN/originals/minigames; kept below dot for dot with WIN!
and LOSE.., the record the letters are checked against), B, G, O, X, C, L, N
and ! drawn by us in the same hand.
"""
from ui.components.minigame_banners import Banner

DOTS_W, DOTS_H = 24, 16

#: The device's screens ('#' a black dot), the owner's drawings
TWIN_READY = (
    "########################",
    "........................",
    "########################",
    "........................",
    "###..###.####.###..##..#",
    "##.#.##..##.#.##.#.##..#",
    "##.#.##..##.#.##.#.##..#",
    "##.#.##..##.#.##.#.##..#",
    "###..###.####.##.#.##..#",
    "##.#.##..##.#.##.#.#####",
    "##.#.##..##.#.##.#...##.",
    "##.#.##..##.#.##.#...##.",
    "##.#.###.##.#.###....##.",
    "........................",
    "########################",
    "........................",
)
TWIN_START = (
    "##.###.###.###.###.###.#",
    "#...#...#...#...#...#...",
    "........................",
    "####.####.####.###..####",
    "##.#..##..##.#.##.#..##.",
    "##....##..##.#.##.#..##.",
    "##....##..##.#.##.#..##.",
    "####..##..####.###...##.",
    "...#..##..##.#.##.#..##.",
    "...#..##..##.#.##.#..##.",
    "#..#..##..##.#.##.#..##.",
    "####..##..##.#.##.#..##.",
    "........................",
    "#...#...#...#...#...#...",
    "##.###.###.###.###.###.#",
    "########################",
)
TWIN_WIN = (
    "...##################...",
    "##.......######.......##",
    "..######........######..",
    "........########........",
    "........................",
    ".##.##.##.##.##...##.##.",
    ".##.##.##.##.###..##.##.",
    ".##.##.##.##.####.##.##.",
    ".##.##.##.##.#######.##.",
    ".########.##.##.####.##.",
    ".########.##.##..###....",
    "..##..##..##.##...##.##.",
    "........................",
    "........########........",
    "..######........######..",
    "##.......######.......##",
)
TWIN_LOSE = (
    "........................",
    "#..#..#.....#...#.#....#",
    "#.##.###..#.###.###.#..#",
    "####.####.###########.##",
    "########################",
    "#..###....#...#...######",
    "#..###..#.#..##..#######",
    "#..###..#.#..##..#######",
    "#..###..#.#...#...######",
    "#..###..#.###.#..#######",
    "#..###..#.###.#..#######",
    "#....#....#...#...#.#.#.",
    "########################",
    "########################",
    "#..##...###....####...##",
    "........................",
)
#: Where each screen's word stands (its first and last row)
READY_WORD = (4, 12)
START_WORD = (3, 11)

#: The Twin's letters, nine rows: the device's (READY, START), then ours
GLYPHS = {
    "R": ("###.", "##.#", "##.#", "##.#", "###.", "##.#", "##.#", "##.#", "##.#"),
    "E": ("###", "##.", "##.", "##.", "###", "##.", "##.", "##.", "###"),
    "A": ("####", "##.#", "##.#", "##.#", "####", "##.#", "##.#", "##.#", "##.#"),
    "D": ("###.", "##.#", "##.#", "##.#", "##.#", "##.#", "##.#", "##.#", "###."),
    "Y": ("##..#", "##..#", "##..#", "##..#", "##..#", "#####", "..##.", "..##.", "..##."),
    "S": ("####", "##.#", "##..", "##..", "####", "...#", "...#", "#..#", "####"),
    "T": ("####", ".##.", ".##.", ".##.", ".##.", ".##.", ".##.", ".##.", ".##."),
    "B": ("###.", "##.#", "##.#", "##.#", "###.", "##.#", "##.#", "##.#", "###."),
    "G": ("#####", "##..#", "##...", "##...", "##.##", "##..#", "##..#", "##..#", "#####"),
    "O": ("####", "##.#", "##.#", "##.#", "##.#", "##.#", "##.#", "##.#", "####"),
    "X": ("##.##", "##.##", "##.##", ".###.", "..#..", ".###.", "##.##", "##.##", "##.##"),
    "C": ("####", "##.#", "##..", "##..", "##..", "##..", "##..", "##.#", "####"),
    "L": ("##..", "##..", "##..", "##..", "##..", "##..", "##..", "##..", "####"),
    "N": ("##..#", "###.#", "###.#", "##.##", "##.##", "##.##", "##..#", "##..#", "##..#"),
    "!": ("##", "##", "##", "##", "##", "##", "..", "##", "##"),
}
WORD_ROWS = 9


def cut_letters(rows, top, bottom, clear=False):
    """The letters of a device screen's word (rows *top* to *bottom*), cut
    at the columns with no ink: [(column, glyph)], a glyph's '#' a dot of
    the letter (*clear*: the word is the clear dots of a black box)."""
    ink = "." if clear else "#"
    used = [any(rows[r][c] == ink for r in range(top, bottom + 1)) for c in range(len(rows[0]))]
    letters = []
    c = 0
    while c < len(used):
        if not used[c]:
            c += 1
            continue
        end = c
        while end + 1 < len(used) and used[end + 1]:
            end += 1
        letters.append((c, tuple("".join("#" if rows[r][i] == ink else "." for i in range(c, end + 1))
                                  for r in range(top, bottom + 1))))
        c = end + 1
    return letters


#: The two Twins' colours: the L's blue, the R's orange
BLUE, ORANGE = (44, 100, 220), (238, 120, 30)
CRIMSON, SLATE = (218, 44, 78), (72, 80, 112)

_EXCELLENT = Banner("EXCELLENT", CRIMSON, ((255, 255, 255), (255, 228, 236), (255, 176, 196)),
                    (78, 0, 28), sparkles=7, glyphs=GLYPHS)

SET = {
    "megahit": _EXCELLENT,
    "ready": Banner("READY!", BLUE, ((255, 255, 255), (214, 232, 255), (150, 190, 255)), (8, 18, 60),
                    glyphs=GLYPHS),
    "bad": Banner("BAD", SLATE, ((214, 220, 236), (168, 176, 198), (124, 132, 156)), (18, 20, 34),
                  slump=True, shine=False, glyphs=GLYPHS),
    "good": Banner("GOOD", BLUE, ((255, 255, 255), (220, 236, 255), (160, 198, 255)), (8, 18, 60),
                   glyphs=GLYPHS),
    "great": Banner("GREAT!", ORANGE, ((255, 255, 255), (255, 236, 212), (255, 200, 140)), (96, 34, 0),
                    sparkles=4, glyphs=GLYPHS),
    "excellent": _EXCELLENT,
}
