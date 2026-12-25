"""
STUDY: the banners of Study (training.study), the RakuRaku DinoKun's lesson,
in the device's colours (ui/banners/kun.py; ours: the device has no READY
and no result words).

READY carries Study's open book over the band (ui.minigames.kun_art's quiz
book), a dot more on its pages on each beep: one, two, three, the count the
game asks for.
"""
import pygame

from ui.banners import kun
from ui.minigames import kun_art

DOT = 3
#: The spots the beeps' dots take (kun_art.quiz_spots: left page, then right)
SPOTS = (4, 9 + 1, 9 + 8)


def motif(step):
    """The book with *step* dots on its pages, keyed (1x)."""
    out = kun_art.quiz_book_picture(DOT).copy()
    spots = kun_art.quiz_spots()
    for k in SPOTS[:step]:
        col, row = spots[k]
        out.fill(kun_art.INK, (col * DOT, row * DOT, DOT, DOT))
    out.set_colorkey(kun_art.KEY, pygame.RLEACCEL)
    return out


SET = dict(kun.RESULTS, ready=kun.ready(motif))
