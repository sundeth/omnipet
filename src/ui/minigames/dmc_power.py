"""
The Digital Monster Color's "Power" trainings (Classic Shuffle, 2026-11-11):
the three plays the device shows under the word Power, read frame by frame
from the owner's recordings (utilities/minigames/video/dmc_v2..v5; what is
seen and what is inferred is in each class).

    PowerSweep      Ver.2 and Ver.5: "Power" over a bar of fourteen ticks
                    that fills by itself, empties and fills again; A stops
                    it; only a full bar is the max
    PowerMash       Ver.3: "Pow" and a count from 5 to 0, a second a number,
                    over the same bar; every press is a tick; only a full
                    bar is the max
    PowerPercent    Ver.4: "Power" over a number that climbs 0%, 10% ... 100%
                    and starts again; A stops it; only 100% is the max

Ours is the device's screen in the Dummy bar's casing (ui.minigames.dmc_kit):
the device's own letters and digits, three pixels a dot, standing over a steel
casing; the ticks cold blue up to the last, which is the MAX red (the casing
is ticked there: it is the only one that wins). A press shows (Flashy
Effects): the tick it lands on lights once, the casing kicks, the prompt (A;
CLICK or TAP for the pointer) sinks, a full bar throws a few sparks. With
Flashy Effects off there is the word, the bar and the prompt, still.

Each play: ``start()`` when the charge begins, ``update()`` every frame,
``handle_event`` for A / a click / a tap, ``done`` once it has ended (stopped,
or out of time), ``won`` (the max), ``strength`` (the ticks, 0-14; the percent
in tens), ``draw``. They step on the clock (pygame.time.get_ticks), so they
run whoever calls update(). Drawn at 1x, scaled whole, a picture a state.
"""
import random

import pygame

from core import runtime_globals
from ui.fx_settings import flashy
from ui.minigames import dmc_kit as kit
from ui.minigames import dummy_charge as bar

TICKS = kit.TICKS
#: The casing (1x): the well holds the device's 32 dots (96 px), six round it
PAD = 6
WELL_W = 32 * kit.DOT
CASE_W = WELL_W + 2 * PAD
#: A tick in the well: fourteen across the 96 px, two apart
TICK_W, TICK_GAP = 5, 2
TICK_H = 14
BAR_CASE_H = TICK_H + 2 * PAD
NUMBER_CASE_H = 7 * kit.DOT + 2 * PAD
#: The word's row over the casing, the room round everything for the kick
#: and the sparks, the prompt under it
WORD_H = 7 * kit.DOT
WORD_GAP = 5
MARGIN = 8
PROMPT_GAP = 5
#: Its middle this far left of the screen's (1x): clear of the Digimon
OFFSET_X = 30
#: A lit tick's flash, the casing's kick, the prompt's sink (30 fps steps)
POP_STEPS, KICK_STEPS, PRESS_STEPS = 3, 2, 3
#: The play stops itself after this long with no press (the device waits)
AUTO_STOP_MS = 5000

WORD, WORD_SHADE = (255, 255, 255), (196, 206, 226)
GHOST = (30, 34, 50)


def tick_color(i):
    """Tick *i*'s colour (0 the first): the Dummy bar's cold blue up to the
    last, which is its MAX red."""
    if i >= TICKS - 1:
        return bar.MAX
    return bar._mix(bar.COLD_FROM, bar.COLD_TO, i / (TICKS - 2))


