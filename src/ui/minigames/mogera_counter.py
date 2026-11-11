"""
Mogera Counter Minigame - Phase 1 of Mogera Training
Players must counter 5 random attacks (top/bottom) by pressing UP/DOWN in time

The rules and timings are as they were: five Anti-G shots, each after a
second's pause, fly in from the left along the upper or the lower lane; UP
or DOWN (a click or a tap on the on-screen arrows) fires the Digimon's own
attack back along that lane, once a shot; the right lane meets the shot and
counters it, the wrong one flies past and the shot strikes.

The look (minigame rework, 2026-11-07; the DMGZ's own sprites, shaded:
assets/minigames/mogera, from utilities/claude/ui_rework/head_mogera/
build_art.py): two lanes in M.O.G.E.R.A.'s steel blue with hazard chevrons,
far enough apart to tell; at the left edge two hatches in WARNING's black and
yellow that flash before each shot (both: the lane shows only when the shot
does); the shot's lane lights; a counter bursts (the device's hit sprites,
the shared AttackFX flash and sparks), a shot that strikes flashes the
Digimon and knocks it back; a tally of the five shots along the bottom (CLEAR
cyan countered, ERROR red struck); the lane arrows by the Digimon light as
pressed; in the pointer modes two buttons of the same look. Drawn at 1x and
scaled whole; the lanes, hatches and tally are cached pictures on colour
keys. The arrows are Buttons in the scene's UIManager while the counter is
played (the pointer finds them there), removed by ``release()``.

With Gameplay > Flashy Effects off (2026-11-11) nothing on it blinks or
lights on a press: the hatches and the shot's lane are lit steady, the tally's
slots change without a flash, the arrows stay as they are. What is left is
the device's: the shot, the Digimon's counter, the two hit sprites.

Against the recording (dmgz_mogera, 15:40): the device has no READY; its
five Anti-G shots come about 1.7 s apart (15:40.25, 42.0, 43.5, 45.25, 47.0),
each countered one a red spot then the burst for about 0.75 s. Ours: a second's
wait, the flight, half a second of the hit: about 2.1 s a countered shot
(unchanged).
"""
import random
import pygame
from ui.ui_manager import UIManager
from ui.components.button import Button
from core import game_globals, runtime_globals
from ui.fx_settings import flashy
from models.animation import PetFrame
import core.constants as constants
from battle.attack_fx import AttackFX
from ui import pixel_art
from ui.minigames.head_charge import _arrow, _canvas, _finish, _keyed, _lit, _mix
from utils.asset_utils import image_load
from utils.pygame_utils import load_attack_sprites, module_attack_sprites
from utils.module_utils import get_module
from utils.sprite_utils import snap_pet_sprite_size

KEY = (255, 0, 255)
STEP_MS = 33
#: The DMGZ's colours: its black LCD, M.O.G.E.R.A.'s steel blues, WARNING's
#: yellow, CLEAR's cyan, ERROR's red
LCD = (6, 7, 10)
STEEL_DARK, STEEL, STEEL_LIGHT = (24, 56, 74), (33, 97, 132), (82, 134, 165)
HAZARD = (255, 215, 0)
CLEAR = (0, 190, 231)
ERROR = (255, 44, 16)
WHITE = (255, 255, 255)
ART = "assets/minigames/mogera/"
#: A struck Digimon's knock back (1x pixels a step) and flash (steps)
KNOCK = (5, 6, 5, 3, 2, 1)
FLASH_STEPS = 3
#: Steps the hatches flash before a shot comes
WARN_STEPS = 12


