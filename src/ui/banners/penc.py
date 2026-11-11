"""
PENC: Count Match Color's banners (the Pendulum Color; PENGZ and D-3 play the
same minigame), in the motifs of the device's own screens (minigames.md):
the colour bands of READY! (#129-#131, comb teeth on their edges) and COUNT!
(#132-#135, zigzag edges, the letters green), and MEGAHIT! (#239: magenta on
black, a rail of slanted teeth above on the right and below on the left;
lightning at the ends from Ver.7's #245). The motifs are the Ver.1 device's
(owner, 2026-11-10: "our minigame should use ver 1 versions of the sprites as
base for the motifs"): the gathering's misc/129-135 and misc/239 (Ver.6 and
Ver.7 have other edges and their own MEGAHIT!, #245; the PENGZ's is #241).

The results take the colours in the order they arrive on the device: BAD the
lavender of no colour yet (letters greyed, sagging), GOOD blue, GREAT yellow,
EXCELLENT red; the top result is the Megahit. The minigame's own READY and
COUNT! are drawn by ui.minigames.count_match (the colour to aim for is the
pet's); this set's READY is the lavender one for any other caller, on the
Banner's beats (the word from the first beep, a chevron more a beep).
"""
import pygame

from ui.components.minigame_banners import BAND_H, Banner, KEY, mix

#: The device's colours with more tones: (highlight, base, shadow, deep)
RED = ((255, 122, 106), (234, 42, 46), (162, 16, 42), (86, 6, 32))
YELLOW = ((255, 250, 170), (250, 218, 34), (202, 144, 12), (112, 70, 8))
BLUE = ((108, 150, 255), (32, 68, 238), (18, 32, 158), (8, 12, 86))
LAVENDER = ((244, 244, 255), (204, 206, 236), (146, 148, 192), (80, 82, 122))
MAGENTA = ((255, 170, 255), (240, 52, 240), (156, 14, 168), (70, 0, 84))
#: COUNT!'s green letters, READY!'s dark ones
GREEN = ((196, 255, 190), (46, 226, 94), (16, 160, 72))
GREEN_OUTLINE = (6, 34, 18)
DARK = ((92, 84, 116), (30, 26, 44), (12, 10, 20))
#: The screen behind: the device's black with the banners' faint stripes
BACKGROUND = ((8, 6, 18), (24, 14, 42))
STRIPES = (30, 22, 50)

#: A device dot on the edges (1x), and COUNT!'s zigzag (every PERIOD dots)
UNIT = 4
PERIOD = 17
ZIGZAG = ("#########ooo##ooo", "o#######ooo####oo", "oo#####ooo######o")
COMB_TOP = (-9, -7, -5, -3, 2, 4, 6, 8)
COMB_ENDS = (1, 3, 5, 7)


def _shade_cells(out, cells, tones, top, unit=UNIT):
    """Fill the edge's dots (*unit* pixels each), each lit from the top left."""
    hi, base, lo, deep = tones
    for (x, y) in cells:
        out.fill(mix(base, hi, 0.35) if top else mix(base, lo, 0.4), (x, y, unit, unit))
        if (x - unit, y) not in cells:
            out.fill(hi, (x, y, 1, unit))
        if (x + unit, y) not in cells:
            out.fill(lo, (x + unit - 1, y, 1, unit))
        if (x, y - unit) not in cells:
            out.fill(mix(hi, (255, 255, 255), 0.3) if top else hi, (x, y, unit, 1))
        if (x, y + unit) not in cells and not top:
            out.fill(deep, (x, y + unit - 1, unit, 1))


