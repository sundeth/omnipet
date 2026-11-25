"""
The Ver.20th's attack on the training wall, shared by its minigames that end
in one (the Dummy, Tag Training): ``WallAttack``, mixed into a Training.

As the device plays it (read frame by frame from a recording, 2026-11-10;
utilities/minigames/video/dm20_dummy_*.mp4, 1:06-1:13):

    the pet step    the Digimon throws ONE attack, the first of the pattern
                    the charge chose; it flies off the left of the screen
    the wall step   another screen: the wall at the left (Database DM20 #12),
                    and the pattern's FIVE attacks come in from the right in
                    a stream, about 0.4 s apart (ours half a second, so a
                    double shot's two sprites read apart from the next
                    attack's). From the first that lands
                    the wall's place shows the hit's two pictures in turn
                    (damage_1, damage_2; a quarter second each) for as long
                    as attacks keep landing; then what is left of the wall:
                    standing (a Bad), broken (#13, a Good) or rubble
                    (wall_3, a Great or better)

There is no impact screen (owner, 2026-11-10: "removal of the hit animation
and animate the wall being attack in the wall step"). Each Digimon has a wall
on its own lane (one Digimon: the device's screen); in the Dummy every Digimon
throws every attack, in Tag Training they take turns in the wall step
(``turns``), while the pet step's first attack is thrown by all of them
together (owner, 2026-11-24: "its weird to have only 1 pet to attack in the
first view, make all attack together, then the waves on the second view can
work as they do now").

The attacks are the Ver.20th's (``dm20_shot``): 1 a weak shot, 2 a strong one,
3 two weak, 4 two strong (which sprite is the weak one is the module's:
battle.sim.protocol_constants.weak_shot_field), 5 the tag battles' critical
(one sprite for every Digimon, assets/minigames/dm20/critical.png). Sizes as
everywhere in training (Training.shot, Training.critical).

With Flashy Effects off it is the device's: the wall gives way to the two
pictures while it is hit, nothing shakes and nothing flies off it. With them
on the wall stays under the hits and rocks, pieces of brick fly off it, and it
breaks down in its own colours at the end.
"""
import pygame

from battle.sim import protocol_constants
from core import runtime_globals
import core.constants as constants
from models.animation import PetFrame
from ui.fx_settings import flashy
from utils.asset_utils import image_load
from utils.module_utils import get_module
from utils.pygame_utils import blit_with_cache

ART = "assets/minigames/dm20/"
KEY = (255, 0, 255)
#: The wall's bricks, for the pieces that fly off it
BRICKS = ((240, 148, 100), (208, 104, 68), (166, 74, 56), (66, 40, 46))


def art(name):
    """A DM20 minigame picture (assets/minigames/dm20, three pixels a dot at
    240) at the screen's whole scale, colour-keyed; kept for the session a
    scale."""
    scale = max(1, int(runtime_globals.UI_SCALE))
    key = (name, scale)
    picture = _ART.get(key)
    if picture is None:
        source = image_load(ART + name + ".png").convert_alpha()
        w, h = source.get_size()
        picture = pygame.Surface((w, h))
        picture.fill(KEY)
        picture.blit(source, (0, 0))
        if scale > 1:
            picture = pygame.transform.scale(picture, (w * scale, h * scale))
        picture.set_colorkey(KEY, pygame.RLEACCEL)
        _ART[key] = picture
    return picture


_ART = {}


