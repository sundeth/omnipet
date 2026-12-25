"""
Spa art - the Care scene's bathhouse (scenes.scene_care; the owner's pick of
2026-12-18: variant 2 "SPA" of utilities/claude/ui_rework/care_spa_mockups.py,
"looks great").

A small Japanese bathhouse (sento): a dawn Fuji painted on the back wall, a
hinoki wainscot, a slatted floor with its drain, a round wooden tub with a
duck and a towel on its rim, the hot-spring sign; a paper lantern on the beam
for each Digimon of the party. All of it is ours (no device or game art),
drawn here at 1x once and kept: the room, each lantern state's glow, the
steam's wisps and clouds, the towels, the duck.

What is not ours comes from where it lives:

    the shower and the hand   the device's (module art: modules/<M>/props/,
                              utilities/DINOKUN/tools/build_props.py), with
                              where each goes against each form's frames
    the flush icon            the game's wave (assets/pet/wash.png) cropped
                              to its top 16 x 16 dots, as it is (official)
    the heart, the poop       the game's (assets/pet), the module's poop
                              through utils.art_overrides
    the Education and the     the Status scene's (assets/ui/status_icons)
    Discipline icon

Pi Zero 2W: nothing here runs a frame. The room is painted once (a few
hundred fills); a lantern's glow is two small alpha blits while baking; the
scene keeps the baked rooms at the screen's scale.
"""
import json
import math
import os
from types import SimpleNamespace

import pygame

from core import runtime_globals
from ui import pixel_art
from utils.asset_utils import image_load

# ---------------------------------------------------------------- colours (ours)
CEILING, CEILING_LINE = (58, 40, 32), (44, 30, 24)
BEAM, BEAM_HI, BEAM_LO = (112, 74, 50), (146, 102, 68), (78, 52, 36)
HINOKI, HINOKI_HI, HINOKI_LINE, BASEBOARD = (208, 168, 118), (226, 192, 144), (176, 134, 90), (140, 98, 66)
SLAT, SLAT_HI, SLAT_GAP = (180, 134, 90), (202, 158, 108), (100, 70, 50)
SKY = ((24, (108, 92, 166)), (34, (128, 104, 182)), (42, (152, 118, 196)), (50, (178, 134, 204)),
       (58, (204, 150, 204)), (66, (226, 170, 198)), (74, (242, 194, 190)))
SUN, CLOUD, CLOUD_LO = (252, 230, 176), (250, 230, 236), (216, 176, 204)
FUJI, FUJI_SHADE, SNOW, SNOW_SHADE = (90, 94, 158), (72, 74, 134), (246, 244, 252), (206, 204, 234)
HILL, HILL_FAR = (66, 104, 122), (92, 124, 152)
LAKE, LAKE_HI = (124, 146, 212), (176, 196, 240)
#: The staves (170, 128, 62): the mockup the owner approved painted them so (its
#: colour TUB was shadowed by the place TUB); kept as seen
TUB_WOOD, TUB_HI, TUB_LINE, TUB_RIM = (170, 128, 62), (210, 164, 112), (138, 96, 62), (220, 178, 124)
HOOP, HOOP_HI = (104, 108, 124), (164, 170, 186)
WATER, WATER_HI = (104, 186, 226), (176, 226, 248)
DRAIN, DRAIN_RIM, DRAIN_SLOT = (70, 70, 80), (154, 156, 168), (34, 34, 40)
LANTERN_LIT, LANTERN_CORE, LANTERN_HOT, LANTERN_RIB = (236, 90, 58), (255, 178, 104), (255, 226, 160), (176, 52, 42)
LANTERN_OFF, LANTERN_OFF_RIB, LANTERN_CAP = (146, 62, 58), (108, 44, 42), (40, 30, 30)
GLOW = (255, 186, 120)
STEAM, STEAM_LO = (242, 238, 250), (216, 210, 232)
TOWEL, TOWEL_LO = (246, 246, 250), (200, 204, 222)
DUCK, DUCK_LO, BEAK = (255, 214, 64), (226, 168, 40), (255, 132, 40)
ROPE = (64, 46, 36)
CHIP, CHIP_EDGE = (250, 238, 214), (176, 150, 112)
KEY = (255, 0, 254)

