"""The mark under a Digimon that sits battles out: a sword crossed out
(owner, 2026-12-18: "when all pets fight is off, show an icon under the
dinkies, maybe a sword with an x over").

A pet of a non-combat module (module.json `non_combat`: the DinoKun) while
the Settings' "All Pets Fight" is off (utils.care_rules.sits_out); never on
an egg. Only where a battle picks its fighters (owner, 2026-12-19: "that
should be just on the pet selector in the battle scene"): the badge under
the pet in the LOCAL/link picker (battle_views.link_common.PickStrip) and
the Adventure trail's party (adventure_trail_view), not on the main screen.
Ours, 1x, scaled by the UI scale and kept (one picture a scale).
"""
import pygame

from core import game_globals
from utils import care_rules

#: The sword (B blade, b its shaded edge, G guard, H grip), 8 x 7 at 1x,
#: outlined, then the cross over it, corner to corner of CROSS_N dots with
#: its own outline (a 12 x 12 picture)
SWORD = ("...Bb...",
         "...Bb...",
         "...Bb...",
         "...Bb...",
         ".GGGGGG.",
         "...HH...",
         "...HH...")
COLOURS = {"B": (226, 230, 238), "b": (150, 156, 172), "G": (232, 184, 72), "H": (146, 94, 52)}
CROSS = (232, 52, 48)
CROSS_N = 10
OUTLINE = (28, 22, 30)
SIZE = CROSS_N + 2

_cache = {}


def shows(pet):
    """Whether *pet* carries the mark."""
    if getattr(pet, "stage", 0) <= 0:
        return False
    from utils.module_utils import get_module   # after the game's own imports
    module = get_module(getattr(pet, "module", ""))
    return care_rules.sits_out(module, getattr(game_globals.configuration, "non_combat_battles", False))


def _outline(pix, points):
    for x, y in list(points):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p = (x + dx, y + dy)
            if p not in pix and 0 <= p[0] < SIZE and 0 <= p[1] < SIZE:
                pix[p] = OUTLINE


def _picture_1x():
    pix = {}
    sx, sy = (SIZE - len(SWORD[0])) // 2, (SIZE - len(SWORD)) // 2
    for y, row in enumerate(SWORD):
        for x, ch in enumerate(row):
            if ch in COLOURS:
                pix[(x + sx, y + sy)] = COLOURS[ch]
    _outline(pix, list(pix))
    cross = []
    for k in range(CROSS_N):
        cross += [(1 + k, 1 + k), (CROSS_N - k, 1 + k)]
    for p in cross:
        pix[p] = CROSS
    _outline(pix, cross)
    out = pygame.Surface((SIZE, SIZE), pygame.SRCALPHA)
    for p, colour in pix.items():
        out.set_at(p, tuple(colour) + (255,))
    return out


def picture(scale):
    """The mark at *scale* (integer, nearest neighbour)."""
    scale = max(1, int(scale))
    pic = _cache.get(scale)
    if pic is None:
        base = _picture_1x()
        pic = pygame.transform.scale(base, (base.get_width() * scale, base.get_height() * scale))
        _cache[scale] = pic
    return pic
