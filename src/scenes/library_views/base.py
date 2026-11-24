"""
The Library's panes (UI rework 3.0): one section each, hosted by
ui.components.library_view.LibraryView, which gives a pane the keys and the
pointer and draws it on its 1x canvas.

A pane draws itself in its own w x h at an origin (``draw``), says what the
description bar shows (``describe``), and takes:

    move(dx, dy)   an arrow; False when the focus leaves the pane that way
    press()        A
    back()         B / BACK; True when it stepped back inside the pane
    page(d)        a page turn (the wheel, the pips' arrows)
    start() / select()

While drawing it records what the pointer can reach with ``hit(rect, click,
hover)`` (canvas coordinates) and what must be drawn at the screen's own
scale over the scaled canvas with ``over(fn)`` (card art, which is not pixel
art). ``busy`` (seconds) keeps the view redrawing every frame while something
moves; a still pane is redrawn only when its cursor breathes.
"""
from core import runtime_globals
from ui import library_kit as kit
from ui import press


class Pane:
    #: At an inner level: the frame shows BACK
    deep = False
    #: Pixels (1x) a drag covers for one step sideways, and one up or down
    DRAG_X = DRAG_Y = 36

    def __init__(self, view):
        self.view = view
        self.w, self.h = view.PANE[2], view.PANE[3]
        self.t = 0.0
        self.cursor = kit.Cursor()
        self.line = None
        self.nope_t = self.press_t = -9.0
        self.busy_until = 0.6
        self.hits = []
        self.overlays = []

    # ------------------------------------------------------------ the view's side
    def step(self, dt):
        self.t += dt

    def shown(self):
        """The pane's tab was opened (again)."""

    def hidden(self):
        """Another tab was opened, or the scene is left."""

    def move(self, dx, dy):
        return False

    def press(self):
        pass

    def back(self):
        return False

    def page(self, d):
        pass

    def start(self):
        pass

    def select(self):
        pass

    def dragged(self, sx, sy):
        """A drag moved *sx* steps right or *sy* steps down: the content
        follows the pointer, so a drag left or up shows the next page."""
        self.page(-sx if sx else -sy)

    def describe(self):
        return self.line or ""

    def state(self):
        """What the picture depends on besides the pane's own moves (data
        other scenes or the clock change): a new value redraws the pane."""
        return None

    def animating(self):
        return self.t < self.busy_until or self.cursor.moving

    # ------------------------------------------------------------ helpers
    def busy(self, seconds=0.4):
        self.busy_until = max(self.busy_until, self.t + seconds)

    def sound(self, name="menu"):
        runtime_globals.game_sound.play(name)

    def nope(self, line=None):
        self.nope_t = self.t
        self.sound("cancel")
        if line:
            self.line = line
        self.busy()

    def shake(self):
        d = self.t - self.nope_t
        return (1, 0, -1, 0)[int(d / 0.05) % 4] if d < 0.3 else 0

    def pressed(self):
        """Nothing draws a pressed state of its own any more: a press is
        ui.press's, on the rectangle that was pressed (``pointer``, the
        view's A)."""
        return None

    def waits(self):
        """Whether A's action waits for its press to end (False where it
        changes a value in place)."""
        return True

    def pop(self, k, step=0.05, length=0.16):
        return kit.ease((self.t - k * step) / length)

    def hit(self, rect, click=None, hover=None, press=True, wait=True):
        """What the pointer reaches: *rect* (canvas), what a click does, what
        hovering does. *press* False: a click shows no press (a card's own
        art); *wait* False: the click acts at once (a value, a page turn)."""
        self.hits.append((rect, click, hover, press, wait))

    def over(self, fn):
        self.overlays.append(fn)

    def pointer(self, x, y, click):
        """The pointer at (x, y) on the canvas: hover, and click when asked.
        Returns the rect under it, or None."""
        for rect, on_click, on_hover, shown, wait in reversed(self.hits):
            if rect.collidepoint(x, y):
                if on_hover:
                    on_hover()
                if click and on_click:
                    # the press on what was clicked, then what it does
                    press.then(self.view, rect if shown else None, on_click, wait=wait)
                return rect
        return None

    def pager(self, canvas, P, cx, y, pages, page, width=100):
        """The page pips with a small arrow each side (the pointer's way to
        turn a page)."""
        if pages <= 1:
            return
        kit.pips(canvas, cx, y, pages, page, P, w=width)
        half = min(width, pages * 6) // 2 + 8
        import pygame
        for d in (-1, 1):
            button = kit.arrow_button(canvas, P, pygame.Rect(cx + d * (half + 4) - 7, y - 4, 15, 11), d)
            self.hit(button, lambda d=d: self.page(d), wait=False)
