"""
The Twin training's background (training only; never drawn in a battle):

    Beach    the TWIN module's one background, its day
             (modules/TWIN/backgrounds/bg_twin_day.png), redrawn in pixels:
             a deep blue sky paling to the horizon, wisps of cloud, the low
             sun's cream glow at the left over a thin turquoise sea, the
             flat-topped rock on the horizon at the right, pale sand with
             patches of scrub, and the grass of the foreground

Nothing is built into it that the picture lacks (owner, 2026-11-10: a
minigame's background is one of its module's own, its landscape and its
colours). Painted once a screen at 1x and scaled whole
(training.dm20_dmgz_backdrops.PixelBackdrop): a frame is one full-screen blit
and a few small keyed ones (two wisps drifting a pixel at a time, the sun's
glints on the sea, each look held 0.8 s), still with Gameplay > Animated BGs
off. The sand, where the pets stand and the shots fly, is kept flat and quiet.
"""
import random

from training.dm20_dmgz_backdrops import PixelBackdrop, bands


class Beach(PixelBackdrop):
    """The Twin's beach in pixels (see the module docstring)."""

    #: Its colours, read off bg_twin_day.png
    SKY = ((45, 132, 220), (52, 139, 224), (62, 146, 228), (77, 156, 229), (98, 168, 230), (126, 178, 226))
    GLOW = ((255, 246, 170), (254, 228, 160), (238, 212, 178), (206, 200, 196))
    WISP = {"L": (226, 226, 226), "B": (188, 204, 222), "S": (150, 182, 220)}
    SEA = ((21, 146, 201), (62, 170, 201), (129, 204, 207))
    GLINT = (255, 246, 190)
    ROCK = ((237, 190, 124), (220, 170, 116), (192, 150, 122))
    ROCK_SHADE = ((126, 130, 152), (93, 99, 128))
    ROCK_FOOT = (108, 128, 96)
    SAND = ((255, 228, 172), (252, 220, 164), (247, 214, 160), (240, 206, 152))
    SAND_DARK = (222, 198, 146)
    SCRUB = ((176, 180, 126), (156, 164, 118))
    GRASS = ((112, 150, 92), (96, 138, 84), (82, 124, 78), (68, 110, 76), (58, 98, 74))
    TUFT, TUFT_LIGHT = (44, 80, 66), (140, 166, 84)
    PATCH = (190, 170, 128)
    #: The meadow's ragged upper edge: how far each column starts below it
    EDGE = (1, 1, 0, 0, 0, 1, 2, 2, 1, 1, 1, 0, 0, 1, 1, 2, 1, 0, 0, 0, 0, 1, 2)

    def paint(self, c, w, h):
        rng = random.Random(self.seed)
        horizon = int(h * 0.45)
        shore = horizon + max(3, int(h * 0.035))
        meadow = int(h * 0.74)
        self.horizon, self.shore, self.meadow = horizon, shore, meadow
        sun_x = int(w * 0.17)
        self.sun_x = sun_x
        bands(c, 0, horizon, self.SKY)
        # The low sun's glow: flat lenses of cream on the horizon, the
        # widest the palest
        for k, (rx, ry) in enumerate(((0.50, 0.105), (0.38, 0.08), (0.26, 0.055), (0.15, 0.032))):
            color = self.GLOW[len(self.GLOW) - 1 - k]
            half_w, half_h = int(w * rx), max(2, int(h * ry))
            for y in range(horizon - half_h, horizon):
                k_y = (horizon - y) / half_h
                half = int(half_w * (1 - k_y * k_y) ** 0.5)
                c.fill(color, (max(0, sun_x - half), y, max(0, min(w, sun_x + half) - max(0, sun_x - half)), 1))
        # Wisps of cloud, still ones: up at the right and over the glow
        for fx, fy, length in ((0.80, 0.07, 30), (0.66, 0.15, 22), (0.92, 0.20, 18), (0.06, 0.11, 26),
                               (0.30, 0.19, 20), (0.86, 0.30, 24)):
            x0, y0 = int(w * fx), int(horizon * fy * 2.2)
            for i in range(length):
                x = x0 + i - length // 2
                y = y0 - (i * 3) // length
                if 0 <= x < w and 0 <= y < horizon - 3:
                    c.fill(self.WISP["B"], (x, y, 1, 2 if length // 5 < i < length - length // 5 else 1))
                    if i % 3 and length // 4 < i < length - length // 4:
                        c.fill(self.WISP["L"], (x, y - 1, 1, 1))
        # The sea: a thin band, deep at the left, the sun's road on it
        for y in range(horizon, shore):
            for x in range(w):
                k = x / max(1, w - 1)
                tone = 0 if k < 0.10 else (1 if k < 0.30 else 2)
                c.fill(self.SEA[tone], (x, y, 1, 1))
        for y in range(horizon, shore):
            half = 2 + (y - horizon) * 2
            for x in range(sun_x - half, sun_x + half + 1):
                if 0 <= x < w and (y - horizon) % 2 == 0:       # glints in lines, not a checker
                    c.fill(self.GLINT, (x, y, 1, 1))
        # The sand, in pale bands, and its patches of scrub and shade
        bands(c, shore, meadow, self.SAND)
        for _ in range(max(6, w // 26)):
            x, y = rng.randrange(w), rng.randrange(shore + 3, meadow - 4)
            length = rng.randint(8, 22)
            color = self.SCRUB[rng.randrange(2)] if rng.random() < 0.45 else self.SAND_DARK
            c.fill(color, (x, y, length, 1))
            c.fill(color, (x + 2, y + 1, max(2, length - 6), 1))
        # The rock on the horizon: a flat top, lit on the left, in shade on
        # the right, scrub at its foot
        left, right = int(w * 0.66), int(w * 0.97)
        top = horizon - max(8, int(h * 0.11))
        span = max(1, right - left)
        for x in range(left, min(w, right)):
            k = (x - left) / span
            # its outline: up steeply, a top that sags in the middle, down
            if k < 0.12:
                rise = k / 0.12
            elif k > 0.86:
                rise = (1 - k) / 0.14
            else:
                rise = 1 - 0.16 * (1 - abs(k - 0.5) * 2) - (0.10 if 0.40 < k < 0.52 else 0)
            y = horizon - int((horizon - top) * max(0.0, rise))
            if y >= horizon:
                continue
            shade = k > 0.62 or 0.40 < k < 0.47
            body = self.ROCK_SHADE[0] if shade else self.ROCK[1]
            c.fill(body, (x, y, 1, horizon - y))
            c.fill(self.ROCK_SHADE[1] if shade else self.ROCK[0], (x, y, 1, max(1, (horizon - y) // 4)))
            if not shade and (x * 7 + y) % 5 == 0:
                c.fill(self.ROCK[2], (x, y + (horizon - y) // 2, 1, 2))
            c.fill(self.ROCK_FOOT, (x, horizon - 1, 1, 1))
        # The grass of the foreground: a ragged edge, bands, tufts, bare patches
        for x in range(w):
            edge = meadow + self.EDGE[x % len(self.EDGE)]
            c.fill(self.GRASS[0], (x, edge, 1, max(0, meadow + 3 - edge)))
        bands(c, meadow + 3, h, self.GRASS)
        for _ in range(max(30, w * (h - meadow) // 70)):
            x, y = rng.randrange(w), rng.randrange(meadow + 3, h)
            roll = rng.random()
            if roll < 0.55:
                c.fill(self.TUFT, (x, y, 2, 1))
                c.fill(self.TUFT, (x + 1, y - 1, 1, 1))
            elif roll < 0.85:
                c.fill(self.TUFT_LIGHT, (x, y, 2, 1))
            else:
                c.fill(self.PATCH, (x, y, rng.randint(3, 6), 1))

    #: The drifting wisps: (start x as a fraction of the screen, y as a
    #: fraction of the sky, length, pixels a second)
    DRIFTERS = ((0.20, 0.34, 34, 1.6), (0.62, 0.52, 26, 1.1))

    @staticmethod
    def _wisp(length):
        rows = ["." * (length // 4) + "L" * (length // 2) + "." * (length - length // 4 - length // 2),
                "B" * length,
                "..." + "S" * (length - 6) + "..."]
        return rows

    def draw_movers(self, surface, t, w, h, s):
        horizon = self.horizon
        for k, (fx, fy, length, speed) in enumerate(self.DRIFTERS):
            wisp = self.picture(("wisp", k), lambda n=length: self._wisp(n), self.WISP)
            x = self.drift(int(w * fx), speed, t, length, w)
            surface.blit(wisp, (x * s, int(horizon * fy) * s))
        # The sun's road on the sea: two glints taking turns, 0.8 s each
        if t > 0:
            turn = int(t / 0.8) % 2
            y = horizon + 1 + turn
            for dx in ((-3, 4) if turn else (-6, 1, 7)):
                surface.fill(self.GLINT, ((self.sun_x + dx) * s, y * s, 2 * s, s))
