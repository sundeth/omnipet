"""
The press - one look and one length for whatever is pressed in the game
(owner, 2026-11-20: "we want a standard animation for all buttons"; "the
effect in scene training was much nicer, apply that to the rest, but make it
fast"; "we want the same behaviour for all inputs on all scenes ... Function
should be global and preferably not implemented per component").

It is the Training menu's start: the pressed thing flashes white, once (the
first FLASH of the press), and swells round its middle and comes back (a half
sine), over FRAMES frames at 30 a second (SECONDS). What is refused (a
disabled tile, a press answered with the cancel sound) shakes sideways and is
dimmed for REFUSE_FRAMES instead.

It is global: the UI manager of every scene runs it.

    UIManager.handle_event   ``before`` / ``after`` round every A, click and
                             tap: what took the press gets the effect on its
                             own rectangle (``target_rect``), the shake when
                             the press was answered with "cancel"
    UIManager.update / draw  ``update`` moves the effects on and calls what
                             waited for one to end; ``draw`` paints them over
                             the finished frame: the pressed rectangle is
                             taken from the frame itself, so nothing has to
                             draw a pressed state of its own

A component says more only when it must:

    press_rect(pos)   what a press lands on (screen; *pos* the pointer's
                      place, None for a key); None: nothing to show
    own_press = True  it shows its presses itself (the tile grid's art, the
                      Library's panes) or asks for them (``play``)

``play(manager, rect, callback=...)`` is the press by hand: a button whose
action must wait for the press (FrameButton: BACK, EXIT), a tab turned by
L / R. ``refuse(manager, rect)`` is the shake by hand.

A press is also given as its *phase*, 0 to 1 (``swell``, ``flash``,
``swollen``, ``whitened``), for what draws its own (the tiles).
"""
import math
import os

import pygame

from core import constants, runtime_globals

#: How long a press lasts: frames at 30 a second, and seconds
FRAMES = 6
SECONDS = FRAMES / 30
#: The share of the press it is white for
FLASH = 0.5
#: How far a small button grows each way at the top of its swell (1x); a
#: tile's art grows TILE_SWELL; in between, GROWTH of the shorter side
SWELL = 2
TILE_SWELL = 6
GROWTH = 0.11
#: A refusal: frames at 30 a second, the shake's reach (1x) and frames a step
REFUSE_FRAMES = 9
SHAKE = 2
SHAKE_STEP = 1.5
#: Nothing larger than this share of the screen is pressed as a whole (a
#: list or a pane that did not say which of its parts took the press)
LARGEST = 0.3
#: The sounds a pressed button's own sound stands for when its action comes
QUIET = ("menu", "cancel")

#: How near the corner's colour a pixel is still what lies round the pressed
#: thing (a level a channel), and the share of the rectangle under which the
#: thing is taken to fill it
OUTSIDE = 28
WHOLE = 0.2

WHITE = (255, 255, 255)

#: Whether an action waits for its press to end. False (the environment's
#: OMNIPET_PRESS_WAIT=0, or set here by a test): every action comes at once,
#: the press is still shown.
WAIT = os.environ.get("OMNIPET_PRESS_WAIT", "1") != "0"


# ---------------------------------------------------------------- phases
def phase(value):
    """*value* as a phase: None when not pressed, 0.5 for a bare True."""
    if value is None or value is False:
        return None
    if value is True:
        return 0.5
    return max(0.0, min(1.0, float(value)))


def stepped(elapsed, length):
    """The phase *elapsed* into a press *length* long, in FRAMES steps (so a
    picture cached by its phase is one of FRAMES); None when it is over."""
    if elapsed < 0 or elapsed >= length:
        return None
    return (int(elapsed / length * FRAMES) + 0.5) / FRAMES


def swell(value, amount=SWELL):
    """Pixels the pressed thing grows each way at this phase."""
    value = phase(value)
    return 0 if value is None else int(round(amount * math.sin(math.pi * value)))


def flash(value):
    """Whether the press is in its white part."""
    value = phase(value)
    return value is not None and value < FLASH


def whitened(surface):
    """*surface*'s shape in white."""
    return pygame.mask.from_surface(surface).to_surface(setcolor=WHITE, unsetcolor=(0, 0, 0, 0))


def swollen(surface, value, amount=SWELL, scale=1):
    """*surface* grown by the swell of this phase (*scale*: the picture's
    pixels a 1x pixel). Draw it centred on where it was."""
    grow = swell(value, amount) * scale
    if not grow:
        return surface
    return pygame.transform.scale(surface, (surface.get_width() + 2 * grow, surface.get_height() + 2 * grow))


# ---------------------------------------------------------------- the effects
class Effect:
    def __init__(self, rect, kind, callback=None, shape=None, amount=None):
        self.rect = pygame.Rect(rect)
        self.kind = kind                # "press" or "refuse"
        self.callback = callback
        self.shape = shape              # a picture the size of rect: what turns white (None: all of it)
        self.amount = amount
        self.frame = 0.0

    @property
    def length(self):
        return FRAMES if self.kind == "press" else REFUSE_FRAMES


