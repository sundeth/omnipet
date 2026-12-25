"""The iC's rhythm charge: the reading of the last two presses, and the bars
that follow it one press at a time.

Six seconds of button input follow READY; then, as on the device (measured
2026-11-10 on the owner's recordings), the reading goes out for half a
second, shows for half, goes out for half and stands for two before the
attack. Scoring lives in rpm_rhythm; the evidence is in
utilities/claude/docs/design/ic_rpm.md. All positions below use the 240x240
layout at 1x.

**As the device does it:** the reading is a lone 0 until the second press and
two digits from then on (00, 05, 70); reading and bars change only on a
press; an empty bar is not drawn (here a faint ghost of its place: ours),
a bar earned appears whole. The device's marks are still; lighting them as a
rev counter is ours, like the colours and the press show.

**The look** (UI rework 3.0, 2026-11-07; owner: the iC's own style, coloured
and enhanced; the play unchanged). The device's RPM screen redrawn in the
iC's colours (its READY/START screens: the pale LCD, navy and blue, orange
and amber): the reading big at the top in blue tones that turn the colour of
the highest bar lit, the device's marks beside it and beside the RPM plate
(they light as a rev counter with the reading), the RPM plate itself (navy,
its letters pale), the device's ramp as an orange belt (plain: owner,
2026-11-08, its running stripes went), and the ten bars, yellow to red, on
the device's own grid.

The bars pump with the rhythm: a press that reads the Digimon's own RPM
throbs the lit bars and the plate's rim; a bar earned flashes its rim white
and bursts; a bar lost (the reading moved away from the Digimon's RPM)
flashes its place red. The button (A; CLICK or TAP for the pointer) sinks
with each press; a click or a tap rings where it lands. Then the reading
blinks twice, slowly, and stands.

Drawn at 1x and scaled whole (`UIManager.ui_scale`, centred by its offset);
the still parts are made once per screen size (one full-screen blit a
frame), the rest is small fills and cached pictures; the effects step on the
clock (count_bar.PressFx).
"""
import pygame

from battle.sim.battle_utils import ic_rpm_target
from core import runtime_globals
from ui.fx_settings import flashy
from ui.minigames.count_bar import (
    Layer, PressFx, bar_tones, draw_lit_bar, draw_rim, keyed, mix,
    prompt_pictures, prompt_text, screen_rect,
)
from ui.minigames.rpm_rhythm import CHARGE_MS, MAX_RPM, RPMRhythm


#: How long the player has to keep the rate up.
DURATION_MS = CHARGE_MS
#: Then the reading blinks -- out, back, out, half a second each -- and
#: stands so it can be read: the device's own ending (out at the end tone,
#: back at +0.5 s, out at +1.0 s, back at +1.5 s, the attack at +3.5 s; the
#: same within a frame on every charge measured).
BLINK_MS = 1500
HOLD_MS = 2000
#: A full off-on cycle of the blink (it starts off).
BLINK_PERIOD_MS = 1000

BAR_COUNT = 10

#: The old green screen (no longer drawn), the record of this charge's screen
#: **The device's own geometry**, in its 32 pixels, scaled onto the 240-wide
#: layout: a 2-pixel border on the left, then ten 2-pixel bars a pixel apart,
#: which fills 31 of the 32 and leaves the last pixel as the right border.
DEVICE_WIDTH = 32
DEVICE_BORDER = 2
DEVICE_BAR = 2
DEVICE_GAP = 1
LAYOUT_WIDTH = 240
#: 7.5 layout pixels to the device's one.
DEVICE_SCALE = LAYOUT_WIDTH / DEVICE_WIDTH

#: Every bar is the same height, and it is the tallest the Mini's stepped
#: row reaches -- eight steps of eight -- so the two charges sit on the same
#: baseline and fill the same band of the screen.
BAR_HEIGHT = 64
BAR_BOTTOM = 230
BAR_FIRST_COLOR = (255, 210, 0)
BAR_LAST_COLOR = (255, 0, 0)

