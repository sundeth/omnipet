"""
Evolution cutscene: music and sounds
====================================

Music streams through pygame.mixer.music (no load stall); the effects are
loaded when a cutscene starts (`preload`) and played on free channels. Both
follow the game's sound volume and stay silent when it is 0.

A song is a name, looked up as sprites are: the module's own
music/<name>.ogg (or .wav, .mp3) first, then the game's assets/music/.
assets/music/songs.json (built by utilities/claude/evolution/make_songs.py;
sources in utilities/claude/docs/evolution-cutscene.md) gives the game's
songs a title and a `hit`, the second of the file the white-out falls on
(null or absent: the file plays from its top, the storyboards being timed
to the World tracks), and the `defaults`: Digimon World's song of each kind
of evolution. A module may pick its own for its evolutions, its jogresses
and its item evolutions (module.json `evolution_music`,
`evolution_music_jogress`, `evolution_music_item`; an armor evolution is an
item evolution, a hatching has no music) and per temporary evolution
(`music`). Settings > Audio > Evolution Music off plays none of it: the
device's evolution jingle and xros sounds instead.

  assets/music/
    dw3_evolution.wav     Digimon World 3's evolution music (EVOLUTIO, 160 bpm:
                          bars every 1.5 s from 1.25 s), the default
    dw3_jogress.wav       Digimon World 3's jogress music (JOGRESSE)
    dw2_digivolve.wav     Digimon World 2's digivolve music (2.XAP/JOG00000.XAP,
                          XA channel 0; 160 bpm, one crescendo peaking at 5.1 s),
                          item evolutions
    <name>.ogg            30-second clips of the anime's evolution themes
  assets/evolution/
    dw1_evolution_0-5     Digimon World 1's evolution effects (sound bank 18):
                          0 and 1 as the body starts to come apart, 2-4 one
                          per breaking piece, 5 the swell before the flash
    dw3_digitama.wav      Digimon World 3's Digitama sound
"""
import json
import os

import pygame

from core import game_globals, runtime_globals
from utils.asset_utils import resolve_path, sound_load

FOLDER = os.path.join("assets", "evolution")
MUSIC_FOLDER = os.path.join("assets", "music")
SONGS_FILE = os.path.join(MUSIC_FOLDER, "songs.json")
#: A module's own songs: <module folder>/music/<name><extension>.
MODULE_MUSIC = "music"
MUSIC_EXTENSIONS = (".ogg", ".wav", ".mp3")

EFFECTS = {
    "dw1_start": "dw1_evolution_0.wav",
    "dw1_pulse": "dw1_evolution_1.wav",
    "dw1_shard_a": "dw1_evolution_2.wav",
    "dw1_shard_b": "dw1_evolution_3.wav",
    "dw1_shard_c": "dw1_evolution_4.wav",
    "dw1_swell": "dw1_evolution_5.wav",
    "digitama": "dw3_digitama.wav",
}
#: The module.json field naming a module's song for a kind of evolution. An
#: armor (DigiMental) evolution is an item evolution; a hatching always plays
#: the game's own (no music).
MODULE_FIELDS = {
    "evolution": "evolution_music",
    "jogress": "evolution_music_jogress",
    "item": "evolution_music_item",
    "digimental": "evolution_music_item",
}
#: The music's share of the game's volume. The tracks themselves were raised
#: through a limiter (utilities/claude/evolution/make_audio.py, make_songs.py):
#: as the games mixed them they sat about 15 dB under the device's beeps.
MUSIC_LEVEL = 1.0
#: The fade-in of a song started part-way in (its `hit` seeks into it).
SEEK_FADE_MS = 200

_effects = {}
_songs = None


def volume():
    """The game's sound volume, 0 to 1."""
    return max(0, min(10, game_globals.configuration.sound_volume or 0)) / 10


def evolution_music_on():
    """Whether evolutions play music (settings > Audio > Evolution Music);
    off, they play the device's evolution and xros sounds."""
    return not getattr(game_globals.configuration, "disable_evolution_music", False)


# ----------------------------------------------------------------------
# Songs
# ----------------------------------------------------------------------

def songs():
    """assets/music/songs.json, read once: {"defaults": .., "songs": ..}."""
    global _songs
    if _songs is None:
        try:
            with open(resolve_path(SONGS_FILE), encoding="utf-8") as fh:
                _songs = json.load(fh)
        except (OSError, ValueError) as exc:
            runtime_globals.game_console.log(f"[Evolution] songs.json unavailable: {exc}")
            _songs = {}
        _songs.setdefault("defaults", {})
        _songs.setdefault("songs", {})
    return _songs


def _music_file(folder, key):
    """The file of song *key* in *folder*, or ""."""
    for extension in MUSIC_EXTENSIONS:
        path = os.path.join(folder, key + extension)
        if os.path.isfile(path):
            return path
    return ""


