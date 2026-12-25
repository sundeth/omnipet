"""
The backgrounds of three trainings (owner, 2026-11-08: unique ones drawn for
each minigame, moving very slightly; training only, they are never drawn in a
battle. Owner, 2026-11-10: "our custom backgrounds for minigames must be
related to a real backgound for the specific module that uses said minigame
(Head to Head and Dummy are based DM20)": a picture here is one of its
module's own backgrounds redrawn in pixels, its landscape and its colours,
with nothing built into it that the real picture lacks. The first Head to
Head background was an arena, with a wall, pennants and a ring: it read as
another module's):

    Grassland        the Dummy: the DM20's Ver.1 background
                     (modules/DM20/backgrounds/bg_ver1_day.png): a pale sky
                     swept by long streaks of cloud over teal, a green hill
                     between two purple-grey ones on the horizon, the plain
                     in green bands with small round trees dotted on it
    Desert           Head to Head and Tag Training: the DM20's Ver.2 background
                     (bg_ver2_day.png): a turquoise sky dappled with cloud,
                     red-brown rock on the horizon, the larger mass on the
                     left, sand in pale bands with a few stones
    Harbour          M.O.G.E.R.A.: the DMGZ's seaside city (its city_seaside
                     backgrounds): a refinery's tanks and stacks, a skyline,
                     a harbour crane, the sea, a concrete quay where the fight
                     happens

Each is painted once per screen size at 1x (``paint``), scaled whole and kept
opaque: a frame is one full-screen blit plus a few small ones (clouds
drifting a pixel at a time, glints on the water, a crane's lamp), every one a
colour-keyed picture or a small fill. The motion is slow (a cloud crosses the
screen in minutes; anything that alternates holds each look 0.6 s or more,
the flash rule's 0.2 s comfortably) and stops with Gameplay > Animated BGs
off (``ui.fx_settings.animated_backgrounds``). The play area (the middle
band) is kept quiet: flat bands with sparse detail, muted colours, so pets,
shots, the Dummy bar and the lanes read.
"""
import math
import random

import pygame

from core import runtime_globals
from ui import pixel_art
from ui.fx_settings import animated_backgrounds

