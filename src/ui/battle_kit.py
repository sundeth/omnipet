"""
Battle kit - what the Battle scene's reworked views draw with (UI rework 3.0).

The helpers lived as private functions of scenes/battle_views/
battle_tabs_view.py and six battle views imported them from there; they moved
here on 2026-11-24 (the UI audit, code_audit.md). Everything draws at 1x on a
view's canvas, which is scaled whole.

    fonts()                 the title and text fonts at their 1x size
    text(s, color, big)     one line in either font
    title(surface, ...)     a word with its dark drop shadow
    clip(s, room, big)      *s* cut with ".." to *room* pixels
    mix(a, b, t)            a colour *t* of the way from *a* to *b*
    plate_colors(palette)   the reworked menus' plate colours (MinigameGrid's)
    picture(size, paint)    a transparent surface painted by *paint*
    sprite_crop(name, box)  a base sprite cropped to its visible pixels
"""
import pygame

from ui import pixel_art
from ui.scene_palette import dim
from ui.ui_constants import TEXT_FONT, TITLE_FONT
from utils.asset_utils import base_font

GOLD = (255, 214, 92)
WHITE = (255, 255, 255)
SHADOW = (20, 10, 16)
KEY = (255, 0, 255)


def fonts():
    """(title font, text font) at the 1x size."""
    return base_font(TITLE_FONT, 16), base_font(TEXT_FONT, 16)


def text(string, color, big=False):
    font = fonts()[0 if big else 1]
    return font.render(string, False, color)


def title(surface, word, pos, color, big=True):
    """A word with its dark drop shadow, as the mockup's titles."""
    surface.blit(text(word, SHADOW, big), (pos[0] + 1, pos[1] + 1))
    surface.blit(text(word, color, big), pos)


def clip(string, room, big=False):
    """*string* as it fits *room* pixels in its font: whole, or cut at the end
    with ".." (never mid-glyph at a panel's edge)."""
    font = fonts()[0 if big else 1]
    if font.size(string)[0] <= room:
        return string
    while string and font.size(string.rstrip() + "..")[0] > room:
        string = string[:-1]
    return string.rstrip() + ".." if string else ""


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a[:3], b[:3]))


def plate_colors(palette, lit=False, line=None, fill=None):
    """The reworked menus' plate colours (MinigameGrid's tiles)."""
    line = line or (palette["highlight"] if lit else palette["line"])
    fill = fill or (dim(palette["panel"], 0.3, palette["panel_shadow"]) if lit else palette["panel_shadow"])
    return (line, palette["panel_light"] if lit else palette["panel"], fill,
            dim(palette["panel_shadow"], 0.45, (0, 0, 0)))


def picture(size, paint):
    out = pygame.Surface(size, pygame.SRCALPHA)
    paint(out)
    return out


def sprite_crop(name, crop=None):
    sprite = pixel_art.base_sprite(name)
    if sprite is None:
        return None
    if crop:
        sprite = sprite.subsurface(pygame.Rect(crop).clip(sprite.get_rect())).copy()
    bounds = sprite.get_bounding_rect()
    return sprite.subsurface(bounds).copy() if bounds.w and bounds.h else sprite
