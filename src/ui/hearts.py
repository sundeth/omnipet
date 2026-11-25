"""
Hearts past the last one (owner, 2026-11-24): on a module that shows its
stomach as a number (the iC: hunger 4-15 behind four hearts) the hearts fill
again, a round in a new colour: red (the art itself), then yellow, blue,
green, purple. ``core.pet_stats.layered_heart_fill`` says which heart is in
which round ("full", "full+1", ...); this module colours a heart sprite for
its round.

The colour is a hue turn of the red heart, its shading (each pixel's
saturation and value) kept, so every round has the art's own highlights and
shadows; whole pixels, no resampling. Used by the Status board and the
PetSelector's hearts row; the main screen can use ``sprite_for`` too.
"""
import pygame

from core.pet_stats import LAYER_MARK

#: The hue (degrees) of each round past the first: yellow, blue, green,
#: purple; a round beyond them takes the last
LAYER_HUES = (52, 214, 128, 285)

_cache = {}


def split(kind):
    """("full", 2) for "full+2"; (kind, 0) otherwise."""
    if isinstance(kind, str) and kind.startswith(LAYER_MARK):
        try:
            return "full", max(0, int(kind[len(LAYER_MARK):]))
        except ValueError:
            return "full", 0
    return kind, 0


def layered(sprite, layer):
    """*sprite* (a red heart) turned to round *layer*'s colour (1 yellow, 2
    blue, ...); itself for 0 or None. Cached by the sprite."""
    if sprite is None or not layer:
        return sprite
    key = (id(sprite), layer)
    hit = _cache.get(key)
    if hit is not None and hit[0] is sprite:
        return hit[1]
    hue = LAYER_HUES[min(layer, len(LAYER_HUES)) - 1]
    out = sprite.copy()
    for y in range(out.get_height()):
        for x in range(out.get_width()):
            c = out.get_at((x, y))
            if not c.a:
                continue
            h, s, v, a = c.hsva
            if s < 8:                   # greys (an outline) stay
                continue
            turned = pygame.Color(0, 0, 0)
            turned.hsva = (hue, s, v, a)
            out.set_at((x, y), turned)
    if len(_cache) > 256:
        _cache.clear()
    _cache[key] = (sprite, out)
    return out


def sprite_for(kind, sprites):
    """The picture of heart *kind* from *sprites* ({"full", "half", "empty"}),
    a layered one coloured; None when *sprites* has none."""
    base, layer = split(kind)
    return layered(sprites.get(base), layer)