# ---------------------------------------------------------------- the iC's colours
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
PALE, PALE_LOW, GRID = (231, 236, 255), (210, 220, 250), (214, 223, 252)
NAVY, BLUE, SKY = (0, 61, 155), (0, 106, 199), (0, 162, 255)
ORANGE, DEEP, AMBER = (253, 130, 63), (239, 76, 0), (255, 183, 35)
MISS = (234, 60, 72)
INK = (12, 26, 78)
SHADOW = (196, 202, 236)
SLOT, SLOT_TOP = (196, 208, 244), (172, 186, 232)
#: An empty bar's place: the device draws nothing there, this is its ghost
GHOST = (200, 211, 245)
#: The marks: a rev counter, sky blue to deep orange
MARK_COLORS = ((0, 162, 255), (0, 132, 232), (60, 120, 220), (120, 120, 210),
               (255, 183, 35), (253, 150, 50), (253, 120, 50), (239, 76, 0))
#: Where things are (layout)
NUMBER_RIGHT, NUMBER_MIDDLE = 108, 50
PROMPT_CENTER = (30, 50)
MARKS_TOP = ((16, 90, 10), (32, 90, 14), (52, 90, 18), (76, 90, 22))          # beside the plate
MARKS_HIGH = ((122, 42, 10), (138, 42, 14), (158, 42, 18), (182, 42, 22))     # beside the reading
MARK_H = 16
PLATE = pygame.Rect(116, 84, 110, 28)
#: The ramp: a thin line from the left, a climb, the thick belt to the right
RAMP_TOP, RAMP_BOTTOM, RAMP_LINE = 120, 156, 148
RAMP_CLIMB = (100, 124)


def bar_rect(index):
    """Bar *index*'s rect on the 240x240 layout, left to right.

    Derived from the device's own pixels rather than written out, so the
    spacing stays the device's if the layout width ever changes.
    """
    left = (DEVICE_BORDER + index * (DEVICE_BAR + DEVICE_GAP)) * DEVICE_SCALE
    return pygame.Rect(round(left), BAR_BOTTOM - BAR_HEIGHT,
                       round(DEVICE_BAR * DEVICE_SCALE), BAR_HEIGHT)


def bar_color(index):
    """Bar *index*'s colour, running evenly from yellow to pure red."""
    t = index / (BAR_COUNT - 1)
    return tuple(round(a + (b - a) * t) for a, b in zip(BAR_FIRST_COLOR, BAR_LAST_COLOR))


def label_color(bars):
    """The counter wears the colour of the highest bar it has lit."""
    return bar_color(max(0, min(BAR_COUNT - 1, int(bars) - 1)))


def mark_rects():
    """The eight marks, in the order they light: beside the plate, then
    beside the reading."""
    return [pygame.Rect(x, y, w, MARK_H) for x, y, w in MARKS_TOP + MARKS_HIGH]


_layers = {}


def _cached(key, build):
    picture = _layers.get(key)
    if picture is None:
        if len(_layers) > 12:
            _layers.clear()
        picture = _layers[key] = build()
    return picture


def _cell(canvas, rect, inside=SLOT, top=SLOT_TOP, shadow=True):
    """A cell of the iC's LCD at *rect* (canvas pixels): its shadow (none on
    a keyed layer), its ink rim, its pale inside."""
    if shadow:
        canvas.fill(SHADOW, rect.inflate(2, 2).move(2, 2), special_flags=pygame.BLEND_RGB_MULT)
    canvas.fill(INK, rect.inflate(2, 2))
    canvas.fill(inside, rect)
    canvas.fill(top, (rect.x, rect.y, rect.w, 1))


_lit_bars = {}


