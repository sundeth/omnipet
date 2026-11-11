"""
DMM: the Digimon Mini's banners, for Count Bar (ours, in the motifs of the
Mini's own screens; owner, 2026-11-07).

The Mini's LCD sits over a printed picture (Ver.1: sky, sand hills, a lake,
grass, pines), so every banner stands on that picture, ours, drawn as Count
Bar's screen draws it (`ui.minigames.count_bar.paint_backdrop`). Its screens
give the motifs:

- READY is a black box with the word cut out of it (reverse video): a dark
  plate with the word in the LCD's pale glass, and under it the Mini's life
  bar (its row of dashes) lighting a dash a beep, all four on GO. Since
  2026-11-11 (owner: "use the motif of the DMM module") the plate and the
  word are the device's READY dot for dot (ui.minigames.count_bar.DMM_READY:
  a box eight dots tall across the screen, the band at 8 pixels a dot; R, E,
  A, D, Y in its own letters, no '!'), the box carried on across a wide
  screen. With Gameplay > Flashy Effects off it is the device's screen and
  nothing else: the box and the word, still.
- WIN! is the word between two dashed rules: the results are a ribbon in the
  bars' colours (GOOD the first bar's yellow, GREAT orange, EXCELLENT the last
  bar's red; MEGAHIT crimson with gold letters) between rules of ink dashes
  that run like a marquee, the top one left and the bottom one right.
- LOSE.. is the reverse box again: BAD is a slate plate, its letters greyed
  and sagging, under a dusk sky.

The rest is the shared Banner (the band opening, the chevrons, the letters
dropping in on the beats, the shine, the sparkles, GO's burst).
"""
import pygame

from ui.components.minigame_banners import BAND_H, KEY, OUTLINE, WHITE, Banner, glyph_surface, mix
from ui.fx_settings import flashy
from ui.minigames.count_bar import DMM_READY

INK = (22, 26, 46)
#: The device's READY: a dot's size here (its box's eight rows are the band)
READY_DOT = BAND_H // 8
#: With Flashy Effects off a banner is drawn at this moment after its letters
#: have landed: past the shine, between two ripples, BAD sagged
STILL_AFTER = 1.3
GLASS = ((255, 255, 255), (226, 240, 214), (178, 208, 178))
#: BAD's sky: the picture at dusk (a multiply)
DUSK = (150, 146, 190)
#: How far the picture is lifted behind the band (1x)
LIFT = 36
#: The rules' dashes: a period (the marquee's step), a dash, its height
PERIOD, DASH, RULE_DASH_H = 8, 6, 5
#: The life bar's dashes under READY
DASHES, DASH_W, DASH_H, DASH_GAP = 4, 14, 5, 6


