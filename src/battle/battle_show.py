"""
Battle Show - what a battle adds to its look with Gameplay > Flashy Effects
on (owner, 2026-11-11: "keep the current look if flashy animations is off,
otherwise, special frames should look like they do in training, we want hit
animations based on the attack sprite used ... the character shots work
like the training ones ... improve the impact and the ko display. We could
add the pseudo 3d view ... as long as it is not wildly distinct").

With the setting off every method here does nothing and the encounter draws
exactly what it drew before. With it on, over the same battle (the same log,
the same lanes, the same sprites, the player's own background):

    the columns   one Digimon under the other, as ever, each a few pixels
                  off the line (STAGGER) so they are not perfectly aligned,
                  and every Digimon on a shadow (the diagonal line-up tried
                  first was undone: "lets go back to have then one below
                  the others, we can do some slight x variations", owner,
                  2026-11-11)
    a shot        the attacker crouches, jumps back and lunges past its
                  place (the trainings' shape), a flash and sparks at its
                  front as the shot leaves, then its recoil
    a special     the trainings' cut-in: a band across the lane opening
                  round the SPECIAL frame, which slides in from off the
                  screen, glowing, lands with sparks and draws energy in;
                  an enemy's in its own colours, running the other way. A
                  Vital Bracelet card's is its portrait: battle.card_cut_in
    a critical    a gold rim round the shot, sparks twinkling on it
    a hit         the attack's own way of landing (attack_fx.look_of: fire,
                  thunder, water, nature, dark, blast, spark, in the
                  sprite's colours); the Digimon struck lights up and is
                  shoved back, and the HP it lost pops out of it (gold and
                  larger for a critical, red on ours)
    a miss        the Digimon hops aside, streaks of the shot rush past it
                  and MISS slides off after them
    a knock-out   the Digimon is thrown back, lands with two bounces and a
                  puff of dust, and stays there, dimmed and sunk, with dizzy
                  stars circling its head (no KO word: "maybe remove the
                  text, add some animation and a sprite effect instead",
                  owner, 2026-11-11). Its picture is never turned: a
                  quarter turn made a low, wide Digimon stand on its tail
    a win         sparks rising from the winners on the result screen

The camera shakes for criticals and knock-outs only: a battle's eight
Digimon hit each other all the time. Everything is drawn through
battle.attack_fx (colour keys with RLE, filled rectangles, pictures made
once): no per-pixel alpha is added to the frame beyond the sprites the
battle already drew. Positions are screen pixels.
"""
import math

import pygame

from battle import combat_constants
from battle.attack_fx import AttackFX, LOOK_STEPS, look_of
from core import constants, runtime_globals
from ui.fx_settings import flashy

#: How far each row stands toward the middle from the column's line (1x
#: pixels, by row from the top): slight, never a formation
STAGGER = (0, 5, 2, 6, 1, 4)
#: A number or a word popping out of a Digimon: how high it has risen at
#: each step (1x pixels), and for how many steps it is shown
POP_RISE = (0, 6, 10, 13, 15, 15, 14, 13)
POP_STEPS = 22
POP_COLORS = {"hit": (255, 255, 255), "ours": (255, 132, 110), "crit": (255, 214, 96),
              "miss": (170, 214, 255)}