class MogeraCounter:
    """Counter minigame for Mogera training phase 1"""

    def __init__(self, ui_manager: UIManager, pet, fx=None):
        self.ui_manager = ui_manager
        self.pet = pet
        self.phase = "active"
        self.frame_counter = 0
        self.fx = fx if fx is not None else AttackFX()
        self._own_fx = fx is None

        # Attack configuration
        self.total_attacks = 5
        self.countered_attacks = 0
        self.attacks = self._generate_attacks()
        self.current_attack_index = 0
        self.attack_x = -1000  # Start off screen, will be set to 0 after delay
        self.results = []      # per shot: True countered, False struck

        # Frame-rate independent speeds (baseline 30fps, pixels per second approach)
        # At 30fps: 3 pixels per frame = 90 pixels per second
        # Scale to actual frame rate: pixels_per_second * (1 / frame_rate)
        self.attack_speed = 4 * runtime_globals.UI_SCALE * (30.0 / constants.FRAME_RATE)  # Slightly slower for more reaction time
        self.counter_attack_speed = 4 * runtime_globals.UI_SCALE * (30.0 / constants.FRAME_RATE)

        # Attack delay system - wait between attacks
        self.attack_delay_duration = int(1.0 * constants.FRAME_RATE)  # 1 second delay between attacks at any frame rate
        self.attack_delay_timer = self.attack_delay_duration  # Start with delay so first attack shows after delay

        # Pet state - stays in TRAIN1 until input, then TRAIN2 while counter attack moves
        self.pet_frame = PetFrame.TRAIN1
        self.has_countered_current = False  # Track if current attack was countered

        # Counter attack animation (pet's attack moving towards incoming attack)
        self.counter_attack_sprite = None
        self.counter_attack_x = 0
        self.counter_attack_y = 0
        self.is_counter_attack_moving = False
        self.counter_attack_lane = None  # 'top' or 'bottom' to track collision lane
        self.counter_input_locked = False  # Prevent multiple inputs per attack

        # Hit animation
        self.last_attack_result = None  # "hit", "miss", or None
        self.hit_animation_timer = 0
        self.hit_animation_duration = int(15 * (constants.FRAME_RATE / 30))  # 0.5 seconds at any frame rate
        self.hit_x = 0
        self.hit_y = 0

        # The device's sprites (shaded), at whole scales of their 8x8 art
        self._scale = max(1, int(runtime_globals.UI_SCALE))
        self.antigrav1_sprite = self._art("antig1.png")
        self.antigrav2_sprite = self._art("antig2.png")
        self.hit1_sprite = self._art("hit1.png")
        self.hit2_sprite = self._art("hit2.png")

        # Get pet's attack sprite
        self.attack_sprites = load_attack_sprites()
        self.module_attack_sprites = module_attack_sprites(pet.module)
        self._counter_picture = None

        # Cache for scaled pet frames per UI scale
        self._pet_frame_cache = {}
        self._cached_pet_size = snap_pet_sprite_size(48 * runtime_globals.UI_SCALE)

        self._pictures = {}
        self._tick = 0
        self._last = pygame.time.get_ticks()
        self._struck_tick = None
        self._pressed = {}
        self._marks = {}

        # Create arrow buttons for mouse mode using UI manager's base coordinate system (240x240)
        ui_base = 240  # UI manager's base resolution
        button_size = 30  # Base size in UI coordinates
        center_x = ui_base // 2 - button_size // 2  # Center horizontally

        # UP button at middle top (same position as head_charge.py)
        up_y = 40  # UI coordinates
        self.arrow_up_button = Button(
            center_x, up_y,
            button_size, button_size, "",
            callback=lambda: self.handle_button_press(("UP", None)), draw_background=False
        )
        ui_manager.add_component(self.arrow_up_button)

        # DOWN button at middle bottom (same position as head_charge.py)
        down_y = ui_base - button_size - 40  # UI coordinates
        self.arrow_down_button = Button(
            center_x, down_y,
            button_size, button_size, "",
            callback=lambda: self.handle_button_press(("DOWN", None)), draw_background=False
        )
        ui_manager.add_component(self.arrow_down_button)

    def _art(self, name):
        """One of the device's sprites (shaded, assets/minigames/mogera; the
        originals are in utilities/DMGZ/originals/mogera) at 3x its 8x8 art
        (the old 24 px at 240) times the screen's whole scale."""
        art = image_load(ART + name).convert_alpha()
        return _keyed(pixel_art.upscale(art, 3 * self._scale))

    def _generate_attacks(self):
        """Generate 5 random attacks (top or bottom)"""
        return [random.choice(["top", "bottom"]) for _ in range(self.total_attacks)]

    def _is_dot_pet(self):
        enable_old = getattr(game_globals.configuration, 'enable_old_sprites', False)
        if not enable_old:
            return False
        mod = get_module(self.pet.module)
        if mod is None:
            return False
        return getattr(mod, 'primary_sprite_format', 'Color') == 'Dot' or getattr(mod, 'secondary_sprite_format', 'HD') == 'Dot'

    def get_attack_sprite(self):
        """Get pet's attack sprite sized to match AntiG sprites"""
        atk_id = str(self.pet.atk_main)
        is_dot = self._is_dot_pet()
        target_size = (self.antigrav1_sprite.get_width(), self.antigrav1_sprite.get_height())

        if self.module_attack_sprites:
            if is_dot:
                dot_sprite = self.module_attack_sprites.get(f"{atk_id}_dot")
                if dot_sprite:
                    return pygame.transform.scale(dot_sprite, target_size)
            sprite = self.module_attack_sprites.get(atk_id)
            if sprite:
                return pygame.transform.scale(sprite, target_size)

        if is_dot:
            dot_sprite = self.attack_sprites.get(f"{atk_id}_dot")
            if dot_sprite:
                return pygame.transform.scale(dot_sprite, target_size)
        default_sprite = self.attack_sprites.get(atk_id)
        if default_sprite:
            return pygame.transform.scale(default_sprite, target_size)
        return None

    # ------------------------------------------------------------ layout
    def _pet_place(self):
        """The Digimon's square (x, y, size) on the screen."""
        pet_size = snap_pet_sprite_size(48 * runtime_globals.UI_SCALE)
        pet_x = runtime_globals.SCREEN_WIDTH - pet_size - int(20 * runtime_globals.UI_SCALE)
        pet_y = runtime_globals.SCREEN_HEIGHT // 2 - pet_size // 2
        return pet_x, pet_y, pet_size

    def lane_centre(self, lane):
        """The middle of *lane* ("top" or "bottom"): by the Digimon's head
        and its feet, far enough apart that the two shots never overlap."""
        _x, pet_y, pet_size = self._pet_place()
        gap = int(4 * runtime_globals.UI_SCALE)
        if lane == "top":
            return pet_y + pet_size // 4 - gap
        return pet_y + 3 * pet_size // 4 + gap

    #========================
    # Update Methods
    #========================

    def update(self):
        """Main update dispatcher"""
        self.frame_counter += 1
        self._advance()

        if self.phase == "active":
            self.update_active()
        elif self.phase == "complete":
            pass

    def release(self):
        """The counter is over (or left): its arrows leave the scene's
        UIManager (it keeps the focus right)."""
        for button in (self.arrow_up_button, self.arrow_down_button):
            if button in self.ui_manager.components:
                self.ui_manager.remove_component(button)

    def update_active(self):
        """Update during active counter phase"""
        if self.current_attack_index >= self.total_attacks:
            self.phase = "complete"
            return

        # Handle attack delay timer - wait before showing next attack
        if self.attack_delay_timer > 0:
            self.attack_delay_timer -= 1
            # When delay finishes, start the attack from the left edge
            if self.attack_delay_timer == 0:
                self.attack_x = 0
            return  # Don't update anything during delay

        # Move incoming attack from left to right (only if it's on screen)
        if self.attack_x >= 0:
            self.attack_x += self.attack_speed

        # Calculate pet position for collision detection
        pet_x, pet_y, pet_size = self._pet_place()

        # Check if attack hit the pet without being countered
        if self.attack_x >= pet_x and not self.has_countered_current:
            self.has_countered_current = True  # Mark as processed
            self.counter_input_locked = True
            self.last_attack_result = "miss"
            self.hit_animation_timer = self.hit_animation_duration
            self.hit_x = pet_x
            current_attack = self.attacks[self.current_attack_index]
            self.hit_y = self.lane_centre(current_attack)
            runtime_globals.game_sound.play("fail")
            self._struck(self.hit_x, self.hit_y)

        # Move counter attack if active
        if self.is_counter_attack_moving:
            self.counter_attack_x -= self.counter_attack_speed

            # Check if counter attack reached the incoming attack (collision)
            # Use sprite widths for accurate collision detection
            counter_sprite_width = self.counter_attack_sprite.get_width() if self.counter_attack_sprite else int(24 * runtime_globals.UI_SCALE)
            current_attack = self.attacks[self.current_attack_index]
            attack_sprite = self.antigrav1_sprite if current_attack == "top" else self.antigrav2_sprite
            attack_sprite_width = attack_sprite.get_width()

            # Check if sprites touch/overlap (counter's left edge + width >= attack's left edge)
            lanes_match = self.counter_attack_lane == current_attack
            if lanes_match and self.counter_attack_x + counter_sprite_width >= self.attack_x and self.counter_attack_x <= self.attack_x + attack_sprite_width:
                # Collision! Calculate position BEFORE moving sprites off screen
                collision_x = (self.counter_attack_x + counter_sprite_width + self.attack_x) // 2
                collision_y = int(self.counter_attack_y + counter_sprite_width // 2)

                # Now remove both sprites
                self.is_counter_attack_moving = False
                self.counter_attack_sprite = None  # Remove counter sprite
                self.attack_x = -1000  # Move attack off screen so it doesn't draw
                self.countered_attacks += 1  # Count successful counter
                self.last_attack_result = "hit"
                self.hit_animation_timer = self.hit_animation_duration
                self.hit_x = collision_x
                self.hit_y = collision_y
                self.has_countered_current = True  # Mark as processed
                self.counter_attack_lane = None
                runtime_globals.game_sound.play("attack_hit")
                self._countered(collision_x, collision_y)

            # Check if counter attack went off near left edge without hitting (miss)
            # Use 20px on 240 baseline = 20 * UI_SCALE
            elif self.counter_attack_x < int(20 * runtime_globals.UI_SCALE):
                # Miss! Counter attack went off screen without hitting
                self.is_counter_attack_moving = False
                self.counter_attack_sprite = None  # Remove counter sprite
                self.counter_attack_lane = None
                # Don't mark has_countered_current here - let incoming attack continue
                runtime_globals.game_sound.play("fail")

        # Check if we should move to next attack
        # Move on when: attack went off screen (missed), or hit animation finished (hit or wrong input)
        should_next = False
        if self.has_countered_current and self.hit_animation_timer == 0 and not self.is_counter_attack_moving:
            # Counter succeeded or failed, hit animation done
            should_next = True
        elif not self.has_countered_current and self.attack_x > runtime_globals.SCREEN_WIDTH:
            # Attack went off screen without being countered (shouldn't happen but failsafe)
            should_next = True

        if should_next:
            self._next_attack()

        # Update hit animation timer
        if self.hit_animation_timer > 0:
            self.hit_animation_timer -= 1
            if self.hit_animation_timer == 0:
                self.last_attack_result = None

    def _next_attack(self):
        """Move to the next attack"""
        if len(self.results) <= self.current_attack_index:
            self.results.append(self.last_attack_result == "hit")
        self.current_attack_index += 1

        # Set attack off screen and start delay timer
        self.attack_x = -1000  # Off screen
        self.attack_delay_timer = self.attack_delay_duration  # Start delay before next attack

        self.has_countered_current = False
        self.counter_input_locked = False
        # Reset to TRAIN1 for the next incoming attack
        self.pet_frame = PetFrame.TRAIN1
        self.is_counter_attack_moving = False
        self.counter_attack_sprite = None
        self.counter_attack_lane = None

        if self.current_attack_index >= self.total_attacks:
            self.phase = "complete"
            runtime_globals.game_console.log(f"[MogeraCounter] Counter phase complete: {self.countered_attacks}/5")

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

    def _countered(self, x, y):
        """A counter lands: the device's hit sprite (drawn), a flash, sparks
        in CLEAR's cyan, the tally's slot lit."""
        self._advance()
        self.fx.hit(int(x), int(y), 1)
        self.fx.sparkle(int(x), int(y), 6, CLEAR)
        self.results.append(True)
        if flashy():
            self._marks[self.current_attack_index] = 6

    def _struck(self, x, y):
        """A shot strikes the Digimon: it flashes and is knocked back."""
        self._advance()
        self._struck_tick = self._tick
        self.fx.hit(int(x), int(y), 1)
        self.fx.shake(3, 6)
        self.results.append(False)
        if flashy():
            self._marks[self.current_attack_index] = 6

    #========================
    # Event Handling
    #========================

    def handle_button_press(self, direction):
        """Handle button press from UI buttons"""
        return self.handle_event(direction)

    def handle_event(self, event):
        """Handle player input for countering attacks"""
        if self.phase != "active" or self.current_attack_index >= self.total_attacks:
            return False

        event_type, event_data = event

        # Handle LCLICK by checking button positions
        if event_type == "LCLICK":
            if event_data and "pos" in event_data:
                mouse_pos = event_data["pos"]
                # Check if mouse is over UP button
                if self.arrow_up_button.rect.collidepoint(mouse_pos):
                    return self._process_counter_input("UP")
                # Check if mouse is over DOWN button
                elif self.arrow_down_button.rect.collidepoint(mouse_pos):
                    return self._process_counter_input("DOWN")
            return False
        elif event_type in ("UP", "DOWN"):
            # Only process keyboard UP/DOWN inputs
            return self._process_counter_input(event_type)

        return False

    def _process_counter_input(self, direction):
        """Process counter input (UP or DOWN)"""
        if flashy():                        # the arrow lights as pressed (a press show)
            self._pressed[direction] = 5
        # Can only counter once per attack
        if self.has_countered_current or self.counter_input_locked:
            return False

        # Can't input during delay or before attack appears
        if self.attack_delay_timer > 0 or self.attack_x < 0:
            return False

        # Player can input from when attack appears until it hits
        if self.attack_x >= 0:
            current_attack = self.attacks[self.current_attack_index]
            lane_from_direction = "top" if direction.upper() == "UP" else "bottom"

            # Check for correct input
            if (direction == "UP" and current_attack == "top") or \
               (direction == "DOWN" and current_attack == "bottom"):
                # Success! Launch counter attack
                self.has_countered_current = True
                self.counter_input_locked = True

                # Change to TRAIN2 animation and stay in it
                self.pet_frame = PetFrame.TRAIN2

                self._launch_counter_attack(current_attack)

                # Play sound
                runtime_globals.game_sound.play("attack")  # Pet attack sound
                return True
            else:
                # Wrong input - DO NOT mark as countered, let incoming attack continue
                # Fire counter attack down the lane the player selected for visual feedback
                self.counter_input_locked = True
                self._launch_counter_attack(lane_from_direction)
                runtime_globals.game_sound.play("attack")
                return False

        return False

    def _launch_counter_attack(self, lane):
        """Create and launch the counter attack projectile on the requested lane."""
        attack_sprite = self.get_attack_sprite()
        if not attack_sprite:
            runtime_globals.game_console.log(f"[MogeraCounter] Warning: No attack sprite found for pet {self.pet.name}")
            return False

        self.counter_attack_sprite = attack_sprite
        self._counter_picture = _keyed(attack_sprite)
        pet_x, _pet_y, _pet_size = self._pet_place()
        self.counter_attack_y = self.lane_centre(lane) - attack_sprite.get_height() // 2

        self.counter_attack_x = pet_x
        self.counter_attack_lane = lane
        self.is_counter_attack_moving = True
        self.fx.launch(pet_x, self.lane_centre(lane), 1, direction=-1)
        return True

    #========================
    # Pictures
    #========================

    def _lanes(self):
        """The two lanes from the left edge to the Digimon (1x, cached per
        screen): steel grooves with hazard chevrons pointing at it."""
        s = self._scale
        pet_x, _pet_y, _size = self._pet_place()
        key = ("lanes", runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, s)
        picture = self._pictures.get(key)
        if picture is None:
            w = max(8, pet_x // s - 2)
            out = _canvas(w, 8)
            out.fill(LCD, (0, 1, w, 6))
            out.fill(STEEL_DARK, (0, 0, w, 1))
            out.fill(STEEL_LIGHT, (0, 7, w, 1))
            out.fill(STEEL, (0, 1, w, 1))
            for x in range(12, w - 4, 10):
                for j in range(3):
                    out.fill(STEEL, (x + j, 2 + j, 1, 1))
                    out.fill(STEEL, (x + j, 6 - j, 1, 1))
            picture = self._pictures[key] = _finish(out, s)
        return picture

    def _lit_lane(self, color):
        s = self._scale
        pet_x, _pet_y, _size = self._pet_place()
        key = ("lit", color, runtime_globals.SCREEN_WIDTH, s)
        picture = self._pictures.get(key)
        if picture is None:
            w = max(8, pet_x // s - 2)
            out = _canvas(w, 8)
            for x in range(12, w - 4, 10):
                for j in range(3):
                    out.fill(color, (x + j, 2 + j, 1, 1))
                    out.fill(color, (x + j, 6 - j, 1, 1))
            out.fill(_mix(color, LCD, 0.5), (0, 1, w, 1))
            picture = self._pictures[key] = _finish(out, s)
        return picture

    def _hatch(self, lit):
        """A hatch at the left edge in WARNING's black and yellow."""
        key = ("hatch", lit, self._scale)
        picture = self._pictures.get(key)
        if picture is None:
            out = _canvas(7, 14)
            out.fill((0, 0, 0), (0, 0, 7, 14))
            stripe = HAZARD if lit else _mix(HAZARD, LCD, 0.6)
            for y in range(1, 13):
                for x in range(-14, 7, 6):
                    out.fill(stripe, (x + y, y, 3, 1))
            out.fill((0, 0, 0), (0, 0, 7, 1))
            out.fill((0, 0, 0), (0, 13, 7, 1))
            out.fill(WHITE if lit else STEEL_LIGHT, (6, 0, 1, 14))
            picture = self._pictures[key] = _finish(out, self._scale)
        return picture

    def _tally(self):
        """The five shots in a steel plate (1x): countered in CLEAR cyan,
        struck in ERROR red, the one in flight lit."""
        s = self._scale
        state = (tuple(self.results), self.current_attack_index,
                 tuple(sorted((k, n > 3) for k, n in self._marks.items())),
                 (self._tick // 8) % 2 if flashy() else 1)       # the shot in flight: blinking, or steady
        cached = self._pictures.get("tally")
        if cached is not None and cached[0] == state:
            return cached[1]
        cell = 11
        w, h = self.total_attacks * cell + 5, 15
        out = _canvas(w, h)
        out.fill((0, 0, 0), (1, 0, w - 2, h))
        out.fill((0, 0, 0), (0, 1, w, h - 2))
        out.fill(STEEL, (1, 1, w - 2, h - 2))
        out.fill(STEEL_LIGHT, (2, 1, w - 4, 1))
        out.fill(STEEL_DARK, (2, h - 2, w - 4, 1))
        for i in range(self.total_attacks):
            x, y = 3 + i * cell, 3
            pop = self._marks.get(i, 0) > 3
            out.fill((0, 0, 0), (x, y, cell - 2, cell - 2))
            face = LCD
            if i < len(self.results):
                face = WHITE if pop else ((0, 60, 76) if self.results[i] else (70, 10, 4))
            out.fill(face, (x + 1, y + 1, cell - 4, cell - 4))
            cx, cy = x + (cell - 2) // 2, y + (cell - 2) // 2
            if i < len(self.results):
                if self.results[i]:
                    for d in range(-2, 3):          # a cyan diamond
                        out.fill(CLEAR, (cx - (2 - abs(d)), cy + d, 2 * (2 - abs(d)) + 1, 1))
                else:
                    for d in range(-2, 3):
                        out.fill(ERROR, (cx + d, cy + d, 1, 1))
                        out.fill(ERROR, (cx + d, cy - d, 1, 1))
            elif i == self.current_attack_index and state[3]:
                out.fill(HAZARD, (cx - 1, cy - 1, 3, 3))
            else:
                out.fill(STEEL_DARK, (cx, cy, 1, 1))
        picture = _finish(out, s)
        self._pictures["tally"] = (state, picture)
        return picture

    def _hint(self, up, lit):
        key = ("hint", up, lit, self._scale)
        picture = self._pictures.get(key)
        if picture is None:
            out = _canvas(9, 6)
            _arrow(out, 4, 3, up, HAZARD if lit else STEEL_LIGHT, 4, outline=(0, 0, 0))
            picture = self._pictures[key] = _finish(out, self._scale)
        return picture

    def _button(self, up, pressed):
        """An on-screen arrow (pointer modes): the device's black with a
        hazard rim, the arrow yellow (red while pressed)."""
        key = ("button", up, pressed, self._scale)
        picture = self._pictures.get(key)
        if picture is None:
            size = 30
            out = _canvas(size, size + 1)
            top = 1 if pressed else 0
            if not pressed:
                out.fill(STEEL_DARK, (2, size, size - 4, 1))
            out.fill((0, 0, 0), (1, top, size - 2, size))
            out.fill((0, 0, 0), (0, top + 1, size, size - 2))
            for y in range(1, size - 1):
                for x in range(-size, size, 6):
                    out.fill(HAZARD, (max(1, x + y), top + y, 3 if 1 <= x + y < size - 3 else 0, 1))
            out.fill((0, 0, 0), (4, top + 4, size - 8, size - 8))
            out.fill(STEEL_DARK if pressed else LCD, (5, top + 5, size - 10, size - 10))
            _arrow(out, size // 2, top + size // 2, up, ERROR if pressed else HAZARD, 7, outline=(0, 0, 0))
            picture = self._pictures[key] = _finish(out, self._scale)
        return picture

    def _pet_picture(self, frame, lit=False):
        pet_size = snap_pet_sprite_size(48 * runtime_globals.UI_SCALE)
        if pet_size != self._cached_pet_size:
            self._pet_frame_cache.clear()
            self._cached_pet_size = pet_size
        key = (frame.value, lit)
        cached = self._pet_frame_cache.get(key)
        if cached is None:
            frames = runtime_globals.pet_sprites.get(self.pet) or []
            sprite = frames[frame.value] if frame.value < len(frames) else None
            if sprite is None and frames:
                sprite = frames[PetFrame.IDLE1.value]
            if sprite is None:
                return None
            scaled = pygame.transform.scale(sprite, (pet_size, pet_size))
            cached = _lit(scaled) if lit else _keyed(scaled)
            self._pet_frame_cache[key] = cached
        return cached

    #========================
    # Draw Methods
    #========================

    def draw(self, surface):
        """Main draw dispatcher"""
        self._advance()
        if self.phase == "active":
            self.draw_active(surface)
        elif self.phase == "complete":
            self.draw_active(surface)  # Show final state
        if self._own_fx:
            self.fx.draw(surface)
            self.fx.apply_shake(surface)

    def draw_active(self, surface):
        """Draw during active counter phase"""
        s = self._scale
        pet_x, pet_y, pet_size = self._pet_place()
        current = self.attacks[self.current_attack_index] if self.current_attack_index < self.total_attacks else None
        flying = current is not None and self.attack_x >= 0 and self.attack_delay_timer == 0

        # The lanes, the shot's lit; the hatches warn before a shot comes
        # (blinking 0.2 s a state: flash safety; steady with Flashy Effects
        # off, when nothing on this screen blinks)
        lane = self._lanes()
        blink = (self._tick // 6) % 2 == 0 or not flashy()
        warn = (self.phase == "active" and current is not None and 0 < self.attack_delay_timer
                and self.attack_delay_timer <= int(WARN_STEPS * constants.FRAME_RATE / 30)
                and blink)
        for name in ("top", "bottom"):
            y = self.lane_centre(name) - lane.get_height() // 2
            surface.blit(lane, (0, y))
            if flying and name == current and blink:
                surface.blit(self._lit_lane(HAZARD), (0, y))
            hatch = self._hatch(warn or (flying and name == current and self.attack_x < 30 * s))
            surface.blit(hatch, (0, self.lane_centre(name) - hatch.get_height() // 2))

        # The Digimon: TRAIN1 waiting, TRAIN2 as it counters; struck, it
        # flashes and is knocked back
        dx = 0
        lit = False
        if self._struck_tick is not None and flashy():
            r = self._tick - self._struck_tick
            if 0 <= r < len(KNOCK):
                dx = int(KNOCK[r] * runtime_globals.UI_SCALE)
            lit = 0 <= r < FLASH_STEPS
        self.fx.shadow(surface, pet_x + pet_size // 2, pet_y + pet_size + int(runtime_globals.UI_SCALE), int(pet_size * 0.6))
        picture = self._pet_picture(self.pet_frame, lit) or self._pet_picture(PetFrame.IDLE1, lit)
        if picture is not None:
            surface.blit(picture, (pet_x + dx, pet_y))

        # The lane arrows by the Digimon
        for name, up in (("top", True), ("bottom", False)):
            hint = self._hint(up, ("UP" if up else "DOWN") in self._pressed)
            surface.blit(hint, (pet_x - hint.get_width() - 2 * s, self.lane_centre(name) - hint.get_height() // 2))

        # Draw current attack if active (not during delay, not off screen)
        if flying:
            attack_sprite = self.antigrav1_sprite if current == "top" else self.antigrav2_sprite
            attack_y = self.lane_centre(current) - attack_sprite.get_height() // 2
            surface.blit(attack_sprite, (int(self.attack_x), int(attack_y)))

        # Draw counter attack sprite if moving (pet's attack moving left towards incoming attack)
        if self.is_counter_attack_moving and self._counter_picture is not None:
            surface.blit(self._counter_picture, (int(self.counter_attack_x), int(self.counter_attack_y)))

        # Draw hit animation at stored position (centered on collision point)
        if self.hit_animation_timer > 0:
            # Alternate between hit sprites
            hit_sprite = self.hit2_sprite if self.hit_animation_timer % int(10 * (constants.FRAME_RATE / 30)) < int(5 * (constants.FRAME_RATE / 30)) else self.hit1_sprite
            surface.blit(hit_sprite, (int(self.hit_x - hit_sprite.get_width() // 2),
                                      int(self.hit_y - hit_sprite.get_height() // 2)))

        # The tally along the bottom
        tally = self._tally()
        surface.blit(tally, (runtime_globals.SCREEN_WIDTH // 2 - tally.get_width() // 2,
                             runtime_globals.SCREEN_HEIGHT - tally.get_height() - 4 * s))

        # Draw arrow buttons if mouse is enabled
        mouse_enabled = (runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE or runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE)
        if mouse_enabled:
            for button, up, name in ((self.arrow_up_button, True, "UP"), (self.arrow_down_button, False, "DOWN")):
                pic = self._button(up, name in self._pressed)
                rect = button.rect
                surface.blit(pic, (rect.centerx - pic.get_width() // 2, rect.centery - pic.get_height() // 2))

    def is_complete(self):
        """Check if the counter phase is complete"""
        return self.phase == "complete"

    def get_countered_count(self):
        """Get the number of successfully countered attacks"""
        return self.countered_attacks