class MiniBanner(Banner):
    """A Banner on the Mini's picture: *style* "plate" (READY, BAD: the
    reverse box, READY with the life bar) or "ribbon" (the results: dashed
    rules above and below, running)."""

    def __init__(self, word, band, letters, outline, style="ribbon", rule=INK, dusk=False, device=None,
                 **options):
        options.setdefault("rivets", False)
        options.setdefault("stripes", None)
        super().__init__(word, band, letters, outline, **options)
        self.style = style
        self.rule = rule
        self.dusk = dusk
        #: The device's own screen for this word (READY: its reverse box,
        #: rows of dots, the word the dots left out): its letters are drawn
        #: from it, dot for dot
        self.device = device

    # -- the device's letters
    def _device_glyphs(self):
        """The word the device's box leaves out, split at its blank columns:
        [(first column, the letter's rows)] (the box's first and last rows
        are its edges)."""
        rows = tuple("".join("#" if c == "." else "." for c in row) for row in self.device[1:-1])
        n = len(rows[0])
        ink = [any(row[c] == "#" for row in rows) for c in range(n)]
        out, c = [], 0
        while c < n:
            if not ink[c]:
                c += 1
                continue
            start = c
            while c < n and ink[c]:
                c += 1
            out.append((start, tuple(row[start:c] for row in rows)))
        return out

    def _letters(self, player, kind="plain"):
        """The device's own letters where the banner has its screen (a dot
        READY_DOT pixels: the band is its box), in the banners' style (tones,
        outline, shadow); the other words the banners' letters."""
        if self.device is None:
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
            left = w // 2 - len(self.device[0]) * READY_DOT // 2
            y = h // 2 - BAND_H // 2 + READY_DOT
            letters = []
            for col, glyph in self._device_glyphs():
                pic = glyph_surface(glyph, colors, self.outline, READY_DOT)
                if s > 1:
                    pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
                pic.set_colorkey(KEY, pygame.RLEACCEL)
                letters.append((pic, (left + col * READY_DOT - OUTLINE) * s, (y - OUTLINE) * s))
            player.remember(key, letters)
        return letters

    def draw(self, player, surface, t):
        """Flashy Effects off (the player hands every banner the same still
        moment): this banner's own settled moment instead -- every letter
        down, no shine on them, none lifted by the ripple, no sparkles."""
        if flashy():
            super().draw(player, surface, t)
            return
        from ui.components.minigame_banners import letter_timing
        start, stagger, drop = letter_timing(())
        count = len(self._device_glyphs()) if self.device else sum(1 for ch in self.word if ch in self.glyphs)
        sparkles, self.sparkles = self.sparkles, 0
        try:
            super().draw(player, surface, start + stagger * count + drop + STILL_AFTER)
        finally:
            self.sparkles = sparkles

    # -- pictures
    def _picture(self, player, w, h):
        """The Mini's picture at 1x for a w x h screen (once)."""
        key = ("dmm-picture", self.dusk, w, h)
        picture = player.cache.get(key)
        if picture is None:
            from ui.minigames.count_bar import paint_backdrop
            picture = pygame.Surface((w + 1, h + 1))
            # Lifted, so the hills and the lake show above the band
            paint_backdrop(picture, w // 2 - 120, h // 2 - 120 - LIFT)
            if self.dusk:
                picture.fill(DUSK, special_flags=pygame.BLEND_RGB_MULT)
            player.remember(key, picture)
        return picture

    def _background(self, player, open_width=None):
        s = player.scale()
        w, h = player.size()
        key = ("dmm-bg", id(self), open_width, s, w, h)
        picture = player.cache.get(key)
        if picture is None:
            out = self._picture(player, w, h).copy()
            y0 = h // 2 - BAND_H // 2
            # The plate's shadow on the picture, as the LCD's ink casts one
            width = w + 1 if open_width is None else max(2, int(open_width))
            x0 = (w + 1) // 2 - width // 2
            out.fill((150, 156, 184), (x0 + 3, y0 + 3, width, BAND_H), special_flags=pygame.BLEND_RGB_MULT)
            self._band(out, w + 1, h, open_width)
            picture = pygame.transform.scale(out, (out.get_width() * s, out.get_height() * s)) if s > 1 else out
            player.remember(key, picture)
        return picture

    def _rule(self, player, flip):
        """A dashed rule a screen wide and a period more (keyed), lit dashes
        in the band's light: a solid line with dashes under it (over it,
        *flip*), as the Mini's WIN! has."""
        s = player.scale()
        w, _h = player.size()
        key = ("dmm-rule", id(self), flip, s, w)
        picture = player.cache.get(key)
        if picture is None:
            width = w + PERIOD + 1
            height = 3 + RULE_DASH_H
            out = pygame.Surface((width, height))
            out.fill(KEY)
            light = mix(self.band, WHITE, 0.55)
            solid_y, dash_y = (0, 3) if not flip else (height - 2, 0)
            out.fill(self.rule, (0, solid_y, width, 2))
            for x in range(0, width, PERIOD):
                out.fill(self.rule, (x, dash_y, DASH, RULE_DASH_H))
                out.fill(light, (x + 1, dash_y + 1, DASH - 2, RULE_DASH_H - 2))
                out.fill(WHITE, (x + 1, dash_y + 1, 1, 1))
            if s > 1:
                out = pygame.transform.scale(out, (width * s, height * s))
            out.set_colorkey(KEY, pygame.RLEACCEL)
            picture = out
            player.remember(key, picture)
        return picture

    # -- drawing: the motifs go on between the band and the letters
    def _chevrons(self, player, surface, t, w, h, s):
        if self.device is not None and not flashy():
            return                      # the device's screen: its box and word, nothing else
        if t >= 0.18:
            if self.style == "ribbon":
                self._rules(player, surface, t, w, h, s)
            elif player.beats:
                self._life_bar(player, surface, t, w, h, s)
        super()._chevrons(player, surface, t, w, h, s)

    def _rules(self, player, surface, t, w, h, s):
        y0 = h // 2 - BAND_H // 2
        phase = int(t * 24) % PERIOD
        top = self._rule(player, False)
        bottom = self._rule(player, True)
        height = 3 + RULE_DASH_H
        surface.blit(top, (-phase * s, (y0 - height - 4) * s))
        surface.blit(bottom, ((phase - PERIOD) * s, (y0 + BAND_H + 4) * s))

    def _life_bar(self, player, surface, t, w, h, s):
        """READY's countdown: a dash a beep from the first, all of them lit
        white from GO (steady: flash safety, minigame-rework.md)."""
        beats = player.beats
        passed = sum(1 for b in beats if t >= b)
        go = passed >= len(beats)
        y = h // 2 + BAND_H // 2 + 8
        x0 = w // 2 - (DASHES * DASH_W + (DASHES - 1) * DASH_GAP) // 2
        light = (255, 232, 140)
        for k in range(DASHES):
            x = x0 + k * (DASH_W + DASH_GAP)
            surface.fill(INK, ((x - 1) * s, (y - 1) * s, (DASH_W + 2) * s, (DASH_H + 2) * s))
            lit = k < passed
            color = WHITE if go else (light if lit else (40, 48, 78))
            surface.fill(color, (x * s, y * s, DASH_W * s, DASH_H * s))
            if lit or go:
                surface.fill(WHITE, (x * s, y * s, DASH_W * s, s))


SET = {
    "ready": MiniBanner("READY", (30, 36, 66), GLASS, (8, 10, 24), style="plate", shine=True,
                        device=DMM_READY),
    "bad": MiniBanner("BAD", (54, 60, 88), ((214, 220, 236), (168, 176, 198), (124, 132, 156)), (18, 20, 34),
                      style="plate", dusk=True, slump=True, shine=False),
    "good": MiniBanner("GOOD", (250, 200, 46), ((255, 255, 255), (255, 248, 214), (255, 224, 132)), (92, 56, 0)),
    "great": MiniBanner("GREAT!", (255, 138, 28), ((255, 255, 255), (255, 236, 212), (255, 196, 140)),
                        (96, 30, 0), sparkles=4),
    "excellent": MiniBanner("EXCELLENT", (236, 40, 40), ((255, 255, 255), (255, 226, 226), (255, 172, 160)),
                            (76, 0, 8), sparkles=7),
    "megahit": MiniBanner("MEGAHIT!", (168, 14, 50), ((255, 255, 236), (255, 226, 96), (255, 168, 40)),
                          (52, 0, 14), rule=(52, 0, 14), sparkles=7),
}