def lit_bar(index, s):
    """Bar *index* lit, in its ink rim, at scale *s*: made once (one opaque
    blit a bar a frame instead of its five fills)."""
    pictures = _lit_bars.get(s)
    if pictures is None:
        if len(_lit_bars) > 3:
            _lit_bars.clear()
        pictures = []
        for i in range(BAR_COUNT):
            r = bar_rect(i)
            picture = pygame.Surface(((r.w + 2) * s, (r.h + 2) * s))
            picture.fill(INK)
            draw_lit_bar(picture, pygame.Rect(s, s, r.w * s, r.h * s), s, bar_tones(bar_color(i)))
            pictures.append(picture.convert() if pygame.display.get_surface() else picture)
        _lit_bars[s] = pictures
    return pictures[index]


def plate_word():
    from ui.components.minigame_banners import render_word
    return render_word("RPM", 3, (WHITE, PALE, (176, 206, 255)), INK)


#: The iC's LCD: (the light, lower down, the faint dots, the bands, their
#: edge). The Burst's Air Signal paints the same screen in its own
#: (ui.minigames.air_signal.BURST_TONES; owner, 2026-12-02: "the IC ones
#: share one and the burst minigames could use a distinct one in the same
#: motif as ic, but distinct colors").
IC_TONES = (PALE, PALE_LOW, GRID, NAVY, BLUE)


