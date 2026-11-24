"""
Scene backdrop - the faint motif behind a reworked scene's content (UI rework
3.0, 2026-11-10).

Owner, 2026-11-10: the menus are "not boring static grids"; "each scene needs
its own color theme and can have its own design motif to make them unique
while still following global rules"; the inventory was "a little too bland".
The frame (scenes.base_scene) paints the scene's background with one motif,
very faint (the background colour a step toward the theme's panel colour),
still, drawn at 1x and scaled whole:

    dots     a dot every 8 px: an LCD's unlit pixels (the default)
    grid     small crosses every 16 px, a storage grid (the inventory)
    hatch    dotted diagonals every 16 px, the banners' own (training)
    chevron  small chevrons every 16 px pointing ahead, the title bar's own
             (battle)
    rules    a page's faint rules every 12 px (the Library)
    eggs     a small egg's outline every 32 px (the egg selection)

It costs nothing a frame: the frame's Background component draws it once into
the static UI layer. A component that fills its own background (the item
list, the minigame grid: opaque, rendered only when something moves) takes
its piece of the same picture (``area``), so the motif runs on under it
unbroken.
"""
import pygame

from ui import pixel_art
from ui.scene_palette import scene_palette
from ui.ui_constants import BASE_RESOLUTION

MOTIFS = ("dots", "grid", "hatch", "chevron", "rules", "shelves", "eggs")
#: How far the motif's tone stands from the background, toward the panel's
DEPTH = 0.2
_cache = {}


def _mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a[:3], b[:3]))


def _paint(surface, motif, tone, faint):
    w, h = surface.get_size()
    if motif == "grid":
        for y in range(8, h, 16):
            for x in range(8, w, 16):
                surface.fill(tone, (x - 1, y, 3, 1))
                surface.fill(tone, (x, y - 1, 1, 3))
        for y in range(0, h, 16):
            for x in range(0, w, 16):
                surface.fill(faint, (x, y, 1, 1))
    elif motif == "hatch":
        for x in range(-h, w, 16):
            for y in range(0, h, 2):
                surface.fill(tone, (x + y, y, 1, 1))
        for x in range(-h + 8, w, 16):
            for y in range(0, h, 4):
                surface.fill(faint, (x + y, y, 1, 1))
    elif motif == "chevron":
        for y in range(6, h, 16):
            for x in range(6, w, 16):
                for i in range(3):
                    surface.fill(tone, (x + i, y + i, 1, 1))
                    surface.fill(tone, (x + i, y + 4 - i, 1, 1))
    elif motif == "shelves":
        # The Shop's: shelf boards with their brackets
        for y in range(16, h - 16, 16):
            surface.fill(tone, (0, y, w, 1))
            for x in range(8, w, 32):
                surface.fill(tone, (x, y + 1, 1, 2))
    elif motif == "rules":
        for y in range(34, h - 16, 12):
            surface.fill(tone, (0, y, w, 1))
    elif motif == "eggs":
        # The egg selection's: a small egg's outline every 32 px, rows offset
        for y in range(36, h - 8, 32):
            for x in range(12 + (16 if (y // 32) % 2 else 0), w, 32):
                surface.fill(tone, (x + 1, y, 1, 1))
                surface.fill(tone, (x, y + 1, 1, 2))
                surface.fill(tone, (x + 2, y + 1, 1, 2))
                surface.fill(tone, (x + 1, y + 3, 1, 1))
    else:
        for y in range(4, h, 8):
            for x in range(4, w, 8):
                surface.fill(tone, (x, y, 1, 1))


def backdrop(manager, motif):
    """The whole UI square's backdrop at screen scale (opaque), for
    *manager*'s theme and scale; made once."""
    scale = max(1, int(manager.ui_scale))
    palette = scene_palette(manager.theme, manager.get_theme_colors())
    background = tuple(palette["background"][:3])
    panel = tuple(palette["panel"][:3])
    key = (motif, background, panel, scale)
    picture = _cache.get(key)
    if picture is None:
        small = pygame.Surface((BASE_RESOLUTION, BASE_RESOLUTION))
        small.fill(background)
        if motif in MOTIFS:
            _paint(small, motif, _mix(background, panel, DEPTH), _mix(background, panel, DEPTH / 2))
        picture = pixel_art.upscale(small, scale).convert()
        if len(_cache) > 12:
            _cache.clear()
        _cache[key] = picture
    return picture


def area(component):
    """*component*'s piece of its scene's backdrop (a new surface of its
    size, screen scale), or None when its scene has none."""
    manager = getattr(component, "manager", None)
    motif = getattr(manager, "scene_motif", None)
    if manager is None or not motif:
        return None
    base = component.base_rect or component.rect
    scale = max(1, int(manager.ui_scale))
    picture = backdrop(manager, motif)
    out = pygame.Surface(component.rect.size)
    out.blit(picture, (0, 0), pygame.Rect(base.x * scale, base.y * scale, *component.rect.size))
    return out
