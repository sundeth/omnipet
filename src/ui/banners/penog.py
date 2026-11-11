"""
PENOG: Count Match Classic's banners (the original Pendulum; PEN20 and
PENPROG play the same minigame), from the device's own screens (minigames.md;
Database PENOG misc/ready, misc/count, misc/megahit, its 32 x 16 dots, in
ui.minigames.count_match_classic): its LCD dots, coloured as the minigame's
screen is -- navy dots on a cream LCD over the sky of its backgrounds, the
sun and clouds -- a dot DOT pixels at 1x, the device's 32 centred and its
edges carried on across a wide screen. No dot grid shows and the edges' dots
join into solid shapes (owner, 2026-11-11: "no checkered patterns
anywhere"; the minigame's own LCD keeps its grid).

READY! is the device's: its dashed rails above and below and its own
letters, keeping time with its sound (the Banner's beats: the word drops in
from the first beep, its chevrons light one more on each beep from the
first, all of them, in the sun's orange, from GO). MEGAHIT! is the device's
too (its slanted bars above and below, its own narrow letters), at sunset; it
is also EXCELLENT, the top result. BAD, GOOD and GREAT! are ours (the device
has no such screens): COUNT!'s edges in the banners' letters, BAD overcast
(greyed, sagging), GOOD sky blue, GREAT! orange.

With Gameplay > Flashy Effects off (2026-11-11) a banner stands at its own
settled moment (every letter down, none lit or lifted, no sparkles), and the
device's two screens, READY! and MEGAHIT!, are the device's alone: its rails
or bars and its word, no chevrons.
"""
import pygame

from ui.components.minigame_banners import (BLOCK, OUTLINE, Banner, KEY, WHITE, beat_steps, glyph_surface,
                                            letter_timing, mix)
from ui.fx_settings import flashy
from ui.minigames.count_match_classic import (CREAM, DEVICE_W, DOT, LETTER_OUTLINE, LETTERS, NAVY, NAVY_LIGHT,
                                              PENOG_COUNT, PENOG_MEGAHIT, PENOG_READY, SKY, SUN, device_letters,
                                              dot_at, paint_ink, paint_lcd, paint_sky)

#: The device's edges by kind: (its top rows, its bottom rows, and how often
#: each repeats past the device's 32 dots)
EDGES = {
    "dash": (PENOG_READY[0:2], PENOG_READY[13:16], 1, 2),            # READY!'s rails
    "count": (PENOG_COUNT[0:3], PENOG_COUNT[13:16], 17, 32),         # COUNT!'s trapezoids
    "slant": (PENOG_MEGAHIT[0:3], PENOG_MEGAHIT[12:16], 6, 6),       # MEGAHIT!'s bars
}
#: The device's own words (7 rows): drawn in its own letters
DEVICE_WORDS = {"READY!": PENOG_READY[4:11], "MEGAHIT!": PENOG_MEGAHIT[4:11]}
#: The LCD's middle, between the edges (rows of DOT; about the Banner's band)
MID_ROWS = 11
#: An overcast LCD (BAD) and a sunset one (MEGAHIT!): (highlight, base, shadow, deep)
OVERCAST = ((236, 238, 244), (204, 208, 220), (164, 170, 188), (120, 126, 146))
SUNSET = ((255, 238, 170), (255, 176, 70), (236, 108, 40), (150, 40, 20))
#: With Flashy Effects off a banner is drawn at this moment after its letters
#: have landed: past the shine, between two ripples, BAD sagged
STILL_AFTER = 1.3


