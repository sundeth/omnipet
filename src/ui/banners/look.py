"""
LOOK: the banners of Look This Way! (training.look_training), the first
Tamagotchi's game, as the mockup the owner approved draws them (utilities/
claude/ui_rework/look_mockup.py; ours: the device has no READY and no result
words).

The band has the jagged white edge of the device's picture (its paper,
ui.minigames.look_art.PAPER); behind it the Tamagotchi's background in night
blues (training.look_backdrop.night). READY in the device's shell blue,
EXCELLENT gold, GREAT! pink, GOOD green, BAD slate. The letters are the
devices' standard READY! (ui.banners.dm20_oem.GLYPHS), as the other
minigames' with no READY of their own.

READY carries the device's four hearts over the band, one filled on each
beep from the first (ui.banners.kun.MotifReady: "a step a beep"), as the
device's hearts flash in before its game; Flashy Effects off, all four.
"""
import pygame

from ui import pixel_art
from ui.banners import kun
from ui.banners.dm20_oem import GLYPHS
from ui.components.minigame_banners import BAND_H, Banner
from ui.minigames import look_art

#: The band's teeth and its paper line (1x)
TEETH, LINE = 3, 4


class LookBanner(Banner):
    """A word on the device's jagged band, the night print behind it."""

    #: The print behind it (training.look_backdrop: the GEN1's; HIGHER OR
    #: LOWER's set, ui.banners.higher_lower, the GEN2's)
    PRINT = "bg_tama.png"

    def _background(self, player, open_width=None):
        s = player.scale()
        w, h = player.size()
        key = ("look_bg", id(self), open_width, s, w, h)
        picture = player.cache.get(key)
        if picture is None:
            from training.kun_backdrop import box
            from training.look_backdrop import row
            out = pygame.Surface((w, h))
            bx, by, _side = box(w, h)
            night, pw = row(w, h, by, night=True, name=self.PRINT)
            out.blit(night, (bx % pw - pw, 0))
            self._band(out, w, h, open_width)
            picture = pixel_art.upscale(out, s) if s > 1 else out
            player.remember(key, picture)
        return picture

    def _band(self, out, w, h, open_width=None):
        y0 = h // 2 - BAND_H // 2
        width = w if open_width is None else max(2, int(open_width))
        x0 = w // 2 - width // 2
        clip = out.get_clip()
        out.set_clip(pygame.Rect(x0, y0, width, BAND_H))
        out.fill(look_art.PAPER, (x0, y0 + TEETH, width, LINE))
        out.fill(look_art.PAPER, (x0, y0 + BAND_H - TEETH - LINE, width, LINE))
        out.fill(self.band, (x0, y0 + TEETH + LINE, width, BAND_H - 2 * (TEETH + LINE)))
        for x in range(0, w, 8):
            out.fill(look_art.PAPER, (x + 2, y0, 4, TEETH))
            out.fill(look_art.PAPER, (x + 2, y0 + BAND_H - TEETH, 4, TEETH))
        out.set_clip(clip)


class LookReady(kun.MotifReady, LookBanner):
    """READY! with the four hearts over the band, one more a beep."""

    STEPS = 4


def motif(step):
    """READY's hearts, the first *step* of four filled (1x, keyed)."""
    out = look_art.hearts(step)
    out.set_colorkey(look_art.KEY, pygame.RLEACCEL)
    return out


def _banner(cls, word, band, letters, outline, *args, **kw):
    return cls(*args, word, band, letters, outline, glyphs=GLYPHS, **kw)


def make_set(banner, ready):
    """The set on *banner*'s print, READY! a *ready*."""
    excellent = _banner(banner, "EXCELLENT", (240, 178, 10), ((255, 255, 255), (255, 246, 214), (255, 224, 140)),
                        (96, 52, 0), sparkles=7)
    return {
        "ready": _banner(ready, "READY!", look_art.SHELL, ((255, 255, 255), (255, 246, 190), (255, 220, 70)),
                         (16, 48, 96), motif),
        "bad": _banner(banner, "BAD", (104, 132, 166), ((224, 232, 240), (182, 198, 214), (138, 158, 180)),
                       (20, 32, 48), slump=True, shine=False),
        "good": _banner(banner, "GOOD", (62, 160, 120), ((255, 255, 255), (222, 248, 234), (162, 226, 198)),
                        (8, 52, 36)),
        "great": _banner(banner, "GREAT!", (238, 110, 132), ((255, 255, 255), (255, 232, 236), (255, 190, 204)),
                         (96, 14, 40), sparkles=4),
        "excellent": excellent,
        "megahit": excellent,
    }


SET = make_set(LookBanner, LookReady)
