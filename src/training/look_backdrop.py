"""
Look This Way!'s background (training only): the Tamagotchi GEN1's own, the
print round its screen (modules/TAMA/backgrounds/bg_tama.png, 96 x 96, the
owner's picture of 2026-12-21: yellow bands of hearts and flowers over and
under a pink and blue band), redrawn at two pixels a dot as the mockup the
owner approved draws its module's background (utilities/claude/ui_rework/
look_mockup.py).

Look This Way! is every module's training, but it is the Tamagotchi's game,
so it plays on the Tamagotchi's background whoever plays it (as Jokenpo on
the DinoKun's, training.kun_backdrop). Where the module is not installed the
print's three colours stand in, in its bands.

    Print        the play's: the picture laid in rows from the play's top
                 (its yellow band under the eggs), each copy beside the next
                 mirrored so the bands run on unbroken to the screen's edges;
                 it drifts slowly sideways (Gameplay > Animated BGs)
    night()      the banners': the same picture in night blues, the print's
                 paper NIGHT and its pictures NIGHT_EGG

HIGHER OR LOWER, the GEN2's game (training.higher_lower_training), plays the
same way on the GEN2's own print (bg_tama2.png, the owner's Gen 2 picture of
2026-12-22: pink bands of stars over and under a yellow and blue swirl):
every function here takes the picture's *name*, PICTURE by default.

Pi budget: the row is built once a screen at the screen's whole scale and
kept for the session; a frame is one blit.
"""
import os

import pygame

from core import runtime_globals
from training.kun_backdrop import box
from ui import pixel_art
from ui.fx_settings import animated_backgrounds

#: The module whose background it is, and the picture's size (dots)
MODULE = "TAMA"
PICTURE = "bg_tama.png"
#: The GEN2's (HIGHER OR LOWER's)
PICTURE_GEN2 = "bg_tama2.png"
DOTS = 96
#: Pixels a dot at 1x (the mockup's)
DOT = 2
#: The print's three colours (utilities/TAMAGOTCHI/tools/owner_background.py)
YELLOW, BLUE, PINK = (254, 251, 198), (185, 227, 249), (247, 199, 221)
#: ... and the GEN2's
GEN2_PINK, GEN2_YELLOW, GEN2_BLUE = (244, 201, 228), (255, 252, 171), (214, 237, 251)
#: Behind a banner: the paper, the rest
NIGHT, NIGHT_EGG = (24, 54, 104), (32, 68, 124)
#: The drift (px a second, 1x)
DRIFT = 5.0


def _module_picture(name=PICTURE):
    """The module's own picture *name* (DOTS square), or None."""
    folders = []
    module = (getattr(runtime_globals, "game_modules", None) or {}).get(MODULE)
    if module is not None and getattr(module, "folder_path", None):
        folders.append(module.folder_path)
    folders.append(os.path.join("modules", MODULE))
    for folder in folders:
        path = os.path.join(folder, "backgrounds", name)
        try:
            from utils.asset_utils import resolve_path
            path = resolve_path(path)
        except Exception:
            pass
        if os.path.exists(path):
            try:
                art = pygame.image.load(path)
            except pygame.error:
                continue
            out = pygame.Surface((DOTS, DOTS))
            out.blit(pygame.transform.scale(art, (DOTS, DOTS)), (0, 0))
            return out
    return None


def _stand_in(name=PICTURE):
    """The print's bands in its colours: yellow, blue over pink, yellow
    (the GEN2's: pink, yellow and blue, pink)."""
    out = pygame.Surface((DOTS, DOTS))
    if name == PICTURE_GEN2:
        out.fill(GEN2_PINK)
        out.fill(GEN2_YELLOW, (0, 20, DOTS, 28))
        out.fill(GEN2_BLUE, (0, 48, DOTS, 22))
        return out
    out.fill(YELLOW)
    out.fill(BLUE, (0, 20, DOTS, 26))
    out.fill(PINK, (0, 46, DOTS, 25))
    return out


_PICTURES = {}


def picture(night=False, name=PICTURE):
    """The picture *name* (DOTS square, 1x a dot); *night*: in the banners'
    blues."""
    key = (name, bool(night))
    found = _PICTURES.get(key)
    if found is None:
        day = _PICTURES.get((name, False))
        if day is None:
            day = _PICTURES[(name, False)] = _module_picture(name) or _stand_in(name)
        if not night:
            return day
        found = day.copy()
        paper = found.get_at((0, 0))[:3]
        egg = pygame.Surface(found.get_size())
        egg.fill(NIGHT_EGG)
        mask = pygame.mask.from_threshold(found, paper, (10, 10, 10, 255))
        found.blit(egg, (0, 0))
        mask.to_surface(found, setcolor=NIGHT, unsetcolor=None)
        _PICTURES[key] = found
    return found


def row(w, h, top, night=False, name=PICTURE):
    """The picture *name* at DOT px a dot in rows from *top* (1x), each copy
    beside the next mirrored, *w* + a mirrored pair wide and *h* tall (1x)."""
    tile = pixel_art.upscale(picture(night, name), DOT)
    pair = pygame.Surface((2 * tile.get_width(), tile.get_height()))
    pair.blit(tile, (0, 0))
    pair.blit(pygame.transform.flip(tile, True, False), (tile.get_width(), 0))
    pw, ph = pair.get_size()
    out = pygame.Surface((w + pw, h))
    y = top % ph - ph
    while y < h:
        x = 0
        while x < out.get_width():
            out.blit(pair, (x, y))
            x += pw
        y += ph
    return out, pw


class Print:
    """The play's background (see the module docstring)."""

    #: Built rows, kept for the session: (screen w, h, scale, night, name)
    #: -> (picture at the screen's scale, the mirrored pair's width at 1x)
    _built = {}

    def __init__(self, night=False, name=PICTURE):
        self.night = night
        self.name = name

    @staticmethod
    def scale():
        return max(1, int(runtime_globals.UI_SCALE))

    def built(self):
        s = self.scale()
        key = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, s, self.night, self.name)
        found = Print._built.get(key)
        if found is None:
            w, h = -(-runtime_globals.SCREEN_WIDTH // s), -(-runtime_globals.SCREEN_HEIGHT // s)
            bx, by, _side = box(w, h)
            out, pw = row(w, h, by, self.night, self.name)
            out = pixel_art.upscale(out, s)
            if pygame.display.get_surface() is not None:
                out = out.convert()
            if len(Print._built) > 6:
                Print._built.clear()
            found = Print._built[key] = (out, pw, bx)
        return found

    def prepare(self):
        self.built()
        return self

    def draw(self, surface):
        out, pw, bx = self.built()
        s = self.scale()
        t = pygame.time.get_ticks() / 1000.0 if animated_backgrounds() else 0.0
        # the picture's first copy at the play's left, then drifting right
        x = (bx + int(t * DRIFT)) % pw - pw
        surface.blit(out, (x * s, 0))