# ---------------------------------------------------------------- places (1x)
WALL_TOP, LEDGE, WAINSCOT, FLOOR, FLOOR_END = 22, 96, 100, 132, 227
#: The guest's feet on the floor, and where it stands
FEET, GUEST_X = 172, 113
#: The tub: x, rim y, width; its water's surface; where a guest soaks
TUB = (170, 128, 62)
WATER_Y = 135
TUB_X = 201
DRAIN_AT = (19, 170)
#: The actions' tags hanging from the beam (x, y, w, h), as many as the party
#: has actions (a DinoKun and a Tamagotchi together have all four)
TAGS = ((5, 29, 54, 32), (5, 63, 54, 32), (5, 97, 54, 32), (5, 131, 54, 32))
#: The lanterns' row along the beam: from x, over this width
LANTERN_FROM, LANTERN_SPAN = 70, 166
#: The fog: the veil's strength at each step over the room (baked)
FOG = (0.0, 0.13, 0.25, 0.36)

_art = {}


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def from_rows(rows, colours):
    """A picture at 1x from rows of characters, each a colour (others clear)."""
    s = pygame.Surface((len(rows[0]), len(rows)), pygame.SRCALPHA)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in colours:
                s.set_at((x, y), colours[ch])
    return s


def keyed(w, h):
    s = pygame.Surface((w, h))
    s.fill(KEY)
    s.set_colorkey(KEY)
    return s


# ---------------------------------------------------------------- the room
def fuji_half(y):
    """Fuji's half width at *y* (concave: steep at the top, wide at the foot)."""
    d = max(0, y - 46)
    return 7 + 0.6 * d + 0.024 * d * d