KEY = (255, 0, 255)


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def bands(canvas, top, bottom, colors):
    """Horizontal bands of *colors* from *top* to *bottom*, plain (a checker
    of the next colour ended each until 2026-11-11; owner: "no checkered
    patterns anywhere")."""
    w = canvas.get_width()
    n = len(colors)
    span = max(1, bottom - top)
    for y in range(top, bottom):
        canvas.fill(colors[min(n - 1, (y - top) * n // span)], (0, y, w, 1))


def keyed_picture(rows, palette, scale):
    """A small picture from *rows* of characters (``.`` empty, otherwise a
    key of *palette*), scaled whole, on a colour key."""
    h, w = len(rows), max(len(r) for r in rows)
    out = pygame.Surface((w, h))
    out.fill(KEY)
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != ".":
                out.fill(palette[ch], (i, j, 1, 1))
    out = pixel_art.upscale(out, scale)
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def streak(width, light, shade):
    """A streak of cloud (the DM20's wispy ones) at 1x: rows."""
    rows = []
    top = "." * (width // 4) + "L" * (width // 2) + "." * (width - width // 4 - width // 2)
    rows.append(top)
    rows.append("." + "L" * (width - 3) + "..")
    rows.append("..." + "S" * (width - 6) + "...")
    return rows


def puff(width, height):
    """A rounder cloud at 1x: rows of L (lit), B (body), S (shade)."""
    rows = []
    for j in range(height):
        row = []
        for i in range(width):
            # three overlapping blobs
            inside = False
            for cx, cy, r in ((width * 0.3, height * 0.62, height * 0.42), (width * 0.55, height * 0.42, height * 0.56),
                              (width * 0.78, height * 0.66, height * 0.36)):
                if ((i + 0.5 - cx) / (r * 1.25)) ** 2 + ((j + 0.5 - cy) / r) ** 2 <= 1:
                    inside = True
            if not inside or j >= height - 1 and i % 2:
                row.append(".")
            elif j >= height - 2:
                row.append("S")
            elif j <= height * 0.35:
                row.append("L")
            else:
                row.append("B")
        rows.append("".join(row))
    return rows


class PixelBackdrop:
    """A still picture painted at 1x once per screen (``paint``), scaled
    whole, and its movers drawn over it (``draw_movers``)."""

    #: The painted bases, kept for the session per screen (a picture and
    #: the layout ``paint`` noted: where the pennants, glints... are)
    _painted = {}

    def __init__(self, seed=1):
        self.seed = seed
        self._base_key = None
        self._base = None
        self._pictures = {}

    # -- the screen
    @staticmethod
    def scale():
        return max(1, int(runtime_globals.UI_SCALE))

    def canvas_size(self):
        s = self.scale()
        return -(-runtime_globals.SCREEN_WIDTH // s), -(-runtime_globals.SCREEN_HEIGHT // s)

    def base(self):
        """The still picture at the screen's size: painted at 1x once a
        screen (a Pi takes a tenth of a second or so: ``prepare`` it as the
        training is built), kept for the session."""
        s = self.scale()
        key = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, s)
        if self._base_key != key:
            painted_key = (type(self).__name__, self.seed) + key
            painted = PixelBackdrop._painted.get(painted_key)
            for name in self.__dict__.pop("_layout_keys", ()):
                self.__dict__.pop(name, None)
            if painted is None:
                before = set(self.__dict__)
                w, h = self.canvas_size()
                canvas = pygame.Surface((w, h))
                self.paint(canvas, w, h)
                picture = pixel_art.upscale(canvas, s)
                if pygame.display.get_surface() is not None:
                    picture = picture.convert()
                layout = {k: v for k, v in self.__dict__.items() if k not in before}
                if len(PixelBackdrop._painted) > 8:
                    PixelBackdrop._painted.clear()
                painted = PixelBackdrop._painted[painted_key] = (picture, layout)
            self._base, layout = painted
            self.__dict__.update(layout)
            self._layout_keys = tuple(layout)
            self._base_key = key
            self._pictures = {}
        return self._base

    def prepare(self):
        """Paint it now (the base and the movers' pictures), so the play's
        first frame does not."""
        surface = pygame.Surface((runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT))
        self.draw(surface)
        return self

    def picture(self, name, rows, palette):
        """A mover's picture, made once a screen: *rows* (or a function
        giving them, called only then) in *palette*."""
        found = self._pictures.get(name)
        if found is None:
            rows = rows() if callable(rows) else rows
            found = self._pictures[name] = keyed_picture(rows, palette, self.scale())
        return found

    # -- drawing
    def draw(self, surface):
        surface.blit(self.base(), (0, 0))
        t = pygame.time.get_ticks() / 1000.0 if animated_backgrounds() else 0.0
        w, h = self.canvas_size()
        self.draw_movers(surface, t, w, h, self.scale())

    def drift(self, x0, speed, t, width, w):
        """A mover's x (1x, whole pixels) drifting right at *speed* pixels a
        second from *x0*, round the screen."""
        span = w + width + 8
        return int((x0 + speed * t) % span) - width - 4

    def paint(self, canvas, w, h):
        raise NotImplementedError

    def draw_movers(self, surface, t, w, h, s):
        pass


# ======================================================================
# The Dummy: the DM20's Ver.1 background, its grassland
# ======================================================================
def mound(c, cx, base, half, height, colors):
    """A rounded hill on the horizon: its top a cosine bump *height* high
    and 2 x *half* wide about *cx*, standing on row *base*; *colors* (lit,
    body, shade), lit on its left slope."""
    lit, body, shade = colors
    for x in range(cx - half, cx + half + 1):
        k = (x - cx) / max(1, half)
        top = base - int(round(height * (0.5 + 0.5 * math.cos(k * math.pi))))
        if top >= base:
            continue
        c.fill(shade if k > 0.35 else body, (x, top, 1, base - top))
        c.fill(lit if k < 0.2 else body, (x, top, 1, 1 if k > -0.1 else 2))


class Grassland(PixelBackdrop):
    """The DM20's Ver.1 background in pixels (see the module docstring)."""

    #: Its colours, read off bg_ver1_day.png
    SKY = ((150, 166, 174), (128, 160, 172), (104, 158, 172), (86, 156, 172), (74, 154, 173))
    STREAK = ((184, 192, 190), (166, 180, 182), (142, 164, 168))        # lit, body, under
    CLOUD = {"L": (184, 192, 190), "B": (166, 180, 182), "S": (142, 164, 168)}
    RIDGE = (62, 128, 150)
    PURPLE = ((132, 116, 128), (112, 98, 112), (92, 82, 98))
    DARK = ((112, 104, 122), (94, 88, 108), (78, 74, 94))
    GREEN = ((98, 160, 76), (74, 134, 64), (58, 112, 60))
    FIELD = ((115, 166, 82), (104, 162, 88), (88, 160, 90), (76, 156, 90), (74, 150, 90), (86, 158, 104))
    TREE = ((98, 158, 96), (66, 126, 82), (50, 100, 72))
    TRUNK = (112, 88, 70)

    def paint(self, c, w, h):
        rng = random.Random(self.seed)
        horizon = int(h * 0.42)
        self.horizon = horizon
        bands(c, 0, horizon, self.SKY)
        # The long streaks of cloud sweeping up to the right, thick on the
        # left and thinning out: the picture's own sky
        lit, body, under = self.STREAK
        for x0, y0, length, rise, thick in ((-10, 0.34, 0.90, 0.24, 13), (int(w * 0.10), 0.52, 1.00, 0.34, 9),
                                            (int(w * 0.28), 0.17, 0.85, 0.13, 11), (-20, 0.68, 0.75, 0.24, 5),
                                            (int(w * 0.52), 0.62, 0.60, 0.20, 4)):
            span = int(w * length)
            for i in range(span):
                x = x0 + i
                if not 0 <= x < w:
                    continue
                k = i / max(1, span - 1)
                y = int(horizon * y0 - horizon * rise * k * (0.6 + 0.4 * k))
                t = max(1, int(round(thick * (1 - k) ** 0.7 * (0.35 + 0.65 * min(1.0, k * 6)))))
                if y + t < 0 or y >= horizon - 2:
                    continue
                c.fill(body, (x, max(0, y), 1, t))
                c.fill(lit, (x, max(0, y), 1, max(1, t // 2)))
                if t > 2 and (x + y) % 3:
                    c.fill(under, (x, y + t - 1, 1, 1))
        # A far ridge low on the horizon, then the three hills: a small
        # purple-grey one on the left, the green one, a darker one on the right
        for x in range(w):
            top = horizon - 2 - int(1.5 + 1.5 * math.sin(x * 0.05 + 0.4))
            c.fill(self.RIDGE, (x, top, 1, horizon - top))
        base = horizon + 1
        # The plain in bands, lighter where it meets the hills and again at
        # the very front
        bands(c, horizon, h, self.FIELD)
        mound(c, int(w * 0.30), base, int(w * 0.10), int(h * 0.045), self.PURPLE)
        mound(c, int(w * 0.80), base, int(w * 0.12), int(h * 0.070), self.DARK)
        mound(c, int(w * 0.56), base, int(w * 0.17), int(h * 0.085), self.GREEN)
        # The picture's trees dotted on the plain: teardrops on short trunks,
        # small by the hills, larger nearer (kept out of the pets' column and
        # off the target's patch)
        lit, body, shade = self.TREE
        spots = []
        count = max(9, w // 26)
        for k in range(count):
            tx = int((k + 0.5) * w / count) + rng.randint(-8, 8)
            depth = rng.choice((0.03, 0.06, 0.10, 0.16, 0.24, 0.33))
            spots.append((horizon + 6 + int((h - horizon) * depth), tx, depth))
        for ty, tx, depth in sorted(spots):
            if tx < 64 and depth >= 0.10:
                continue                                # the walls' ground
            halves = (0, 1, 1, 2, 2, 2, 1) if depth < 0.08 else ((0, 1, 2, 2, 3, 3, 3, 2, 1) if depth < 0.2
                                                               else (0, 1, 2, 3, 3, 4, 4, 4, 3, 2))
            top = ty - len(halves)
            c.fill(self.TRUNK, (tx, ty, 1, 2 if depth < 0.2 else 3))
            for j, half in enumerate(halves):
                c.fill(shade, (tx - half, top + j, 2 * half + 1, 1))
                c.fill(body, (tx - half, top + j, half + 1, 1))
            c.fill(lit, (tx - 1, top + 2, 1, max(1, len(halves) // 3)))
        # Tufts, sparse (the worn patch under the old single target is gone:
        # the Ver.20th's walls stand on the Digimon's lanes, 2026-11-10)
        for _ in range(int(w * 0.14)):
            x = rng.randrange(0, w)
            y = rng.randrange(horizon + 8, h - 2)
            c.fill(self.GREEN[2], (x, y, 1, 2))
            c.fill(self.GREEN[2], (x + 2, y, 1, 2))
            c.fill(self.FIELD[0], (x + 1, y + 1, 1, 1))

    def draw_movers(self, surface, t, w, h, s):
        # Two thin streaks drifting over the painted ones (a pixel every
        # half second or slower)
        for i, (x0, y, speed, width) in enumerate(((30, 0.07, 1.4, 54), (190, 0.22, 1.0, 38))):
            pic = self.picture(("streak", i), lambda: streak(width, None, None), self.CLOUD)
            x = self.drift(x0, speed, t, pic.get_width() // s, w)
            surface.blit(pic, (x * s, int(h * y) * s))


# ======================================================================
# Head to Head: the DM20's Ver.2 background, its desert
# ======================================================================
class Desert(PixelBackdrop):
    """The DM20's Ver.2 background in pixels (see the module docstring)."""

    #: Its colours, read off bg_ver2_day.png
    SKY = ((99, 162, 181), (99, 172, 189), (80, 164, 186), (66, 160, 183), (92, 170, 190), (116, 176, 194))
    DAPPLE = ((150, 186, 192), (128, 178, 190))
    CLOUD = {"L": (170, 198, 200), "B": (150, 186, 192), "S": (124, 172, 186)}
    ROCK = ((188, 140, 72), (160, 112, 82), (134, 98, 84), (112, 84, 80))     # lit, body, shade, deep
    SAND = ((176, 150, 96), (173, 156, 99), (173, 160, 99), (174, 164, 102), (181, 176, 115))
    STONE = ((150, 124, 90), (196, 176, 122))

    def paint(self, c, w, h):
        rng = random.Random(self.seed + 3)
        horizon = int(h * 0.44)
        self.horizon = horizon
        bands(c, 0, horizon, self.SKY)
        # The dappled cloud: short flecks in rows that widen toward the
        # horizon, thickest in the sky's middle
        for _ in range(int(w * 1.5)):
            fy = rng.random() ** 0.8
            y = int(horizon * (0.16 + 0.70 * fy))
            x = rng.randrange(-4, w)
            length = rng.randint(3, 6 + int(8 * fy))
            c.fill(self.DAPPLE[0] if rng.random() < 0.45 else self.DAPPLE[1], (x, y, length, 1))
            if rng.random() < 0.4:
                c.fill(self.DAPPLE[1], (x + 2, y + 1, max(1, length - 3), 1))
        # The sand in pale bands (the rock stands on it)
        bands(c, horizon, h, self.SAND)
        # The rock: the large mass on the left, standing well in front of
        # the horizon, a lower one at the right edge, the open sand between;
        # a lit cap, a face in two tones with ledges and cracks, a deep foot
        lit, body, shade, deep = self.ROCK

        def rock(x0, x1, rise, drop, phase, steep=0.08, tail=0.34):
            width = max(1, x1 - x0)
            cracks = {rng.randrange(x0, x1) for _ in range(max(2, width // 14))}
            ledges = sorted(rng.randrange(4, max(5, rise + drop - 3)) for _ in range(3))
            tops = []
            for x in range(x0, x1):
                k = (x - x0) / width
                edge = max(0.0, min(1.0, k / steep, (1 - k) / tail))
                lump = 0.80 + 0.13 * math.sin(k * 8 + phase) + 0.07 * math.sin(k * 27 + phase * 2)
                tops.append((horizon - int(round(rise * edge ** 0.55 * lump)),
                             horizon + int(round(drop * edge ** 0.35 * (0.85 + 0.15 * math.sin(k * 6 + phase))))))
            for i, x in enumerate(range(x0, x1)):
                if not 0 <= x < w:
                    continue
                top, foot = tops[i]
                if foot - top < 2:
                    continue
                rising = tops[max(0, i - 2)][0] - tops[min(len(tops) - 1, i + 2)][0]
                for y in range(top, foot):
                    depth = (y - top) / (foot - top)
                    if y - top < 2 + (rising > 0):
                        color = lit
                    elif depth > 0.86:
                        color = deep
                    elif (y - top) in ledges or (y - top - 1) in ledges and (x + y) % 3:
                        color = lit if (y - top) in ledges else shade
                    elif rising < 0 or depth > 0.55:
                        color = shade
                    else:
                        color = body
                    c.fill(color, (x, y, 1, 1))
                if x in cracks:
                    c.fill(deep, (x, top + 3, 1, max(1, (foot - top) * 2 // 3)))
                    c.fill(shade, (x + 1, top + 4, 1, max(1, (foot - top) // 2)))

        rock(int(w * 0.50), int(w * 0.66), int(h * 0.016), int(h * 0.010), 4.0, steep=0.3, tail=0.3)   # far, low
        rock(int(w * 0.70), w + int(w * 0.10), int(h * 0.050), int(h * 0.050), 2.2, steep=0.30, tail=0.12)
        rock(-int(w * 0.06), int(w * 0.44), int(h * 0.110), int(h * 0.085), 0.4)
        # A few stones and their lit tops, grains of darker sand
        for _ in range(int(w * 0.10)):
            x, y = rng.randrange(w), rng.randrange(horizon + int(h * 0.10), h - 2)
            c.fill(self.STONE[0], (x, y, rng.choice((2, 3, 4)), 1))
            c.fill(self.STONE[1], (x, y - 1, 2, 1))
        for _ in range(int(w * 0.16)):
            x, y = rng.randrange(w), rng.randrange(horizon + 4, h - 1)
            c.fill(self.SAND[0], (x, y, 1, 1))

    def draw_movers(self, surface, t, w, h, s):
        # Two small clouds drifting across the dappled sky
        for i, (x0, y, speed) in enumerate(((60, 0.05, 1.2), (230, 0.13, 0.8))):
            pic = self.picture(("puff", i), lambda: puff(30 - 8 * i, 6 - i), self.CLOUD)
            x = self.drift(x0, speed, t, pic.get_width() // s, w)
            surface.blit(pic, (x * s, int(h * y) * s))


# ======================================================================
# M.O.G.E.R.A.: the DMGZ's harbour
# ======================================================================
class Harbour(PixelBackdrop):
    SKY = ((132, 154, 180), (148, 168, 190), (164, 180, 198), (180, 192, 206), (196, 204, 212))
    CLOUD = {"L": (214, 220, 228), "B": (198, 206, 216), "S": (170, 182, 198)}
    FAR = ((150, 164, 182), (132, 148, 168), (164, 178, 194))           # body, shade, windows
    NEAR = ((104, 118, 138), (88, 100, 120), (126, 140, 160), (206, 196, 140))   # body, shade, windows, lit
    TANK = ((172, 178, 186), (146, 152, 162), (118, 124, 136))
    CRANE = ((176, 82, 66), (132, 58, 50))
    SEA = ((70, 104, 134), (60, 94, 126), (52, 84, 116))
    SEA_LIGHT = (108, 144, 172)
    GLINT = (210, 226, 238)
    QUAY = ((128, 132, 138), (118, 122, 128), (108, 112, 118), (100, 104, 110))
    JOINT = (92, 96, 102)
    PAINT = (206, 174, 52)
    BOLLARD = ((70, 74, 82), (110, 114, 122))
    LAMP = (232, 60, 44)

    def paint(self, c, w, h):
        rng = random.Random(self.seed + 2)
        sea_top = int(h * 0.40)
        quay_top = int(h * 0.50)
        self.sea = (sea_top, quay_top)
        bands(c, 0, sea_top, self.SKY)
        # The far skyline (the city across the water)
        body, shade, windows = self.FAR
        x = 0
        while x < w:
            bw = rng.randint(8, 18)
            bh = rng.randint(8, 30) if x > w * 0.3 else rng.randint(4, 12)
            c.fill(body, (x, sea_top - bh, bw, bh))
            c.fill(shade, (x + bw - 2, sea_top - bh, 2, bh))
            for wy in range(sea_top - bh + 3, sea_top - 2, 4):
                for wx in range(x + 2, x + bw - 3, 3):
                    if rng.random() < 0.5:
                        c.fill(windows, (wx, wy, 1, 1))
            x += bw + rng.randint(0, 3)
        # The refinery on the left: round tanks and two stacks
        top, mid, low = self.TANK
        for tx, r in ((int(w * 0.06), 9), (int(w * 0.17), 7), (int(w * 0.26), 10)):
            base = sea_top
            c.fill(mid, (tx - r, base - r - 2, 2 * r, r + 2))
            c.fill(top, (tx - r, base - r - 2, r // 2 + 1, r + 2))
            c.fill(low, (tx + r - 3, base - r - 2, 3, r + 2))
            for k in range(-r, r):
                dome = int(math.sqrt(max(0, r * r - k * k)) * 0.35)
                c.fill(top if k < 0 else mid, (tx + k, base - r - 2 - dome, 1, dome))
            c.fill(low, (tx - r, base - 6, 2 * r, 1))
        for sx, sh in ((int(w * 0.12), 38), (int(w * 0.21), 30)):
            c.fill(mid, (sx, sea_top - sh, 3, sh))
            c.fill(top, (sx, sea_top - sh, 1, sh))
            c.fill(low, (sx, sea_top - sh, 3, 2))
            for band_y in range(sea_top - sh + 4, sea_top, 8):
                c.fill(self.CRANE[0], (sx, band_y, 3, 2))
        # Nearer city blocks in the middle and right
        body, shade, windows, lit = self.NEAR
        x = int(w * 0.36)
        while x < w - 4:
            bw = rng.randint(10, 20)
            bh = rng.randint(14, 40)
            c.fill(body, (x, sea_top - bh, bw, bh))
            c.fill(shade, (x + bw - 3, sea_top - bh, 3, bh))
            c.fill(windows, (x, sea_top - bh, bw - 3, 1))
            for wy in range(sea_top - bh + 3, sea_top - 2, 4):
                for wx in range(x + 2, x + bw - 4, 3):
                    roll = rng.random()
                    if roll < 0.08:
                        c.fill(lit, (wx, wy, 1, 2))
                    elif roll < 0.55:
                        c.fill(windows, (wx, wy, 1, 2))
            x += bw + rng.randint(4, 12)
        # A harbour crane on the right
        cx = int(w * 0.80)
        red, dark = self.CRANE
        c.fill(dark, (cx, sea_top - 46, 3, 46))
        c.fill(red, (cx, sea_top - 46, 2, 46))
        for y in range(sea_top - 44, sea_top, 6):
            c.fill(dark, (cx - 1, y, 5, 1))
        c.fill(red, (cx - 22, sea_top - 46, 34, 2))
        c.fill(dark, (cx - 22, sea_top - 44, 34, 1))
        for k in range(0, 18):
            c.fill(dark, (cx - 20 + k, sea_top - 44 + (k // 3) % 2, 1, 1))
        c.fill(dark, (cx - 18, sea_top - 44, 1, 14))          # the cable
        c.fill(dark, (cx - 20, sea_top - 30, 5, 3))           # the hook block
        self.lamp_at = (cx, sea_top - 48)
        # The sea, in bands, streaks of light
        bands(c, sea_top, quay_top, self.SEA)
        for y in range(sea_top + 2, quay_top - 1, 3):
            for x in range((y * 7) % 13, w, 13):
                c.fill(self.SEA_LIGHT, (x, y, 4 + (x + y) % 3, 1))
        self.glints = [(rng.randrange(4, w - 6), rng.randrange(sea_top + 2, quay_top - 2)) for _ in range(max(4, w // 34))]
        # The quay: a concrete lip over its dark face (no hazard stripes:
        # M.O.G.E.R.A.'s counter lanes run here with their own), slabs,
        # bollards
        c.fill(self.JOINT, (0, quay_top, w, 1))
        c.fill(mix(self.QUAY[0], (255, 255, 255), 0.25), (0, quay_top + 1, w, 1))
        c.fill(self.QUAY[0], (0, quay_top + 2, w, 1))
        c.fill(self.JOINT, (0, quay_top + 3, w, 1))
        bands(c, quay_top + 4, h, self.QUAY)
        for x in range(int(w * 0.25), w, int(w * 0.25) or 60):
            c.fill(self.JOINT, (x, quay_top + 4, 1, h - quay_top - 4))
        for y in (quay_top + (h - quay_top) // 3, quay_top + 2 * (h - quay_top) // 3):
            c.fill(self.JOINT, (0, y, w, 1))
        # A faded painted line, stains, a drain
        line_y = min(h - 20, int(h * 0.66))            # under the counter's lower lane
        for x in range(4, w, 14):
            c.fill(mix(self.QUAY[1], self.PAINT, 0.3), (x, line_y, 8, 2))
        stain = mix(self.QUAY[2], self.JOINT, 0.6)
        for k in range(max(3, w // 60)):
            sx = rng.randrange(14, w - 20)
            sy = rng.randrange(quay_top + 22, h - 8)
            rx, ry = rng.randint(5, 9), rng.randint(2, 3)
            for y in range(-ry, ry + 1):
                for x in range(-rx, rx + 1):
                    d = (x / rx) ** 2 + (y / ry) ** 2
                    if d <= 0.8:
                        c.fill(stain, (sx + x, sy + y, 1, 1))
        gx, gy = int(w * 0.5) - 8, h - 14
        c.fill(self.JOINT, (gx, gy, 16, 6))
        for x in range(gx + 1, gx + 16, 2):
            c.fill(self.QUAY[3], (x, gy + 1, 1, 4))
        dark, light = self.BOLLARD
        for x in range(30, w, 70):
            c.fill(dark, (x, quay_top + 5, 5, 4))
            c.fill(light, (x, quay_top + 5, 5, 1))
            c.fill(dark, (x - 1, quay_top + 4, 7, 1))

    def draw_movers(self, surface, t, w, h, s):
        # Haze drifting
        for i, (x0, y, speed, width) in enumerate(((40, 0.08, 1.0, 50), (210, 0.18, 0.7, 36))):
            pic = self.picture(("streak", i), lambda: streak(width, None, None), self.CLOUD)
            x = self.drift(x0, speed, t, pic.get_width() // s, w)
            surface.blit(pic, (x * s, int(h * y) * s))
        # Glints on the water, each on for 0.6 s every 1.8 s, out of step
        for i, (gx, gy) in enumerate(self.glints):
            if ((t / 1.8) + i * 0.37) % 1.0 < 0.34:
                surface.fill(self.GLINT, (gx * s, gy * s, 2 * s, s))
        # The crane's lamp: a second on, a second off
        if int(t) % 2 == 0:
            x, y = self.lamp_at
            surface.fill(self.LAMP, (x * s, y * s, 2 * s, 2 * s))
