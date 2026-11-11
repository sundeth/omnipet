"""
VBE: Punch's banners, in the motifs of the Vital Bracelet's own training
screens (minigames.md: be_2 READY?, fw_180 PUNCH, fw_245 the punch icon; its
GO!, GOOD, GREAT and FAILED in the same hand; the ring that fills round the
training icon, fw_238-244).

``VBBanner`` (ours, drawn in code at 1x and scaled whole): over the training
landscape (ui.minigames.shake_punch.landscape), a black strip edged in white
opens from the middle, and the word, in the VB's heavy leaning letters (yellow
outlined in black; BAD in its FAILED red), runs in from the right and lands
with a bounce, then a shine every 1.4 s.

- READY? keeps time with its sound (``player.beats``): above the strip the
  VB's ring, round a glove, fills a third a beep (3, 2, 1) and the word jolts;
  on the long last beep READY? turns into a big GO!, the ring lights up and
  the stars burst;
- GOOD and GREAT (GREAT twinkles); EXCELLENT under the full ring round a star,
  twinkling; BAD runs in, shudders and sags, greyed.

Cheap for a Pi Zero 2W: the landscape is the minigame's own picture (made
once a size), the strip three fills, the words and ring pictures made once.
"""
import math

import pygame

from ui.components.minigame_banners import KEY, WHITE, ease_back, ease_out, mix
from ui.fx_settings import flashy
from ui.minigames.shake_punch import (INK, VB_RED, VB_YELLOW, _glove_picture, _star_picture, landscape,
                                      vb_word)

#: The strip (1x): its height
STRIP_H = 44
#: The ring (1x): radius, thickness, its three arcs' gap (degrees)
RING_R, RING_T, RING_GAP = 21, 4, 14


def _scaled(surface, s):
    if s <= 1:
        return surface
    out = pygame.transform.scale(surface, (surface.get_width() * s, surface.get_height() * s))
    key = surface.get_colorkey()
    if key:
        out.set_colorkey(key, pygame.RLEACCEL)
    return out


