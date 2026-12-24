#=====================================================================
# ClassicShuffleTraining (the Digital Monster Color's trainings, one at random)
#=====================================================================
"""
Classic Shuffle: the trainings of the Digital Monster line (DMOG, DMC, DMH),
one picked at random each play (owner, 2026-11-11: "it has a few minigames ...
we want to give the player one at random when he picks it"; "only a max score
is a win, otherwise its a loss").

The Digital Monster Color has a different training on each version. As the
owner's recordings show them (utilities/minigames/video/dmc_v1..v5, read
frame by frame; what is seen and what is inferred is with each play, in
ui.minigames.dmc_shadow and ui.minigames.dmc_power):

    Ver.1   the Digimon faces its mirror image and throws high or low; the
            image guards high or low; the attack gets through where the
            guard is not                                    (ShadowAim)
    Ver.2   "Power" over a bar that fills by itself again and again; A
            stops it; then the attack on a punching bag     (PowerSweep)
    Ver.3   "Pow 5" counting down to 0 over the bar; every press is a tick;
            then the attack on a brick wall                 (PowerMash)
    Ver.4   "Power" over 0% climbing to 100% again and again; A stops it;
            then the attack on a rock                       (PowerPercent)
    Ver.5   "Power" over the bar, as Ver.2's but slower; then the attack on
            a tree                                          (PowerSweep)

So five by their looks and four by their play: Ver.2 and Ver.5 share one
(the owner: "I believe 4 in total").

Every play: the base READY (the ``dmc`` set, which shows which training was
picked), the play, then the device's attack in our frame: the target stands
at the left on each Digimon's lane, every Digimon throws one attack at it
(the shared pieces: ``volley_shot``, the lanes, ``self.fx``), the hit, the
impact screen (the device's two pictures: it shows its skull burst here), and
what is left: the target broken, or standing. Ver.1 has no target: the attack
flies at the mirror image's guard and is stopped by it or passes it.

The result is the max or nothing: grade 3 (EXCELLENT, a trophy as the Dummy's
top grade gives) for a full bar, 100% or an attack that got through; grade 0
(BAD) for anything else. A play short of the max throws a weak attack that
falls short of the target (Training's rule for a Bad). The grade's number is
ours: the device only shows the Digimon happy or angry.

With Flashy Effects off: the device's screens, still (no press show, no
sparks, nothing flying off the target).
"""
import random

import pygame

from battle.attack_fx import look_of
from core import runtime_globals
import core.constants as constants
from models.animation import PetFrame
from training.training import Training
from ui.fx_settings import flashy
from ui.minigames import dmc_kit as kit
from ui.minigames.dmc_power import PowerMash, PowerPercent, PowerSweep
from ui.minigames.dmc_shadow import HIGH, LOW, ShadowAim
from ui.ui_manager import UIManager
from utils.pygame_utils import blit_with_cache
from utils.sprite_utils import slot_pos

#: The trainings by version: the play, and what the attack is thrown at
#: (assets/minigames/dmc: whole, and what the max leaves)
TRAININGS = {
    1: {"name": "shadow", "play": ShadowAim, "target": None},
    2: {"name": "bag", "play": lambda: PowerSweep(step_ms=50, top_steps=3), "target": ("bag", "bag_broken")},
    3: {"name": "wall", "play": PowerMash, "target": ("wall", "wall_rubble")},
    4: {"name": "rock", "play": PowerPercent, "target": ("rock", "rock_rubble")},
    5: {"name": "tree", "play": lambda: PowerSweep(step_ms=140, top_steps=1), "target": ("tree", "tree_stump")},
}
VERSIONS = tuple(sorted(TRAININGS))


