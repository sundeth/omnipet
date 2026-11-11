"""
Classic Shuffle's background (training only; owner, 2026-11-10: a minigame's
background is one of its module's own backgrounds redrawn in pixels, its
landscape and its colours, with nothing built into it that the picture
lacks):

    Clearing    the Digital Monster Color's Ver.3 background
                (modules/DMC/backgrounds/bg_ver3_day.png): a blue sky paling
                upward with thin white streaks of cloud, a strip of sea on
                the horizon, leafy trees standing left and right of a gap,
                their crowns teal with yellow-green tops, and a meadow in
                pale green bands with a few yellow-green bushes

The DMC's Ver.1 and Ver.2 backgrounds are the pictures the Ver.20th's has too
(the Dummy's grassland, Head to Head's desert), so this one is the next of its
own. Painted once per screen at 1x and kept (training.dm20_dmgz_backdrops.
PixelBackdrop); two thin streaks of cloud drift over it, a pixel every second
or so (Gameplay > Animated BGs). The play's band is kept quiet: the trees
stand on the horizon above the lanes' ground, the bushes are few and small
and away from the targets' and the Digimon's columns.
"""
import math
import random

from training.dm20_dmgz_backdrops import PixelBackdrop, bands, streak


class Clearing(PixelBackdrop):
    """The DMC's Ver.3 background in pixels (see the module docstring)."""

    #: Its colours, read off bg_ver3_day.png
    SKY = ((140, 202, 214), (132, 196, 214), (123, 192, 212), (107, 188, 212), (90, 186, 214), (82, 182, 212),
           (96, 188, 214), (112, 192, 214))
    WISP = ((206, 214, 212), (182, 208, 212), (150, 200, 212))          # lit, body, under
    CLOUD = {"L": (206, 214, 212), "B": (182, 208, 212), "S": (150, 200, 212)}
    HAZE = ((189, 206, 206), (148, 194, 208))
    SEA = ((90, 158, 189), (74, 138, 181))
    CROWN = ((148, 194, 99), (74, 178, 140), (74, 154, 148), (66, 132, 140))    # top light, lit, body, shade
    TRUNK = ((82, 134, 173), (70, 108, 150))
    MEADOW = ((107, 186, 140), (107, 188, 120), (115, 186, 123), (123, 188, 126), (140, 192, 134),
              (156, 198, 150), (162, 198, 156))
    TUFT = ((99, 178, 118), (132, 192, 128))
    BUSH = ((173, 206, 99), (148, 194, 107), (99, 170, 124))

    def paint(self, c, w, h):
        rng = random.Random(self.seed)
        horizon = int(h * 0.54)
        self.horizon = horizon
        bands(c, 0, horizon, self.SKY)
        # Thin streaks of cloud, the picture's: long, faint, a little higher
        # at their right ends
        lit, body, under = self.WISP
        for fx, fy, length, thick in ((0.02, 0.07, 0.46, 3), (0.30, 0.16, 0.30, 2), (0.62, 0.05, 0.34, 2),
                                      (0.10, 0.27, 0.26, 2), (0.56, 0.30, 0.40, 3)):
            span = int(w * length)
            for i in range(span):
                x = int(w * fx) + i
                if not 0 <= x < w:
                    continue
                k = i / max(1, span - 1)
                t = max(1, int(round(thick * math.sin(k * math.pi) ** 0.6)))
                y = int(horizon * fy - 3 * k)
                c.fill(body, (x, y, 1, t))
                if (x + y) % 3:
                    c.fill(lit, (x, y, 1, max(1, t - 1)))
                if t > 1 and x % 2:
                    c.fill(under, (x, y + t, 1, 1))
        # The pale bank of cloud lying on the horizon, then the sea under it
        bank = max(4, h // 26)
        bands(c, horizon - bank - 5, horizon - 5, self.HAZE)
        c.fill(self.SEA[0], (0, horizon - 5, w, 3))
        c.fill(self.SEA[1], (0, horizon - 2, w, 2))
        # The meadow in bands, paler toward the front
        bands(c, horizon, h, self.MEADOW)
        # The trees: a group each side of the gap, the nearer ones taller
        groups = (
            ((0.02, 0.50, 20), (0.11, 0.62, 24), (0.20, 0.44, 18), (0.28, 0.36, 15)),
            ((0.98, 0.72, 26), (0.88, 0.58, 22), (0.78, 0.42, 17), (0.70, 0.30, 13)),
        )
        for group in groups:
            for fx, tall, half in sorted(group, key=lambda tree: tree[1]):
                self.tree(c, rng, int(w * 0.5 + (fx - 0.5) * min(w, h * 1.6)), horizon + 3,
                          int(horizon * tall), max(8, int(half * h / 240)))
        # Tufts, sparse, and the picture's few bushes (off the targets' and
        # the Digimon's columns)
        for _ in range(int(w * 0.16)):
            x = rng.randrange(0, w)
            y = rng.randrange(horizon + 8, h - 2)
            c.fill(self.TUFT[0], (x, y, 1, 2))
            c.fill(self.TUFT[0], (x + 2, y, 1, 2))
            c.fill(self.TUFT[1], (x + 1, y + 1, 1, 1))
        for fx, fy, size in ((0.30, 0.16, 7), (0.60, 0.52, 9), (0.42, 0.82, 6)):
            self.bush(c, rng, int(w * fx), horizon + int((h - horizon) * fy), size)

    def tree(self, c, rng, x, foot, height, half):
        """A leafy tree standing at (*x*, *foot*): a thin trunk and a crown
        of three clumps, lit from the top left."""
        top_light, lit, body, shade = self.CROWN
        trunk, trunk_dark = self.TRUNK
        crown = int(height * 0.72)
        c.fill(trunk, (x - 1, foot - height + crown // 2, 2, height - crown // 2))
        c.fill(trunk_dark, (x, foot - height + crown // 2, 1, height - crown // 2))
        clumps = ((0, 0.34, 1.0, 0.36), (-0.55, 0.62, 0.72, 0.30), (0.55, 0.66, 0.70, 0.28), (0.0, 0.84, 0.86, 0.22))
        top = foot - height
        for dx, dy, rx, ry in clumps:
            cx, cy = x + int(dx * half), top + int(dy * crown)
            a, b = max(3, int(rx * half)), max(3, int(ry * crown))
            for j in range(-b, b + 1):
                reach = int(a * math.sqrt(max(0.0, 1 - (j / b) ** 2)))
                for i in range(-reach, reach + 1):
                    edge = (i / a) ** 2 + (j / b) ** 2
                    if edge > 0.8 and rng.random() < 0.45:
                        continue                        # a leafy edge
                    side = i / a + j / b
                    if side < -0.75 and rng.random() < 0.7:
                        color = top_light
                    elif side < -0.1:
                        color = lit
                    elif side < 0.7:
                        color = body
                    else:
                        color = shade
                    c.fill(color, (cx + i, cy + j, 1, 1))

    def bush(self, c, rng, x, y, size):
        """One of the meadow's bushes: a low mound of yellow-green leaves."""
        light, body, shade = self.BUSH
        for j in range(size):
            reach = int(size * 1.4 * math.sin((j + 1) / (size + 1) * math.pi / 2))
            for i in range(-reach, reach + 1):
                if abs(i) > reach - 2 and rng.random() < 0.5:
                    continue
                color = light if (j < size // 2 and i < reach // 3) else (shade if j >= size - 2 else body)
                c.fill(color, (x + i, y - size + j, 1, 1))

    def draw_movers(self, surface, t, w, h, s):
        # Two thin streaks drifting over the painted ones
        for i, (x0, y, speed, width) in enumerate(((40, 0.11, 1.2, 46), (170, 0.21, 0.8, 34))):
            pic = self.picture(("streak", i), lambda: streak(width, None, None), self.CLOUD)
            x = self.drift(x0, speed, t, pic.get_width() // s, w)
            surface.blit(pic, (x * s, int(h * y) * s))
