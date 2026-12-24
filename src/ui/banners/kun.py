"""
KUN: what the RakuRaku DinoKun's two minigames' banners share (Jokenpo,
ui/banners/jokenpo.py; Study, ui/banners/study.py). Not a set itself.

The device shows no READY and no result words in its Game or its Study, so
the banners are ours, in the device's colours: READY on its red shell, GOOD
in the teal of its background's field, GREAT! in its orange paw, EXCELLENT
in its yellow one, BAD in the slate of its background's columns; the screen
behind them a deep slate. The letters are the devices' standard READY!
(ui.banners.dm20_oem.GLYPHS), as the other minigames' with no READY of
their own.

``MotifReady`` is READY with a motif over the band that takes a step on
each beep from the first (minigame-rework.md, "READY: a step a beep"): the
set's ``motif(step)`` picture (1x, keyed), 0-3 steps, the last from GO on;
Flashy Effects off, READY is still and the motif complete.
"""
from ui import pixel_art
from ui.banners.dm20_oem import GLYPHS
from ui.components.minigame_banners import BAND_H, Banner, beat_steps, ease_back

RED, TEAL, ORANGE, YELLOW, SLATE = (200, 44, 44), (52, 146, 118), (240, 112, 16), (232, 176, 0), (95, 128, 151)
BACKGROUND = ((22, 32, 42), (40, 58, 74))
STRIPES = (46, 66, 82)
#: The motif's foot this far above the band's top edge (1x)
MOTIF_ABOVE = 8


def _banner(word, band, letters, outline, **kw):
    return Banner(word, band, letters, outline, background=BACKGROUND, stripes=STRIPES, glyphs=GLYPHS, **kw)


class MotifReady(Banner):
    """READY! with a motif over the band, a step a beep (see the module
    docstring). ``motif`` is given the steps lit (1-3) and returns the 1x
    picture, keyed."""

    STEPS = 3

    def __init__(self, motif, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.motif = motif

    def draw(self, player, surface, t):
        super().draw(player, surface, t)
        beats = player.beats
        if beats:
            step = beat_steps(beats, t, self.STEPS)
            if step <= 0:
                return
            since = t - beats[min(step, len(beats)) - 1]
        else:
            step, since = self.STEPS, 1.0           # still: complete
        s = player.scale()
        key = ("kun_motif", id(self), step, s)
        picture = player.cache.get(key)
        if picture is None:
            picture = pixel_art.upscale(self.motif(step), s)
            player.remember(key, picture)
        w, h = player.size()
        # Each step drops in a few pixels, as the letters do
        drop = int(-6 * s * (1 - ease_back(since / 0.15))) if beats else 0
        y = (h // 2 - BAND_H // 2 - MOTIF_ABOVE) * s - picture.get_height() + drop
        surface.blit(picture, (w * s // 2 - picture.get_width() // 2, y))


_EXCELLENT = _banner("EXCELLENT", YELLOW, ((255, 255, 255), (255, 246, 214), (255, 224, 140)), (96, 52, 0),
                     sparkles=7)

#: The results (and MEGAHIT, which neither game has: the top grade's)
RESULTS = {
    "bad": _banner("BAD", SLATE, ((220, 228, 236), (176, 190, 204), (132, 150, 168)), (20, 30, 40),
                   slump=True, shine=False),
    "good": _banner("GOOD", TEAL, ((255, 255, 255), (220, 246, 236), (160, 222, 200)), (8, 46, 36)),
    "great": _banner("GREAT!", ORANGE, ((255, 255, 255), (255, 236, 212), (255, 196, 140)), (96, 34, 0),
                     sparkles=4),
    "excellent": _EXCELLENT,
    "megahit": _EXCELLENT,
}


def ready(motif):
    """READY! on the red shell with *motif* over the band."""
    return MotifReady(motif, "READY!", RED, ((255, 255, 255), (255, 226, 222), (255, 176, 168)), (70, 8, 8),
                      background=BACKGROUND, stripes=STRIPES, glyphs=GLYPHS)
