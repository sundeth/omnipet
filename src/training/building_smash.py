#=====================================================================
# BuildingSmash (ビルはかい, the Digivice iC 10X)
#=====================================================================
"""Building Smash, the iC 10X's timing minigame.

Read off the owner's video of a 10X (``utilities/IC/1.mp4``; the frame by
frame account is in ``utilities/IC/make_building_smash_sprites.py``) and the
Master Book (scan 63). It is the charge phase of an ICMinigame, between
READY and the result:

* A cursor runs under a box from the left edge to the right and back, and
  A stops it. The stop hits when the cursor's point is under the black bar
  that hangs into the box: 6 dots wide for the first stop, 4 for the
  second, 2 for the third. A miss ends the game.
* Three hits clear a stage. The Digimon fires its own shot at the enemy's
  building, which explodes: it stands damaged after stage 1 and in rubble
  after stage 2, and stage 3 finishes it.
* The cursor speeds up each stage: about 10, 15 and 31 dots a second.
* The result is the stages cleared: none BAD, one GOOD, two GREAT, three
  EXCELLENT. They pay 0, 10, 20 or 50 P, and clearing all three is the
  success that raises Reliability (the 10X playbook's table).

The play screen (UI rework, 2026-11-08): a city skyline on the LCD; the
gauge drawn at 1x in the colours of the game's buildings (a steel box with
its glass and ruler, the target an orange weight hanging on its rod into
it, the cursor a yellow arrow), the device's steps kept dot for dot. The
cursor squashes as it turns at the ends; a stop punches it up, rings the
box and lights the stop's lamp (a hit: the target lit and dark by turns, a
quarter second each; a miss: the cursor shakes under a red cross). The
attack: the pet springs up and crouches, lunges back as its shot leaves
(muzzle flash), the shot speeds up; the building trembles as it comes, the
bursts pop over it with debris and a shake, and what is left drops into
place in dust and smoke; at the end the pet hops for joy. Lamps: the
stages top left, the stops under the LCD.
"""
import pygame

from battle import ic_attacks
from core import runtime_globals
from models.animation import PetFrame
from training.ic_minigame import (AMBER, INK, KEY_SOUND, LCD, LCD_X, LCD_Y, DOT, ORANGE, PET_DOTS, RED,
                                  SHOT_SOUND, WHITE, YELLOW, ICMinigame, blink, ease_back, ease_in, ease_out,
                                  hop, keyed)

#: The black bar's columns, first stop to third.
TARGETS = ((13, 18), (14, 17), (15, 16))
#: Milliseconds the cursor takes a dot, stage 1 to 3.
STEP_MS = (100, 67, 32)
#: The cursor's point runs between these columns; the cursor is 5 dots wide
#: under the box (rows 16-18), its point on top.
APEX_MIN, APEX_MAX = 2, 29
CURSOR_ROW = 16
#: P for the stages cleared: none, 1, 2, 3.
PRIZES = (0, 10, 20, 50)

#: A hit holds the cursor and blinks the bar before the next stop; a miss
#: holds it a little longer before the result. The blink holds each state a
#: quarter second (flash safety: at least 0.2 s).
HIT_HOLD_MS = 1000
MISS_HOLD_MS = 1200
BLINK_MS = 250
#: The attack: the pet in the middle, then at the right firing its shot
#: (which leaves the screen in the first second), then the building with the
#: shot flying in, then the bursts, then what is left of the building.
PET_MS = 600
FIRE_MS = 1500
SHOT_OUT_MS = 1000
APPROACH_MS = 850
BURSTS = (("building_explosion_1", 500), ("building_explosion_2", 450),
          ("building_explosion_1", 500), ("building_explosion_2", 450))
#: The iC's own blast (utilities/IC/make_ic_sounds.py).
BLAST_SOUND = "ic_building_break"
AFTER_MS = 1000
#: After the last stage the building is gone and the pet stands alone.
WON_MS = 1200

#: The building each stage shoots at; what stands after stage n is the
#: next one.
BUILDINGS = ("building_1", "building_2", "building_3")
#: building_1-3.png put the building's left edge 19 art pixels into their
#: canvas; it stands at the LCD's left edge.
BUILDING_X = -19
BUILDING_RIGHT = 16
#: The shot is the Digimon's own attack sprite, as big as the pet.
SHOT_DOTS = 16
PET_ROW = LCD - PET_DOTS