POP_EDGE = (24, 20, 40)
#: MISS slides the way the shot went: how far at each step (1x pixels)
MISS_SLIDE = (0, 5, 9, 12, 14, 15, 16)
#: The streaks of a shot rushing past the Digimon it missed: (y against the
#: Digimon's height, length in 1x pixels, steps late), how far they move a
#: step and for how many steps
WHOOSH = ((0.26, 22, 0), (0.50, 34, 1), (0.74, 18, 2))
WHOOSH_SPEED = 18
WHOOSH_STEPS = 7
#: The attacker's lunge and recoil as its shot leaves (1x pixels a step,
#: + back), for a shot of power 2 (training.Training.RECOIL)
RECOIL = (-4, -2, 3, 4, 3, 2, 1)
RECOIL_POWER = {1: 0.75, 2: 1.0, 3: 1.4}
#: The crouch before the jump back and the lunge past the rest place
#: (training.Training's)
CROUCH_STEPS, CROUCH = 4, 2
OVERSHOOT_STEPS, OVERSHOOT = 3, 2
#: A Digimon struck: shoved back (1x pixels a step), lit for LIT_STEPS; one
#: that was missed hops (pixels up a step) and leans back
FLINCH = (4, 6, 5, 3, 2, 1)
LIT_STEPS = 2
DODGE = (3, 5, 5, 3, 1)
#: A Digimon knocked out: thrown back (pixels a step), then it bounces
#: (pixels up a step) to where it stays (back, down); how dark it is drawn
#: once it has come to rest
KNOCK = (5, 8, 7, 5)
BOUNCE = (0, 4, 5, 3, 0, 2, 1)
DOWN = (5, 2)
DIM = (150, 150, 162)
#: The dizzy stars over a Digimon that is down: how many, the step they
#: appear on, how much of a turn they move a step, their colours
STARS = 3
STARS_FROM = len(KNOCK) + len(BOUNCE)
STAR_TURN = 0.16
STAR_COLORS = ((255, 214, 96), (255, 255, 255), (255, 170, 70))
#: A star near and far (1x pixels; # its colour, o its white heart)
STAR_NEAR = ("...#...",
             "...#...",
             "..#o#..",
             "##ooo##",
             "..#o#..",
             "...#...",
             "...#...")
STAR_FAR = ("..#..",
            ".#o#.",
            "#ooo#",
            ".#o#.",
            "..#..")
#: A Digimon that was down before the round began: knocked out this long ago
LONG_AGO = 100000
#: The special's cut-in (training.Training.CUTIN_*): when the band opens and
#: closes (30 fps steps of the prep) and its colours, ours and the enemy's
CUTIN_OPEN = (5, 10)
CUTIN_CLOSE = (33, 38)
CUTIN = {
    "team1": {"deep": (20, 14, 46), "glow": (46, 32, 96), "rim": (255, 214, 96),
              "streaks": ((255, 240, 180), (255, 170, 70), (170, 140, 255)), "aura": (255, 214, 96)},
    "team2": {"deep": (40, 12, 20), "glow": (84, 26, 34), "rim": (255, 120, 80),
              "streaks": ((255, 220, 200), (255, 120, 80), (200, 90, 160)), "aura": (255, 120, 80)},
}
#: A critical shot's rim and its sparks in flight (training.Training's)
CRIT_RIM = (255, 214, 96)
CRIT_SPARKS = ((0.92, 0.10), (0.70, 0.96), (1.04, 0.62))
CRIT_SPARK_STEPS = 14
#: The winners' sparks on the result screen: one Digimon every CHEER_EVERY steps
CHEER_EVERY = 9
#: How many particles a battle's events throw against a training's
DENSITY = 0.6

KEY = (255, 0, 255)


