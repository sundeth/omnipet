"""
HIGHER_LOWER: the banners of HIGHER OR LOWER (training.higher_lower_training),
the Tamagotchi GEN2's game: Look This Way!'s set (ui.banners.look, the same
words and colours, READY's four hearts) on the GEN2's own print in night blues
(training.look_backdrop.PICTURE_GEN2, the owner's Gen 2 picture).
"""
from ui.banners import kun
from ui.banners.look import LookBanner, make_set
from training.look_backdrop import PICTURE_GEN2


class HigherLowerBanner(LookBanner):
    """A word on the device's jagged band, the GEN2's night print behind it."""

    PRINT = PICTURE_GEN2


class HigherLowerReady(kun.MotifReady, HigherLowerBanner):
    """READY! with the four hearts over the band, one more a beep."""

    STEPS = 4


SET = make_set(HigherLowerBanner, HigherLowerReady)
