"""
PENZ: Count Match Z's banners (the Pendulum Z), from the device's own
training screens (minigames.md; Database PENZ misc/bad, misc/good,
misc/great, misc/excellent, their 32 x 16 dots kept in
ui.minigames.count_match_z): the word in light on the device's black box,
cut out of its LCD paper. The device's screens are dot art, so they are
coloured by us: READY! in the minigame's own palette (ui.minigames.
count_match_z: the night violet, the cream paper), the results in the
colours they share with Excite (below). The top result is EXCELLENT, as on
the device (the training asks for its Megahit, which is the same banner).

The words are the device's own letters (owner, 2026-11-10: "change texts to
fit the device fonts"): its dots, a dot WORD_DOT pixels (EXCELLENT's RAIL_DOT),
in the banners' tones, outline, shadow and motion.

EXCELLENT is the device's whole screen (owner, 2026-11-10: "the excellent to
fit its motif graphics"): its 32 dots RAIL_DOT pixels each, centred -- the
word across the box from edge to edge, and above and below the box its two
rails in their true shape, joined to it: a plate over the middle, a brace
stepping down to the box at each side, and the line the braces start from
carried on to the screen's edges. The rails take the chevrons' place (the
word leaves them no room): the light that runs inward along a banner's
chevrons runs along the rails' three parts, 0.2 s each.

With Gameplay > Flashy Effects off a banner is the device's still screen:
the box, the rails and the word at rest, nothing lit, stepping or twinkling.

The results are shared with Excite (the Digital Monster X shows the same BAD,
GOOD!, GREAT! and EXCELLENT sprites; owner, 2026-11-11): ``RESULTS``, these
banners in the Xai bar's zone colours (BAD grey, GOOD! blue, GREAT! yellow,
EXCELLENT red) -- the device's black box between two strips of its LCD in
the zone's colour, rims and letters in it. They replaced the device's
screens drawn whole as a grid of dots (owner, 2026-11-11: "we were using
checkered patterns on the result screen ... we should be using the
excellent/great/good/bad text and motifs, no checkered patterns anywhere"):
no dot grid on any part, the strips plain.
"""
import pygame

from ui.components.minigame_banners import BAND_H, KEY, OUTLINE, WHITE, Banner, mix
from ui.fx_settings import flashy
from ui.minigames.count_match_z import PENZ_EXCELLENT, device_glyph, device_word

#: The minigame's palette (ui.minigames.count_match_z)
NIGHT = ((14, 10, 34), (38, 18, 62))
NIGHT_STRIPES = (46, 28, 76)
PANEL = ((92, 62, 150), (44, 24, 82), (28, 14, 56), (12, 6, 28))
PAPER = ((255, 252, 238), (240, 228, 194), (206, 186, 150), (150, 122, 92))
INK = (36, 12, 44)

#: The paper strips above and below the box (1x)
STRIP = 10
#: A device dot of the words (1x): READY!, BAD, GOOD! and GREAT! (eight rows:
#: 48 pixels in the 64 of the box); EXCELLENT's, and its rails' (the device's
#: 32 dots 224 pixels across)
WORD_DOT = 6
RAIL_DOT = 7
#: How far BAD's letters sag (1x; the Banner's slump): they land this much
#: above the box's middle and sag onto it, clear of the box's lower rim
SAG = 4
#: EXCELLENT's rail above its box, the device's dots ('#' the black; the one
#: below is the same upside down), and which part each dot belongs to, from
#: the screen's edges inward: 0 the line, 1 the brace, 2 the plate
RAILS = PENZ_EXCELLENT[0:3]
RAIL_PARTS = ("000.....2222222222222222.....000",
              ".111111..22222222222222..111111.",
              "......11................11......")
DEVICE_DOTS = len(RAILS[0])


