"""
Twin Charge - the Digimon Twin's charge before ONE attack (2026-11-11).

The Twin charges every attack on its own, in training and in battle alike
(owner, 2026-11-11: "it has a "charge" phase for every attack ... a problem
that we will have for the battles too, but we need to design the minigame
with that in mind"). This is that one charge, as a component: the training
(training.twin_training) plays it three times, a battle will play it before
each of its turns.

**The device** (utilities/TWIN/TWIN_RESEARCH.md, "Training, read off the
device"; the owner's recording of 2026-11-01 read frame by frame, 30 fps):

    the call     the alert mark beside the Digimon, about a quarter of a
                 second (7 frames: 3.97-4.20 s, 10.87-11.07, 17.63-17.87)
    the window   2.0 s (4.23-6.30, 11.10-13.14, 17.90-19.94: the same three
                 times, whatever was pressed and whenever the pressing began,
                 so it is a fixed window, not one that closes when the presses
                 stop). The button is mashed; an arrow (the "training bar", a
                 chevron of 6 x 3 dots) is added for every 3 presses, stacked
                 from the foot of the screen up beside the Digimon, 4 at most
    the pause    the arrows go and the Digimon stands half a second (6.30-6.80)
                 before it winds up for the attack the presses chose

**The rules** (measured by the owner on a Baby I and two Children, one press
count at a time; nhoko's guide for the names, the score and the damage):

    presses      0-1 Single, 2-4 Super, 5-9 Double, 10 and more Hyper, the
                 same at every stage (owner, 2026-11-24: "have been playing
                 with it and seem to stay constant, also the captures match";
                 ``hyper_presses``)
    arrows       presses // 3, at most 4: they do not follow the shot
    score        Single 0, Super 1, Double 2, Hyper 4 (a training adds its
                 three up; ``grade_of``)
    damage       1, 2, 3, 4 (a battle: battle.sim.protocol_constants.TWIN)

The number 0-3 of a shot (``SINGLE`` .. ``HYPER``) is the low two bits of the
turn packet a Twin sends in a battle (TWIN_RESEARCH, "Battle turns"), so what
``shot()`` returns is what the wire carries.

**For a battle** (not wired: the Twin has no battle format yet). One
TwinCharge a Digimon that charges:

    charge = TwinCharge(ui_manager)        # in_training False: no helpers
    charge.start(hyper_presses(pet))       # before every turn
    ... each frame:  charge.handle_event(event)    # the player's A, a click, a tap
                     charge.update()
                     charge.draw(surface, charge.beside(pet_rect, towards="left"))
                                           # the stack on the side towards the opponent
    ... until charge.is_done(); then charge.shot() (0-3), charge.presses,
        charge.arrows

It is drawn as the device draws it: the arrows three pixels a dot (a
Digimon's 16 dots are 48), two dots from the Digimon, their foot level with
its own -- a Digimon and its stack are the Twin's 24 x 16 screen. The training
draws one stack a lane, each beside its Digimon (``TwinTraining.draw_charge``).

An opponent played by the game (or one whose presses come over a link) is
driven with ``press()`` instead of events.

**In Panic** (a battle's Digimon the last hit panicked: battle.sim.twin_wire,
"Panic"; owner, 2026-12-07: "panic shows the panic sprite for a little bit
then does show the minigame, but instead of pressing B, it asks for A
presses and plays the same laughter sound each press as the ending of the
training event communication, hitting 4 arrows avoids the enemies next
attack"): Panic's mark in the call's place and time (no call sound), then
the window as any, each press the Event's laugh (``PANIC_PRESS_SOUND``, the
game's happy laugh that ends the Sandbag) instead of the ticking. 4 arrows
(``ESCAPE_ARROWS``: 12 presses) escape it, and the shot that goes out is
``battle_shot()``: a Hyper escaped, a Single not. The game's button stays
the charge's own (A, a click, a tap): the device's two buttons are its
layout.

Drawn at 1x and scaled whole; every picture is made once a size and colour
keyed (no per-pixel alpha): a stack is one blit (``stack_picture``, a picture
a state), training's button and timer a blit and three fills more.
It runs on the clock, so it runs whoever calls ``update()``. With Gameplay >
Flashy Effects off it shows only what the device does: the call, the arrows
as they are won, nothing else (no ghost slots, no part-filled arrow, no
sparks, no timer; the arrows go when the window closes).
"""
import pygame

