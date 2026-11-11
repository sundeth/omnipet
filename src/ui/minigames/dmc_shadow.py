"""
The Digital Monster Color Ver.1's training, its choice (Classic Shuffle,
2026-11-11): the Digimon faces its own mirror image and throws one attack,
high or low; the image puts up a guard, high or low; the attack gets through
where the guard is not.

Seen (utilities/minigames/video/dmc_v1, 39:30-39:57, four plays): the Digimon
steps in beside a block of its attack sprite, walks to the right edge, and
the screen shows two halves of it facing each other at its edges (the
stand-off: 1.1 s the first time, 0.5 s after); then both take the attack pose
for 0.5 s with the guard (Database DMC misc/568: an orb with a red arrow) and
the attack between them. Three plays: guard and attack on the lower half, side
by side, then the Digimon angry. One play: the guard on the upper half, the
attack on the lower, standing right then left of it half a second each, then
the Digimon happy. Inferred (the recording has no sound and shows no button):
the stand-off waits for the player, who picks the half with the device's
two buttons (the owner: "it's basically head to head"; which button is which
half is not known); in the recording every attack went low.

Ours (``ShadowAim``): the choice. A small casing with two chevrons, up and
down, the lit one where the attack will go. UP and DOWN move it, A throws; in
the pointer modes a click or a tap above the screen's middle throws high,
below it low. (The device's B is our cancel, so the lanes are the arrows, as
Head to Head keeps them.) Left alone for AUTO_STOP_MS it throws where it
points and the guard is there (``timed_out``: a play nobody played is never
the max). The attack itself is training.classic_shuffle's.
"""
import pygame

from core import runtime_globals
from ui.fx_settings import flashy
from ui.minigames import dmc_kit as kit
from ui.minigames import dummy_charge as bar
from ui.minigames.tag_meter import GHOST, GOLD, GOLD_DARK, TOP

HIGH, LOW = 0, 1
AUTO_STOP_MS = 5000
DOT = 3
CHEVRON_W, CHEVRON_H = 8 * DOT, 3 * DOT
PAD = 7
SLOT_GAP = 7
CASE_W = CHEVRON_W + 2 * PAD
CASE_H = 2 * CHEVRON_H + SLOT_GAP + 2 * PAD
MARGIN = 4
PROMPT_GAP = 5
POP_STEPS, KICK_STEPS, PRESS_STEPS = 3, 2, 3
UP_ROWS = TOP
DOWN_ROWS = tuple(reversed(TOP))


