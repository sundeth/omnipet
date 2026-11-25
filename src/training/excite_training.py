#=====================================================================
# ExciteTraining (the Xai bar: the Digital Monster X's charge)
#=====================================================================
"""
Excite: stop the Xai bar's arrow on red. The play is the battle's Xai Bar
(ui.minigames.xai_bar), at the day's Xai number (game_globals.xai: lower
sweeps faster), with the DMX's own attack table behind the result.

Its screen (minigame rework, 2026-11-07; the owner's review 2026-11-08), in
the Digital Monster X's look rather than the scene's: a deep blue LCD with
the device's dot grid and the DMXW READY screen's striped X faint behind;
today's Xai die over the bar, the original's own (assets/minigames/excite/xai_faces.png: its faces at
their true 1x, ui.minigames.xai_roll.load_faces: the blue X with its arcs,
the cyan ring, the pips), scaled whole; as the play starts it hops and turns
over once, lands blank and its pips light one by one to the day's face, then
bobs while the arrow runs and glows (steady) on a red stop; the bar under it,
the original sprite at a larger whole scale, in the room left of the pets.
The player has five seconds to press (counted on the clock, so a slow frame
rate does not stretch it); then the bar stops itself. The waves fly over the
same screen. READY and the results are the DMX set (ui/banners/dmx.py: the
DMXW's READY over its striped X; the DMX's own result screens in dots, BAD,
GOOD!, GREAT!, and EXCELLENT for red). Drawn at 1x and scaled whole; the background
(the DMX's Ver.4 vortex in pixels: ``background``) is
made once per size, the die's pictures once per play. With Gameplay >
Flashy Effects off (ui.fx_settings.flashy, owner 2026-11-08) the die simply
shows the day's face (no hop, no pips lighting, no bob, no glow) and the bar
has no stop show; the play is the same. The background never moves by
itself, so Gameplay > Animated BGs changes nothing here. As the waves fly, the
hit counter (Training.draw_hud) adds up the first pet's damage (HUD_LABEL);
the LCD background is this training's alone (the battle's Xai Roll and Bar
draw none).
"""

import math
import random

import pygame

from core import game_globals, runtime_globals
from models.animation import PetFrame
from training.training import Training
from ui.ui_manager import UIManager
from ui.fx_settings import flashy
from battle import combat_constants
import core.constants as constants
from ui.minigames.xai_bar import XaiBar, keyed, text3, text3_width, upscale
from ui.minigames.xai_roll import FACE_H, FACE_W, load_faces

#: The screen's colours: the DMX's Ver.4 background, its blue vortex
#: (modules/DMX/backgrounds/bg_ver4.png: a deep blue eye, paler arms winding
#: out of it, thin lightning), kept darker than the picture so the bar, the
#: die and the Digimon read over it: the eye, the field, the arms' two tones,
#: the lightning, the LCD's dot grid
EYE, FIELD = (2, 18, 62), (6, 40, 96)
ARM, ARM_LIGHT = (20, 62, 124), (42, 88, 150)
BOLT = (96, 138, 190)
GRID = (10, 50, 108)
#: The vortex is painted in cells of this many 1x pixels (an LCD's dots)
CELL = 3
CYAN, INK = (150, 248, 244), (8, 10, 30)
#: The label under the die (3x5 font with its outline), in label pixels
LABEL_H = 7
#: How long the player has to stop the bar (owner, 2026-11-08: "the player
#: should have something like 5 seconds"); it was 3 s, counted in frames
CHARGE_MS = 5000
#: The die's start (30 steps a second): a hop with a turn over, as
#: (picture, width of the face 0-1, rise in die pixels) a step; then a pip
#: lights every PIP_STEPS steps to the day's face
TURN = (("blank", 1.0, 1), ("blank", 0.62, 3), ("blank", 0.22, 4), ("side", 0.08, 4),
        ("blank", 0.22, 4), ("blank", 0.62, 3), ("blank", 1.0, 1), ("blank", 1.0, -1), ("blank", 1.0, 0))
PIP_STEPS = 2
#: A red stop's glow on the die (steady for the hold: flash safety)
GLOW = 70

_backgrounds = {}


