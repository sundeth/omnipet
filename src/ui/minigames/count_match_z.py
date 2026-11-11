"""Count Match Z -- the Pendulum Z's charge.

The ready phase shows a number of arrows; the charge phase adds one every few
shakes, and the player stops when the shown number is filled. Unlike the DMX's
Xai bar, every variant of this is the same game with different counts: what
changes is **how many arrows are asked for** and **how many slots there are to
overshoot into**.

The whole thing is measured. `utilities/DIGIROM/penz.txt` reads sixteen cells
off a real Pendulum Z -- seven stages, one to three levels each, with the
slots, the count asked for and the outcome of every possible shake count --
and the three rules below reproduce all sixteen exactly.

**The slots come from the stage and the level.** The stage sets a ceiling and
the top tier of any stage is always the easy three-slot game:

    slots = min(ceiling(stage), 4 - tier) + 2
    ceiling: stage 1-3 -> 1   stage 4-5 -> 2   stage 6-7 -> 3

which lands the drops where the device puts them -- stage 4 changes only at
level 6, stage 5 only at 8, and stages 6 and 7 at 5 and again at 10, while
stage 3 and below never change at all. That last one is why a Child looks
like it has "a single limit all over": its ceiling is 1, so there is nothing
to take away. The tier is `dmx_tier_index`, the same banding the attack table
and the Xai bar use.

**The count asked for is the attribute, read off the slots.** Free and
Vaccine ask for the whole meter, Data one less, and **Virus asks for one
whatever the meter is** -- read at three slots and again at four, and 1 both
times. That is what rules out the earlier reading, where each subtype was
thought to add one to the count as well as the slots: it does for three of
the four attributes and not for Virus. Free and Vaccine sharing an answer is
what makes them the pair that shares a type, which with three types and four
attributes one pair had to.

**The counter is the score.** There is no meter to band and no super hits to
count -- the player is asked for a number of arrows and either fills it or
does not, so `score_arrows(shakes, pet)` turns the counter straight into the
0-3 the protocols carry. It takes the pet because both the slots on offer and
the count asked for come from the Digimon. It used to be pushed through the
`super_hits` field Count Match **Color** ranks its colours into, which is a
different game's mechanic and is what let the result sit at 0 unnoticed.

**Scoring is the distance from the count asked for, with two departures.**
Exact is Excellent, one away Great, anything further Good -- so Bad is only
ever reached at the bottom of the meter:

* no shakes at all is Bad, always, even where that is one away;
* on a four- or five-slot game a single shake is Bad too, however close it
  lands. The same "barely shaking is a failure" the zero already says, and it
  is what separates a five-slot meter's `1 bad, 2 good` from a three-slot
  meter's `1 good`.
* where both neighbours exist, only one of them is Great: the one with more
  of the meter behind it, and the upper one where that ties. This is the only
  rule here resting on two readings rather than sixteen -- Free, Vaccine and
  Virus all ask for a count at one end of the meter, so **Data is the only
  attribute with a neighbour on each side**, and its two blocks are what show
  the asymmetry. They disagree about which side wins, which is what the "more
  room" reading resolves; a third Data block would confirm or break it.

**The screens** (UI rework 3.0, owner 2026-11-07: the device's motifs,
coloured, animated, every shake answered). The Pendulum Z's own READY! and
COUNT (dot art, so coloured by us: night violet, the LCD's cream paper, gold
arrows): a rail of the pet's slots over a word panel, the two inverted
between the phases as on the device -- READY's arrows dark on the paper over
READY! on the black, COUNT's lit on the black over COUNT on the paper. The
arrow is the device's own (8 x 5 dots). READY keeps time with its sound
(owner 2026-11-08: a step a beep, from the first): from the first beep the
panels slide in a short way, READY! drops in (landed by 0.32 s) and the
arrows asked for pop in; a light runs along them, each beep (the first
included) hops them, GO lights them white once and bursts. Each shake pops
the next arrow in (a flash, sparks), kicks the rail and hops a letter; a full
rail shimmers. Nothing alternates faster than 0.2 s a state (flash safety).
With Gameplay > Flashy Effects off (ui.fx_settings) the screens are still, as before
1.1: the panels in place, the arrows asked for or filled simply shown, no
pops, hops, runs or particles.
Drawn at 1x, scaled whole, full screen at any size, pictures made once a
size (ui.minigames.count_match.CountScreen).

**The words are the device's own letters** (owner 2026-11-10: "change texts
to fit the device fonts"). The Pendulum Z's screens are kept here dot for dot
(`PENZ_READY`, `PENZ_COUNT`, `PENZ_BAD`, `PENZ_GOOD`, `PENZ_GREAT`,
`PENZ_EXCELLENT`: Database PENZ misc/ready_3, count_3, bad, good, great,
excellent, 32 x 16 dots) and READY!, COUNT and the `penz` banner set's words
(ui/banners/penz.py) are cut out of them (`DEVICE_WORDS`, `device_glyph`): its
bold stems and its spacing, a dot `WORD_BLOCK` pixels, in our colours, tones,
outline and motion.
"""
import math
import random

import pygame
from ui.ui_manager import UIManager
from ui.components.minigame_banners import OUTLINE
from ui.minigames.count_match import (KEY, WHITE, CountScreen, Scenery, ShakeDetector, ease_back, mix, paint_ridge,
                                      upscale)
from ui.fx_settings import flashy
from core import runtime_globals

