#=====================================================================
# ICMinigame (base for the Digivice iC's own minigames)
#=====================================================================
"""The Digivice iC's own minigames, played from the training scene's Bonus
list (scenes.scene_training.BONUS_MODES).

They run the phases every minigame runs (training.Training): READY, then
the charge -- here the minigame itself, in steps of its own -- then the
result, BAD, GOOD, GREAT or EXCELLENT, then the currency screen with what
it earned. On the devices they are money games, not training: a play costs
a hunger heart and clearing pays Fight Money (Master Book scan 63), and a
success raises Reliability by the module's ``reliability_minigame_success``.
So none of them trains the pet or counts as a training: nothing here goes
through ``pet.finish_training`` or the training quests. Only iC Digimon
play; with several in the party they share the game, the first one is the
one drawn, and the module is paid once.

They are drawn on the iC's 32 x 32 LCD, DOT layout pixels a dot (192 of
the 240), centred. Their art is 3 pixels a dot and is drawn as the files
have it (owner, 2026-10-06), to be recoloured in the files themselves. A
pet is drawn 16 dots square, which is its own 48-pixel sprite at that scale.

The play screens (UI rework, owner 2026-11-08: "the in game animations are
still the old ones"): the LCD stands framed in the iC's blue on its pale
paper, the screens of its banners (ui/banners/ic.py), with a motif of the
game's own on it (``draw_motif``, made once per screen size); the games'
art is drawn at 1x (assets/minigames/<game>/, six pixels a dot: the
coloured art with its corners rounded and a rim light,
utilities/claude/ui_rework/ic/build_play_art.py) at the screen's whole
scale, on colour keys; the margins round the LCD carry lamps (the stage,
the hits). Motion is drawn on top of the device's steps -- squash and
stretch, eases, dust and sparks (``bits``, the training's ``fx``) -- and
never changes them: every rule still reads the device's dots and times.
Flash safety (minigame-rework.md): what alternates holds each state at
least 0.2 s (``blink``); a one-off flash is a small element, or held to
one in 1/3 s (``flash_ok``).

The player's two switches (ui.fx_settings, Gameplay; owner, 2026-11-08),
read once a frame into ``fancy`` and ``moving``: with Flashy Effects off
there are no bits and no embellishing motion (squash, stretch, hops, pops,
shakes, glides) -- every sprite stands plain where the rule puts it, as the
old screens had it; with Animated BGs off a motif that moves by itself
(clouds, bulbs) stands still. The game's own motion (the course, the trap,
Chuumon's walk, the buckets' swap) plays either way.

Every time is in milliseconds and was measured on the device.
"""
import math
import random

import pygame

from battle import combat_constants, ic_attacks
from core import constants, runtime_globals
from models.animation import PetFrame
from training.training import Training
from utils.asset_utils import image_load
from utils.currency_utils import pay_earnings
from utils.pet_utils import get_training_targets
from ui.fx_settings import animated_backgrounds, flashy

LCD = 32
#: Layout pixels a dot, and the art's own pixels a dot.
DOT = 6
ART_DOT = 3
LCD_X = LCD_Y = (240 - LCD * DOT) // 2
#: A pet is 16 dots square.
PET_DOTS = 16

#: What the iC shows when its money games pay, "50P GET!" (Master Book scan
#: 63; the owner's video's "0P GET!"): ic_get.png's lower half, the
#: brackets and GET! on rows 16-31, with the amount right-aligned to column
#: 22 on rows 19-23 and P at columns 24-26, in ic_digits.png's font (0-9
#: then P, three dots wide, four apart). The currency screen shows it for
#: an iC module's earnings, on the colour of the iC's LCD (its background,
#: modules/IC/backgrounds/bg_ic.png), since the art is black.
PANEL_ROWS = (16, 32)
AMOUNT_ROW = 19
AMOUNT_LAST_COL = 20
UNIT_COL = 24
GLYPHS = "0123456789P"
GLYPH_PITCH = 4
GLYPH_WIDTH = 3
LCD_COLOUR = (224, 243, 237)

