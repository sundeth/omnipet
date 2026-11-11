"""
DMX: Excite's banners (the Xai bar: Digital Monster X, DMXW). Owner,
2026-11-10: "we want our ready phase to be DMXW based and the result phase be
DMX based".

READY is the DMXW's (#129): its word in glossy green over a big X of
horizontal stripes, brightest beside the word and fading out along the arms.
``XBanner`` (ours, drawn in code at 1x and scaled whole):

- the X's two halves slide in from the sides and lock together (cut away
  round the word);
- the word's letters, tall and narrow as the device's, in banded gloss (a
  light band high, the colour, a deep foot), arrive from above and below by
  turns, as the X's arms cross, and settle with a bounce; then a shine every
  1.4 s;
- it keeps time with its sound (``player.beats``; owner's review 2026-11-08:
  a step a beep from the first, and flash safety): its word is on screen from
  the first beep (the letters start on it, landed by 0.35 s, while the X's
  halves slide in); on each beep a lamp under the word lights (one on the
  first beep, two on the second, three on the third) with a ring popping
  round it, the word jolts and a light runs out along the X's arms; the long
  last beep (GO) keeps the three lit, runs a brighter light out, lights the
  word for 0.1 s and bursts. Nothing blinks, and the X never lights all at
  once (a large area).

The results are the ones Excite shares with Count Match Z (the Pendulum Z
shows the same BAD, GOOD!, GREAT! and EXCELLENT sprites): ``ui.banners.penz.
RESULTS``, the words in the devices' letters on their black box between two
strips of the LCD in the colour of the bar's zone the arrow stopped in (BAD
grey, GOOD! blue, GREAT! yellow, EXCELLENT red), EXCELLENT with its bracket
rails. Until 2026-11-11 they were the device's screens drawn whole as a grid
of dots, which the owner turned down ("checkered patterns ... no checkered
patterns anywhere"); READY's background lost its faint dot grid then too.

Cheap for a Pi Zero 2W: READY's screens are made once per size; a frame is
one full-screen blit, a blit a letter and a few small ones.
"""
import pygame

from ui.components.minigame_banners import (GLYPHS, KEY, WHITE, beat_steps, ease_back, ease_out,
                                            letter_timing, mix, trim)
from ui.fx_settings import flashy
from ui.banners.penz import RESULTS