def vortex(w, h, cx, cy, cell=CELL, bolts=9):
    """The DMX's Ver.4 vortex painted *w* x *h* at 1x about (*cx*, *cy*):
    five arms winding out of the eye in cells of *cell* pixels (an LCD's
    dots, with their grid from 2 pixels a cell), *bolts* threads of
    lightning. The play's background, and in small (a pixel a cell, no
    lightning: at that size it is noise) its menu icon's
    (utilities/claude/ui_rework/icons/excite.py)."""
    art = pygame.Surface((w, h))
    reach = math.hypot(max(cx, w - cx), max(cy, h - cy))
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            dx, dy = x + cell / 2 - cx, y + cell / 2 - cy
            r = math.hypot(dx, dy) / reach
            # Five arms winding out of the eye (a logarithmic spiral), broad
            # in the middle distance, fading into the field at the edge
            wind = math.sin(5 * (math.atan2(dy, dx) + 2.6 * math.log(r + 0.05)))
            strength = max(0.0, wind) * min(1.0, r / 0.16) * max(0.0, 1.0 - r * 0.85)
            if r < 0.07:
                color = EYE
            elif strength > 0.62:
                color = ARM_LIGHT
            elif strength > 0.30:
                color = ARM
            else:
                t = min(1.0, r / 0.5)
                color = tuple(round(a + (b - a) * t) for a, b in zip(EYE, FIELD))
            art.fill(color, (x, y, cell, cell))
    # The LCD's dots
    if cell > 1:
        for y in range(1, h, cell):
            for x in range(1, w, cell):
                art.fill(GRID, (x, y, 1, 1))
    # Lightning: thin forked threads running out from the arms
    rng = random.Random(41)
    for n in range(bolts):
        angle = n * 2 * math.pi / 9 + rng.uniform(-0.2, 0.2)
        r = rng.uniform(0.22, 0.4) * reach
        x, y = cx + math.cos(angle) * r, cy + math.sin(angle) * r
        heading = angle + 1.1
        for step in range(rng.randint(8, 16)):
            heading += rng.uniform(-0.7, 0.7)
            nx, ny = x + math.cos(heading) * 4, y + math.sin(heading) * 4
            pygame.draw.line(art, BOLT, (int(x), int(y)), (int(nx), int(ny)))
            x, y = nx, ny
    return art


