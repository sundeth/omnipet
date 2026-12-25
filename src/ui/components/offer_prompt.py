"""
Offer prompt - the main screen's question when an evolution asks first (a
route with `confirm`: the Mini Xros Wars' DigiXros after a win over a
material). UI rework 3.0, 2026-11-24: it was a hand-drawn black panel with a
green border and "A: YES  B: NO" (code audit 2026-11-24).

A plate in the DigiXros green (the GREEN theme's panel, library_kit.plate)
with the question and the form's name, and two FrameButtons (frame_button.
compose), YES and NO:

    A                 presses the focused button (YES when it opens)
    B, right click    NO
    LEFT / RIGHT      move the focus
    click, tap        the button under it; the pointer's hover focuses it

The press is ui.press's look (white, swell, 0.2 s) and the answer comes when
it is over, as the main menu's (WindowMenu.press). Drawn at 1x on the game's
240 square, scaled whole and centred; the main screen has no UIManager, so the
prompt keeps its own focus, press and hit boxes.
"""
import pygame

from core import constants, runtime_globals
from ui import library_kit as kit
from ui import pixel_art, press
from ui.components import frame_button
from ui.scene_palette import scene_palette, theme_colors

THEME = "GREEN"
#: The plate and its parts (1x)
SIZE = (148, 66)
TITLE_Y, NAME_Y = 7, 21
BUTTON_W, BUTTONS_Y, BUTTON_GAP = 62, 38, 8
KEYS = ("yes", "no")
LABELS = {"yes": "YES", "no": "NO"}
WHITE = (255, 255, 255)


class OfferPrompt:
    """The question's state between frames: focus, press, hit boxes."""

    def __init__(self):
        self.focus = 0
        #: [key, frames into the press, the answer to call when it ends]
        self._press = None
        self._pictures = {}
        self._rects = {}

    # ------------------------------------------------------------ state
    def reset(self):
        """A new offer: the focus on YES, no press."""
        self.focus = 0
        self._press = None

    @property
    def pressing(self):
        return self._press is not None

    @staticmethod
    def _whole():
        return max(1, int(runtime_globals.UI_SCALE))

    def _origin(self):
        whole = self._whole()
        w, h = SIZE[0] * whole, SIZE[1] * whole
        return ((runtime_globals.SCREEN_WIDTH - w) // 2, (runtime_globals.SCREEN_HEIGHT - h) // 2)

    def button_rect(self, key):
        """Where button *key* is on the screen."""
        whole = self._whole()
        ox, oy = self._origin()
        i = KEYS.index(key)
        left = (SIZE[0] - 2 * BUTTON_W - BUTTON_GAP) // 2
        x = left + i * (BUTTON_W + BUTTON_GAP)
        return pygame.Rect(ox + x * whole, oy + BUTTONS_Y * whole,
                           BUTTON_W * whole, frame_button.HEIGHT * whole)

    def _key_at(self, pos):
        for key in KEYS:
            if self.button_rect(key).collidepoint(pos):
                return key
        return None

    # ------------------------------------------------------------ input
    def handle(self, event_type, event_data, answer):
        """*event_type* for the prompt: True when it took it. *answer(key)*
        is called with "yes" or "no" once the press is over."""
        pos = event_data.get("pos") if isinstance(event_data, dict) else None
        if event_type == "MOUSE_MOTION":
            key = self._key_at(pos) if pos else None
            if key is not None and KEYS.index(key) != self.focus and not self.pressing:
                self.focus = KEYS.index(key)
            return False
        if self.pressing:
            # One answer: what comes during the press is swallowed
            return event_type in ("A", "B", "LCLICK", "RCLICK", "LEFT", "RIGHT", "UP", "DOWN")
        if event_type in ("LEFT", "RIGHT"):
            self.focus = 1 - self.focus
            runtime_globals.game_sound.play("menu")
            return True
        if event_type in ("UP", "DOWN"):
            return True
        if event_type == "A":
            self._start(KEYS[self.focus], answer)
            return True
        if event_type in ("B", "RCLICK"):
            self.focus = KEYS.index("no")
            self._start("no", answer)
            return True
        if event_type == "LCLICK":
            key = self._key_at(pos) if pos else None
            if key is not None:
                self.focus = KEYS.index(key)
                self._start(key, answer)
            return True
        return False

    def _start(self, key, answer):
        runtime_globals.game_sound.play("menu")
        if not press.WAIT:
            answer(key)
            self._press = [key, 0.0, None]
            return
        self._press = [key, 0.0, lambda: answer(key)]

    def update(self):
        """Each frame of the main screen: the press goes on, and its answer
        comes when it ends."""
        current = self._press
        if current is None:
            return
        current[1] += 30 / max(1, constants.FRAME_RATE)
        if current[1] >= press.FRAMES:
            self._press = None
            if current[2] is not None:
                current[2]()

    # ------------------------------------------------------------ drawing
    def _palette(self):
        if "palette" not in self._pictures:
            self._pictures["palette"] = scene_palette(THEME, theme_colors(THEME))
        return self._pictures["palette"]

    def _plate(self, name):
        """The plate with its words (1x, kept per name)."""
        key = ("plate", name)
        if key not in self._pictures:
            P = self._palette()
            canvas = pygame.Surface(SIZE, pygame.SRCALPHA)
            kit.plate(canvas, (0, 0) + SIZE, P, focused=True)
            kit.T(canvas, "DIGIXROS?", SIZE[0] // 2, TITLE_Y, P["title"], "c")
            kit.T(canvas, name, SIZE[0] // 2, NAME_Y, WHITE, "c", maxw=SIZE[0] - 12)
            self._pictures[key] = pixel_art.upscale(canvas, self._whole())
        return self._pictures[key]

    def _button(self, key, lit, phase):
        step = None if phase is None else min(press.FRAMES - 1, int(phase * press.FRAMES))
        cache = ("button", key, lit, step)
        if cache not in self._pictures:
            value = None if step is None else (step + 0.5) / press.FRAMES
            art = frame_button.compose(self._palette(), BUTTON_W, LABELS[key], lit=lit,
                                       pressed=value or False, centered=True)
            if art is None:
                art = pygame.Surface((BUTTON_W, frame_button.HEIGHT), pygame.SRCALPHA)
            picture = pixel_art.upscale(art, self._whole())
            if value is not None:
                picture = press.swollen(picture, value, scale=self._whole())
            self._pictures[cache] = picture
        return self._pictures[cache]

    def draw(self, surface, name):
        """The prompt for the form *name*, centred on *surface*."""
        surface.blit(self._plate(name), self._origin())
        touch = runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE
        for i, key in enumerate(KEYS):
            phase = None
            if self._press is not None and self._press[0] == key:
                phase = self._press[1] / press.FRAMES
            lit = i == self.focus and not touch
            picture = self._button(key, lit, phase)
            rect = self.button_rect(key)
            surface.blit(picture, (rect.centerx - picture.get_width() // 2,
                                   rect.centery - picture.get_height() // 2))
