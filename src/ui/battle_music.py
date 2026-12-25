"""
Battle music (utilities/claude/docs/journeys.md): a round's own song, else a
boss round's journey `boss_music`, else the journey's `music`, looped while
the battle lasts and faded when it ends. Settings > Audio > Battle Music off
plays none. A song is a name looked up as the evolution's are
(ui.evolution.audio.song): the module's music/ first, then assets/music/.

A temporary evolution's song takes over the stream for the rest of the
battle (`yield_to_song`): it plays out its own length and then stops.
"""
from core import game_globals
from ui.evolution import audio

#: (song, module) playing now, or None.
_current = None


def music_on() -> bool:
    return not getattr(game_globals.configuration, "disable_battle_music", False)


def song_for(journey, rnd, boss) -> str:
    """The song of a battle in *journey*'s round *rnd*."""
    if journey is None:
        return ""
    if rnd is not None and rnd.music:
        return rnd.music
    if boss and journey.boss_music:
        return journey.boss_music
    return journey.music


def play(song, module):
    """Play *song* of *module*, looped; one already playing goes on."""
    global _current
    if not song or not music_on():
        stop()
        return
    if _current == (song, module):
        return
    _current = (song, module) if audio.start_music(song, 0.0, module, loops=-1) else None


def yield_to_song():
    """A temporary evolution's song now has the stream."""
    global _current
    _current = None


def stop(fade_ms=600):
    """Fade the battle's music out."""
    global _current
    if _current is not None:
        audio.fade_music(fade_ms)
    _current = None
