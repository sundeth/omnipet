"""
JOKENPO: the banners of Jokenpo (training.jokenpo_training), the RakuRaku
DinoKun's Game, in the device's colours (ui/banners/kun.py; ours: the device
has no READY and no result words).

READY carries the Game's three hands over the band, the player's big hand
as the device draws it (ui.minigames.kun_art), one more on each beep: rock
on the first, paper on the second, scissors on the third, as the device's
hand runs through them while the player chooses.
"""
import pygame

from ui.banners import kun
from ui.minigames import kun_art

#: A dot of the hands, and the gap between them (1x)
DOT = 3
GAP = 10


def motif(step):
    """The first *step* hands in a row, keyed (1x)."""
    pictures = [kun_art.hand_picture(hand, DOT, closed=True) for hand in kun_art.HANDS]
    width = sum(p.get_width() for p in pictures) + GAP * (len(pictures) - 1)
    height = max(p.get_height() for p in pictures)
    out = pygame.Surface((width, height))
    out.fill(kun_art.KEY)
    x = 0
    for k, picture in enumerate(pictures):
        if k < step:
            out.blit(picture, (x, height - picture.get_height()))
        x += picture.get_width() + GAP
    out.set_colorkey(kun_art.KEY, pygame.RLEACCEL)
    return out


SET = dict(kun.RESULTS, ready=kun.ready(motif))
