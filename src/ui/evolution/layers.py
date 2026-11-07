"""
Evolution cutscene: backdrop and light
======================================

The layers drawn around the evolving Digimon, each after a source the owner
pointed to (utilities/claude/docs/evolution-cutscene.md):

    FloorRings  DW1: square rings pulse outward from the Digimon's feet
    NameRows    DW2's DigiLab banners and Adventure 02's name ribbons
    CodeRain    DW3's backdrop: falling DigiCode
    Pillar      DW2: a column of light rising from a hexagon on the floor
    GlyphRing   the anime's golden DigiCode circle
    Starburst   DW3: two starbursts turning opposite ways behind the new form
    Sparkles    crosses twinkling around the new form or an item
    Streaks     energy flowing into the Digimon
    BlockWipe   the world breaking into blocks, in and out
    Banner      the name card (DW2's "Digivolve to Greymon")

and the styles' (cutscene.STYLES): NightSky (a night evolution), DaySky (a
day evolution), Rays
(light from above: holy), Flames (dark fire along the floor: a Demon Lord),
Static (a virus's noise), x_stroke (the DigiXros X, a brush stroke as the
Xros Wars devices draw it) and curtains (the devices' reveal).

Each is built for one layout (render size) and draws with fills, pygame.draw
lines and colour-keyed RLE blits only; where something is is a function of
the cutscene clock, so a layer looks the same at 30 and 60 fps and after a
skip.
"""
import math

import pygame

from ui.evolution.hero import display_format
from utils.pygame_utils import get_font, get_font_alt

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
GOLD = (255, 205, 70)
#: Colour key of the pre-rendered text strips: darker than any palette
#: colour (a palette colour is at least 5 in its brightest channel).
KEY = (1, 2, 3)
#: The letters DigiCode has glyphs for (vpet_font_alt).
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def mix(a, b, t):
    """Colour *a* moved the fraction *t* of the way to *b*."""
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def ease_out(p):
    return 1 - (1 - clamp01(p)) ** 3


def ease_in(p):
    return clamp01(p) ** 2


class Palette:
    """Shades of one colour (the new form's, an item's, a jogress
    partner's); *gold* turns it golden (the ultimate tier)."""

    #: DW1's flicker toward white: the Digimon's palette tinted a random
    #: colour each frame (EVL_brightenDigimonClut).
    FLICKER = ((255, 110, 110), (110, 255, 140), (120, 150, 255),
               (255, 240, 110), (255, 120, 255), (110, 255, 255))

    def __init__(self, theme, gold=False):
        accent = mix(theme, GOLD, 0.65) if gold else tuple(theme)
        self.theme = accent
        # Nearly black: the backdrop must not compete with small dot art.
        self.void = mix(accent, BLACK, 0.95)
        self.deep = mix(accent, BLACK, 0.84)
        self.dark = mix(accent, BLACK, 0.66)
        self.light = mix(accent, WHITE, 0.5)
        self.white = WHITE
        self.flicker = [mix(c, WHITE, 0.3) for c in self.FLICKER]

    def ramp(self, steps):
        """*steps* colours from light down to nearly the void (fading lines)."""
        return [mix(self.light, self.void, 0.9 * i / max(1, steps - 1)) for i in range(steps)]


