"""
The phone's window: its size, and how the game's canvas gets onto it.

Two things SDL and pygame leave to the app (2026-12-25, both seen on phones):

* SDL opens a fullscreen window at the size of the whole display. The part of
  it Android gives the app can be smaller (camera cutout, system bars), and SDL
  corrects its window only on DeX and Chromebooks: elsewhere the game was drawn
  larger than the screen until something resized the surface, such as the
  keyboard of the login. :func:`match_window` tells SDL the surface's own size.
* The canvas was enlarged to the device's resolution in software and uploaded
  whole every frame, which took longer than drawing the game. The display is
  opened at the canvas's size with ``pygame.SCALED`` instead: the game draws
  into it, and the GPU enlarges it.
"""

import pygame

from core import runtime_globals

#: Longest wait for Android to settle the window at start (system bars going
#: away, the turn to landscape), and how long a size has to last
SETTLE_MS = 1500
STEADY_MS = 200
_STEP_MS = 40

#: Whether the display is the canvas, enlarged by the GPU
gpu_scaled = False

_activity = None


def _sdl_activity():
    global _activity
    if _activity is None:
        from jnius import autoclass  # type: ignore
        _activity = autoclass("org.libsdl.app.SDLActivity")
    return _activity


def surface_size():
    """(width, height) of the surface Android really gave the game, or None."""
    try:
        view = _sdl_activity().mSurface
        width, height = int(view.getWidth()), int(view.getHeight())
    except Exception:
        return None
    return (width, height) if width > 0 and height > 0 else None


def window_size():
    """(width, height) SDL believes its window has."""
    try:
        size = pygame.display.get_window_size()
        if size[0] > 0 and size[1] > 0:
            return tuple(size)
    except (AttributeError, pygame.error):
        pass
    return pygame.display.get_surface().get_size()


def match_window():
    """Give SDL's window the surface's size when the two differ, the way
    Android's own surfaceChanged does. True when it had to."""
    size = surface_size()
    if size is None or size == window_size():
        return False
    before = window_size()
    try:
        activity = _sdl_activity()
        # The surface as the device's size too: SDL sizes a fullscreen window
        # from that one
        activity.nativeSetScreenResolution(size[0], size[1], size[0], size[1], 60.0)
        activity.onNativeResize()
    except Exception as exc:
        print(f"[Display] window {before} is not the surface's {size}: {exc}")
        return False
    print(f"[Display] window {before} set to the surface's {size}")
    return True


def _settled_size():
    """The surface's size once Android has stopped changing it."""
    start = steady_since = pygame.time.get_ticks()
    size = surface_size()
    if size is None:
        return window_size()
    while True:
        pygame.event.pump()
        pygame.time.wait(_STEP_MS)
        now = pygame.time.get_ticks()
        latest = surface_size() or size
        if latest != size:
            size, steady_since = latest, now
        # The game is landscape: a taller surface has yet to be turned
        if size[0] > size[1] and now - steady_since >= STEADY_MS:
            return size
        if now - start >= SETTLE_MS:
            return size


def canvas_size(size):
    """The 1x canvas for a window of *size*: half of it, in even numbers."""
    return (size[0] // 2) & ~1, (size[1] // 2) & ~1


def open_canvas(size):
    """Make the display a canvas of *size* that the GPU enlarges onto the
    window. False when the device cannot; the canvas is then its own surface,
    enlarged in software (main_android's loop)."""
    global gpu_scaled
    try:
        pygame.display.set_mode(size, pygame.FULLSCREEN | pygame.SCALED)
        gpu_scaled = True
    except Exception as exc:
        print(f"[Display] no GPU scaling, enlarging in software: {exc}")
        pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        gpu_scaled = False
    match_window()
    # SDL closes and reopens the window for its renderer; main_android would
    # take the "hidden" of that for the app going to the background, and wait
    # for a return that never comes. APP_* events are Android's own: kept.
    pygame.event.clear([getattr(pygame, name) for name in ("WINDOWHIDDEN", "WINDOWSHOWN")
                        if hasattr(pygame, name)])
    inp = getattr(runtime_globals, "game_input", None)
    if inp is not None:
        # Touches arrive in the display's pixels
        inp.display_width, inp.display_height = pygame.display.get_surface().get_size()
    return gpu_scaled


def open_window():
    """Open the display at start; returns the window's size."""
    try:
        pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    except Exception:
        pygame.display.set_mode((800, 480))
    size = _settled_size()
    match_window()
    print(f"[Display] surface {surface_size()}, window {window_size()}")
    return size


def present(canvas):
    """Put *canvas* on the screen."""
    display = pygame.display.get_surface()
    if canvas is not display:
        width, height = display.get_size()
        if width <= 0 or height <= 0:
            raise pygame.error(f"zero-size window surface ({width}x{height})")
        if canvas.get_size() != (width, height):
            pygame.transform.scale(canvas, (width, height), display)
        else:
            display.blit(canvas, (0, 0))
    pygame.display.flip()