from core import runtime_globals
from ui import pixel_art
from ui.fx_settings import flashy
from ui.minigames.count_bar import PressFx, prompt_pictures, prompt_text
from utils.asset_utils import image_load

# ---------------------------------------------------------------- the rules
#: The call, the window and the pause after it (ms): read off the recording
ALERT_MS = 250
WINDOW_MS = 2000
SETTLE_MS = 500
#: An arrow every this many presses, and the most the device shows
ARROW_PRESSES = 3
MAX_ARROWS = 4
#: The presses that make a Super and a Double (measured: the same on the Baby
#: I and the Children), the same at every stage (owner, 2026-11-24).
SUPER_AT = 2
DOUBLE_AT = 5
#: The shots, as the wire numbers them
SINGLE, SUPER, DOUBLE, HYPER = 0, 1, 2, 3
SHOT_NAMES = ("Single", "Super", "Double", "Hyper")
#: nhoko's guide: a training's points a shot, a battle's damage a shot
SHOT_SCORE = (0, 1, 2, 4)
SHOT_DAMAGE = (1, 2, 3, 4)
#: A training's score bands (nhoko: 0-2, 3-5, 6-8, 9-11; three Hypers are 12)
#: onto Omnipet's grades 0-3, which index the module's training tables
GRADE_FROM = (0, 3, 6, 9)
#: The counter stops here (ours: nobody presses this often in two seconds)
MAX_PRESSES = 99
#: The arrows that escape Panic (owner, 2026-12-07: "hitting 4 arrows avoids
#: the enemies next attack, anything les is a guaranted hit")
ESCAPE_ARROWS = 4

#: The presses for a Hyper, the same for every Digimon at every stage (owner,
#: 2026-11-24). Measured 10 on the Children (Gaomon and Agumon in training,
#: 2026-11-02; Gabumon's 10-11 presses a Hyper in the 11-04 battle), and a
#: Vegiemon's battles (527-533) never gave a Hyper at 3 arrows (9-11 presses)
#: in three turns, so 9 is too few there. CONFLICT, settled towards 10: the
#: Baby I's training (YukimiBotamon, 2026-11-01) read a Hyper from 9. nhoko's
#: per-Digimon コマンド (10 to 15) is not what the device does.
DEFAULT_HYPER = 10


def hyper_presses(pet=None):
    """The presses any Digimon needs in one window for a Hyper: 10."""
    return DEFAULT_HYPER


def shot_for(presses, hyper_at=DEFAULT_HYPER):
    """The shot (SINGLE .. HYPER) *presses* in one window give a Digimon
    whose Hyper takes *hyper_at*."""
    presses = int(presses)
    if presses >= max(int(hyper_at), DOUBLE_AT + 1):
        return HYPER
    if presses >= DOUBLE_AT:
        return DOUBLE
    if presses >= SUPER_AT:
        return SUPER
    return SINGLE


