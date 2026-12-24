"""
Jokenpo's and Study's background (training only): the RakuRaku DinoKun's own
background (modules/DINOKUN/backgrounds/bg_dinokun.png) redrawn in pixels
(owner, 2026-11-10: a minigame's background is its module's own, redrawn,
with nothing in it that the picture lacks):

    Nursery    a pale teal field between two slate columns an eighth of the
               screen wide, paw prints down each column in turn orange and
               yellow; on the field, faint, the mascot's face: two round
               lobes side by side, a closed-eye smile in each

Jokenpo is every module's training, but it is the DinoKun's Game, so it plays
on the DinoKun's background whoever plays it. The picture is laid out in the
screen's middle square (``box``); on a wider screen the slate goes on to its
edges. Painted once per screen at 1x and kept (training.dm20_dmgz_backdrops.
PixelBackdrop); the paws walk slowly down their columns (Gameplay > Animated
BGs), one strip a column.
"""
import pygame

from training.dm20_dmgz_backdrops import PixelBackdrop
from ui import pixel_art

#: Its colours, read off bg_dinokun.png
FIELD = (164, 200, 184)
FACE = (140, 172, 146)
SLATE = (95, 128, 151)
PAWS = (((255, 150, 70), (255, 108, 0), (206, 76, 10)),        # lit, body, rim: orange
        ((255, 232, 120), (255, 204, 0), (214, 150, 0)))       # yellow
#: A paw print, two pixels a dot (its three toes over its pad)
PAW = (
    "....L....",
    "...LBS...",
    ".LL.S.LL.",
    ".BS...BS.",
    "..LLBBL..",
    ".LBBBBBS.",
    ".BBBBBBS.",
    "..BBBBS..",
    "...SSS...",
)
PAW_DOT = 2
#: The paws' spacing down a column (1x px, the picture's 16.5 of 96 at 240)
PAW_PITCH = 41
#: How fast they walk down (px a second; Animated BGs)
PAW_SPEED = 3.0


def box(w, h):
    """The play's square in the middle of a *w* x *h* screen (1x): its left,
    its top, its side (240, the screen's height at 1x; less only on a
    screen narrower than that)."""
    side = min(w, h, 240)
    return (w - side) // 2, (h - side) // 2, side


def column_width(side):
    """A slate column's width: an eighth of the square, as the picture has."""
    return side // 8


class Nursery(PixelBackdrop):
    """The DinoKun's background in pixels (see the module docstring)."""

    def paint(self, c, w, h):
        bx, by, side = box(w, h)
        col = column_width(side)
        c.fill(SLATE)
        c.fill(FIELD, (bx + col, 0, side - 2 * col, h))
        self.face(c, bx, by, side)

    @staticmethod
    def face(c, bx, by, side):
        """The mascot's face, faint: the outline of two overlapping round
        lobes (their inner arcs gone) and a closed-eye smile in each."""
        k = side / 96.0
        thick = max(2, int(round(1.6 * k)))
        layer = pygame.Surface(c.get_size())
        layer.fill((255, 0, 255))
        rx, ry = int(16 * k), int(20 * k)
        lobes = []
        for cx in (33.5, 63.5):
            rect = pygame.Rect(0, 0, 2 * rx, 2 * ry)
            rect.center = (bx + int(cx * k), by + int(45 * k))
            lobes.append(rect)
            pygame.draw.ellipse(layer, FACE, rect, thick)
        for rect in lobes:
            pygame.draw.ellipse(layer, (255, 0, 255), rect.inflate(-2 * thick, -2 * thick))
        for cx in (35.0, 59.5):
            arc = pygame.Rect(0, 0, int(12 * k), int(14 * k))
            arc.center = (bx + int(cx * k), by + int(47 * k))
            pygame.draw.arc(layer, FACE, arc, 0.15, 3.0, thick)
        layer.set_colorkey((255, 0, 255))
        c.blit(layer, (0, 0))

    def _strip(self, which, w, h, s):
        """A column's paws, a strip a pitch taller than the screen, at the
        screen's scale."""
        key = ("strip", which)
        found = self._pictures.get(key)
        if found is None:
            bx, by, side = box(w, h)
            col = column_width(side)
            pitch = int(PAW_PITCH * side / 240)
            tall = h + 2 * pitch
            strip = pygame.Surface((col, tall))
            strip.fill(SLATE)
            pw = len(PAW[0]) * PAW_DOT
            for n in range(tall // pitch + 1):
                lit, body, rim = PAWS[(n + which) % 2]
                paw = pixel_art.upscale(_paw(lit, body, rim), PAW_DOT)
                x = (col - pw) // 2 + (2 if (n + which) % 2 else -2)
                strip.blit(paw, (x, n * pitch + (pitch - paw.get_height()) // 2 - (7 if which else 0)))
            strip = pixel_art.upscale(strip, s)
            if pygame.display.get_surface() is not None:
                strip = strip.convert()
            found = self._pictures[key] = (strip, pitch)
        return found

    def draw_movers(self, surface, t, w, h, s):
        bx, by, side = box(w, h)
        col = column_width(side)
        for which, x in ((0, bx), (1, bx + side - col)):
            strip, pitch = self._strip(which, w, h, s)
            y = int(t * PAW_SPEED) % (2 * pitch) - 2 * pitch
            surface.blit(strip, (x * s, y * s))


def _paw(lit, body, rim):
    out = pygame.Surface((len(PAW[0]), len(PAW)))
    out.fill((255, 0, 255))
    colours = {"L": lit, "B": body, "S": rim}
    for j, row in enumerate(PAW):
        for i, ch in enumerate(row):
            if ch != ".":
                out.fill(colours[ch], (i, j, 1, 1))
    out.set_colorkey((255, 0, 255))
    return out