def rail_cells(w):
    """The rail's dots across a screen *w* wide at 1x: {(column, row): part},
    column 0 the device's first (the screen's middle is its sixteenth); the
    device's edge dots are carried on to the screen's edges."""
    left = w // 2 - DEVICE_DOTS * RAIL_DOT // 2
    first, last = -(left // RAIL_DOT) - 1, (w - left) // RAIL_DOT + 1
    cells = {}
    for j, row in enumerate(RAILS):
        for c in range(first, last + 1):
            k = min(max(c, 0), DEVICE_DOTS - 1)
            if row[k] == "#":
                cells[(c, j)] = int(RAIL_PARTS[j][k])
    return cells


def paint_rail(out, cells, left, top, tones, light, flip=False, only=None):
    """The rail's dots at 1x, dot (c, r) at (left + c * RAIL_DOT, top + r *
    RAIL_DOT): the device's black as the box's violet (*tones*: lit, base,
    shade), outlined, a line of *light* along its top; *flip*: the rail
    below the box (upside down, lit from the top all the same); *only*: one
    part's dots."""
    d = RAIL_DOT
    rows = len(RAILS)
    lit, base, shade = tones
    shape = {(c, rows - 1 - r if flip else r) for (c, r) in cells}
    # The box is one more row of dots: under the rail above, over the one below
    box = -1 if flip else rows
    for (c, r), part in cells.items():
        if only is not None and part != only:
            continue
        r = rows - 1 - r if flip else r
        x, y = left + c * d, top + r * d
        out.fill(base, (x, y, d, d))
        above = (c, r - 1) in shape or r - 1 == box
        below = (c, r + 1) in shape or r + 1 == box
        if not below:
            out.fill(shade, (x, y + d - 2, d, 1))
            out.fill(INK, (x, y + d - 1, d, 1))
        if not above:
            out.fill(INK, (x, y, d, 1))
            out.fill(light, (x, y + 1, d, 1))
            out.fill(lit, (x, y + 2, d, 1))
        if (c - 1, r) not in shape:
            out.fill(INK, (x, y, 1, d))
        if (c + 1, r) not in shape:
            out.fill(INK, (x + d - 1, y, 1, d))


class PenzBanner(Banner):
    """A word on the Pendulum Z's black box, in the device's own letters:
    the box's rims in the result's colour, cut out of strips of the LCD's
    paper; *brackets*: EXCELLENT, the device's screen with its rails.
    *panel* the box's tones and *paper* the strips' (highlight, base,
    shade, deep): the minigame's violet and cream unless given."""

    def __init__(self, word, rim, letters, outline=INK, brackets=False, panel=PANEL, paper=PAPER, **kw):
        kw.setdefault("background", NIGHT)
        kw.setdefault("stripes", NIGHT_STRIPES)
        kw.setdefault("rivets", False)
        super().__init__(word, rim, letters, outline, **kw)
        self.rim = rim
        self.brackets = brackets
        self.panel = panel
        self.paper = paper
        #: A dot of the word; the paper strips' height (the rails' three rows)
        self.dot = RAIL_DOT if brackets else WORD_DOT
        self.strip = len(RAILS) * RAIL_DOT if brackets else STRIP

    # -- pictures
    def _band(self, out, w, h, open_width=None):
        y0 = h // 2 - BAND_H // 2
        width = w if open_width is None else max(2, int(open_width))
        x0 = w // 2 - width // 2
        hi, base, lo, deep = self.panel
        paper = self.paper
        strip = self.strip
        # The paper strips, plain (no dot grid: owner, 2026-11-11)
        for top in (y0 - strip, y0 + BAND_H):
            for y in range(strip):
                out.fill(mix(paper[1], paper[0] if top < y0 else paper[2], 0.4 * (1 - y / strip)),
                         (x0, top + y, width, 1))
            out.fill(INK, (x0, top if top < y0 else top + strip - 1, width, 1))
        # The box: lit from the top, its rims in the result's colour
        half = BAND_H // 2
        for y in range(BAND_H):
            tone = mix(base, hi, 0.3 * (1 - y / half)) if y < half else mix(base, lo, 0.5 * (y - half) / half)
            out.fill(tone, (x0, y0 + y, width, 1))
        out.fill(INK, (x0, y0, width, 1))
        out.fill(self.rim, (x0, y0 + 1, width, 2))
        out.fill(mix(self.rim, (0, 0, 0), 0.5), (x0, y0 + 3, width, 1))
        out.fill(mix(self.rim, (0, 0, 0), 0.5), (x0, y0 + BAND_H - 4, width, 1))
        out.fill(self.rim, (x0, y0 + BAND_H - 3, width, 2))
        out.fill(INK, (x0, y0 + BAND_H - 1, width, 1))
        if self.brackets:
            clip = out.get_clip()
            out.set_clip(pygame.Rect(x0, 0, width, out.get_height()))
            self._rails(out, w, y0)
            out.set_clip(clip)

    def _rail_tones(self, lit=False):
        """(the rail's tones, the line of light along its top): the box's
        violet with the result's colour on top; *lit*, the result's colour."""
        if lit:
            return (mix(self.rim, WHITE, 0.55), self.rim, mix(self.rim, INK, 0.3)), WHITE
        panel = self.panel
        return (mix(panel[1], panel[0], 0.6), panel[1], panel[2]), self.rim

    def _rails(self, out, w, y0, lit=False, only=None, flip=None, top=None):
        """EXCELLENT's rails at 1x, on the paper strips and joined to the
        box: the one above it and the one below (or only *flip*'s, its top
        row at *top*)."""
        cells = rail_cells(w)
        left = w // 2 - DEVICE_DOTS * RAIL_DOT // 2
        tones, light = self._rail_tones(lit)
        for below in ((False, True) if flip is None else (flip,)):
            y = top if top is not None else (y0 + BAND_H if below else y0 - self.strip)
            paint_rail(out, cells, left, y, tones, light, flip=below, only=only)

    def _lit_rails(self, player, part):
        """The rails' *part* lit, at the screen's scale: (the strip above the
        box, the one below), keyed, each as wide as the screen."""
        s = player.scale()
        w, h = player.size()
        key = ("rails", id(self), part, s, w, h)
        pictures = player.cache.get(key)
        if pictures is None:
            pictures = []
            for below in (False, True):
                out = pygame.Surface((w, self.strip))
                out.fill(KEY)
                self._rails(out, w, 0, lit=True, only=part, flip=below, top=0)
                if s > 1:
                    out = pygame.transform.scale(out, (w * s, self.strip * s))
                out.set_colorkey(KEY, pygame.RLEACCEL)
                pictures.append(out)
            player.remember(key, pictures)
        return pictures

    def _letters(self, player, kind="plain"):
        """The word in the device's own letters (its columns, a dot
        ``self.dot`` pixels, in the banners' style: tones, outline, shadow),
        centred."""
        s = player.scale()
        w, h = player.size()
        key = ("letters", id(self), kind, s, w, h)
        letters = player.cache.get(key)
        if letters is None:
            colors = self.letters
            if kind == "lit":
                colors = tuple(mix(c, WHITE, 0.75) for c in colors)
            elif kind == "dim":
                colors = tuple(mix(c, self.band, 0.45) for c in colors)
            dot = self.dot
            glyphs, width, rows = device_word(self.word)
            left = (w - width * dot) // 2
            y = (h - rows * dot) // 2 - (SAG if self.slump else 0)
            letters = []
            for col, glyph in glyphs:
                pic = device_glyph(glyph, colors, self.outline, dot)
                if s > 1:
                    pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
                pic.set_colorkey(KEY, pygame.RLEACCEL)
                letters.append((pic, (left + col * dot - OUTLINE) * s, (y - OUTLINE) * s))
            player.remember(key, letters)
        return letters

    # -- drawing
    def draw(self, player, surface, t):
        if flashy():
            super().draw(player, surface, t)
            return
        # Flashy Effects off: the device's still screen -- the box (and
        # EXCELLENT's rails) and the word at rest in its middle (BAD as it
        # ends, sagged and dim); no chevrons, light, ripple or stars
        surface.blit(self._background(player), (0, 0))
        sag = SAG * player.scale() if self.slump else 0
        for pic, x, y in self._letters(player, "dim" if self.slump else "plain"):
            surface.blit(pic, (x, y + sag))

    def _chevrons(self, player, surface, t, w, h, s):
        """EXCELLENT has its rails where the others have chevrons: the same
        light runs inward along them (the line, the brace, the plate), each
        lit 0.2 s (flash safety: nothing alternates faster)."""
        if not self.brackets:
            super()._chevrons(player, surface, t, w, h, s)
            return
        if t < 0.18:
            return
        above, below = self._lit_rails(player, int(t * 5) % 3)
        y0 = h // 2 - BAND_H // 2
        surface.blit(above, (0, (y0 - self.strip) * s))
        surface.blit(below, (0, (y0 + BAND_H) * s))


# ------------------------------------------------------------ the shared results
#: The results Excite and Count Match Z share (owner, 2026-11-11: they "could
#: share the result screen as they do in the real devices"): the device's
#: black box, its LCD's strips in the Xai bar's zone colours. A zone: (the
#: rims, the letters' top, middle and bottom rows, the strips' highlight,
#: base, shade and deep)
BOX = ((40, 42, 62), (20, 22, 36), (12, 13, 24), (5, 6, 12))
ZONES = {
    "bad": ((120, 122, 140), ((236, 236, 244), (176, 178, 194), (130, 132, 150)),
            ((150, 152, 170), (124, 126, 144), (100, 102, 120), (70, 72, 90))),
    "good": ((34, 84, 246), ((232, 240, 255), (130, 168, 255), (60, 110, 250)),
             ((80, 122, 238), (40, 82, 214), (26, 56, 160), (16, 34, 112))),
    "great": ((250, 200, 20), ((255, 255, 236), (255, 236, 120), (250, 200, 20)),
              ((236, 182, 40), (200, 146, 14), (150, 104, 6), (112, 72, 4))),
    "excellent": ((232, 32, 48), ((255, 238, 238), (255, 140, 144), (236, 52, 64)),
                  ((206, 54, 70), (168, 26, 42), (122, 14, 34), (86, 8, 26))),
}
#: The screen behind them: dark, neither minigame's own (they share it)
SHARED_BACKGROUND = ((6, 8, 18), (18, 18, 34))
SHARED_STRIPES = (26, 26, 46)


def _result(word, zone, **kw):
    rim, letters, paper = ZONES[zone]
    return PenzBanner(word, rim, letters, panel=BOX, paper=paper, background=SHARED_BACKGROUND,
                      stripes=SHARED_STRIPES, **kw)


_EXCELLENT = _result("EXCELLENT", "excellent", brackets=True, sparkles=7)

#: Excite's and Count Match Z's results (ui.banners.dmx uses these too). The
#: top result is EXCELLENT on both devices: a Megahit asked for is EXCELLENT
RESULTS = {
    "bad": _result("BAD", "bad", slump=True, shine=False),
    "good": _result("GOOD!", "good"),
    "great": _result("GREAT!", "great", sparkles=4),
    "excellent": _EXCELLENT,
    "megahit": _EXCELLENT,
}

SET = {
    "ready": PenzBanner("READY!", (240, 228, 194), ((255, 255, 246), (255, 236, 176), (244, 186, 96))),
    **RESULTS,
}