class PowerScreen:
    """The parts the three plays share: the clock, the press's show, the
    word over a casing, the prompt, the picture kept a state."""

    WORD = kit.POWER
    CASE_H = BAR_CASE_H

    def __init__(self):
        self.strength = 0
        self.done = False
        self.done_at = None
        self.started = None
        self._rng = random.Random(14)
        self._last = pygame.time.get_ticks()
        self._tick = 0
        self._pop = self._kick = self._press = 0
        self._pop_at = -1
        self._sparks = []
        self._case = None
        self._bases = {}
        self._pictures = {}

    # ------------------------------------------------------------ the play
    def start(self):
        """The charge begins now."""
        self.started = self._last = pygame.time.get_ticks()
        self.strength = 0
        self.done = False
        self.done_at = None

    def elapsed(self):
        if self.started is None:
            return 0
        return pygame.time.get_ticks() - self.started

    @property
    def won(self):
        return self.done and self.strength >= TICKS

    def finish(self):
        """The play is over (a stop, or its time)."""
        if not self.done:
            self.done = True
            self.done_at = pygame.time.get_ticks()

    def update(self):
        if self.started is None:
            self.start()
        if not self.done:
            self.advance()
        now = pygame.time.get_ticks()
        steps = (now - self._last) // bar.STEP_MS
        if steps > 0:
            self._last += steps * bar.STEP_MS
            for _ in range(min(steps, 6)):
                self._step()

    def advance(self):
        """The play's own clock (a sweep's level, a count)."""

    def _step(self):
        self._tick += 1
        self._pop = max(0, self._pop - 1)
        self._kick = max(0, self._kick - 1)
        self._press = max(0, self._press - 1)
        if self._sparks:
            for spark in self._sparks:
                spark[0] += spark[2]
                spark[1] += spark[3]
                spark[3] += 0.3
                spark[4] -= 1
            self._sparks = [s for s in self._sparks if s[4] > 0]

    def handle_event(self, event):
        """A press (A, a click or a tap); False when it was not one or the
        play is over."""
        if event[0] not in ("A", "LCLICK") or self.done:
            return False
        if self.started is None:
            self.start()
        runtime_globals.game_sound.play("menu")
        self.press()
        return True

    def press(self):
        raise NotImplementedError

    def show_press(self, tick, full=False):
        """The press's show (Flashy Effects): tick *tick* lights once, the
        casing kicks, the prompt sinks; a full bar throws sparks."""
        if not flashy():
            return
        self._pop, self._pop_at = POP_STEPS, tick
        self._kick, self._press = KICK_STEPS, PRESS_STEPS
        if full:
            x, y = self._well_origin()
            cx, cy = x + WELL_W - TICK_W // 2, y + (self.CASE_H - 2 * PAD) // 2
            for k in range(10):
                side = -1 if k % 2 else 1
                self._sparks.append([cx + side * self._rng.uniform(0, 3), cy + self._rng.uniform(-5, 5),
                                     side * self._rng.uniform(0.5, 2.4), self._rng.uniform(-2.6, 0.2),
                                     self._rng.randint(7, 12), bar.WHITE if k % 3 == 0 else bar.MAX])

    # ------------------------------------------------------------ drawing
    def size(self):
        return CASE_W + 2 * MARGIN, MARGIN + WORD_H + WORD_GAP + self.CASE_H + PROMPT_GAP + kit.PROMPT_H + 1 + MARGIN

    def _case_origin(self):
        return MARGIN, MARGIN + WORD_H + WORD_GAP

    def _well_origin(self):
        x, y = self._case_origin()
        return x + PAD, y + PAD

    def _casing(self):
        """The casing with what never changes in it (once)."""
        if self._case is None:
            case = kit.casing(CASE_W, self.CASE_H)
            self.paint_case(case)
            self._case = case
        return self._case

    def paint_case(self, case):
        pass

    def paint(self, canvas, ox, oy):
        """The play's own picture in the well, its origin at (ox, oy)."""

    def word_rows(self):
        """[(rows, x in the well)] the words over the casing."""
        return [(self.WORD, 0)]

    def state(self):
        """What the picture depends on (its cache key)."""
        return ()

    def running(self):
        return self.started is not None and not self.done

    def _base(self, kick):
        """The words and the casing (dropped a pixel while it kicks): made
        once a look, copied for every state's picture."""
        key = (kick, self.base_state())
        base = self._bases.get(key)
        if base is None:
            w, h = self.size()
            base = pygame.Surface((w, h))
            base.fill(kit.KEY)
            cx, cy = self._case_origin()
            for rows, x in self.word_rows():
                kit.outlined(base, rows, cx + PAD + x, MARGIN, WORD, bar.OUTLINE, kit.DOT, WORD_SHADE)
            base.blit(self._casing(), (cx, cy + kick))
            if len(self._bases) > 16:
                self._bases.clear()
            self._bases[key] = base
        return base

    def base_state(self):
        """What the words depend on (Ver.3's count)."""
        return None

    def picture(self):
        w, _h = self.size()
        kick = 1 if self._kick else 0
        canvas = self._base(kick).copy()
        cx, cy = self._case_origin()
        cy += kick
        self.paint(canvas, cx + PAD, cy + PAD)
        for x, y, _vx, _vy, life, color in self._sparks:
            size = 2 if life > 4 else 1
            canvas.fill(color, (int(x), int(y) + kick, size, size))
        blink = self.running() and (self._tick // 8) % 2 == 0 and flashy()
        kit.prompt(canvas, w // 2, cy + self.CASE_H + PROMPT_GAP, down=self._press > 0, lit=blink)
        return canvas

    def draw(self, surface):
        """The screen, left of the middle (the Digimon stand on the right)."""
        self.update()
        scale = max(1, int(runtime_globals.UI_SCALE))
        key = None
        if not self._sparks:
            key = self.state() + (self._pop > 0, self._pop_at, bool(self._kick), self._press > 0,
                                  (self._tick // 8) % 2 if (self.running() and flashy()) else 0,
                                  runtime_globals.INPUT_MODE, scale)
        image = self._pictures.get(key) if key is not None else None
        if image is None:
            image = self.picture()
            if scale > 1:
                image = pygame.transform.scale(image, (image.get_width() * scale, image.get_height() * scale))
            image.set_colorkey(kit.KEY, pygame.RLEACCEL)
            if key is not None:
                if len(self._pictures) > 64:
                    self._pictures.clear()
                self._pictures[key] = image
        cx = runtime_globals.SCREEN_WIDTH // 2 - OFFSET_X * scale
        cy = runtime_globals.SCREEN_HEIGHT // 2
        surface.blit(image, (cx - image.get_width() // 2, cy - image.get_height() // 2))


class PowerBar(PowerScreen):
    """A play with the bar: fourteen ticks in the well, ghosts where none is
    lit, the mark over the middle the device has, the last tick marked as
    the one that wins."""

    def paint_case(self, case):
        for i in range(TICKS):
            case.fill(GHOST, self.tick_rect(i).move(PAD, PAD))
        # The device's mark over the bar's middle
        case.fill(bar.RIM_LIGHT, (CASE_W // 2 - 1, 0, 2, 3))
        # The tick that wins: the Dummy bar's yellow, above and under it
        rect = self.tick_rect(TICKS - 1).move(PAD, PAD)
        case.fill(bar.GOOD, (rect.x, 1, rect.w, 2))
        case.fill(bar.GOOD, (rect.x, self.CASE_H - 3, rect.w, 2))

    @staticmethod
    def tick_rect(i):
        """Tick *i* in the well (1x)."""
        return pygame.Rect(i * (TICK_W + TICK_GAP), 0, TICK_W, TICK_H)

    def paint(self, canvas, ox, oy):
        full = self.strength >= TICKS
        pulse = full and self.done and (self._tick // 8) % 2 and flashy()
        for i in range(min(self.strength, TICKS)):
            rect = self.tick_rect(i).move(ox, oy)
            color = tick_color(i)
            if self._pop and i == self._pop_at:
                canvas.fill(bar.WHITE, rect)            # the press: lit once, 0.1 s
                continue
            if pulse and i == TICKS - 1:
                color = bar._mix(color, bar.WHITE, 0.35)    # MAX pulses, 0.27 s a state
            canvas.fill(color, rect)
            canvas.fill(bar._mix(color, bar.WHITE, 0.45), (rect.x, rect.y, rect.w, 1))
            canvas.fill(bar._mix(color, bar.BLACK, 0.35), (rect.x, rect.bottom - 1, rect.w, 1))

    def state(self):
        full = self.strength >= TICKS and self.done and flashy()
        return (self.strength, self.done, (self._tick // 8) % 2 if full else 0)


class PowerSweep(PowerBar):
    """Ver.2 and Ver.5: the bar fills by itself, a tick a step, and starts
    again from empty; A stops it; a full bar is the max.

    Seen (dmc_v2 0:03.6-0:05.7): "Power" over an empty bar, which fills in
    about 0.7 s, is empty again the frame after its top and fills again; it
    then stands full 0.7 s and the attack follows. Seen (dmc_v5 0:00-0:02.4
    and 0:08.9-0:11.3): the same screen, the bar filling once in 1.95 s both
    times (a tick every 0.14 s), standing full 0.5 s, then the attack.
    Inferred: that A is what stops it (no recording shows a hand or a miss),
    that Ver.5's is the same play as Ver.2's with a slower bar (the two
    screens are the same; it never passes its top in the recording, so it
    may as well be filled by presses), and what a bar stopped short does.
    Ours: the top lasts ``top_steps`` steps (Ver.2's three, 0.15 s, where the
    device seems to show it one: at a tick every 0.05 s it could hardly be
    hit); left alone for AUTO_STOP_MS it goes out, an empty bar.
    """

    def __init__(self, step_ms=50, top_steps=1):
        super().__init__()
        self.step_ms = step_ms
        self.top_steps = top_steps

    def level_at(self, elapsed_ms):
        """The ticks lit *elapsed_ms* after the start: 0 up to 14, the top
        held ``top_steps`` steps, then from 0 again."""
        index = int(elapsed_ms // self.step_ms) % (TICKS + self.top_steps)
        return min(TICKS, index)

    def advance(self):
        elapsed = self.elapsed()
        self.strength = self.level_at(elapsed)
        if elapsed >= AUTO_STOP_MS:
            # Left alone, it goes out: never the max by doing nothing
            self.strength = 0
            self.finish()

    def press(self):
        self.strength = self.level_at(self.elapsed())
        self.finish()
        self.show_press(self.strength - 1, full=self.strength >= TICKS)


class PowerMash(PowerBar):
    """Ver.3: a count from 5 to 0 beside "Pow", a second a number; every
    press lights a tick; a full bar when the count ends is the max.

    Seen (dmc_v3 5:13.6-5:19.3): "Pow 5", 4, 3, 2, 1 a second each over the
    bar, then 0 for 0.6 s and the attack; the bar empty until the player
    began at 2, then full within the second and a half left; the count ran
    on to 0 with the bar full. Inferred: a press is a tick (the ticks seem to
    come two at a time on the device: seven presses; ours is the Dummy bar's
    fourteen), and that presses stop counting at 0.
    """

    WORD = kit.POW
    COUNT_FROM = 5
    COUNT_MS = 1000

    def count_at(self, elapsed_ms):
        """The number shown *elapsed_ms* after the start."""
        return max(0, self.COUNT_FROM - int(elapsed_ms // self.COUNT_MS))

    @property
    def count(self):
        return self.count_at(self.elapsed()) if not self.done else 0

    def advance(self):
        if self.elapsed() >= self.COUNT_FROM * self.COUNT_MS:
            self.finish()

    def press(self):
        if self.strength < TICKS:
            self.strength += 1
            self.show_press(self.strength - 1, full=self.strength >= TICKS)
        elif flashy():
            self._press = PRESS_STEPS

    def word_rows(self):
        digit = kit.DIGITS[str(self.count)]
        return [(self.WORD, 0), (digit, WELL_W - 4 * kit.DOT)]

    def base_state(self):
        return self.count

    def state(self):
        return super().state() + (self.count,)


class PowerPercent(PowerScreen):
    """Ver.4: a number under "Power" climbs 0%, 10% ... 100% and starts again
    from 0%; A stops it; 100% is the max.

    Seen (dmc_v4 0:02.7-0:05.6): 0% to 100% in tens, a step every 0.225 s,
    stopped at 100%, which stood 0.75 s before the attack. The owner: "from
    0% to 100% then 0 and up, only 100% is a win". Inferred: that A stops it.
    Ours: the number in the Dummy bar's casing, cold blue, red at 100%.
    """

    CASE_H = NUMBER_CASE_H
    STEP_MS = 225
    TOP = 100

    def percent_at(self, elapsed_ms):
        """The number shown *elapsed_ms* after the start."""
        return (int(elapsed_ms // self.STEP_MS) % 11) * 10

    @property
    def percent(self):
        return self.strength * 10

    @property
    def won(self):
        return self.done and self.percent >= self.TOP

    def advance(self):
        elapsed = self.elapsed()
        self.strength = self.percent_at(elapsed) // 10
        if elapsed >= AUTO_STOP_MS:
            # Left alone, it stops on 0%
            self.strength = 0
            self.finish()

    def press(self):
        self.strength = self.percent_at(self.elapsed()) // 10
        self.finish()
        self.show_press(0, full=self.percent >= self.TOP)

    def paint(self, canvas, ox, oy):
        rows = kit.number_rows("%d%%" % self.percent)
        top = self.percent >= self.TOP
        color = bar.MAX if top else bar._mix(bar.COLD_FROM, bar.COLD_TO, self.percent / 100)
        # No lit flash on the stop: the number is wider than what may flash
        if top and self.done and (self._tick // 8) % 2 and flashy():
            color = bar._mix(color, bar.WHITE, 0.35)
        kit.ink(canvas, rows, ox + WELL_W - kit.rows_width(rows) * kit.DOT, oy, color, kit.DOT,
                bar._mix(color, bar.BLACK, 0.35))

    def state(self):
        top = self.percent >= self.TOP and self.done and flashy()
        return (self.strength, self.done, (self._tick // 8) % 2 if top else 0)
