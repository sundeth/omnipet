"""
FX settings - the player's two switches for the minigames' extra motion
(owner, 2026-11-08), read the same way everywhere:

    from ui.fx_settings import flashy, animated_backgrounds

    flashy()                the flashy effects: particles (sparks, bursts,
                            muzzle flashes, rings), shakes, banners that move,
                            the impact screen's extras, the pets' lunges and
                            the special attacks' cut-in, press shows. Off: as
                            the minigames were before 1.1 -- still READY and
                            result screens, still COUNT screens, no particles
                            (settings: Gameplay > Flashy Effects)
    animated_backgrounds()  the minigames' backgrounds moving a little (a sky
                            drifting, clouds, chasing bulbs). Off: the same
                            backgrounds, still (Gameplay > Animated BGs)

Both default on. Each is read when drawn, so a change in the settings shows
at once.
"""
from core import game_globals


def _config(name):
    configuration = getattr(game_globals, "configuration", None)
    return bool(getattr(configuration, name, True)) if configuration is not None else True


def flashy():
    """Whether the flashy effects play (Gameplay > Flashy Effects)."""
    return _config("flashy_animations")


def animated_backgrounds():
    """Whether the minigames' backgrounds move (Gameplay > Animated BGs)."""
    return _config("animated_backgrounds")
