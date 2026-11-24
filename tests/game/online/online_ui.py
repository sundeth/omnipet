# -*- coding: utf-8 -*-
"""Driving the online scenes for the tests in this folder (not a test file).

Worker threads in the online screens (the Shop's stock, the arena's and the
login's requests) change what they show themselves, so the tests never run frames while a worker may still be running: they wait
for its effect first (`wait_for`, a bounded wall-clock poll without frames)
and only then step the game (`env.frames`).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUPPORT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "support")
if SUPPORT not in sys.path:
    sys.path.insert(0, SUPPORT)

from fake_omninet import wait_for  # noqa: E402,F401


def components(game):
    """Every component of the scene's UI managers (views included)."""
    from harness import managers
    out = []
    for mgr in managers(game.scene):
        out.extend(mgr.components)
    return out


def buttons(game, visible=True):
    from ui.components.button import Button
    return [c for c in components(game) if isinstance(c, Button)
            and (not visible or getattr(c, "visible", True))]


def button(game, text):
    """The visible button whose text is *text* (case-insensitive), or None."""
    want = text.casefold()
    for b in buttons(game):
        if str(getattr(b, "text", "")).casefold() == want:
            return b
    return None


def labels(game):
    """Texts of the visible labels, in order."""
    from ui.components.label import Label
    return [str(getattr(c, "text", "")) for c in components(game)
            if isinstance(c, Label) and getattr(c, "visible", True)]


def tap_button(env, game, text, frames=2):
    """Tap the button labelled *text*; fails loudly when it is missing or
    disabled (a disabled button ignores the tap in the game too)."""
    b = button(game, text)
    if b is None:
        raise AssertionError(f"no visible button {text!r}; have "
                             f"{[getattr(x, 'text', '') for x in buttons(game)]}")
    if not getattr(b, "enabled", True):
        raise AssertionError(f"button {text!r} is disabled")
    env.tap(game, b.rect.center)
    if frames:
        env.frames(game, frames)
    return b


def type_text(game, text):
    """Type *text* into the focused field as a keyboard does (TEXTINPUT)."""
    import pygame
    for ch in text:
        game.scene.handle_event(pygame.event.Event(pygame.TEXTINPUT, text=ch))


def type_into(env, game, field, text, release=True):
    """Tap *field* (a TextInput or CodeEntry) to focus it, type, then tap an
    empty spot so the on-screen keyboard (touch mode) closes again: while it
    is open it covers the buttons at the bottom of the form."""
    pos = field.rect.center
    if hasattr(field, "_get_char_rect"):         # CodeEntry: tap its first box
        box = field._get_char_rect(0)
        pos = (field.rect.x + box.centerx, field.rect.y + box.centery)
    env.tap(game, pos)
    env.frames(game, 1)
    if not getattr(field, "focused", False):
        raise AssertionError(f"tapping {type(field).__name__} did not focus it")
    type_text(game, text)
    if release:
        env.tap(game, (3, 40))
        env.frames(game, 1)
        if getattr(field, "focused", False):
            raise AssertionError("a tap outside did not close the keyboard")


def view(game):
    """The scene's current view name, once that view exists (the Battle
    scene's views; None on a scene without views).

    A scene sets the name before it builds the view, and workers may change
    views from their own thread: until the new view object is in place this
    answers None."""
    scene = game.scene
    name = getattr(scene, "current_view_name", None)
    current = getattr(scene, "current_view", None)
    if name is None or current is None:
        return None
    return name


def scene_name(game):
    return type(game.scene).__name__


def login_tab(env, game, label, frames=2):
    """Tap the login scene's tab *label* (SIGN IN, REGISTER or LINK)."""
    from scenes.scene_login import TABS
    index = [name for name, _phase in TABS].index(label)
    env.tap(game, game.scene.tabs.screen_rect(index).center)
    if frames:
        env.frames(game, frames)


def login_messages(game):
    """What the login scene says: the text its requests gave (LoginFlow's)
    and the line shown for it (the description bar's)."""
    scene = game.scene
    said = [getattr(scene, "_error_text", "") or ""]
    if getattr(scene, "_message", None):
        said.append(scene._message[0])
    bar = getattr(scene, "description_bar", None)
    if bar is not None:
        said.append(str(getattr(bar, "text", "")))
    return said


def until_routed(env, game, max_frames=120):
    """Frames until the login scene has handed over (after its OK!)."""
    return pump(env, game, lambda: scene_name(game) != "SceneLogin", max_frames)


def busy_workers():
    """The game's worker threads still running (Python names an unnamed
    thread "Thread-N (target)"; the fake server's own threads are left out)."""
    import threading
    return [t for t in threading.enumerate()
            if t.is_alive() and t is not threading.current_thread()
            and t.name.startswith("Thread-") and "(" in t.name
            and "process_request_thread" not in t.name]


