"""
Drawing helpers for components that compose their picture on the 240 canvas
(1x) and scale the result by the UI scale as a whole, so every sprite and
glyph pixel becomes the same whole block on any screen (UI rework 3.0:
scenes.base_scene and its frame components).

Sprites are the plain ``assets/ui/<Name>.png`` files (or the older
``<Name>_1.png``, asset_utils.ui_sprite_path). One sprite serves every
theme: a white one is tinted (``tint``); one drawn in role greys is repainted
(``recolor``) with the colours of ui.scene_palette.
"""
import pygame

from utils.asset_utils import image_load, ui_sprite_path

_sprites = {}


def base_sprite(name):
    """``assets/ui/<name>.png`` at 1x (cached), or None when missing."""
    if name not in _sprites:
        try:
            _sprites[name] = image_load(ui_sprite_path(name)).convert_alpha()
        except (pygame.error, FileNotFoundError):
            _sprites[name] = None
    return _sprites[name]


def tint(sprite, color):
    """A copy of *sprite* multiplied by *color*: white becomes *color*,
    greys darker shades of it; alpha is kept."""
    out = sprite.copy()
    out.fill(tuple(color[:3]) + (255,), special_flags=pygame.BLEND_RGBA_MULT)
    return out


def recolor(sprite, mapping):
    """A copy of *sprite* with each grey level in *mapping* ({grey: colour})
    replaced by its colour; other pixels are kept."""
    out = sprite.copy()
    pixels = pygame.PixelArray(out)
    try:
        for grey, color in mapping.items():
            pixels.replace((grey, grey, grey, 255), tuple(color[:3]) + (255,))
    finally:
        pixels.close()
    return out


def three_slice(sprite, width, stretch_x=None):
    """*sprite* made *width* wide by repeating its column *stretch_x* (the
    middle one by default): the columns left and right of it keep their
    shape, as a button's rounded ends do."""
    w, h = sprite.get_size()
    if width == w:
        return sprite.copy()
    x = w // 2 if stretch_x is None else stretch_x
    left = sprite.subsurface((0, 0, x, h))
    right = sprite.subsurface((x + 1, 0, w - x - 1, h))
    middle_w = max(0, width - left.get_width() - right.get_width())
    out = pygame.Surface((left.get_width() + middle_w + right.get_width(), h), pygame.SRCALPHA)
    out.blit(left, (0, 0))
    if middle_w:
        column = sprite.subsurface((x, 0, 1, h))
        out.blit(pygame.transform.scale(column, (middle_w, h)), (x, 0))
    out.blit(right, (x + middle_w, 0))
    return out