#: The gauge (dots): the box's rows, the target's rod from the top
BOX_TOP, BOX_BOTTOM = 7, 16
#: The colours (the game palette's; the buildings' teal and glass, the
#: iC's orange and yellow)
STEEL = ((70, 156, 159), (32, 60, 76), (0, 16, 35))
GLASS = ((215, 247, 248), (183, 231, 243), (127, 210, 242))
RULER = (0, 165, 207)
TARGET = ((255, 216, 0), (255, 123, 0), (239, 76, 0), (193, 80, 70))
ROD = ((255, 183, 35), (193, 80, 70))
SKY_FAR, SKY_NEAR, SKY_WINDOW = (208, 241, 243), (192, 229, 243), (226, 255, 255)
GROUND = ((159, 175, 195), (213, 240, 243))
DEBRIS = ((0, 93, 124), (127, 210, 242), (183, 231, 243), (25, 26, 33), (70, 156, 159))
SMOKE = ((159, 175, 195), (192, 207, 225), (213, 240, 243))
DUST = ((213, 240, 243), (159, 175, 195))


class BuildingSmash(ICMinigame):
    GAME = "building_smash"

    def __init__(self, ui_manager):
        super().__init__(ui_manager)
        self.stage = 0          # 0-2
        self.stop = 0           # 0-2, the stop within the stage
        self.cleared = 0        # stages cleared
        self.hit = False
        self.stopped_at = APEX_MIN
        self._shot = None
        self._blast_sounded = False
        self._fired = False
        self._dusted = False
        self._smoke_at = 0
        self._pictures = {}

    #-----------------------------------------------------------------
    # Rules
    #-----------------------------------------------------------------

    def start_game(self):
        self.set_step("aim")

    def apex(self):
        """The column under the cursor's point now: from the left edge to
        the right and back, a dot every STEP_MS."""
        steps = self.elapsed() // STEP_MS[self.stage]
        span = APEX_MAX - APEX_MIN
        k = steps % (2 * span)
        return APEX_MIN + (k if k <= span else 2 * span - k)

    def target(self):
        return TARGETS[self.stop]

    def stop_cursor(self):
        self.stopped_at = self.apex()
        first, last = self.target()
        self.hit = first <= self.stopped_at <= last
        runtime_globals.game_sound.play(KEY_SOUND)
        self.set_step("hold")
        self.on_stop()

    def update_game(self):
        t = self.elapsed()
        step = self.step
        if step == "hold":
            if self.hit and t >= HIT_HOLD_MS:
                if self.stop < len(TARGETS) - 1:
                    self.stop += 1
                    self.set_step("aim")
                else:
                    self.set_step("pet")
            elif not self.hit and t >= MISS_HOLD_MS:
                self.end_game(self.cleared, PRIZES[self.cleared], succeeded=False)
        elif step == "pet" and t >= PET_MS:
            # The device's shot here is its normal attack's sound (1.mp4
            # at 37.4 s: the same as the colosseum's at 25.47 s)
            runtime_globals.game_sound.play(SHOT_SOUND)
            self.set_step("fire")
            self._fired = False
        elif step == "fire" and t >= FIRE_MS:
            self.set_step("approach")
        elif step == "approach" and t >= APPROACH_MS:
            # The device sounds nothing as the shot lands (1.mp4, 39.0-40.5
            # s): its blast follows with the bursts
            self._blast_sounded = False
            self.set_step("burst")
            self.on_impact()
        elif step == "burst" and not self._blast_sounded and t >= BURSTS[0][1]:
            # The blast sounds as the first big burst comes up (the video's
            # 40.5 s), and runs on over what is left of the building.
            self._blast_sounded = True
            runtime_globals.game_sound.play(BLAST_SOUND)
            self.on_blast()
        elif step == "burst" and t >= sum(ms for _, ms in BURSTS):
            self.cleared = self.stage + 1
            self.set_step("after" if self.stage < len(BUILDINGS) - 1 else "won")
            self._dusted = False
        elif step == "after" and t >= AFTER_MS:
            self.stage += 1
            self.stop = 0
            self.set_step("aim")
        elif step == "won" and t >= WON_MS:
            self.end_game(self.cleared, PRIZES[self.cleared], succeeded=True)

    def handle_game_event(self, event):
        if self.step == "aim" and (event[0] == "A" or self.tap_pos(event) is not None):
            self.stop_cursor()
            return True
        return False

    #-----------------------------------------------------------------
    # The show's moments (drawing only)
    #-----------------------------------------------------------------

    def on_stop(self):
        """A stop: sparks off the cursor's point, a shake on a miss."""
        x, y = self.stopped_at * DOT + DOT // 2, CURSOR_ROW * DOT
        if self.hit:
            self.burst_bits(x, y, 8, (YELLOW, WHITE, AMBER), speed=(0.8, 2.2), up=1.4, gravity=0.16,
                            life=(6, 11))
        else:
            self.burst_bits(x, y, 6, (RED, INK), speed=(0.6, 1.6), up=0.8, gravity=0.2, life=(5, 9))
            self.fx.shake(1, 5)

    def on_impact(self):
        """The shot lands on the building: a hit, a shake, the debris."""
        x, y = self.at(BUILDING_RIGHT - 4, 20)
        self.fx.hit(x, y, 2)
        self.burst_bits((BUILDING_RIGHT - 5) * DOT, 18 * DOT, 16, DEBRIS, speed=(1.0, 3.2), up=1.6,
                        gravity=0.22, life=(12, 22), size=(1, 3))

    def on_blast(self):
        x, y = self.at(LCD / 2, LCD / 2)
        self.fx.shake(3, 10)
        self.burst_bits(LCD * DOT // 2, LCD * DOT // 2, 14, DEBRIS, speed=(1.4, 3.6), up=1.8,
                        gravity=0.24, life=(12, 24), size=(1, 3))
        self.fx.sparkle(x, y, 6, AMBER)

    #-----------------------------------------------------------------
    # Drawing
    #-----------------------------------------------------------------

    def shot(self):
        """The Digimon's own ordinary shot, as the iC picks it, pet-sized."""
        if self._shot is None:
            normal, _crit = ic_attacks.attack_ids(self.pet)
            sprite = (self.get_attack_sprite(self.pet, normal)
                      or self.get_attack_sprite(self.pet, getattr(self.pet, "atk_main", 0)))
            size = SHOT_DOTS * self.dot()
            self._shot = keyed(pygame.transform.scale(sprite, (size, size))) if sprite else False
        return self._shot or None

    def blit_shot(self, surface, col):
        shot = self.shot()
        if shot is not None:
            surface.blit(shot, self.at(col, PET_ROW))

    def blit_building(self, surface, name, dx=0, dy=0, sy=1.0):
        self.draw_sprite(surface, name, 0, 0, dx=BUILDING_X * 2 + dx, dy=dy, sy=sy)

    def draw_motif(self, layer):
        """A pale skyline along the LCD's foot, a ground strip under it."""
        x0, y0 = LCD_X, LCD_Y
        foot = y0 + LCD * DOT
        for x, w, h in ((0, 22, 54), (24, 16, 36), (44, 26, 70), (124, 20, 42), (146, 28, 64), (176, 16, 30)):
            layer.fill(SKY_FAR, (x0 + x, foot - h, w, h))
        for x, w, h in ((8, 18, 30), (60, 22, 46), (100, 18, 26), (158, 22, 38)):
            layer.fill(SKY_NEAR, (x0 + x, foot - h, w, h))
            for wy in range(foot - h + 4, foot - 6, 6):
                for wx in range(x0 + x + 3, x0 + x + w - 3, 5):
                    layer.fill(SKY_WINDOW, (wx, wy, 2, 3))
        layer.fill(GROUND[1], (x0, foot - 4, LCD * DOT, 1))
        layer.fill(GROUND[0], (x0, foot - 3, LCD * DOT, 3))

    def picture(self, key, build):
        """A 1x picture made once at the screen's scale, keyed."""
        found = self._pictures.get(key)
        if found is None:
            pic = build()
            s = self.scale()
            if s > 1:
                pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
            found = self._pictures[key] = keyed(pic)
        return found

    def _box(self):
        """The gauge's box at 1x: a steel frame, the glass, a ruler."""
        w, h = LCD * DOT, (BOX_BOTTOM - BOX_TOP) * DOT
        out = pygame.Surface((w, h), pygame.SRCALPHA)
        light, base, dark = STEEL
        out.fill(dark)
        out.fill(base, (1, 1, w - 2, h - 2))
        out.fill(light, (1, 1, w - 2, 1))
        out.fill(light, (1, 1, 1, h - 2))
        gl, gb, gd = GLASS
        inner = pygame.Rect(DOT, DOT, w - 2 * DOT, h - 2 * DOT)
        out.fill(dark, inner.inflate(2, 2))
        out.fill(gb, inner)
        out.fill(gl, (inner.x, inner.y, inner.w, 2))
        out.fill(gd, (inner.x, inner.bottom - 2, inner.w, 2))
        for col in range(1, LCD - 1):
            tall = 4 if col % 4 == 0 else 2
            out.fill(RULER, (col * DOT + DOT // 2 - 1 + 1, inner.bottom - 2 - tall, 1, tall))
        return out

    def _target(self, stop, lit):
        """The target for *stop*: its rod from the LCD's top, the weight in
        the box; *lit* bright."""
        first, last = TARGETS[stop]
        w = (last - first + 1) * DOT
        h = BOX_BOTTOM * DOT - DOT
        out = pygame.Surface((w, h), pygame.SRCALPHA)
        rod_light, rod_dark = ROD
        rod_w = max(2, w // 3)
        rx = (w - rod_w) // 2
        for y in range(0, BOX_TOP * DOT + DOT):
            out.fill(rod_dark if (y // 3) % 2 else rod_light, (rx, y, rod_w, 1))
        top, base, edge, deep = TARGET
        if lit:
            top, base, edge = WHITE, YELLOW, AMBER
        wy = BOX_TOP * DOT + DOT - 3
        out.fill(deep, (0, wy, w, h - wy))
        out.fill(base, (1, wy + 1, w - 2, h - wy - 2))
        out.fill(top, (1, wy + 1, w - 2, 2))
        out.fill(top, (1, wy + 1, 1, h - wy - 2))
        out.fill(edge, (w - 2, wy + 3, 1, h - wy - 4))
        return out

    def _cursor(self):
        """The cursor at 1x: a yellow arrow 5 dots wide, its point on top."""
        w, h = 5 * DOT, 3 * DOT
        out = pygame.Surface((w + 2, h + 2), pygame.SRCALPHA)
        rows = []
        for j in range(h):
            half = min(w // 2, 1 + j * (w // 2) // (h - 4)) if j < h - 3 else w // 2
            rows.append(half)
        for j, half in enumerate(rows):
            out.fill(INK, (1 + w // 2 - half - 1, j, 2 * half + 3, 3))
        for j, half in enumerate(rows):
            colour = YELLOW if j < h // 2 else ORANGE
            out.fill(colour, (1 + w // 2 - half, j + 1, 2 * half + 1, 1))
        out.fill(WHITE, (1 + w // 2, 2, 1, 2))
        return out

    def draw_gauge(self, surface):
        t = self.elapsed()
        box = self.picture("box", self._box)
        surface.blit(box, self.at(0, BOX_TOP))
        # A shine running along the glass (ours: none with Flashy Effects off)
        s = self.scale()
        if self.fancy:
            sweep = (pygame.time.get_ticks() % 1600) / 1600 if self.moving else 0.35
            sx, sy = self.px(1, BOX_TOP + 1, int(sweep * (LCD - 4) * DOT))
            surface.fill(GLASS[0], (sx, sy + 2 * s, 3 * s, 3 * s))
        first, _last = self.target()
        lit = self.step == "hold" and self.hit and blink(t, BLINK_MS)
        target = self.picture(("target", self.stop, lit), lambda: self._target(self.stop, lit))
        drop = 0
        if self.step == "hold" and self.hit and self.fancy:
            drop = 3 * hop(min(1.0, t / 200))           # the weight jolts down
        surface.blit(target, self.px(first, 0, 0, drop))
        cursor = self.picture("cursor", self._cursor)
        if self.step == "hold":
            apex = self.stopped_at
            dy = -5 * hop(min(1.0, t / 260)) if self.hit else 0
            dx = 0
            if not self.hit and t < 500:
                dx = (2 if (t // 50) % 2 else -2) * (1 - t / 500)       # a shake
            sx_, sy_ = (1.0, 1.0)
            if t < 90:
                sx_, sy_ = 1.15, 0.8                    # the press
        else:
            apex = self.apex()
            dx = dy = 0
            at_end = apex in (APEX_MIN, APEX_MAX)
            sx_, sy_ = (0.8, 1.15) if at_end else (1.0, 1.0)
        if not self.fancy:
            dx = dy = 0
        self.draw_sprite(surface, "cursor", apex - 2, CURSOR_ROW, dx=dx - 1, dy=dy - 1, sx=sx_, sy=sy_,
                         pic=cursor)
        if self.step == "hold" and self.hit and t < 360 and self.fancy:
            # The ring: two ticks running out along the box's foot
            k = ease_out(t / 360)
            for side in (-1, 1):
                x, y = self.px(apex, BOX_BOTTOM - 1, DOT // 2 + side * k * 60, DOT - 3)
                surface.fill(WHITE if t < 180 else YELLOW, (x, y, 6 * s, s))
        if self.step == "hold" and not self.hit and self.fancy:      # the miss's cross is ours
            x, y = self.px(apex, BOX_TOP + 3, -3, 0)
            for d in range(5):
                surface.fill(RED, (x + d * 2 * s, y + d * 2 * s, 2 * s, 2 * s))
                surface.fill(RED, (x + (4 - d) * 2 * s, y + d * 2 * s, 2 * s, 2 * s))

    def _cloud(self):
        out = pygame.Surface((30, 9), pygame.SRCALPHA)
        for x, y, w, h in ((6, 2, 14, 3), (2, 4, 26, 3), (9, 0, 8, 2), (4, 6, 22, 2)):
            out.fill(WHITE, (x, y, w, h))
        out.fill(SKY_FAR, (5, 7, 20, 2))
        return out

    def draw_clouds(self, surface):
        """Two clouds drifting over the city (idle life)."""
        cloud = self.picture("cloud", self._cloud)
        now = pygame.time.get_ticks()
        for speed, row, offset in ((9000, 1, 0), (14000, 4, 0.55)):
            k = ((now / speed if self.moving else 0.2) + offset) % 1.0
            surface.blit(cloud, self.px(-6 + k * (LCD + 6), row))

    def draw_game(self, surface):
        t = self.elapsed()
        middle = (LCD - PET_DOTS) / 2
        step = self.step
        self.draw_clouds(surface)
        if step in ("aim", "hold"):
            self.draw_gauge(surface)
        elif step == "pet":
            rise = (1 - ease_back(t / 320)) * 70 if self.fancy else 0
            sx, sy = 1.0, 1.0
            if t > PET_MS - 160:
                k = (t - (PET_MS - 160)) / 160
                sx, sy = 1 + 0.12 * k, 1 - 0.12 * k     # the crouch before the shot
            self.shadow(surface, middle + PET_DOTS / 2, LCD, 12)
            self.draw_pet(surface, self.alternate(PetFrame.IDLE1, PetFrame.IDLE2, period=300),
                          middle, PET_ROW, dy=rise, sx=sx, sy=sy)
        elif step == "fire":
            right = LCD - PET_DOTS
            firing = t < SHOT_OUT_MS
            if not self._fired:
                self._fired = True
                x, y = self.at(right + 1, PET_ROW + PET_DOTS / 2)
                self.fx.launch(x, y, 2)
            recoil = 6 * (1 - ease_out(t / 260)) if t < 260 and self.fancy else 0
            lean = 2 * hop(min(1.0, (t - SHOT_OUT_MS) / 300)) if not firing and self.fancy else 0
            self.shadow(surface, right + PET_DOTS / 2, LCD, 12)
            self.draw_pet(surface, PetFrame.ATK1 if firing else PetFrame.IDLE1, right, PET_ROW,
                          dx=recoil, dy=-lean, sx=1.06 if t < 120 else 1.0, sy=0.94 if t < 120 else 1.0)
            if firing:
                # From beside the pet off the left edge, gathering speed
                start = right - SHOT_DOTS
                k = ease_in(t / SHOT_OUT_MS) if self.fancy else t / SHOT_OUT_MS
                self.blit_shot(surface, start - (start + SHOT_DOTS) * k)
        elif step == "approach":
            near = t > APPROACH_MS - 180 and self.fancy
            tremble = (1 if (t // 40) % 2 else -1) if near else 0
            self.blit_building(surface, BUILDINGS[self.stage], dx=tremble)
            k = ease_in(t / APPROACH_MS) if self.fancy else t / APPROACH_MS
            self.blit_shot(surface, LCD - (LCD - BUILDING_RIGHT) * k)
        elif step == "burst":
            behind = BUILDINGS[self.stage] if t < sum(ms for _, ms in BURSTS[:2]) else (
                BUILDINGS[self.stage + 1] if self.stage + 1 < len(BUILDINGS) else None)
            shake = max(0.0, 1 - t / 1200) * 3
            if behind and self.fancy:           # plain: the bursts alone, as the device
                self.blit_building(surface, behind, dx=shake if (t // 50) % 2 else -shake)
            for name, ms in BURSTS:
                if t < ms:
                    pop = 1 + 0.2 * (1 - ease_out(t / 140)) if self.fancy else 1.0
                    self.draw_burst(surface, name, pop)
                    break
                t -= ms
        elif step == "after":
            fall = (1 - ease_back(t / 280)) * -10 if self.fancy else 0
            self.blit_building(surface, BUILDINGS[self.stage + 1], dy=fall,
                               sy=0.94 if 230 < t < 330 else 1.0)
            if not self._dusted and t >= 230:
                self._dusted = True
                for x, d in ((2, -1), (BUILDING_RIGHT - 2, 1)):
                    self.burst_bits(x * DOT, LCD * DOT - 3, 6, DUST, speed=(0.6, 1.8), up=0.6, gravity=0.04,
                                    life=(10, 18), size=(2, 3), spread=((0.5 - 0.5 * d) * 3.14159 - 0.4,
                                                                        (0.5 - 0.5 * d) * 3.14159 + 0.4))
            if pygame.time.get_ticks() - self._smoke_at > 160:
                self._smoke_at = pygame.time.get_ticks()
                top = {1: 9, 2: 21}.get(self.stage + 1, 21)
                self.burst_bits(self._bits_rng.randint(3, 13) * DOT, top * DOT, 1, SMOKE, speed=(0.1, 0.3),
                                up=0.5, gravity=-0.01, life=(14, 22), size=(2, 4))
        elif step == "won":
            k = (t % 600) / 600
            jump = 10 * hop(k) if self.fancy else 0
            land = k < 0.08 or k > 0.92
            if not self._dusted:
                self._dusted = True
                self.fx.sparkle(*self.at(LCD / 2, PET_ROW + 4), 10, YELLOW)
            self.shadow(surface, middle + PET_DOTS / 2, LCD, 12)
            self.draw_pet(surface, PetFrame.HAPPY, middle, PET_ROW, dy=-jump,
                          sx=1.1 if land else 1.0, sy=0.9 if land else 1.0)

    def draw_burst(self, surface, name, pop):
        """A burst's picture popping about its middle."""
        pic = self.sprite(name)
        shown = self.variant(pic, name, pop, pop)
        x, y = self.at(0, 0)
        w, h = pic.get_size()
        surface.blit(shown, (x + (w - shown.get_width()) // 2, y + (h - shown.get_height()) // 2))

    def draw_margins(self, surface):
        """The stages' lamps top left, the stops' under the LCD."""
        self.draw_lamps(surface, LCD_X + 6, LCD_Y // 2, 3, self.cleared)
        lit = self.stop + (1 if self.step == "hold" and self.hit else 0)
        if self.step not in ("aim", "hold"):
            lit = 3
        pop = (self.stop, min(1.0, self.elapsed() / 260)) if self.step == "hold" and self.hit else None
        self.draw_lamps(surface, 120, 240 - LCD_Y // 2, 3, lit, colour=AMBER, rim=(193, 80, 70), pitch=14,
                        pop=pop, centred=True)