def idle(timeout=5.0):
    """Wait (bounded) until no game worker thread is running."""
    return wait_for(lambda: not busy_workers(), timeout)


def settle(env, game, cond, timeout=10.0, frames=2):
    """Wait (no frames) until *cond* and the workers are done, then step
    *frames*; returns cond()."""
    ok = wait_for(cond, timeout)
    idle()
    if frames:
        env.frames(game, frames)
    return ok


def pump(env, game, cond, max_frames=120):
    """Step frames until *cond* (for effects that need update() to run)."""
    for _ in range(max_frames):
        if cond():
            return True
        env.frames(game, 1)
    return bool(cond())


def progress_mode(env, player_id=None):
    """Progress Mode with the mode preference saved (as after setup). The
    account's save holds the fixture party: the state in memory is taken as
    loaded from its folder, since save() writes only to the folder load()
    read (a login loads it in the game)."""
    gg = env.gg
    gg.game_mode = gg.GAME_MODE_PROGRESS
    gg.player_id = player_id
    gg._loaded_save_dir = gg.get_save_dir()
    with_quiet(gg.save_game_mode_preference)


def with_quiet(fn, *a, **k):
    from harness import quiet
    with quiet():
        return fn(*a, **k)


# ---------------------------------------------------------------- the Shop
# The Shop scene (scenes.scene_shop: the Connect scene's successor, 1.1) is a
# board drawn on one canvas (ui.components.shop_board): the tests move about
# it as a keyboard player does (A, B, UP/DOWN, L/R) and read what it shows
# from its stock (scenes.shop_views.stock): a shelf's status and goods, a
# good's state, count and label, the line the description bar says.

def shop(env, shelf=None, frames=2):
    """A game on the Shop, inside Omninet's shop on *shelf* ("items",
    "modules", ...: runtime_globals.shop_start) when given, else on the
    front. The tests move about it by keys, so the input mode is the
    keyboard's (as a key press makes it in the game)."""
    env.rg.INPUT_MODE = env.rg.KEYBOARD_MODE
    env.rg.shop_start = shelf
    game = env.game("shop")
    env.frames(game, frames)
    return game


def act(env, game, action, frames=16):
    """A button as the input manager hands it on, then *frames* (a press's
    action comes when the press is over: ui.press, 0.2 s, 12 frames at the
    game's 60 a second)."""
    env.press(game, action)
    if frames:
        env.frames(game, frames)


def shelf_settled(env, game, timeout=10.0):
    """Wait until the shelf on screen has its listing (or failed it), and
    every picture fetch is over."""
    board = game.scene.board
    return settle(env, game, lambda: board.shelf.status in ("ready", "failed"), timeout)


def open_shelf(env, game, key, timeout=10.0):
    """Inside Omninet's shop: R until shelf *key* is on screen, loaded."""
    board = game.scene.board
    for _ in range(len(board.secs)):
        if board.shelf.key == key:
            break
        act(env, game, "R", frames=2)
    if board.shelf.key != key:
        raise AssertionError(f"no shelf {key!r}")
    return shelf_settled(env, game, timeout)


def goods(game):
    return [good.name for good in game.scene.board.shelf.goods]


def pick(env, game, name):
    """DOWN / UP along the shelf until *name* is the good shown large."""
    board = game.scene.board
    names = goods(game)
    if name not in names:
        raise AssertionError(f"{name!r} is not on the shelf; have {names}")
    want = names.index(name)
    for _ in range(len(names) * 2):
        if board.i == want:
            break
        act(env, game, "DOWN" if board.i < want else "UP", frames=2)
    if board.i != want:
        raise AssertionError(f"could not reach {name!r}")
    return board.good


def press_good(env, game):
    """A on the shown good's button; BUY's panel, when it asks, answered BUY.
    Returns the good (its worker may still be running)."""
    board = game.scene.board
    good = board.good
    act(env, game, "A")
    if board.panel is not None:
        act(env, game, "A")             # the panel opens on BUY
    return good


def shop_line(game):
    """What the Shop says now: the stock's last line, else the bar's."""
    scene = game.scene
    return scene.stock.line or scene.board.describe()


def tap_pet(env, game, selector, index):
    """Tap cell *index* of a PetSelector (the arena team picker)."""
    env.frames(game, 1)
    bx, by = selector.cell_positions[index]
    mgr = selector.manager
    x = selector.rect.x + (mgr.scale_value(bx) if mgr else bx)
    y = selector.rect.y + (mgr.scale_value(by) if mgr else by)
    env.tap(game, (int(x), int(y)))
    env.frames(game, 1)


def freezer_pets(env):
    """Every pet in the save's freezer file."""
    import pickle
    path = os.path.join(env.gg.get_save_dir(), "freezer.pkl")
    if not os.path.exists(path):
        return []
    with open(path, "rb") as f:
        pages = pickle.load(f) or []
    return [p for page in pages for p in (getattr(page, "pets", None) or [])]