class ClassicShuffleTraining(Training):

    #: Its own READY and results (ui/banners/dmc.py)
    BANNERS = "dmc"
    BACKDROP_PHASES = ("charge", "wait_attack", "attack_move", "impact", "result")
    #: The version every play takes (None: one at random); a test or a
    #: preview sets it, or passes ``version`` to the constructor
    VERSION = None
    #: The stopped play stays this long before the attack (the device: 0.5 s
    #: on Ver.5, 0.7 s on Ver.2 and Ver.4, 0.6 s on Ver.3's 0)
    HOLD_MS = 600
    #: The target's left edge and its size (1x); one stands on each lane
    TARGET_X = 30
    TARGET_W, TARGET_H = 24, 48
    #: How long what is left of the target shows before the result's banner
    #: (frames at 30 a second; the device: 0.6 s)
    OUTCOME_FRAMES = 30
    #: The target rocking as it is hit (1x pixels a step)
    ROCK = (2, -2, 1, -1, 1, 0)
    #: Ver.1: the guard's place right of the mirror image (1x), how long a
    #: stopped attack stays on it and a passed one's hit shows (steps of 1/30
    #: s; the device: half a second each)
    GUARD_GAP = 6
    BLOCK_STEPS = 15
    PASS_STEPS = 15

    def make_backdrop(self):
        """Its own background (training only): the DMC's Ver.3 background,
        its clearing, in pixels (training.dmc_backdrops)."""
        stage = self.__dict__.get("_stage")
        if stage is None:
            from training.dmc_backdrops import Clearing
            stage = self._stage = Clearing().prepare()
        return stage

    def __init__(self, ui_manager: UIManager, version=None) -> None:
        super().__init__(ui_manager)
        self.make_backdrop()
        #: The training picked: the game's own random numbers
        self.version = version or self.VERSION or random.choice(VERSIONS)
        self.training = TRAININGS[self.version]
        # READY's signal (ui.banners.dmc.ReadyBanner)
        self.animated_sprite.dmc_version = self.version
        self.play = self.training["play"]()
        #: As the Dummy names its bar, for the tools
        self.minigame = self.play
        self.strength = 0
        self.bar_timer = 0
        #: Ver.1: where the mirror image guards (None: the game's random
        #: numbers pick as the attack is thrown; a test sets it)
        self.guard = None
        self._thrown = False
        self._clash = None              # Ver.1: the step the attack met the guard
        self._struck = None             # Ver.1: the step it reached the image
        self._flipped = {}
        self._shot_start = {}
        self._shot_lanes = []
        self.attack_phase = 1
        self.flash_frame = 0
        self.attack_positions = []

    # ------------------------------------------------------------ the play
    @property
    def shadow(self):
        """Whether this is Ver.1's training (no target)."""
        return self.training["target"] is None

    @property
    def won(self):
        """The max: a full bar, 100%, or an attack past the guard."""
        if self.shadow:
            return self._thrown and self.play.aim != self.guard
        return bool(self.play.won)

    def update_charge_phase(self):
        play = self.play
        play.update()
        if not self.shadow:
            self.strength = play.strength
        if not play.done:
            return
        hold = 0 if self.shadow else self.HOLD_MS
        if pygame.time.get_ticks() - play.done_at >= hold:
            self.phase = "wait_attack"
            self.frame_counter = 0
            self.prepare_attacks()

    def handle_event(self, event):
        """The play's presses (A and B: Training.handle_input; Ver.1 also
        reads UP and DOWN)."""
        if self.phase == "charge":
            self.play.handle_event(event)

    def get_attack_count(self):
        """The 0-3 grade: the max is EXCELLENT, anything else BAD."""
        return 3 if self.won else 0

    def check_victory(self):
        return self.won

    def check_and_award_trophies(self):
        """A trophy for the max, as the Dummy's full bar gives."""
        if self.won:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Classic Shuffle max reached! Trophy awarded.")

    # ------------------------------------------------------------ the attack
    def prepare_attacks(self):
        """Queue every Digimon's one attack. At a target: Training's volley
        shot for the grade (a critical for the max; a Bad's weak one falls
        short). Ver.1: its ordinary attack on the half of its lane the
        player chose, and the guard is decided."""
        s = runtime_globals.UI_SCALE
        self.attack_waves = []
        self.attack_positions = []
        self._shot_start = {}
        self._shot_lanes = []
        self.attack_phase = 1
        self._clash = self._struck = None
        if self.shadow:
            if self.play.timed_out:
                self.guard = self.play.aim              # nobody played: it is stopped
            elif self.guard is None:
                self.guard = random.choice((HIGH, LOW))
            self._thrown = True
        grade = self.get_attack_count()
        self.volley_fizzles = (not self.shadow) and grade <= 0
        for i, pet in enumerate(self.pets):
            if self.shadow:
                sprite = self.get_attack_sprite(pet, getattr(pet, "atk_main", 0))
                centre = self.half_y(i, self.play.aim)
            else:
                sprite = self.volley_shot(pet, grade)
                centre = self.lane_y(i)
            if sprite is None:
                continue
            x = self.pet_slot(i)[0] - sprite.get_width() + int(6 * s)
            self._shot_start[len(self.attack_positions)] = x
            self._shot_lanes.append(i)
            self.attack_positions.append((sprite, (x, centre - sprite.get_height() // 2)))

    def half_y(self, i, half):
        """The middle of the upper or the lower half of Digimon *i*'s lane
        (the device's screen is two attacks tall)."""
        quarter = runtime_globals.OPTION_ICON_SIZE // 4
        return self.lane_y(i) + (-quarter if half == HIGH else quarter)

    def _target_edge(self):
        """Where an attack lands: the target's right side (screen pixels)."""
        return int((self.TARGET_X + self.TARGET_W) * runtime_globals.UI_SCALE)

    def move_attacks(self):
        if self.shadow:
            self._move_shadow_attack()
            return
        speed = self._shot_speed()
        s = runtime_globals.UI_SCALE
        edge = self._target_edge()
        if self.volley_fizzles:
            # A play short of the max: the attack slows and sinks, and goes
            # out in a puff short of the target; no hit, no impact screen
            reach = edge + int(self.FIZZLE_SHORT * s)
            sunk = []
            for n, (sprite, (x, y)) in enumerate(self.attack_positions):
                start = self._shot_start.get(n, x)
                near = max(0.0, min(1.0, (start - x) / max(1.0, start - reach)))
                sunk.append((sprite, (x - speed * (1.0 - 0.55 * near), y + speed * 0.5 * near * near)))
            self.attack_positions = sunk
            if any(x <= reach for _sprite, (x, _y) in sunk):
                for sprite, (x, y) in sunk:
                    self.fx.smoke(int(x) + sprite.get_width() // 2, int(y) + sprite.get_height() // 2, 4)
                self.attack_positions = []
                self.phase = "result"
                self.frame_counter = 0
            return
        self.attack_positions = [(sprite, (x - speed, y)) for sprite, (x, y) in self.attack_positions]
        if any(x <= edge for _sprite, (x, _y) in self.attack_positions):
            runtime_globals.game_sound.play("attack_hit")
            self.on_hit()
            self.phase = "impact"
            self.flash_frame = 0

    # -- Ver.1
    def shadow_slot(self, i):
        """The mirror image of Digimon *i*: its place mirrored about the
        screen's middle."""
        x, y = self.pet_slot(i)
        return runtime_globals.SCREEN_WIDTH - x - runtime_globals.OPTION_ICON_SIZE, y

    def guard_x(self, i):
        """The left edge of the guard in front of image *i*."""
        s = runtime_globals.UI_SCALE
        return self.shadow_slot(i)[0] + runtime_globals.OPTION_ICON_SIZE + int(self.GUARD_GAP * s)

    def _move_shadow_attack(self):
        tick = self.fx.tick
        s = runtime_globals.UI_SCALE
        if self._clash is not None:
            if tick - self._clash >= self.BLOCK_STEPS:
                self._to_result()
            return
        if self._struck is not None:
            if tick - self._struck >= self.PASS_STEPS:
                self._to_result()
            return
        speed = self._shot_speed()
        self.attack_positions = [(sprite, (x - speed, y)) for sprite, (x, y) in self.attack_positions]
        if not self.attack_positions:
            self._to_result()
            return
        orb_w = int(24 * s)
        if self.play.aim == self.guard:
            # Stopped by the guard: the attack stays on it, as the device shows
            stops = [self.guard_x(i) + orb_w for i in self._shot_lanes]
            if any(x <= stop for (_sprite, (x, _y)), stop in zip(self.attack_positions, stops)):
                self.attack_positions = [(sprite, (stop, y))
                                         for (sprite, (_x, y)), stop in zip(self.attack_positions, stops)]
                self._clash = tick
                if flashy():
                    for (sprite, (x, y)) in self.attack_positions:
                        self.fx.sparkle(int(x), int(y) + sprite.get_height() // 2, 5, (214, 226, 240))
            return
        # Past the guard: it reaches the image
        size = runtime_globals.OPTION_ICON_SIZE
        marks = [self.shadow_slot(i)[0] + size - int(10 * s) for i in self._shot_lanes]
        if any(x <= mark for (_sprite, (x, _y)), mark in zip(self.attack_positions, marks)):
            runtime_globals.game_sound.play("attack_hit")
            if flashy():
                for (sprite, (x, y)) in self.attack_positions:
                    self.fx.hit(int(x) + int(4 * s), int(y) + sprite.get_height() // 2, 1,
                                look=look_of(sprite))
            self.attack_positions = []
            self._struck = tick

    def _to_result(self):
        self.attack_positions = []
        self.phase = "result"
        self.frame_counter = 0

    # ------------------------------------------------------------ drawing
    def target_place(self, lane):
        """The top-left corner of *lane*'s target."""
        s = runtime_globals.UI_SCALE
        return int(self.TARGET_X * s), self.lane_y(lane) - int(self.TARGET_H * s) // 2

    def draw_targets(self, surface, broken=False, rock=None, lit=False):
        """A target on each Digimon's lane: whole, or what the max leaves;
        *rock*: the step of its rocking; *lit*: struck this moment."""
        whole, left = self.training["target"]
        picture = kit.art(left if broken else whole)
        self._volley_target = kit.art(whole)
        if lit:
            picture = self._lit(picture)
        s = runtime_globals.UI_SCALE
        shift = int(self.ROCK[rock] * s) if rock is not None and 0 <= rock < len(self.ROCK) else 0
        for lane in range(max(1, len(self.pets))):
            x, y = self.target_place(lane)
            self.fx.shadow(surface, x + picture.get_width() // 2, y + picture.get_height() + int(s),
                           int(picture.get_width() * 0.9))
            blit_with_cache(surface, picture, (x + shift, y))

    def _mirrored(self, pet, frame):
        """*pet*'s sprite of *frame* facing the other way (made once)."""
        sprite = self._pet_sprite_cache.get(pet, {}).get(frame) \
            or self._pet_sprite_cache.get(pet, {}).get(PetFrame.IDLE1)
        if sprite is None:
            return None
        entry = self._flipped.get((pet, frame))
        if entry is None or entry[0] is not sprite:
            entry = self._flipped[(pet, frame)] = (sprite, pygame.transform.flip(sprite, True, False))
        return entry[1]

    def draw_shadows(self, surface, frame=PetFrame.IDLE1, guards=False):
        """Ver.1's mirror images, facing the Digimon (after ``draw_pets``,
        which makes the sprites); *guards*: with the guard each puts up."""
        if not self._pet_sprite_cache:
            return
        s = runtime_globals.UI_SCALE
        size = self._pet_sprite_size
        off = self._pet_slot_offset
        tick = self.fx.tick
        since = tick - self._struck if self._struck is not None else None
        orb = kit.art("orb") if guards else None
        for i, pet in enumerate(self.pets):
            x, y = self.shadow_slot(i)
            shown = frame
            if frame == PetFrame.IDLE1 and ((tick + 5 * i + 7) // 15) % 2:
                shown = PetFrame.IDLE2
            sprite = self._mirrored(pet, shown)
            if sprite is None:
                continue
            if since is not None and flashy() and since < len(self.ROCK):
                x -= int(abs(self.ROCK[since]) * s)             # struck: knocked back
            self.fx.shadow(surface, x + off + size // 2, y + off + size + int(s), int(size * 0.6))
            blit_with_cache(surface, sprite, slot_pos(sprite, (x + off, y + off), (size, size)))
            if orb is not None:
                surface.blit(orb, (self.guard_x(i), self.half_y(i, self.guard) - orb.get_height() // 2))

    def draw_charge(self, surface):
        self.draw_pets(surface)
        if self.shadow:
            self.draw_shadows(surface)
        self.play.draw(surface)

    def draw_attack_ready(self, surface):
        if not self.shadow:
            self.draw_targets(surface)
        self.draw_pets(surface, PetFrame.IDLE1)
        if self.shadow:
            self.draw_shadows(surface)

    def draw_attack_move(self, surface):
        if not self.shadow:
            struck = self.phase == "impact"
            lit = struck and flashy() and self.flash_frame < int(2 * (constants.FRAME_RATE / 30))
            rock = self.flash_frame * 30 // max(1, constants.FRAME_RATE) if (struck and flashy()) else None
            self.draw_targets(surface, rock=rock, lit=lit)
        if self._wave_in_prep:
            self.draw_pets(surface)
            if self.shadow:
                self.draw_shadows(surface)
            return
        early = self.frame_counter < int(10 * (constants.FRAME_RATE / 30))
        frame = PetFrame.ATK2 if early else PetFrame.ATK1
        self.draw_pets(surface, frame)
        if self.shadow:
            # The image takes the Digimon's pose and puts its guard up
            self.draw_shadows(surface, frame, guards=True)
        for sprite, (x, y) in self.attack_positions:
            self.draw_shot(surface, sprite, x, y)

    def draw_impact(self, screen):
        super().draw_impact(screen)
        # The impact screen's pictures can end before the phase does (their
        # time is the clock's, the phase's is counted in frames): the scene
        # then, not the bare background
        if (self.flash_frame >= self._hit_hold_frames() and self._impact_anim_started
                and not self.animated_sprite.is_animation_playing()):
            self.draw_attack_ready(screen)

    def outcome_showing(self):
        """Whether the result still shows what is left of the target (not
        yet its banner). Ver.1 has none."""
        return (not self.shadow) and self.frame_counter < int(self.OUTCOME_FRAMES * (constants.FRAME_RATE / 30))

    def draw_outcome(self, surface):
        """What the attack left: the target broken (with Flashy Effects its
        pieces fly as the result begins, in its own colours, no flash) or
        standing (it rocks once)."""
        won = self.won
        step = self.frame_counter * 30 // max(1, constants.FRAME_RATE)
        flair = flashy()
        if won and flair and not self.__dict__.get("_broke"):
            self._broke = True
            from training.training import palette_of
            colors = palette_of(kit.art(self.training["target"][0])) or ((255, 255, 255), (150, 120, 90))
            s = runtime_globals.UI_SCALE
            for lane in range(max(1, len(self.pets))):
                x, y = self.target_place(lane)
                self.fx.shatter(x + int(self.TARGET_W * s) // 2, y + int(self.TARGET_H * s) // 2, colors, 12)
        self.draw_targets(surface, broken=won, rock=step if (flair and not won) else None)
        self.draw_pets(surface, PetFrame.IDLE1)

    def draw_result(self, surface):
        if self.outcome_showing():
            self.draw_outcome(surface)
            return
        # The banner of the grade the training pays: EXCELLENT for the max,
        # BAD for anything else. Played once.
        if not getattr(self, "_banner_started", False):
            self._banner_started = True
            self.play_grade_banner(self.get_attack_count())
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)
        if self.won:
            self.draw_trophy_notification(surface)