class ShadowAim:

    def __init__(self):
        self.aim = HIGH
        self.done = False
        self.done_at = None
        self.started = None
        #: It threw by itself: nobody played
        self.timed_out = False
        self._last = pygame.time.get_ticks()
        self._tick = 0
        self._pop = self._kick = self._press = 0
        self._case = None
        self._pictures = {}

    # ------------------------------------------------------------ the play
    def start(self):
        self.started = self._last = pygame.time.get_ticks()
        self.done = False
        self.done_at = None

    def elapsed(self):
        return 0 if self.started is None else pygame.time.get_ticks() - self.started

    def throw(self, aim=None):
        """Throw (at *aim*, or where it points); False when it had already."""
        if self.done:
            return False
        if aim is not None:
            self.aim = aim
        self.done = True
        self.done_at = pygame.time.get_ticks()
        if flashy():
            self._pop, self._kick, self._press = POP_STEPS, KICK_STEPS, PRESS_STEPS
        return True

    def update(self):
        if self.started is None:
            self.start()
        if not self.done and self.elapsed() >= AUTO_STOP_MS:
            self.timed_out = self.throw()
        now = pygame.time.get_ticks()
        steps = (now - self._last) // bar.STEP_MS
        if steps > 0:
            self._last += steps * bar.STEP_MS
            for _ in range(min(steps, 6)):
                self._tick += 1
                self._pop = max(0, self._pop - 1)
                self._kick = max(0, self._kick - 1)
                self._press = max(0, self._press - 1)

    def handle_event(self, event):
        """UP / DOWN point, A throws; a click or a tap throws high above the
        screen's middle and low below it. True when it threw."""
        if self.done:
            return False
        kind, data = event[0], event[1] if len(event) > 1 else None
        if kind in ("UP", "DOWN"):
            aim = HIGH if kind == "UP" else LOW
            if aim != self.aim:
                self.aim = aim
                runtime_globals.game_sound.play("menu")
            return False
        if kind == "LCLICK":
            aim = None
            if data and "pos" in data:
                aim = HIGH if data["pos"][1] < runtime_globals.SCREEN_HEIGHT // 2 else LOW
            runtime_globals.game_sound.play("menu")
            return self.throw(aim)
        if kind == "A":
            runtime_globals.game_sound.play("menu")
            return self.throw()
        return False

    # ------------------------------------------------------------ drawing
    @staticmethod
    def _chevron(surface, rows, x, y, color, shade=None):
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch != "#":
                    continue
                under = shade is not None and j > 0 and rows[j - 1][i] == "#"
                surface.fill(shade if under else color, (x + i * DOT, y + j * DOT, DOT, DOT))

    def _casing(self):
        if self._case is None:
            case = kit.casing(CASE_W, CASE_H)
            self._chevron(case, UP_ROWS, PAD, PAD, GHOST)
            self._chevron(case, DOWN_ROWS, PAD, PAD + CHEVRON_H + SLOT_GAP, GHOST)
            # The line between the two halves of the device's screen
            case.fill(bar.RIM_DARK, (5, CASE_H // 2, CASE_W - 10, 1))
            self._case = case
        return self._case

    def picture(self):
        w = max(CASE_W, 34) + 2 * MARGIN
        h = MARGIN + CASE_H + PROMPT_GAP + kit.PROMPT_H + 1 + MARGIN
        canvas = pygame.Surface((w, h))
        canvas.fill(kit.KEY)
        ox = (w - CASE_W) // 2
        oy = MARGIN + (1 if self._kick else 0)
        canvas.blit(self._casing(), (ox, oy))
        rows = UP_ROWS if self.aim == HIGH else DOWN_ROWS
        y = oy + PAD + (0 if self.aim == HIGH else CHEVRON_H + SLOT_GAP)
        if self._pop:
            self._chevron(canvas, rows, ox + PAD, y, bar.WHITE)         # thrown: lit once
        else:
            self._chevron(canvas, rows, ox + PAD, y, GOLD, GOLD_DARK)
        if not self.done or self._press:
            blink = not self.done and (self._tick // 8) % 2 == 0 and flashy()
            kit.prompt(canvas, w // 2, oy + CASE_H + PROMPT_GAP, down=self._press > 0, lit=blink)
        return canvas

    def draw(self, surface):
        """The choice, in the middle of the screen."""
        self.update()
        scale = max(1, int(runtime_globals.UI_SCALE))
        key = (self.aim, self.done, self._pop > 0, bool(self._kick), self._press > 0,
               (self._tick // 8) % 2 if (not self.done and flashy()) else 0, runtime_globals.INPUT_MODE, scale)
        image = self._pictures.get(key)
        if image is None:
            image = self.picture()
            if scale > 1:
                image = pygame.transform.scale(image, (image.get_width() * scale, image.get_height() * scale))
            image.set_colorkey(kit.KEY, pygame.RLEACCEL)
            if len(self._pictures) > 32:
                self._pictures.clear()
            self._pictures[key] = image
        cx = runtime_globals.SCREEN_WIDTH // 2
        # The casing's middle on the screen's: a tap on a chevron is its lane
        top = runtime_globals.SCREEN_HEIGHT // 2 - (MARGIN + CASE_H // 2) * scale
        surface.blit(image, (cx - image.get_width() // 2, top))