class WallAttack:
    """The pet step and the wall step (see the module docstring). A training
    calls ``prepare_wall_attack(pattern)`` when its charge ends and
    ``draw_wall_outcome`` at the start of its result."""

    #: The wall's left edge and its size (1x); a wall stands on each lane
    WALL_X = 30
    WALL_W, WALL_H = 24, 48
    #: Steps (30 a second) between one attack coming in and the next
    WAVE_GAP = 15
    #: Each of the hit's two pictures stays this long (0.27 s: the device's
    #: quarter second, and the flash rule's 0.2 s kept)
    DAMAGE_STEPS = 8
    #: A hit shows on its wall this long after it lands, and the walls stand
    #: this long after the last one before the result
    HIT_SHOW = 15
    WALL_TAIL = 12
    #: The wall rocking under a hit (1x pixels a step)
    ROCK = (2, -2, 1, -1, 1, 0)
    #: How long the wall's end shows before the result's banner (frames at
    #: 30 a second), and its breaking: (step, fraction of its height)
    OUTCOME_FRAMES = 30

    # ------------------------------------------------------------ the shots
    def dm20_critical(self):
        """The tag battles' critical: the one sprite every Digimon throws."""
        return art("critical")

    def dm20_shot(self, pet, value):
        """The picture of a Ver.20th attack *value* (1-5) thrown by *pet*."""
        if value >= 5:
            return self.critical(None, self.dm20_critical())
        main = self.get_attack_sprite(pet, getattr(pet, "atk_main", 0))
        if main is None:
            return None
        alt_id = getattr(pet, "atk_alt", 0) or 0
        alt = self.get_attack_sprite(pet, alt_id) if alt_id > 0 else None
        if alt is None:
            weak = strong = main
        else:
            module = get_module(getattr(pet, "module", None))
            field = protocol_constants.weak_shot_field(getattr(module, "battle_protocol", None), "DM20")
            weak, strong = (main, alt) if field == "atk_main" else (alt, main)
        return self.shot(weak if value % 2 else strong, 1 if value <= 2 else 2)

    def prepare_wall_attack(self, pattern, grade, turns=False):
        """Queue the attack for the charge's *pattern* (five values) and its
        0-3 *grade* (what is left of the wall). *turns*: in the wall step the
        Digimon take turns (Tag Training) rather than each throwing every
        attack; the pet step's first attack is every Digimon's either way."""
        s = runtime_globals.UI_SCALE
        pattern = [int(v) for v in list(pattern)[:5]] or [1]
        self.wall_pattern = pattern
        self.wall_state = 0 if grade <= 0 else (1 if grade == 1 else 2)
        pets = list(self.pets)
        count = max(1, len(pets))
        #: Who throws each of the five: every Digimon, or one in turn
        throwers = [([j % count] if turns else list(range(count))) for j in range(len(pattern))]
        self.acting_pets = None
        # The pet step: the first attack, every Digimon together
        self.attack_waves = []
        self.attack_positions = []
        x = runtime_globals.SCREEN_WIDTH - int(48 * s) - int(70 * s)
        for i in range(count):
            if i >= len(pets):
                continue
            sprite = self.dm20_shot(pets[i], pattern[0])
            if sprite is not None:
                self.attack_positions.append((sprite, (x, self.lane_y(i) - sprite.get_height() // 2)))
        # The wall step: all five, a wave after another
        self.wall_waves = []
        for value, lanes in zip(pattern, throwers):
            wave = []
            for i in lanes:
                if i >= len(pets):
                    continue
                sprite = self.dm20_shot(pets[i], value)
                if sprite is not None:
                    wave.append((sprite, i))
            self.wall_waves.append(wave)
        self.wall_shots = []            # [sprite, x, y, lane] flying in
        self.wall_next = 0              # the next wave to come in
        self.wall_start = None          # the wall step's first step
        self.wall_first_hit = {}        # lane -> the step its first hit landed
        self.wall_last_hit = {}         # lane -> the step its latest landed
        self.wall_done = None           # the step the last attack landed
        self.volley_fizzles = False
        self.attack_phase = 1

    # ------------------------------------------------------------ the steps
    def move_attacks(self):
        speed = self._shot_speed()
        if self.attack_phase == 1:
            flying = [(sprite, (x - speed, y)) for sprite, (x, y) in self.attack_positions]
            self.attack_positions = [shot for shot in flying if shot[1][0] + shot[0].get_width() > 0]
            if not self.attack_positions:
                self.attack_phase = 2
                self.acting_pets = None
                self.wall_start = self.fx.tick
            return
        self._move_wall_step(speed)

    def _wall_edge(self):
        """Where an attack lands: the wall's right side (screen pixels)."""
        return int((self.WALL_X + self.WALL_W) * runtime_globals.UI_SCALE)

    def _move_wall_step(self, speed):
        tick = self.fx.tick
        # The next wave comes in from the right edge
        while (self.wall_next < len(self.wall_waves)
               and tick - self.wall_start >= self.wall_next * self.WAVE_GAP):
            for sprite, lane in self.wall_waves[self.wall_next]:
                self.wall_shots.append([sprite, float(runtime_globals.SCREEN_WIDTH),
                                        self.lane_y(lane) - sprite.get_height() // 2, lane])
            self.wall_next += 1
        edge = self._wall_edge()
        flying, landed = [], []
        for shot in self.wall_shots:
            shot[1] -= speed
            (landed if shot[1] <= edge else flying).append(shot)
        self.wall_shots = flying
        if landed:
            runtime_globals.game_sound.play("attack_hit")
            for sprite, x, y, lane in landed:
                self.wall_first_hit.setdefault(lane, tick)
                self.wall_last_hit[lane] = tick
                self._wall_struck(sprite, lane, y + sprite.get_height() // 2)
        if self.wall_next >= len(self.wall_waves) and not self.wall_shots:
            if self.wall_done is None:
                self.wall_done = tick
            if tick - self.wall_done >= self.WALL_TAIL:
                self.phase = "result"
                self.frame_counter = 0

    def _wall_struck(self, sprite, lane, y):
        """An attack lands on *lane*'s wall: a few pieces of brick fly off it
        and a strong one shakes the screen a little (Flashy Effects)."""
        if not flashy():
            return
        power = self.shot_power(sprite)
        self.fx.shatter(self._wall_edge(), int(y), BRICKS, 2 + power)
        if power >= 2:
            self.fx.shake(1, 4)

    # ------------------------------------------------------------ drawing
    def wall_place(self, lane, picture=None):
        """The top-left corner of *lane*'s wall (or of *picture* centred on it)."""
        s = runtime_globals.UI_SCALE
        w, h = int(self.WALL_W * s), int(self.WALL_H * s)
        x, y = int(self.WALL_X * s), self.lane_y(lane) - h // 2
        if picture is not None:
            x += (w - picture.get_width()) // 2
            y += (h - picture.get_height()) // 2
        return x, y

    def _wall_lanes(self):
        return range(max(1, len(self.pets)))

    def draw_attack_move(self, surface):
        if self._wave_in_prep:
            self.draw_pets(surface)
            return
        if self.attack_phase == 1:
            early = self.frame_counter < int(10 * (constants.FRAME_RATE / 30))
            self.draw_pets(surface, PetFrame.ATK2 if early else PetFrame.ATK1)
            for sprite, (x, y) in self.attack_positions:
                self.draw_shot(surface, sprite, x, y)
            return
        self.draw_wall_step(surface)

    def draw_wall_step(self, surface):
        """The walls, the hits on them, the attacks coming in."""
        tick = self.fx.tick
        flair = flashy()
        wall = art("wall")
        s = runtime_globals.UI_SCALE
        for lane in self._wall_lanes():
            last = self.wall_last_hit.get(lane)
            since = tick - last if last is not None else None
            struck = since is not None and since < self.HIT_SHOW
            if not struck or flair:
                x, y = self.wall_place(lane)
                if struck and since < len(self.ROCK):
                    x += int(self.ROCK[since] * s)
                self.fx.shadow(surface, x + wall.get_width() // 2, y + wall.get_height() + int(s),
                               int(wall.get_width() * 0.9))
                blit_with_cache(surface, wall, (x, y))
            if struck:
                # The device's two pictures in turn, the small one first
                turn = ((tick - self.wall_first_hit[lane]) // self.DAMAGE_STEPS) % 2
                picture = art("damage_2" if turn else "damage_1")
                blit_with_cache(surface, picture, self.wall_place(lane, picture))
        for sprite, x, y, _lane in self.wall_shots:
            self.draw_shot(surface, sprite, x, y)

    def draw_wall_outcome(self, surface):
        """What the attack left, before the result's banner: the walls
        standing, broken or down to rubble. With Flashy Effects it breaks
        as the result begins, pieces in its own colours (no flash)."""
        state = getattr(self, "wall_state", 0)
        picture = art(("wall", "wall_broken", "wall_rubble")[state])
        s = runtime_globals.UI_SCALE
        step = self.frame_counter * 30 // max(1, constants.FRAME_RATE)
        flair = flashy()
        broke = self.__dict__.setdefault("_wall_broke", set())
        for lane in self._wall_lanes():
            x, y = self.wall_place(lane)
            if flair and state and lane not in broke:
                broke.add(lane)
                self.fx.shatter(x + picture.get_width() // 2, y + picture.get_height() // (3 if state == 1 else 2),
                                BRICKS, 8 if state == 1 else 14)
            if flair and not state:
                # Still standing: it rocks once and settles
                x += int((self.ROCK[step] if step < len(self.ROCK) else 0) * s)
            if state < 2:
                self.fx.shadow(surface, x + picture.get_width() // 2, y + picture.get_height() + int(s),
                               int(picture.get_width() * 0.9))
            blit_with_cache(surface, picture, (x, y))

    def wall_outcome_showing(self):
        """Whether the result is still showing the walls (not yet its banner)."""
        return self.frame_counter < int(self.OUTCOME_FRAMES * (constants.FRAME_RATE / 30))