def _effects(manager):
    effects = getattr(manager, "_press_effects", None)
    if effects is None:
        effects = manager._press_effects = []
    return effects


def _scale(manager):
    return max(1, int(getattr(manager, "ui_scale", 1) or 1))


def waiting(manager):
    """Whether an action is waiting for its press to end."""
    return any(e.callback is not None for e in _effects(manager))


def then(component, rect, action, wait=True):
    """Press *rect* (in *component*'s own 1x picture), then *action*: what a
    component that draws its own parts (the Library's panes, the shop's
    board) does for a click on one of them or an A on its cursor. The press
    is on what was pressed, taken before the action changes the screen.
    *wait* False: the action at once (a value changed in place, a page
    turned), the press still shown. Without a rectangle, or with one over
    LARGEST of the screen, only the action. False when another action is
    still waiting for its press (the new one is dropped)."""
    manager = getattr(component, "manager", None)
    if rect is None or manager is None:
        action()
        return True
    scale = _scale(manager)
    x, y, w, h = (int(round(v)) for v in rect)
    screen = pygame.Rect(component.rect.x + x * scale, component.rect.y + y * scale, w * scale, h * scale)
    if screen.w * screen.h > LARGEST * manager.screen_size[0] * manager.screen_size[1]:
        action()
        return True
    if not wait or not running(manager):
        play(manager, screen)
        action()
        return True
    if waiting(manager):
        return False
    return play(manager, screen, callback=action, claim=True)


def busy(manager, rect=None):
    """Whether a press is showing (on *rect*, or anywhere)."""
    return any(e.kind == "press" and (rect is None or e.rect == rect) for e in _effects(manager))


def play(manager, rect, callback=None, shape=None, amount=None, sound=None, claim=False):
    """Press *rect* (screen): flash and swell, then *callback*. *shape*: a
    picture the size of *rect* whose shape turns white (a button with round
    corners); *sound*: played now, and the callback's own "menu" or "cancel"
    left out. False when that rectangle is already being pressed."""
    if manager is None or rect is None or (callback is not None and not running(manager)):
        if callback:
            callback()
        return False
    rect = pygame.Rect(rect)
    effects = _effects(manager)
    if any(e.rect == rect for e in effects):
        return False
    if sound:
        runtime_globals.game_sound.play(sound)
        callback = _quiet(callback)
    elif claim:
        # The action brings its own sound when it comes: the game does not
        # answer this press with one of its own (VirtualPetGame.dispatch_input)
        sound_box = runtime_globals.game_sound
        sound_box.play_requests = getattr(sound_box, "play_requests", 0) + 1
    effects.append(Effect(rect, "press", callback, shape, amount))
    return True


def refuse(manager, rect):
    """Shake *rect* (screen): what was pressed cannot be done now."""
    if manager is None or rect is None:
        return False
    rect = pygame.Rect(rect)
    effects = _effects(manager)
    if any(e.rect == rect for e in effects):
        return False
    effects.append(Effect(rect, "refuse"))
    return True


def _quiet(callback):
    """*callback* with its own "menu" / "cancel" left out: the press already
    played the button's sound."""
    if callback is None:
        return None

    def run():
        sound = runtime_globals.game_sound
        real = sound.play
        own = "play" in vars(sound)     # someone else already stands in for it

        def play_other(name, *args, **kwargs):
            if name in QUIET:
                return None
            return real(name, *args, **kwargs)
        sound.play = play_other
        try:
            callback()
        finally:
            if own:
                sound.play = real
            else:
                del sound.play          # back to the class's own
    return run


def running(manager):
    """Whether *manager* is one that runs the effects (its update has been
    called): a callback may wait for a press only then."""
    return manager is not None and WAIT and getattr(manager, "_press_running", False)


def update(manager):
    """Each frame (UIManager.update): the effects move on; what waited for a
    press to end is called."""
    manager._press_running = True
    effects = getattr(manager, "_press_effects", None)
    if not effects:
        return
    step = 30 / max(1, constants.FRAME_RATE)
    done = []
    for effect in list(effects):
        effect.frame += step
        if effect.frame >= effect.length:
            effects.remove(effect)
            if effect.callback:
                done.append(effect.callback)
    for callback in done:
        callback()


