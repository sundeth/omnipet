"""
Dummy Charge - the Dummy's strength bar: press A (or click, or tap) to fill
it, fourteen segments in the time the minigame gives (UI rework 3.0,
2026-11-07; the old sprite bar is backed up in utilities/backups/src/ui/
minigames/).

The bar is the same in every scene that plays it (training's Dummy and
M.O.G.E.R.A.'s charge, the battle's Dummy Bar, the online sessions): its own
colours, not the scene's theme (owner, 2026-11-07). A steel casing; ten cold
segments that win nothing, GOOD's two in yellow, GREAT's in orange, the MAX
segment (EXCELLENT) in red; ticks on the casing where winning starts
(DummyTraining.get_attack_count: 10 or less is a loss).

Every press shows (owner, 2026-11-07: "add some flair to the button
presses"): the new segment flashes white and punches out wider, sparks fly
off its sides, the bar kicks, and the prompt under it (A; CLICK or TAP for
the pointer) sinks; a click or a tap rings where it lands. Filling MAX bursts,
shakes the bar and flashes its casing; a press past it shakes it. A light runs
up the filled segments now and then. Drawn at 1x and scaled whole, centred on
the screen; the effects step on the clock, so they run whoever calls
update(), and use their own random numbers (the game's stay as they were).
"""
import random

import pygame

from core import runtime_globals
from ui import pixel_art
from ui.fx_settings import flashy

SEGMENTS = 14
#: The first segment that wins (strength 11: GOOD)
WIN_FROM = 11
#: The casing (1x), the room round it for the sparks, the prompt's row
CASE_W, CASE_H = 26, 168
MARGIN_X, MARGIN_Y = 24, 10
PROMPT_H = 20
#: A regular segment and the gap between segments; the MAX segment's height
SEG_W, SEG_H, SEG_GAP = 16, 8, 3
MAX_W, MAX_H = 18, 14
#: The effects step at 30 a second
STEP_MS = 33
POP_STEPS = 6

OUTLINE = (10, 12, 22)
RIM_LIGHT, RIM, RIM_DARK = (168, 182, 206), (104, 116, 144), (50, 58, 80)
WELL = (12, 14, 24)
SLOT, SLOT_TOP, SLOT_BOTTOM = (30, 34, 50), (20, 22, 34), (42, 48, 68)
COLD_FROM, COLD_TO = (40, 96, 255), (48, 224, 255)
GOOD, GREAT, MAX = (255, 214, 64), (255, 140, 40), (255, 64, 104)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
PROMPT_FACE, PROMPT_DOWN = (255, 92, 116), (196, 52, 80)

#: A 3x5 pixel font for the few words drawn
GLYPHS = {
    "A": (".#.", "#.#", "###", "#.#", "#.#"),
    "C": (".##", "#..", "#..", "#..", ".##"),
    "I": ("###", ".#.", ".#.", ".#.", "###"),
    "K": ("#.#", "#.#", "##.", "#.#", "#.#"),
    "L": ("#..", "#..", "#..", "#..", "###"),
    "M": ("#.#", "###", "###", "#.#", "#.#"),
    "P": ("##.", "#.#", "##.", "#..", "#.."),
    "T": ("###", ".#.", ".#.", ".#.", ".#."),
    "X": ("#.#", "#.#", ".#.", "#.#", "#.#"),
}


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _word(surface, text, x, y, color, size=1):
    for ch in text:
        for j, row in enumerate(GLYPHS[ch]):
            for i, c in enumerate(row):
                if c == "#":
                    surface.fill(color, (x + i * size, y + j * size, size, size))
        x += 4 * size


def _word_width(text, size=1):
    return (len(text) * 4 - 1) * size


def segment_color(i):
    """The colour of segment *i* (0 at the bottom) when it is filled."""
    if i < WIN_FROM - 1:
        return _mix(COLD_FROM, COLD_TO, i / (WIN_FROM - 2))
    if i < SEGMENTS - 2:
        return GOOD
    if i < SEGMENTS - 1:
        return GREAT
    return MAX


