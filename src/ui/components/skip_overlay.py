"""
Skip Overlay - the tutorial's SKIP (UI rework 3.0, 2026-11-29; before 1.1 a
round translucent pill hand-drawn at the screen's scale).

A small plate in the frame's look (library_kit.plate: cut corners, the
theme's panel colours from ui.scene_palette, its rim in the theme colour, the
highlight's while the pointer is on it), its word in the title colour, drawn
at 1x and scaled whole. It reads "SKIP" in every input mode (owner,
2026-12-01; until then "START: SKIP" when buttons played, an 87 px plate at
240): a click or a tap on it skips, and START still does, unnamed (the manual
says so).

It is a component of SceneTutorial's UIManager, drawn over the dialogs, so a
press on it is ui.press's (white, swelling, 0.2 s) and the skip comes when the
press is over (START presses it too). The tutorial places it each frame
(``place``): in the corner of the dialog that shows, else in a corner of the
screen that the tutorial's highlight leaves free (SceneTutorial._place_skip),
so it never lies over what a step points at.

Usage:

    self._skip = SkipOverlay(on_skip=self._handle_skip)
    ui_manager.add_component(self._skip)
    ...
    self._skip.place(x, y)              # base 240 coordinates
    self._skip.handle_event(event)      # a click or tap on it: True
    self._skip.press()                  # START
"""

import pygame

from core import runtime_globals
from ui import library_kit as kit
from ui import pixel_art, press
from ui.components.component import UIComponent
from ui.scene_palette import scene_palette

#: The plate's height and the room left and right of the word (1x)
HEIGHT = 13
PAD = 5
#: Its first place, before the tutorial places it: the 240 square's top right
HOME = (236, 4)


class SkipOverlay(UIComponent):
    def __init__(self, on_skip, label: str = "SKIP", button: str = "START"):
        self.on_skip = on_skip
        self.label = label
        #: The button that skips (SceneTutorial presses the plate on it); not
        #: written on the plate since 2026-12-01
        self.button = button
        w, h = self.size()
        super().__init__(HOME[0] - w, HOME[1], w, h)
        self.is_dynamic = True
        self.focusable = False
        self._picture = None
        self._key = None
        self._pressed = False

    # ------------------------------------------------------------ what it reads
    def shown(self) -> bool:
        """Whether it is on screen: in every input mode."""
        return self.visible

    def text(self) -> str:
        """What it reads: "SKIP", whatever the input (owner, 2026-12-01)."""
        return self.label

    def size(self):
        """Its (width, height) at 1x for what it reads now."""
        return kit.twidth(self.text()) + 2 * PAD + 1, HEIGHT

    # ------------------------------------------------------------ where
    def place(self, x, y):
        """Put it at (x, y) of the base 240 square, its width as it reads now."""
        w, h = self.size()
        base = self.base_rect
        if base is not None and (base.x, base.y, base.w, base.h) == (x, y, w, h):
            return
        if base is None:
            self.rect = pygame.Rect(x, y, w, h)
            return
        base.update(x, y, w, h)
        if self.manager:
            self.rect = self.manager.scale_rect(base)
        self.needs_redraw = True

    def base(self):
        """Where it is in the base 240 square (x, y, w, h)."""
        r = self.base_rect or self.rect
        return (r.x, r.y, r.w, r.h)

    def _rect(self):
        """Where it is on the screen."""
        return pygame.Rect(self.rect)

    # ------------------------------------------------------------ the press
    @property
    def pending(self):
        """Whether it was pressed and the skip is still to come."""
        return self._pressed

    def press(self):
        """START, or a click or tap on it: ui.press's press, then the skip.
        Once: a second press while the first shows does nothing."""
        if self._pressed:
            return True
        self._pressed = True
        press.play(self.manager, self._rect(), callback=self._skip, sound="menu")
        return True

    def _skip(self):
        try:
            self.on_skip()
        except Exception as exc:
            runtime_globals.game_console.log(f"[SkipOverlay] on_skip raised: {exc}")
        finally:
            self._pressed = False

    def handle_event(self, event) -> bool:
        """Takes a click or tap on it (True), nothing else."""
        if not self.shown() or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, event_data = event
        if event_type != "LCLICK" or not isinstance(event_data, dict) or "pos" not in event_data:
            return False
        if not self._rect().collidepoint(event_data["pos"]):
            return False
        return self.press()

    # ------------------------------------------------------------ drawing
    def _hovered(self):
        if runtime_globals.INPUT_MODE != runtime_globals.MOUSE_MODE:
            return False
        try:
            return self._rect().collidepoint(runtime_globals.game_input.get_mouse_position())
        except Exception:
            return False

    def update(self):
        w, h = self.size()
        base = self.base_rect
        if base is not None and (base.w, base.h) != (w, h):
            self.place(base.right - w, base.y)     # its label was changed
        key = (self.text(), self._hovered(), self.manager.theme if self.manager else None,
               self.manager.ui_scale if self.manager else 1)
        if key != self._key:
            self._key = key
            self.needs_redraw = True

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        w, h = self.size()
        canvas = pygame.Surface((w, h), pygame.SRCALPHA)
        if self.manager:
            P = scene_palette(self.manager.theme, self.manager.get_theme_colors())
            lit = self._hovered()
            kit.plate(canvas, (0, 0, w, h), P, focused=lit, cut=2)
            kit.T(canvas, self.text(), w // 2, (h - kit.cap_height()) // 2, P["highlight"] if lit else P["title"],
                  "c")
        return pixel_art.upscale(canvas, scale)

    def draw(self, surface, ui_local=False):
        if not self.shown():
            return
        if self.needs_redraw or self._picture is None:
            self._picture = self.render()
            self.needs_redraw = False
        surface.blit(self._picture, self.rect.topleft)