def _game_module(module):
    """*module* as a GameModule: one already, or its name."""
    if isinstance(module, str):
        return (getattr(runtime_globals, "game_modules", None) or {}).get(module) if module else None
    return module


def game_song_names():
    """The game's songs: songs.json's order, then any other file of
    assets/music/."""
    names = list(songs()["songs"])
    try:
        files = sorted(os.listdir(resolve_path(MUSIC_FOLDER)))
    except OSError:
        files = []
    for name, extension in (os.path.splitext(f) for f in files):
        if extension.lower() in MUSIC_EXTENSIONS and name not in names:
            names.append(name)
    return names


def song(key, module=None):
    """Song *key* as {title, file, hit} (file: a path to open): *module*'s
    own music/ (a GameModule or its name) first, then the game's; None if
    neither has it."""
    if not key:
        return None
    module = _game_module(module)
    folder = getattr(module, "folder_path", "") if module is not None else ""
    path = _music_file(os.path.join(folder, MODULE_MUSIC), key) if folder else ""
    if path:
        return {"title": key, "file": path, "hit": None}
    path = _music_file(resolve_path(MUSIC_FOLDER), key)
    if not path:
        return None
    entry = songs()["songs"].get(key) or {}
    return {"title": entry.get("title", key), "file": path, "hit": entry.get("hit")}


def default_song(kind):
    """The song of a kind of evolution when the module names none."""
    return songs()["defaults"].get(kind, "")


def module_song(module, kind):
    """The song a module names for a kind of evolution, "" for the default;
    a name neither the module nor the game has counts as none."""
    module = _game_module(module)
    key = str(getattr(module, MODULE_FIELDS.get(kind, ""), "") or "") if module is not None else ""
    return key if song(key, module) else ""


def song_offset(key, white_at, module=None):
    """Where the song plays from so its `hit` falls on the white-out at
    *white_at* seconds: positive, seconds into the file to start at;
    negative, seconds to wait before starting it; 0 with no hit."""
    entry = song(key, module)
    hit = entry.get("hit") if entry else None
    return float(hit) - float(white_at) if hit is not None and white_at is not None else 0.0


# ----------------------------------------------------------------------
# Playback
# ----------------------------------------------------------------------

def preload(names):
    """Load the effects a cutscene will cue, before it starts playing."""
    for name in names:
        if name in EFFECTS and name not in _effects:
            try:
                _effects[name] = sound_load(os.path.join(FOLDER, EFFECTS[name]))
            except (pygame.error, OSError) as exc:
                runtime_globals.game_console.log(f"[Evolution] sound {name} unavailable: {exc}")
                _effects[name] = None


def play(name):
    """Play an effect: one of EFFECTS, else one of the game's own sounds.
    Returns its channel, or None."""
    level = volume()
    if not level:
        return None
    if name not in EFFECTS:
        return runtime_globals.game_sound.play(name)
    preload((name,))
    sound = _effects.get(name)
    if sound is not None:
        sound.set_volume(level)
        return sound.play()
    return None


def stop(name, fade_ms=200):
    """Fade out an effect a cutscene played (one of EFFECTS, or one of the
    game's own sounds): the device's death sound alone runs 58 s, far past
    any storyboard."""
    if name in EFFECTS:
        sound = _effects.get(name)
    else:
        sound = (getattr(runtime_globals.game_sound, "sounds", None) or {}).get(name)
    if isinstance(sound, pygame.mixer.Sound):
        try:
            sound.fadeout(max(1, int(fade_ms)))
        except pygame.error:
            pass


def start_music(key, start=0.0, module=None, loops=0):
    """Start song *key* (*module*'s own first), *start* seconds into it,
    *loops* more times (-1: until stopped); False when there is no such song
    or it cannot play (no mixer, muted)."""
    level = volume()
    entry = song(key, module)
    if not level or not entry:
        return False
    try:
        if not pygame.mixer.get_init():
            return False
        # Playing over music that is still fading out waits for the fade to
        # finish (SDL_mixer): 300 ms frozen when one cutscene follows another.
        pygame.mixer.music.stop()
        pygame.mixer.music.load(entry["file"])
        pygame.mixer.music.set_volume(level * MUSIC_LEVEL)
        start = max(0.0, float(start))
        try:
            # Seeked in, the song starts mid-phrase: a short fade-in, no click.
            pygame.mixer.music.play(loops=loops, start=start, fade_ms=SEEK_FADE_MS if start > 0.05 else 0)
        except pygame.error:
            pygame.mixer.music.play(loops=loops)   # a format that cannot seek: from the top
    except (pygame.error, KeyError) as exc:
        runtime_globals.game_console.log(f"[Evolution] music {key} unavailable: {exc}")
        return False
    return True


def fade_music(ms):
    """Fade the music out over *ms* milliseconds (returns at once)."""
    try:
        if pygame.mixer.get_init() and pygame.mixer.music.get_busy():
            pygame.mixer.music.fadeout(max(1, int(ms)))
    except pygame.error:
        pass