class BattleShow:

    def __init__(self, encounter):
        self.encounter = encounter
        self.fx = AttackFX(seed=11)
        self.fx.density = DENSITY
        #: The setting, read once a frame (draw_over) and a round (reset):
        #: the encounter asks dozens of times a frame
        self._on = flashy()
        self._leans = {}
        #: Pictures still to make for the shots in flight (aim), a couple a
        #: frame, so a hit's first frame does not make them all at once
        self._warm = []
        #: The numbers, the MISS words and the streaks on the screen:
        #: [kind, picture or None, x, y, tick, direction, height]
        self.pops = []
        self._lit = {}
        self._dim = {}
        self._aura = {}
        self.reset()

    def reset(self):
        """A new round: nobody has fired, been struck or fallen."""
        #: (side, slot) -> (look, power, critical): the shot flying in that slot
        self.shots = {}
        #: (side, index) -> (tick, power): when it last fired
        self.fired_at = {}
        #: (side, index) -> (tick, dodged): when it was last struck or missed
        self.struck = {}
        #: (side, index) -> tick: when it was knocked out
        self.fallen = {}
        self._landed = set()
        self.pops = []
        self._gathered = {}
        self._cheered = -1
        self._on = flashy()

    # ------------------------------------------------------------ helpers
    def on(self):
        """Whether Flashy Effects is on (as of this frame)."""
        return self._on

    def _team(self, side):
        player = getattr(self.encounter, "battle_player", None)
        if player is None:
            return []
        return player.team1 if side == "team1" else player.team2

    def _size(self, side):
        if side == "team2" and getattr(self.encounter, "boss", False):
            return runtime_globals.PET_WIDTH_BOSS
        return runtime_globals.PET_WIDTH

    def _place(self, side, index):
        """The top-left corner of the Digimon's place at rest."""
        e = self.encounter
        if side == "team1":
            return e.get_team1_x(index), e.get_y(index, len(self._team(side)))
        return e.get_team2_x(index), e.get_y(index, len(self._team(side)))

    def _centre(self, side, index):
        x, y = self._place(side, index)
        size = self._size(side)
        return int(x + size // 2), int(y + runtime_globals.PET_HEIGHT // 2)

    # ------------------------------------------------------------ the floor
    def lean(self, side, index):
        """How far the Digimon's place is from its column's line, toward
        the middle of the screen (pixels, signed for its side): a few
        pixels, another for each row (STAGGER). A lone Digimon, a boss:
        none."""
        if not self._on:
            return 0
        total = len(self._team(side))
        if total <= 1 or (side == "team2" and getattr(self.encounter, "boss", False)):
            return 0
        key = (side, total, runtime_globals.UI_SCALE)
        row = self._leans.get(key)
        if row is None:
            sign = -1 if side == "team1" else 1
            row = self._leans[key] = tuple(
                sign * int(STAGGER[i % len(STAGGER)] * runtime_globals.UI_SCALE) for i in range(total))
        return row[index] if index < total else 0

    def shadow(self, surface, x, y, size):
        """A shadow under a Digimon whose place is at (x, y)."""
        if not self.on():
            return
        s = runtime_globals.UI_SCALE
        self.fx.shadow(surface, x + size // 2, y + size + int(s), int(size * 0.6))

    # ------------------------------------------------------------ events
    def aim(self, side, slot, sprite, power, critical, name=None):
        """The shot about to fly in *slot* of *side*: its sprite (before it
        is turned), how hard it lands (1-3), whether it is a critical."""
        look = look_of(sprite, name)
        power = max(1, min(3, int(power)))
        self.shots[(side, slot)] = (look, power, bool(critical))
        if self._on and look is not None and look.kind in LOOK_STEPS:
            scale = max(1, int(runtime_globals.UI_SCALE))
            self._warm.extend((look.kind, age, power, scale, look.colors)
                              for age in range(LOOK_STEPS[look.kind]))

    def fired(self, side, index, power):
        """The Digimon's shot leaves: the flash at its front, its recoil."""
        if not self.on():
            return
        power = max(1, min(3, int(power)))
        self.fired_at[(side, index)] = (self.fx.tick, power)
        x, y = self._place(side, index)
        size = self._size(side)
        s = runtime_globals.UI_SCALE
        cy = int(y + runtime_globals.PET_HEIGHT // 2 + size // 8)
        if side == "team1":
            self.fx.launch(int(x + 2 * s), cy, power, direction=-1)
        else:
            self.fx.launch(int(x + size - 2 * s), cy, power, direction=1)

    def landed(self, shot, side, index, damage=None):
        """The shot of *shot* (side, slot) hits the Digimon *index* of
        *side* for *damage* HP. True when the show drew the hit (the
        encounter then skips its own hit animation)."""
        if not self.on():
            return False
        look, power, critical = self.shots.get(shot, (None, 1, False))
        cx, cy = self._centre(side, index)
        self.fx.hit(cx, cy, power, look, shake=power >= 3)
        self.struck[(side, index)] = (self.fx.tick, False)
        if damage:
            kind = "crit" if critical else ("ours" if side == "team1" else "hit")
            self._pop(kind, str(int(damage)), side, index, 28 if critical else 22)
        return True

    def missed(self, side, index):
        """A shot misses the Digimon: it hops aside, the shot's streaks
        rush past it and MISS slides off after them. True when the show
        drew it (the encounter then leaves its own MISS out)."""
        if not self.on():
            return False
        self.struck[(side, index)] = (self.fx.tick, True)
        # Ours stand on the right: a shot at them flies right, at theirs left
        direction = 1 if side == "team1" else -1
        x, y = self._place(side, index)
        self.pops.append(["whoosh", None, int(x + self._size(side) // 2), int(y), self.fx.tick,
                          direction, runtime_globals.PET_HEIGHT])
        self._pop("miss", "MISS", side, index, 18, direction)
        return True

    # ------------------------------------------------------------ numbers
    _words = {}

    @classmethod
    def _word(cls, text, color, size):
        """*text* in the game's font at *size* px, *color* inside a dark
        edge (made once, colour-keyed: no per-pixel alpha in the frame)."""
        key = (text, color, size)
        picture = cls._words.get(key)
        if picture is None:
            from utils.pygame_utils import get_font
            if len(cls._words) > 160:
                cls._words.clear()
            glyph = get_font(size).render(text, False, color)
            d = max(1, size // 12)
            mask = pygame.mask.from_surface(glyph, 127)
            edge = mask.to_surface(setcolor=POP_EDGE + (255,), unsetcolor=(0, 0, 0, 0))
            face = mask.to_surface(setcolor=color + (255,), unsetcolor=(0, 0, 0, 0))
            picture = pygame.Surface((glyph.get_width() + 2 * d, glyph.get_height() + 2 * d)).convert()
            picture.fill(KEY)
            for ox in (0, d, 2 * d):
                for oy in (0, d, 2 * d):
                    picture.blit(edge, (ox, oy))
            picture.blit(face, (d, d))
            picture.set_colorkey(KEY, pygame.RLEACCEL)
            cls._words[key] = picture
        return picture

    def _pop(self, kind, text, side, index, size, direction=0):
        """*text* pops out of the Digimon's head. One already there is
        stepped aside from, so a boss struck by four shows four numbers."""
        s = runtime_globals.UI_SCALE
        picture = self._word(text, POP_COLORS[kind], max(8, int(size * s)))
        x, y = self._place(side, index)
        cx = x + self._size(side) // 2
        middle = y + runtime_globals.PET_HEIGHT * 0.5
        near = sum(1 for p in self.pops if p[1] is not None and abs(p[2] - cx) < 24 * s
                   and abs(p[3] - middle) < 12 * s and self.fx.tick - p[4] < 6)
        cx += int((0, 12, -12, 22, -22)[near % 5] * s)
        # From the middle of its body up to its head: the rows stand close,
        # and over its head it would be read as the row above's
        base = middle - (near // 5) * 8 * s
        self.pops.append([kind, picture, int(cx), int(base), self.fx.tick, direction, 0])

    def _draw_pops(self, surface):
        if not self.pops:
            return
        s = runtime_globals.UI_SCALE
        tick = self.fx.tick
        rim = max(1, int(s))
        keep = []
        for pop in self.pops:
            kind, picture, x, y, born, direction, height = pop
            t = tick - born
            if kind == "whoosh":
                if t >= WHOOSH_STEPS + 2:
                    continue
                keep.append(pop)
                for at, length, late in WHOOSH:
                    k = t - late
                    if not 0 <= k < WHOOSH_STEPS:
                        continue
                    head = x + direction * int((k * WHOOSH_SPEED - 30) * s)
                    span = int(length * s)
                    left = head - span if direction > 0 else head
                    surface.fill((255, 255, 255), (left, y + int(height * at), span, 2 * rim))
                    surface.fill(POP_COLORS["miss"], (left, y + int(height * at) + 2 * rim, span, rim))
                continue
            if t >= POP_STEPS:
                continue
            keep.append(pop)
            rise = POP_RISE[min(t, len(POP_RISE) - 1)]
            slide = direction * MISS_SLIDE[min(t, len(MISS_SLIDE) - 1)] if kind == "miss" else 0
            surface.blit(picture, (x + int(slide * s) - picture.get_width() // 2,
                                   y - int(rise * s) - picture.get_height() // 2))
        self.pops = keep

    def knocked_out(self, side, index, sprite=None):
        """The Digimon's HP is gone: it is thrown back and breaks up."""
        if not self.on() or (side, index) in self.fallen:
            return
        self.fallen[(side, index)] = self.fx.tick
        self.fx.shake(3, 8)

    def cheer(self, places):
        """The result screen, won: sparks rise from one winner after the
        other. *places*: (x, y) under each."""
        if not self.on() or not places:
            return
        beat = self.fx.tick // CHEER_EVERY
        if beat != self._cheered:
            self._cheered = beat
            x, y = places[beat % len(places)]
            self.fx.sparkle(int(x), int(y), 6)

    # ------------------------------------------------------------ the Digimon
    def shape_prep(self, f, fwd, jmp):
        """The jump-back timeline reshaped as the trainings have it: a
        crouch before the jump, the jump eased, the move forward speeding
        into a lunge past the rest place (training.Training._shape_prep)."""
        if not self.on():
            return fwd, jmp
        c = combat_constants
        if c.JUMP_START_F - CROUCH_STEPS <= f < c.JUMP_START_F:
            return 0.0, -float(CROUCH)
        if c.JUMP_START_F <= f < c.JUMP_END_F:
            jb = (f - c.JUMP_START_F) / max(1, c.JUMP_END_F - c.JUMP_START_F)
            return c.BACK_OFFSET_JUMP * (jb * jb * (3 - 2 * jb)), jmp
        if c.MOVE_FORWARD_START_F <= f < c.TRAIN2_START_F:
            mf = (f - c.MOVE_FORWARD_START_F) / max(1, c.TRAIN2_START_F - c.MOVE_FORWARD_START_F)
            return c.BACK_OFFSET_JUMP * (1 - mf * mf), jmp
        if c.TRAIN2_START_F <= f < c.TRAIN2_START_F + OVERSHOOT_STEPS:
            k = (f - c.TRAIN2_START_F) / OVERSHOOT_STEPS
            return -OVERSHOOT * (1 - k), jmp
        return fwd, jmp

    def slide(self, progress, start_x, target_x, side):
        """Where a SPECIAL frame is on its way in: from off the screen,
        easing to its place (the encounter's own straight slide otherwise)."""
        if not self.on():
            return None
        s = runtime_globals.UI_SCALE
        width = self._size(side) * 2
        start = runtime_globals.SCREEN_WIDTH + int(2 * s) if side == "team1" else -width - int(2 * s)
        eased = 1 - (1 - progress) ** 3
        return int(start + (target_x - start) * eased)

    def offset(self, side, index):
        """How far the Digimon is drawn from its place just now: its recoil,
        a blow's shove, a dodge's hop, where it lies when knocked out."""
        if not self.on():
            return 0, 0
        s = runtime_globals.UI_SCALE
        back = 1 if side == "team1" else -1
        tick = self.fx.tick
        dx = dy = 0.0
        key = (side, index)
        fallen = self.fallen.get(key)
        if fallen is not None:
            t = tick - fallen
            if t < len(KNOCK):
                return int(back * KNOCK[t] * s), 0
            t -= len(KNOCK)
            up = BOUNCE[t] if t < len(BOUNCE) else 0
            return int(back * DOWN[0] * s), int((DOWN[1] - up) * s)
        fired = self.fired_at.get(key)
        if fired is not None:
            t = tick - fired[0]
            if 0 <= t < len(RECOIL):
                dx += back * RECOIL[t] * RECOIL_POWER.get(fired[1], 1.0)
        struck = self.struck.get(key)
        if struck is not None:
            t = tick - struck[0]
            if struck[1]:
                if 0 <= t < len(DODGE):
                    dy -= DODGE[t]
                    dx += back * DODGE[t] * 0.6
            elif 0 <= t < len(FLINCH):
                dx += back * FLINCH[t]
        return int(dx * s), int(dy * s)

    def pose(self, side, index, sprite):
        """The Digimon's picture just now: lit as a blow lands, dimmed once
        it is down, else *sprite* itself."""
        if sprite is None or not self.on():
            return sprite
        key = (side, index)
        fallen = self.fallen.get(key)
        if fallen is not None:
            t = self.fx.tick - fallen
            if t < LIT_STEPS:
                return self._variant(self._lit, sprite, (140, 140, 140), pygame.BLEND_RGB_ADD)
            if t < len(KNOCK) + len(BOUNCE):
                return sprite
            return self._variant(self._dim, sprite, DIM, pygame.BLEND_RGB_MULT)
        struck = self.struck.get(key)
        if struck is not None and not struck[1] and 0 <= self.fx.tick - struck[0] < LIT_STEPS:
            return self._variant(self._lit, sprite, (140, 140, 140), pygame.BLEND_RGB_ADD)
        return sprite

    _stars = {}

    @classmethod
    def _star(cls, near, color, unit):
        """A dizzy star's picture: STAR_NEAR or STAR_FAR in *color*, *unit*
        screen pixels a pixel (made once, colour-keyed)."""
        key = (near, color, unit)
        picture = cls._stars.get(key)
        if picture is None:
            rows = STAR_NEAR if near else STAR_FAR
            picture = pygame.Surface((len(rows[0]) * unit, len(rows) * unit)).convert()
            picture.fill(KEY)
            for j, row in enumerate(rows):
                for i, cell in enumerate(row):
                    if cell != ".":
                        picture.fill((255, 255, 255) if cell == "o" else color,
                                     (i * unit, j * unit, unit, unit))
            picture.set_colorkey(KEY, pygame.RLEACCEL)
            cls._stars[key] = picture
        return picture

    @staticmethod
    def _variant(cache, sprite, color, flag):
        entry = cache.get(id(sprite))
        if entry is None or entry[0] is not sprite:
            if len(cache) > 96:
                cache.clear()
            picture = sprite.convert_alpha() if sprite.get_colorkey() is not None else sprite.copy()
            picture.fill(color, special_flags=flag)
            entry = cache[id(sprite)] = (sprite, picture)
        return entry[1]

    # ------------------------------------------------------------ specials
    def special_prep(self, side, index):
        """(steps into its attack prep, how its special plays: "slide",
        "portrait" or None) for a Digimon winding up, else None."""
        e = self.encounter
        player = e.battle_player
        team = self._team(side)
        hp = player.team1_hp if side == "team1" else player.team2_hp
        wanted = "pet_charge" if side == "team1" else "enemy_charge"
        if index >= len(player.phase) or player.phase[index] != wanted or hp[index] <= 0:
            return None
        entry = e._get_draw_attack_entry("device1" if side == "team1" else "device2", index)
        if not entry:
            return None
        fps_scale = constants.FRAME_RATE / 30.0
        cooldown = player.cooldowns[index] if index < len(player.cooldowns) else 0
        f = combat_constants.ATTACK_PREP_BASE_FRAMES - cooldown / fps_scale
        entity = team[index]
        kind = e._special_kind(entity) if getattr(entry, "critical", False) else None
        return f, kind

    def draw_under(self, surface):
        """Behind the Digimon: the band of every special sliding in (the
        trainings' cut-in: Training._draw_cutins). Fills only."""
        if not self.on() or self.encounter.phase != "battle":
            return
        s = runtime_globals.UI_SCALE
        width = runtime_globals.SCREEN_WIDTH
        rim = max(1, int(s))
        a0, a1 = CUTIN_OPEN
        c0, c1 = CUTIN_CLOSE
        tick = self.fx.tick
        for side in ("team2", "team1"):
            colors = CUTIN[side]
            size = self._size(side)
            for i in range(len(self._team(side))):
                state = self.special_prep(side, i)
                if state is None or state[1] != "slide":
                    continue
                f = state[0]
                if f < a0 or f >= c1:
                    continue
                k = min(1.0, (f - a0) / (a1 - a0)) if f < c0 else 1.0 - (f - c0) / (c1 - c0)
                k = 1 - (1 - k) ** 2
                cy = int(self._place(side, i)[1] + runtime_globals.PET_HEIGHT // 2)
                full = min(size, runtime_globals.PET_HEIGHT) // 2 + int(6 * s)
                half = int(full * k)
                if half < rim:
                    continue
                surface.fill(colors["deep"], (0, cy - half, width, 2 * half))
                if half > 4 * rim:
                    surface.fill(colors["glow"], (0, cy - half + rim, width, 2 * rim))
                    surface.fill(colors["glow"], (0, cy + half - 3 * rim, width, 2 * rim))
                surface.fill(colors["rim"], (0, cy - half, width, rim))
                surface.fill(colors["rim"], (0, cy + half - rim, width, rim))
                span = width + int(40 * s)
                for n in range(9):
                    y = cy + int((((n * 0.618 + i * 0.29) % 1.0) * 2 - 1) * (full - 3 * s))
                    if not cy - half + 2 * rim <= y < cy + half - 2 * rim:
                        continue
                    run = int(((tick * 14 + n * 61 + i * 23) * s) % span)
                    length = int((10 + (n * 7) % 14) * s)
                    x = width - run if side == "team1" else run - length
                    surface.fill(colors["streaks"][n % 3], (x, y, length, rim))

    def draw_special(self, surface, side, index, sprite, x, y):
        """A SPECIAL frame sliding in at (x, y): a glow round it; it lands
        with a jolt and sparks at its feet, then draws energy into its
        front (Training._draw_special). True when drawn here."""
        if not self.on():
            return False
        state = self.special_prep(side, index)
        f = state[0] if state else 0.0
        s = runtime_globals.UI_SCALE
        colors = CUTIN[side]
        front = int(6 * s) if side == "team1" else sprite.get_width() - int(6 * s)
        moment = (side, index, self.encounter.battle_player.turns[index])
        if f >= combat_constants.SLIDE_END_F and moment not in self._landed:
            self._landed.add(moment)
            self.fx.shake(2, 6)
            self.fx.sparkle(x + sprite.get_width() // 2, y + sprite.get_height(), 6, colors["aura"])
        if (combat_constants.SLIDE_END_F <= f < combat_constants.SLIDE_HOLD_END_F
                and self._gathered.get((side, index)) != self.fx.tick):
            self._gathered[(side, index)] = self.fx.tick
            self.fx.gather(x + front, y + sprite.get_height() // 2, 24)
        entry = self._aura.get(id(sprite))
        if entry is None or entry[0] is not sprite:
            if len(self._aura) > 32:
                self._aura.clear()
            mask = pygame.mask.from_surface(sprite, 127)
            aura = mask.to_surface(setcolor=colors["aura"], unsetcolor=KEY).convert()
            aura.set_colorkey(KEY, pygame.RLEACCEL)
            entry = self._aura[id(sprite)] = (sprite, aura)
        d = max(1, int(s))
        for ox, oy in ((-d, 0), (d, 0), (0, -d), (0, d)):
            surface.blit(entry[1], (x + ox, y + oy))
        surface.blit(sprite, (x, y))
        return True

    # ------------------------------------------------------------ shots
    def critical_shot(self, sprite, position, target):
        """A critical's picture inside its gold rim (Training.critical), with
        the places it flies from and to moved so the shot stays where it
        was. (sprite, position, target) unchanged with the show off."""
        if not self.on() or sprite is None:
            return sprite, position, target
        d = max(1, int(runtime_globals.UI_SCALE))
        w, h = sprite.get_size()
        mask = pygame.mask.from_surface(sprite, 127)
        rim = mask.to_surface(setcolor=CRIT_RIM + (255,), unsetcolor=(0, 0, 0, 0))
        out = pygame.Surface((w + 2 * d, h + 2 * d), pygame.SRCALPHA).convert_alpha()
        for ox, oy in ((0, d), (2 * d, d), (d, 0), (d, 2 * d), (0, 0), (2 * d, 0), (0, 2 * d), (2 * d, 2 * d)):
            out.blit(rim, (ox, oy))
        out.blit(sprite, (d, d))
        return out, [position[0] - d, position[1] - d], [target[0] - d, target[1] - d]

    def draw_shot(self, surface, sprite, x, y, critical):
        """A critical in flight: a few small sparks twinkling on it, none
        trailing (Training.draw_shot)."""
        if not critical or not self.on():
            return
        from ui.components.minigame_banners import sparkle_picture
        s = max(1, int(runtime_globals.UI_SCALE))
        w, h = sprite.get_size()
        steps = CRIT_SPARK_STEPS
        for k, (fx_, fy) in enumerate(CRIT_SPARKS):
            age = (self.fx.tick + k * (steps // len(CRIT_SPARKS))) % steps
            if age >= steps - 4:
                continue
            star = sparkle_picture(2 if (age < 3 or age >= steps - 7) else 1,
                                   (255, 255, 255) if k % 2 else CRIT_RIM, s)
            surface.blit(star, (int(x + w * fx_) - star.get_width() // 2,
                                int(y + h * fy) - star.get_height() // 2))

    # ------------------------------------------------------------ knock-outs
    def draw_ko(self, surface, side, index, ko, x, y, width, height):
        """Over a fallen Digimon whose place is (x, y, width, height): the
        dust as it lands on its back, then the dizzy stars circling its head
        (small pictures on an ellipse, the far ones smaller). True when
        drawn here: the encounter then leaves its KO word out (it draws it
        with the show off). *ko* is that word's picture, unused here."""
        if not self.on():
            return False
        key = (side, index)
        fallen = self.fallen.get(key)
        if fallen is None:
            # Down before the round began: no fall to show, only the stars
            fallen = self.fallen[key] = self.fx.tick - LONG_AGO
        t = self.fx.tick - fallen
        s = runtime_globals.UI_SCALE
        dx, dy = self.offset(side, index)
        if t == len(KNOCK) + 1 and ("ko", side, index) not in self._landed:
            self._landed.add(("ko", side, index))
            self.fx.smoke(int(x + dx + width // 2), int(y + height - 2 * s), 2)
            self.fx.shake(2, 5)
        if t < STARS_FROM:
            return True
        unit = max(1, int(s * min(width, runtime_globals.PET_HEIGHT * 2) / 48))
        cx = x + dx + width // 2
        cy = y + dy + int(height * 0.16)
        rx, ry = width * 0.36, max(2.0, height * 0.09)
        turn = (t - STARS_FROM) * STAR_TURN + index * 0.9
        for k in range(STARS):
            angle = turn + k * (2 * math.pi / STARS)
            depth = math.sin(angle)
            star = self._star(depth > -0.2, STAR_COLORS[k % len(STAR_COLORS)], unit)
            surface.blit(star, (int(cx + math.cos(angle) * rx) - star.get_width() // 2,
                                int(cy + depth * ry) - star.get_height() // 2))
        return True

    # ------------------------------------------------------------ the frame
    def draw_over(self, surface):
        """The flashes and particles over everything, then the camera's
        shake."""
        self._on = flashy()
        if not self._on and not self.fx.busy() and not self.pops:
            return
        for wanted in self._warm[:2]:
            self.fx._look_picture(*wanted)
        del self._warm[:2]
        self.fx.draw(surface)
        self._draw_pops(surface)
        self.fx.apply_shake(surface)
