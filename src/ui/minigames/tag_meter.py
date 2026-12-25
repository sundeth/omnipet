"""
Tag Meter - the first meter of the Ver.20th's tag battles (Tag Training,
2026-11-10).

On the device, after the alert, a meter of four sections runs up and down at
the left of the screen: the section it is on is a filled chevron (the owner's
``tag_top``), the ones under it hollow (``tag_bottom``). A freezes it, and the
level it stops on (1-4 arrows) is the row of the tag battles' attack table;
the strength bar (seven arrows of two presses, the Dummy's) is then played
beside it and picks the column (battle_utils.get_dm20_tag_pattern).

Ours is the same meter in the Dummy bar's casing (ui.minigames.dummy_charge),
standing at that bar's left: the device's two chevrons, three pixels a dot, in
the gold of the critical the meter is played for. No level is shown as better
than another: on the device none is (three arrows open the most criticals,
four the fewest). It steps every STEP_MS (0.4 s, as the recording shows it;
the flash rule's 0.2 s kept). Stopping it lights its chevron once and kicks
the casing (Flashy Effects); the prompt under it (A; CLICK or TAP for the
pointer) goes when it has stopped.

Drawn at 1x and scaled whole; it steps on the clock, so it runs whoever calls
update().
"""
import pygame

from core import runtime_globals
from ui import pixel_art
from ui.fx_settings import flashy
from ui.minigames import dummy_charge as bar

LEVELS = 4
STEP_MS = 400
#: The device's chevrons (utilities/DM20/originals/minigames/tag_top, tag_bottom)
TOP = ("...##...", "..####..", ".######.")
BOTTOM = ("...##...", "..#..#..", ".#....#.")
DOT = 3
CHEVRON_W, CHEVRON_H = 8 * DOT, 3 * DOT
SLOT_GAP = 5
PAD = 7
CASE_W = CHEVRON_W + 2 * PAD
CASE_H = LEVELS * CHEVRON_H + (LEVELS - 1) * SLOT_GAP + 2 * PAD
#: Room round the casing for the kick, and the prompt's row under it
MARGIN = 4
PROMPT_H = 20
#: Its middle this far left of the screen's (1x): the Dummy bar's casing, a gap
OFFSET_X = bar.CASE_W // 2 + 10 + CASE_W // 2
#: Its foot level with the Dummy bar's casing (that bar is centred on the screen)
FOOT_Y = (bar.CASE_H + 2 * bar.MARGIN_Y + bar.PROMPT_H) // 2 - bar.MARGIN_Y - bar.PROMPT_H

GOLD_LIT, GOLD, GOLD_DARK = (255, 244, 170), (255, 214, 96), (214, 150, 40)
HOLLOW = (206, 160, 70)
GHOST = (44, 48, 68)
POP_STEPS = 4


def chevron(surface, rows, x, y, color, shade=None):
    """One of the device's chevrons at (x, y), DOT pixels a dot; *shade* the
    colour of a dot with ink above it (lit from the top)."""
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != "#":
                continue
            under = shade is not None and j > 0 and rows[j - 1][i] == "#"
            surface.fill(shade if under else color, (x + i * DOT, y + j * DOT, DOT, DOT))