def segment_rect(i):
    """Segment *i*'s rows and columns inside the casing (1x)."""
    if i == SEGMENTS - 1:
        return pygame.Rect((CASE_W - MAX_W) // 2, 6, MAX_W, MAX_H)
    bottom = CASE_H - 6 - i * (SEG_H + SEG_GAP)
    return pygame.Rect((CASE_W - SEG_W) // 2, bottom - SEG_H + 1, SEG_W, SEG_H)


class DummyCharge:

    def __init__(self, ui_manager, theme: str = "GREEN") -> None:
        # *theme* is kept for the callers: the bar has its own colours.
        self.ui_manager = ui_manager
        self.strength = 0
        self.bar_level = SEGMENTS
        self.phase = "charge"
        self.frame_counter = 0
        self._rng = random.Random(14)
        self._last = pygame.time.get_ticks()
        self._tick = 0
        self._pops = {}
        self._sparks = []
        self._ripples = []
        self._kick = self._shake = self._flash = self._press = 0
        self._last_press_tick = 0
        self._case = None
        self._ring_cache = {}

    # ------------------------------------------------------------ input
    def update(self):
        self._advance()

    def handle_event(self, event):
        """A press (A, a click or a tap): one more segment, with its show."""
        event_type, event_data = event
        if event_type not in ("A", "LCLICK"):
            return False
        self._advance()
        runtime_globals.game_sound.play("menu")
        level = getattr(self, "bar_level", SEGMENTS)
        self._last_press_tick = self._tick
        if not flashy():
            # Flashy Effects off: the segment, no show (as before 1.1)
            if self.strength < level:
                self.strength += 1
            return True
        if self.strength < level:
            self.strength += 1
            i = self.strength - 1
            self._pops[i] = POP_STEPS
            self._kick = 2
            if self.strength >= level:
                self._burst(SEGMENTS - 1, 18)
                self._flash, self._shake = 8, 8
            else:
                self._burst(i, 6)
        else:
            self._shake = 4
            self._burst(SEGMENTS - 1, 3)
        self._press = 3
        if event_type == "LCLICK" and event_data and "pos" in event_data:
            self._ripples.append([event_data["pos"][0], event_data["pos"][1], 0])
        return True

    # ------------------------------------------------------------ effects
    def _burst(self, i, count):
        """Sparks off segment *i*'s sides (in every direction off MAX)."""
        rect = segment_rect(i).move(MARGIN_X, MARGIN_Y)
        color = segment_color(i)
        for k in range(count):
            if i == SEGMENTS - 1 and count > 4:
                side = -1 if k % 2 else 1
                x = rect.centerx + side * self._rng.uniform(0, rect.width / 2)
                vx = side * self._rng.uniform(0.6, 3.0)
                vy = self._rng.uniform(-3.0, 0.5)
            else:
                side = -1 if k % 2 else 1
                x = rect.left - 1 if side < 0 else rect.right
                vx = side * self._rng.uniform(1.0, 2.6)
                vy = self._rng.uniform(-2.0, -0.4)
            y = rect.top + self._rng.uniform(0, rect.height - 1)
            life = self._rng.randint(7, 12)
            self._sparks.append([x, y, vx, vy, life, WHITE if k % 3 == 0 else color])
        del self._sparks[:-48]

    def _advance(self):
        now = pygame.time.get_ticks()
        steps = (now - self._last) // STEP_MS
        if steps <= 0:
            return
        self._last += steps * STEP_MS
        for _ in range(min(steps, 6)):
            self._step()

    def _step(self):
        self._tick += 1
        for spark in self._sparks:
            spark[0] += spark[2]
            spark[1] += spark[3]
            spark[3] += 0.3
            spark[4] -= 1
        self._sparks = [s for s in self._sparks if s[4] > 0]
        self._pops = {i: n - 1 for i, n in self._pops.items() if n > 1}
        self._kick = max(0, self._kick - 1)
        self._shake = max(0, self._shake - 1)
        self._flash = max(0, self._flash - 1)
        self._press = max(0, self._press - 1)
        for ripple in self._ripples:
            ripple[2] += 1
        self._ripples = [r for r in self._ripples if r[2] < 8]

    # ------------------------------------------------------------ drawing
    def _casing(self):
        """The casing with its empty slots and win ticks (once)."""
        if self._case is not None:
            return self._case
        case = pygame.Surface((CASE_W + 8, CASE_H), pygame.SRCALPHA)
        x0 = 4
        case.fill(OUTLINE, (x0, 0, CASE_W, CASE_H))
        case.fill(RIM, (x0 + 1, 1, CASE_W - 2, CASE_H - 2))
        case.fill(RIM_LIGHT, (x0 + 1, 1, CASE_W - 2, 1))
        case.fill(RIM_LIGHT, (x0 + 1, 1, 1, CASE_H - 2))
        case.fill(RIM_DARK, (x0 + 1, CASE_H - 2, CASE_W - 2, 1))
        case.fill(RIM_DARK, (x0 + CASE_W - 2, 2, 1, CASE_H - 3))
        case.fill(OUTLINE, (x0 + 3, 3, CASE_W - 6, CASE_H - 6))
        case.fill(WELL, (x0 + 4, 4, CASE_W - 8, CASE_H - 8))
        for i in range(SEGMENTS):
            rect = segment_rect(i).move(x0, 0)
            case.fill(SLOT, rect)
            case.fill(SLOT_TOP, (rect.x, rect.y, rect.w, 1))
            case.fill(SLOT_BOTTOM, (rect.x, rect.bottom - 1, rect.w, 1))
        rect = segment_rect(SEGMENTS - 1).move(x0, 0)
        _word(case, "MAX", rect.centerx - _word_width("MAX") // 2, rect.centery - 2, (64, 70, 96))
        # Where winning starts: a tick each side, in the gap under GOOD
        y = segment_rect(WIN_FROM - 1).bottom + 1
        for j, width in ((-1, 1), (0, 3), (1, 1)):
            case.fill(GOOD, (x0 - 4, y + j, width, 1))
            case.fill(GOOD, (x0 + CASE_W + 4 - width, y + j, width, 1))
        self._case = case
        return case

    def _segment(self, canvas, i, ox, oy, shine=False):
        rect = segment_rect(i).move(ox, oy)
        pop = self._pops.get(i, 0)
        color = segment_color(i)
        if i == SEGMENTS - 1 and self.strength >= SEGMENTS and (self._tick // 8) % 2 and flashy():
            color = _mix(color, WHITE, 0.35)          # MAX pulses (0.27 s a state)
        if pop > POP_STEPS - 3:
            canvas.fill(WHITE, rect.inflate(2, 0))
            return
        if pop:
            rect = rect.inflate(2, 0)
        if shine:
            color = _mix(color, WHITE, 0.5)
        canvas.fill(color, rect)
        canvas.fill(_mix(color, WHITE, 0.45), (rect.x, rect.y, rect.w, 1))
        canvas.fill(_mix(color, BLACK, 0.35), (rect.x, rect.bottom - 1, rect.w, 1))
        if i == SEGMENTS - 1:
            _word(canvas, "MAX", rect.centerx - _word_width("MAX") // 2, rect.centery - 2, WHITE)

    def _prompt(self, canvas, cx, y):
        """The button that plays, under the bar: sinks with each press and
        blinks when nothing has been pressed for a while."""
        pointer = runtime_globals.INPUT_MODE in (runtime_globals.MOUSE_MODE, runtime_globals.TOUCH_MODE)
        text = ("TAP" if runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE else "CLICK") if pointer else "A"
        width = max(15, _word_width(text, 2) + 8)
        height = 15
        down = self._press > 0
        idle = self._tick - self._last_press_tick > 36 and (self._tick // 8) % 2 == 0 and flashy()
        face = PROMPT_DOWN if down else (_mix(PROMPT_FACE, WHITE, 0.3) if idle else PROMPT_FACE)
        x = cx - width // 2
        top = y + (1 if down else 0)
        if not down:
            canvas.fill(OUTLINE, (x + 1, y + height, width - 2, 1))          # its depth
        canvas.fill(OUTLINE, (x + 1, top, width - 2, height))
        canvas.fill(OUTLINE, (x, top + 1, width, height - 2))
        canvas.fill(face, (x + 1, top + 1, width - 2, height - 2))
        canvas.fill(_mix(face, WHITE, 0.4), (x + 2, top + 1, width - 4, 1))
        _word(canvas, text, cx - _word_width(text, 2) // 2, top + 3, WHITE, 2)

    def _ring(self, age, scale):
        key = (age, scale)
        ring = self._ring_cache.get(key)
        if ring is None:
            radius = 3 + age
            size = 2 * radius + 3
            small = pygame.Surface((size, size), pygame.SRCALPHA)
            color = _mix(WHITE, MAX, age / 8) + (255 - age * 24,)
            pygame.draw.circle(small, color, (size // 2, size // 2), radius, 1)
            ring = self._ring_cache[key] = pixel_art.upscale(small, scale)
        return ring

    def draw(self, surface):
        """The bar, centred on the screen, and the rings of the taps."""
        self._advance()
        scale = max(1, int(runtime_globals.UI_SCALE))
        w = CASE_W + 2 * MARGIN_X
        h = CASE_H + 2 * MARGIN_Y + PROMPT_H
        canvas = pygame.Surface((w, h), pygame.SRCALPHA)
        ox = MARGIN_X + ((1 if self._tick % 2 else -1) if self._shake else 0)
        oy = MARGIN_Y + (1 if self._kick else 0)
        canvas.blit(self._casing(), (ox - 4, oy))
        if self._flash > 5:
            # MAX lights the casing's rim once, 0.1 s (flash safety: it
            # flickered 15 times a second)
            pygame.draw.rect(canvas, WHITE, (ox, oy, CASE_W, CASE_H), 1)
        # A light runs up the filled segments every couple of seconds
        run = self._tick % 48
        shine = run if (run < self.strength and flashy()) else -1
        for i in range(min(self.strength, SEGMENTS)):
            self._segment(canvas, i, ox, oy, shine=(i == shine))
        for x, y, _vx, _vy, life, color in self._sparks:
            size = 2 if life > 4 else 1
            canvas.fill(color, (int(x), int(y), size, size))
        self._prompt(canvas, MARGIN_X + CASE_W // 2, MARGIN_Y + CASE_H + 4)
        image = pixel_art.upscale(canvas, scale)
        surface.blit(image, (runtime_globals.SCREEN_WIDTH // 2 - image.get_width() // 2,
                             runtime_globals.SCREEN_HEIGHT // 2 - image.get_height() // 2))
        for x, y, age in self._ripples:
            ring = self._ring(age, scale)
            surface.blit(ring, (x - ring.get_width() // 2, y - ring.get_height() // 2))
