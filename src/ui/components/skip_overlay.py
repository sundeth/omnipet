"""
Skip Overlay
=============

Tiny "SKIP" pill that scenes can draw in the top-right corner without
standing up a full UIManager.  Used by SceneTutorial so every player has an
obvious way past the step-by-step lesson.

The pill sits inside the 240 square (centred on wide screens like the UI)
below the frame's title bar and the main game's top icon row, so it covers
neither the frame (title, BACK, EXIT) nor the tutorial's highlights near
the top of the screen. It shows in every input mode: in mouse and touch
mode it reads "SKIP" and a click or tap on it skips; with buttons
(keyboard, gamepad, GPIO) it names the button, "START: SKIP".

Usage:

    self._skip = SkipOverlay(on_skip=self._handle_skip)
    ...
    def draw(self, surface):
        ...
        self._skip.draw(surface)

    def handle_event(self, event):
        if self._skip.handle_event(event):
            return
        ...
"""

import pygame

from core import runtime_globals


# Base place in the 240 square: the right edge, and below the main game's
# top icon row (~y=10..25) and the frame's title bar (0-20).
_BASE_RIGHT = 236
_BASE_Y = 40
_BASE_W = 36
_BASE_H = 18
#: Room left and right of the label (1x)
_PAD = 5


class SkipOverlay:
    def __init__(self, on_skip, label: str = "SKIP", button: str = "START"):
        self.on_skip = on_skip
        self.label = label
        #: The button that skips, named on the pill when buttons play
        self.button = button

    @staticmethod
    def _is_pointer() -> bool:
        return (
            runtime_globals.IS_ANDROID
            or runtime_globals.INPUT_MODE in (runtime_globals.TOUCH_MODE, runtime_globals.MOUSE_MODE)
        )

    def shown(self) -> bool:
        """Whether the pill is on screen: in every input mode."""
        return True

    def text(self) -> str:
        """What the pill reads: the button that skips when buttons play."""
        if self._is_pointer() or not self.button:
            return self.label
        return f"{self.button}: {self.label}"

    @staticmethod
    def _square():
        """(scale, x, y) of the UI's 240 square on the screen (integer
        scale, centred: as UIManager places the frame)."""
        w, h = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
        scale = max(1, min(w, h) // 240)
        return scale, (w - 240 * scale) // 2, (h - 240 * scale) // 2

    def _font(self):
        from utils.asset_utils import font_load
        scale = self._square()[0]
        return font_load(None, max(10, int(11 * scale)))

    def _rect(self):
        scale, x0, y0 = self._square()
        width = max(_BASE_W * scale, self._font().size(self.text())[0] + 2 * _PAD * scale)
        right = x0 + _BASE_RIGHT * scale
        return pygame.Rect(right - width, y0 + _BASE_Y * scale, width, _BASE_H * scale)

    def draw(self, surface: pygame.Surface) -> None:
        if not self.shown():
            return
        rect = self._rect()
        scale = self._square()[0]
        # Translucent pill so it sits over any backdrop without dominating
        pill = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        pygame.draw.rect(pill, (0, 0, 0, 170), pill.get_rect(),
                         border_radius=int(rect.height // 2))
        pygame.draw.rect(pill, (240, 240, 240, 220), pill.get_rect(),
                         width=scale, border_radius=int(rect.height // 2))
        surface.blit(pill, rect.topleft)

        text = self._font().render(self.text(), True, (240, 240, 240))
        text_rect = text.get_rect(center=rect.center)
        surface.blit(text, text_rect)

    def handle_event(self, event) -> bool:
        """Consume an LCLICK / TAP inside the pill; return True if so."""
        if not self.shown():
            return False
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, event_data = event
        if event_type != "LCLICK" or not event_data or "pos" not in event_data:
            return False
        if self._rect().collidepoint(event_data["pos"]):
            runtime_globals.game_sound.play("menu")
            try:
                self.on_skip()
            except Exception as exc:
                runtime_globals.game_console.log(
                    f"[SkipOverlay] on_skip raised: {exc}")
            return True
        return False
