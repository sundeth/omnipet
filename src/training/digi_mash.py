#=====================================================================
# DigiMash (デジレンダ, the Digivice iC 20X)
#=====================================================================
"""Digi Mash, the iC 20X's button-mashing minigame.

Sources: the 20X booklet (p. 24: "hit repeatedly before the time limit to
make the Digimon evolve"; ▶00◀ with Puwamon, ▶20◀ with Falcomon), the
playbook's ladder (0/10/20/30/50 P), the owner's account of the line
(2026-11-06: "0-15 puwamon > 16-20 falcomon > 21-25 peckmon > 26-30
chirinmon > 31 metalgarurumon"; the 2026-10-07 account's Pinamon is not in
it, and its LoaderLeomon was Chirinmon misread) and the owner's videos of
a 20X (``utilities/IC/10.mp4`` and ``11.mp4``, nine runs, the counter read
on every frame). The sprites are in
``utilities/IC/make_digi_whack_mash_sprites.py``.

* The 20X's READY and START open it (IC20Minigame); then A, as fast as it
  goes, for MASH_MS (4.3-4.5 s from START in the videos, at up to eight
  presses a second). Each press counts on the two-digit counter at the top
  and beeps.
* The Digimon at the bottom is the form the count has reached, and steps
  two columns right and back about every 0.3 s (SWAY_MS): Puwamon, then
  Falcomon from the 16th press, Peckmon from the 21st and Chirinmon from
  the 26th (the videos: the playbook's 15, 20 and 25 passed), and
  MetalGarurumon from the 31st (not filmed). Chirinmon and MetalGarurumon
  are the 20X's own sprites.
* When time is up the form holds a moment, then the result: Puwamon BAD,
  Falcomon GOOD, Peckmon and Chirinmon GREAT, MetalGarurumon (31 presses)
  EXCELLENT, paying 0, 10, 20, 30 or 50 P. The top tier is the success that raises
  Reliability (**inferred**, as the 10X's games count clearing them); any
  evolution ends on the success jingle, Puwamon on the fail sound.

The play screen (UI rework, 2026-11-08): an evolution stage -- pale rays
behind the Digimon on its platform, the counter in a dark panel between two
arrows (ours, from the booklet's "▶00◀": the device's screen shows the two
digits alone, so with Flashy Effects off there are none). Every press pops
the count, pumps the arrows in and makes the Digimon flinch; the Digimon glides between its two steps; a new form
bursts in from small with a ring of light and sparks (no flash: the form is
too big to flash, minigame-rework.md); time runs out along the top, the
count fills a gauge under the LCD with the four forms' marks. At the end
the top form hops for joy, Puwamon droops.
"""
import pygame

from core import runtime_globals
from training.ic_minigame import (AMBER, DOT, INK, LCD, LCD_X, LCD_Y, ORANGE, RED, WHITE, YELLOW, IC20Minigame,
                                  ease_back, ease_out, hop)

MASH_MS = 4400
#: The form after the time is up, before the result.
HOLD_MS = 1200
SWAY_MS = 300
#: The counter: tens at column 10, units at 17, rows 1-7, a 5-dot glyph
#: every DIGIT_PITCH dots in digi_mash_digits.png.
TENS_COL, UNITS_COL, DIGITS_ROW = 10, 17, 1
DIGIT_DOTS, DIGIT_PITCH = 5, 6
MAX_COUNT = 99
#: Presses, the form, its art, its row, its two columns (left, right).
FORMS = (
    (0, "Puwamon", "digi_mash_puwamon", 21, (6, 8)),
    (16, "Falcomon", "digi_mash_falcomon", 15, (6, 8)),
    (21, "Peckmon", "digi_mash_peckmon", 7, (6, 8)),
    (26, "Chirinmon", "digi_mash_chirinmon", 7, (2, 4)),
    (31, "MetalGarurumon", "digi_mash_metalgarurumon", 8, (2, 4)),
)
#: Each tier's result grade and prize, Puwamon to the top.
GRADES = (0, 1, 2, 2, 3)
PRIZES = (0, 10, 20, 30, 50)
PRESS_SOUND = "ic_press"