def paint_lcd(canvas, L, T, tones=IC_TONES):
    """The iC's pale LCD on *canvas* at 1x (the layout's (0, 0) at (L, T)):
    a soft gradient, its dots faint on the device's own pitch (7.5: 7 and 8
    by turns), navy bands top and bottom as its START screen has (*tones*:
    another device's colours, IC_TONES' order)."""
    pale, low, grid, band, edge = tones
    W, H = canvas.get_size()
    for cy in range(H):
        t = max(0.0, min(1.0, (cy - T) / 240))
        canvas.fill(mix(pale, low, t), (0, cy, W, 1))
    for k in range(-(L // 7) - 2, (W - L) // 7 + 2):
        x = L + round(k * 7.5)
        if 0 <= x < W:
            for j in range(-(T // 7) - 2, (H - T) // 7 + 2):
                y = T + round(j * 7.5)
                if 0 <= y < H:
                    canvas.fill(grid, (x, y, 1, 1))
    canvas.fill(band, (0, 0, W, T + 4))
    canvas.fill(edge, (0, T + 4, W, 1))
    canvas.fill(band, (0, T + 236, W, H - T - 236))
    canvas.fill(edge, (0, T + 235, W, 1))


def scenery(ui, tones=IC_TONES, lines=None):
    """The pale LCD alone: training's attack plays on it. Once per size
    (*tones*, *lines*: another device's LCD and speed lines)."""
    width, height = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
    line, light = lines or (LINE, LINE_LIGHT)
    key = ("rpm-scenery", tones, line, width, height, ui.ui_scale, ui.ui_offset_x, ui.ui_offset_y)

    def build():
        layer = Layer(ui, width, height)
        canvas = layer.canvas
        paint_lcd(canvas, layer.L, layer.T, tones)
        # Speed lines, as trail the iC's swooshes, faint
        W = canvas.get_width()
        for tile in range(-(layer.L // 240) - 2, (W - layer.L) // 240 + 2):
            for x, y, length in SPEED_LINES:
                x0 = layer.L + tile * 240 + x
                canvas.fill(line, (x0, layer.T + y, length, 2))
                canvas.fill(light, (x0, layer.T + y, 3, 2))
        return layer.finish()

    return _cached(key, build)


#: The attack backdrop's speed lines (x, y, length) a 240 tile, and their tones
SPEED_LINES = ((14, 44, 28), (38, 54, 14), (126, 34, 22), (150, 64, 34), (174, 76, 14), (8, 170, 36),
               (36, 182, 18), (112, 196, 30), (140, 208, 16), (196, 186, 24), (70, 118, 20), (88, 128, 12))
LINE, LINE_LIGHT = (200, 212, 250), (184, 198, 246)


def backdrop(ui, scenery=True):
    """The full screen with everything still on it, once per screen size:
    the pale LCD with its dot grid, the marks' and bars' cells, the RPM
    plate, the ramp's shape. Without *scenery* (a battle: the screen's
    background is training's only, owner 2026-11-08) the parts alone, keyed,
    over the battle's own background, no shadows."""
    width, height = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
    key = ("rpm-bg", scenery, width, height, ui.ui_scale, ui.ui_offset_x, ui.ui_offset_y)

    def build():
        layer = Layer(ui, width, height, keyed=not scenery)
        canvas = layer.canvas
        W, H = canvas.get_size()
        L, T = layer.L, layer.T
        if scenery:
            paint_lcd(canvas, L, T)
        for r in mark_rects():
            _cell(canvas, layer.rect(r.x, r.y, r.w, r.h), shadow=scenery)
        # The bars' places. On the LCD: ghosts, no rim (an empty bar is not
        # there on the device; a lit one brings its own ink). Over a battle's
        # background a ghost cannot be faint, so the cells stay as they were.
        for i in range(BAR_COUNT):
            r = bar_rect(i)
            if scenery:
                canvas.fill(GHOST, layer.rect(r.x, r.y, r.w, r.h))
                canvas.fill(mix(bar_color(i), GHOST, 0.6), (L + r.x, T + r.bottom - 2, r.w, 2))
            else:
                _cell(canvas, layer.rect(r.x, r.y, r.w, r.h), shadow=False)
                canvas.fill(mix(bar_color(i), SLOT, 0.7), (L + r.x, T + r.y + 1, 1, r.h - 1))
        # The RPM plate
        plate = layer.rect(*PLATE)
        if scenery:
            canvas.fill(SHADOW, plate.inflate(2, 2).move(3, 3), special_flags=pygame.BLEND_RGB_MULT)
        canvas.fill(INK, plate.inflate(2, 2))
        canvas.fill(NAVY, plate)
        canvas.fill(BLUE, (plate.x, plate.y, plate.w, 2))
        canvas.fill(mix(NAVY, BLACK, 0.35), (plate.x, plate.bottom - 2, plate.w, 2))
        word = plate_word()
        canvas.blit(word, (plate.centerx - word.get_width() // 2 + 1, plate.centery - word.get_height() // 2 + 1))
        # The ramp, one shape across the screen: the line from the left edge,
        # the climb, the belt to the right edge; its shadow, ink, orange,
        # the lit top edge and the deep underside
        c0, c1 = L + RAMP_CLIMB[0], L + RAMP_CLIMB[1]
        line, top, bottom = T + RAMP_LINE, T + RAMP_TOP, T + RAMP_BOTTOM

        def ramp(lift, drop):
            return [(0, line - lift), (c0, line - lift), (c1, top - lift), (W, top - lift),
                    (W, bottom - drop), (0, bottom - drop)]

        if scenery:
            shade = pygame.Surface((W, H))
            shade.fill(WHITE)
            pygame.draw.polygon(shade, SHADOW, [(x + 2, y + 2) for x, y in ramp(1, 0)])
            canvas.blit(shade, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        pygame.draw.polygon(canvas, INK, ramp(1, 0))
        pygame.draw.polygon(canvas, ORANGE, ramp(0, 1))
        pygame.draw.lines(canvas, mix(ORANGE, WHITE, 0.45), False, ramp(0, 1)[:4])
        canvas.fill(DEEP, (0, bottom - 3, W, 2))
        return layer.finish()

    return _cached(key, build)


class RPM:
    """Press A or click steadily; pace and consistency earn the charge."""

    def __init__(self, ui_manager, pet=None) -> None:
        self.ui_manager = ui_manager
        #: Training draws the iC's pale LCD behind; a battle (the default)
        #: its own background (owner, 2026-11-08: training's only)
        self.in_training = False
        self.pet = pet
        self.presses = 0
        self.rpm = 0
        self.start_ticks = None
        # The pet's preferred pace; hitting it once does not fill the meter.
        self.target = ic_rpm_target(pet)
        self.rhythm = RPMRhythm(self.target)
        self._label_cache = None
        self.fx = PressFx(55, ripple_color=AMBER)
        self._seen_bars = 0
        # The still pictures are made now, not on the play's first frames
        backdrop(ui_manager)

    def start(self):
        """Start the clock. Called when the charge begins, not when READY does."""
        self.presses = 0
        self.rpm = 0
        self.rhythm = RPMRhythm(self.target)
        self._label_cache = None
        self._seen_bars = 0
        self.start_ticks = pygame.time.get_ticks()

    def _elapsed(self):
        if self.start_ticks is None:
            return 0
        return pygame.time.get_ticks() - self.start_ticks

    def is_counting(self):
        """Whether presses still register."""
        return self.start_ticks is not None and self._elapsed() < DURATION_MS

    def is_blinking(self):
        elapsed = self._elapsed()
        return (self.start_ticks is not None
                and DURATION_MS <= elapsed < DURATION_MS + BLINK_MS)

    def is_time_up(self):
        """True once the counter has blinked and then been held steady."""
        return (self.start_ticks is not None
                and self._elapsed() >= DURATION_MS + BLINK_MS + HOLD_MS)

    def update(self):
        """Move the charge's clock (nothing decays between presses)."""
        if self.start_ticks is not None:
            self.rhythm.advance(self._elapsed())
            self.rpm = self.rhythm.rpm
        self._watch_bars()

    def handle_event(self, event):
        """Count a press. Returns True when the event was one.

        A press after the time is up is swallowed rather than counted: the
        reading on screen is the one the battle will use.
        """
        event_type, event_data = event
        if event_type not in ("A", "LCLICK"):
            return False
        if not self.is_counting():
            return True
        before = self.rhythm.bars
        accepted = self.rhythm.press(self._elapsed())
        if accepted:
            # The iC's own key chirp (owner, 2026-11-11: "IC menu pressed for
            # the mini game could also use the same sound as the IC")
            runtime_globals.game_sound.play("ic_menu")
        self.presses = len(self.rhythm.press_times)
        self.rpm = self.rhythm.rpm
        self._show_press(before, accepted, event_type, event_data)
        return True

    # ------------------------------------------------------------ the show
    def _show_press(self, before, accepted, event_type, event_data):
        """A press's show: a bar earned bursts; on the Digimon's own RPM the
        bars pump; a bar lost flashes its place red (_watch_bars)."""
        fx = self.fx
        fx.pressed()
        if event_type == "LCLICK" and event_data and "pos" in event_data:
            fx.ripple(event_data["pos"])
        if not accepted:
            return
        rhythm = self.rhythm
        if rhythm.measured and rhythm.level >= BAR_COUNT:
            fx.set("beat", 3)
        if rhythm.bars > before:
            self._earned(rhythm.bars - 1)
        elif rhythm.bars < before:
            r = bar_rect(rhythm.bars)
            fx.burst(r.centerx, r.y - 1, 3, (150, 160, 200), spread=1.2, up=1.4)
        self._watch_bars()

    def _earned(self, index):
        r = bar_rect(index)
        self.fx.set(("pop", index), 5)
        self.fx.burst(r.centerx, r.y - 1, 9, mix(bar_color(index), WHITE, 0.3))

    def _watch_bars(self):
        """A bar lost flashes its place red."""
        bars = self.rhythm.bars
        if bars < self._seen_bars:
            for i in range(bars, self._seen_bars):
                self.fx.set(("miss", i), 6)
        self._seen_bars = bars

    def get_rpm(self):
        return self.rpm

    def scenery(self):
        """The screen's LCD without its parts (training's attack plays on it)."""
        return scenery(self.ui_manager)

    def get_presses(self):
        return self.presses

    def get_bars(self, target=None):
        """Earned charge, or the same press history evaluated for another pet."""
        return self.rhythm.bars_for_target(self.target if target is None else target)

    def _label_visible(self):
        """The reading is solid while counting and while held; in between it
        goes out, comes back and goes out, as the device's does."""
        if not self.is_blinking():
            return True
        return ((self._elapsed() - DURATION_MS) % BLINK_PERIOD_MS) >= BLINK_PERIOD_MS // 2

    def reading_text(self):
        """The reading as the device writes it: a lone 0 until a rate has
        been measured, two digits from then on (00, 05, 70)."""
        return "%02d" % self.rpm if self.rhythm.measured else "0"

    # ------------------------------------------------------------ drawing
    def _label(self, lit, s):
        """The reading in the banners' font, the colour of the highest bar
        lit, ink-rimmed, scaled whole: cached on (text, bars)."""
        text = self.reading_text()
        key = (text, lit)
        if self._label_cache is None or self._label_cache[0] != key:
            from ui.components.minigame_banners import render_word
            color = label_color(lit)
            tones = (mix(color, WHITE, 0.55), color, mix(color, (150, 20, 0), 0.3))
            self._label_cache = (key, keyed(render_word(text, 4, tones, INK), s))
        picture = self._label_cache[1]
        return picture, picture.get_width() // s

    def draw(self, surface):
        ui = self.ui_manager
        s = max(1, int(ui.ui_scale))
        origin = (ui.ui_offset_x, ui.ui_offset_y)
        fx = self.fx
        fx.advance()
        self._watch_bars()
        surface.blit(backdrop(ui, self.in_training), (0, 0))
        lit = self.get_bars()
        counting = self.is_counting()
        # The marks, a rev counter with the reading
        marks = mark_rects()
        on = round(len(marks) * min(self.rpm, MAX_RPM) / MAX_RPM)
        for k, r in enumerate(marks):
            if k < on:
                rect = screen_rect(origin, s, *r)
                color = MARK_COLORS[k]
                surface.fill(color, rect)
                surface.fill(mix(color, WHITE, 0.45), (rect.x, rect.y, rect.w, s))
                surface.fill(mix(color, BLACK, 0.25), (rect.x, rect.bottom - s, rect.w, s))
        # The plate's rim throbs with a beat in time
        if fx.get("beat"):
            draw_rim(surface, screen_rect(origin, s, *PLATE), s, AMBER)
        # The reading (cached even while it blinks off)
        picture, w1 = self._label(lit, s)
        if self._label_visible():
            hop = -1 if fx.get("beat") > 1 else 0
            surface.blit(picture, (origin[0] + (NUMBER_RIGHT - w1) * s,
                                   origin[1] + (NUMBER_MIDDLE - 18 + hop) * s))
        # The button that plays
        if counting:
            pictures = prompt_pictures(prompt_text(), s, face=ORANGE, down=DEEP, outline=INK)
            picture = pictures[1] if fx.get("press") else (pictures[2] if fx.idle() else pictures[0])
            cx, cy = PROMPT_CENTER
            surface.blit(picture, (origin[0] + (cx - picture.get_width() // s // 2) * s, origin[1] + (cy - 8) * s))
        self._draw_bars(surface, origin, s, lit)
        fx.draw_sparks(surface, origin, s)
        fx.draw_ripples(surface, s)

    def _draw_bars(self, surface, origin, s, lit):
        fx = self.fx
        beat = fx.get("beat")
        settled = not self.is_counting() and self.start_ticks is not None
        run = (fx.tick % 40) // 2 if (settled and flashy()) else -1
        for i in range(BAR_COUNT):
            r = screen_rect(origin, s, *bar_rect(i))
            if i < lit:
                surface.blit(lit_bar(i, s), (r.x - s, r.y - s))
                if beat or run == i:
                    surface.fill(WHITE, (r.x, r.y, r.w, 2 * s))
                if beat > 1:
                    # The pump: the top of every lit bar throbs
                    surface.fill(mix(bar_color(i), WHITE, 0.75), (r.x, r.y + 2 * s, r.w, 2 * s))
                pop = fx.get(("pop", i))
                if pop:
                    draw_rim(surface, r, s, WHITE if pop > 2 else AMBER)
            miss = fx.get(("miss", i))
            if miss:                    # steady red (flash safety: it flickered)
                draw_rim(surface, r, s, MISS)

