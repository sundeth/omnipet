"""
Evolution cutscene: the evolving forms
======================================

A form's sprite is rebuilt for each layout on its own dot grid. The Dot and
Color libraries draw 16 x 16 dots at 3x and the HD library is 1x, so the dot
size is measured (`dot_size`) and every picture of the form is drawn at a
whole number of screen pixels per dot: crisp at any render resolution.

Everything drawn every frame is colour-keyed and RLE-encoded, or drawn with
fills and lines: the Pi Zero 2W's pygame has no NEON blitters, so per-pixel
alpha is what costs frames there (`utils.pygame_utils.rle_accelerate`).
"""
import colorsys
from collections import Counter

import pygame

#: Alpha from which a sprite pixel is drawn (the device art is 1-bit).
ALPHA_CUT = 128
#: A form breaks into at most about this many cells across for the dot
#: effects: a 16-dot sprite into its dots, an HD one into 3 x 3 blocks.
CELLS_ACROSS = 18


def dot_size(surface):
    """Source pixels per dot of the art: 3 for the Dot and Color libraries,
    1 for HD art (2 is checked too)."""
    w, h = surface.get_size()
    reference = _clean_bytes(surface)
    for block in (3, 2):
        if w % block or h % block:
            continue
        small = pygame.transform.scale(surface, (w // block, h // block))
        if _clean_bytes(pygame.transform.scale(small, (w, h))) == reference:
            return block
    return 1


def _clean_bytes(surface):
    """The pixels as RGBA bytes, the colour under transparent ones cleared."""
    clean = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    clean.blit(surface, (0, 0))
    return pygame.image.tostring(clean, "RGBA")


def display_format(surface):
    """*surface* in the display's pixel format (blits fastest), when there is
    a display to convert to."""
    try:
        return surface.convert()
    except pygame.error:
        return surface


def placeholder_frame():
    """A plain egg shape for a form whose sprites are missing."""
    surface = pygame.Surface((48, 48), pygame.SRCALPHA)
    pygame.draw.ellipse(surface, (225, 225, 225), (9, 6, 30, 39))
    return surface


#: Hue families a form's colours are summed in (`HeroSprite.own_colour`).
HUE_FAMILIES = 24


def _hue_gap(a, b):
    """Degrees between the hues of colours *a* and *b*."""
    gap = abs(colorsys.rgb_to_hsv(*(c / 255 for c in a))[0]
              - colorsys.rgb_to_hsv(*(c / 255 for c in b))[0]) * 360
    return min(gap, 360 - gap)


def _free_key(colours):
    """A colour key the art never uses."""
    key = (255, 0, 255)
    while key in colours:
        key = (key[0], key[1] + 1, key[2])
    return key


class HeroSprite:
    """One form of the evolving Digimon (or an item), on its own dot grid.

    ``frames`` are the form's native sprite frames: 0 and 1 its idle
    animation, 2 and 3 its happy and angry ones (the reveal), or an egg's
    2 (hatching) when given.
    *mirror* turns it to face right (the device art faces left). After
    `build`, ``frames`` holds them at ``scale`` screen pixels per dot, and
    ``cells`` lists the blocks the dot effects move: ``(col, row, colour,
    on_edge)`` on a grid of ``cell`` dots.
    """

    def __init__(self, name, frames, mirror=False):
        self.name = name or ""
        self.mirror = mirror
        frames = [f for f in (frames or []) if f is not None][:4] or [placeholder_frame()]
        self.dot = dot_size(frames[0])
        w, h = frames[0].get_size()
        self.grid = (max(1, w // self.dot), max(1, h // self.dot))
        self.pixels = [self._read(f) for f in frames]
        self.key = _free_key({rgb for pixels in self.pixels for rgb in pixels.values()})
        self.cell = max(1, -(-max(self.grid) // CELLS_ACROSS))
        self.cells = self._cells(self.pixels[0])
        self.scale = 0
        self.size = (0, 0)
        self.cell_px = 0
        self.frames = []
        self._pictures = {}

    def _read(self, frame):
        """The opaque dots of *frame*: {(x, y): (r, g, b)}."""
        if frame.get_size() != self.grid:
            frame = pygame.transform.scale(frame, self.grid)
        if self.mirror:
            frame = pygame.transform.flip(frame, True, False)
        dots = {}
        gw, gh = self.grid
        for y in range(gh):
            for x in range(gw):
                r, g, b, a = frame.get_at((x, y))
                if a >= ALPHA_CUT:
                    dots[(x, y)] = (r, g, b)
        return dots

    def _cells(self, pixels):
        """The art in blocks of ``cell`` dots; a block counts when a third of
        it is drawn, in its commonest colour."""
        size = self.cell
        found = {}
        for (x, y), rgb in pixels.items():
            found.setdefault((x // size, y // size), []).append(rgb)
        need = max(1, size * size // 3)
        filled = {pos: Counter(colours).most_common(1)[0][0]
                  for pos, colours in found.items() if len(colours) >= need}
        cells = []
        for (col, row), rgb in sorted(filled.items(), key=lambda item: (item[0][1], item[0][0])):
            edge = any((col + dx, row + dy) not in filled
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            cells.append((col, row, rgb, edge))
        return cells

    def colour(self, avoid=None):
        """The form's colour for the cutscene: `own_colour`, else its most
        telling detail (a black Botamon's yellow eyes), else cyan."""
        return self.own_colour(avoid) or self.detail_colour() or (90, 200, 255)

    def detail_colour(self):
        """The most telling single colour: frequent, bright and saturated
        (small bright details can win: the fallback)."""
        best, best_score = None, 0.0
        for rgb, count in Counter(self.pixels[0].values()).items():
            high, low = max(rgb), min(rgb)
            if high < 70:
                continue
            score = count * (0.2 + (high - low) / high) * high / 255
            if score > best_score:
                best, best_score = rgb, score
        return best

    def own_colour(self, avoid=None):
        """The form's own colour: its pixels summed by hue family (24 of 15
        degrees, each with half its neighbours), so the body outweighs a few
        bright details; in the winning family, the colour with the most
        count x brightness. Greys, whites and colours too dark to read are
        left out. None when under a tenth of the form is colourful (Botamon
        is black). With *avoid*, a family whose colour is at least 50
        degrees of hue from it, when one has at least a third of the
        winner's pixels (a jogress partner's orb must not match the other's).
        """
        counts = Counter(self.pixels[0].values())
        total = sum(counts.values())
        families = [Counter() for _ in range(HUE_FAMILIES)]
        for rgb, count in counts.items():
            hue, saturation, value = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
            if value * 255 >= 70 and saturation >= 0.2:
                families[int(hue * HUE_FAMILIES) % HUE_FAMILIES][rgb] += count
        size = [sum(f.values()) for f in families]
        smooth = [size[f] + 0.5 * (size[f - 1] + size[(f + 1) % HUE_FAMILIES])
                  for f in range(HUE_FAMILIES)]
        order = sorted(range(HUE_FAMILIES), key=lambda f: smooth[f], reverse=True)
        best = order[0]
        if not total or smooth[best] <= 0 or smooth[best] < 0.1 * total:
            return None

        def colour(f):
            near = families[f - 1] + families[f] + families[(f + 1) % HUE_FAMILIES]
            return max(near, key=lambda rgb: near[rgb] * max(rgb))

        if avoid is not None:
            for f in order:
                if smooth[f] < smooth[best] / 3:
                    break
                if _hue_gap(colour(f), avoid) >= 50:
                    return colour(f)
        return colour(best)

    # ------------------------------------------------------------------
    # Pictures at a scale
    # ------------------------------------------------------------------

    def build(self, scale):
        """Draw the form at *scale* screen pixels per dot (kept until the
        scale changes)."""
        scale = max(1, int(scale))
        if scale == self.scale:
            return
        self.scale = scale
        self.size = (self.grid[0] * scale, self.grid[1] * scale)
        self.cell_px = self.cell * scale
        self._pictures = {}
        self.frames = [self._paint(pixels) for pixels in self.pixels]

    def _paint(self, pixels, colour=None):
        small = display_format(pygame.Surface(self.grid))
        small.fill(self.key)
        for pos, rgb in pixels.items():
            small.set_at(pos, colour or rgb)
        picture = pygame.transform.scale(small, self.size)
        picture.set_colorkey(self.key, pygame.RLEACCEL)
        return picture

    def silhouette(self, colour):
        """The form filled with one colour (a fixed set of colours: each one
        is kept)."""
        key = ("silhouette", colour)
        picture = self._pictures.get(key)
        if picture is None:
            picture = self._pictures[key] = self._paint(self.pixels[0], colour)
        return picture

    def shaded(self, amount):
        """The form darkened *amount* (0-1) toward black, in tenths: each
        step is painted once and kept (nothing is blended per frame)."""
        step = max(0, min(10, round(amount * 10)))
        key = ("shaded", step)
        picture = self._pictures.get(key)
        if picture is None:
            dark = {pos: tuple(int(c * (10 - step) / 10) for c in rgb) for pos, rgb in self.pixels[0].items()}
            picture = self._pictures[key] = self._paint(dark)
        return picture

    @property
    def wire_width(self):
        return max(1, self.cell_px // 5)

    def cell_rect(self, col, row, origin):
        """Where cell (col, row) sits when the form's top-left is *origin*."""
        size = self.cell_px
        return pygame.Rect(origin[0] + col * size, origin[1] + row * size, size, size)

    def draw_wire_cell(self, surface, rect, colour):
        """One cell of the wireframe: its outline, sharing edges with its
        neighbours (DW1's wireframe body, on the dot grid)."""
        line = self.wire_width
        pygame.draw.rect(surface, colour, (rect.x, rect.y, rect.w + line, rect.h + line), line)

    def wire(self, colour, edge_colour):
        """The whole wireframe, the outer cells in *edge_colour*."""
        key = ("wire", colour, edge_colour)
        picture = self._pictures.get(key)
        if picture is None:
            picture = display_format(pygame.Surface(self.size))
            picture.fill(self.key)
            for col, row, _rgb, on_edge in self.cells:
                self.draw_wire_cell(picture, self.cell_rect(col, row, (0, 0)),
                                    edge_colour if on_edge else colour)
            picture.set_colorkey(self.key, pygame.RLEACCEL)
            self._pictures[key] = picture
        return picture