def ring_picture(lit, icon=None, flash=False):
    """The VB's ring (1x): three arcs from the top, clockwise, *lit* of them
    white (all and brighter with *flash*), round *icon*; keyed."""
    size = RING_R * 2 + 3
    out = pygame.Surface((size, size))
    out.fill(KEY)
    c = size / 2
    pygame.draw.circle(out, INK, (size // 2, size // 2), RING_R + 1)
    for y in range(size):
        for x in range(size):
            dx, dy = x + 0.5 - c, y + 0.5 - c
            d = math.hypot(dx, dy)
            if not (RING_R - RING_T <= d <= RING_R):
                continue
            angle = (math.degrees(math.atan2(dx, -dy)) + 360) % 360
            arc = int(angle // 120)
            if angle - arc * 120 < RING_GAP / 2 or (arc + 1) * 120 - angle < RING_GAP / 2:
                continue
            on = flash or arc < lit
            if on:
                color = WHITE if (dy < 0 or flash) else (206, 212, 228)
                if flash:
                    color = (255, 250, 170)
            else:
                color = (64, 66, 80) if dy < 0 else (44, 46, 58)
            out.fill(color, (x, y, 1, 1))
    if icon is not None:
        out.blit(icon, ((size - icon.get_width()) // 2, (size - icon.get_height()) // 2))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


class VBBanner:
    """A word on the VB's black strip over its landscape (see the module
    docstring). *tones*: the letters' (light, base, foot); *ring*: None,
    "ready" (fills on the beats, then GO!) or "full" (EXCELLENT)."""

    def __init__(self, word, tones, ring=None, sparkles=0, slump=False, go="GO!"):
        self.word = word
        self.tones = tones
        self.ring = ring
        self.sparkles = sparkles
        self.slump = slump
        self.go = go
        self.block = 4 if len(word) <= 6 else 3

    def _pictures(self, player):
        s = player.scale()
        w, h = player.size()
        key = ("vbe", id(self), s, w, h)
        pics = player.cache.get(key)
        if pics is not None:
            return pics
        word = vb_word(self.word, self.tones, block=self.block)
        lit = vb_word(self.word, tuple(mix(c, WHITE, 0.7) for c in self.tones), block=self.block)
        dim = vb_word(self.word, tuple(mix(c, (110, 110, 120), 0.55) for c in self.tones), block=self.block)
        pics = {"word": _scaled(word, s), "lit": _scaled(lit, s), "dim": _scaled(dim, s)}
        if self.ring == "ready":
            glove = _glove_picture()
            pics["rings"] = [_scaled(ring_picture(n, glove), s) for n in range(4)]
            pics["ring_flash"] = _scaled(ring_picture(3, glove, flash=True), s)
            pics["go"] = _scaled(vb_word(self.go, VB_YELLOW, block=5), s)
            pics["go_big"] = _scaled(vb_word(self.go, tuple(mix(c, WHITE, 0.5) for c in VB_YELLOW), block=6), s)
        elif self.ring == "full":
            star = _star_picture(7, WHITE, (255, 226, 64), (230, 110, 20))
            pics["rings"] = [_scaled(ring_picture(3, star), s)]
            pics["ring_flash"] = _scaled(ring_picture(3, star, flash=True), s)
        player.remember(key, pics)
        return pics

    def draw(self, player, surface, t):
        s = player.scale()
        w, h = player.size()
        pics = self._pictures(player)
        beats = player.beats
        sw = w * s
        surface.blit(landscape(surface.get_width(), surface.get_height(), s), (0, 0))
        # The strip opens from the middle
        cy = h // 2 + (10 if self.ring else 0)
        strip_w = int(sw * ease_out(min(1.0, t / 0.15)))
        x0 = (sw - strip_w) // 2
        y0 = (cy - STRIP_H // 2) * s
        surface.fill(INK, (x0, y0, strip_w, STRIP_H * s))
        surface.fill(WHITE, (x0, y0 + 2 * s, strip_w, s))
        surface.fill(WHITE, (x0, y0 + (STRIP_H - 3) * s, strip_w, s))
        go = bool(beats) and self.ring == "ready" and t >= beats[-1]
        beat = bool(beats) and any(0 <= t - b < 0.09 for b in beats[1:-1])
        # The ring above the strip
        if self.ring and t > 0.1:
            rings = pics["rings"]
            if self.ring == "ready":
                lit = min(3, sum(1 for b in beats[:3] if t >= b)) if beats else min(3, int(t / 0.8))
                if not flashy():
                    lit = 3                 # still: the ring whole, as it stands before GO
                # GO lights the ring once and holds it (flash safety: it used
                # to flicker 12 times a second)
                pic = pics["ring_flash"] if go else rings[lit]
            else:
                pic = pics["ring_flash"] if (int(t * 4) % 4 == 0 and flashy()) else rings[0]
            pop = s if (beat or (go and t - beats[-1] < 0.1)) else 0
            surface.blit(pic, ((sw - pic.get_width()) // 2, (cy - STRIP_H // 2 - 4 - RING_R - 2) * s
                               - pic.get_height() // 2 - pop))
        # The word runs in from the right and lands
        word = pics["word"]
        if go:
            since = t - beats[-1]
            word = pics["go_big"] if since < 0.12 else pics["go"]
            x = (sw - word.get_width()) // 2
            y = cy * s - word.get_height() // 2
            surface.blit(word, (x, y))
            player.burst(surface, since, mix(VB_YELLOW[1], WHITE, 0.4))
            return
        start = 0.12
        if t < start:
            return
        p = (t - start) / 0.3
        target_x = (sw - word.get_width()) // 2
        x = target_x + int((1 - ease_back(p)) * (sw - target_x))
        y = cy * s - word.get_height() // 2
        landed = start + 0.3
        if beat:
            y -= 2 * s
        picture = word
        if self.slump and t > landed:
            since = t - landed
            if since < 0.25:
                x += (s if int(since * 30) % 2 else -s) * 2           # a shudder
            else:
                picture = pics["dim"]
                y += int(min(1.0, (since - 0.25) / 0.2) * 4 * s)
        surface.blit(picture, (x, y))
        if not self.slump and t > landed + 0.2:
            phase = (t - landed - 0.2) % 1.4
            if phase < 0.35:
                band_x = -10 * s + int((word.get_width() + 20 * s) * phase / 0.35)
                area = pygame.Rect(band_x, 0, 7 * s, word.get_height()).clip(
                    pygame.Rect(0, 0, word.get_width(), word.get_height()))
                if area.w > 0:
                    surface.blit(pics["lit"], (x + area.x, y), area)
        if self.sparkles and t > landed and flashy():       # none on the still banner
            player.sparkles(surface, self.sparkles, t, mix(self.tones[1], WHITE, 0.5))


SET = {
    "ready": VBBanner("READY?", VB_YELLOW, ring="ready"),
    "bad": VBBanner("BAD", VB_RED, slump=True),
    "good": VBBanner("GOOD", VB_YELLOW),
    "great": VBBanner("GREAT", VB_YELLOW, sparkles=4),
    "excellent": VBBanner("EXCELLENT", VB_YELLOW, ring="full", sparkles=7),
}