#: The play screens' colours: the paper and its dot grid (ui/banners/ic.py's),
#: the LCD's face with a mark a dot, the frame's blues (the game palette's)
KEY = (255, 0, 255)
PAPER = (231, 236, 255)
PAPER_GRID = (216, 223, 249)
PAPER_SHADOW = (198, 207, 238)
FACE = (244, 247, 255)
FACE_DOT = (228, 233, 251)
FRAME = ((0, 106, 199), (0, 61, 155), (0, 16, 35))
INK = (25, 26, 33)
WHITE = (255, 255, 255)
YELLOW = (255, 216, 0)
AMBER = (255, 183, 35)
ORANGE = (255, 123, 0)
RED = (255, 45, 45)
LAMP_OFF = ((206, 214, 240), (160, 170, 206))
#: Frames a second the motion steps at (the training's fx clock)
STEP_MS = 33
#: The least time an alternating state is held, and between two big flashes
BLINK_MIN_MS = 200
FLASH_GAP_MS = 334


def get_panel(amount, factor):
    """The "P GET!" panel for *amount*, each art pixel *factor* pixels."""
    get = image_load("assets/ic_get.png").convert_alpha()
    digits = image_load("assets/ic_digits.png").convert_alpha()
    top, bottom = PANEL_ROWS
    panel = pygame.Surface((LCD * ART_DOT, (bottom - top) * ART_DOT))
    panel.fill(LCD_COLOUR)
    panel.blit(get, (0, -top * ART_DOT))

    def glyph(char, col):
        source = pygame.Rect(GLYPHS.index(char) * GLYPH_PITCH * ART_DOT, 0,
                             GLYPH_WIDTH * ART_DOT, digits.get_height())
        panel.blit(digits, (col * ART_DOT, (AMOUNT_ROW - top) * ART_DOT), source)

    text = str(max(0, int(amount)))
    first = AMOUNT_LAST_COL - GLYPH_PITCH * (len(text) - 1)
    for index, char in enumerate(text):
        glyph(char, first + index * GLYPH_PITCH)
    glyph("P", UNIT_COL)
    return pygame.transform.scale(panel, (panel.get_width() * factor, panel.get_height() * factor))


def keyed(surface):
    """*surface* (per-pixel alpha) on a colour key with RLE: a cheap blit."""
    out = pygame.Surface(surface.get_size())
    out.fill(KEY)
    out.blit(surface, (0, 0))
    if pygame.display.get_surface() is not None:
        out = out.convert()
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in(t):
    t = max(0.0, min(1.0, t))
    return t * t


def ease_back(t):
    """0..1 with a small overshoot at the end (a landing)."""
    t = max(0.0, min(1.0, t))
    c = 1.7
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def hop(t):
    """A hop's height, 0..1..0, over t in 0..1."""
    t = max(0.0, min(1.0, t))
    return 4 * t * (1 - t)


def blink(ms, period=250):
    """Whether an alternation is in its first state *ms* in: each state held
    *period* ms, never under BLINK_MIN_MS (flash safety)."""
    return (int(ms) // max(BLINK_MIN_MS, period)) % 2 == 0


def diamond(size, colour, rim):
    """A diamond lamp *size* (odd) across at 1x, keyed."""
    out = pygame.Surface((size, size))
    out.fill(KEY)
    half = size // 2
    for j in range(size):
        w = half - abs(j - half)
        out.fill(rim, (half - w, j, 2 * w + 1, 1))
        if 0 < j < size - 1 and w > 0:
            out.fill(colour, (half - w + 1, j, 2 * w - 1, 1))
    out.set_colorkey(KEY)
    return out


class ICReady:
    """The iC's own READY and START where a minigame would play the game's
    READY (owner, 2026-11-11: "we could use the IC ready sound it is also 4
    beeps ... we can use IC sounds for all IC minigames"): READY for its
    three notes a second apart (``ic20_ready``, 3.02 s), then START on the
    fourth, higher one (``ic20_start``, 0.55 s), the two screens the banner
    set draws (ui/banners/ic.py). The 10X sounds the same two before a charge
    (the owner's IC 5 recording). Mixed in before Training: Building Smash
    (every ICMinigame without an opening scene of its own) and RPM."""

    def _ic_ready_begin(self):
        if self.__dict__.get("_ic_ready_at") is not None:
            return
        self._ic_ready_at = pygame.time.get_ticks()
        self._ic_start_sounded = False
        # The base's own READY sound is not played: its flags say "done"
        self._ready_sound_triggered = self._ready_sound_started = True
        self._alert_anim_started = True
        self.animated_sprite.ic_start_follows = True
        runtime_globals.game_sound.play(READY_20X_SOUND)
        self.animated_sprite.play_ic20_ready(READY_20X_MS / 1000)

    def update_alert_phase(self):
        self._ic_ready_begin()
        elapsed = pygame.time.get_ticks() - self._ic_ready_at
        if not self._ic_start_sounded and elapsed >= READY_20X_MS:
            self._ic_start_sounded = True
            runtime_globals.game_sound.play(START_20X_SOUND)
            self.animated_sprite.play_ic20_start(START_20X_MS / 1000)
        if elapsed >= READY_20X_MS + START_20X_MS:
            runtime_globals.game_sound.stop(READY_20X_SOUND)
            self._finish_alert_phase()

    def draw_alert(self, surface):
        # Drawn before the first update too: READY is up from its first frame
        self._ic_ready_begin()
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)

    def hold_ready(self):
        """Nothing to hold: this READY starts its own sound and clock."""


