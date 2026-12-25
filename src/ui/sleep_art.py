"""
Sleep art - what the lights look like (utilities/claude/docs/sleep-lights-plan.md;
owner, 2026-11-19): the shared bed, the fridge of a frozen Digimon, the Zz,
the outcome icons of a switch, shared by the Sleep scene and the main screen.

The pictures are in assets/sleep/ at the devices' 16x16 dots
(utilities/claude/build_sleep_art_20261120.py): the bed's tiles L, C and R
(dot ones as the owner drew them, colour ones coloured from the DMC Agumon's
own bed), and the fridge, open then shut (PENC misc/718 and 717; for dot
sprites a dot copy of 718 and the DMX freezer). A dot sprite gets the dot
ones, colour and HD sprites the colour ones.
"""
import os

import pygame

from ui import pixel_art
from utils.asset_utils import image_load

_art = {}
_cache = {}

#: How long the fridge's door stays open after freezing (s)
FRIDGE_OPEN = 0.6

#: The outcome of a switch (utils.sleep_rules.outcome) -> its icon in the
#: strip, and the bar's verb for one Digimon and for several
OUTCOMES = {
    "sleep": ("moon", "sleeps", "sleep"),
    "nap": ("nap", "naps", "nap"),
    "freeze": ("fridge", "freezes", "freeze"),
    "dark": ("dark", "stays up in the dark", "stay up in the dark"),
    "thaw": ("sun", "thaws", "thaw"),
    "sleep_on": ("sun", "sleeps on in the light", "sleep on in the light"),
    "wake": ("sun", "wakes", "wake"),
    "disturb": ("bang", "wakes, disturbed", "wake, disturbed"),
    "light": ("sun", "gets the light", "get the light"),
}

#: Small pixel icons (1x) under the strip's Digimon
ICONS = {
    "moon": (".##..", "##...", "#....", "##...", ".##.."),
    "sun": ("#.#.#", ".###.", "#####", ".###.", "#.#.#"),
    "fridge": ("###", "#.#", "###", "#.#", "###"),
    "dark": ("#####", "#...#", "#...#", "#...#", "#####"),
    "bang": ("#", "#", "#", ".", "#"),
}
ICON_INK = {"moon": (150, 200, 255), "sun": (255, 214, 60), "fridge": (190, 230, 255), "dark": (120, 120, 140),
            "bang": (255, 90, 80)}

Z_BIG = ("####", "..#.", ".#..", "####")
Z_SMALL = ("###", ".#.", "###")
ZZ_COLOR = (200, 225, 255)
TIRED_COLOR = (255, 230, 160)


def _load(name):
    if name not in _art:
        try:
            _art[name] = image_load(os.path.join("assets", "sleep", name.lower() + ".png")).convert_alpha()
        except (pygame.error, FileNotFoundError):
            _art[name] = None
    return _art[name]


def is_dot(pet):
    return getattr(pet, "sprite_format", None) == "Dot"


def fridge(dot, opened, size):
    """The fridge at *size* px (a multiple of 16 keeps its dots whole)."""
    name = ("Fridge_Open" if opened else "Fridge_Shut") + ("_dot" if dot else "")
    key = ("fridge", name, size)
    if key not in _cache:
        art = _load(name)
        _cache[key] = pygame.transform.scale(art, (size, size)) if art else None
    return _cache[key]


def fridge_for(pet, size, now):
    """*pet*'s fridge: open for a moment after it froze, then shut."""
    import time
    since = (now if now is not None else time.monotonic()) - getattr(pet, "_rt_frozen_at", -99.0)
    return fridge(is_dot(pet), 0 <= since < FRIDGE_OPEN, size)


def bed_keys(count):
    return ["L"] + ["C"] * (count - 2) + ["R"]


def bed_tile(key, dot, size):
    name = "Bed_%s%s" % (key, "_dot" if dot else "")
    ck = ("bed", name, size)
    if ck not in _cache:
        art = _load(name)
        _cache[ck] = pygame.transform.scale(art, (size, size)) if art else None
    return _cache[ck]


def head(frame, size):
    """A nap frame above the blanket (the upper half of its 16 dots) at
    *size* px; HD art is trimmed to its drawing first, so it fills the tile
    as a 16-dot sprite fills its frame. Cached per frame."""
    key = ("head", id(frame), size)
    entry = _cache.get(key)
    if entry is not None and entry[0] is frame:
        return entry[1]
    native = pixel_art.native_pixels(frame)
    if native.get_size() == (16, 16):
        big = pygame.transform.scale(native, (size, size))
    else:
        bounds = frame.get_bounding_rect(min_alpha=1)
        art = frame.subsurface(bounds).copy() if bounds.width and bounds.height else frame
        w, h = art.get_size()
        k = size / max(w, h, 1)
        small = pygame.transform.smoothscale(art, (max(1, int(w * k)), max(1, int(h * k))))
        big = pygame.Surface((size, size), pygame.SRCALPHA)
        big.blit(small, ((size - small.get_width()) // 2, size - small.get_height()))
    out = pygame.Surface((size, size), pygame.SRCALPHA)
    out.blit(big, (0, 0), (0, 0, size, size // 2))
    if len(_cache) > 256:
        _cache.clear()
    _cache[key] = (frame, out)
    return out


def draw_bed(surface, pos, frames, dots, size):
    """One bed for the sleepers whose current nap *frames* are given, from
    *pos* (top-left), a tile each: a dot bed when every sleeper is a dot
    sprite (*dots*), else a colour one."""
    dot = all(dots)
    for k, (frame, key) in enumerate(zip(frames, bed_keys(len(frames)))):
        x = pos[0] + k * size
        if frame is not None:
            surface.blit(head(frame, size), (x, pos[1] + max(1, size // 48)))
        tile = bed_tile(key, dot, size)
        if tile is not None:
            surface.blit(tile, (x, pos[1]))


def darkened(frame, amount=0.5):
    """*frame* in the dark (cached per frame)."""
    key = ("dark", id(frame), amount)
    entry = _cache.get(key)
    if entry is not None and entry[0] is frame:
        return entry[1]
    v = int(255 * (1 - amount))
    out = pixel_art.tint(frame, (v, v, min(255, int(v * 1.15))))
    if len(_cache) > 256:
        _cache.clear()
    _cache[key] = (frame, out)
    return out


def icon(name):
    """An outcome icon (1x), or None."""
    rows = ICONS.get(name)
    if rows is None:
        return None
    key = ("icon", name)
    if key not in _cache:
        s = pygame.Surface((len(rows[0]), len(rows)), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch == "#":
                    s.set_at((x, y), ICON_INK[name] + (255,))
        _cache[key] = s
    return _cache[key]


def zz(surface, x, y, phase, color=ZZ_COLOR, dot=1):
    """Two Z rising from (x, y) in two steps, in time with the nap frames
    (*phase* 0 or 1): the small one low, then the big one high."""
    for k, rows in ((0, Z_SMALL), (1, Z_BIG)):
        if k != phase:
            continue
        px, py = x + k * 2 * dot, y - (2 + k * 4) * dot
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch == "#":
                    surface.fill(color, (px + i * dot, py + j * dot, dot, dot))
