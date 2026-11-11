#=====================================================================
# Mogera Training - Multi-phase training with counter, charge, and attack phases
#=====================================================================

import random
import pygame

from core import runtime_globals
from models.animation import PetFrame
from training.training import Training
from ui.fx_settings import flashy
from ui.ui_manager import UIManager
from battle import combat_constants
import core.constants as constants
from ui import pixel_art
from ui.minigames.head_charge import _canvas, _finish, _keyed
from ui.minigames.mogera_counter import HAZARD, MogeraCounter
from ui.minigames.dummy_charge import DummyCharge
from utils.asset_utils import image_load

#: The device's M.O.G.E.R.A. (shaded, assets/minigames/mogera; the originals,
#: at 3x, are in utilities/DMGZ/originals/mogera)
ART = "assets/minigames/mogera/mogera{}.png"
#: Its drop from the sky (seconds into its coming), the WARNING stripes'
#: time on screen and each of their states (0.25 s: flash safety)
DROP_FROM, DROP_TO, WARNING_UNTIL, WARNING_BLINK = 0.15, 0.6, 1.0, 0.25
#: Phase 2 on one screen (owner, 2026-11-08: M.O.G.E.R.A. vanished for the
#: attacks, the shots crossed screens, then it came back being hit -- "it
#: makes no sense"): it stands at the left, this many 1x pixels in and this
#: tall, from its coming to its end; the pets' shots fly straight at it and
#: land this deep into its picture
MOGERA_X, MOGERA_H, HIT_DEPTH = 6, 96, 70
#: The volley's outcome, on it (seconds into the impact phase). Destroyed:
#: explosions going off over it one after another (where, as fractions of
#: its picture, and when), then the last, which wrecks it
BOOMS = ((0.35, 0.3, 0.15), (0.7, 0.5, 0.32), (0.45, 0.7, 0.49), (0.6, 0.2, 0.66), (0.3, 0.55, 0.83),
         (0.55, 0.45, 1.0))
WRECK_AT = 1.15
#: Struck: knocked back (1x pixels a step, away from the pets) and lit (steps)
KNOCK = (-4, -6, -5, -3, -2, -1)
LIT_STEPS = 3