class PenogBanner(Banner):
    """A word on the original Pendulum's LCD: cream (or *tones*), the
    device's *edge* above and below in its ink -- 'dash' (READY!'s rails),
    'count' (COUNT!'s trapezoids) or 'slant' (MEGAHIT!'s bars) -- over the
    sky; READY! and MEGAHIT! in the device's own letters."""

    def __init__(self, word, letters=LETTERS, outline=LETTER_OUTLINE, edge="count", tones=CREAM,
                 ink=NAVY, **kw):
        kw.setdefault("background", SKY)
        kw.setdefault("stripes", None)
        kw.setdefault("rivets", False)
        super().__init__(word, NAVY_LIGHT, letters, outline, **kw)
        self.edge = edge
        self.tones = tones
        self.ink = ink

    def _band(self, out, w, h, open_width=None):
        """The sky, then the LCD across the screen (opening from the middle):
        its light and rims, the edge's ink in solid shapes."""
        paint_sky(out, w, h)
        top_rows, bottom_rows, top_period, bottom_period = EDGES[self.edge]
        width = w if open_width is None else max(2, int(open_width))
        x0 = w // 2 - width // 2
        rows_total = len(top_rows) + MID_ROWS + len(bottom_rows)
        lcd_top = h // 2 - MID_ROWS * DOT // 2 - len(top_rows) * DOT
        lcd_h = rows_total * DOT
        device_x = w // 2 - DEVICE_W * DOT // 2
        clip = out.get_clip()
        out.set_clip(pygame.Rect(x0, 0, width, out.get_height()))
        # No dot grid, and the edges' dots joined into solid shapes (owner,
        # 2026-11-11: "no checkered patterns anywhere")
        paint_lcd(out, 0, lcd_top, w, lcd_h, device_x, rows_total=rows_total, tones=self.tones, grid=None)
        out.fill(self.ink, (0, lcd_top - 1, w, 1))
        out.fill(self.ink, (0, lcd_top + lcd_h, w, 1))
        first, last = -(device_x // DOT) - 1, (w - device_x) // DOT + 1
        cells = set()
        for rows, period, row0 in ((top_rows, top_period, 0),
                                   (bottom_rows, bottom_period, len(top_rows) + MID_ROWS)):
            for j, row in enumerate(rows):
                for c in range(first, last):
                    if dot_at(row, c, period) == "#":
                        cells.add((c, row0 + j))
        paint_ink(out, cells, device_x, lcd_top, ink=self.ink, top=self.ink, join=self.ink)
        out.set_clip(clip)

    def _letters(self, player, kind="plain"):
        """READY! and MEGAHIT! in the device's own letters (its columns, a
        dot BLOCK pixels, in the banners' style: tones, outline, shadow); the
        other words the banners' letters."""
        rows = DEVICE_WORDS.get(self.word)
        if rows is None:
            return super()._letters(player, kind)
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
            glyphs = device_letters(rows)
            first = glyphs[0][0]
            end = glyphs[-1][0] + len(glyphs[-1][1][0])
            left = (w - (end - first) * BLOCK) // 2
            y = (h - 7 * BLOCK) // 2
            letters = []
            for col, glyph in glyphs:
                pic = glyph_surface(glyph, colors, self.outline, BLOCK)
                if s > 1:
                    pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
                pic.set_colorkey(KEY, pygame.RLEACCEL)
                x = left + (col - first) * BLOCK
                letters.append((pic, (x - OUTLINE) * s, (y - OUTLINE) * s))
            player.remember(key, letters)
        return letters

    def draw(self, player, surface, t):
        """Flashy Effects off (the player hands every banner the same still
        moment): this banner's own settled moment instead -- every letter
        down, no shine on them, none lifted by the ripple, no sparkles."""
        if flashy():
            super().draw(player, surface, t)
            return
        rows = DEVICE_WORDS.get(self.word)
        count = len(device_letters(rows)) if rows else sum(1 for ch in self.word if ch in self.glyphs)
        start, stagger, drop = letter_timing(())
        sparkles, self.sparkles = self.sparkles, 0
        try:
            super().draw(player, surface, start + stagger * count + drop + STILL_AFTER)
        finally:
            self.sparkles = sparkles

    def _chevrons(self, player, surface, t, w, h, s):
        """The Banner's chevrons, navy on the cream (lit) and faint (unlit).
        READY: lit from the outside in, one more on each beep from the first,
        all of them from GO, then in the sun's orange (owner 2026-11-08: a
        step a beep). Otherwise a light runs inward, 0.2 s a chevron. None on
        the device's own screens with Flashy Effects off."""
        if self.word in DEVICE_WORDS and not flashy():
            return
        beats = player.beats
        bright, faint = self.ink, mix(self.tones[2], self.ink, 0.25)
        if beats:
            lit = set(range(beat_steps(beats, t)))
            if t >= beats[-1]:
                bright = SUN[2]
        else:
            if t < 0.18:
                return
            lit = {int(t * 5) % 3}
        cy = h // 2
        for k in range(3):
            c = bright if k in lit else faint
            for side in (-1, 1):
                x0 = (6 + k * 7) if side < 0 else (w - 8 - k * 7)
                for j in range(-4, 5):
                    dx = (4 - abs(j)) * (1 if side < 0 else -1)
                    surface.fill(c, ((x0 + dx) * s, (cy + j) * s, 2 * s, s))


_MEGAHIT = PenogBanner("MEGAHIT!", ((255, 255, 255), (255, 248, 226), (255, 218, 160)), (120, 24, 10),
                       edge="slant", tones=SUNSET, ink=(150, 30, 16), sparkles=7)

SET = {
    "ready": PenogBanner("READY!", edge="dash"),
    "bad": PenogBanner("BAD", ((178, 186, 206), (130, 140, 166), (98, 106, 134)), (40, 46, 70),
                       tones=OVERCAST, ink=(70, 78, 104), slump=True, shine=False),
    "good": PenogBanner("GOOD", ((176, 226, 255), (76, 156, 236), (34, 92, 186))),
    "great": PenogBanner("GREAT!", ((255, 240, 180), (255, 172, 64), (232, 102, 32)), (96, 30, 8),
                         sparkles=4),
    "excellent": _MEGAHIT,
    "megahit": _MEGAHIT,
}
#: The sun's colours, for anything drawn over the set
SUN_COLORS = SUN