def background(width, height, scale, centre_x=None):
    """The Excite screen at *scale* (made once per size): the DMX's Ver.4
    background in pixels (owner, 2026-11-10: a minigame's background is one
    of its module's own): the vortex turning about the bar (*centre_x*, 1x),
    its arms in LCD dots, a few threads of lightning (``vortex``). It
    replaced a plain LCD with the DMXW READY's striped X, which was no
    background of the device's. Still: nothing in it moves."""
    key = (width, height, scale, centre_x)
    picture = _backgrounds.get(key)
    if picture is not None:
        return picture
    w, h = -(-width // scale), -(-height // scale)
    art = vortex(w, h, w // 2 if centre_x is None else centre_x, h // 2)
    picture = upscale(art, scale).convert()
    if len(_backgrounds) > 8:
        _backgrounds.clear()
    _backgrounds[key] = picture
    return picture


def die_parts(faces, index):
    """Face *index*'s parts at 1x: the blank die (the X and the ring, the
    pixels every face shares) and its pips, each a list of (x, y, colour)
    with its shadow, in the order they light (reading order, the green
    middle one last)."""
    w, h = faces[0].get_size()
    shared = set((x, y) for y in range(h) for x in range(w)
                 if all(f.get_at((x, y)).a for f in faces))
    face = faces[index]
    blank = pygame.Surface((w, h), pygame.SRCALPHA)
    blank.fill((0, 0, 0, 0))
    rest = set()
    for y in range(h):
        for x in range(w):
            c = face.get_at((x, y))
            if not c.a:
                continue
            if (x, y) in shared:
                blank.set_at((x, y), c)
            else:
                rest.add((x, y))
    pips = []
    while rest:
        stack = [rest.pop()]
        group = []
        while stack:
            x, y = stack.pop()
            group.append((x, y, face.get_at((x, y))))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    p = (x + dx, y + dy)
                    if p in rest:
                        rest.remove(p)
                        stack.append(p)
        pips.append(group)

    def order(group):
        green = any(c.g > 150 and c.r < 80 for _x, _y, c in group)
        top = min(y for _x, y, _c in group)
        left = min(x for x, _y, _c in group)
        return (green, top // 4, left)
    pips.sort(key=order)
    return blank, pips


class ExciteTraining(Training):
    """
    Excite: stop the Xai bar's arrow on a colour; red is the best.
    """

    #: Its own READY and results: the Digital Monster X's (DMX, DMXW)
    BANNERS = "dmx"
    #: The hit counter (Training.draw_hud; owner 2026-11-08): the DMX keeps
    #: no score; what its table's shots raise is the damage, measured off the
    #: device's HP bar (single weak 2, single strong 3, double weak 4, double
    #: strong 6, critical 10: battle_utils.get_attack_damage), so the counter
    #: adds up the first pet's five shots; a red stop's MEGAHIT! (the DMXW's
    #: #505) once they have all flown
    HUD_LABEL = "Damage"

    def __init__(self, ui_manager: UIManager) -> None:
        super().__init__(ui_manager)
        s = runtime_globals.UI_SCALE
        self._k = max(1, int(s))
        # The room left of the pets: the die over the bar, centred in it
        pets_left = min([self.pet_slot(i)[0] for i in range(len(self.pets))] or
                        [runtime_globals.SCREEN_WIDTH - runtime_globals.OPTION_ICON_SIZE - int(16 * s)])
        self._centre_x = pets_left // 2
        fit = pets_left - int(16 * s)
        k = XaiBar.scale_for(fit)
        # The die's pixel a little smaller than the bar's (the two are the
        # device's; the die over the bar must leave the bar the eye)
        die_k = max(1, (k * 3) // 4)
        label_k = max(1, (die_k + 1) // 2)
        unit = max(1, k // 2)
        pin_h = 11 * unit + k                    # xai_bar: the pin, PIN_GAP
        prompt_h = 2 * k + 15 * self._k          # xai_bar: PROMPT_GAP, the key cap
        column = FACE_H * die_k + die_k + LABEL_H * label_k + 2 * die_k + pin_h + 10 * k + prompt_h
        top_band = int(22 * s)
        top = top_band + max(0, (runtime_globals.SCREEN_HEIGHT - top_band - column) // 2)
        self._die_y = top
        self._label_y = top + FACE_H * die_k + die_k
        bar_y = self._label_y + LABEL_H * label_k + 2 * die_k + pin_h
        self.xaibar = XaiBar(10 * runtime_globals.UI_SCALE, bar_y, game_globals.xai, self.pets[0],
                             fit_width=fit, center_x=self._centre_x)
        self.xaibar.start()
        # Today's Xai die, the original's faces at the die's scale
        self._die_k = die_k
        self._xai = max(1, min(7, int(getattr(game_globals, "xai", 1) or 1)))
        self._die_pictures(load_faces(), self._xai - 1, die_k)
        self._label = self._make_label("XAI %d" % self._xai, label_k)
        self._charge_tick = None
        self._charge_started_ms = None

    # ------------------------------------------------------------ the die
    def _die_pictures(self, faces, index, k):
        """Made once: the day's face and its glow, the blank die and its turn
        (squashed across), and the face with its pips lit one by one."""
        face = faces[index]
        self._face = keyed(face, k)
        glow = face.copy()
        glow.fill((GLOW, GLOW, GLOW), special_flags=pygame.BLEND_RGB_ADD)
        self._face_glow = keyed(glow, k)
        blank, pips = die_parts(faces, index)
        self._turn = {}
        for name, width, _rise in TURN:
            key = (name, width)
            if key in self._turn:
                continue
            if name == "side":
                # Edge on: the die's rim, a sliver of the ring's cyan over its blue
                pic = pygame.Surface((2, FACE_H), pygame.SRCALPHA)
                pic.fill((0, 0, 0, 0))
                pic.fill((39, 77, 241, 255), (0, 4, 2, FACE_H - 8))
                pic.fill((150, 248, 244, 255), (0, 6, 1, FACE_H - 12))
            else:
                w = max(2, round(FACE_W * width))
                pic = pygame.transform.scale(blank, (w, FACE_H)) if w != FACE_W else blank
            self._turn[key] = keyed(pic, k)
        lighting = []
        for n in range(1, len(pips) + 1):
            pic = blank.copy()
            for group in pips[:n]:
                for x, y, c in group:
                    pic.set_at((x, y), c)
            lighting.append(keyed(pic, k))
        self._lighting = lighting

    @staticmethod
    def _make_label(text, k):
        out = pygame.Surface((text3_width(text) + 2, LABEL_H))
        out.fill((255, 0, 255))
        for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2), (2, 2)):
            text3(out, text, dx, dy, INK)
        text3(out, text, 1, 1, CYAN)
        out = upscale(out, k)
        out.set_colorkey((255, 0, 255), pygame.RLEACCEL)
        return out

    # ------------------------------------------------------------ the play
    def _do_xaibar_stop(self):
        """Freeze the bar; the phase advances after its 0.5s result hold."""
        runtime_globals.game_sound.play("menu")
        self.xaibar.stop()
        runtime_globals.game_console.log(f"XaiBar phase ended strength {self.xaibar.selected_strength}.")

    def _finish_xaibar_phase(self):
        self.phase = "wait_attack"
        self.frame_counter = 0
        self.prepare_attacks()

    def update_charge_phase(self):
        # After stopping, linger half a second so the landed color is visible
        if getattr(self.xaibar, 'stopped', False):
            if self.xaibar.is_finished():
                self._finish_xaibar_phase()
            return

        now = pygame.time.get_ticks()
        if self._charge_started_ms is None:
            self._charge_started_ms = now
        self.xaibar.update()
        # Auto-stop after the time limit, on the clock
        if now - self._charge_started_ms >= CHARGE_MS:
            self.xaibar.stop()
            runtime_globals.game_console.log(f"XaiBar phase ended strength {self.xaibar.selected_strength}.")

    def move_attacks(self):
        """The five waves fly off the left edge (Training.move_waves)."""
        self.move_waves()

    def check_victory(self):
        """Apply training results and return to game."""
        return self.xaibar.selected_strength > 0

    def check_and_award_trophies(self):
        """Award trophy if strength reaches maximum (3)"""
        if self.xaibar.selected_strength == 3:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Excite training perfect score achieved! Trophy awarded.")

    # ------------------------------------------------------------ drawing
    def _background(self, surface):
        surface.blit(background(runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, self._k,
                                self._centre_x // self._k), (0, 0))

    def _draw_die(self, surface):
        """Today's die over the bar: it hops and turns over as the play
        starts, lands blank and lights its pips one by one to the day's face;
        then bobs while the arrow runs, and glows (steady) on a red stop."""
        tick = self.fx.tick
        if self._charge_tick is None:
            self._charge_tick = tick
        age = tick - self._charge_tick
        k = self._die_k
        bar = self.xaibar
        rise = 0
        if not flashy():
            pic = self._face                                  # the day's face, still
        elif age < len(TURN):
            name, width, rise = TURN[age]
            pic = self._turn[(name, width)]
        else:
            lit = (age - len(TURN)) // PIP_STEPS + 1
            if lit < len(self._lighting):
                pic = self._lighting[lit - 1]
            elif bar.stopped and bar.selected_strength == 3:
                pic = self._face_glow
            else:
                pic = self._face
                if not bar.stopped and (tick // 12) % 2:
                    rise = 1                                  # the bob: a movement
        x = self._centre_x - pic.get_width() // 2
        surface.blit(pic, (x, self._die_y - rise * k))
        label = self._label
        surface.blit(label, (self._centre_x - label.get_width() // 2, self._label_y))

    def draw_charge(self, surface):
        self._background(surface)
        self._draw_die(surface)
        self.xaibar.draw(surface)
        self.draw_pets(surface, PetFrame.IDLE1)

    def draw_attack_ready(self, surface):
        self._background(surface)
        self.draw_pets(surface, PetFrame.IDLE1)

    def draw_attack_move(self, surface):
        self._background(surface)
        self.draw_waves(surface)

    def draw_result(self, surface):
        strength = self.xaibar.selected_strength

        # Use AnimatedSprite component with predefined result animations
        if not self.animated_sprite.is_animation_playing():
            duration = combat_constants.RESULT_SCREEN_FRAMES / constants.FRAME_RATE

            # Choose which result animation to play based on strength
            if strength == 0:
                self.animated_sprite.play_bad(duration)
            elif strength == 1:
                self.animated_sprite.play_good(duration)
            elif strength == 2:
                self.animated_sprite.play_great(duration)
            else:
                # A red stop: the DMX's EXCELLENT (owner, 2026-11-10: the
                # results are the DMX's screens; it played the DMXW's MEGAHIT)
                self.animated_sprite.play_excellent(duration)

        # Draw the animated sprite
        self.animated_sprite.draw(surface)

        # Trophy notification on max
        if strength == 3:
            self.draw_trophy_notification(surface)

    def prepare_attacks(self):
        """Prepare each pet's five attacks, from that pet's own table row.

        The Xai bar is the Digital Monster X's charge, so this plays the
        **DMX's** measured table -- read for each Digimon's own stage and
        level, not one row shared by the party. The four hardcoded rows this
        replaces (`[5, 4, 5, 4, 4]` for a full bar, and so on down) were the
        same for a Baby II and an Omnimon alike, and were not rows the device
        has: a real Baby II never throws a strong attack at all, let alone
        two criticals.
        """
        self.attack_phase = 0
        self.attack_waves = [[] for _ in range(5)]
        pets = self.pets


        # The bar already reports 0-3, which is the wire's own Bad / Good /
        # Great / Excellent -- so it is the charge the table is keyed on.
        charge = self.xaibar.selected_strength

        # A wave slides the critical in if ANY pet crits in it, so the kinds
        # are merged across the party rather than taken from one row.
        wave_kinds = [0] * 5

        s = runtime_globals.UI_SCALE
        lead = None
        for i, pet in enumerate(pets):
            main_sprite = self.get_attack_sprite(pet, pet.atk_main)
            if not main_sprite:
                continue
            pattern = self.line_pattern(pet, charge, "DMX")
            if lead is None:
                lead = list(pattern[:5])
            for j, kind in enumerate(pattern[:5]):
                wave_kinds[j] = max(wave_kinds[j], kind)
            if 5 in pattern and self._is_critical_attack(pet, 5):
                self.special_attack_active = True

            pet_y = self.pet_slot(i)[1] + runtime_globals.OPTION_ICON_SIZE // 2 - main_sprite.get_height() // 2
            slot_center_y = pet_y + main_sprite.get_height() // 2
            for j, kind in enumerate(pattern[:5]):
                sprite, is_crit = self.ladder_sprite(pet, kind)
                if sprite is None:
                    continue
                if is_crit:
                    # Crit sprites start at the visibility threshold rather
                    # than past it, so they stay hidden through the slide-in
                    # and only appear when move_attacks() fires them.
                    x = runtime_globals.SCREEN_WIDTH - int(90 * s)
                    y = slot_center_y - sprite.get_height() // 2
                else:
                    x = runtime_globals.SCREEN_WIDTH - runtime_globals.OPTION_ICON_SIZE - (20 * s)
                    y = slot_center_y - sprite.get_height() // 2       # a double or triple is taller: centred
                self.attack_waves[j].append((sprite, x, y))

        # Store wave kinds for per-wave slide animation
        self.attack_wave_kinds = wave_kinds
        # The hit counter: the first pet's shots' damage, wave by wave
        from battle.sim.battle_utils import get_attack_damage
        self.hud_values = [get_attack_damage(kind, "DMX") if kind else 0 for kind in (lead or [])]
        self.hud_top = "Mega Hit!" if charge == 3 and lead else None

    def get_attack_count(self):
        # The Xai bar already reports 0-3, which is exactly the Digital
        # Monster X's Bad / Good / Great / Excellent.
        # (It used to turn a Good 1 into 2, paying a Good stop as Great.)
        strength = self.xaibar.selected_strength
        return max(0, min(3, int(strength or 0)))

    def handle_event(self, event):
        """A (or a tap) stops the Xai roll, then charges (B:
        Training.handle_input)."""
        if self.phase == "charge" and event[0] in ("A", "LCLICK"):
            self._do_xaibar_stop()