class MogeraTraining(Training):
    """
    Mogera training mode with multiple phases:
    1. Counter phase - counter 5 attacks
    2. Mogera appear phase
    3. Charge phase - build up strength (bar difficulty based on phase 1)
    4. Attack phase - pets attack
    5. Result phase - show Mogera damaged or destroyed

    READY and the results are the DMGZ set (ours, in the device's screens'
    motifs: the DMGZ has none for this training), played through
    ``animated_sprite``.

    Against the recording (dmgz_mogera, 15:39-16:01; owner, 2026-11-11: "our
    implementation is also really good as is"), what the device does and ours
    does not, all of it left as it is: no READY (Godzilla walks to the right
    edge and the first shot comes); M.O.G.E.R.A. shown alone for 1.5 s, then
    gone while the charge is made (the Digimon, the alert mark, the arrows
    stacking for about 4 s: ours keeps it in one scene, owner 2026-11-08,
    and holds the bar BAR_HOLD_TIME_MS, 2.5 s); the Digimon's shots cross to
    M.O.G.E.R.A.'s screen, the device's hit pictures play 0.75 s, then the
    wreck (ours: the outcome on it, no impact screen, owner 2026-11-08).
    """

    #: B leaves from the counter, M.O.G.E.R.A.'s coming and the charge
    PLAY_PHASES = ("counter", "mogera_appear", "charge")
    #: Its own READY and results
    BANNERS = "dmgz"
    BACKDROP_PHASES = ("counter", "mogera_appear", "charge", "wait_attack", "attack_move", "impact", "result")

    def make_backdrop(self):
        """Its own background (training only): the DMGZ's harbour, a
        quay by a seaside city (training.dm20_dmgz_backdrops)."""
        stage = self.__dict__.get("_stage")
        if stage is None:
            from training.dm20_dmgz_backdrops import Harbour
            stage = self._stage = Harbour().prepare()
        return stage

    def __init__(self, ui_manager: UIManager) -> None:
        super().__init__(ui_manager)
        # Its background painted now, with the rest of the loading, not on
        # the play's first frame (a Pi takes a moment)
        self.make_backdrop()

        # Select a random pet for phase 1
        self.counter_pet = random.choice(self.pets)

        # Phase 1: Counter minigame (will be created when entering counter phase)
        self.counter_game = None

        # Phase 3: Charge minigame (initialized after counter phase)
        self.charge_game = None
        self.bar_level = 14  # Will be adjusted based on counter results

        # Phase tracking
        self.current_phase = 1
        self.phase = "alert"  # Start with alert, then counter, mogera_appear, charge, wait_attack, attack_move, impact, result
        self.mogera_frame_counter = 0
        self.mogera_appear_duration = int(60 * (constants.FRAME_RATE / 30))  # 2 seconds

        # M.O.G.E.R.A. at a whole scale of its 16x16 art, MOGERA_H tall (96
        # px at 240: it fits left of the charge bar), the same through all of
        # phase 2; drawn from the keyed pictures
        sprite_scale = runtime_globals.UI_SCALE
        self._k = max(1, int(MOGERA_H * sprite_scale) // 16)
        frames = []
        for n in (1, 2, 3):
            try:
                art = image_load(ART.format(n)).convert_alpha()
                frames.append(pixel_art.upscale(art, self._k))
            except (OSError, pygame.error):
                placeholder = pygame.Surface((int(60 * sprite_scale), int(120 * sprite_scale)))
                placeholder.fill((100, 100, 100))
                frames.append(placeholder)
                runtime_globals.game_console.log("[MogeraTraining] Mogera sprites not found, using placeholders")
        self.mogera1, self.mogera2, self.mogera3 = frames
        self._keyed_mogera = [_keyed(f) for f in frames]
        #: The shots' flights: (start x, start y, the height they close on)
        self._paths = []
        #: The outcome's one-off moments already set off
        self._moments = set()

        # Attack phase state
        self.attack_positions = []
        self.attack_phase = 1
        self.flash_frame = 0
        self.bar_timer = 0

        # Results
        self.countered_count = 0
        self.strength = 0
        self._landed = False
        self._banner_started = False
        self._warning = None

    def update(self):
        """Update the current phase"""
        # Always update animated sprite
        self.animated_sprite.update()

        if self.phase == "alert":
            # Call parent's alert phase update to handle sound and timing
            self.update_alert_phase()
            # Override the phase transition to go to counter instead of charge
            if self.phase == "charge":  # Parent set it to charge
                self.phase = "counter"
                self.frame_counter = 0
                # Create counter game now that pet sprites are loaded
                self.counter_game = MogeraCounter(self.ui_manager, self.counter_pet, fx=self.fx)
                runtime_globals.game_console.log("[MogeraTraining] Starting counter phase")
        elif self.phase == "counter":
            if self.counter_game:
                self.counter_game.update()
            if self.counter_game and self.counter_game.is_complete():
                self.counter_game.release()
                self.countered_count = self.counter_game.get_countered_count()

                # Check if player countered at least 3 attacks
                if self.countered_count < 3:
                    # Failed - go directly to result with BAD
                    self.strength = 0
                    self.phase = "result"
                    self.frame_counter = 0
                else:
                    # Success - proceed to mogera appear phase
                    self.current_phase = 2
                    self.phase = "mogera_appear"
                    self.mogera_frame_counter = 0
                    self.frame_counter = 0

        elif self.phase == "mogera_appear":
            self.mogera_frame_counter += 1
            if self.mogera_frame_counter >= self.mogera_appear_duration:
                self._start_charge_phase()

        elif self.phase == "charge":
            self.charge_game.update()
            # Manually check if hold time exceeded (charge game doesn't track this)
            if pygame.time.get_ticks() - self.bar_timer > combat_constants.BAR_HOLD_TIME_MS:
                self.strength = self.charge_game.strength
                self.phase = "wait_attack"
                self.frame_counter = 0
                self.prepare_attacks()

        elif self.phase == "wait_attack":
            self.update_wait_attack_phase()

        elif self.phase == "attack_move":
            self.update_attack_move_phase()

        elif self.phase == "impact":
            self.update_impact_phase()

        elif self.phase == "result":
            self.update_result_phase()

        elif self.phase == "currency":
            self.update_currency_phase()

        self.frame_counter += 1

    def cancel(self):
        """B or EXIT (Training.cancel); leaving the counter takes its
        on-screen arrows out of the scene."""
        super().cancel()
        if self.phase == "exit" and self.counter_game:
            self.counter_game.release()

    def _start_charge_phase(self):
        """Initialize charge phase based on counter results"""
        # Adjust bar difficulty: 3 counters = hardest (14), 5 counters = easiest (10)
        # Bar level is how many presses needed to reach max
        if self.countered_count == 5:
            self.bar_level = 4
        elif self.countered_count == 4:
            self.bar_level = 2
        else:  # 3 counters
            self.bar_level = 0

        self.phase2_reached = True

        self.charge_game = DummyCharge(self.ui_manager)
        self.charge_game.strength = self.bar_level

        self.current_phase = 3
        self.phase = "charge"
        self.bar_timer = pygame.time.get_ticks()
        self.frame_counter = 0

    def check_victory(self):
        """M.O.G.E.R.A. destroyed: Phase 1 cleared and the meter built."""
        return self.phase2_reached and self.strength >= 7

    def check_and_award_trophies(self):
        """Award trophy if strength reaches maximum (14) and perfect counter"""
        if self.strength == 14 and self.countered_count == 5:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Mogera training perfect score! Trophy awarded.")

    def draw(self, surface):
        """Draw the current phase"""
        self.draw_backdrop(surface)
        if self.phase == "alert":
            self.draw_alert(surface)
        elif self.phase == "counter":
            self.counter_game.draw(surface)
        elif self.phase == "mogera_appear":
            self.draw_mogera_appear(surface)
        elif self.phase == "charge":
            self.draw_charge(surface)
        elif self.phase == "wait_attack":
            self.draw_attack_ready(surface)
        elif self.phase == "attack_move":
            self.draw_attack_move(surface)
        elif self.phase == "impact":
            self.draw_impact(surface)
        elif self.phase == "result":
            self.draw_result(surface)
        elif self.phase == "currency":
            self.draw_currency(surface)
        self.draw_fx(surface)

    # ------------------------------------------------------------ M.O.G.E.R.A.
    def _mogera_place(self, picture):
        x = int(MOGERA_X * runtime_globals.UI_SCALE)
        y = runtime_globals.SCREEN_HEIGHT // 2 - picture.get_height() // 2
        return x, y

    def _draw_mogera(self, surface, index=None, dx=0, dy=0, lit=False):
        """M.O.G.E.R.A. standing in its place, on its shadow: its two
        frames in turn every half second (or frame *index*), moved *dx*,
        *dy*, lit up when struck."""
        if index is None:
            index = (pygame.time.get_ticks() // 500) % 2
        picture = self._keyed_mogera[index]
        x, y = self._mogera_place(picture)
        self.fx.shadow(surface, x + picture.get_width() // 2, y + picture.get_height() + int(runtime_globals.UI_SCALE),
                       int(picture.get_width() * 0.7))
        if lit:
            picture = self._lit(picture)
        surface.blit(picture, (x + dx, y + dy))

    def _warning_strip(self):
        """WARNING's black and yellow, across the screen (1x, cached)."""
        s = max(1, int(runtime_globals.UI_SCALE))
        key = (runtime_globals.SCREEN_WIDTH, s)
        if self._warning is None or self._warning[0] != key:
            w = runtime_globals.SCREEN_WIDTH // s
            out = _canvas(w, 10)
            out.fill((0, 0, 0))
            for y in range(1, 9):
                for x in range(-10, w, 12):
                    out.fill(HAZARD, (x + y, y, 6, 1))
            self._warning = (key, _finish(out, s))
        return self._warning[1]

    def draw_mogera_appear(self, surface):
        """M.O.G.E.R.A. comes: WARNING's stripes flash at the top and the
        bottom, it drops from the sky and lands with a shake and dust, then
        stands alternating its two frames; the pets wait on the right."""
        t = self.mogera_frame_counter / max(1, constants.FRAME_RATE)
        self.draw_pets(surface, PetFrame.IDLE1)
        # Flashy Effects off: as on the device (dmgz_mogera, 15:48.75), it is
        # simply there, its two frames in turn: no stripes, no drop, no
        # shake or dust
        flair = flashy()
        if flair and t < WARNING_UNTIL and int(t / WARNING_BLINK) % 2 == 0:
            strip = self._warning_strip()
            s = max(1, int(runtime_globals.UI_SCALE))
            surface.blit(strip, (0, 24 * s))
            surface.blit(strip, (0, runtime_globals.SCREEN_HEIGHT - strip.get_height() - 4 * s))
        # Alternate sprites every half second
        frame_toggle = int((constants.FRAME_RATE / 2))
        index = 0 if (self.mogera_frame_counter // frame_toggle) % 2 == 0 else 1
        picture = self._keyed_mogera[index]
        x, y = self._mogera_place(picture)
        if not flair:
            self._landed = True
        elif t < DROP_FROM:
            return
        elif t < DROP_TO:
            k = (t - DROP_FROM) / (DROP_TO - DROP_FROM)
            y = int(y - (y + picture.get_height()) * (1 - k * k))
        elif not self._landed:
            self._landed = True
            self.fx.shake(5, 10)
            feet = y + picture.get_height()
            for dx in (0.2, 0.5, 0.8):
                self.fx.sparkle(x + int(picture.get_width() * dx), feet, 5, (150, 150, 160))
        if t >= DROP_TO or not flair:
            self.fx.shadow(surface, x + picture.get_width() // 2, y + picture.get_height() + int(runtime_globals.UI_SCALE),
                           int(picture.get_width() * 0.7))
        surface.blit(picture, (x, y))

    def draw_charge(self, surface):
        """The charge: M.O.G.E.R.A. where it landed, the bar, the pets."""
        self._draw_mogera(surface)
        self.charge_game.draw(surface)
        self.draw_pets(surface)

    def draw_attack_ready(self, surface):
        """20-frame idle pause; per-wave prep handles the actual pre-shot anim."""
        self._draw_mogera(surface)
        self.draw_pets(surface, PetFrame.IDLE1)

    def handle_event(self, event):
        """The counter's lanes and the charge's presses go to their
        minigames (A and B: Training.handle_input; "Canceling out of
        training before M.O.G.E.R.A. has been attacked will not reward
        anything", the DMGZ manual: B in either leaves). Nothing reaches the
        scene's UIManager: a key there moved the focus to the EXIT button and
        A then pressed it."""
        if self.phase == "counter":
            if self.counter_game:
                self.counter_game.handle_event(event)
        elif self.phase == "charge":
            self.charge_game.handle_event(event)

    def move_attacks(self):
        """The volley flies straight at M.O.G.E.R.A., on this screen, the
        shots closing on its body as they go; the first to reach it lands
        (Training.on_hit) and its outcome plays (draw_impact)."""
        s = runtime_globals.UI_SCALE
        speed = self._shot_speed()
        hit_x = int((MOGERA_X + HIT_DEPTH) * s)
        moved = []
        for (sprite, (x, _y)), (x0, y0, ty) in zip(self.attack_positions, self._paths):
            x -= speed
            k = max(0.0, min(1.0, (x0 - x) / max(1, x0 - hit_x)))
            moved.append((sprite, (x, y0 + (ty - y0) * k * (2 - k))))
        self.attack_positions = moved
        if any(x <= hit_x for _sprite, (x, _y) in moved):
            runtime_globals.game_sound.play("attack_hit")
            self.on_hit()
            self.phase = "impact"
            self.flash_frame = 0

    def draw_attack_move(self, surface):
        """The pets winding up (Training.draw_pets), then throwing (ATK2,
        ATK1) as the shots fly at M.O.G.E.R.A."""
        self._draw_mogera(surface)
        if self._wave_in_prep:
            self.draw_pets(surface)
            return
        early = self.frame_counter < int(10 * (constants.FRAME_RATE / 30))
        self.draw_pets(surface, PetFrame.ATK2 if early else PetFrame.ATK1)
        for sprite, (x, y) in self.attack_positions:
            self.draw_shot(surface, sprite, x, y)

    def draw_impact(self, surface):
        """The volley's outcome, on M.O.G.E.R.A. itself (no impact screen:
        the hit plays where it lands). Struck, it is knocked back and lights
        up once. Destroyed: explosions (fire and smoke, no white) go off
        over it one after another, the last wrecks it, the wreck sinks and
        smoulders, the pets cheer. Still standing: it reels, frames in turn,
        smoke rising from a dent, then stands again."""
        fps = max(1, constants.FRAME_RATE)
        t = self.flash_frame / fps
        step = int(t * 30)
        s = runtime_globals.UI_SCALE
        flair = flashy()
        dx = int(KNOCK[step] * s) if (step < len(KNOCK) and flair) else 0
        lit = step < LIT_STEPS and flair
        picture = self._keyed_mogera[0]
        x, y = self._mogera_place(picture)
        w, h = picture.get_width(), picture.get_height()
        moments = self._moments
        if self.strength >= 7:
            if t < WRECK_AT:
                for i, (fx_, fy, at) in enumerate(BOOMS):
                    if t >= at and i not in moments:
                        moments.add(i)
                        self.fx.explode(x + int(w * fx_), y + int(h * fy), 1 + i % 2)
                if t > 0.15 and flair:
                    dx += int(s) * (1 if step % 2 else -1)         # shaking as it goes up
                self._draw_mogera(surface, 0, dx, 0, lit)
                self.draw_pets(surface, PetFrame.IDLE1)
                return
            if "wreck" not in moments:
                moments.add("wreck")
                self.fx.explode(x + w // 2, y + h // 2, 3)
                self.fx.shake(6, 12)
            since = t - WRECK_AT
            puff = int(since / 0.3)
            if ("smoke", puff) not in moments:
                moments.add(("smoke", puff))
                self.fx.smoke(x + w // 2, y + h // 3, 3)
            sink = min(4, int(since * 20)) if flair else 4      # the wreck settles (or is simply there)
            self._draw_mogera(surface, 2, 0, int(sink * s))
            cheer = PetFrame.HAPPY if int(since / 0.27) % 2 == 0 else PetFrame.IDLE1
            self.draw_pets(surface, cheer)
            return
        if "dent" not in moments and t >= 0.1:
            moments.add("dent")
            self.fx.explode(x + int(w * 0.6), y + int(h * 0.45), 1)
        for at in (0.5, 0.9, 1.3):
            if t >= at and ("smoke", at) not in moments:
                moments.add(("smoke", at))
                self.fx.smoke(x + int(w * 0.6), y + int(h * 0.4), 2)
        index = int(t / 0.25) % 2 if t < 1.0 else None             # reeling, then standing again
        self._draw_mogera(surface, index, dx, 0, lit)
        self.draw_pets(surface, PetFrame.IDLE1)

    def draw_result(self, surface):
        """Draw the result phase"""
        # If player failed counter phase (< 3 counters), skip directly to BAD animation
        if self.countered_count < 3:
            if not self._banner_started:
                self._banner_started = True
                self.play_grade_banner(0)
            if self.animated_sprite.is_animation_playing():
                self.animated_sprite.draw(surface)
            return
        # The banner of the grade paid (get_attack_count, the DMGZ manual):
        # a surviving M.O.G.E.R.A. is GOOD (it read BAD), a destroyed one
        # EXCELLENT (7-13 read GREAT). Played once, as soon as the outcome
        # (draw_impact) has played on M.O.G.E.R.A.
        if not self._banner_started:
            self._banner_started = True
            self.play_grade_banner(self.get_attack_count())
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)

        # Trophy notification on perfect score
        if self.strength >= 14 and self.countered_count == 5:
            self.draw_trophy_notification(surface)

    def prepare_attacks(self):
        attack_count = self.get_attack_count()
        targets = self.pets
        total_pets = len(targets)
        if total_pets == 0:
            return

        s = runtime_globals.UI_SCALE
        # Training.prepare_volley's shots (they all reach M.O.G.E.R.A.: it
        # takes them and stands, or is destroyed)
        self.prepare_volley(attack_count, fizzle=False)
        # Each shot closes on M.O.G.E.R.A.'s body, the party's spread round
        # its middle
        n = len(self.attack_positions)
        middle = runtime_globals.SCREEN_HEIGHT // 2
        self._paths = []
        for i, (sprite, (x, y)) in enumerate(self.attack_positions):
            ty = middle + int((i - (n - 1) / 2) * 10 * s) - sprite.get_height() // 2
            self._paths.append((x, y, ty))

    def get_attack_count(self):
        """The outcome, as the DMGZ manual gives it (owner, 2026-10-17: like
        the device). Failing the Anti-G phase pays nothing (Bad); clearing it
        earns Strength "whether or not you succeed" at M.O.G.E.R.A., so a
        surviving M.O.G.E.R.A. is a Good that is still a loss (DMGZ's phase-2
        G-Cells), and destroying it an Excellent. Phase 1 is cleared from 3
        counters of 5 (INFERENCE: the manual gives no number; the Color
        line's training wants 3 hits of 5)."""
        if not self.phase2_reached:
            return 0
        if self.strength < 7:
            return 1
        return 3
