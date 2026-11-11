"""
Head to Head - the strikes (an OEM minigame on the DM20; UI rework 3.0,
minigame rework 2026-11-07).

Five strikes. Each strike the sparring partner on the left fires along one of
two lanes (its pattern: ``PATTERNS``, one after another between plays) and
the player's Digimon on the right answers with UP (the upper lane) or DOWN
(the lower one; a click or a tap on the on-screen arrows in the pointer
modes). Answered in the other lane, the player's shot gets through: a strike
won. In the same lane the two shots meet in the middle and burst: a strike
lost. 5 won is EXCELLENT, 4 GREAT, 3 GOOD, fewer BAD (``get_attack_count``).
The rules, the pattern order, the shots' speed and the flight to the clash
or across are as they were.

The look (owner, 2026-11-07: each minigame its own feel, the DM20 OEM set's
colours, weight and flash for the attacks, no trails, pets that do not move
with the presses):

- the pets at a whole scale on half-dark shadows, breathing out of step; the
  two lanes are their upper and lower halves, steel grooves between them that
  light in the shooter's colour while a strike flies (the partner's cold
  blue, the player's gold, white where they clash);
- a shot leaves with a lunge and a muzzle flash (``battle.attack_fx``); a
  strike that gets through strikes the partner (a hit burst, it flashes and
  is knocked back) while its shot fizzles at the player's side; a clash
  bursts in the middle and shakes the screen;
- the five strikes sit in a steel plate along the bottom: each played strike
  turns into a gold star (won) or a cold cross (lost), the next one bobs;
- the arrows: small lane marks by the player's Digimon (UP, DOWN), and in the
  pointer modes two buttons in the Dummy prompt's colours, pressed when used;
- the result is a score card (the two heads, the strikes won VS lost) drawn
  at 1x in the banners' pixel font; the minigame's banners (the DM20_OEM set)
  play over it from HeadToHeadTraining.

Everything is drawn at 1x and scaled whole: the lanes and the plate are
cached pictures (colour keys with RLE), a frame is a few small blits. The
on-screen arrows are Buttons in the scene's UIManager while the strikes are
played (the pointer finds them there), removed by ``release()`` when they end.
"""
import pygame

from battle import combat_constants
from battle.attack_fx import AttackFX
from core import runtime_globals
from ui.fx_settings import flashy
import core.constants as constants
from models.animation import PetFrame
from ui import pixel_art
from ui.components.button import Button
from ui.components.minigame_banners import render_word
from ui.minigames.dummy_charge import (COLD_TO, GOOD, GREAT, OUTLINE, PROMPT_DOWN, PROMPT_FACE, RIM,
                                       RIM_DARK, RIM_LIGHT, SLOT, WELL, WHITE)
from ui.ui_manager import UIManager
from utils.asset_utils import image_load

KEY = (255, 0, 255)
#: The effects step at 30 a second
STEP_MS = 33
#: The new art (assets/minigames/head, from utilities/claude/ui_rework/
#: head_mogera/build_art.py): the strike ball (8x8) and the two heads (32x8)
STRIKE_PATH = "assets/minigames/head/strike.png"
HEADS_PATH = "assets/minigames/head/heads.png"
HEAD_RECTS = (pygame.Rect(2, 0, 8, 8), pygame.Rect(22, 0, 8, 8))
#: The partner's colour and the player's
PARTNER, PLAYER = COLD_TO, GOOD
LOST = (124, 132, 156)
#: A shot leaving: the pet's lunge toward the other (1x pixels a step), and
#: a struck pet knocked back
LUNGE = (3, 5, 4, 2, 1)
KNOCK = (-4, -5, -4, -3, -2, -1)
FLASH_STEPS = 3
#: Steps a strike's mark pops on the plate
MARK_POP = 6


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _keyed(surface):
    """*surface* (per-pixel alpha) on a colour key with RLE: drawn with no
    per-pixel alpha; half-transparent pixels count as drawn."""
    w, h = surface.get_size()
    empty = pygame.mask.from_surface(surface, 127)
    empty.invert()
    out = pygame.Surface((w, h))
    out.fill((0, 0, 0))
    out.blit(surface, (0, 0))
    out.blit(empty.to_surface(setcolor=KEY + (255,), unsetcolor=(0, 0, 0, 0)), (0, 0))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def _lit(surface):
    """*surface* (per-pixel alpha) lit up, a hit's flash: every colour
    pushed toward white, its detail kept; on a colour key."""
    out = surface.copy()
    out.fill((150, 150, 150), special_flags=pygame.BLEND_RGB_ADD)
    return _keyed(out)


