"""
Sound beats - where a sound's beeps fall, so an animation can keep time with
it (the training's READY, owner 2026-11-07: "make it sync with the sound
beeps").

    ready_beats(duration, sound="training_ready")
                            the sound's beeps, seconds from its start, scaled
                            to *duration* (the READY's own length)

A sound's beeps are found once from its file (the starts of its loud
stretches, as fractions of its length) and cached. Muted, or with the file
unreadable, the READY's measured fractions are used: dmc_sounds/20.wav, 4.0 s,
beeps at 0, 1.0, 2.0 and 3.0 s (the last one long: GO).
"""
import os
import struct
import wave

#: training_ready (dmc_sounds/20.wav), measured 2026-11-07
READY_FRACTIONS = (0.0, 0.25, 0.5, 0.75)
_found = {}


def beat_fractions(path, fallback=READY_FRACTIONS):
    """The starts of *path*'s beeps as fractions of its length (a WAV),
    found once; *fallback* when it cannot be read."""
    if path in _found:
        return _found[path]
    fractions = fallback
    try:
        with wave.open(path) as w:
            n, ch, width, rate = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
            data = w.readframes(n)
        if width == 2 and n:
            samples = struct.unpack("<" + "h" * (n * ch), data)[::ch]
            window = max(1, rate // 100)
            levels = [max(abs(v) for v in samples[i:i + window]) for i in range(0, len(samples), window)]
            peak = max(levels) or 1
            starts, loud = [], False
            for i, level in enumerate(levels):
                now = level > peak * 0.2
                if now and not loud:
                    starts.append(i * window / n)
                loud = now
            if starts:
                fractions = tuple(starts)
    except (OSError, EOFError, wave.Error, struct.error):
        pass
    _found[path] = fractions
    return fractions


def ready_beats(duration, sound="training_ready"):
    """The beeps of *sound* (by its name in GameSound), in seconds, over a
    READY *duration* long."""
    fractions = READY_FRACTIONS
    try:
        from core import constants, runtime_globals
        labels = getattr(getattr(runtime_globals, "game_sound", None), "sound_labels", None) or {}
        number = next((k for k, v in labels.items() if v == sound), 20 if sound == "training_ready" else None)
        if number is not None:
            path = os.path.join(constants.DMC_SOUNDS_PATH, f"{number}.wav")
            if os.path.exists(path):
                fractions = beat_fractions(path)
    except Exception:
        pass
    return tuple(f * duration for f in fractions)