class TagMeter:

    def __init__(self):
        self.level = 1
        self.frozen = False
        self._start = pygame.time.get_ticks()
        self._tick = 0
        self._last = self._start
        self._pop = self._kick = self._press = 0
        self._case = None
        self._pictures = {}

    # ------------------------------------------------------------ the play
    def restart(self):
        """Start running now (the charge has begun)."""
        self._start = self._last = pygame.time.get_ticks()
        self.level = 1
        self.frozen = False

    @staticmethod
    def level_at(elapsed_ms):
        """The level *elapsed_ms* after it started: 1 up to 4 and back."""
        step = int(elapsed_ms // STEP_MS) % (2 * LEVELS - 2)
        return 1 + (step if step < LEVELS else 2 * LEVELS - 2 - step)

    def update(self):
        now = pygame.time.get_ticks()
        if not self.frozen:
            self.level = self.level_at(now - self._start)
        steps = (now - self._last) // bar.STEP_MS
        if steps > 0:
            self._last += steps * bar.STEP_MS
            for _ in range(min(steps, 6)):
                self._tick += 1
                self._pop = max(0, self._pop - 1)
                self._kick = max(0, self._kick - 1)
                self._press = max(0, self._press - 1)

    def freeze(self):
        """Stop on the level it shows; False when it had stopped already."""
        if self.frozen:
            return False
        self.update()
        self.frozen = True
        if flashy():
            self._pop, self._kick, self._press = POP_STEPS, 2, 3
        return True

    def handle_event(self, event):
        """A press (A, a click or a tap) stops it."""
        if event[0] not in ("A", "LCLICK"):
            return False
        if self.freeze():
            runtime_globals.game_sound.play("menu")
            return True
        return False

    # ------------------------------------------------------------ drawing
    def _casing(self):
        """The casing with its four empty slots (once)."""
        if self._case is None:
            case = pygame.Surface((CASE_W, CASE_H), pygame.SRCALPHA)
            case.fill(bar.OUTLINE)
            case.fill(bar.RIM, (1, 1, CASE_W - 2, CASE_H - 2))
            case.fill(bar.RIM_LIGHT, (1, 1, CASE_W - 2, 1))
            case.fill(bar.RIM_LIGHT, (1, 1, 1, CASE_H - 2))
            case.fill(bar.RIM_DARK, (1, CASE_H - 2, CASE_W - 2, 1))
            case.fill(bar.RIM_DARK, (CASE_W - 2, 2, 1, CASE_H - 3))
            case.fill(bar.OUTLINE, (3, 3, CASE_W - 6, CASE_H - 6))
            case.fill(bar.WELL, (4, 4, CASE_W - 8, CASE_H - 8))
            for k in range(LEVELS):
                chevron(case, TOP, PAD, self._slot_y(k), GHOST)
            self._case = case
        return self._case

    @staticmethod
    def _slot_y(k):
        """Slot *k*'s top inside the casing (0 the lowest)."""
        return CASE_H - PAD - CHEVRON_H - k * (CHEVRON_H + SLOT_GAP)

    def _prompt(self, canvas, cx, y):
        """The button that stops it, as the Dummy bar's: it blinks while the
        meter runs (0.27 s a state) and sinks on the press."""
        pointer = runtime_globals.INPUT_MODE in (runtime_globals.MOUSE_MODE, runtime_globals.TOUCH_MODE)
        text = ("TAP" if runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE else "CLICK") if pointer else "A"
        width = max(15, bar._word_width(text, 2) + 8)
        height = 15
        down = self._press > 0
        lit = not down and (self._tick // 8) % 2 == 0 and flashy()
        face = bar.PROMPT_DOWN if down else (bar._mix(bar.PROMPT_FACE, bar.WHITE, 0.3) if lit else bar.PROMPT_FACE)
        x = cx - width // 2
        top = y + (1 if down else 0)
        if not down:
            canvas.fill(bar.OUTLINE, (x + 1, y + height, width - 2, 1))
        canvas.fill(bar.OUTLINE, (x + 1, top, width - 2, height))
        canvas.fill(bar.OUTLINE, (x, top + 1, width, height - 2))
        canvas.fill(face, (x + 1, top + 1, width - 2, height - 2))
        canvas.fill(bar._mix(face, bar.WHITE, 0.4), (x + 2, top + 1, width - 4, 1))
        bar._word(canvas, text, cx - bar._word_width(text, 2) // 2, top + 3, bar.WHITE, 2)

    def picture(self):
        """The meter at 1x: the casing, the chevrons for the level, the
        prompt under it while it runs."""
        prompt = not self.frozen or self._press > 0
        w = max(CASE_W, 34) + 2 * MARGIN
        h = CASE_H + 2 * MARGIN + PROMPT_H
        canvas = pygame.Surface((w, h), pygame.SRCALPHA)
        ox = (w - CASE_W) // 2
        oy = MARGIN + (1 if self._kick else 0)
        canvas.blit(self._casing(), (ox, oy))
        for k in range(self.level):
            y = oy + self._slot_y(k)
            if k < self.level - 1:
                chevron(canvas, BOTTOM, ox + PAD, y, HOLLOW)
            elif self._pop > POP_STEPS - 3:
                chevron(canvas, TOP, ox + PAD, y, bar.WHITE)            # stopped: lit once
            else:
                chevron(canvas, TOP, ox + PAD, y, GOLD_LIT if self.frozen else GOLD, GOLD_DARK)
        if prompt:
            self._prompt(canvas, w // 2, MARGIN + CASE_H + 4)
        return canvas

    def draw(self, surface):
        """The meter at the Dummy bar's left, its foot level with that bar's."""
        self.update()
        scale = max(1, int(runtime_globals.UI_SCALE))
        key = (self.level, self.frozen, self._pop > POP_STEPS - 3, bool(self._kick), self._press > 0,
               (self._tick // 8) % 2 if not self.frozen else 0, runtime_globals.INPUT_MODE, scale)
        image = self._pictures.get(key)
        if image is None:
            if len(self._pictures) > 48:
                self._pictures.clear()
            image = self._pictures[key] = pixel_art.upscale(self.picture(), scale)
        cx = runtime_globals.SCREEN_WIDTH // 2 - OFFSET_X * scale
        foot = runtime_globals.SCREEN_HEIGHT // 2 + FOOT_Y * scale
        surface.blit(image, (cx - image.get_width() // 2, foot - (MARGIN + CASE_H) * scale))
