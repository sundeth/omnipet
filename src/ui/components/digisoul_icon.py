"""The DigiSoul families' icons (assets/digisoul/<family>.png) and their
names, for the Status board, the status fields and the evolution shows.

The standalone DigiSoulIcon component was never built and was removed on
2026-11-24."""

import pygame

from core import constants, runtime_globals
from utils.asset_utils import image_load


_sprite_cache = {}


def normalize_digisoul(value):
    """Return the canonical DigiSoul name, or an empty string when unknown."""
    text = str(value or "").strip()
    return next(
        (known for known in constants.DIGISOUL_DNA_TYPES
         if known.casefold() == text.casefold()),
        "",
    )


def load_digisoul_sprite(value, size):
    """Load one global DigiSoul sprite at a square pixel-art size."""
    digisoul = normalize_digisoul(value)
    size = max(1, int(size))
    if not digisoul:
        return None

    key = (digisoul, size)
    cached = _sprite_cache.get(key)
    if cached is not None:
        return cached

    path = f"assets/digisoul/{digisoul.casefold()}.png"
    try:
        sprite = image_load(path).convert_alpha()
        if sprite.get_size() != (size, size):
            sprite = pygame.transform.scale(sprite, (size, size))
    except (FileNotFoundError, pygame.error) as exc:
        runtime_globals.game_console.log(
            f"[DigiSoul] Could not load {path}: {exc}")
        return None

    _sprite_cache[key] = sprite
    return sprite
