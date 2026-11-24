"""
XAI Roll - the Digital Monster X's Xai die (Xai Roll+Bar): it rolls through
its seven faces until A (or a click or a tap) stops it, or stops itself after
AUTO_STOP_MS; a shutter closes over it and opens on the face it landed on.

The look (minigame rework, 2026-11-07; the owner's review 2026-11-08: keep
the Xai object's own background and shape, all seven faces are in Xai.png):
the die is the original's, at its true 1x (assets/minigames/excite/xai.png is drawn in 2x2
blocks; assets/minigames/excite/xai_faces.png is its 28x24 faces in gentle
tones, inside the shape only, built by utilities/claude/ui_rework/
excite_punch/build_xai.py), drawn at a whole scale in the middle of the box
the caller gives. Rolling, each new face drops in with a bounce; the shutter
is the die's blue with cyan edges; the face it opens on lights for 0.1 s
(flash safety), throws sparks and shows its number under it (XAI 1-7). The
timing, the faces and the result are as they were; the effects step on the
clock with their own random numbers. With Gameplay > Flashy Effects off
(ui.fx_settings.flashy, owner 2026-11-08): no bounce, no light on the landed
face, no sparks, the number shown still; the roll, the shutter and the stop
as ever.
"""
import os
import random

import pygame

from core import runtime_globals
import core.constants as constants
from ui.fx_settings import flashy
from utils.pygame_utils import sprite_load

DIE_ART = "assets/minigames/excite/xai_faces.png"
#: A face at its true 1x (the original Xai.png is these at 2x)
FACE_W, FACE_H = 28, 24
STEP_MS = 33
INK = (8, 10, 30)
SHUTTER, SHUTTER_EDGE, SHUTTER_DARK = (39, 77, 241), (150, 248, 244), (18, 34, 132)
WHITE = (255, 255, 255)
SPARK_COLORS = ((150, 248, 244), (255, 214, 96), (255, 255, 255))
#: The landed face lights this many steps (30 a second): a one-off 0.1 s
LANDED_LIT_STEPS = 3


