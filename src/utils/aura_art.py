"""
The Aura round a Digimon: the Digivice iC/Burst's own outline, coloured.

On the devices the Aura is one picture: the Aura item of the iC 10X and 20X
"wraps" the Digimon in it, and the Burst's Air Signal gives it for 4-8 waves
and with its F-Burst (utils.burst_utils). `assets/pet/aura.png` is that
picture as filmed, a pixel a dot, black on transparent
(utilities/IC/make_aura_sprite_20261202.py): 24 x 24 dots, flame tongues
over the Digimon and a wavy line down each side to its feet. The Digimon's
16 x 16 box sits in it at (4, 8): four dots of Aura each side, eight above.

Here it is drawn behind the pet's sprite at the sprite's size (a dot is a
sixteenth of the sprite's width), in fire colours by row: red-orange tongues,
amber, then gold down the sides. Keyed, no per-pixel alpha (the Pi's budget),
made once a size. Still with Gameplay > Flashy Effects off; on, the tongues
trade their two colours every FLICKER_S (0.4 s: slower than the flash rule's
0.2 s a state, and only the top rows change).

Drawn on the main screen (an Aura item worn: utils.accessory_utils) and in
battle (the item worn, or the Air Signal's Aura: battle.battle_encounter).
"""

import os
import time

import pygame

from utils.asset_utils import image_load

AURA_PATH = os.path.join("assets", "pet", "aura.png")
#: The picture's size and the Digimon's box in it, in dots
SIZE = 24
BOX = 16
PET_AT = (4, 8)
#: The colours, a row of the picture a colour: (up to this row, colour)
TONES = (
    (3, (232, 72, 28)),      # the tongues' tips
    (6, (246, 128, 28)),     # the tongues
    (12, (252, 176, 36)),    # the shoulders
    (SIZE, (248, 204, 52)),  # down the sides
)
#: Flashy Effects on: the tongues' two colours trade places this often (s)
FLICKER_S = 0.4
_KEY = (255, 0, 255)

_dots = {}        # path -> the picture's rows of dots (lists of bools), or None
_pictures = {}    # (path, width, height, flipped, phase) -> keyed surface


def _rows(path):
    if path not in _dots:
        rows = None
        try:
            if os.path.isabs(path):
                picture = pygame.image.load(path)
            else:
                picture = image_load(path)
            mask = pygame.mask.from_surface(picture, 127)
            w, h = mask.get_size()
            rows = [[bool(mask.get_at((x, y))) for x in range(w)] for y in range(h)]
        except (pygame.error, FileNotFoundError, OSError):
            rows = None
        _dots[path] = rows
    return _dots[path]


def tone(row, phase=0):
    """The colour of the picture's *row*; *phase* 1 trades the tongues'."""
    index = next(k for k, (last, _c) in enumerate(TONES) if row < last)
    if phase and index < 2:
        index = 1 - index
    return TONES[index][1]


def phase_now():
    """0, or with Flashy Effects on 0 and 1 by turns every FLICKER_S."""
    from ui.fx_settings import flashy
    if not flashy():
        return 0
    return int(time.monotonic() / FLICKER_S) % 2


def offset(width, height):
    """Where the picture goes from the sprite's top-left: (dx, dy)."""
    return (-round(width * PET_AT[0] / BOX), -round(height * PET_AT[1] / BOX))


def picture(width, height, flipped=False, phase=0, path=AURA_PATH):
    """The Aura for a *width* x *height* sprite, keyed; None without the art."""
    key = (path, width, height, bool(flipped), phase)
    if key not in _pictures:
        rows = _rows(path)
        surface = None
        if rows:
            if len(_pictures) > 48:
                _pictures.clear()
            n = len(rows[0])
            w, h = round(width * n / BOX), round(height * len(rows) / BOX)
            surface = pygame.Surface((w, h))
            surface.fill(_KEY)
            for j, row in enumerate(rows):
                y0, y1 = round(j * h / len(rows)), round((j + 1) * h / len(rows))
                color = tone(j, phase)
                for i, on in enumerate(row):
                    if on:
                        c = n - 1 - i if flipped else i
                        x0, x1 = round(c * w / n), round((c + 1) * w / n)
                        surface.fill(color, (x0, y0, x1 - x0, y1 - y0))
            if pygame.display.get_surface() is not None:
                surface = surface.convert()
            surface.set_colorkey(_KEY, pygame.RLEACCEL)
        _pictures[key] = surface
    return _pictures[key]


def draw(surface, size, pos, flipped=False, phase=None, path=AURA_PATH):
    """The Aura behind a sprite of *size* drawn at *pos*; draw it first."""
    width, height = size
    art = picture(width, height, flipped, phase_now() if phase is None else phase, path)
    if art is None:
        return
    dx, dy = offset(width, height)
    surface.blit(art, (pos[0] + dx, pos[1] + dy))


def reset():
    """Forget the loaded picture (tests, a module reload)."""
    _dots.clear()
    _pictures.clear()

