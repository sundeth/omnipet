"""
Minigame icons that move (UI rework 3.0, 2026-11-07): the training menu's
tiles (ui.components.minigame_grid) show a minigame's still icon, and while a
tile is under the cursor play its animation, from the still look and back to
it (owner: "the icon must appear static when not focused, but on focus it
should play an animation based on the training itself"). Each in the
minigame's own colours, not the scene's (owner, 2026-11-07).

An icon is a PNG strip made by a builder script (utilities/claude/ui_rework/
build_icons.py, one module a minigame in utilities/claude/ui_rework/icons/),
so it can be edited, and the game only plays it:

    assets/ui/minigame_icons/<key>.png    53x53 frames side by side: the still
                                          icon, its lit still (the tile under
                                          the cursor), then the animation
    assets/ui/minigame_icons/<key>.json   {"frame_ms": 80, "frames": 29}
                                          (frames: the animation's count)

An icon whose look depends on the game's state (Excite's shows today's Xai,
owner 2026-11-08) has variants: a strip per value of a named source, chosen
when the icon is loaded (the training menu loads its icons each time it
opens), the plain strip when the value has none:

    assets/ui/minigame_icons/<key>/variants.json
                                          {"source": "xai", "values": [1, 7]}
                                          source: a game_globals attribute
    assets/ui/minigame_icons/<key>/<value>.png   that value's strip (any
                                          number of animation frames)

    load_icon(key) -> (still, lit, frames, frame_ms) or None

The Battle menu's icons (2026-11-12) are strips of the same kind at their own
sprites' size in assets/ui/battle_icons (load_icon(key, BATTLE_FOLDER)).
"""
import json
import os

import pygame

from utils.asset_utils import image_load

FOLDER = "assets/ui/minigame_icons"
BATTLE_FOLDER = "assets/ui/battle_icons"
SIZE = 53
_icons = {}
_variants = {}


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _variant(key, folder=FOLDER):
    """The strip of *key*'s variant for the source's value now, as (value,
    path); (None, None) when it has no variants or none for the value."""
    if key not in _variants:
        _variants[key] = _read_json(os.path.join(folder, key, "variants.json"))
    spec = _variants[key]
    if not isinstance(spec, dict) or not spec.get("source"):
        return None, None
    from core import game_globals
    value = getattr(game_globals, str(spec["source"]), None)
    if value is None or str(value) not in [str(v) for v in spec.get("values") or []]:
        return None, None
    path = os.path.join(folder, key, f"{value}.png")
    return (str(value), path) if os.path.exists(path) else (None, None)


def load_icon(key, folder=FOLDER):
    """The icon strip of minigame *key* (its variant for the game's state
    now, if it has variants), or None (it keeps its old art). *folder*:
    another set's (BATTLE_FOLDER)."""
    value, variant_path = _variant(key, folder) if folder == FOLDER else (None, None)
    cache_key = (folder, key, value)
    if cache_key in _icons:
        return _icons[cache_key]
    icon = None
    meta_path = os.path.join(folder, f"{key}.json")
    strip_path = variant_path or os.path.join(folder, f"{key}.png")
    if os.path.exists(meta_path) and os.path.exists(strip_path):
        try:
            meta = _read_json(meta_path)
            if meta is None:
                raise ValueError(meta_path)
            strip = image_load(strip_path).convert_alpha()
            size = int(meta.get("size", SIZE))
            count = strip.get_width() // size
            pictures = [strip.subsurface((i * size, 0, size, strip.get_height())).copy() for i in range(count)]
            if len(pictures) >= 2:
                icon = (pictures[0], pictures[1], pictures[2:], int(meta.get("frame_ms", 80)))
        except (OSError, ValueError, pygame.error):
            icon = None
    _icons[cache_key] = icon
    return icon