class PencBanner(Banner):
    """A Banner on a Pendulum Color band: the body lit from the top with
    faint LCD rows, its edges COUNT!'s zigzag (or READY!'s comb) above and
    below it."""

    def __init__(self, word, tones, letters=GREEN, outline=GREEN_OUTLINE, edge="zigzag", **kw):
        kw.setdefault("background", BACKGROUND)
        kw.setdefault("stripes", STRIPES)
        kw.setdefault("rivets", False)
        super().__init__(word, tones[1], letters, outline, **kw)
        self.tones = tones
        self.edge = edge

    def _band(self, out, w, h, open_width=None):
        y0 = h // 2 - BAND_H // 2
        width = w if open_width is None else max(2, int(open_width))
        x0 = w // 2 - width // 2
        hi, base, lo, deep = self.tones
        for y in range(BAND_H):
            if y < 2:
                tone = mix(base, hi, 0.75 - 0.3 * y)
            elif y < 12:
                tone = mix(base, hi, 0.35 * (1 - (y - 2) / 10))
            elif y < BAND_H - 8:
                tone = mix(base, lo, 0.12) if y % 4 == 3 else base
            elif y < BAND_H - 1:
                tone = mix(base, lo, 0.25 + 0.5 * (y - (BAND_H - 8)) / 7)
            else:
                tone = deep
            out.fill(tone, (x0, y0 + y, width, 1))
        self._edges(out, w, y0, x0, width)

    def _edges(self, out, w, y0, x0, width):
        top_cells, bottom_cells = set(), set()
        units = w // UNIT + 1
        if self.edge == "zigzag":
            for j, row in enumerate(ZIGZAG):
                for u in range(units):
                    if row[u % PERIOD] == "o":
                        top_cells.add((u * UNIT, y0 - (3 - j) * UNIT))
            for j, row in enumerate(reversed(ZIGZAG)):
                for u in range(units):
                    if row[(u + PERIOD // 2) % PERIOD] == "o":
                        bottom_cells.add((u * UNIT, y0 + BAND_H + j * UNIT))
        else:
            middle = w // (2 * UNIT)
            last = w // UNIT - 1
            for d in COMB_TOP:
                for j in (1, 2):
                    top_cells.add(((middle + d) * UNIT, y0 - j * UNIT))
            for d in COMB_ENDS:
                for u in (d, last - d):
                    for j in (0, 1):
                        bottom_cells.add((u * UNIT, y0 + BAND_H + j * UNIT))
        clip = out.get_clip()
        out.set_clip(pygame.Rect(x0, 0, width, out.get_height()))
        _shade_cells(out, top_cells, self.tones, True)
        _shade_cells(out, bottom_cells, self.tones, False)
        out.set_clip(clip)


#: A lightning bolt (#245's ends), 1x
BOLT = (
    "....###",
    "...###.",
    "..###..",
    ".######",
    "...###.",
    "..###..",
    ".##....",
    "##.....",
)
#: MEGAHIT!'s rails on the Ver.1 device (#239, 32 dots across): the dots of
#: the slanted teeth and of the rail they stand on, above the word (rows
#: from the top) and, turned round, under it (rows from the rail down)
MEGA_TOP = ((13, 16, 19, 20, 21, 22, 23, 26, 29), (12, 15, 18, 19, 20, 21, 22, 25, 28), tuple(range(11, 28)))
MEGA_BOTTOM = (tuple(range(4, 21)), (3, 6, 9, 10, 11, 12, 13, 16, 19), (2, 5, 8, 9, 10, 11, 12, 15, 18),
               (1, 4, 7, 8, 9, 10, 11, 14, 17))
MEGA_DOTS = 32
#: A dot of them (1x): the device's 32 across span the word and a little more
MEGA_UNIT = 6


class PencMegahit(PencBanner):
    """MEGAHIT!: the Ver.1 device's (#239), magenta on black: a rail of
    slanted teeth over the band on the right and under it on the left;
    lightning at its ends changing side and colour every 0.24 s."""

    def __init__(self):
        super().__init__("MEGAHIT!", MAGENTA, letters=((255, 255, 255), (255, 150, 255), (236, 52, 236)),
                         outline=(60, 0, 74), sparkles=7)

    def _band(self, out, w, h, open_width=None):
        y0 = h // 2 - BAND_H // 2
        width = w if open_width is None else max(2, int(open_width))
        x0 = w // 2 - width // 2
        hi, base, lo, deep = self.tones
        for y in range(BAND_H):
            tone = mix((30, 4, 40), (12, 0, 18), y / BAND_H)
            out.fill(tone, (x0, y0 + y, width, 1))
        # The rails (#239): a dot clear of the band, the slanted teeth
        # standing on them; the device's 32 dots about the screen's middle
        unit = MEGA_UNIT
        left = w // 2 - MEGA_DOTS * unit // 2
        top_cells = {(left + d * unit, y0 - (len(MEGA_TOP) + 1 - j) * unit)
                     for j, row in enumerate(MEGA_TOP) for d in row}
        bottom_cells = {(left + d * unit, y0 + BAND_H + (j + 1) * unit)
                        for j, row in enumerate(MEGA_BOTTOM) for d in row}
        clip = out.get_clip()
        out.set_clip(pygame.Rect(x0, 0, width, out.get_height()))
        _shade_cells(out, top_cells, self.tones, True, unit)
        _shade_cells(out, bottom_cells, self.tones, False, unit)
        out.set_clip(clip)
        # The band's own edges: a bright rim, a dark line under it
        out.fill(base, (x0, y0, width, 2))
        out.fill(deep, (x0, y0 + 2, width, 1))
        out.fill(deep, (x0, y0 + BAND_H - 3, width, 1))
        out.fill(base, (x0, y0 + BAND_H - 2, width, 2))

    def _bolt(self, player, color):
        s = player.scale()
        key = ("bolt", color, s)
        picture = player.cache.get(key)
        if picture is None:
            small = pygame.Surface((len(BOLT[0]) + 2, len(BOLT) + 2))
            small.fill(KEY)
            for dx, dy, c in ((1, 2, self.tones[3]), (1, 1, color)):
                for j, row in enumerate(BOLT):
                    for i, ch in enumerate(row):
                        if ch == "#":
                            small.fill(c, (i + dx, j + dy, 1, 1))
            picture = pygame.transform.scale(small, (small.get_width() * 2 * s, small.get_height() * 2 * s))
            picture.set_colorkey(KEY, pygame.RLEACCEL)
            player.remember(key, picture)
        return picture

    def draw(self, player, surface, t):
        super().draw(player, surface, t)
        if t < 0.25:
            return
        s = player.scale()
        w, h = player.size()
        # The bolts change side and colour every 0.24 s (flash safety: each
        # state held at least 0.2 s)
        phase = int(t / 0.24) % 4
        for side, on in ((-1, phase in (0, 1)), (1, phase in (2, 3))):
            bolt = self._bolt(player, (255, 255, 255) if phase % 2 == 0 else self.tones[0])
            if not on:
                continue
            bw = bolt.get_width() // s
            x = 10 if side < 0 else w - 10 - bw
            surface.blit(bolt, (x * s, (h // 2) * s - bolt.get_height() // 2))


SET = {
    "ready": PencBanner("READY!", LAVENDER, letters=DARK, outline=LAVENDER[3], edge="comb"),
    "bad": PencBanner("BAD", LAVENDER, letters=((150, 170, 160), (100, 120, 112), (70, 86, 80)),
                      outline=(24, 26, 40), slump=True, shine=False),
    "good": PencBanner("GOOD", BLUE),
    "great": PencBanner("GREAT!", YELLOW, sparkles=4),
    "excellent": PencBanner("EXCELLENT", RED, edge="comb", sparkles=7),
    "megahit": PencMegahit(),
}