def _text_strip(font, text, colour, min_width):
    """*text* rendered over and over to at least *min_width* + one copy,
    colour-keyed; returns (strip, period)."""
    unit = font.render(text, False, colour)
    period = max(1, unit.get_width())
    copies = -(-min_width // period) + 1
    strip = display_format(pygame.Surface((period * copies, unit.get_height())))
    strip.fill(KEY)
    for i in range(copies):
        strip.blit(unit, (i * period, 0))
    strip.set_colorkey(KEY, pygame.RLEACCEL)
    return strip, period


class FloorRings:
    """DW1's evolution floor: square rings spawned at the Digimon's feet
    grow outward and fade (EVL_tickEvoSequence: one every 18 frames at
    20 fps, each growing for 86 frames). Seen at a slant, so squashed."""

    SPAWN = 0.4
    LIFE = 2.6
    SQUASH = 0.3

    def __init__(self, centre, reach, unit, palette):
        self.cx, self.cy = centre
        self.reach = reach
        self.line = max(1, int(round(unit)))
        self.colours = palette.ramp(8)

    def draw(self, surface, clock, since):
        """The rings spawned from *since* (clock seconds) on."""
        if clock <= since:
            return
        first = max(0, math.ceil((clock - since - self.LIFE) / self.SPAWN))
        last = int((clock - since) / self.SPAWN)
        for k in range(last, first - 1, -1):
            age = (clock - since - k * self.SPAWN) / self.LIFE
            if not 0 <= age < 1:
                continue
            half_w = self.reach * age
            half_h = half_w * self.SQUASH
            if half_h < self.line or half_w > self.cx:
                continue        # too small yet, or only its top and bottom would show
            colour = self.colours[min(len(self.colours) - 1, int(age * len(self.colours)))]
            pygame.draw.rect(surface, colour, (self.cx - half_w, self.cy - half_h,
                                               2 * half_w, 2 * half_h), self.line)


class NameRows:
    """Rows of names sliding past in alternating directions, Latin letters
    and DigiCode by turns: DW2's DigiLab banners, here with the Digimons'
    own names as Adventure 02's armor evolutions show them. *entries*:
    (name, palette) for one Digimon, or for both partners of a jogress,
    row by row."""

    def __init__(self, size, unit, entries, rng):
        w, h = size
        latin = get_font(int(26 * unit))
        code = get_font_alt(int(24 * unit))
        entries = [(name or "Digimon", palette) for name, palette in entries]
        row_h = max(latin.get_height(), code.get_height())
        count = max(3, int(h // (row_h * 1.7)))
        gap = (h - count * row_h) / count
        self.rows = []
        for i in range(count):
            font = latin if i % 2 == 0 else code
            # Two rows (Latin, DigiCode) per name, the names in turn.
            text, palette = entries[(i // 2) % len(entries)]
            colour = palette.deep if i % 2 == 0 else mix(palette.deep, palette.void, 0.35)
            strip, period = _text_strip(font, text.upper() + "   ", colour, w)
            speed = unit * rng.uniform(14, 30) * (1 if i % 2 else -1)
            y = int(gap / 2 + i * (row_h + gap))
            self.rows.append((y, strip, period, speed, rng.uniform(0, period)))

    def draw(self, surface, clock):
        for y, strip, period, speed, offset in self.rows:
            surface.blit(strip, (-((offset + clock * speed) % period), y))


class CodeRain:
    """Columns of DigiCode falling, brightest at the head (DW3)."""

    STRIPS = 6

    def __init__(self, size, unit, palette, rng):
        self.h = size[1]
        font = get_font_alt(int(16 * unit))
        glyph_w, glyph_h = font.size("W")
        strips = []
        for _ in range(self.STRIPS):
            length = rng.randint(5, 10)
            strip = display_format(pygame.Surface((glyph_w, glyph_h * length)))
            strip.fill(KEY)
            for j in range(length):
                # Dim at the tail (top), white at the head (bottom).
                f = j / (length - 1)
                colour = (WHITE if j == length - 1 else
                          palette.light if f > 0.8 else
                          palette.theme if f > 0.55 else
                          palette.dark if f > 0.25 else palette.deep)
                strip.blit(font.render(rng.choice(LETTERS), False, colour), (0, j * glyph_h))
            strip.set_colorkey(KEY, pygame.RLEACCEL)
            strips.append(strip)
        step = max(1, int(glyph_w * 1.8))
        self.columns = []
        for x in range(rng.randint(0, step), size[0], step):
            strip = rng.choice(strips)
            span = self.h + strip.get_height()
            self.columns.append((x, strip, unit * rng.uniform(35, 80), rng.uniform(0, span)))

    def draw(self, surface, clock):
        for x, strip, speed, offset in self.columns:
            tall = strip.get_height()
            surface.blit(strip, (x, int((offset + clock * speed) % (self.h + tall)) - tall))


class Pillar:
    """DW2's column of light rising from a hexagon on the floor, in bands
    of solid colour brightening toward its core; *dark*, a column of
    darkness (its core black)."""

    def __init__(self, centre_x, floor_y, half_width, unit, palette, dark=False):
        self.cx, self.floor_y = centre_x, floor_y
        self.half_width = half_width
        self.line = max(1, int(round(unit)))
        if dark:
            self.bands = ((1.0, palette.light), (0.72, palette.theme), (0.46, palette.deep), (0.22, BLACK))
        else:
            self.bands = ((1.0, palette.dark), (0.72, palette.theme), (0.46, palette.light), (0.22, WHITE))
        self.ring = palette.light

    def draw(self, surface, clock, grow):
        if grow <= 0:
            return
        half = self.half_width * grow * (1 + 0.05 * math.sin(clock * 40))
        for fraction, colour in self.bands:
            w = int(half * fraction)
            if w > 0:
                surface.fill(colour, (self.cx - w, 0, 2 * w, self.floor_y))
        radius = half * 1.6
        points = [(self.cx + radius * math.cos(a), self.floor_y + radius * 0.3 * math.sin(a))
                  for a in (math.pi / 3 * i + math.pi / 6 for i in range(6))]
        pygame.draw.polygon(surface, self.ring, points, self.line)


class GlyphRing:
    """A ring of DigiCode turning on the floor around the Digimon: the
    golden circle of the anime's ultimate evolutions.
    Drawn in two halves, so the Digimon stands inside it."""

    TEXT = "DIGITALMONSTEREVOLUTION"

    def __init__(self, centre, radius, unit, palette, text=None, spin=0.8):
        self.cx, self.cy = centre
        self.rx, self.ry = radius, radius * 0.3
        self.line = max(1, int(round(unit)))
        self.spin = spin
        font = get_font_alt(int(16 * unit))
        self.glyphs = [font.render(ch, False, palette.light) for ch in (text or self.TEXT)]
        self.edge, self.inner = palette.theme, palette.dark

    def draw(self, surface, clock, shown, front):
        if shown <= 0:
            return
        if not front:
            for scale, colour in ((1.18, self.edge), (0.82, self.inner)):
                rx, ry = self.rx * scale * shown, self.ry * scale * shown
                pygame.draw.ellipse(surface, colour, (self.cx - rx, self.cy - ry, 2 * rx, 2 * ry), self.line)
        n = len(self.glyphs)
        for i in range(int(n * shown)):
            angle = clock * self.spin + i * 2 * math.pi / n
            if (math.sin(angle) >= 0) != front:
                continue
            glyph = self.glyphs[i]
            x = self.cx + math.cos(angle) * self.rx - glyph.get_width() // 2
            y = self.cy + math.sin(angle) * self.ry - glyph.get_height() // 2
            surface.blit(glyph, (int(x), int(y)))


class Starburst:
    """DW3's two starbursts behind the new form, turning opposite ways as
    they grow (effect 1003)."""

    def __init__(self, centre, reach, palette):
        self.cx, self.cy = centre
        self.layers = ((14, 0.25, reach, mix(palette.deep, palette.void, 0.3)),
                       (9, -0.4, reach * 0.62, palette.deep))

    def draw(self, surface, clock, grow):
        if grow <= 0:
            return
        size = ease_out(grow)
        for spokes, spin, reach, colour in self.layers:
            r = reach * size
            for i in range(spokes):
                a = clock * spin + i * 2 * math.pi / spokes
                b = a + math.pi / spokes * 0.7
                pygame.draw.polygon(surface, colour, (
                    (self.cx, self.cy),
                    (self.cx + r * math.cos(a), self.cy + r * math.sin(a)),
                    (self.cx + r * math.cos(b), self.cy + r * math.sin(b))))


class Sparkles:
    """Crosses twinkling around something (the new form, a DigiMental)."""

    def __init__(self, count, rng):
        self.points = [(rng.uniform(-1, 1), rng.uniform(-1, 0.4), rng.random()) for _ in range(count)]

    def draw(self, surface, centre, reach, clock, unit, line):
        cx, cy = centre
        rx, ry = reach
        for sx, sy, phase in self.points:
            t = (clock * 1.2 + phase) % 1.0
            size = int(math.sin(t * math.pi) * 4 * unit)
            if size <= 0:
                continue
            x, y = int(cx + sx * rx), int(cy + sy * ry)
            surface.fill(WHITE, (x - size, y, size * 2 + line, line))
            surface.fill(WHITE, (x, y - size, line, size * 2 + line))


class Streaks:
    """Energy flowing into the Digimon from every side."""

    def __init__(self, count, rng):
        self.lines = [(rng.uniform(0, 2 * math.pi), rng.random(),
                       rng.uniform(0.9, 1.6), rng.uniform(0.08, 0.2)) for _ in range(count)]

    def draw(self, surface, centre, reach, clock, colour, width):
        cx, cy = centre
        for angle, offset, speed, length in self.lines:
            f = (offset + clock * speed) % 1.0      # 0 at the edge, 1 at the centre
            near = reach * (1 - f)
            far = near + reach * length
            c, s = math.cos(angle), math.sin(angle)
            pygame.draw.line(surface, colour, (cx + c * near, cy + s * near),
                             (cx + c * far, cy + s * far), width)


class BlockWipe:
    """The screen in blocks that go one by one, nearest *centre* first with
    some noise: a few hundred blocks at any resolution."""

    def __init__(self, size, unit, centre, rng):
        w, h = size
        side = max(4, int(16 * unit))
        cx, cy = centre
        reach = math.hypot(max(cx, w - cx), max(cy, h - cy)) or 1
        self.blocks = []
        for y in range(0, h, side):
            for x in range(0, w, side):
                d = math.hypot(x + side / 2 - cx, y + side / 2 - cy) / reach
                self.blocks.append((pygame.Rect(x, y, side, side), 0.8 * d + 0.2 * rng.random()))

    def keep(self, surface, picture, p):
        """*picture*'s blocks that have not gone yet at progress *p*."""
        for rect, at in self.blocks:
            if at >= p:
                surface.blit(picture, rect, rect)

    def cover(self, surface, colour, p):
        """Blocks of *colour* closing in from the edges."""
        for rect, at in self.blocks:
            if 1 - at < p:
                surface.fill(colour, rect)


class NightSky:
    """A night evolution's sky: stars twinkling and a crescent moon over the
    world (an evolution that happens at night)."""

    def __init__(self, size, unit, palette, rng):
        w, h = size
        self.unit = unit
        self.stars = [(rng.uniform(0, w), rng.uniform(0, 0.55 * h), rng.random(), rng.choice((1, 1, 2)))
                      for _ in range(int(28 * w * h / (240 * 240)) + 6)]
        self.moon = (int(0.8 * w), int(0.17 * h))
        self.radius = int(14 * unit)
        self.colour, self.void = mix(palette.light, WHITE, 0.6), palette.void

    def draw(self, surface, clock):
        for x, y, phase, size in self.stars:
            if (clock * 0.9 + phase) % 1.0 < 0.75:
                side = max(1, int(size * self.unit))
                surface.fill(self.colour, (int(x), int(y), side, side))
        mx, my = self.moon
        pygame.draw.circle(surface, self.colour, (mx, my), self.radius)
        pygame.draw.circle(surface, self.void, (mx + self.radius // 2, my - self.radius // 4), self.radius)


class DaySky:
    """A day evolution's sky (owner, 2026-11-03): a blue sky in bands
    darkening down to the world, a sun with turning rays and clouds
    drifting across (an evolution that happens by day)."""

    #: The sky at the top, and the sun.
    SKY = (70, 140, 215)
    SUN = (255, 225, 110)

    def __init__(self, size, unit, palette, rng):
        w, h = size
        self.w, self.unit = w, unit
        # Bands from the top down to the floor line, the last one the void.
        steps = 6
        self.bands = [(int(0.6 * h * i / steps), int(0.6 * h / steps) + 1,
                       mix(self.SKY, palette.void, (i / steps) ** 1.3)) for i in range(steps)]
        self.sun = (int(0.8 * w), int(0.17 * h))
        self.radius = int(13 * unit)
        self.clouds = [(rng.uniform(0, w), rng.uniform(0.08, 0.38) * h, rng.uniform(0.7, 1.2),
                        rng.uniform(5, 11) * unit) for _ in range(3)]
        self.cloud = (235, 240, 250)
        self.shade = (200, 210, 230)

    def draw(self, surface, clock):
        w = self.w
        for top, tall, colour in self.bands:
            surface.fill(colour, (0, top, w, tall))
        sx, sy = self.sun
        reach = self.radius * 1.8
        for i in range(8):
            a = clock * 0.6 + i * math.pi / 4
            pygame.draw.line(surface, self.SUN, (sx + math.cos(a) * self.radius * 1.25, sy + math.sin(a) * self.radius * 1.25),
                             (sx + math.cos(a) * reach, sy + math.sin(a) * reach), max(1, int(2 * self.unit)))
        pygame.draw.circle(surface, self.SUN, (sx, sy), self.radius)
        span = w + 40 * self.unit
        for x, y, size, speed in self.clouds:
            cx = (x + clock * speed) % span - 20 * self.unit
            r = int(7 * self.unit * size)
            for dx, dy, k in ((-1.1, 0.25, 0.75), (1.1, 0.25, 0.75), (0, 0, 1.0)):
                pygame.draw.circle(surface, self.shade, (int(cx + dx * r), int(y + dy * r + 2 * self.unit)), int(r * k))
            for dx, dy, k in ((-1.1, 0.25, 0.75), (1.1, 0.25, 0.75), (0, 0, 1.0)):
                pygame.draw.circle(surface, self.cloud, (int(cx + dx * r), int(y + dy * r)), int(r * k))


class Rays:
    """Light from above (holy): beams fanning down from the top of the
    screen onto the floor, swaying slowly."""

    def __init__(self, centre_x, floor_y, width, palette, count=7):
        self.cx, self.floor_y, self.width = centre_x, floor_y, width
        self.count = count
        self.colours = (palette.light, mix(palette.light, WHITE, 0.5))

    def draw(self, surface, clock, grow):
        if grow <= 0:
            return
        spread = self.width * 0.55 * grow
        for i in range(self.count):
            f = (i + 0.5) / self.count - 0.5
            sway = 0.04 * math.sin(clock * 1.3 + i)
            x = self.cx + (f + sway) * 2 * spread
            half = spread / self.count * 0.35
            top = self.cx + f * spread * 0.3
            pygame.draw.polygon(surface, self.colours[i % 2],
                                ((top - half * 0.3, 0), (top + half * 0.3, 0),
                                 (x + half, self.floor_y), (x - half, self.floor_y)))


class Flames:
    """Dark fire along the floor (a Demon Lord): flames of the palette
    licking upward, flickering."""

    def __init__(self, centre_x, floor_y, width, unit, palette, rng, count=11):
        self.floor_y = floor_y
        self.unit = unit
        step = width / count
        self.flames = [(centre_x - width / 2 + (i + 0.5) * step, step * 0.7, rng.random(), rng.uniform(0.7, 1.3))
                       for i in range(count)]
        self.colours = (palette.theme, palette.light)

    def draw(self, surface, clock, grow):
        if grow <= 0:
            return
        for x, half, phase, height in self.flames:
            lick = 0.6 + 0.4 * abs(math.sin(clock * 9 * height + phase * 6.3))
            tall = 38 * self.unit * height * lick * grow
            for scale, colour in zip((1.0, 0.5), self.colours):
                h, w = tall * scale, half * scale
                pygame.draw.polygon(surface, colour, ((x - w, self.floor_y), (x + w, self.floor_y),
                                                      (x + w * 0.3 * math.sin(clock * 7 + phase * 9),
                                                       self.floor_y - h)))


class Static:
    """A virus's noise: blocks of static in the palette and magenta,
    scattered anew every frame of the cutscene clock."""

    def __init__(self, size, unit, palette):
        self.size = size
        self.side = max(2, int(6 * unit))
        self.colours = (palette.light, palette.theme, (255, 60, 220), BLACK, WHITE)

    def draw(self, surface, clock, amount):
        if amount <= 0:
            return
        w, h = self.size
        tick = int(clock * 24)
        count = int(amount * w * h / (self.side * self.side) * 0.12)
        for i in range(count):
            seed = (tick * 7919 + i * 104729) % 1000003
            x = (seed * 31) % w
            y = (seed * 17 + i * 13) % h
            span = self.side * (1 + seed % 4)
            surface.fill(self.colours[seed % len(self.colours)], (x, y, span, self.side))


def x_stroke(surface, start, end, width, colour, p):
    """One stroke of the DigiXros X, a brush stroke as the Xros Wars devices
    draw it: from *start* toward *end*, *p* of its length, fat in the middle
    and tapering at both ends."""
    if p <= 0:
        return
    sx, sy = start
    ex, ey = sx + (end[0] - sx) * p, sy + (end[1] - sy) * p
    length = math.hypot(ex - sx, ey - sy) or 1
    nx, ny = -(ey - sy) / length, (ex - sx) / length
    steps = 8
    left, right = [], []
    for i in range(steps + 1):
        f = i / steps
        x, y = sx + (ex - sx) * f, sy + (ey - sy) * f
        # Fat toward the head of the stroke, as a brush pressed down.
        half = width / 2 * math.sin(math.pi * (0.15 + 0.7 * f)) * (0.55 + 0.45 * f)
        left.append((x + nx * half, y + ny * half))
        right.append((x - nx * half, y - ny * half))
    pygame.draw.polygon(surface, colour, left + right[::-1])


def curtains(surface, rect, colour, p):
    """The devices' reveal: two curtains over *rect* parting from its middle,
    the upper rising and the lower dropping, *p* of the way open."""
    shown = int(rect.h // 2 * (1 - clamp01(p)))
    if shown > 0:
        surface.fill(colour, (rect.x, rect.y, rect.w, shown))
        surface.fill(colour, (rect.x, rect.bottom - shown, rect.w, shown))


def iris_close(surface, centre, radius, colour):
    """A disc of *colour* growing from *centre*."""
    if radius > 0:
        pygame.draw.circle(surface, colour, centre, int(radius))


def iris_open(surface, centre, hole, colour):
    """*colour* everywhere but a hole of radius *hole* around *centre*."""
    w, h = surface.get_size()
    cx, cy = centre
    reach = int(math.hypot(max(cx, w - cx), max(cy, h - cy))) + 2
    hole = int(hole)
    if hole <= 0:
        surface.fill(colour)
    elif hole < reach:
        pygame.draw.circle(surface, colour, centre, reach, reach - hole)


class Banner:
    """The name card: a band opening across the screen, then a label and
    the new form's name typed in (DW2's "Digivolve to Greymon")."""

    def __init__(self, width, top, unit, palette, label, name):
        self.cx, self.top = width // 2, top
        self.palette = palette
        self.line = max(1, int(round(unit)))
        pad = max(2, int(4 * unit))
        self.label_font = get_font(int(13 * unit))
        self.name_font = get_font(int(26 * unit))
        if self.name_font.size(name)[0] > width - 2 * pad:
            self.name_font = self.label_font
        self.label, self.name = label.upper(), name
        label_h, name_h = self.label_font.get_height(), self.name_font.get_height()
        self.label_y = top + pad
        self.name_y = self.label_y + label_h + pad // 2
        self.height = label_h + name_h + pad * 2 + pad // 2
        self.width = width
        self._typed = {}

    def _typed_text(self, font, text, count, colour):
        key = (id(font), text, count, colour)
        picture = self._typed.get(key)
        if picture is None:
            picture = self._typed[key] = font.render(text[:count], False, colour)
        return picture

    def _type(self, surface, font, text, y, p, colour, shadow):
        count = int(len(text) * clamp01(p) + 0.999)
        if count <= 0:
            return
        x = self.cx - font.size(text)[0] // 2      # typed text grows rightward
        surface.blit(self._typed_text(font, text, count, shadow), (x + self.line, y + self.line))
        surface.blit(self._typed_text(font, text, count, colour), (x, y))

    def draw(self, surface, p):
        half = int(self.width / 2 * ease_out(p / 0.15))
        if half <= 0:
            return
        palette = self.palette
        surface.fill(palette.deep, (self.cx - half, self.top, 2 * half, self.height))
        surface.fill(palette.light, (self.cx - half, self.top, 2 * half, self.line))
        surface.fill(palette.light, (self.cx - half, self.top + self.height - self.line, 2 * half, self.line))
        self._type(surface, self.label_font, self.label, self.label_y, (p - 0.12) / 0.15,
                   palette.light, palette.void)
        self._type(surface, self.name_font, self.name, self.name_y, (p - 0.22) / 0.3,
                   WHITE, palette.dark)