#: Slots at subtype 1. Each subtype adds one.
BASE_MAX_ARROWS = 3

#: How far below the full meter each attribute asks, once the slots are
#: known. Virus is not on this scale at all -- see `VIRUS_ARROWS`.
#:
#: All four are measured now. Free and Vaccine both ask for the whole meter,
#: which is what makes them the pair that shares a type; Data asks for one
#: less, read at three slots (asks 2) and at four (asks 3).
ARROWS_BELOW_MAX = {
    "Free": 0,      # measured at 3, 4 and 5 slots
    "": 0,          # a pet with no attribute is Free
    "Va": 0,        # measured at 3, 4 and 5 slots
    "Da": 1,        # measured at 3 and 4 slots
}

#: What a Virus pet is asked for, whatever the meter. Measured at three slots
#: and again at four, and 1 both times -- the one attribute whose count does
#: not grow with the game.
VIRUS_ARROWS = 1

#: The ceiling each stage band puts on the difficulty, as (top stage,
#: ceiling). Read at stages 1, 2 and 3 (three slots), 4 and 5 (four) and 6
#: and 7 (five).
STAGE_SLOTS = ((3, 1), (5, 2), (99, 3))


def charge_subtype(pet):
    """Which difficulty band this pet plays, 1 to 3.

    The stage sets a ceiling and the top tier of any stage is always the easy
    band, so the difficulty eases off from the top down rather than stepping
    at every tier:

        subtype = min(ceiling(stage), 4 - tier)

    Sixteen readings fit it, and the shape of the drops is what pins it: a
    stage 4 pet changes **only at level 6**, its maximum, where a plain
    "one off per tier" would have dropped it at level 3 as well. Stage 5
    likewise changes only at 8, while stages 6 and 7 -- the only ones whose
    ceiling leaves room for two drops -- change at 5 and again at 10.

    Stage 3 and below never change, because a ceiling of 1 leaves nothing to
    take away. That is the whole of "a Child has a single limit all over",
    and it is a consequence rather than a special case.

    The tier is `battle_utils.pet_tier_index`, the same banding the attack
    table and the Xai bar already use, so the picture and the damage cannot
    drift apart. **A pet whose module has no Level stat bands by effort
    instead** -- it would otherwise sit at level 1 forever and never leave
    the widest game, which is the same reason the Xai bar reads effort, and
    the same call decides it for both.
    """
    try:
        stage = int(getattr(pet, "stage", 0) or 0)
        int(getattr(pet, "level", 1) or 1)      # a level that is not a number reads as subtype 1
    except (TypeError, ValueError):
        return 1

    ceiling = STAGE_SLOTS[-1][1]
    for top, slots in STAGE_SLOTS:
        if stage <= top:
            ceiling = slots
            break

    from battle.sim.battle_utils import pet_tier_index

    try:
        tier = pet_tier_index(pet, "PENZ")
    except Exception:      # pylint: disable=broad-except
        tier = 1
    return max(1, min(ceiling, 4 - tier))


def arrow_slots(pet):
    """How many arrow slots this pet plays -- three, four or five."""
    return BASE_MAX_ARROWS + charge_subtype(pet) - 1


def arrows_asked(pet):
    """How many arrows the ready phase asks this pet to fill.

    Read off the slots on offer rather than off the subtype: Free and Vaccine
    ask for the whole meter, Data one less, and a Virus pet asks for one
    whatever the meter -- measured at three slots and at four, and 1 both
    times.
    """
    attribute = getattr(pet, "attribute", "") if pet else ""
    if attribute == "Vi":
        return VIRUS_ARROWS
    return max(1, arrow_slots(pet) - ARROWS_BELOW_MAX.get(attribute or "Free", 0))


def score_arrows(shakes, pet):
    """The 0-3 an arrow count is worth: BAD, GOOD, GREAT, EXCELLENT.

    **This game scores the counter directly.** There is no meter to band and
    no super hits to count -- the player is asked for a number of arrows and
    either fills it or does not, so the distance from that number is the
    whole result. It lives here rather than in `minigame_result` because it
    needs the pet: both the slots on offer and the count asked for come from
    the Digimon, and neither is a property of the charge.

    - Exact match = EXCELLENT (3)
    - One away = GREAT (2), but see the tie below
    - Anything further = GOOD (1)
    - Barely shaking = BAD (0)

    Bad is only ever reached at the bottom of the meter: no shakes at all,
    always, and a single shake on a four- or five-slot game however close it
    lands. That is what separates a five-slot meter's `1 bad, 2 good` from a
    three-slot meter's `1 good`.

    Every one of the seven scoring rows in `utilities/DIGIROM/penz.txt` falls
    out of this.
    """
    try:
        shakes = int(shakes or 0)
    except (TypeError, ValueError):
        shakes = 0
    slots = arrow_slots(pet)
    target = arrows_asked(pet)

    # Barely shaking is a failure, and on a wider meter one shake counts as
    # barely -- unless one is what was asked for.
    if shakes <= 0:
        return 0  # BAD
    if shakes == 1 and slots >= 4 and target != 1:
        return 0  # BAD

    diff = abs(shakes - target)
    if diff == 0:
        return 3  # EXCELLENT - exact match
    if diff == 1:
        # Where the target has a neighbour on each side, only one of them is
        # GREAT: the one with more of the meter behind it, and the upper one
        # where that ties. Read off the two Data rows, the only ones whose
        # target is not at an end of the meter.
        below, above = target - 1, slots - target
        if below and above:
            great = target - 1 if below > above else target + 1
            return 2 if shakes == great else 1
        return 2  # GREAT - off by 1
    return 1  # GOOD