def load_faces():
    """The seven faces at their true 1x, 28x24 (the toned art, else the
    original Xai.png brought down from its 2x2 blocks)."""
    if os.path.exists(DIE_ART):
        sheet = sprite_load(DIE_ART)
    else:
        sheet = sprite_load(constants.XAI_ICON_PATH)
        sheet = pygame.transform.scale(sheet, (sheet.get_width() // 2, sheet.get_height() // 2))
    width = sheet.get_width() // XaiRoll.FRAME_COUNT
    return [sheet.subsurface((i * width, 0, width, sheet.get_height())).copy()
            for i in range(XaiRoll.FRAME_COUNT)]


class XaiRoll:
    """XAI rolling minigame for DMX ruleset"""
    FRAME_COUNT = 7

    #: How long the roll spins unattended before stopping itself. A player who
    #: never presses anything would otherwise sit in front of a roll that spins
    #: forever, with no way to reach the bar phase.
    AUTO_STOP_MS = 5000

    def __init__(self, x, y, width, height, xai_number):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.xai_number = max(1, min(self.FRAME_COUNT, xai_number))
        self.current_frame = self.xai_number - 1
        self.rolling = False
        self.roll_timer = 0
        self.roll_speed = int(5 * (constants.FRAME_RATE / 30)) # frames per sprite change

        # Animation state for stop effect
        self.stopping = False
        self.auto_stopped = False   # True when the roll timed out on its own
        self._roll_started_ms = 0
        self.stop_target_frame = None
        self.rect_anim_progress = 0
        self.rect_anim_speed = 2 * (30 / constants.FRAME_RATE)  # pixels per frame
        self.rect_anim_max = self.height // 2
        self.rect_anim_phase = 0  # 0: expanding, 1: shrinking

        # The faces at the largest whole scale that (about) fills the box
        faces = load_faces()
        self.scale = max(1, round(min(width / FACE_W, height / FACE_H)))
        k = self.scale
        #: The effects' pixel (the label, the sparks, the bounce): half the
        #: die's, the size they had over the 2x art
        self.unit = max(1, k // 2)
        from ui.minigames.xai_bar import keyed
        self.scaled_sprites = [keyed(f, k) for f in faces]
        self.sprite_sheet = faces[0]
        self._faces = faces
        self._lit = {}
        self._labels = {}
        # Effects
        self._rng = random.Random(7)
        self._fx_last = pygame.time.get_ticks()
        self._tick = 0
        self._face_tick = 0
        self._landed_tick = None
        self._sparks = []
        self._shown_frame = self.current_frame

    def roll(self):
        self.rolling = True
        self.stopping = False
        self.roll_timer = 0
        self.auto_stopped = False
        self._roll_started_ms = pygame.time.get_ticks()
        self._landed_tick = None

    def stop(self, xai_number=None):
        # Begin stop animation
        self.stopping = True
        self.rolling = True  # keep rolling during animation
        self.rect_anim_progress = 0
        self.rect_anim_phase = 0
        if xai_number is not None:
            self.stop_target_frame = max(1, min(self.FRAME_COUNT, xai_number)) - 1
        else:
            self.stop_target_frame = self.current_frame

    def update(self):
        # Nobody pressed anything: stop on whichever face is showing, exactly
        # as a press would have. Checked before the frame advances so the roll
        # lands on the face the player was looking at.
        if (self.rolling and not self.stopping and self._roll_started_ms
                and pygame.time.get_ticks() - self._roll_started_ms >= self.AUTO_STOP_MS):
            self.auto_stopped = True
            self.stop()

        if self.rolling:
            # Use integer tick progression to avoid per-frame modulo cost
            self.roll_timer += 1
            if self.roll_timer >= self.roll_speed:
                self.roll_timer = 0
                nxt = self.current_frame + 1
                if nxt >= self.FRAME_COUNT:
                    nxt = 0
                self.current_frame = nxt

        if self.stopping:
            if self.rect_anim_phase == 0:
                # Expand rectangles
                self.rect_anim_progress += self.rect_anim_speed
                if self.rect_anim_progress >= self.rect_anim_max:
                    self.rect_anim_progress = self.rect_anim_max
                    # Switch to stopped frame and start shrinking
                    self.current_frame = self.stop_target_frame
                    self.rolling = False
                    self.rect_anim_phase = 1
            elif self.rect_anim_phase == 1:
                # Shrink rectangles
                self.rect_anim_progress -= self.rect_anim_speed
                if self.rect_anim_progress <= 0:
                    self.rect_anim_progress = 0
                    self.stopping = False  # Animation done
                    self._land()

        # Play sound every half second while rolling
        if self.rolling:
            if not hasattr(self, "_last_sound_tick"):
                self._last_sound_tick = pygame.time.get_ticks()
            now = pygame.time.get_ticks()
            if now - self._last_sound_tick >= 500:
                runtime_globals.game_sound.play("cancel")
                self._last_sound_tick = now
        else:
            if hasattr(self, "_last_sound_tick"):
                del self._last_sound_tick

    # ------------------------------------------------------------ effects
    def _land(self):
        """The face is out: a flash and sparks."""
        self._advance()
        self._landed_tick = self._tick
        if not flashy():
            return                                          # no particles
        k = self.unit
        cx = self.x + self.width // 2
        cy = self.y + self.height // 2
        for n in range(16):
            vx = self._rng.uniform(-3.0, 3.0) * k
            vy = self._rng.uniform(-3.5, 0.5) * k
            self._sparks.append([float(cx), float(cy), vx, vy, self._rng.randint(8, 14),
                                 SPARK_COLORS[n % len(SPARK_COLORS)]])

    def _advance(self):
        now = pygame.time.get_ticks()
        steps = (now - self._fx_last) // STEP_MS
        if steps <= 0:
            return
        self._fx_last += steps * STEP_MS
        for _ in range(min(steps, 6)):
            self._tick += 1
            k = self.unit
            for spark in self._sparks:
                spark[0] += spark[2]
                spark[1] += spark[3]
                spark[3] += 0.35 * k
                spark[4] -= 1
            self._sparks = [s for s in self._sparks if s[4] > 0]

    def _lit_face(self, index):
        if index not in self._lit:
            from ui.minigames.xai_bar import keyed
            lit = self._faces[index].copy()
            lit.fill((110, 110, 110), special_flags=pygame.BLEND_RGB_ADD)
            self._lit[index] = keyed(lit, self.scale)
        return self._lit[index]

    def _label(self, number):
        if number not in self._labels:
            from ui.minigames.xai_bar import text3, text3_width
            text = "XAI %d" % number
            k = self.unit
            out = pygame.Surface((text3_width(text) + 2, 7))
            out.fill((255, 0, 255))
            for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2), (2, 2)):
                text3(out, text, dx, dy, INK)
            text3(out, text, 1, 1, SHUTTER_EDGE)
            out = pygame.transform.scale(out, (out.get_width() * k, out.get_height() * k)) if k > 1 else out
            out.set_colorkey((255, 0, 255), pygame.RLEACCEL)
            self._labels[number] = out
        return self._labels[number]

    # ------------------------------------------------------------ drawing
    def draw(self, surface):
        self._advance()
        k = self.unit
        show = flashy()
        if self.current_frame != self._shown_frame:
            self._shown_frame = self.current_frame
            self._face_tick = self._tick
        icon = self.scaled_sprites[self.current_frame]
        fx = self.x + (self.width - icon.get_width()) // 2
        fy = self.y + (self.height - icon.get_height()) // 2
        # Rolling: each new face drops in and bounces
        if show and self.rolling and not self.stopping:
            age = self._tick - self._face_tick
            fy += (-3, -1, 1, 0)[min(age, 3)] * k
        landed = None if self._landed_tick is None else self._tick - self._landed_tick
        if show and landed is not None and landed < LANDED_LIT_STEPS:
            surface.blit(self._lit_face(self.current_frame), (fx, fy))
        else:
            surface.blit(icon, (fx, fy))

        if self.stopping and self.rect_anim_progress > 0:
            # The shutter: from the top and the bottom of the box, the die's
            # blue with a cyan edge
            band = int(self.rect_anim_progress)
            edge = max(1, k)
            surface.fill(SHUTTER, (self.x, self.y, self.width, band))
            surface.fill(SHUTTER, (self.x, self.y + self.height - band, self.width, band))
            surface.fill(SHUTTER_DARK, (self.x, self.y + band - edge * 2, self.width, edge))
            surface.fill(SHUTTER_EDGE, (self.x, self.y + band - edge, self.width, edge))
            surface.fill(SHUTTER_EDGE, (self.x, self.y + self.height - band, self.width, edge))
            surface.fill(SHUTTER_DARK, (self.x, self.y + self.height - band + edge, self.width, edge))

        if landed is not None:
            label = self._label(self.current_frame + 1)
            pop = max(0, 3 - landed) * k if show else 0
            surface.blit(label, (self.x + (self.width - label.get_width()) // 2,
                                 fy + icon.get_height() + 2 * k - pop))
        for x, y, _vx, _vy, life, color in (self._sparks if show else ()):
            size = 2 * k if life > 6 else k
            surface.fill(color, (int(x), int(y), size, size))

    def get_result(self):
        """Get the current XAI number result (1-7)"""
        return self.current_frame + 1

    def handle_event(self, event):
        """Handle input events for the XAI roll minigame"""
        if not isinstance(event, tuple) or len(event) != 2:
            return False

        event_type, event_data = event

        if event_type in ("A", "LCLICK"):
            if not self.rolling:
                self.roll()
            elif not self.stopping:
                self.stop()
            return True
        return False