class ICMinigame(ICReady, Training):
    """The standard phases around a minigame of the iC's own.

    A subclass plays its minigame in the charge phase: ``start_game`` sets
    its first step, ``update_game``/``draw_game``/``handle_game_event`` run
    it, and ``end_game`` hands over to the result with the grade (0-3), the
    prize and whether it was a success.

    A minigame that the device opens with a scene of its own -- Shuffle's
    Chuumon climbing into his bucket, Poop Dodge's Numemon -- shows it in
    place of READY: it sets ``READY_MS`` and draws it in ``draw_ready``. The
    phase lasts the scene's length, with ``READY_SOUND`` (the device opens
    both silently).

    A full-screen screen -- Shuffle's SHUFFLE and SELECT!, the 20X's READY,
    START and CLEAR! -- is the animated sprite's (ui.components.
    animated_sprite: ``play_shuffle_title`` and the like; the banner set's
    own where it has one), from assets/ui as its combat screens are; while
    it plays it is drawn over the whole screen.

    The device sounds the end of every game the same way: its success
    jingle when the game was cleared, its fail sound when it ended on a
    miss, both as the result comes up (``ic_success``, ``ic_fail``:
    utilities/IC/make_ic_sounds.py).
    """

    BANNERS = "ic"      # ui/banners/ic.py: READY, START, CLEAR! and the results
    #: How long the minigame's own opening scene runs; None for READY.
    READY_MS = None
    #: The sound the opening scene plays; None for none.
    READY_SOUND = None
    #: The game's folder of 1x art, assets/minigames/<GAME>/
    GAME = None
    #: The LCD's face colour (a game's motif may paint over it)
    FACE = FACE

    #: The backdrops, per (class, screen size, scale)
    _backdrops = {}

    def __init__(self, ui_manager):
        super().__init__(ui_manager)
        self.pets = [pet for pet in get_training_targets() if ic_attacks.is_ic_native(pet)]
        self.pet = self.pets[0] if self.pets else None
        self.grade = 0          # 0-3: Bad, Good, Great, Excellent
        self.prize = 0
        self.succeeded = False
        self.game_cleared = False
        self.step = None
        self.step_started = 0
        self._ready_started = None
        self._art = {}
        self._pet_frames = {}
        self._sprites = {}
        self._variants = {}
        self._lamps = {}
        #: Small particles on the LCD: [x, y, vx, vy, life, colour, size, gravity]
        #: in 1x layout pixels from the LCD's top left, stepped at 30 a second
        self.bits = []
        self._bits_clock = pygame.time.get_ticks()
        self._bits_rng = random.Random(11)      # the games' own draws stay as they were
        self._last_flash = -10 ** 6
        #: The player's switches, read once a frame (draw_screen)
        self.fancy = True
        self.moving = True
        # Each play costs a heart, whether or not it is finished: the iC
        # charges a training as a battle (`training_uses_battle_cost`, Hunger 1).
        self.pay_training_costs()

    #-----------------------------------------------------------------
    # The opening scene, in place of READY
    #-----------------------------------------------------------------

    def update_alert_phase(self):
        if self.READY_MS is None:
            super().update_alert_phase()
            return
        if self._ready_started is None:
            self._ready_started = pygame.time.get_ticks()
            self._ready_sound_started = True    # the base draws the phase from now
            if self.READY_SOUND:
                runtime_globals.game_sound.play(self.READY_SOUND)
        if self.ready_elapsed() >= self.READY_MS:
            self._finish_alert_phase()

    def ready_elapsed(self):
        """Milliseconds into the opening scene."""
        if self._ready_started is None:
            return 0
        return pygame.time.get_ticks() - self._ready_started

    def draw_ready(self, surface):
        """Draw the opening scene at ``ready_elapsed()``."""

    def draw_alert(self, surface):
        if self.READY_MS is None:
            super().draw_alert(surface)
            return
        self.draw_screen(surface, self.draw_ready)

    #-----------------------------------------------------------------
    # The minigame, inside the charge phase
    #-----------------------------------------------------------------

    def _finish_alert_phase(self):
        super()._finish_alert_phase()
        self.start_game()

    def start_game(self):
        """Set the minigame's first step."""

    def update_game(self):
        """Advance the minigame's steps."""

    def draw_game(self, surface):
        """Draw the minigame's current step on the LCD."""

    def draw_margins(self, surface):
        """Draw the margins' lamps (outside the LCD)."""

    def draw_hud(self, screen):
        """No hit counter: these are not trainings. (Training.draw ends
        every phase on this; the games' margins bore its name and so stood
        over READY, the results and the reward too. They are the play
        screen's: ``draw_margins``, drawn by ``draw_screen``.)"""

    def handle_game_event(self, event):
        """The minigame's own input; True when it used the event."""
        return False

    @staticmethod
    def tap_pos(event):
        """Where a click or a tap landed, or None. A finger that moves a few
        pixels before it lifts makes a drag, not a click (the input
        manager's 5-pixel threshold), so a drag's end counts as a tap."""
        event_type, data = event
        if event_type in ("LCLICK", "DRAG_END") and data and "pos" in data:
            return data["pos"]
        return None

    def set_step(self, step):
        self.step = step
        self.step_started = pygame.time.get_ticks()

    def elapsed(self):
        """Milliseconds into the current step."""
        return pygame.time.get_ticks() - self.step_started

    def end_game(self, grade, prize, succeeded, cleared=None, sound=True):
        """The minigame is over: on to the result, with the device's own
        sound -- its success jingle when the game was *cleared* (by default,
        when it *succeeded*), its fail sound when it ended on a miss. A game
        that sounded its end already (Gotcha!'s taunt plays the fail sound
        as it starts) passes *sound* False."""
        self.grade = max(0, min(3, int(grade)))
        self.prize = int(prize)
        self.succeeded = bool(succeeded)
        self.game_cleared = self.succeeded if cleared is None else bool(cleared)
        if sound:
            runtime_globals.game_sound.play("ic_success" if self.game_cleared else "ic_fail")
        self.animated_sprite.stop()
        self.phase = "result"
        self.frame_counter = 0

    def update_charge_phase(self):
        self.update_game()

    def draw_charge(self, surface):
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)      # full screen
            return
        self.draw_screen(surface, self.draw_game)

    def draw_screen(self, surface, draw):
        """The backdrop, then *draw* clipped to the LCD, the bits, the margins."""
        self.fancy = flashy()
        self.moving = animated_backgrounds()
        surface.blit(self.backdrop(), (0, 0))
        clip = surface.get_clip()
        surface.set_clip(self.lcd_rect().clip(clip) if clip else self.lcd_rect())
        try:
            draw(surface)
            self.draw_bits(surface)
        finally:
            surface.set_clip(clip)
        self.draw_margins(surface)

    #-----------------------------------------------------------------
    # The outcome
    #-----------------------------------------------------------------

    def get_attack_count(self):
        return self.grade

    def check_victory(self):
        return self.grade > 0

    def check_and_award_trophies(self):
        pass

    def apply_training_results(self):
        """Not a training: a success raises Reliability, and the prize is
        paid once a module in its currency (the iC's Fight Money, its only
        one). Returns what was paid. Its sound played as the result came
        up (``end_game``)."""
        earnings = []
        paid = set()
        modules = getattr(runtime_globals, "game_modules", None) or {}
        for pet in self.pets:
            if self.succeeded:
                pet._apply_reliability_event("reliability_minigame_success")
            if self.prize and pet.module not in paid:
                paid.add(pet.module)
                currencies = getattr(modules.get(pet.module), "currencies", None) or []
                if currencies:
                    earnings.append((pet.module, currencies[0].get("name"), self.prize))
        return pay_earnings(earnings)

    def draw_result(self, surface):
        if not self.animated_sprite.is_animation_playing():
            duration = combat_constants.RESULT_SCREEN_FRAMES / constants.FRAME_RATE
            (self.animated_sprite.play_bad, self.animated_sprite.play_good,
             self.animated_sprite.play_great, self.animated_sprite.play_excellent)[self.grade](duration)
        self.animated_sprite.draw(surface)

    #-----------------------------------------------------------------
    # Input
    #-----------------------------------------------------------------

    def handle_event(self, event):
        """The play's presses go to the game (A and B, and leaving mid-game
        with the heart already spent: Training.handle_input)."""
        if self.phase == "charge":
            self.handle_game_event(event)

    #-----------------------------------------------------------------
    # The LCD
    #-----------------------------------------------------------------

    def scale(self):
        return max(1, int(self.ui_manager.ui_scale))

    def dot(self):
        """Screen pixels a dot."""
        return DOT * self.ui_manager.ui_scale

    def at(self, col, row):
        """Screen position of LCD dot (col, row); fractions allowed."""
        x, y = self.ui_manager.scale_position(LCD_X, LCD_Y)
        return int(x + col * self.dot()), int(y + row * self.dot())

    def px(self, col, row, dx=0, dy=0):
        """Screen position of dot (col, row) moved (dx, dy) 1x pixels."""
        x, y = self.at(col, row)
        s = self.scale()
        return x + int(round(dx * s)), y + int(round(dy * s))

    def lcd_rect(self):
        x, y = self.at(0, 0)
        return pygame.Rect(x, y, LCD * self.dot(), LCD * self.dot())

    def art(self, name):
        """``assets/<name>.png`` at the LCD's scale, in its own colours."""
        if name not in self._art:
            image = image_load(f"assets/{name}.png").convert_alpha()
            factor = self.dot() // ART_DOT
            self._art[name] = pygame.transform.scale(
                image, (image.get_width() * factor, image.get_height() * factor))
        return self._art[name]

    def blit_art(self, surface, name, col=0, row=0, x=0):
        """Draw art with its top-left at dot (col, row), *x* art pixels further."""
        px, py = self.at(col, row)
        surface.blit(self.art(name), (px + x * self.dot() // ART_DOT, py))

    def sprite(self, name):
        """The game's 1x art ``assets/minigames/<GAME>/<name>.png`` at the
        screen's scale, on a colour key (its canvas the old art's, so it
        stands where that stood); the old art where there is none."""
        found = self._sprites.get(name)
        if found is None:
            s = self.scale()
            try:
                image = image_load(f"assets/minigames/{self.GAME}/{name}.png").convert_alpha()
                factor = s
            except (pygame.error, FileNotFoundError, OSError):
                image = image_load(f"assets/{name}.png").convert_alpha()
                factor = 2 * s
            image = pygame.transform.scale(image, (image.get_width() * factor, image.get_height() * factor))
            found = self._sprites[name] = keyed(image)
        return found

    def variant(self, pic, key, sx=1.0, sy=1.0, flip=False):
        """*pic* stretched (*sx*, *sy*, each to an eighth) and/or mirrored,
        made once; *key* names *pic* in the cache."""
        sx, sy = round(sx * 16) / 16, round(sy * 16) / 16
        if sx == 1 and sy == 1 and not flip:
            return pic
        cache_key = (key, sx, sy, flip)
        found = self._variants.get(cache_key)
        if found is None:
            if len(self._variants) > 160:
                self._variants.clear()
            w, h = pic.get_size()
            found = pic
            if flip:
                found = pygame.transform.flip(found, True, False)
            if sx != 1 or sy != 1:
                found = pygame.transform.scale(found, (max(1, int(w * sx)), max(1, int(h * sy))))
            found.set_colorkey(KEY, pygame.RLEACCEL)
            self._variants[cache_key] = found
        return found

    def draw_sprite(self, surface, name, col, row, dx=0, dy=0, sx=1.0, sy=1.0, flip=False, pic=None):
        """A sprite whose canvas's top left is dot (col, row), moved (dx, dy)
        1x pixels; stretched by (sx, sy) about its bottom middle."""
        pic = pic if pic is not None else self.sprite(name)
        if not self.fancy:
            sx = sy = 1.0                   # Flashy Effects off: no squash or stretch
        shown = self.variant(pic, name, sx, sy, flip)
        x, y = self.px(col, row, dx, dy)
        w, h = pic.get_size()
        surface.blit(shown, (x + (w - shown.get_width()) // 2, y + h - shown.get_height()))

    def pet_sprite(self, frame):
        """The drawn pet's *frame*, 16 dots square; IDLE1 where it has none."""
        if frame not in self._pet_frames:
            frames = runtime_globals.pet_sprites.get(self.pet) or []
            sprite = frames[frame.value] if frame.value < len(frames) else None
            if sprite is None and frames:
                sprite = frames[PetFrame.IDLE1.value]
            size = PET_DOTS * self.dot()
            self._pet_frames[frame] = (keyed(pygame.transform.scale(sprite, (size, size)))
                                       if sprite is not None else None)
        return self._pet_frames[frame]

    def blit_pet(self, surface, frame, col, row):
        sprite = self.pet_sprite(frame)
        if sprite is not None:
            surface.blit(sprite, self.at(col, row))

    def draw_pet(self, surface, frame, col, row, dx=0, dy=0, sx=1.0, sy=1.0, flip=False):
        """The pet with motion: moved and stretched as ``draw_sprite``."""
        sprite = self.pet_sprite(frame)
        if sprite is not None:
            self.draw_sprite(surface, ("pet", frame), col, row, dx, dy, sx, sy, flip, pic=sprite)

    def shadow(self, surface, col, row, width_dots):
        """A half-dark ground shadow centred on dot column *col*, its foot on
        dot row *row*."""
        x, y = self.at(col, row)
        # Whole dots: the fx makes a picture per width
        self.fx.shadow(surface, x, y, max(2, int(round(width_dots))) * self.dot())

    def alternate(self, *frames, period=500):
        """The frame of *frames* showing now, each for *period* ms."""
        return frames[(self.elapsed() // period) % len(frames)]

    def flash_ok(self, big=True):
        """Whether a flash may start now: a big one at most once in 1/3 s
        (flash safety); a small one always."""
        now = pygame.time.get_ticks()
        if not big:
            return True
        if now - self._last_flash < FLASH_GAP_MS:
            return False
        self._last_flash = now
        return True

    #-----------------------------------------------------------------
    # Bits: dust, debris, splats (1x pixels from the LCD's top left)
    #-----------------------------------------------------------------

    def burst_bits(self, x, y, count, colours, speed=(0.8, 2.4), up=0.0, gravity=0.18, life=(8, 16),
                   size=(1, 2), spread=(0, 2 * math.pi)):
        """*count* bits from (x, y) (1x pixels on the LCD), flying out;
        none with Flashy Effects off."""
        if not flashy():
            return
        rng = self._bits_rng
        for k in range(count):
            angle = rng.uniform(*spread)
            v = rng.uniform(*speed)
            self.bits.append([float(x), float(y), math.cos(angle) * v, math.sin(angle) * v - up,
                              rng.randint(*life), colours[k % len(colours)], rng.randint(*size), gravity])
        if len(self.bits) > 120:
            del self.bits[:len(self.bits) - 120]

    def step_bits(self):
        now = pygame.time.get_ticks()
        steps = min(6, (now - self._bits_clock) // STEP_MS)
        if steps <= 0:
            return
        self._bits_clock += steps * STEP_MS
        for _ in range(steps):
            alive = []
            for b in self.bits:
                b[0] += b[2]
                b[1] += b[3]
                b[3] += b[7]
                b[2] *= 0.94
                b[4] -= 1
                if b[4] > 0:
                    alive.append(b)
            self.bits = alive

    def draw_bits(self, surface):
        self.step_bits()
        if not self.bits:
            return
        s = self.scale()
        ox, oy = self.at(0, 0)
        for x, y, _vx, _vy, life, colour, size, _g in self.bits:
            n = size if life > 3 else max(1, size - 1)
            surface.fill(colour, (ox + int(x) * s, oy + int(y) * s, n * s, n * s))

    #-----------------------------------------------------------------
    # The stage: paper, the framed LCD, the game's motif (made once)
    #-----------------------------------------------------------------

    def draw_motif(self, layer):
        """Paint the game's own motif on *layer*: the 240 layout at 1x, the
        LCD's face at (LCD_X, LCD_Y) already drawn (192 square)."""

    def backdrop(self):
        """The whole screen behind the play, made once per screen size."""
        s = self.scale()
        sw, sh = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
        key = (type(self).__name__, sw, sh, s, self.ui_manager.ui_offset_x, self.ui_manager.ui_offset_y)
        found = ICMinigame._backdrops.get(key)
        if found is not None:
            return found
        if len(ICMinigame._backdrops) > 8:
            ICMinigame._backdrops.clear()
        out = pygame.Surface((sw, sh))
        out.fill(PAPER)
        ox, oy = self.ui_manager.ui_offset_x, self.ui_manager.ui_offset_y
        pitch = DOT * s
        for y in range(oy % pitch, sh, pitch):
            for x in range(ox % pitch, sw, pitch):
                out.fill(PAPER_GRID, (x, y, s, s))
        layer = pygame.Surface((240, 240))
        layer.fill(KEY)
        self._frame(layer)
        layer.fill(self.FACE, (LCD_X, LCD_Y, LCD * DOT, LCD * DOT))
        for y in range(LCD_Y, LCD_Y + LCD * DOT, DOT):
            for x in range(LCD_X, LCD_X + LCD * DOT, DOT):
                layer.fill(FACE_DOT, (x, y, 1, 1))
        self.draw_motif(layer)
        layer.set_colorkey(KEY)
        if s > 1:
            layer = pygame.transform.scale(layer, (240 * s, 240 * s))
            layer.set_colorkey(KEY)
        out.blit(layer, (ox, oy))
        if pygame.display.get_surface() is not None:
            out = out.convert()
        ICMinigame._backdrops[key] = out
        return out

    @staticmethod
    def _frame(layer):
        """The LCD's frame at 1x: a drop shadow, the iC's blue in three
        tones, chamfered corners."""
        x0, y0, size = LCD_X - 4, LCD_Y - 4, LCD * DOT + 8
        light, base, dark = FRAME

        def chamfer(colour, x, y, w, h, cut=2):
            layer.fill(colour, (x + cut, y, w - 2 * cut, h))
            layer.fill(colour, (x, y + cut, w, h - 2 * cut))
            layer.fill(colour, (x + 1, y + 1, w - 2, h - 2))
        chamfer(PAPER_SHADOW, x0 + 2, y0 + 3, size, size)
        chamfer(dark, x0, y0, size, size)
        chamfer(base, x0 + 1, y0 + 1, size - 2, size - 2)
        layer.fill(light, (x0 + 3, y0 + 1, size - 6, 1))
        layer.fill(light, (x0 + 1, y0 + 3, 1, size - 6))
        layer.fill(dark, (LCD_X - 1, LCD_Y - 1, LCD * DOT + 2, LCD * DOT + 2))

    #-----------------------------------------------------------------
    # The margins: lamps
    #-----------------------------------------------------------------

    def lamp(self, colour, rim, size=7):
        key = (colour, rim, size)
        found = self._lamps.get(key)
        if found is None:
            pic = diamond(size, colour, rim)
            s = self.scale()
            if s > 1:
                pic = pygame.transform.scale(pic, (size * s, size * s))
            pic.set_colorkey(KEY, pygame.RLEACCEL)
            found = self._lamps[key] = pic
        return found

    def draw_lamps(self, surface, x, y, total, lit, colour=YELLOW, rim=ORANGE, pitch=12, pop=None,
                   size=9, centred=False):
        """*total* lamps from layout (x, y) (their middles; *centred*: the
        row centred on x), the first *lit* lit; *pop* (lamp, 0..1) lifts
        the newest a little as it lights."""
        if centred:
            x -= (total - 1) * pitch // 2
        on = self.lamp(colour, rim, size)
        off = self.lamp(*LAMP_OFF, size=size)
        if not self.fancy:
            pop = None
        s = self.scale()
        for k in range(total):
            pic = on if k < lit else off
            lift = 0
            if pop is not None and pop[0] == k:
                lift = -int(round(3 * hop(pop[1])))
            px, py = self.ui_manager.scale_position(x + k * pitch - size // 2, y - size // 2 + lift)
            surface.blit(pic, (px, py))
        return s


#: The 20X's own READY and START (the owner's videos, utilities/IC/10.mp4 at
#: 55.5 s): READY's three notes a second apart, then START for half a
#: second, the screens the Master Book prints (the animated sprite's
#: assets/ui/Combat_IC20Ready_1.png, Combat_IC20Start_1.png). A stage
#: cleared shows CLEAR! (Combat_IC20Clear_1.png) with the success jingle
#: first (10.mp4 at 66.7 s).
READY_20X_MS = 3020
START_20X_MS = 550
CLEAR_20X_MS = 730
READY_20X_SOUND = "ic20_ready"
START_20X_SOUND = "ic20_start"
#: The iC's own key chirp and its attacks (utilities/IC/make_ic_sounds.py;
#: owner, 2026-11-11: "use IC sounds for all IC minigames"): a key pressed in
#: a game; a Digimon's normal attack leaving (Building Smash's shot: 1.mp4
#: at 37.4 s), and its critical (owner, round 13: the two had been reversed)
KEY_SOUND = "ic_menu"
SHOT_SOUND = "ic_shot"
CRIT_SOUND = "ic_crit"


class IC20Minigame(ICMinigame):
    """A minigame of the iC 20X's: it opens with the 20X's READY and START
    instead of the game's READY, and a game of stages runs CLEAR!, READY
    and START between them (``start_intro``)."""

    READY_MS = READY_20X_MS + START_20X_MS
    READY_SOUND = READY_20X_SOUND

    def __init__(self, ui_manager):
        super().__init__(ui_manager)
        self._start_sounded = False
        # START follows READY as a banner of its own here (ui/banners/ic.py:
        # the training READY cuts to START itself on its fourth beep)
        self.animated_sprite.ic_start_follows = True

    def update_alert_phase(self):
        if self._ready_started is None:
            self.animated_sprite.play_ic20_ready(READY_20X_MS / 1000)
        elif not self._start_sounded and self.ready_elapsed() >= READY_20X_MS:
            self._start_sounded = True
            runtime_globals.game_sound.play(START_20X_SOUND)
            self.animated_sprite.play_ic20_start(START_20X_MS / 1000)
        super().update_alert_phase()

    def draw_alert(self, surface):
        # READY and START fill the screen.
        self.animated_sprite.draw(surface)

    def start_intro(self, cleared):
        """Between stages: CLEAR! when *cleared*, then READY, then START;
        ``update_intro`` says when the next stage begins."""
        if cleared:
            runtime_globals.game_sound.play("ic_success")
            self.set_step("clear")
            self.animated_sprite.play_ic20_clear(CLEAR_20X_MS / 1000)
        else:
            self.intro_ready()

    def intro_ready(self):
        runtime_globals.game_sound.play(READY_20X_SOUND)
        self.set_step("ready")
        self.animated_sprite.play_ic20_ready(READY_20X_MS / 1000)

    def update_intro(self):
        """Advance CLEAR!, READY and START; True once START is over."""
        t = self.elapsed()
        if self.step == "clear" and t >= CLEAR_20X_MS:
            self.intro_ready()
        elif self.step == "ready" and t >= READY_20X_MS:
            runtime_globals.game_sound.play(START_20X_SOUND)
            self.set_step("start")
            self.animated_sprite.play_ic20_start(START_20X_MS / 1000)
        elif self.step == "start" and t >= START_20X_MS:
            self.animated_sprite.stop()
            return True
        return False