# ====================================================================== the screens
#: The Pendulum Z coloured: the night behind, the device's black as a deep
#: violet panel, its LCD paper cream, the arrows gold; (highlight, base,
#: shadow, deep)
NIGHT = ((14, 10, 34), (38, 18, 62))
NIGHT_STRIPES = (46, 28, 76)
PANEL = ((92, 62, 150), (44, 24, 82), (28, 14, 56), (12, 6, 28))
PAPER = ((255, 252, 238), (240, 228, 194), (206, 186, 150), (150, 122, 92))
GOLD = ((255, 250, 196), (255, 210, 52), (234, 134, 22), (150, 62, 10))
ARROW_INK = (36, 12, 44)
#: The words: READY! cream on the panel, COUNT violet on the paper
READY_LETTERS = ((255, 255, 246), (255, 236, 176), (244, 186, 96))
COUNT_LETTERS = ((112, 78, 170), (60, 34, 108), (34, 18, 66))
#: The hint's Pendulum Z, in the night's violets
HINT_BODY = ((226, 214, 250), (172, 156, 214), (110, 94, 160))
#: The device's arrow (8 x 5 dots), drawn DOT pixels a dot
ARROW = ("....#...", "....##..", "#######.", "########", "########")
DOT = 4
ARROW_W, ARROW_H = len(ARROW[0]) * DOT + 2, len(ARROW) * DOT + 2
#: The rail and word panels (1x): heights, the gap between, the slots' pitch
RAIL_H, WORD_H, PANEL_GAP = 42, 48, 8
PITCH = ARROW_W + 10
#: Effect lengths (steps)
POP, KICK, HOP, FLASH, RATTLE = 6, 3, 4, 3, 6
IDLE_STEPS = 30
#: How far READY's panels slide in from (1x): short, so READY is on screen
#: from its first beep (owner 2026-11-08)
SLIDE = 48

# ---------------------------------------------------------------------- the device's screens
#: The Pendulum Z's own training screens, dot for dot (32 x 16; '#' a black
#: dot of its LCD): Database PENZ misc/ready_3, count_3, bad, good, great and
#: excellent (utilities/claude/ui_rework/references/PENZ/). READY! shows the
#: arrows asked for in black over the word in light on a black box; COUNT the
#: arrows shaken in light on the box over the word in black; the results are
#: light words on a black screen, EXCELLENT between its two rails.
PENZ_READY = (
    "................................",
    "................................",
    "......#.........#.........#.....",
    "......##........##........##....",
    "..#######...#######...#######...",
    "..########..########..########..",
    "..########..########..########..",
    "................................",
    "################################",
    "#....##....##...##...###.###.#.#",
    "#..##.#..###..##.#..#.##.###.#.#",
    "#..##.#....#..##.#..##.#..#..#.#",
    "#....##..###.....#..##.##...##.#",
    "#..##.#..###..##.#..#.####.#####",
    "#..##.#....#..##.#...#####.###.#",
    "################################",
)
PENZ_COUNT = (
    "################################",
    "################################",
    "######.#########.#########.#####",
    "######..########..########..####",
    "##.......###.......###.......###",
    "##........##........##........##",
    "##........##........##........##",
    "################################",
    "................................",
    "..###...###..##..#.##...#.#####.",
    ".##..#.##..#.##..#.###..#...#...",
    ".##....##..#.##..#.####.#...#...",
    ".##....##..#.##..#.##.###...#...",
    ".##..#.##..#.##..#.##..##...#...",
    "..###...###...###..##...#...#...",
    "................................",
)
PENZ_BAD = (
    "################################",
    "################################",
    "################################",
    "################################",
    "#####....######..#####....######",
    "#####..##.####..#.####..##.#####",
    "#####..##.###..###.###..##.#####",
    "#####....####......###..##.#####",
    "#####..##.###..###.###..##.#####",
    "#####..##.###..###.###..##.#####",
    "#####..##.###..###.###..##.#####",
    "#####....####..###.###....######",
    "################################",
    "################################",
    "################################",
    "################################",
)
PENZ_GOOD = (
    "################################",
    "################################",
    "################################",
    "################################",
    "###...####...####...###....###.#",
    "##..##.##..##.##..##.##..##.##.#",
    "##..#####..##.##..##.##..##.##.#",
    "##..#####..##.##..##.##..##.##.#",
    "##..#..##..##.##..##.##..##.##.#",
    "##..##.##..##.##..##.##..##.##.#",
    "##..##.##..##.##..##.##..##.####",
    "###...####...####...###....###.#",
    "################################",
    "################################",
    "################################",
    "################################",
)
PENZ_GREAT = (
    "################################",
    "################################",
    "################################",
    "################################",
    "##...##....##....###.###.....#.#",
    "#..##.#..##.#..####...####..##.#",
    "#..####..##.#..###..##.###..##.#",
    "#..####....##....#..##.###..##.#",
    "#..#..#..##.#..###.....###..##.#",
    "#..##.#..##.#..###..##.###..##.#",
    "#..##.#..##.#..###..##.###..####",
    "##...##..##.#....#..##.###..##.#",
    "################################",
    "################################",
    "################################",
    "################################",
)
PENZ_EXCELLENT = (
    "###.....################.....###",
    ".######..##############..######.",
    "......##................##......",
    "################################",
    "################################",
    "..#.#.##.##..#.##.##..#.##.#...#",
    ".##.#.#.#.#.##.##.##.##..#.##.##",
    "..#.#.#.###..#.##.##..#..#.##.##",
    ".###.##.###.##.##.##.##.#..##.##",
    ".##.#.#.#.#.##.##.##.##.#..##.##",
    "..#.#.##.##..#..#..#..#.##.##.##",
    "################################",
    "################################",
    "......##................##......",
    ".######..##############..######.",
    "###.....################.....###",
)
#: A device dot of READY! and COUNT (1x): their six rows 36 pixels tall, their
#: thirty columns 180 across; the word's top in its panel
WORD_BLOCK = 6
WORD_ROWS = 6
WORD_TOP = (WORD_H - WORD_ROWS * WORD_BLOCK) // 2 - 1