#: A letter's block (1x): tall and narrow, as the device's letters are
#: (a word of more than seven letters a size smaller)
BLOCKS = ((5, 7), (4, 6))
OUTLINE, SHADOW = 2, 2
#: The X: its arms' width across (1x), a stripe every 3 rows
ARM = 26
SLIDE = 0.35
INK = (6, 8, 18)
#: READY's lamps (one a beep): diamonds LAMP_SIZE across, their spacing,
#: their top under the word, the X cleared under the word for them (1x)
LAMPS, LAMP_SIZE, LAMP_GAP, LAMP_TOP, LAMP_ROOM = 3, 17, 25, 9, 30
LAMP = tuple("".join("#" if abs(i - LAMP_SIZE // 2) + abs(j - LAMP_SIZE // 2) <= LAMP_SIZE // 2 else "."
                     for i in range(LAMP_SIZE)) for j in range(LAMP_SIZE))
#: A beat's light running out along the X's arms: its rows (1x), its time;
#: the word lit at GO (a one-off, at most 0.1 s: flash safety)
RUN_ROWS, RUN_TIME, GO_LIT = 9, 0.32, 0.1

def gloss(tones, height):
    """Banded gloss down a letter *height* rows tall: (light, white-ish,
    base light, base, dark) in the device's bands."""
    light, shine, base_light, base, dark = tones
    out = []
    for r in range(height):
        t = r / max(1, height - 1)
        out.append(light if t < 0.12 else shine if t < 0.30 else light if t < 0.42
                   else base_light if t < 0.60 else base if t < 0.84 else dark)
    return out


def letter(glyph, rows, outline, bw, bh):
    """A trimmed glyph at 1x in *bw* x *bh* blocks, *rows* its colours top
    to bottom, an *outline* and a drop shadow; keyed on KEY."""
    gw, gh = len(glyph[0]) * bw, 7 * bh
    out = pygame.Surface((gw + 2 * OUTLINE, gh + 2 * OUTLINE + SHADOW))
    out.fill(KEY)
    cells = [(i, j) for j, row in enumerate(glyph) for i, c in enumerate(row) if c == "#"]
    for i, j in cells:
        out.fill(mix(outline, (0, 0, 0), 0.5), (i * bw, j * bh + SHADOW, bw + 2 * OUTLINE, bh + 2 * OUTLINE))
    for i, j in cells:
        out.fill(outline, (i * bw, j * bh, bw + 2 * OUTLINE, bh + 2 * OUTLINE))
    for i, j in cells:
        for r in range(bh):
            out.fill(rows[j * bh + r], (OUTLINE + i * bw, OUTLINE + j * bh + r, bw, 1))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def scaled(surface, s):
    out = pygame.transform.scale(surface, (surface.get_width() * s, surface.get_height() * s)) if s > 1 else surface
    if surface.get_colorkey():
        out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


class XBanner:
    """READY over the striped X (see the module docstring). *tones*: the
    letters' (light, shine, base light, base, dark); *x_tones*: the stripes'
    (beside the word, at the arms' ends)."""

    def __init__(self, word, tones, outline, x_tones, background=((4, 6, 16), (12, 14, 34)), lamps=False):
        self.word = word
        self.tones = tones
        self.outline = outline
        self.x_tones = x_tones
        self.background = background
        self.lamps = lamps
        self.bw, self.bh = BLOCKS[0] if len(word) <= 7 else BLOCKS[1]

    # ------------------------------------------------------------ pictures
    def _word_layout(self, w, h):
        glyphs = [trim(GLYPHS[ch]) for ch in self.word if ch in GLYPHS]
        widths = [len(g[0]) * self.bw for g in glyphs]
        gap = 3
        total = sum(widths) + gap * (len(glyphs) - 1)
        x = (w - total) // 2
        y = (h - 7 * self.bh) // 2
        places = []
        for g, width in zip(glyphs, widths):
            places.append((g, x, y))
            x += width + gap
        return places, total

    def _pictures(self, player):
        s = player.scale()
        w, h = player.size()
        key = ("dmx", id(self), s, w, h)
        pics = player.cache.get(key)
        if pics is not None:
            return pics
        places, total = self._word_layout(w, h)
        word_h = 7 * self.bh
        cx, cy = w // 2, h // 2
        # The screen behind: a dark gradient (no dot grid: owner, 2026-11-11)
        bg = pygame.Surface((w, h))
        top, bottom = self.background
        for y in range(h):
            bg.fill(mix(top, bottom, y / max(1, h - 1)), (0, y, w, 1))
        # The X: stripes every 3 rows, brightest beside the word (the DMXW's
        # #129), cut away round the word
        inner, outer = self.x_tones
        reach = h // 2 - 6
        clear = word_h // 2 + 8
        # Under the word, READY's lamps get the X cleared for them too
        clear_below = max(clear, word_h // 2 + LAMP_ROOM) if self.lamps else clear
        slope = min(w / 2 - ARM, reach * 1.25) / max(1, reach)

        def x_halves(lit, below):
            """The X's two halves (keyed), its stripes *lit* or not, cut
            away *below* rows under the word's middle."""
            xpic = pygame.Surface((w, h))
            xpic.fill(KEY)
            for y in range(cy - reach, cy + reach, 3):
                d = abs(y + 1 - cy)
                if d < (clear if y + 1 < cy else below):
                    continue
                t = d / reach
                tone = mix(inner, outer, t)
                hi = mix(tone, WHITE, 0.35)
                if lit:
                    tone, hi = mix(tone, WHITE, 0.55), mix(hi, WHITE, 0.6)
                for sign in (-1, 1):
                    x0 = int(cx + sign * d * slope - ARM / 2)
                    xpic.fill(hi, (x0, y, ARM, 1))
                    xpic.fill(tone, (x0, y + 1, ARM, 1))
                    xpic.fill(mix(tone, INK, 0.4), (x0 + ARM - 2, y + 1, 2, 1))
            left = xpic.subsurface((0, 0, cx, h)).copy()
            right = xpic.subsurface((cx, 0, w - cx, h)).copy()
            for part in (left, right):
                part.set_colorkey(KEY)
            return left, right

        def screen(parts):
            out = bg.copy()
            out.blit(parts[0], (0, 0))
            out.blit(parts[1], (cx, 0))
            return out
        halves = x_halves(False, clear_below)
        settled = screen(halves)
        settled_lit = screen(x_halves(True, clear_below))
        # Flashy Effects off shows no lamps: the X whole under the word too
        still = screen(x_halves(False, clear)) if clear_below != clear else settled
        # The letters: plain and lit (the shine, GO)
        light, shine, base_light, base, dark = self.tones
        bw, bh = self.bw, self.bh
        rows = gloss(self.tones, 7 * bh)
        lit_rows = [mix(c, WHITE, 0.7) for c in rows]
        letters = []
        for g, x, y in places:
            letters.append(((x - OUTLINE) * s, (y - OUTLINE) * s,
                            scaled(letter(g, rows, self.outline, bw, bh), s),
                            scaled(letter(g, lit_rows, self.outline, bw, bh), s)))
        # The lamps under the word (READY's beeps): a socket off, the word's
        # green on (lit from the top), and the ring that pops round a lamp
        # as it lights
        lamp_off = lamp_on = lamp_ring = None
        if self.lamps:
            n = len(LAMP)
            mid = n // 2
            pics_l = []
            for on in (False, True):
                pic = pygame.Surface((n, n))
                pic.fill(KEY)
                for j, row in enumerate(LAMP):
                    for i, c in enumerate(row):
                        if c != "#":
                            continue
                        d = abs(i - mid) + abs(j - mid)
                        if d >= mid:
                            color = INK
                        elif d == mid - 1:
                            color = mix(dark, INK, 0.3) if not on else dark
                        elif on:
                            color = WHITE if (i, j) in ((mid - 2, mid - 2), (mid - 1, mid - 2)) else \
                                mix(base, WHITE, 0.55) if j < mid else base_light if j == mid else base
                        else:
                            color = mix(dark, INK, 0.6)
                        pic.fill(color, (i, j, 1, 1))
                pic.set_colorkey(KEY)
                pics_l.append(scaled(pic, s))
            lamp_off, lamp_on = pics_l
            ring = pygame.Surface((n + 6, n + 6))
            ring.fill(KEY)
            rmid = (n + 6) // 2
            for j in range(n + 6):
                for i in range(n + 6):
                    if abs(i - rmid) + abs(j - rmid) == rmid:
                        ring.fill(mix(light, WHITE, 0.4), (i, j, 1, 1))
            ring.set_colorkey(KEY)
            lamp_ring = scaled(ring, s)
        pics = {
            "bg": scaled(bg, s),
            "halves": [scaled(p, s) for p in halves],
            "settled": scaled(settled, s),
            "settled_lit": scaled(settled_lit, s),
            "still": scaled(still, s),
            "letters": letters,
            "lamp_off": lamp_off, "lamp_on": lamp_on, "lamp_ring": lamp_ring,
            "lamp_y": (cy + word_h // 2 + LAMP_TOP) * s,
            "cx": cx * s,
            # A beat's light runs out along the arms from the word's edge
            "run": (cy, clear, clear_below, reach),
        }
        player.remember(key, pics)
        return pics

    # ------------------------------------------------------------ drawing
    @staticmethod
    def _run(pics, surface, t, beats, s, w):
        """A beat's light: a band of the lit X running out from the word
        along the arms, above and below (a movement over a small area, never
        the whole X at once: flash safety); GO's twice as deep."""
        if not beats:
            return
        cy, clear, clear_below, reach = pics["run"]
        lit = pics["settled_lit"]
        for n, b in enumerate(beats):
            since = t - b
            if not 0 <= since < RUN_TIME:
                continue
            rows = RUN_ROWS * (2 if n == len(beats) - 1 else 1)
            run = ease_out(since / RUN_TIME)
            above = clear + int((reach - clear) * run)
            below = clear_below + int((reach - clear_below) * run)
            for top in (cy - above - rows, cy + below):
                area = pygame.Rect(0, top * s, w * s, rows * s)
                surface.blit(lit, area.topleft, area)

    def draw(self, player, surface, t):
        s = player.scale()
        w, h = player.size()
        pics = self._pictures(player)
        letters = pics["letters"]
        if not flashy():
            # Flashy Effects off: the device's READY, still (the X and its
            # word; no lamps, shine or burst)
            surface.blit(pics["still"], (0, 0))
            for x, y, pic, _lit in letters:
                surface.blit(pic, (x, y))
            return
        beats = player.beats
        go = bool(beats) and t >= beats[-1]
        beat = any(0 <= t - b < 0.1 for b in beats[:-1]) if beats else False
        # The X slides in from the sides (held off screen before READY's
        # first moment, t < 0), then the settled screen
        if t < SLIDE:
            surface.blit(pics["bg"], (0, 0))
            off = int((1 - ease_out(t / SLIDE)) * (w // 2 + ARM)) * s
            left, right = pics["halves"]
            surface.blit(left, (-off, 0))
            surface.blit(right, (pics["cx"] + off, 0))
        else:
            surface.blit(pics["settled"], (0, 0))
            self._run(pics, surface, t, beats, s, w)
        # The letters: from above and below by turns, a bounce. READY's start
        # on its first beep and land within about 0.35 s (letter_timing)
        n = len(letters)
        if beats:
            start0, stagger, drop = letter_timing(beats)
        else:
            start0, stagger, drop = SLIDE * 0.6, 0.06, 0.25
        landed = start0 + stagger * (n - 1) + drop
        jolt = beat and t > landed
        shine_x = None
        if t > landed:
            phase = (t - landed) % 1.4
            if phase < 0.35:
                first_x = letters[0][0]
                last = letters[-1]
                span = last[0] + last[2].get_width() - first_x
                shine_x = first_x - 10 * s + int((span + 20 * s) * phase / 0.35)
        for i, (x, y, pic, lit) in enumerate(letters):
            start = start0 + stagger * i
            if t < start:
                continue
            arrive = 1 - ease_back((t - start) / drop)
            dy = int((-1 if i % 2 == 0 else 1) * 44 * s * arrive)
            if jolt:
                dy -= 2 * s
            picture = lit if (go and t - beats[-1] < GO_LIT) else pic
            surface.blit(picture, (x, y + dy))
            if shine_x is not None and not go:
                band = pygame.Rect(shine_x - x, 0, 6 * s, pic.get_height())
                area = band.clip(pygame.Rect(0, 0, pic.get_width(), pic.get_height()))
                if area.w > 0:
                    surface.blit(lit, (x + area.x, y + dy), area)
        # READY's lamps: one more on each beep from the first, all three from
        # GO (steady); the lamp just lit has a ring popping round it
        if self.lamps and beats and pics["lamp_on"] is not None:
            lit_n = beat_steps(beats, t, LAMPS)
            pic_w = pics["lamp_on"].get_width()
            gap = LAMP_GAP * s
            x0 = pics["cx"] - ((LAMPS - 1) * gap) // 2 - pic_w // 2
            y0 = pics["lamp_y"]
            for k in range(LAMPS):
                surface.blit(pics["lamp_on"] if k < lit_n else pics["lamp_off"], (x0 + k * gap, y0))
            if 0 < lit_n and not go:
                since = t - beats[lit_n - 1]
                if 0 <= since < 0.15:
                    ring = pics["lamp_ring"]
                    surface.blit(ring, (x0 + (lit_n - 1) * gap - 3 * s, y0 - 3 * s))
        if go:
            player.burst(surface, t - beats[-1], mix(self.tones[3], WHITE, 0.5))


#: READY's colours: the DMXW's green, the word's (light, shine, base light,
#: base, dark)
GREEN = ((150, 255, 150), (236, 255, 228), (96, 230, 96), (40, 190, 60), (12, 110, 36))

SET = {
    "ready": XBanner("READY!", GREEN, (4, 30, 10), ((70, 220, 96), (14, 78, 34)), lamps=True,
                     background=((2, 10, 6), (8, 24, 14))),
    # The results Excite shares with Count Match Z; the DMXW's top result
    # (its #505, a Megahit) is not drawn: anything asking for one gets EXCELLENT
    **RESULTS,
}