def _canvas(w, h):
    out = pygame.Surface((max(1, w), max(1, h)))
    out.fill(KEY)
    return out


def _finish(surface, scale):
    out = pixel_art.upscale(surface, scale)
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def _arrow(surface, cx, cy, up, color, size=3, outline=None):
    """A solid arrow head *size* rows tall, pointing up or down, with a 1px
    *outline* round it."""
    if outline is not None:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            _arrow(surface, cx + dx, cy + dy, up, outline, size)
    for j in range(size):
        row = j if up else size - 1 - j
        surface.fill(color, (cx - row, cy - size // 2 + j, 2 * row + 1, 1))


class HeadCharge:
    """
    Head-to-Head charge minigame - extracted from head training for cleaner separation.
    Handles pattern matching, pet attacks, and strikes counter.
    """

    PATTERNS = [
        "ABABB", "BBAAB", "BAABB",
        "ABBAA", "BABAB", "ABABA"
    ]

    def __init__(self, ui_manager: UIManager, left_pet=None, right_pet=None, left_attack_sprite=None,
                 right_attack_sprite=None, fx=None):
        """Initialize the head charge minigame. *fx*: the training's AttackFX
        (the minigame draws its own when none is given)."""
        self.ui_manager = ui_manager
        if self.ui_manager is None:
            raise ValueError("UIManager cannot be None")

        self.left_pet = left_pet
        self.right_pet = right_pet
        self.left_attack_sprite = left_attack_sprite
        self.right_attack_sprite = right_attack_sprite
        self.fx = fx if fx is not None else AttackFX()
        self._own_fx = fx is None

        from utils.sprite_utils import snap_pet_sprite_size
        # The rules' size (the shots start at its edge, as they always did)
        # and the pets' drawn size: the 16x16 art at 3x on a 240 screen, the
        # two lanes its upper and lower halves.
        self.pet_size = snap_pet_sprite_size(36 * runtime_globals.UI_SCALE)
        self.draw_size = snap_pet_sprite_size(48 * runtime_globals.UI_SCALE)

        self.pattern = ""
        self.current_index = 0
        self.victories = 0
        self.failures = 0
        self.results = []
        self.player_input = None
        self.is_collision = False
        self.attack_positions = []

        self._sprite_cache = {}
        self._pictures = {}
        self._tick = 0
        self._last = pygame.time.get_ticks()
        self._fired_tick = None
        self._struck = {}           # "left"/"right" -> tick struck
        self._pressed = {}          # "UP"/"DOWN" -> steps left
        self._marks = {}            # strike index -> steps left of its pop
        self._lanes_lit = ()

        if self.left_pet and self.right_pet:
            self._cache_pets()
        if self.left_attack_sprite is not None:
            self.left_attack_sprite = pygame.transform.flip(self.left_attack_sprite, True, False)
            self._sprite_cache["left_shot"] = _keyed(self.left_attack_sprite)
        if self.right_attack_sprite is not None:
            self._sprite_cache["right_shot"] = _keyed(self.right_attack_sprite)
        # Kept for callers of the old attribute
        self.left_attack_sprite_flipped = self.left_attack_sprite

        # The pointer's UP and DOWN (UI coordinates, 240 base), above and
        # below the lanes; drawn by the minigame itself
        ui_base, button_size = 240, 30
        center_x = (ui_base - button_size) // 2
        self.up_button = Button(center_x, 40, button_size, button_size, "",
                                callback=lambda: self.handle_button_press("UP"), draw_background=False)
        self.down_button = Button(center_x, ui_base - button_size - 40, button_size, button_size, "",
                                  callback=lambda: self.handle_button_press("DOWN"), draw_background=False)
        self.ui_manager.add_component(self.up_button)
        self.ui_manager.add_component(self.down_button)

        # Internal state
        self.phase = "charge"  # charge, attack_move, result
        self.frame_counter = 0
        self._layout()
        self.select_pattern()

    # ------------------------------------------------------------ setup
    def _cache_pets(self):
        """The two pets' attack frames at the drawn size, on colour keys,
        and lit (struck) copies; the left one faces right (its own
        right-facing frames where the set has them, else mirrored)."""
        size = self.draw_size
        right_pairs = runtime_globals.pet_sprites_right.get(self.left_pet) or {}
        for side, pet in (("left", self.left_pet), ("right", self.right_pet)):
            frames = runtime_globals.pet_sprites.get(pet) or []
            for frame in (PetFrame.ATK1, PetFrame.ATK2):
                sprite = frames[frame.value] if frame.value < len(frames) else None
                if sprite is None:
                    sprite = frames[0] if frames else None
                if sprite is None:
                    continue
                if side == "left":
                    own = right_pairs.get(sprite)
                    sprite = own if own is not None else pygame.transform.flip(sprite, True, False)
                scaled = pygame.transform.scale(sprite, (size, size))
                self._sprite_cache[(side, frame)] = _keyed(scaled)
                self._sprite_cache[(side, frame, "lit")] = _lit(scaled)

    def _layout(self):
        """Where everything stands on this screen (screen pixels)."""
        s = runtime_globals.UI_SCALE
        w, h = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
        size = self.draw_size
        self.left_x = int(5 * s)
        self.right_x = w - size - int(5 * s)
        self.pet_y = h // 2 - size // 2
        self.lane_centres = (self.pet_y + size // 4, self.pet_y + 3 * size // 4)
        right = self._sprite_cache.get("right_shot")
        shot_h = right.get_height() if right is not None else size // 2
        #: The upper lane's top, where the player's shot flies when UP (the
        #: tests read it)
        self.left_y = self.lane_centres[0] - shot_h // 2
        self.right_y = self.pet_y

    # ------------------------------------------------------------ play
    def select_pattern(self):
        """Select a new pattern for the training sequence"""
        last = runtime_globals.last_headtohead_pattern
        runtime_globals.last_headtohead_pattern = (last + 1) % 6
        self.pattern = self.PATTERNS[runtime_globals.last_headtohead_pattern]
        self.current_index = 0

    def update(self):
        """Update minigame state"""
        self._advance()
        if self.phase == "attack_move":
            self.move_attacks()

    def release(self):
        """The strikes are over (or left): the arrows leave the scene's
        UIManager (it keeps the focus right)."""
        for button in (self.up_button, self.down_button):
            if button in self.ui_manager.components:
                self.ui_manager.remove_component(button)

    def handle_button_press(self, direction):
        """Handle button press from UI buttons"""
        if self.phase == "charge":
            self._pressed[direction] = 5
            if direction == "UP":
                self.player_input = "B"
                self.start_attack()
            elif direction == "DOWN":
                self.player_input = "A"
                self.start_attack()

    def handle_event(self, event):
        """Handle input events for the head charge minigame"""
        if not isinstance(event, tuple) or len(event) != 2:
            return False

        event_type, event_data = event

        if event_type == "LCLICK" and (runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE or runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE):
            if event_data and "pos" in event_data:
                mouse_pos = event_data["pos"]
                if self.up_button.rect.collidepoint(mouse_pos):
                    self.handle_button_press("UP")
                    return True
                elif self.down_button.rect.collidepoint(mouse_pos):
                    self.handle_button_press("DOWN")
                    return True

        if self.phase == "charge":
            if event_type in ("UP", "DOWN"):
                self.handle_button_press(event_type)
                return True
        return False

    @staticmethod
    def lane_y(letter, y_up, y_down):
        """The lane a shot answering *letter* flies along: "B" (UP) the
        upper one, "A" (DOWN) the lower."""
        return y_up if letter == "B" else y_down

    def _shot_y(self, letter, side):
        """The top of *side*'s shot in the lane of *letter*."""
        shot = self._sprite_cache.get(side + "_shot")
        shot_h = shot.get_height() if shot is not None else self.draw_size // 2
        up, down = self.lane_centres
        return self.lane_y(letter, up - shot_h // 2, down - shot_h // 2)

    def start_attack(self):
        """Start the attack animation sequence"""
        self.phase = "attack_move"
        self.attack_positions.clear()

        left_dir = self.pattern[self.current_index]
        right_dir = self.player_input

        # The shots start where they always did: at the edge of the pets'
        # rule size, so the strike flies as long as before
        left_x = self.pet_size + (5 * runtime_globals.UI_SCALE)
        right_x = runtime_globals.SCREEN_WIDTH - self.pet_size - (5 * runtime_globals.UI_SCALE)

        # UP answers "B" and DOWN "A" (handle_event), so "B" is the upper
        # lane: UP used to fire along the lower one.
        self.attack_positions.append([self.left_attack_sprite, [left_x, self._shot_y(left_dir, "left")]])
        self.attack_positions.append([self.right_attack_sprite, [right_x, self._shot_y(right_dir, "right")]])

        self.is_collision = (left_dir == right_dir)
        self._fire(left_dir, right_dir)

    def move_attacks(self):
        """Update attack positions and check for completion"""
        finished = False
        if self.is_collision:
            finished = self.update_collision()
        else:
            finished = self.update_cross_attack()
        if finished:
            self.process_attack_result()

    def update_collision(self):
        """Update attacks for a collision (meet in center)"""
        target_x = runtime_globals.SCREEN_WIDTH // 2 - int(12 * runtime_globals.UI_SCALE)
        for atk in self.attack_positions:
            sprite, (x, y) = atk
            if x < target_x:
                x += combat_constants.ATTACK_SPEED * (30 / constants.FRAME_RATE)
            elif x > target_x:
                x -= combat_constants.ATTACK_SPEED * (30 / constants.FRAME_RATE)
            atk[1] = (x, y)
        left_x = self.attack_positions[0][1][0]
        right_x = self.attack_positions[1][1][0]
        return (
            abs(left_x - target_x) <= int(10 * runtime_globals.UI_SCALE)
            and abs(right_x - target_x) <= int(10 * runtime_globals.UI_SCALE)
        )

    def update_cross_attack(self):
        """Update attacks for cross fire (no collision)"""
        self.attack_positions[0][1] = (
            self.attack_positions[0][1][0] + combat_constants.ATTACK_SPEED * (30 / constants.FRAME_RATE),
            self.attack_positions[0][1][1]
        )
        self.attack_positions[1][1] = (
            self.attack_positions[1][1][0] - combat_constants.ATTACK_SPEED * (30 / constants.FRAME_RATE),
            self.attack_positions[1][1][1]
        )
        return (
            self.attack_positions[0][1][0] >= runtime_globals.SCREEN_WIDTH - runtime_globals.PET_WIDTH - (5 * runtime_globals.UI_SCALE)
            or self.attack_positions[1][1][0] <= runtime_globals.PET_WIDTH + (5 * runtime_globals.UI_SCALE)
        )

    def process_attack_result(self):
        """Process the result of an attack and advance to next pattern"""
        correct = self.pattern[self.current_index] != self.player_input
        self._land(correct)
        if correct:
            runtime_globals.game_sound.play("attack_hit")
            self.victories += 1
        else:
            runtime_globals.game_sound.play("attack_fail")
            self.failures += 1
        self.results.append(correct)
        self._marks[self.current_index] = MARK_POP

        self.current_index += 1
        if self.current_index >= len(self.pattern):
            self.phase = "result"
            self.frame_counter = 0
            runtime_globals.game_console.log(f"Head-to-Head training done: {self.victories} wins, {self.failures} fails")
        else:
            self.phase = "charge"
            self.attack_positions.clear()

    # ------------------------------------------------------------ effects
    def _advance(self):
        now = pygame.time.get_ticks()
        steps = (now - self._last) // STEP_MS
        if steps <= 0:
            return
        self._last += steps * STEP_MS
        for _ in range(min(steps, 6)):
            self._tick += 1
            self._pressed = {k: n - 1 for k, n in self._pressed.items() if n > 1}
            self._marks = {k: n - 1 for k, n in self._marks.items() if n > 1}

    def _fire(self, left_dir, right_dir):
        """Both shots leave: lunges, muzzle flashes, the lanes lit."""
        self._advance()
        self._fired_tick = self._tick
        up, down = self.lane_centres
        size = self.draw_size
        left_lane = up if left_dir == "B" else down
        right_lane = up if right_dir == "B" else down
        self.fx.launch(self.left_x + size, left_lane, 1, direction=1)
        self.fx.launch(self.right_x, right_lane, 1, direction=-1)
        self._lanes_lit = (left_dir, right_dir) if flashy() else ()

    def _land(self, correct):
        """The strike lands: through to the partner (won) or a clash in
        the middle (lost)."""
        self._advance()
        s = runtime_globals.UI_SCALE
        if correct:
            sprite, (x, y) = self.attack_positions[1]
            cy = int(y) + (sprite.get_height() // 2 if sprite is not None else 0)
            self.fx.hit(self.left_x + self.draw_size - int(6 * s), cy, 2)
            self._struck["left"] = self._tick
            # The partner's shot fizzles out at the player's side
            sprite, (x, y) = self.attack_positions[0]
            w = sprite.get_width() if sprite is not None else 0
            hh = sprite.get_height() // 2 if sprite is not None else 0
            self.fx.sparkle(int(x) + w, int(y) + hh, 6, PARTNER)
        else:
            cx = runtime_globals.SCREEN_WIDTH // 2
            sprite, (x, y) = self.attack_positions[1]
            cy = int(y) + (sprite.get_height() // 2 if sprite is not None else 0)
            self.fx.hit(cx, cy, 3)
            self._struck["clash"] = self._tick
        self._lanes_lit = ()

    # ------------------------------------------------------------ pictures
    def _lanes(self):
        """The two lanes between the pets: steel grooves with ticks, a mark
        where strikes clash (1x, cached per screen)."""
        s = max(1, int(runtime_globals.UI_SCALE))
        key = ("lanes", runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, s)
        picture = self._pictures.get(key)
        if picture is None:
            x0 = (self.left_x + self.draw_size) // s
            x1 = self.right_x // s
            w = max(8, x1 - x0)
            top = self.pet_y // s
            h = self.draw_size // s
            out = _canvas(w, h)
            for centre in (h // 4, 3 * h // 4):
                y = centre - 2
                out.fill(OUTLINE, (0, y - 1, w, 6))
                out.fill(WELL, (0, y, w, 4))
                out.fill(RIM_DARK, (0, y, w, 1))
                out.fill(RIM, (0, y + 4, w, 1))
                for x in range(3, w - 2, 6):
                    out.fill(SLOT, (x, y + 1, 2, 2))
            mid = w // 2
            for j in range(h // 4 + 4, 3 * h // 4 - 3, 2):
                out.fill(RIM_DARK, (mid, j, 1, 1))
            picture = (_finish(out, s), x0 * s, top * s)
            self._pictures[key] = picture
        return picture

    def _lane_glow(self, color, width, s):
        key = ("glow", color, width, s)
        picture = self._pictures.get(key)
        if picture is None:
            out = pygame.Surface((max(1, width), 2))
            out.fill(color)
            out.fill(_mix(color, WHITE, 0.6), (0, 0, width, 1))
            picture = self._pictures[key] = pixel_art.upscale(out, s)
        return picture

    def _strike_ball(self):
        ball = self._pictures.get("ball")
        if ball is None:
            try:
                ball = image_load(STRIKE_PATH).convert_alpha()
            except (OSError, pygame.error):
                ball = pygame.Surface((8, 8), pygame.SRCALPHA)
                pygame.draw.circle(ball, GREAT, (4, 4), 3)
            self._pictures["ball"] = ball
        return ball

    def _plate(self):
        """The five strikes in a steel plate (1x): the played ones a gold
        star or a cold cross, the next one lifted; cached per state."""
        s = max(1, int(runtime_globals.UI_SCALE))
        bob = (self._tick // 8) % 2 if self.phase == "charge" else 0
        state = (tuple(self.results), self.current_index, bob,
                 tuple(sorted((k, n > MARK_POP // 2) for k, n in self._marks.items())), s)
        cached = self._pictures.get("plate")
        if cached is not None and cached[0] == state:
            return cached[1]
        slots = len(self.pattern) or 5
        cell = 13
        w, h = slots * cell + 5, 17
        out = _canvas(w, h)
        out.fill(OUTLINE, (1, 0, w - 2, h))
        out.fill(OUTLINE, (0, 1, w, h - 2))
        out.fill(RIM, (1, 1, w - 2, h - 2))
        out.fill(RIM_LIGHT, (2, 1, w - 4, 1))
        out.fill(RIM_LIGHT, (1, 2, 1, h - 4))
        out.fill(RIM_DARK, (2, h - 2, w - 4, 1))
        out.fill(RIM_DARK, (w - 2, 2, 1, h - 4))
        ball = self._strike_ball()
        for i in range(slots):
            x, y = 3 + i * cell, 3
            pop = self._marks.get(i, 0) > MARK_POP // 2
            out.fill(OUTLINE, (x, y, cell - 2, cell - 2))
            if i < len(self.results):
                won = self.results[i]
                face = _mix(GOOD, (60, 40, 0), 0.55) if won else (34, 38, 56)
                out.fill(WHITE if pop else face, (x + 1, y + 1, cell - 4, cell - 4))
                cx, cy = x + (cell - 2) // 2, y + (cell - 2) // 2
                if won:
                    color = GOOD if not pop else GREAT
                    out.fill(color, (cx - 3, cy, 7, 1))
                    out.fill(color, (cx, cy - 3, 1, 7))
                    out.fill(color, (cx - 1, cy - 1, 3, 3))
                    out.fill(WHITE, (cx, cy, 1, 1))
                else:
                    for d in range(-2, 3):
                        out.fill(LOST, (cx + d, cy + d, 1, 1))
                        out.fill(LOST, (cx + d, cy - d, 1, 1))
            else:
                out.fill(WELL, (x + 1, y + 1, cell - 4, cell - 4))
                lift = bob if i == self.current_index else 0
                pic = ball
                if i > self.current_index:
                    pic = ball.copy()
                    pic.fill((70, 70, 70), special_flags=pygame.BLEND_RGB_SUB)
                out.blit(pic, (x + (cell - 2) // 2 - 4, y + 1 - lift))
        picture = _finish(out, s)
        self._pictures["plate"] = (state, picture)
        return picture

    def _hints(self, s):
        """The lane marks by the player's Digimon: an arrow for each lane,
        its key's colour (lit while chosen, blinking while waiting)."""
        lit_lane = self._lanes_lit[1] if self._lanes_lit else None
        waiting = self.phase == "charge" and (self._tick // 10) % 2 == 0
        key = ("hints", lit_lane, waiting, s)
        picture = self._pictures.get(key)
        if picture is None:
            idle = RIM_LIGHT if waiting else RIM
            picture = self._pictures[key] = []
            for letter, up_arrow in (("B", True), ("A", False)):
                color = PLAYER if lit_lane == letter else idle
                pic = _canvas(9, 6)
                _arrow(pic, 4, 3, up_arrow, color, 4, outline=OUTLINE)
                picture.append(_finish(pic, s))
        return picture

    def _button(self, up, pressed, s):
        """An on-screen arrow (pointer modes): the Dummy prompt's face, an
        arrow, sunk while pressed."""
        key = ("button", up, pressed, s)
        picture = self._pictures.get(key)
        if picture is None:
            size = 30
            out = _canvas(size, size + 1)
            top = 1 if pressed else 0
            face = PROMPT_DOWN if pressed else PROMPT_FACE
            if not pressed:
                out.fill(OUTLINE, (2, size, size - 4, 1))
            out.fill(OUTLINE, (2, top, size - 4, size))
            out.fill(OUTLINE, (0, top + 2, size, size - 4))
            out.fill(OUTLINE, (1, top + 1, size - 2, size - 2))
            out.fill(face, (2, top + 2, size - 4, size - 4))
            out.fill(_mix(face, WHITE, 0.4), (3, top + 2, size - 6, 1))
            out.fill(_mix(face, (0, 0, 0), 0.25), (3, top + size - 3, size - 6, 1))
            _arrow(out, size // 2, top + size // 2, up, WHITE, 8, outline=OUTLINE)
            picture = self._pictures[key] = _finish(out, s)
        return picture

    # ------------------------------------------------------------ drawing
    def draw(self, surface):
        """Draw the head charge minigame components"""
        self._advance()
        if self.phase == "result":
            self.draw_result(surface)
        else:
            self.draw_lanes(surface)
            self.draw_pets(surface)
            if self.phase == "attack_move":
                self.draw_attacks(surface)
            self.draw_strikes_counter(surface)

            # The on-screen arrows in the pointer modes
            mouse_enabled = (runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE or runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE)
            if mouse_enabled:
                s = max(1, int(runtime_globals.UI_SCALE))
                for button, up, name in ((self.up_button, True, "UP"), (self.down_button, False, "DOWN")):
                    pic = self._button(up, name in self._pressed, s)
                    rect = button.rect
                    surface.blit(pic, (rect.centerx - pic.get_width() // 2, rect.centery - pic.get_height() // 2))
        if self._own_fx:
            self.fx.draw(surface)
            self.fx.apply_shake(surface)

    def draw_lanes(self, surface):
        """The lanes, lit in the shooters' colours while a strike flies."""
        s = max(1, int(runtime_globals.UI_SCALE))
        picture, x, y = self._lanes()
        surface.blit(picture, (x, y))
        if self._lanes_lit:
            left_dir, right_dir = self._lanes_lit
            width = picture.get_width() // s
            for letter in set(self._lanes_lit):
                if left_dir == right_dir:
                    color = WHITE if (self._tick // 6) % 2 else PLAYER     # 0.2 s a state
                else:
                    color = PARTNER if letter == left_dir else PLAYER
                centre = self.lane_centres[0] if letter == "B" else self.lane_centres[1]
                surface.blit(self._lane_glow(color, width, s), (x, (centre // s - 1) * s))
        hints = self._hints(s)
        hx = self.right_x - hints[0].get_width() - int(2 * s)
        for i, centre in enumerate(self.lane_centres):
            surface.blit(hints[i], (hx, centre - hints[i].get_height() // 2))

    def draw_strikes_counter(self, surface):
        """The five strikes, in a plate along the bottom."""
        plate = self._plate()
        s = max(1, int(runtime_globals.UI_SCALE))
        x = runtime_globals.SCREEN_WIDTH // 2 - plate.get_width() // 2
        y = runtime_globals.SCREEN_HEIGHT - plate.get_height() - 4 * s
        surface.blit(plate, (x, y))

    def _offset(self, side):
        """*side*'s pet's place this step: breathing, the lunge as it
        fires, knocked back when struck; and whether it flashes."""
        s = runtime_globals.UI_SCALE
        toward = 1 if side == "left" else -1
        dx = dy = 0
        lit = False
        if not flashy():
            return dx, dy, lit                  # Flashy Effects off: they stand still
        if self.phase == "charge" and ((self._tick + (0 if side == "left" else 9)) // 9) % 2:
            dy = int(s)                                     # breathing
        if self.phase == "attack_move" and self._fired_tick is not None:
            r = self._tick - self._fired_tick
            if 0 <= r < len(LUNGE):
                dx += int(LUNGE[r] * toward * s)
        struck = self._struck.get(side)
        if struck is not None:
            r = self._tick - struck
            if 0 <= r < len(KNOCK):
                dx += int(KNOCK[r] * toward * s)
            lit = 0 <= r < FLASH_STEPS
        clash = self._struck.get("clash")
        if clash is not None and 0 <= self._tick - clash < 3:
            dx -= int(2 * toward * s)
        return dx, dy, lit

    def draw_pets(self, surface):
        """The two pets facing each other on their shadows: ATK1 waiting,
        ATK2 as they strike."""
        self._layout()
        frame = PetFrame.ATK2 if self.phase == "attack_move" else PetFrame.ATK1
        size = self.draw_size
        for side, x in (("left", self.left_x), ("right", self.right_x)):
            dx, dy, lit = self._offset(side)
            sprite = (self._sprite_cache.get((side, frame, "lit")) if lit else None) \
                or self._sprite_cache.get((side, frame)) or self._sprite_cache.get((side, PetFrame.ATK1))
            self.fx.shadow(surface, x + size // 2, self.pet_y + size + int(runtime_globals.UI_SCALE), int(size * 0.6))
            if sprite is not None:
                surface.blit(sprite, (x + dx, self.pet_y + dy))

    def draw_attacks(self, surface):
        """Draw the attack sprites moving across screen (no trails)"""
        for side, (sprite, (x, y)) in zip(("left", "right"), self.attack_positions):
            picture = self._sprite_cache.get(side + "_shot") or sprite
            if picture is not None:
                surface.blit(picture, (int(x), int(y)))

    # ------------------------------------------------------------ the result
    def _heads(self):
        heads = self._pictures.get("heads")
        if heads is None:
            try:
                art = image_load(HEADS_PATH).convert_alpha()
                heads = [art.subsurface(r).copy() for r in HEAD_RECTS]
            except (OSError, pygame.error, ValueError):
                heads = [pygame.Surface((8, 8), pygame.SRCALPHA) for _ in HEAD_RECTS]
            self._pictures["heads"] = heads
        return heads

    def score_picture(self, big=True):
        """The score at 1x: the two heads (the player's strikes won under
        the first, lost under the second) and VS; *big* for the score card,
        else the row under a banner. Keyed on KEY."""
        s = max(1, int(runtime_globals.UI_SCALE))
        key = ("score", big, self.victories, self.failures, s)
        picture = self._pictures.get(key)
        if picture is not None:
            return picture
        k = 3 if big else 2
        block = 4 if big else 3
        heads = [pixel_art.upscale(h, k) for h in self._heads()]
        wins = render_word(str(self.victories), block, (WHITE, _mix(GOOD, WHITE, 0.4), GOOD), (60, 36, 0))
        losses = render_word(str(self.failures), block, (WHITE, (198, 206, 226), LOST), (18, 20, 34))
        vs = render_word("VS", 2 if big else 1, (WHITE, RIM_LIGHT, RIM), OUTLINE, gap=1)
        col = max(heads[0].get_width(), wins.get_width()) + 4
        pad = 7 if big else 0
        w = 2 * col + vs.get_width() + 12 + 2 * pad
        h = heads[0].get_height() + wins.get_height() + 4 + 2 * pad
        out = _canvas(w, h)
        if big:
            # A steel card, as the Dummy bar's casing
            out.fill(OUTLINE, (1, 0, w - 2, h))
            out.fill(OUTLINE, (0, 1, w, h - 2))
            out.fill(RIM, (1, 1, w - 2, h - 2))
            out.fill(RIM_LIGHT, (2, 1, w - 4, 1))
            out.fill(RIM_LIGHT, (1, 2, 1, h - 4))
            out.fill(RIM_DARK, (2, h - 2, w - 4, 1))
            out.fill(RIM_DARK, (w - 2, 2, 1, h - 4))
            out.fill(OUTLINE, (3, 3, w - 6, h - 6))
            out.fill(WELL, (4, 4, w - 8, h - 8))
            out.fill(SLOT, (4, 4 + heads[0].get_height() + pad - 4, w - 8, 1))
        for i, (head, number) in enumerate(((heads[0], wins), (heads[1], losses))):
            cx = pad + col // 2 if i == 0 else w - pad - col // 2
            out.blit(head, (cx - head.get_width() // 2, pad))
            out.blit(number, (cx - number.get_width() // 2, pad + head.get_height() + 3))
        out.blit(vs, (w // 2 - vs.get_width() // 2, pad + heads[0].get_height() + 3 + wins.get_height() // 2
                      - vs.get_height() // 2))
        picture = self._pictures[key] = _finish(out, s)
        return picture

    def draw_result(self, surface):
        """The score card: the heads and the strikes won VS lost, in the
        middle (the banner comes after it, HeadToHeadTraining.draw_result)."""
        picture = self.score_picture(True)
        surface.blit(picture, (runtime_globals.SCREEN_WIDTH // 2 - picture.get_width() // 2,
                               runtime_globals.SCREEN_HEIGHT // 2 - picture.get_height() // 2))

    # ------------------------------------------------------------ outcome
    def is_complete(self):
        """Check if the minigame is complete"""
        return self.phase == "result"

    def check_victory(self):
        """Check if player won the minigame"""
        return self.victories > self.failures

    def get_attack_count(self):
        """
        Map victories (out of 5 hits) to attack count:
          5 wins -> 3
          4 wins -> 2
          3 wins -> 1
          <3 wins -> 0 (defeat)
        """
        wins = max(0, min(self.victories, 5))
        if wins >= 5:
            return 3
        if wins == 4:
            return 2
        if wins == 3:
            return 1
        return 0