def device_letters(rows, light=False):
    """A device word's letters, split at its blank columns: [(first column,
    the letter's rows)], '#' a dot of the letter. *light*: the word is the
    light dots on the device's black box (READY!, the results), not the
    black ones (COUNT)."""
    if light:
        rows = tuple("".join("." if c == "#" else "#" for c in row) for row in rows)
    n = len(rows[0])
    ink = [any(row[c] == "#" for row in rows) for c in range(n)]
    out, c = [], 0
    while c < n:
        if not ink[c]:
            c += 1
            continue
        start = c
        while c < n and ink[c]:
            c += 1
        out.append((start, tuple(row[start:c] for row in rows)))
    return out


#: The device's words, each letter with its column on the device's screen
DEVICE_WORDS = {
    "READY!": device_letters(PENZ_READY[9:15], light=True),
    "COUNT": device_letters(PENZ_COUNT[9:15]),
    "BAD": device_letters(PENZ_BAD[4:12], light=True),
    "GOOD!": device_letters(PENZ_GOOD[4:12], light=True),
    "GREAT!": device_letters(PENZ_GREAT[4:12], light=True),
    "EXCELLENT": device_letters(PENZ_EXCELLENT[5:11], light=True),
}


def device_glyph(glyph, colors, outline, block):
    """One of the device's letters at 1x, in the banners' style
    (minigame_banners.glyph_surface, for a letter of any height): a dot
    *block* pixels, *colors* by its rows (top, middle, bottom), an *outline*
    and a drop shadow; keyed on KEY. Blit at (x - OUTLINE, y - OUTLINE) for
    its first dot at (x, y)."""
    rows = len(glyph)
    out = pygame.Surface((len(glyph[0]) * block + 2 * OUTLINE, rows * block + 2 * OUTLINE + 2))
    out.fill(KEY)
    cells = [(i, j) for j, row in enumerate(glyph) for i, c in enumerate(row) if c == "#"]
    for i, j in cells:
        out.fill(outline, (i * block, j * block + 2, block + 2 * OUTLINE, block + 2 * OUTLINE))
    for i, j in cells:
        out.fill(outline, (i * block, j * block, block + 2 * OUTLINE, block + 2 * OUTLINE))
    top, mid, bottom = colors
    edge = max(1, round(rows * 2 / 7))
    for i, j in cells:
        color = top if j < edge else (mid if j < rows - edge else bottom)
        out.fill(color, (OUTLINE + i * block, OUTLINE + j * block, block, block))
    return out


def device_word(text):
    """*text*'s letters on the device: ([(x in dots from the word's left, the
    letter's rows)], the word's width and height in dots)."""
    glyphs = DEVICE_WORDS[text]
    first = glyphs[0][0]
    width = glyphs[-1][0] + len(glyphs[-1][1][0]) - first
    return [(col - first, glyph) for col, glyph in glyphs], width, len(glyphs[0][1])