def draw(manager, surface):
    """Over the finished frame (UIManager.draw): each pressed rectangle,
    taken from the frame, white and swollen; each refused one shaken."""
    effects = getattr(manager, "_press_effects", None)
    if not effects:
        return
    scale = _scale(manager)
    bounds = surface.get_rect()
    for effect in effects:
        rect = effect.rect.clip(bounds)
        if rect.w <= 0 or rect.h <= 0:
            continue
        picture = surface.subsurface(rect).copy()
        if effect.kind == "refuse":
            dx = (1, 0, -1, 0)[int(effect.frame / SHAKE_STEP) % 4] * SHAKE * scale
            picture.fill((150, 150, 150), special_flags=pygame.BLEND_RGB_MULT)
            surface.blit(picture, (rect.x + dx, rect.y))
            continue
        value = min(1.0, effect.frame / FRAMES)
        if flash(value):
            _whiten(picture)
        amount = effect.amount
        if amount is None:
            amount = max(SWELL, min(TILE_SWELL, int(round(min(rect.w, rect.h) / scale * GROWTH))))
        big = swollen(picture, value, amount, scale)
        surface.blit(big, (rect.x - (big.get_width() - rect.w) // 2, rect.y - (big.get_height() - rect.h) // 2))


def _whiten(picture):
    """Turn the pressed thing in *picture* white, in place: every pixel that
    is not of the colour in the picture's corners (what lies round a button
    with round corners, a hexagon, a chip on its row). A thing that fills its
    rectangle to the corners turns white whole."""
    width, height = picture.get_size()
    outside = picture.get_at((0, 0))
    mask = pygame.mask.from_threshold(picture, outside, (OUTSIDE, OUTSIDE, OUTSIDE, 255))
    mask.invert()
    if mask.count() < WHOLE * width * height:
        picture.fill(WHITE)
    else:
        mask.to_surface(picture, setcolor=WHITE, unsetcolor=None)


# ---------------------------------------------------------------- every press, from the UI manager
def target_rect(manager, component, pos=None):
    """Where a press on *component* lands (screen), or None: its
    ``press_rect(pos)``, else the part under the pointer or the focused part,
    else all of it unless it is large."""
    if component is None or not getattr(component, "visible", True) or not hasattr(component, "rect"):
        return None
    if hasattr(component, "press_rect"):
        return component.press_rect(pos)
    rect = None
    if pos is not None and hasattr(component, "get_mouse_sub_rect"):
        if getattr(component, "use_screen_coordinates", False):
            rect = component.get_mouse_sub_rect(pos)
        else:
            ui_pos = ((pos[0] - manager.ui_offset_x) / manager.ui_scale, (pos[1] - manager.ui_offset_y) / manager.ui_scale)
            rect = component.get_mouse_sub_rect(ui_pos)
            if rect is not None:
                rect = manager.ui_to_screen_rect(pygame.Rect(rect))
    elif pos is None and hasattr(component, "get_focused_sub_rect"):
        rect = component.get_focused_sub_rect()
    rect = pygame.Rect(rect) if rect is not None else pygame.Rect(component.rect)
    screen = manager.screen_size[0] * manager.screen_size[1]
    if rect.w * rect.h > LARGEST * screen:
        return None
    return rect


def before(manager, event):
    """Before the manager routes *event*: for an A, a click or a tap, what is
    about to take it. Hand the result to ``after``."""
    event_type, data = event
    if event_type not in ("A", "LCLICK"):
        return None
    component, pos = None, None
    if event_type == "LCLICK":
        pos = (data or {}).get("pos")
        if pos is None:
            try:
                pos = runtime_globals.game_input.get_mouse_position()
            except Exception:
                pos = None
        if pos is None:
            return None
        # What takes the click, as the manager routes it: the focused
        # component first when the pointer is on it (the focus follows the
        # pointer, and a tap), else the topmost one under the pointer that
        # can take a click. Never one that is merely drawn there (an idle
        # popup's rectangle in the middle of the screen).
        focused = None
        if 0 <= manager.focused_index < len(manager.focusable_components):
            focused = manager.focusable_components[manager.focused_index]
        if (focused is not None and getattr(focused, "visible", True) and hasattr(focused, "rect")
                and focused.rect.collidepoint(pos)):
            component = focused
        else:
            for candidate in reversed(manager.components):
                if (getattr(candidate, "visible", True) and hasattr(candidate, "rect")
                        and candidate.rect.collidepoint(pos)
                        and (getattr(candidate, "focusable", False) or hasattr(candidate, "handle_mouse_click"))):
                    active = getattr(candidate, "is_active", None)
                    if callable(active) and not active():
                        continue
                    component = candidate
                    break
    elif 0 <= manager.focused_index < len(manager.focusable_components):
        component = manager.focusable_components[manager.focused_index]
    if component is None or getattr(component, "own_press", False):
        return None
    sound = runtime_globals.game_sound
    return component, pos, getattr(sound, "play_requests", 0)


def after(manager, token, handled):
    """After the manager routed the event: the press on what took it, or the
    shake when it was answered with "cancel"."""
    if token is None or not handled:
        return
    component, pos, requests = token
    if component not in manager.components:
        return
    try:
        rect = target_rect(manager, component, pos)
    except Exception as exc:                        # a press effect never breaks a press
        runtime_globals.game_console.log(f"[press] {type(component).__name__}: {exc}")
        return
    if rect is None or (pos is not None and not rect.collidepoint(pos)):
        return                          # a click is shown where it landed, or not at all
    sound = runtime_globals.game_sound
    refused = (getattr(sound, "play_requests", 0) != requests
               and getattr(sound, "last_request", None) == "cancel")
    if refused:
        refuse(manager, rect)
    else:
        play(manager, rect)