def arrows_for(presses):
    """The arrows the device shows for *presses*: one every three, four at most."""
    return max(0, min(MAX_ARROWS, int(presses) // ARROW_PRESSES))


def score_of(shots):
    """A training's score: its shots' points added up."""
    return sum(SHOT_SCORE[max(0, min(3, int(shot)))] for shot in shots)


def grade_of(score):
    """The 0-3 grade (BAD, GOOD, GREAT, EXCELLENT) of a training's *score*:
    nhoko's four bands."""
    return sum(1 for floor in GRADE_FROM[1:] if score >= floor)


def pattern_value(shot):
    """A shot as the attack ladder numbers it (1 weak, 2 strong, 3 two weak,
    4 two strong: Training.ladder_sprite, TWIN.HIT_DAMAGE's keys)."""
    return max(0, min(3, int(shot))) + 1


# ---------------------------------------------------------------- the art
ART = "assets/minigames/twin/"
#: The art files' pixels a dot (utilities/claude/ui_rework/twin/build_art.py)
ART_DOT = 3
KEY = (255, 0, 255)
WHITE = (255, 255, 255)
#: The LCD's ink round every picture, an empty slot's cell (Count Bar's: the
#: Mini is the Twin's sibling)
INK = (22, 26, 46)
SLOT = (40, 48, 78)
#: The timer's bar (training only): its light
TIMER, TIMER_LOW = (255, 232, 140), (250, 150, 70)

_dots = {}
_pictures = {}


def dots(name):
    """The dots of ``assets/minigames/twin/<name>.png``: rows of colours,
    None where the LCD is clear. Read once."""
    rows = _dots.get(name)
    if rows is None:
        art = image_load(ART + name + ".png").convert_alpha()
        w, h = art.get_width() // ART_DOT, art.get_height() // ART_DOT
        rows = []
        for y in range(h):
            row = []
            for x in range(w):
                c = art.get_at((x * ART_DOT + 1, y * ART_DOT + 1))
                row.append(tuple(c)[:3] if c[3] > 127 else None)
            rows.append(row)
        _dots[name] = rows
    return rows


def paint_dots(rows, dot, color=None, rim=INK, only=None):
    """*rows* (``dots``) at 1x, *dot* pixels a dot, each dot one flat block
    (its own colour, or *color*: a colour, or a function of the dot's own),
    a pixel of *rim* round the shape (None: none); *only*: the rows drawn.
    Keyed on KEY; the picture is a pixel larger each side."""
    h, w = len(rows), len(rows[0])
    out = pygame.Surface((w * dot + 2, h * dot + 2))
    out.fill(KEY)
    cells = [(x, y, c) for y, row in enumerate(rows) for x, c in enumerate(row)
             if c is not None and (only is None or y in only)]
    if rim is not None:
        for x, y, _c in cells:
            out.fill(rim, (x * dot, y * dot, dot + 2, dot + 2))
    for x, y, c in cells:
        tone = c if color is None else (color(c) if callable(color) else color)
        out.fill(tone, (1 + x * dot, 1 + y * dot, dot, dot))
    return out


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def picture(name, dot, scale, look="plain", part=None):
    """A Twin picture at *dot* pixels a dot (1x) and the screen's *scale*,
    colour keyed (RLE), made once: *look* plain, lit (white, a press's pop),
    held (lighter: the charge is settled), pale (part-filled: *part* rows
    from its foot) or ghost (an empty slot)."""
    key = (name, dot, scale, look, part)
    found = _pictures.get(key)
    if found is None:
        rows = dots(name)
        only = None if part is None else set(range(len(rows) - part, len(rows)))
        color = {"plain": None, "lit": WHITE, "ghost": SLOT,
                 "held": lambda c: mix(c, WHITE, 0.35),
                 "pale": lambda c: mix(c, SLOT, 0.42)}[look]
        found = pixel_art.upscale(paint_dots(rows, dot, color, INK, only), scale)
        found.set_colorkey(KEY, pygame.RLEACCEL)
        if len(_pictures) > 160:
            _pictures.clear()
        _pictures[key] = found
    return found


def arrow_name(level):
    """The art of the stack's arrow *level* (0 the lowest)."""
    return f"arrow_{max(0, min(MAX_ARROWS - 1, level)) + 1}"


def stack_picture(arrows, dot, scale, look="plain", part=0, ghosts=False):
    """The whole stack as one picture, its foot the picture's foot: *arrows*
    won (*look*: plain; pop, the newest lit white; held, all lighter), the
    next one *part* rows filled, pale; *ghosts*: the slots not yet won.
    Colour keyed (RLE), made once a state, so a lane is one blit."""
    key = ("stack", arrows, dot, scale, look, part, ghosts)
    found = _pictures.get(key)
    if found is None:
        step = 3 * dot * scale
        found = pygame.Surface(((6 * dot + 2) * scale, MAX_ARROWS * step + 2 * scale))
        found.fill(KEY)
        height = found.get_height()
        for k in range(MAX_ARROWS):
            y = height - (k + 1) * step - 2 * scale
            name = arrow_name(k)
            if k >= arrows:
                if ghosts:
                    found.blit(picture(name, dot, scale, "ghost"), (0, y))
                if k == arrows and part:
                    found.blit(picture(name, dot, scale, "pale", part), (0, y))
                continue
            kind = "held" if look == "held" else ("lit" if look == "pop" and k == arrows - 1 else "plain")
            found.blit(picture(name, dot, scale, kind), (0, y))
        found.set_colorkey(KEY, pygame.RLEACCEL)
        if len(_pictures) > 160:
            _pictures.clear()
        _pictures[key] = found
    return found


# ---------------------------------------------------------------- the charge
class TwinCharge:
    """One charge: the call, the mash window, the pause (see the module
    docstring). ``start()`` it, feed it presses, ``update()`` and ``draw()``
    it until ``is_done()``; then read ``presses``, ``arrows`` and ``shot()``."""

    #: Where the stack stands when no place is given (1x, on the 240 layout):
    #: its middle and its foot
    PLACE = (120, 150)
    #: The device's screen: the stack's six dots, two clear, the Digimon's 16
    GAP_DOTS = 2
    #: Steps (30 a second) an arrow just won is lit white: 0.1 s
    POP_STEPS = 3
    #: The timer's bar under the button (training, 1x)
    TIMER_W = 18

    def __init__(self, ui_manager=None, hyper_at=DEFAULT_HYPER):
        self.ui_manager = ui_manager
        #: Training draws its own things by the stack (the button that
        #: plays, a timer, the empty slots); a battle (the default) shows the
        #: device's parts alone over its own background (owner, 2026-11-08:
        #: what a minigame adds to the screen is training's only)
        self.in_training = False
        #: A battle's charge with the prompt, the timer and the empty slots
        #: (training's), with Flashy Effects on only: the device's parts
        #: alone show nothing but a quarter second's call until a press, and
        #: the owner saw no charge at all in his first battle with a real
        #: Twin (2026-12-04). Flashy Effects off stays the device.
        self.prompt = False
        #: Pixels a device dot at 1x: the Digimon's own (16 dots are 48)
        self.dot = 3
        self.hyper_at = int(hyper_at)
        self.presses = 0
        self.start_ticks = None
        self.fx = PressFx(47, ripple_color=(255, 220, 72))
        self._popped = -99

    # ------------------------------------------------------------ the play
    #: The call's sound (owner, 2026-11-11: "we should play the alert sound
    #: on every round when the sprite appears ... the original device's alert
    #: sound"): the Twin's own, two rising beeps as the mark comes on, made
    #: from the owner's recording (utilities/TWIN/make_twin_sounds.py).
    CALL_SOUND = "twin_call"
    #: The press (owner, round 13: "add the ... button press sounds"): the
    #: device ticks fast (a loop) from the first press until about 0.6 s past
    #: the last, inside the window; then, as the window closes, a rising run
    #: before the wind-up. Only a charge that sounds (``start(sound=True)``)
    #: plays them: a battle's other side is silent.
    PRESS_SOUND = "twin_press"
    PRESS_HOLD_MS = 600
    CHARGED_SOUND = "twin_charged"
    #: A press in Panic: the laugh that ends the Sandbag Event (the Event
    #: view's "cheer"), again from its start each press
    PANIC_PRESS_SOUND = "twin_happy"

    def start(self, hyper_at=None, sound=True, panicked=False):
        """Begin a charge now: the call, then the window. *sound*: whether
        this charge sounds (one of a battle's two does). *panicked*: a
        battle's Digimon in Panic (battle.sim.twin_wire, "Panic"): Panic's
        mark in the call's place and no call sound, then the window, each
        press the laugh; ESCAPE_ARROWS escape it (``recovered``)."""
        if hyper_at is not None:
            self.hyper_at = int(hyper_at)
        self.presses = 0
        self._popped = -99
        self.start_ticks = pygame.time.get_ticks()
        self.panicked = bool(panicked)
        self._sounding = self._voiced = bool(sound)
        self._ticking_until = None
        self._charged = False
        if sound and not self.panicked:
            runtime_globals.game_sound.play(self.CALL_SOUND)

    @property
    def recovered(self):
        """Out of Panic (or never in it): ESCAPE_ARROWS escape it."""
        return not self.__dict__.get("panicked") or self.arrows >= ESCAPE_ARROWS

    def battle_shot(self):
        """The shot a battle sends: the charge's, and in Panic a Hyper when
        it escaped, a Single when not (twin_wire.TwinSide.turn reads a
        panicked side's Hyper as the escape)."""
        if self.__dict__.get("panicked"):
            return HYPER if self.recovered else SINGLE
        return self.shot()

    def stop_sound(self):
        """Cut the charge's sounds and sound no more (the play was left, or
        a battle committed the charge early)."""
        if self.__dict__.get("_sounding"):
            self._sounding = False
            runtime_globals.game_sound.stop(self.CALL_SOUND)
        self._stop_ticking()
        if self.__dict__.get("_voiced"):
            self._voiced = False
            runtime_globals.game_sound.stop(self.CHARGED_SOUND)
            if self.__dict__.get("panicked"):
                runtime_globals.game_sound.stop(self.PANIC_PRESS_SOUND)

    def _tick(self):
        """A press heard: the ticking starts, or runs on PRESS_HOLD_MS more;
        in Panic, the laugh from its start."""
        if not self.__dict__.get("_voiced"):
            return
        if self.__dict__.get("panicked"):
            runtime_globals.game_sound.stop(self.PANIC_PRESS_SOUND)
            runtime_globals.game_sound.play(self.PANIC_PRESS_SOUND)
            return
        if self.__dict__.get("_ticking_until") is None:
            runtime_globals.game_sound.play(self.PRESS_SOUND, loops=-1)
        self._ticking_until = pygame.time.get_ticks() + self.PRESS_HOLD_MS

    def _stop_ticking(self):
        if self.__dict__.get("_ticking_until") is not None:
            self._ticking_until = None
            runtime_globals.game_sound.stop(self.PRESS_SOUND)

    def elapsed(self):
        if self.start_ticks is None:
            return 0
        return pygame.time.get_ticks() - self.start_ticks

    def stage(self):
        """idle (not started), alert (the call), window (presses count),
        settle (the pause after it) or done."""
        if self.start_ticks is None:
            return "idle"
        t = self.elapsed()
        if t < ALERT_MS:
            return "alert"
        if t < ALERT_MS + WINDOW_MS:
            return "window"
        if t < ALERT_MS + WINDOW_MS + SETTLE_MS:
            return "settle"
        return "done"

    def is_open(self):
        """Whether presses count now."""
        return self.stage() == "window"

    def is_done(self):
        return self.stage() == "done"

    def window_left(self):
        """How much of the window is left, 1 to 0."""
        t = self.elapsed() - ALERT_MS
        return max(0.0, min(1.0, 1.0 - t / WINDOW_MS))

    def update(self):
        self.fx.advance()
        stage = self.stage()
        if self.__dict__.get("_sounding") and stage not in ("alert", "window"):
            self._sounding = False
            runtime_globals.game_sound.stop(self.CALL_SOUND)
        until = self.__dict__.get("_ticking_until")
        if until is not None and (stage != "window" or pygame.time.get_ticks() >= until):
            self._stop_ticking()
        if self.__dict__.get("_voiced") and stage in ("settle", "done") and not self.__dict__.get("_charged"):
            self._charged = True
            runtime_globals.game_sound.play(self.CHARGED_SOUND)

    def press(self, pos=None):
        """One press (the player's through ``handle_event``; a battle's other
        side calls this). False when the window is not open: a press during
        the call or after the window is not counted (INFERRED: unread on the
        device)."""
        if not self.is_open():
            return False
        before = self.arrows
        self.presses = min(MAX_PRESSES, self.presses + 1)
        fx = self.fx
        fx.pressed()
        if not flashy():
            return True
        d = self.dot
        if self.arrows > before:
            self._popped = fx.tick                          # an arrow won: lit once, sparks off its tip
            fx.burst(0, -self.arrows * 3 * d, 8, mix(dots(arrow_name(self.arrows - 1))[1][1], WHITE, 0.3))
        else:
            level = min(MAX_ARROWS, self.arrows)
            fx.burst(0, -level * 3 * d - 1, 3, WHITE, spread=1.0, up=1.8)
        if pos:
            fx.ripple(pos)
        return True

    #: What counts as a press: A, a click or a tap, and a drag's end. A
    #: pointer that moves more than a few pixels between press and release
    #: makes a drag, not a click (the input manager's 5-pixel threshold), and
    #: mashing a mouse or a screen moves it: those presses were lost (owner,
    #: 2026-11-11: "clicks sometimes dont get read, a buttom works fine")
    PRESSES = ("A", "LCLICK", "DRAG_END")

    def handle_event(self, event):
        """The player's press (PRESSES). True when the event was a press
        (counted or not)."""
        event_type, data = event
        if event_type not in self.PRESSES:
            return False
        if self.is_open():
            self.press(data.get("pos") if isinstance(data, dict) else None)
            self._tick()
        return True

    # ------------------------------------------------------------ the result
    @property
    def arrows(self):
        return arrows_for(self.presses)

    def shot(self, hyper_at=None):
        """The shot charged, SINGLE .. HYPER (for a Digimon whose Hyper takes
        *hyper_at*; its own by default)."""
        return shot_for(self.presses, self.hyper_at if hyper_at is None else hyper_at)

    # ------------------------------------------------------------ drawing
    def _origin(self, at, s):
        """The stack's middle and foot on the screen."""
        if at is not None:
            return int(at[0]), int(at[1])
        ui = self.ui_manager
        ox = getattr(ui, "ui_offset_x", 0) if ui is not None else 0
        oy = getattr(ui, "ui_offset_y", 0) if ui is not None else 0
        return ox + self.PLACE[0] * s, oy + self.PLACE[1] * s

    @staticmethod
    def panic_mark(rect, towards="left", dot=3):
        """Panic's mark for a Digimon drawn in *rect* (screen pixels) and
        where it goes: at its shoulder on the side *towards* the opponent,
        as the call's. Returns (picture, (x, y))."""
        s = max(1, int(runtime_globals.UI_SCALE))
        rect = pygame.Rect(rect)
        mark = picture("panic", dot, s)
        x = rect.left - mark.get_width() + s if towards == "left" else rect.right - s
        return mark, (x, rect.top - s)

    def beside(self, rect, towards="left"):
        """Where the stack stands for a Digimon drawn in *rect* (screen
        pixels): its middle and foot, GAP_DOTS from the Digimon on the side
        *towards* ("left" or "right": in a battle, the opponent's)."""
        s = max(1, int(runtime_globals.UI_SCALE))
        rect = pygame.Rect(rect)
        reach = (self.GAP_DOTS + 3) * self.dot * s
        return (rect.left - reach if towards == "left" else rect.right + reach), rect.bottom

    def draw(self, surface, at=None, helpers=True):
        """The charge now, the stack's middle and foot at *at* (screen
        pixels: ``beside``; the layout's middle when None). *helpers*:
        training's button and timer by this stack (one stack of a party's
        has them)."""
        stage = self.stage()
        if stage in ("idle", "done"):
            return
        s = max(1, int(runtime_globals.UI_SCALE))
        d = self.dot
        cx, foot = self._origin(at, s)
        fx = self.fx
        fx.advance()
        flair = flashy()
        if stage == "alert":
            # The call: the mark at the Digimon's shoulder, its edge level
            # with the stack's (the device: the top left of its screen); in
            # Panic, Panic's mark there instead, then the minigame as any
            mark = picture("panic" if self.__dict__.get("panicked") else "alert", d, s)
            surface.blit(mark, (cx + 3 * d * s - mark.get_width() + s, foot - 16 * d * s - s))
            return
        if stage == "settle" and not flair:
            return                                          # the device: the arrows go with the window
        arrows = self.arrows
        # Training's helpers: in training, or a prompted battle charge with the flair on
        aided = self.in_training or (self.prompt and flair)
        ghosts = flair and aided                    # with the flair on: the four slots
        if stage == "settle":
            look, part = "held", 0
        else:
            look = "pop" if flair and fx.tick - self._popped < self.POP_STEPS else "plain"
            # The arrow being won rises a row a press, pale (Flashy Effects)
            part = self.presses % ARROW_PRESSES if (flair and arrows < MAX_ARROWS) else 0
        if arrows or part or ghosts:
            stack = stack_picture(arrows, d, s, look, part, ghosts)
            surface.blit(stack, (cx - stack.get_width() // 2, foot + s - stack.get_height()))
        if stage == "window" and aided and helpers:
            self._draw_helpers(surface, cx, foot, s, flair)
        if flair and helpers:
            # The sparks off the first stack only: a party's others stay still
            fx.draw_sparks(surface, (cx, foot), s)
            fx.draw_ripples(surface, s)

    def _draw_helpers(self, surface, cx, foot, s, flair):
        """Training's own, at the stack's left: the button that plays and,
        under it, the window's time as a bar that runs down (Flashy Effects)."""
        d = self.dot
        pictures = prompt_pictures(prompt_text(), s)
        fx = self.fx
        button = pictures[1] if (flair and fx.get("press")) else (pictures[2] if fx.idle() else pictures[0])
        right = cx - (3 * d + 6) * s
        top = foot - (6 * d + 10) * s
        surface.blit(button, (right - button.get_width(), top))
        if flair:
            width = self.TIMER_W
            x, y = right - button.get_width() // 2 - (width // 2) * s, top + button.get_height() + 3 * s
            surface.fill(INK, (x - s, y - s, (width + 2) * s, 5 * s))
            surface.fill(SLOT, (x, y, width * s, 3 * s))
            left = self.window_left()
            lit = int(width * left)
            if lit > 0:
                surface.fill(TIMER if left > 0.25 else TIMER_LOW, (x, y, lit * s, 3 * s))