class CountMatchZ:
    """
    Count Match Z minigame - arrow-based counting with attribute-based scoring.
    """

    #: This minigame draws the alert phase itself, showing the arrows the
    #: player has to match, instead of leaving it to the animated sprite.
    HAS_READY_PHASE = True

    def __init__(self, ui_manager: UIManager, pet=None, animated_sprite=None) -> None:
        self.ui_manager = ui_manager
        if self.ui_manager is None:
            raise ValueError("UIManager cannot be None")

        self.pet = pet
        self.phase = "ready"  # ready, count
        self.press_counter = 0
        #: 1-3. Each step adds one slot and one to the count asked for.
        self.subtype = charge_subtype(pet)
        self.max_count = BASE_MAX_ARROWS + self.subtype - 1

        # The animated sprite the callers share (the screens are drawn here
        # now; it is only stopped as a phase starts, as before)
        self.animated_sprite = animated_sprite

        # Shake detection for mouse/touch fallback
        self.shake_detector = ShakeDetector()

        #: Whether the screens draw their own scenery behind (the night):
        #: the training sets it; a battle's charge draws only the panels, the
        #: arrows and the hint over the battle's own background (owner,
        #: 2026-11-08: the backgrounds are training only)
        self.scenery = False
        # The screens' clock, pictures and effects
        self.view = CountScreen(seed=26, owner="z")
        self._reset_effects()
        # Where the arrows' row stands (screen pixels), as before
        self._arrow_y = int(self._rail_top(self.view.size()[1]) * self.view.scale())

        self.set_phase("ready")

    def get_target_arrow_count(self):
        """How many arrows the player has to fill."""
        return arrows_asked(self.pet)

    def _calculate_arrow_positions(self, count):
        """The first *count* slots' top-left corners on the screen, left to
        right across however many slots this pet plays (three, four or
        five, which is what charge_subtype decides)."""
        if count <= 0:
            return []
        s = self.view.scale()
        w, h = self.view.size()
        return [(x * s, y * s) for x, y in self._slots(w, h)[:count]]

    def set_phase(self, phase):
        """Set the current phase (ready or count). Entering READY again
        while on it (the battle's alert asks every frame) changes nothing."""
        if phase == "ready" and self.phase == "ready" and self.view.started is not None:
            return
        self.phase = phase
        if phase in ("ready", "count") and self.animated_sprite:
            self.animated_sprite.stop()
        if phase == "count":
            # Reset counter when starting count phase
            self.press_counter = 0
        if phase in ("ready", "count"):
            self.view.restart()
            self._reset_effects()

    def handle_event(self, event):
        """Handle input events for the minigame."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False

        event_type, event_data = event

        if self.phase == "count" and event_type in ("Y", "SHAKE"):
            # Only count up to max_count
            if self.press_counter < self.max_count:
                self.press_counter += 1
                runtime_globals.game_sound.play("menu")
                self._filled(self.press_counter - 1)
            else:
                self._over()
            self.view.tap(event_data, GOLD[1])
            return True
        return False

    def update(self):
        """Update the minigame state each frame."""
        self.view.advance(self._step)
        self.shake_detector.update()
        if self.phase != "count":
            return

        # Detect shake from mouse/touch motion
        last_pos = getattr(self, '_last_mouse_pos', None)
        mouse_pos = pygame.mouse.get_pos()
        if mouse_pos == last_pos:
            return

        if self.shake_detector.add_mouse_position(mouse_pos):
            self.handle_event(("SHAKE", None))
        self._last_mouse_pos = mouse_pos

    def get_press_counter(self):
        """Get the current press counter."""
        return self.press_counter

    def calculate_result(self):
        """The 0-3 this pet's arrow count is worth -- see `score_arrows`."""
        return score_arrows(self.press_counter, self.pet)

    # ------------------------------------------------------------ effects
    def _reset_effects(self):
        self._pops = {}
        self._hops = {}
        self._kick = self._shiver = self._flash = self._rattle = 0
        self._idle = 0
        self._beats_seen = 0
        self._go_burst = False
        self.view.sparks = []

    def _step(self):
        self._pops = {i: n - 1 for i, n in self._pops.items() if n > 1}
        self._hops = {i: n - 1 for i, n in self._hops.items() if n > 1}
        self._kick = max(0, self._kick - 1)
        self._shiver = max(0, self._shiver - 1)
        self._flash = max(0, self._flash - 1)
        self._rattle = max(0, self._rattle - 1)
        self._idle += 1

    def _filled(self, i):
        """A new arrow: it pops in with a flash and sparks, the rail kicks
        and a letter hops; the last one flashes the rail. None with the
        flashy effects off (the arrow is simply lit)."""
        self.view.advance(self._step)
        self._idle = 0
        if not flashy():
            return
        w, h = self.view.size()
        self._pops[i] = POP
        self._kick = KICK
        self._rattle = RATTLE
        self._idle = 0
        self._hops[i % len("COUNT")] = HOP
        slots = self._slots(w, h)
        if i < len(slots):
            x, y = slots[i]
            self.view.burst(x + ARROW_W // 2, y + 4, 10, (WHITE, GOLD[0], GOLD[1], GOLD[2]), spread=2.2, rise=2.6)
        if i + 1 >= self.max_count:
            self._flash = FLASH

    def _over(self):
        """A shake past a full rail: it shivers (not with the flashy effects
        off)."""
        self.view.advance(self._step)
        self._idle = 0
        if not flashy():
            return
        w, h = self.view.size()
        self._shiver = KICK + 1
        self._rattle = RATTLE
        self._idle = 0
        x = w // 2 + self.view.rng.randint(-w // 3, w // 3)
        self.view.burst(x, self._rail_top(h) + 2, 3, (WHITE, GOLD[0]), spread=1.4, rise=1.6)

    # ------------------------------------------------------------ layout
    @staticmethod
    def _rail_top(h):
        return h // 2 - (RAIL_H + PANEL_GAP + WORD_H) // 2 - 14

    def _slots(self, w, h):
        """Each slot's arrow, its top-left at 1x, centred on the rail."""
        n = max(1, self.max_count)
        x0 = w // 2 - (n * PITCH - 10) // 2
        y = self._rail_top(h) + (RAIL_H - ARROW_H) // 2
        return [(x0 + i * PITCH, y) for i in range(n)]

    # ------------------------------------------------------------ pictures
    def _arrow(self, kind):
        """An arrow at 1x, keyed: 'lit' gold, 'bright' (the light running
        along), 'flash' white, 'slot' an empty slot on the panel, 'mark' an
        empty slot on the paper."""
        view = self.view

        def paint():
            out = pygame.Surface((ARROW_W, ARROW_H))
            out.fill(KEY)
            cells = {(i, j) for j, row in enumerate(ARROW) for i, c in enumerate(row) if c == "#"}
            rim = fill = None
            if kind in ("slot", "mark"):
                rim = (96, 70, 150) if kind == "slot" else PAPER[2]
                fill = (26, 14, 50) if kind == "slot" else mix(PAPER[1], PAPER[2], 0.35)
            for (i, j) in cells:
                x, y = 1 + i * DOT, 1 + j * DOT
                edge = WHITE if kind == "flash" else (rim if rim else ARROW_INK)
                out.fill(edge, (x - 1, y - 1, DOT + 2, DOT + 2))
            if kind == "flash":
                return view.keyed(out)
            hi, base, lo, deep = GOLD
            if kind == "bright":
                hi, base, lo = mix(hi, WHITE, 0.6), mix(base, WHITE, 0.55), mix(lo, WHITE, 0.4)
            for (i, j) in cells:
                x, y = 1 + i * DOT, 1 + j * DOT
                if fill:
                    out.fill(fill, (x, y, DOT, DOT))
                    continue
                tone = hi if j <= 1 else (base if j <= 3 else lo)
                out.fill(tone, (x, y, DOT, DOT))
                if (i, j - 1) not in cells:
                    out.fill(mix(tone, WHITE, 0.5), (x, y, DOT, 1))
                if (i + 1, j) not in cells and j >= 2:
                    out.fill(lo if j <= 3 else deep, (x + DOT - 1, y, 1, DOT))
                if j == len(ARROW) - 1:
                    out.fill(deep, (x, y + DOT - 1, DOT, 1))
            if not fill:
                out.fill(WHITE, (2, 1 + 2 * DOT + 1, 3, 1))
            return view.keyed(out)
        return view.cached(("arrow", kind), paint)

    def _panel(self, kind, height):
        """A full-width panel at 1x: 'dark' (the device's black) or 'paper'
        (its LCD; plain since 2026-11-11, its faint dot grid gone: owner,
        "no checkered patterns anywhere")."""
        view = self.view

        def paint():
            w, _h = view.size()
            out = pygame.Surface((w + 1, height))
            hi, base, lo, deep = PANEL if kind == "dark" else PAPER
            half = max(1, height // 2)
            for y in range(height):
                if y < half:
                    tone = mix(base, hi, 0.3 * (1 - y / half))
                else:
                    tone = mix(base, lo, 0.4 * (y - half) / half)
                out.fill(tone, (0, y, w + 1, 1))
            # Rims: a dark line, a lit line inside on top, a deep one under
            out.fill(ARROW_INK, (0, 0, w + 1, 1))
            out.fill(hi, (0, 1, w + 1, 1))
            out.fill(deep, (0, height - 2, w + 1, 1))
            out.fill(ARROW_INK, (0, height - 1, w + 1, 1))
            return upscale(out, view.scale())
        return view.cached(("panel", kind, height), paint)

    def _word(self, text, colors):
        """READY! or COUNT in the device's own letters at the screen's
        scale: ([(picture, x)], width), x the letter's first dot from the
        word's left at 1x (blit at x - OUTLINE)."""
        view = self.view

        def paint():
            letters, width, _rows = device_word(text)
            return ([(view.keyed(device_glyph(glyph, colors, ARROW_INK, WORD_BLOCK)), col * WORD_BLOCK)
                     for col, glyph in letters], width * WORD_BLOCK)
        return view.cached(("word", text, colors), paint)

    def _draw_word(self, surface, text, colors, cx, y, offsets=None, lit=None):
        """The device's word centred on *cx* (1x) with its top at *y*;
        *offsets(i)* a letter's (dx, dy) (1x), or None to hide it; *lit*:
        the letters (a set of indices) drawn lighter."""
        s = self.view.scale()
        letters, width = self._word(text, colors)
        lit_letters = self._word(text, tuple(mix(c, WHITE, 0.7) for c in colors))[0] if lit else None
        x0 = cx - width // 2
        for i, (pic, x) in enumerate(letters):
            dx, dy = (0, 0) if offsets is None else (offsets(i) or (None, None))
            if dx is None:
                continue
            if lit and i in lit:
                pic = lit_letters[i][0]
            surface.blit(pic, ((x0 + x - OUTLINE + dx) * s, (y - OUTLINE + dy) * s))

    # ------------------------------------------------------------ drawing
    def draw(self, surface):
        """The phase's screen: READY! or COUNT."""
        if self.phase == "ready":
            self.draw_ready(surface)
        elif self.phase == "count":
            self.draw_count(surface)

    def _draw_panels(self, surface, rail_kind, word_kind, slide=1.0, rail_dx=0, rail_dy=0):
        """The backdrop, then the rail (sliding in from the left) and the
        word panel (from the right). Returns the rail's top and the two
        panels' x offsets (1x)."""
        view = self.view
        s = view.scale()
        w, h = view.size()
        if self.scenery:
            surface.blit(view.backdrop("penz", NIGHT, NIGHT_STRIPES), (0, 0))
        top = self._rail_top(h)
        off = int((1 - slide) * SLIDE)
        surface.blit(self._panel(rail_kind, RAIL_H), ((rail_dx - off) * s, (top + rail_dy) * s))
        surface.blit(self._panel(word_kind, WORD_H), (off * s, (top + RAIL_H + PANEL_GAP) * s))
        return top, -off, off

    def draw_ready(self, surface):
        """READY!: the arrows asked for on the paper over READY! on the
        black; they pop in, a light runs along them, each beep hops them,
        GO flashes them."""
        view = self.view
        view.advance(self._step)
        t = view.elapsed()
        s = view.scale()
        w, h = view.size()
        beats = view.beats()
        # Still (flashy effects off): the panels in place, the arrows asked
        # for lit, the word standing
        still = not flashy()
        slide = 1.0 if still or t >= 0.25 else min(1.0, ease_back(t / 0.25))
        top, rail_x, word_x = self._draw_panels(surface, "paper", "dark", slide)
        passed = sum(1 for b in beats if t >= b)
        go = bool(beats) and t >= beats[-1]
        target = self.get_target_arrow_count()
        slots = self._slots(w, h)
        if passed > self._beats_seen:
            # Each beep, the first included, hops the arrows asked for
            self._beats_seen = passed
            if not still:
                self._rattle = RATTLE
                for i in range(min(target, len(slots))):
                    self._hops[i] = HOP
            if go and not self._go_burst:
                self._go_burst = True
                if not still:
                    self._flash = FLASH
        run = (view.tick // 3) % (target + 4)
        since_go = t - beats[-1] if go else -1.0
        for i, (x, y) in enumerate(slots):
            start = 0.05 * i                     # popping in from the first beep
            if i >= target or (t < start and not still):
                surface.blit(self._arrow("mark"), ((x + rail_x) * s, y * s))
                continue
            if still:
                surface.blit(self._arrow("lit"), (x * s, y * s))
                continue
            age = t - start
            dy = int(-8 * (1 - ease_back(age / 0.2)))
            if i in self._hops:
                dy -= 3 if self._hops[i] > HOP // 2 else 1
            # GO: white once (0.1 s), then bright and lit in turn, 0.2 s
            # each (flash safety)
            if age < 0.07 or 0 <= since_go < 0.1:
                kind = "flash"
            elif go:
                kind = "bright" if (view.tick // 6) % 2 == 0 else "lit"
            elif run == i:
                kind = "bright"
            else:
                kind = "lit"
            surface.blit(self._arrow(kind), ((x + rail_x) * s, (y + dy) * s))
        if self._flash and not still:
            surface.fill(WHITE, (0, top * s, runtime_globals.SCREEN_WIDTH, 2 * s))
            surface.fill(WHITE, (0, (top + RAIL_H + PANEL_GAP + WORD_H - 2) * s, runtime_globals.SCREEN_WIDTH, 2 * s))
        jolt = any(0 <= t - b < 0.08 for b in beats[1:])
        letter_y = top + RAIL_H + PANEL_GAP + WORD_TOP

        def offsets(i):
            start = 0.03 * i                     # from the first beep, landed by 0.32 s
            if t < start:
                return None
            dy = int(-26 * (1 - ease_back((t - start) / 0.17)))
            return (word_x, dy - (2 if jolt else 0))
        self._draw_word(surface, "READY!", READY_LETTERS, w // 2, letter_y,
                        offsets=None if still else offsets,
                        lit=set(range(6)) if go and not still and (view.tick // 6) % 2 == 0 else None)
        view.draw_hint(surface, w // 2, h - 66, GOLD[1], self._rattle, False, word_color=GOLD[0], body=HINT_BODY)
        view.draw_sparks(surface)
        if go:
            # GO's stars, every minigame's the same (minigame_banners.go_burst)
            from ui.components.minigame_banners import go_burst
            go_burst(surface, t - beats[-1], GOLD[0], s, w // 2, letter_y + WORD_ROWS * WORD_BLOCK // 2)

    def draw_count(self, surface):
        """COUNT: the slots on the black over COUNT on the paper; each shake
        lights the next arrow."""
        view = self.view
        view.advance(self._step)
        t = view.elapsed()
        s = view.scale()
        w, h = view.size()
        # Still (flashy effects off): the rail in place, the filled arrows lit
        still = not flashy()
        rail_dy = 1 if self._kick > 1 and not still else 0
        rail_dx = (1 if view.tick % 2 else -1) if self._shiver and not still else 0
        top, _rail_x, _word_x = self._draw_panels(surface, "dark", "paper", 1.0, rail_dx, rail_dy)
        slots = self._slots(w, h)
        filled = min(self.press_counter, len(slots))
        full = filled >= len(slots)
        # The light runs along the lit arrows now and then (all the time, and
        # faster, once the rail is full)
        cycle = (view.tick // 2) % (filled + 3) if full else (view.tick // 3) % (filled + 30)
        for i, (x, y) in enumerate(slots):
            x += rail_dx
            y += rail_dy
            if i >= filled:
                surface.blit(self._arrow("slot"), (x * s, y * s))
                continue
            pop = 0 if still else self._pops.get(i, 0)
            dy = -3 if pop > POP - 2 else (-1 if pop > 2 else 0)
            if still:
                kind = "lit"
            elif pop > POP - 2:
                kind = "flash"
            elif cycle == i or self._flash:          # the rail full: all bright once (0.1 s)
                kind = "bright"
            else:
                kind = "lit"
            surface.blit(self._arrow(kind), (x * s, (y + dy) * s))
        if self._flash and not still:
            surface.fill(WHITE, (0, (top + rail_dy) * s, runtime_globals.SCREEN_WIDTH, 2 * s))
        letter_y = top + RAIL_H + PANEL_GAP + WORD_TOP
        hops = self._hops

        def offsets(i):
            start = 0.03 * i
            if t < start:
                return None
            dy = int(-18 * (1 - ease_back((t - start) / 0.18)))
            if i in hops:
                dy -= 4 if hops[i] > HOP // 2 else 2
            return (0, dy)
        self._draw_word(surface, "COUNT", COUNT_LETTERS, w // 2, letter_y,
                        offsets=None if still else offsets)
        screen = GOLD[1] if filled else (60, 40, 96)
        view.draw_hint(surface, w // 2, h - 66, screen, self._rattle, self._idle > IDLE_STEPS,
                       word_color=GOLD[0], body=HINT_BODY)
        view.draw_sparks(surface)
        view.draw_rings(surface)


# ====================================================================== the attacks' scenery
#: The dusk over Count Match Z's attacks: the night violet of its screens at
#: the top, the glow at the horizon
DUSK = ((30, 18, 66), (118, 66, 140), (246, 176, 140))


def _dusk(y, horizon):
    top, mid, low = DUSK
    k = y / max(1, horizon)
    return mix(top, mid, k / 0.6) if k < 0.6 else mix(mid, low, (k - 0.6) / 0.4)


def paint_z_scene(out, w, h):
    """Count Match Z's scenery under the training's attacks, in the
    Pendulum Z's spirit (its skies and the crest in them): the night violet
    of its screens turning to a dusk glow at the horizon, faint stars, a
    great eight-spoked crest faint in the sky, banks of cloud low down, and
    violet hills with the arrows' gold along their crests. 1x, painted once."""
    rng = random.Random(26)
    horizon = h - 56
    for y in range(h):
        out.fill(_dusk(min(y, horizon - 1), horizon), (0, y, w, 1))
    for _ in range(w // 5):                                     # stars
        x, y = rng.randrange(w), rng.randrange(0, int(horizon * 0.5))
        out.fill(mix(PAPER[0], _dusk(y, horizon), 0.25 + y / horizon), (x, y, 1, 1))
    for _ in range(4):
        x, y = rng.randrange(8, w - 8), rng.randrange(6, int(horizon * 0.35))
        star = mix(PAPER[0], _dusk(y, horizon), 0.2)
        out.fill(star, (x - 1, y, 3, 1))
        out.fill(star, (x, y - 1, 1, 3))
    # The crest: a wheel of eight curved spokes, just lighter than the sky
    cx, cy, r = int(w * 0.30), int(h * 0.30), 40
    tone = mix(_dusk(cy, horizon), PAPER[0], 0.13)
    pygame.draw.circle(out, tone, (cx, cy), r, 2)
    pygame.draw.circle(out, tone, (cx, cy), r - 9, 1)
    pygame.draw.circle(out, tone, (cx, cy), 8, 2)
    for k in range(8):
        a = k * math.pi / 4
        points = [(cx + math.cos(a + 0.35 * f) * (10 + f * (r - 12)), cy + math.sin(a + 0.35 * f) * (10 + f * (r - 12)))
                  for f in (0, 0.25, 0.5, 0.75, 1)]
        pygame.draw.lines(out, tone, False, points, 2)
    # Banks of cloud low over the horizon
    for _ in range(w // 18):
        x, y = rng.randrange(-20, w), rng.randrange(horizon - 40, horizon - 6)
        bw, bh = rng.randint(30, 70), rng.randint(5, 9)
        base = mix(_dusk(y, horizon), DUSK[2], 0.35)
        pygame.draw.ellipse(out, mix(base, DUSK[1], 0.3), (x, y + 2, bw, bh))
        pygame.draw.ellipse(out, base, (x, y, bw, bh))
        pygame.draw.ellipse(out, mix(base, WHITE, 0.3), (x + bw // 6, y, bw * 2 // 3, 2))
    # Far hills in the haze, near ones with the arrows' gold on their crests
    paint_ridge(out, rng, w, h, horizon + 10, horizon - 10, (26, 46),
                ((150, 96, 150), (132, 82, 140), (112, 66, 128), (70, 40, 100)))
    paint_ridge(out, rng, w, h, horizon + 30, horizon + 12, (34, 64),
                (mix(GOLD[1], (60, 34, 90), 0.35), mix(GOLD[2], (60, 34, 90), 0.55), (88, 50, 104), (24, 12, 44)),
                fill=(60, 34, 90))


def streak_picture(width, height, y):
    """A long flat cloud of the dusk at 1x, keyed on KEY, for the sky's row
    *y*: its shade under, its body, a light along its top."""
    base = mix(_dusk(y, 184), DUSK[2], 0.4)
    out = pygame.Surface((width, height + 3))
    out.fill(KEY)
    pygame.draw.ellipse(out, mix(base, DUSK[1], 0.35), (0, 2, width, height))
    pygame.draw.ellipse(out, base, (0, 0, width, height))
    pygame.draw.ellipse(out, mix(base, WHITE, 0.3), (width // 6, 0, width * 2 // 3, 2))
    pygame.draw.ellipse(out, base, (width // 5, height // 2, width * 3 // 5, height // 2))
    return out


def z_scenery():
    """Count Match Z's attack scenery (Training.make_backdrop): long flat
    clouds drifting across the dusk."""
    return Scenery("z_scene", paint_z_scene, (
        (lambda: streak_picture(58, 7, 96), 96, 0.2, -3.0),
        (lambda: streak_picture(40, 6, 120), 120, 0.7, -1.8),
        (lambda: streak_picture(30, 5, 70), 70, 0.45, -2.4),
    ))