def end_caps(sprite, width, cap):
    """*sprite* made *width* wide, wider or narrower: its *cap* columns at
    each end kept, the column after the left cap repeated between them (a
    frame whose middle is all alike, as the header button's is)."""
    w, h = sprite.get_size()
    if width == w:
        return sprite.copy()
    cap = max(0, min(cap, (width - 1) // 2, (w - 1) // 2))
    out = pygame.Surface((width, h), pygame.SRCALPHA)
    out.blit(sprite.subsurface((0, 0, cap, h)), (0, 0))
    middle = width - 2 * cap
    if middle > 0:
        out.blit(pygame.transform.scale(sprite.subsurface((cap, 0, 1, h)), (middle, h)), (cap, 0))
    out.blit(sprite.subsurface((w - cap, 0, cap, h)), (width - cap, 0))
    return out


def _indent(side, y, height, cut):
    """How far a block's *side* edge stands in from its box at row *y*:
    "flat" never, "point" (a chevron pointing out) more toward the top and
    bottom, "notch" (a chevron cut in) more toward the middle; 45 degrees,
    *cut* px deep."""
    if side == "point":
        return max(0, cut - y, y - (height - 1 - cut))
    if side == "notch":
        return min(y, cut, height - 1 - y)
    return 0


def bevel_shape(width, height, colors, left="flat", right="flat", cut=0):
    """A bevelled block at 1x, drawn row by row so every edge, the 45 degree
    ones too, is one clean pixel: the border, a light pixel inside the top and
    left edges (and the upper half of a pointed right edge), a shadow one
    inside the bottom and right edges, then the fill. *colors* is (line,
    light, fill, shadow); *left* / *right* are "flat", "point" or "notch"
    (``_indent``); *cut* their depth, or (the left's, the right's): a small
    "point" is a chamfered end."""
    line, light, fill, shadow = colors
    surface = pygame.Surface((width, height), pygame.SRCALPHA)
    cut_left, cut_right = cut if isinstance(cut, (tuple, list)) else (cut, cut)

    def span(y, inset):
        return (_indent(left, y, height, cut_left) + inset,
                width - 1 - _indent(right, y, height, cut_right) - inset)

    for y in range(height):
        x0, x1 = span(y, 0)
        if x1 >= x0:
            surface.fill(line, (x0, y, x1 - x0 + 1, 1))
    for y in range(1, height - 1):
        x0, x1 = span(y, 1)
        if x1 < x0:
            continue
        if y == 1:
            surface.fill(light, (x0, y, x1 - x0 + 1, 1))
            continue
        if y == height - 2:
            surface.fill(shadow, (x0, y, x1 - x0 + 1, 1))
            continue
        i0, i1 = span(y, 2)
        surface.fill(light, (x0, y, max(1, i0 - x0), 1))
        upper_point = right == "point" and y < height // 2 and _indent(right, y, height, cut_right) > 0
        surface.fill(light if upper_point else shadow, (i1 + 1, y, max(1, x1 - i1), 1))
        if i1 >= i0:
            surface.fill(fill, (i0, y, i1 - i0 + 1, 1))
    return surface


def hexagon_size(radius):
    """(width, height) of the pixel hexagon standing in for a regular
    pointy-top one of *radius*: as wide as the real one rounded to an even
    number (so it mirrors exactly), 2 x radius high."""
    return 2 * int(round(radius * 0.8660254)), 2 * radius


def hexagon_shape(width, height, colors, bevel=2):
    """A bevelled pointy-top hexagon at 1x, drawn row by row so it mirrors
    exactly left to right and top to bottom: its slanted edges are clean 2:1
    pixel steps from a tip 2 or 4 px wide (whichever keeps every step whole)
    to the upright sides. The border is one pixel; inside it a *bevel* px
    band, light on the upper edges and the left side, shadow on the right
    side and the lower edges; then the fill. *colors* is (line, light, fill,
    shadow); *width* even."""
    line, light, fill, shadow = colors
    half = width // 2
    tip = 1 if half % 2 else 2
    side_from = (half - tip) // 2
    surface = pygame.Surface((width, height), pygame.SRCALPHA)

    def half_width(y, inset):
        from_end = min(y, height - 1 - y)
        if from_end < inset:
            return -1
        return min(tip + 2 * (from_end - inset), half - inset)

    for y in range(height):
        outer = half_width(y, 0)
        inner = half_width(y, 1)
        core = half_width(y, 1 + bevel)
        upper = y < height // 2
        if inner <= 0:
            surface.fill(line, (half - outer, y, 2 * outer, 1))
            continue
        surface.fill(line, (half - outer, y, outer - inner, 1))
        surface.fill(line, (half + inner, y, outer - inner, 1))
        if core <= 0:
            surface.fill(light if upper else shadow, (half - inner, y, 2 * inner, 1))
            continue
        slanted = min(y, height - 1 - y) < side_from
        surface.fill(light if (upper or not slanted) else shadow, (half - inner, y, inner - core, 1))
        surface.fill(light if (upper and slanted) else shadow, (half + core, y, inner - core, 1))
        surface.fill(fill, (half - core, y, 2 * core, 1))
    return surface


def native_pixels(surface, min_size=8, tolerance=0.0):
    """*surface* reduced to its own pixel grid: a 48x48 frame drawn in 3x3
    blocks (the 16x16 dot art every Dot and Color sprite is) comes back
    16x16. The largest block size whose blocks are all one colour wins,
    leaving at least *min_size* pixels; art with no blocks (HD) is returned
    as it is. With a *tolerance* (a fraction of the drawn pixels), a grid
    that a few stray pixels break still counts: the default Protein has one
    block of two colours.

    A frame whose blocks do not start at its corner (the art moved by a
    screen pixel or two: five of D-3 Stingmon's frames, 2026-11-29) is read
    on its shifted grid, only when no grid from the corner fits, and comes
    back at the same size as its set's other frames (the art moved by under
    one of its pixels); without that the PetSelector drew those frames
    smaller than the rest."""
    w, h = surface.get_size()
    blocks = [b for b in range(min(w, h) // max(1, min_size), 1, -1) if not (w % b or h % b)]
    for block in blocks:
        small = _grid_reduced(surface, block, tolerance)
        if small is not None:
            return small
    # The art's first drawn column and row start a block: that gives the
    # shift, one try a block size
    art = surface.get_bounding_rect(min_alpha=1)
    for block in blocks if art.w and art.h else ():
        ox, oy = -art.left % block, -art.top % block
        if not (ox or oy):
            continue
        canvas = pygame.Surface((w + block, h + block), pygame.SRCALPHA, 32)
        canvas.fill((0, 0, 0, 0))
        canvas.blit(surface, (ox, oy), special_flags=pygame.BLEND_RGBA_MAX)
        # Every invisible pixel alike (the art's may hold white, the border
        # added here holds black)
        pygame.mask.from_surface(canvas, 1).to_surface(canvas, setcolor=None, unsetcolor=(0, 0, 0, 0))
        small = _grid_reduced(canvas, block, tolerance)
        if small is None:
            continue
        # Back to the set's size: drop the empty column and row
        tw, th = w // block, h // block
        drawn = small.get_bounding_rect(min_alpha=1)
        x0 = 0 if drawn.right <= tw else 1
        y0 = 0 if drawn.bottom <= th else 1
        if drawn.left < x0 or drawn.top < y0:
            continue
        return small.subsurface((x0, y0, tw, th)).copy()
    if not tolerance:
        # Last: a grid that a few stray pixels break (1 %, as the Digimon
        # strip and the items read theirs); some sets have one frame so
        # (D-3 Sukamon's, Seadramon's...), which came back full size
        for block in blocks:
            small = _grid_reduced(surface, block, STRAY_PIXELS)
            if small is not None:
                return small
    return surface


#: native_pixels' last resort: the share of drawn pixels that may break a grid
STRAY_PIXELS = 0.01


def _grid_reduced(surface, block, tolerance):
    """*surface* reduced by *block* when it is drawn in blocks of that size
    from its corner (within *tolerance*, see native_pixels), else None."""
    w, h = surface.get_size()
    small = pygame.transform.scale(surface, (w // block, h // block))
    rebuilt = pygame.transform.scale(small, (w, h))
    if not tolerance:
        same = pygame.image.tostring(rebuilt, "RGBA") == pygame.image.tostring(surface, "RGBA")
        return small if same else None
    drawn = pygame.mask.from_surface(surface)
    allowed = max(1, int(drawn.count() * tolerance))
    # Colours compared over black, so what an invisible pixel holds does
    # not count; the outline is compared on its own.
    flat, flat_rebuilt = pygame.Surface((w, h)), pygame.Surface((w, h))
    flat.blit(surface, (0, 0))
    flat_rebuilt.blit(rebuilt, (0, 0))
    colours = w * h - pygame.transform.threshold(None, flat, None, (1, 1, 1, 1), None, 0, flat_rebuilt)
    shape = pygame.mask.from_surface(rebuilt)
    outline = drawn.count() + shape.count() - 2 * drawn.overlap_area(shape, (0, 0))
    return small if colours + outline <= allowed else None


def fit_whole(surface, box):
    """*surface* (at its own pixel grid) at the largest whole multiple that
    fits a *box* x *box* square, or shrunk by the smallest whole factor that
    makes it fit; nearest neighbour either way."""
    w, h = surface.get_size()
    big = max(w, h, 1)
    if big <= box:
        k = box // big
        size = (w * k, h * k)
    else:
        r = -(-big // box)
        size = (max(1, w // r), max(1, h // r))
    return surface if size == (w, h) else pygame.transform.scale(surface, size)


def _scaled(art, factor):
    """*art* scaled by *factor*: nearest neighbour for a whole factor; else
    a sharp-edged smooth scale (whole multiple above, then smoothly down),
    or a plain smooth shrink below 1 (HD art)."""
    w, h = art.get_size()
    size = (max(1, int(round(w * factor))), max(1, int(round(h * factor))))
    if size == (w, h):
        return art
    if abs(factor - round(factor)) < 1e-9:
        return pygame.transform.scale(art, size)
    if art.get_bitsize() not in (24, 32):
        art = art.convert_alpha()
    if factor > 1:
        whole = int(factor) + 1
        art = pygame.transform.scale(art, (w * whole, h * whole))
    return pygame.transform.smoothscale(art, size)


def fit_icon(surface, box):
    """An item's art on a *box* x *box* square, every item's frame the same
    size (owner, 2026-11-07): the art reduced to its pixel grid (a stray
    pixel or two forgiven: the default Protein has one two-colour block), its
    frame trimmed to the largest multiple of 8 px that holds what is drawn
    (the iC's 28 px frames are 24 px of art and an empty border), then scaled
    so the frame fills the box, centred as drawn. A whole factor draws
    pixel-exact: in the 48 box the 48x48 frames of 3x3 blocks (16 px art) at
    3x, TWIN's 8 px at 6x, the iC's at 2x, DMX's 48 px art as it is. Any
    other factor scales smoothly (the Vital Bracelets' HD art), as does art
    that would reach past the box (a few long iC weapons), shrunk to fit.
    Art drawn small in its frame (the default items) stays small. None for a
    picture with nothing on it."""
    plan = icon_plan(surface, box)
    return draw_icon(plan[0], plan) if plan else None


def icon_plan(surface, box):
    """How fit_icon lays *surface* out on its box: (art at its own pixel
    grid, the drawn part of it, factor, x, y, box), or None for a picture
    with nothing on it. ``draw_icon(art, plan)`` draws the art, or another
    picture of the same grid (the item bitten, ui.item_use_anim), the same
    way, so every version lands on the same pixels."""
    art = native_pixels(surface, tolerance=0.01)
    w, h = art.get_size()
    bounds = art.get_bounding_rect(min_alpha=1)
    if not bounds.width or not bounds.height:
        return None
    side = max(w, h)
    frame = side
    trimmed = (side // 8) * 8
    if trimmed and trimmed < side:
        crop = pygame.Rect((w - trimmed) // 2, (h - trimmed) // 2, trimmed, trimmed)
        if crop.contains(bounds):
            frame = trimmed
    factor = box / frame
    # What is drawn, measured from the frame's centre, must stay in the box.
    cx, cy = w / 2, h / 2
    reach = max(cx - bounds.left, bounds.right - cx, cy - bounds.top, bounds.bottom - cy)
    if reach * factor > box / 2:
        factor = (box / 2) / reach
    x = int(round(box / 2 + (bounds.left - cx) * factor))
    y = int(round(box / 2 + (bounds.top - cy) * factor))
    return art, bounds, factor, x, y, box


def draw_icon(art, plan):
    """*art* (the plan's grid size) drawn on its box as *plan* says."""
    _art, bounds, factor, x, y, box = plan
    picture = _scaled(art.subsurface(bounds).copy(), factor)
    out = pygame.Surface((box, box), pygame.SRCALPHA)
    out.blit(picture, (x, y))
    return out


def upscale(surface, scale):
    """*surface* scaled by the whole number *scale*, nearest neighbour."""
    if scale <= 1:
        return surface
    w, h = surface.get_size()
    return pygame.transform.scale(surface, (w * scale, h * scale))


def ink_rect(surface):
    """The bounding box of the opaque pixels of *surface* (rendered text)."""
    return surface.get_bounding_rect(min_alpha=1)
