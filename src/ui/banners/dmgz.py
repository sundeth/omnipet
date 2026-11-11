"""
DMGZ: M.O.G.E.R.A.'s banners (ours: the DMGZ has no READY or result screen
for it; owner, 2026-11-07: "in its device's spirit"), in the motifs of the
Digimon Color Godzilla Edition's own screens (utilities/claude/ui_rework/
references/DMGZ: misc 119 BATTLE, 125/126 WARNING, 127/128 CLEAR, 129
ERROR!), on the device's black LCD:

    READY      WARNING's yellow band between black and yellow hazard stripes
               (scrolling), the word in red, dark red on every other beat as
               the device's two WARNING frames alternate; GO lights it
    BAD        ERROR!'s red on black, its letters slumping, glitching now and
               then
    GOOD       BATTLE's green, red teeth along the band's edges
    GREAT      CLEAR's dark cyan, zigzags along the edges (scrolling)
    EXCELLENT  CLEAR's bright cyan, zigzags, sparkles (M.O.G.E.R.A. destroyed)

The Omnipet banner's structure is kept (minigame_banners.Banner: the band
opens from the middle, its edges flash, the letters drop in one after another
and settle, a ripple and a shine; READY on its sound's beats). Cheap: the
screen and band are made once per size, the scrolling borders are one strip
each blitted at an offset, a letter is a blit.
"""
from ui.components.minigame_banners import (BAND_H, BLOCK, GAP, GLYPHS, KEY, LONG_BLOCK, OUTLINE, WHITE, ease_back,
                                            letter_timing,
                                            glyph_surface, mix, trim)
from ui.fx_settings import flashy

import pygame

BLACK = (0, 0, 0)
LCD = (6, 7, 10)
SCAN = (14, 15, 20)
YELLOW = (255, 215, 0)
RED = (255, 32, 0)
DARK_RED = (107, 20, 8)
ERROR_RED = (255, 44, 16)
TEETH = (198, 36, 16)
GREEN = (0, 231, 57)
CYAN = (0, 190, 231)
TEAL = (0, 125, 148)
#: The border strips' height (1x) and each motif's period (1x)
EDGE = 10
PERIODS = {"hazard": 12, "zigzag": 8, "teeth": 12, "error": 12}
#: With Flashy Effects off a banner is drawn at this moment after its letters
#: have landed: past the shine, between two ripples, BAD sagged
STILL_AFTER = 1.3


def tones(color):
    """The letters' three rows of tones (top, middle, bottom) for *color*
    (or the three given)."""
    if isinstance(color[0], tuple):
        return tuple(color)
    return mix(color, WHITE, 0.5), color, mix(color, BLACK, 0.3)