#: The show (drawing only): the rays, the platform, the counter's panel, a
#: press's pop, the glide between the sway's steps, a new form's burst
RAYS = (250, 252, 255)
PLATFORM = ((159, 175, 195), (122, 134, 162), (70, 86, 110))
PANEL = ((70, 156, 159), (32, 60, 76), (0, 16, 35))
GAUGE = ((255, 216, 0), (255, 123, 0), (239, 76, 0), (255, 45, 45))
POP_MS = 120
GLIDE_MS = 110
EVOLVE_MS = 320
#: The panel's columns, and the arrows in it: columns of five, three and
#: one dot, a dot clear of the digits (whole dots, as the art's), their
#: rows lit from the top
PANEL_COLS = (5, 26)
ARROW_ROW = DIGITS_ROW + 1
ARROW_TONES = (YELLOW, YELLOW, AMBER, ORANGE, ORANGE)


class DigiMash(IC20Minigame):
    GAME = "digi_mash"

    def __init__(self, ui_manager):
        super().__init__(ui_manager)
        self.count = 0
        self._pressed_at = -10 ** 6
        self._form_shown = 0
        self._evolved_at = -10 ** 6
        self._digits = {}
        self._cheered = False

    def start_game(self):
        self.set_step("mash")

    def form(self):
        """The index into FORMS of the form *count* has reached."""
        return max(k for k, entry in enumerate(FORMS) if self.count >= entry[0])

    def update_game(self):
        if self.step == "mash" and self.elapsed() >= MASH_MS:
            self.set_step("hold")
        elif self.step == "hold" and self.elapsed() >= HOLD_MS:
            k = self.form()
            self.end_game(GRADES[k], PRIZES[k], succeeded=k == len(FORMS) - 1,
                          cleared=k > 0)

    def handle_game_event(self, event):
        if self.step == "mash" and (event[0] == "A" or self.tap_pos(event) is not None):
            self.count = min(MAX_COUNT, self.count + 1)
            self._pressed_at = pygame.time.get_ticks()
            runtime_globals.game_sound.play(PRESS_SOUND)
            return True
        return False

    #-----------------------------------------------------------------
    # Drawing
    #-----------------------------------------------------------------

    def draw_motif(self, layer):
        """Rays fanning out from the platform, the platform, the counter's
        dark panel."""
        cx, foot = LCD_X + LCD * DOT // 2, LCD_Y + LCD * DOT - 10
        for k in range(-6, 7, 2):
            for y in range(LCD_Y + 50, foot):
                spread = (foot - y) * (abs(k) + 1) // 7
                w = max(1, (foot - y) // 9)
                x = cx + (spread if k > 0 else -spread) - w // 2
                ray = pygame.Rect(x, y, w, 1).clip(pygame.Rect(LCD_X, LCD_Y, LCD * DOT, LCD * DOT))
                if ray.w:
                    layer.fill(RAYS, ray)
        light, base, dark = PLATFORM
        layer.fill(dark, (LCD_X + 24, foot, LCD * DOT - 48, 10))
        layer.fill(base, (LCD_X + 26, foot, LCD * DOT - 52, 7))
        layer.fill(light, (LCD_X + 26, foot, LCD * DOT - 52, 2))
        pl, pb, pd = PANEL
        x0, y0 = LCD_X + PANEL_COLS[0] * DOT, LCD_Y + 2
        w, h = (PANEL_COLS[1] - PANEL_COLS[0] + 1) * DOT, 8 * DOT
        layer.fill(pd, (x0 - 2, y0, w + 4, h + 2))
        layer.fill(pb, (x0, y0 + 2, w, h - 2))
        layer.fill(pl, (x0, y0 + 2, w, 1))

    def digit(self, digit):
        """Digit *digit*'s picture (from the 1x strip), made once."""
        found = self._digits.get(digit)
        if found is None:
            art = self.sprite("digi_mash_digits")
            size = self.dot()
            rect = pygame.Rect(digit * DIGIT_PITCH * size, 0, DIGIT_DOTS * size, art.get_height())
            found = self._digits[digit] = art.subsurface(rect).copy()
            found.set_colorkey(art.get_colorkey(), pygame.RLEACCEL)
        return found

    def blit_digit(self, surface, digit, col, pop=1.0):
        self.draw_sprite(surface, ("digit", digit), col, DIGITS_ROW, dy=-2 * (pop - 1) * 10, sx=pop, sy=pop,
                         pic=self.digit(digit))

    def draw_arrows(self, surface, pump):
        """The arrows each side of the count, pumped in on a press: dots in
        columns of five, three and one, lit from the top. Ours: none with Flashy Effects
        off (the device shows the digits alone)."""
        if not self.fancy:
            return
        size = int(self.dot())
        for side, base in ((1, PANEL_COLS[0] + 1), (-1, PANEL_COLS[1] - 1)):
            dx = side * pump * 3
            for step in range(3):                       # 5, 3, 1 dots
                for k in range(step, 5 - step):
                    surface.fill(ARROW_TONES[k], self.px(base + side * step, ARROW_ROW + k, dx) + (size, size))

    def draw_game(self, surface):
        now = pygame.time.get_ticks()
        since = now - self._pressed_at
        pop = 1 + 0.25 * (1 - ease_out(since / POP_MS)) if since < POP_MS and self.fancy else 1.0
        tens, units = divmod(self.count, 10)
        self.blit_digit(surface, tens, TENS_COL, pop if units == 0 and since < POP_MS else 1.0)
        self.blit_digit(surface, units, UNITS_COL, pop)
        self.draw_arrows(surface, 1 - ease_out(since / POP_MS) if since < POP_MS and self.fancy else 0)
        k = self.form()
        if k != self._form_shown:
            self._form_shown = k
            self._evolved_at = now
            x, y = self.at(LCD / 2, 20)
            self.fx.sparkle(x, y, 14, YELLOW)
            self.burst_bits(LCD * DOT // 2, 20 * DOT, 18, (YELLOW, WHITE, AMBER), speed=(1.6, 3.0), up=0,
                            gravity=0.0, life=(8, 12), size=(1, 2))
            self.fx.shake(1, 4)
        _, _, art, row, cols = FORMS[k]
        # The sway runs on its own clock, through the hold too; the Digimon
        # glides between its two steps
        phase = self.elapsed() % (2 * SWAY_MS)
        t = phase % SWAY_MS
        a, b = (cols[0], cols[1]) if phase < SWAY_MS else (cols[1], cols[0])
        col = a + (b - a) * (ease_out(t / GLIDE_MS) if self.fancy else 1.0)
        sx = sy = 1.0
        if since < 100:
            sx, sy = 1.06, 0.94                         # the flinch
        evolving = now - self._evolved_at
        if evolving < EVOLVE_MS:
            grow = 0.4 + 0.6 * ease_back(evolving / EVOLVE_MS)
            sx, sy = grow, grow
        dy = 0
        if self.step == "hold":
            t = self.elapsed()
            if k == len(FORMS) - 1:
                dy = -10 * hop((t % 500) / 500) if self.fancy else 0
                if not self._cheered:
                    self._cheered = True
                    self.fx.sparkle(*self.at(LCD / 2, 16), 12, YELLOW)
            elif k == 0:
                sy = 1 - 0.1 * ease_out(t / 400)
                sx = 1 + 0.06 * ease_out(t / 400)
        self.draw_sprite(surface, art, col, row, dy=dy, sx=sx, sy=sy)

    def draw_margins(self, surface):
        """Time running out along the top, the count's gauge under the LCD
        with the forms' marks."""
        s = self.scale()
        if self.step in ("mash", "hold"):
            left = 1 - min(1.0, self.elapsed() / MASH_MS) if self.step == "mash" else 0.0
            x, y = self.ui_manager.scale_position(LCD_X, 9)
            w = 120
            surface.fill(INK, (x - s, y - s, (w + 2) * s, 8 * s))
            surface.fill((206, 214, 240), (x, y, w * s, 6 * s))
            colour = YELLOW if left > 0.5 else (AMBER if left > 0.25 else RED)
            surface.fill(colour, (x, y, int(w * left) * s, 6 * s))
            surface.fill(WHITE, (x, y, int(w * left) * s, s))
        x, y = self.ui_manager.scale_position(36, 240 - LCD_Y // 2 - 4)
        w, top = 168, FORMS[-1][0]
        surface.fill(INK, (x - s, y - s, (w + 2) * s, 10 * s))
        surface.fill((206, 214, 240), (x, y, w * s, 8 * s))
        filled = int(w * min(1.0, self.count / top))
        tier = self.form()
        surface.fill(GAUGE[min(3, max(0, tier - 1))] if tier else (160, 170, 206), (x, y, filled * s, 8 * s))
        surface.fill(WHITE, (x, y, filled * s, 2 * s))
        for need, *_rest in FORMS[1:]:
            mx = x + int(w * need / top) * s
            surface.fill(INK, (mx - s, y - 2 * s, 2 * s, 12 * s))