def room():
    """The bathhouse at 1x, painted once: ceiling, beam, the mural, the
    ledge, the wainscot, the slatted floor, the drain, the tub, the sign."""
    if "room" in _art:
        return _art["room"]
    s = pygame.Surface((240, 240))
    s.fill(CEILING, (0, 0, 240, WALL_TOP))
    for x in range(6, 240, 16):
        s.fill(CEILING_LINE, (x, 0, 1, WALL_TOP))
    _beam(s, WALL_TOP)
    # the mural: a dawn sky in bands, the sun, clouds, Fuji, hills, a lake
    for k, (y, c) in enumerate(SKY):
        y2 = SKY[k + 1][0] if k + 1 < len(SKY) else 86
        top = max(y, WALL_TOP + 4)
        s.fill(c, (0, top, 240, y2 - top))
    pygame.draw.circle(s, SUN, (96, 80), 10)
    for x0, x1, y in ((64, 122, 57), (178, 234, 40), (190, 222, 66), (10, 56, 46)):
        s.fill(CLOUD, (x0, y, x1 - x0, 2))
        s.fill(CLOUD, (x0 + 6, y - 1, x1 - x0 - 14, 1))
        s.fill(CLOUD_LO, (x0 + 3, y + 2, x1 - x0 - 6, 1))
    cx = 152
    for y in range(46, 88):
        w = fuji_half(y)
        s.fill(FUJI, (int(cx - w), y, int(w), 1))
        s.fill(FUJI_SHADE, (cx, y, int(w) + 1, 1))
    for x in range(int(cx - fuji_half(62)), int(cx + fuji_half(62)) + 1):
        jag = (2, 4, 6, 4, 3, 5, 7, 5)[(x // 3) % 8]
        top = next(y for y in range(46, 88) if abs(x - cx) <= fuji_half(y))
        bottom = 54 + jag + (2 if abs(x - cx) > 14 else 0)
        if bottom > top:
            s.fill(SNOW if x < cx + 1 else SNOW_SHADE, (x, top, 1, bottom - top))
    for x in range(0, 240):
        h1 = 82 + int(3 * math.sin(x / 13.0) + 2 * math.sin(x / 5.0))
        s.fill(HILL_FAR, (x, h1, 1, 86 - h1))
    for x in list(range(0, 118)) + list(range(184, 240)):
        h2 = 85 + int(2 * math.sin(x / 9.0 + 1))
        s.fill(HILL, (x, h2, 1, 88 - h2))
    s.fill(LAKE, (0, 88, 240, LEDGE - 88))
    for x0, y, w in ((70, 90, 14), (120, 92, 22), (176, 90, 12), (212, 93, 10), (90, 94, 8)):
        s.fill(LAKE_HI, (x0, y, w, 1))
    s.fill(SUN, (90, 90, 12, 1))
    s.fill(SUN, (93, 92, 6, 1))
    # the ledge and the wainscot (hinoki planks)
    _beam(s, LEDGE)
    s.fill(HINOKI, (0, WAINSCOT, 240, FLOOR - WAINSCOT))
    for x in range(0, 240, 12):
        s.fill(HINOKI_LINE, (x, WAINSCOT, 1, FLOOR - WAINSCOT))
        s.fill(HINOKI_HI, (x + 1, WAINSCOT, 1, FLOOR - WAINSCOT))
    s.fill(BASEBOARD, (0, FLOOR - 4, 240, 4))
    s.fill(HINOKI_LINE, (0, FLOOR - 4, 240, 1))
    # the hot-spring sign over the tub (ours: the onsen mark)
    sx, sy = 188, 103
    s.fill(BEAM_LO, (sx, sy, 23, 21))
    s.fill(BEAM, (sx + 1, sy + 1, 21, 19))
    s.fill(BEAM_HI, (sx + 1, sy + 1, 21, 1))
    sign = from_rows(["...#...#...#...", "..#...#...#....", "...#...#...#...", "....#...#...#..",
                      "...#...#...#...", "#.............#", "#.............#", ".#...........#.",
                      "..##.......##..", "....#######...."], {"#": (250, 236, 214)})
    s.blit(sign, (sx + 4, sy + 5))
    # the slatted floor (sunoko): slats 5 px, a gap of 1, the top lit
    for y in range(FLOOR, FLOOR_END, 6):
        s.fill(SLAT, (0, y, 240, 5))
        s.fill(SLAT_HI, (0, y, 240, 1))
        s.fill(SLAT_GAP, (0, y + 5, 240, 1))
    _drain(s)
    _tub(s)
    _art["room"] = s
    return s


def _beam(s, y):
    s.fill(BEAM, (0, y, 240, 4))
    s.fill(BEAM_HI, (0, y, 240, 1))
    s.fill(BEAM_LO, (0, y + 3, 240, 1))


def _drain(s):
    dx, dy = DRAIN_AT
    pygame.draw.ellipse(s, DRAIN_RIM, (dx - 12, dy - 4, 24, 9))
    pygame.draw.ellipse(s, DRAIN, (dx - 10, dy - 3, 20, 7))
    for k in (-6, -2, 2, 6):
        s.fill(DRAIN_SLOT, (dx + k - 1, dy - 1, 2, 3))


def _tub(s):
    """The round wooden tub (ofuro), side view: staves, two hoops, its rim
    and the water's surface."""
    x, y, w = TUB
    body = pygame.Rect(x, y + 6, w, FEET + 4 - (y + 6))
    s.fill(TUB_WOOD, body)
    for k in range(body.x + 5, body.right - 2, 7):
        s.fill(TUB_LINE, (k, body.y, 1, body.h))
        s.fill(TUB_HI, (k + 1, body.y, 1, body.h))
    s.fill(TUB_LINE, (body.x, body.y, 1, body.h))
    s.fill(TUB_LINE, (body.right - 1, body.y, 1, body.h))
    for hy in (body.y + 10, body.bottom - 8):
        s.fill(HOOP, (body.x, hy, body.w, 3))
        s.fill(HOOP_HI, (body.x, hy, body.w, 1))
    s.fill(TUB_LINE, (body.x - 1, body.bottom - 1, body.w + 2, 1))
    pygame.draw.ellipse(s, TUB_RIM, (x - 2, y, w + 4, 14))
    pygame.draw.ellipse(s, WATER, (x + 2, y + 3, w - 4, 8))
    s.fill(WATER_HI, (x + 10, y + 5, 14, 1))
    s.fill(WATER_HI, (x + 34, y + 7, 10, 1))
    pygame.draw.ellipse(s, TUB_LINE, (x - 2, y, w + 4, 14), 1)


def tub_front():
    """The part of the tub in front of a guest in the water: the water's
    near half and the rim under it (colour-keyed), drawn at (TUB x - 4,
    WATER_Y)."""
    if "tub_front" in _art:
        return _art["tub_front"]
    x, y, w = TUB
    full = keyed(240, 240)
    pygame.draw.ellipse(full, TUB_RIM, (x - 2, y, w + 4, 14))
    pygame.draw.ellipse(full, WATER, (x + 2, y + 3, w - 4, 8))
    pygame.draw.ellipse(full, TUB_LINE, (x - 2, y, w + 4, 14), 1)
    full.fill(WATER_HI, (x + 12, WATER_Y + 1, 10, 1))
    full.fill(WATER_HI, (x + 40, WATER_Y + 2, 8, 1))
    s = keyed(w + 8, 20)
    s.blit(full, (0, 0), (x - 4, WATER_Y, w + 8, 20))
    _art["tub_front"] = s
    return s


# ---------------------------------------------------------------- the lanterns
def lantern_xs(n):
    """Where the party's *n* lanterns hang along the beam."""
    return [int(LANTERN_FROM + (k + 0.5) * LANTERN_SPAN / max(1, n)) for k in range(n)]


def _glow(ring, alpha):
    """A lantern's glow ring at 1x: GLOW at *alpha* within *ring* px of the
    lantern's body (11 x 12), centred on it."""
    key = ("glow", ring, alpha)
    if key not in _art:
        w, h = 11 + 2 * ring, 12 + 2 * ring
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        for y in range(h):
            for x in range(w):
                dx = max(0, abs(x - (w // 2)) - 5)
                dy = max(0, ring - y, y - (ring + 11))
                if dx * dx + dy * dy <= ring * ring:
                    s.set_at((x, y), GLOW + (alpha,))
        _art[key] = s
    return _art[key]


def paint_lantern(s, x, lit):
    """A paper lantern (chochin) hanging from the beam at *x*: its cord, the
    black caps, the ribs; lit, a warm core and a two-step glow on the wall,
    in solid tones (as Sleep's windows)."""
    top = WALL_TOP + 4
    s.fill(ROPE, (x, top, 1, 3))
    widths = (9, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 9)
    y0 = top + 5
    if lit:
        clip = s.get_clip()
        s.set_clip(pygame.Rect(0, top, 240, 240 - top))
        for ring, k in ((7, 0.18), (4, 0.36)):
            glow = _glow(ring, int(round(255 * k)))
            s.blit(glow, (x - 5 - ring, y0 - ring))
        s.set_clip(clip)
    s.fill(LANTERN_CAP, (x - 2, top + 3, 5, 1))
    s.fill(LANTERN_CAP, (x - 3, top + 4, 7, 1))
    for k, w in enumerate(widths):
        y = y0 + k
        rib = k % 3 == 2
        s.fill((LANTERN_RIB if lit else LANTERN_OFF_RIB) if rib else (LANTERN_LIT if lit else LANTERN_OFF),
               (x - w // 2, y, w, 1))
        if lit and 1 <= k <= 10:
            s.fill(mix(LANTERN_CORE, LANTERN_RIB, 0.35) if rib else LANTERN_CORE, (x - 2, y, 5, 1))
            if not rib and 3 <= k <= 8:
                s.fill(LANTERN_HOT, (x - 1, y, 3, 1))
    yb = y0 + len(widths)
    s.fill(LANTERN_CAP, (x - 3, yb, 7, 1))
    s.fill(LANTERN_CAP, (x - 2, yb + 1, 5, 1))
    s.fill(ROPE, (x, yb + 2, 1, 2))


def backdrop(lit, fog):
    """The room with its lanterns (*lit*: one bool a Digimon) fogged to step
    *fog* (0-3), at 1x, opaque. Painted anew each call: the scene keeps what
    it bakes at the screen's scale."""
    out = room().copy()
    for x, on in zip(lantern_xs(len(lit)), lit):
        paint_lantern(out, x, on)
    if fog:
        veil = pygame.Surface((240, 240))
        veil.fill(STEAM)
        veil.set_alpha(int(255 * FOG[max(0, min(3, fog))]))
        out.blit(veil, (0, 0))
    return out


# ---------------------------------------------------------------- what moves
def wisps():
    """Steam wisps (ours): an S-curl 2 px wide, light on its left, in four
    phases of its wave; and their faint ends. Colour-keyed."""
    if "wisps" not in _art:
        out = {"full": [], "faint": []}
        for f in range(4):
            full, faint = keyed(6, 16), keyed(6, 16)
            for y in range(16):
                x = 2 + int(round(1.6 * math.sin(y * 0.5 + f * math.pi / 2)))
                if 3 <= y <= 12:
                    full.fill(STEAM, (x, y, 1, 1))
                    full.fill(STEAM_LO, (x + 1, y, 1, 1))
                else:
                    full.fill(STEAM_LO, (x, y, 1, 1))
                if 5 <= y <= 11:
                    faint.fill(STEAM_LO, (x, y, 1, 1))
            out["full"].append(full)
            out["faint"].append(faint)
        _art["wisps"] = out
    return _art["wisps"]


def clouds():
    """Steam gathering under the beam (ours): flat puffs in two tones, three
    sizes, and their faint ends. Colour-keyed."""
    if "clouds" not in _art:
        out = {"full": [], "faint": []}
        for w, h in ((30, 10), (22, 8), (16, 7)):
            full, faint = keyed(w, h), keyed(w, h)
            pygame.draw.ellipse(full, STEAM_LO, (0, h // 3, w, h - h // 3))
            for cx, r in ((w // 3, h // 2 - 1), (w * 2 // 3, h // 2)):
                pygame.draw.circle(full, STEAM_LO, (cx, h // 2), r)
            pygame.draw.ellipse(full, STEAM, (2, h // 3, w - 6, h // 2))
            pygame.draw.circle(full, STEAM, (w // 3, h // 2 - 1), max(1, h // 2 - 2))
            pygame.draw.ellipse(faint, STEAM_LO, (2, h // 3 + 1, w - 4, h // 2))
            out["full"].append(full)
            out["faint"].append(faint)
        _art["clouds"] = out
    return _art["clouds"]


def towel(line):
    """The towel a guest wears on its head after the bath (ours, a stripe in
    the theme's *line* colour), at 1x."""
    key = ("towel", tuple(line))
    if key not in _art:
        _art[key] = from_rows(["..######..", ".########.", "#SSSSSSSS#", ".LLLLLLLL."],
                              {"#": TOWEL, "L": TOWEL_LO, "S": tuple(line)})
    return _art[key]


def towel_rim(line):
    """The towel folded on the tub's rim, waiting (ours), at 1x."""
    key = ("towel_rim", tuple(line))
    if key not in _art:
        _art[key] = from_rows(["######", "#####L", "#####L", "SSSSSL", "#####L", "LLLLL."],
                              {"#": TOWEL, "L": TOWEL_LO, "S": tuple(line)})
    return _art[key]


def duck():
    """The bath duck (ours), at 1x."""
    if "duck" not in _art:
        _art["duck"] = from_rows(["...YY..", "..YEYB.", "Y.YYY..", "YYYYYY.", ".DDDD.."],
                                 {"Y": DUCK, "E": (40, 30, 30), "B": BEAK, "D": DUCK_LO})
    return _art["duck"]


def shout():
    """The scolding (ours): a shout's burst with its "!", 16 x 16 at 1x. The
    SCOLD tag's icon, and at 2x the shout beside the guest."""
    if "shout" not in _art:
        _art["shout"] = from_rows(["...r......r.....",
                                   "...rr....rr...r.",
                                   "r..ryr..ryrr.rr.",
                                   "rrrryyrryyyrryr.",
                                   ".ryyyyyyyyyyyyr.",
                                   "..ryyyykkyyyyr..",
                                   "..ryyyykkyyyyrr.",
                                   ".ryyyyykkyyyyyyr",
                                   "rryyyyykkyyyyrr.",
                                   "..ryyyyyyyyyyr..",
                                   "..ryyyykkyyyyyr.",
                                   ".ryyyyykkyyyyyrr",
                                   ".ryrryyyyyryyr..",
                                   ".rr.ryyrryrrrr..",
                                   ".r..ryr..rr..r..",
                                   "....rr....r....."],
                                  {"r": (214, 64, 46), "y": (255, 226, 112), "k": (110, 30, 40)})
    return _art["shout"]


# ---------------------------------------------------------------- the game's art
def _load(path):
    try:
        return image_load(path).convert_alpha()
    except (pygame.error, FileNotFoundError, OSError):
        return None


def heart():
    """The game's full heart at its own pixels (8 x 8)."""
    if "heart" not in _art:
        art = _load(os.path.join("assets", "pet", "heart_full.png"))
        _art["heart"] = pixel_art.native_pixels(art) if art is not None else None
    return _art["heart"]


def flush_icon():
    """CLEAN's icon: the game's wave (assets/pet/wash.png, 16 x 32 dots at
    3x, official) cropped to its top 16 x 16 dots, as it is: two bends of
    the band in its own blues."""
    if "flush" not in _art:
        wash = _load(os.path.join("assets", "pet", "wash.png"))
        icon = None
        if wash is not None:
            small = pixel_art.native_pixels(wash)
            side = min(small.get_width(), small.get_height())
            icon = small.subsurface((0, 0, side, side)).copy()
        _art["flush"] = icon
    return _art["flush"]


def status_icon(name):
    """A Status icon (assets/ui/status_icons/<name>.png, 8 x 8)."""
    key = ("status", name)
    if key not in _art:
        _art[key] = _load(os.path.join("assets", "ui", "status_icons", name + ".png"))
    return _art[key]


def poop_frames(pet):
    """The two frames of *pet*'s module's poop at its own pixels, in the
    format *pet* is drawn in (utils.art_overrides), or []."""
    from utils import art_overrides
    fmt = getattr(pet, "sprite_format", None)
    key = ("poop", getattr(pet, "module", None), getattr(pet, "device_version", None), fmt)
    if key not in _art:
        fake = SimpleNamespace(module=getattr(pet, "module", None), jumbo=False, use_dot_sprite=fmt == "Dot",
                               use_hd_sprite=fmt == "HD", device_version=getattr(pet, "device_version", None))
        try:
            frames = [f for f in art_overrides.poop_frames(fake) if f is not None]
        except Exception:
            frames = []
        _art[key] = [pixel_art.native_pixels(f.convert_alpha()) for f in frames[:2]]
    return _art[key]


def poop_chip(pet, phase):
    """The strip's poop mark (the mockups': the owner asked for the poop to
    read clearly): *pet*'s module's poop at 2x on a light chip, its frame
    by *phase*; None without a poop picture."""
    frames = poop_frames(pet)
    if not frames:
        return None
    pic = frames[phase % len(frames)]
    key = ("poop_chip", id(pic))
    hit = _art.get(key)
    if hit is None or hit[0] is not pic:
        s = pygame.Surface((18, 18), pygame.SRCALPHA)
        pygame.draw.rect(s, CHIP_EDGE, s.get_rect(), border_radius=5)
        pygame.draw.rect(s, CHIP, s.get_rect().inflate(-2, -2), border_radius=4)
        art = pixel_art.fit_whole(pic, 16)
        s.blit(art, ((18 - art.get_width()) // 2, (18 - art.get_height()) // 2))
        hit = _art[key] = (pic, s)
    return hit[1]


# ---------------------------------------------------------------- the device's props
def props_for(pet):
    """The module's care props for *pet*'s form, or {}: {pose: (frames,
    places)} for "bath" and "petted", the frames at 1x in the format *pet*
    is drawn in (Dot: the device's dots; else the coloured ones), the
    places (dx, dy) in dots from the pet's frame, a beat each
    (modules/<M>/props/props.json; tools/build_props.py)."""
    from utils.module_utils import get_module
    module = get_module(getattr(pet, "module", None))
    folder = getattr(module, "folder_path", None) if module else None
    if not folder:
        return {}
    data = _props_json(folder)
    place = (data.get("place") or {}).get(getattr(pet, "name", ""), {})
    dot = getattr(pet, "sprite_format", None) == "Dot"
    out = {}
    for pose, prop in (data.get("poses") or {}).items():
        spots = place.get(pose)
        if not spots:
            continue
        frames = []
        for n in range(1, len(spots) + 1):
            frames.append(_prop_frame(folder, prop, n, dot))
        if all(f is not None for f in frames):
            out[pose] = (frames, [tuple(s) for s in spots])
    return out


def _props_json(folder):
    key = ("props", folder)
    if key not in _art:
        try:
            with open(os.path.join(folder, "props", "props.json"), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = {}
        _art[key] = data if isinstance(data, dict) else {}
    return _art[key]


def _prop_frame(folder, prop, n, dot):
    key = ("prop", folder, prop, n, dot)
    if key not in _art:
        art = None
        for name in ((f"{prop}_dot_{n}", f"{prop}_{n}") if dot else (f"{prop}_{n}",)):
            art = _load(os.path.join(folder, "props", name + ".png"))
            if art is not None:
                break
        _art[key] = pixel_art.native_pixels(art) if art is not None else None
    return _art[key]


#: The steps of a `_kun` device's hatching (props.json "hatching"), and how
#: many drawings each has at least
HATCHING = {"spark": 1, "blaze": 2, "close": 1, "grow": 1, "born": 1}


def hatching_screens(module):
    """The hatching the device of *module* (a GameModule or its name) draws
    (props/props.json "hatching": the prop, and each step's frame numbers;
    tools/build_props.py), for ui.evolution.kun_burst: ((columns, rows) of its
    screen, its light's colour, its sparks' colour, {step: [the dots of each
    drawing]}); None where it has none, or not all of it."""
    if isinstance(module, str):
        from utils.module_utils import get_module
        module = get_module(module)
    folder = getattr(module, "folder_path", None) if module else None
    data = _props_json(folder).get("hatching") if folder else None
    if not isinstance(data, dict):
        return None
    key = ("hatching", folder)
    if key not in _art:
        steps, colours, size = {}, {}, None
        for step, least in HATCHING.items():
            steps[step] = []
            for n in data.get(step) or ():
                art = _prop_frame(folder, data.get("prop") or "", n, False)
                if art is None:
                    break
                size = art.get_size()
                dots = {(x, y): tuple(art.get_at((x, y))[:3]) for y in range(size[1]) for x in range(size[0])
                        if art.get_at((x, y)).a}
                colours.setdefault(step, next(iter(dots.values()), (255, 255, 255)))
                steps[step].append(frozenset(dots))
            if len(steps[step]) < least or len(steps[step]) != len(data.get(step) or ()):
                steps = None
                break
        _art[key] = (size, colours["spark"], colours["born"], steps) if steps else None
    return _art[key]


def ending_stars(module, dot=False):
    """The stars a `_chi` pet's farewell twinkles with (ui.evolution.
    chi_farewell): the drawings props/props.json "ending" names ({"prop":
    "stars", "twinkle": [1, 2]}), at 1x, Dot ones for a Dot pet where the
    module has them; [] where it has none, or not all of them."""
    if isinstance(module, str):
        from utils.module_utils import get_module
        module = get_module(module)
    folder = getattr(module, "folder_path", None) if module else None
    data = _props_json(folder).get("ending") if folder else None
    if not isinstance(data, dict) or not data.get("prop"):
        return []
    frames = [_prop_frame(folder, data["prop"], int(n), dot) for n in data.get("twinkle") or ()]
    return frames if frames and all(f is not None for f in frames) else []


def prop_icon(pet_or_module_folder, prop):
    """A prop's first frame trimmed to what is drawn, in colour, for an
    action's tag (the shower whole, the hand), or None."""
    folder = pet_or_module_folder
    key = ("prop_icon", folder, prop)
    if key not in _art:
        pic = _prop_frame(folder, prop, 1, False) if folder else None
        if pic is not None:
            box = pic.get_bounding_rect(min_alpha=1)
            pic = pic.subsurface(box).copy() if box.w and box.h else None
        _art[key] = pic
    return _art[key]


# ---------------------------------------------------------------- the pets
def native(frame):
    """A pet frame at its own pixels (cached by the surface)."""
    if frame is None:
        return None
    key = ("native", id(frame))
    hit = _art.get(key)
    if hit is None or hit[0] is not frame:
        if sum(1 for k in _art if isinstance(k, tuple) and k[0] in ("native", "head")) > 300:
            for k in [k for k in _art if isinstance(k, tuple) and k[0] in ("native", "head")]:
                del _art[k]
        hit = _art[key] = (frame, pixel_art.native_pixels(frame))
    return hit[1]


def head_of(art):
    """(centre x, top y) of a 1x picture's head: its top three rows."""
    key = ("head", id(art))
    hit = _art.get(key)
    if hit is None or hit[0] is not art:
        box = art.get_bounding_rect(min_alpha=1)
        xs = [x for y in range(box.y, min(box.bottom, box.y + 3)) for x in range(box.x, box.right)
              if art.get_at((x, y)).a > 0]
        hit = _art[key] = (art, ((sum(xs) / len(xs)) if xs else box.centerx, box.y))
    return hit[1]


def scaled(pic, factor):
    """*pic* scaled by the whole *factor* (nearest neighbour), cached by
    the surface; an alpha picture is run-length encoded for the Pi (no NEON
    blitters: blending every pixel costs)."""
    if pic is None:
        return None
    if factor <= 1:
        return pic
    key = ("scaled", id(pic), factor)
    hit = _art.get(key)
    if hit is None or hit[0] is not pic:
        if sum(1 for k in _art if isinstance(k, tuple) and k[0] == "scaled") > 160:
            for k in [k for k in _art if isinstance(k, tuple) and k[0] == "scaled"]:
                del _art[k]
        out = pygame.transform.scale(pic, (pic.get_width() * factor, pic.get_height() * factor))
        if out.get_flags() & pygame.SRCALPHA:
            from utils.pygame_utils import rle_accelerate
            rle_accelerate(out)
        hit = _art[key] = (pic, out)
    return hit[1]


def forget():
    """Drop the art (tests; a module rebuilt)."""
    _art.clear()


def log(text):
    runtime_globals.game_console.log("[spa_art] " + text)