class GZBanner:
    """A DMGZ-style banner (see the module docstring). *style*: hazard,
    teeth, zigzag or error."""

    def __init__(self, word, style, letters, outline, band=BLACK, edge=None, alt=None,
                 sparkles=0, slump=False, glitch=False, scroll=0):
        self.word = word
        self.style = style
        self.letters = tones(letters)
        self.alt = tones(alt) if alt else None
        self.outline = outline
        self.band = band
        self.edge = edge or letters
        self.sparkles = sparkles
        self.slump = slump
        self.glitch = glitch
        #: Border scroll, 1x pixels a second (0: still)
        self.scroll = scroll

    # ------------------------------------------------------------ pictures
    def _border(self, width):
        """One border strip at 1x (the band's top edge; the bottom one is
        it upside down), *width* + two periods wide: a scrolling border is
        this strip blitted at an offset."""
        period = PERIODS[self.style]
        w = width + 2 * period
        out = pygame.Surface((w, EDGE))
        if self.style == "hazard":                  # WARNING's black and yellow
            out.fill(BLACK)
            for y in range(1, EDGE - 1):
                for x in range(-EDGE, w, period):
                    out.fill(YELLOW, (x + y, y, period // 2, 1))
        elif self.style == "zigzag":                # CLEAR's zigzag
            out.fill(BLACK)
            light = mix(self.edge, WHITE, 0.45)
            for x in range(w):
                y = 2 + abs((x % period) - period // 2)
                out.fill(self.edge, (x, y, 1, 3))
                out.fill(light, (x, y, 1, 1))
        elif self.style == "teeth":                 # BATTLE's red teeth
            out.fill(BLACK)
            light = mix(self.edge, WHITE, 0.35)
            dark = mix(self.edge, BLACK, 0.35)
            for x in range(0, w, period):
                for j in range(5):
                    out.fill(self.edge, (x + 1 + j, 2 + j, 9 - 2 * j, 1))
                out.fill(light, (x + 1, 2, 9, 1))
                out.fill(dark, (x + 5, 6, 1, 1))
        else:                                       # ERROR!: a red dashed frame
            out.fill(BLACK)
            for x in range(0, w, period):
                out.fill(self.edge, (x, 4, period - 4, 3))
                out.fill(mix(self.edge, WHITE, 0.4), (x, 4, period - 4, 1))
        return out

    def _background(self, player, open_width=None):
        s = player.scale()
        w, h = player.size()
        key = ("gz-bg", id(self), open_width, s, w, h)
        picture = player.cache.get(key)
        if picture is None:
            out = pygame.Surface((w, h))
            out.fill(LCD)
            for y in range(0, h, 3):
                out.fill(SCAN, (0, y, w, 1))
            y0 = h // 2 - BAND_H // 2
            width = w if open_width is None else max(2, int(open_width))
            x0 = w // 2 - width // 2
            out.fill(BLACK, (x0, y0 - 2, width, BAND_H + 4))
            out.fill(self.band, (x0, y0 + EDGE + 1, width, BAND_H - 2 * EDGE - 2))
            if not self.scroll:
                border = self._border(width)
                out.blit(border, (x0, y0), (0, 0, width, EDGE))
                out.blit(pygame.transform.flip(border, False, True), (x0, y0 + BAND_H - EDGE), (0, 0, width, EDGE))
            picture = pygame.transform.scale(out, (w * s, h * s)) if s > 1 else out
            player.remember(key, picture)
        return picture

    def _strips(self, player):
        """The scrolling borders at screen scale (top, bottom)."""
        s = player.scale()
        w, _h = player.size()
        key = ("gz-strip", id(self), s, w)
        strips = player.cache.get(key)
        if strips is None:
            border = self._border(w)
            top = pygame.transform.scale(border, (border.get_width() * s, EDGE * s)) if s > 1 else border
            bottom = pygame.transform.flip(top, False, True)
            strips = (top, bottom)
            player.remember(key, strips)
        return strips

    def _letters(self, player, kind="plain"):
        """[(surface, x, y)] at rest: *kind* plain, alt (READY's other
        WARNING frame), lit (the shine, GO) or dim (BAD's slump)."""
        s = player.scale()
        w, h = player.size()
        key = ("gz-letters", id(self), kind, s, w, h)
        letters = player.cache.get(key)
        if letters is None:
            colors = self.letters
            if kind == "alt" and self.alt:
                colors = self.alt
            elif kind == "lit":
                colors = tuple(mix(c, WHITE, 0.7) for c in colors)
            elif kind == "dim":
                colors = tuple(mix(c, BLACK, 0.45) for c in colors)
            block = BLOCK if len(self.word) <= 6 else LONG_BLOCK
            glyphs = [trim(GLYPHS[ch]) for ch in self.word if ch in GLYPHS]
            widths = [len(g[0]) * block for g in glyphs]
            total = sum(widths) + GAP * (len(glyphs) - 1)
            x = (w - total) // 2
            y = (h - 7 * block) // 2
            letters = []
            for glyph, width in zip(glyphs, widths):
                pic = glyph_surface(glyph, colors, self.outline, block)
                if s > 1:
                    pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
                pic.set_colorkey(KEY, pygame.RLEACCEL)
                letters.append((pic, (x - OUTLINE) * s, (y - OUTLINE) * s))
                x += width + GAP
            player.remember(key, letters)
        return letters

    # ------------------------------------------------------------ drawing
    def draw(self, player, surface, t):
        s = player.scale()
        w, h = player.size()
        beats = player.beats
        # Flashy Effects off (the player hands every banner the same still
        # moment): this banner's own settled moment instead -- every letter
        # down, no shine on them, none lifted by the ripple, no sparkles
        still = not flashy()
        if still:
            start0, stagger, drop_time = letter_timing(())
            t = start0 + stagger * len(self._letters(player)) + drop_time + STILL_AFTER
        # The band opens from a third of the screen (held before READY's
        # sound starts, it shows as a band, not a sliver)
        opening = min(1.0, max(0.0, t) / 0.18)
        width = None if opening >= 1 else max(2, int(w * (0.35 + 0.65 * (1 - (1 - opening) ** 2))))
        surface.blit(self._background(player, width), (0, 0))
        y0 = (h // 2 - BAND_H // 2) * s
        passed = sum(1 for b in beats if t >= b)
        go = bool(beats) and 0 <= t - beats[-1] < 0.22
        # The scrolling borders (a jump on each beat)
        if self.scroll and width is None:
            top, bottom = self._strips(player)
            period = PERIODS[self.style]
            shift = int(t * self.scroll) + passed * (period // 2)
            area = pygame.Rect((shift % period) * s, 0, w * s, EDGE * s)
            surface.blit(top, (0, y0), area)
            area = pygame.Rect(((-shift) % period) * s, 0, w * s, EDGE * s)
            surface.blit(bottom, (0, y0 + (BAND_H - EDGE) * s), area)
        # A beat (or the band opening) flashes the edges; GO more
        flash = 0.18 <= t < 0.28 or any(0 <= t - b < 0.1 for b in beats[1:])
        if flash or go:
            thick = 3 if go else 1
            surface.fill(WHITE, (0, y0 - 2 * s, w * s, thick * s))
            surface.fill(WHITE, (0, y0 + (BAND_H + 2 - thick) * s, w * s, thick * s))
        letters = self._letters(player)
        alt = self._letters(player, "alt") if self.alt else None
        dim = self._letters(player, "dim") if self.slump else None
        lit = self._letters(player, "lit")
        start0, stagger, drop_time = letter_timing(beats)
        n = len(letters)
        landed_all = start0 + stagger * n + drop_time
        shine_x = None
        if not self.slump and t > landed_all:
            phase = (t - landed_all) % 1.4
            if phase < 0.35:
                first, last = letters[0], letters[-1]
                span = last[1] + last[0].get_width() - first[1]
                shine_x = first[1] - 10 * s + int((span + 20 * s) * phase / 0.35)
        use_alt = alt is not None and passed >= 2 and passed % 2 == 1 and not go
        jolt = any(0 <= t - b < 0.08 for b in beats[2:])
        glitch = self.glitch and t > landed_all and (t * 10) % 7 < 0.6 and not still
        for i, (pic, x, y) in enumerate(letters):
            start = start0 + stagger * i
            if t < start:
                continue
            drop = 1 - ease_back((t - start) / drop_time)
            dy = int(-36 * s * drop)
            dx = 0
            if not self.slump and t > landed_all and ((t - landed_all) * 8 - i) % 12 < 1:
                dy -= s                                 # the ripple
            if jolt:
                dy -= 2 * s
            if use_alt:
                pic = alt[i][0]
            if self.slump:
                sag = t - (landed_all + 0.15 + 0.12 * i)
                if sag > 0:
                    pic = dim[i][0]
                    dy += int(min(1.0, sag / 0.15) * 4 * s)
            if glitch:
                dx = (2 if i % 2 else -2) * s
            surface.blit(lit[i][0] if go else pic, (x + dx, y + dy))
            if shine_x is not None and not go:
                band = pygame.Rect(shine_x, 0, 6 * s, pic.get_height())
                area = band.move(-x, 0).clip(pygame.Rect(0, 0, pic.get_width(), pic.get_height()))
                if area.w > 0:
                    surface.blit(lit[i][0], (x + area.x + dx, y + dy), area)
        if self.sparkles and t > 0.2 and not still:
            player.sparkles(surface, self.sparkles, t, mix(self.edge, WHITE, 0.5))
        if beats and t >= beats[-1]:
            player.burst(surface, t - beats[-1], YELLOW)


SET = {
    "ready": GZBanner("READY!", "hazard", ((255, 104, 64), RED, (200, 18, 0)), (40, 4, 0), band=YELLOW,
                      alt=((150, 40, 20), DARK_RED, (80, 14, 4)), scroll=12),
    "bad": GZBanner("BAD", "error", ERROR_RED, (40, 4, 0), edge=ERROR_RED, slump=True, glitch=True),
    "good": GZBanner("GOOD", "teeth", GREEN, (0, 40, 10), edge=TEETH),
    "great": GZBanner("GREAT!", "zigzag", (0, 168, 200), (0, 20, 28), edge=TEAL, sparkles=4, scroll=10),
    "excellent": GZBanner("EXCELLENT", "zigzag", CYAN, (0, 28, 44), edge=CYAN, sparkles=7, scroll=16),
}
