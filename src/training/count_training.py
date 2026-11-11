import pygame

from core import game_globals, runtime_globals
from models.animation import PetFrame
from training.training import Training, grade_banner
from battle import combat_constants
from ui.fx_settings import flashy
from ui.ui_manager import UIManager
from ui.minigames.count_match import CountMatch, color_scenery, pengz_scenery
from ui.minigames.minigame_session import (count_match_rank,
                                            count_match_super_hits)
from battle.sim.battle_utils import get_penc_training_pattern
from utils import pengz_count_match
from utils.asset_utils import image_load
import core.constants as constants

# ---------------------------------------------------------------- the PENGZ variant's targets
#: The device's own pictures, a pixel a dot (utilities/claude/ui_rework/
#: count_match/build_pengz_art.py, from the Database's PENGZ misc 1196-1208)
PENGZ_ART = "assets/minigames/count/pengz/{}.png"
PENGZ_NAMES = ("building", "building_hit1", "building_hit2", "city", "city_ruins", "blast1", "blast2",
               "anguirus1", "anguirus2", "anguirus_down1", "anguirus_down2")
#: Screen pixels (1x) a dot: the Digimon's own, so a tower is as tall as the
#: Digimon that fires at it, as on the device
PENGZ_DOT = 3
#: The targets' middle from the left edge (1x); how far inside a target's
#: right side a shot lands; the lanes' spread where they meet it (1x)
PENGZ_X, PENGZ_DEPTH, PENGZ_SPREAD = 34, 5, 5
#: Seconds: a target coming in from the left edge (the device scrolls it in
#: in about half a second), one leaving, a damage picture's time on screen
#: (the device's 0.2 s; never under it: flash safety), what the last shot
#: left shown before the result (the device: about a second), Anguirus's two
#: standing pictures in turn
PENGZ_SLIDE, PENGZ_LEAVE, PENGZ_STATE, PENGZ_REMAINS, PENGZ_IDLE = 0.45, 0.3, 0.24, 1.0, 0.8
#: The end's hold never lasts longer than this (seconds of frames), whatever
#: the clock does
PENGZ_END_LIMIT = 4.0
KEY = (255, 0, 255)

_PENGZ_PICTURES = {}


def pengz_pictures(scale):
    """The targets' pictures at *scale* screen pixels a dot, colour-keyed
    with RLE (no per-pixel alpha), loaded once a size."""
    pictures = _PENGZ_PICTURES.get(scale)
    if pictures is None:
        pictures = {}
        for name in PENGZ_NAMES:
            try:
                art = image_load(PENGZ_ART.format(name)).convert_alpha()
            except (OSError, pygame.error):
                art = None
            if art is None:
                picture = pygame.Surface((16 * scale, 16 * scale))
                picture.fill(KEY)
            else:
                small = pygame.Surface(art.get_size())
                small.fill(KEY)
                small.blit(art, (0, 0))
                picture = pygame.transform.scale(small, (art.get_width() * scale, art.get_height() * scale))
            picture.set_colorkey(KEY, pygame.RLEACCEL)
            pictures[name] = picture
        _PENGZ_PICTURES.clear()
        _PENGZ_PICTURES[scale] = pictures
    return pictures


class PengzTargets:
    """What the PENGZ variant's shots fly at, on the left of the attack's
    screen, as the Pendulum Color Godzilla Edition shows it (the owner's
    reference videos, 2026-11-10; the device plays it on a second screen, the
    shots coming in from the right; here it is on the pets' own screen, as
    M.O.G.E.R.A. is).

    The buildings (seen on a Megahit): each of the first four shots meets a
    tower (#1196) scrolled in from the left; hit, the tower is gone and in
    its place #1197 then #1198, 0.2 s each. The fifth meets the block
    (#1199): #1201 and #1202 in turn, twice, then its ruins (#1200) for a
    second. A shot that is not a super hit leaves the building standing
    under the first hit picture alone (INFERENCE: "each super hit destroys
    a building", the PENGZ notes; no recording of one), and a tower stands
    until one destroys it.

    Anguirus (every fifth training; seen with four super hits): he stands
    (#1205) while the first shot comes, then #1201 and #1202 in turn in his
    place as the shots land, and at the end he lies beaten (#1207) for a
    second. Here every shot is its own hit: a super hit plays the pair in
    his place, another shot the first picture over him. INFERENCE: with no
    super hit he stays standing; #1208, the flatter picture, is the
    Megahit's; standing, #1205 and #1206 take turns (the device held #1205
    the 0.7 s it showed him waiting).

    Only the device's pictures move with Flashy Effects off; with them on
    the hits add AttackFX's small sparks and pieces.
    """

    def __init__(self, boss, fx=None):
        self.boss = bool(boss)
        self.fx = fx
        self.scale = PENGZ_DOT * max(1, int(runtime_globals.UI_SCALE))
        self.pictures = pengz_pictures(self.scale)
        #: The target standing: its kind (None: nothing there), when it began
        #: to come in or to leave
        self.kind = None
        self.came = None
        self.leaving = None
        #: The hit playing: (start, pictures, over the target or in its place)
        self.blast = None
        #: What follows it: the kind standing then (None: gone), the next to
        #: come in
        self.then = None
        self.next = None
        self.beaten = False
        self.started = 0.0

    # ------------------------------------------------------------ places
    def _picture(self, kind, now):
        if kind == "boss":
            turn = int(max(0.0, now - self.started) / PENGZ_IDLE) % 2
            return self.pictures["anguirus2" if turn else "anguirus1"]
        return self.pictures[{"building": "building", "city": "city", "ruins": "city_ruins",
                              "down1": "anguirus_down1", "down2": "anguirus_down2"}[kind]]

    def _width(self, kind=None):
        kind = self.kind if kind is None else kind
        return (8 if kind == "building" else 16) * self.scale

    def _left(self, kind=None):
        s = max(1, int(runtime_globals.UI_SCALE))
        return PENGZ_X * s - self._width(kind) // 2

    def _top(self):
        return runtime_globals.SCREEN_HEIGHT // 2 - 8 * self.scale

    def aim_y(self):
        """The row the shots close on: the targets' middle."""
        return runtime_globals.SCREEN_HEIGHT // 2

    def hit_x(self):
        """Where a shot lands: just inside the target's right side (the
        target standing now, or the one coming in)."""
        kind = self.kind or self.next or ("boss" if self.boss else "building")
        s = max(1, int(runtime_globals.UI_SCALE))
        return self._left(kind) + self._width(kind) - PENGZ_DEPTH * s

    # ------------------------------------------------------------ what happens
    def start(self, now):
        """The first target comes in from the left."""
        self.started = now
        self.kind = "boss" if self.boss else "building"
        self.came = now

    def _settle(self, now):
        """A hit that has played out leaves what it leaves; the next target
        comes in once the last has gone."""
        if self.blast is not None:
            start, names, _over = self.blast
            if now >= start + len(names) * PENGZ_STATE:
                end = start + len(names) * PENGZ_STATE
                self.blast = None
                if self.then is not None:
                    kind = self.then[0]
                    self.then = None
                    if self.kind != kind:
                        self.kind = kind
                        if kind in ("ruins", "down1", "down2") and self.fx is not None:
                            self._fallen(kind)
                    if self.next is not None and self.kind is not None:
                        self.leaving = end                  # a tower still standing makes room
                    elif self.next is not None:
                        self.kind, self.next, self.came = self.next, None, end
        if self.leaving is not None and now >= self.leaving + PENGZ_LEAVE:
            end = self.leaving + PENGZ_LEAVE
            self.leaving = None
            self.kind, self.next, self.came = self.next, None, end
        if self.came is not None and now >= self.came + PENGZ_SLIDE:
            self.came = None

    def _fallen(self, kind):
        """Flashy Effects: what is left settles in dust and smoke."""
        x = self._left(kind) + self._width(kind) // 2
        y = self._top() + 16 * self.scale
        self.fx.smoke(x, y - 6 * self.scale, 3)
        self.fx.sparkle(x, y, 6, (150, 150, 160))
        self.fx.shake(3, 8)

    def hit(self, now, wave, strong, last, supers):
        """Wave *wave* (0-4) lands; *strong*: the first pet's shot was a
        super hit; *last*: the fifth; *supers*: the first pet's super hits
        in all. Returns how long the hit plays (seconds)."""
        self._settle(now)
        if self.next is not None and (self.kind is None or self.leaving is not None):
            self.kind, self.next = self.next, None          # (it had not come in yet)
        if self.kind is None or self.kind in ("ruins", "down1", "down2"):
            self.kind = "boss" if self.boss else ("city" if wave >= 4 else "building")
        self.came = self.leaving = None
        kind = self.kind
        fx = self.fx
        x = self._left(kind) + self._width(kind) - PENGZ_DEPTH * max(1, int(runtime_globals.UI_SCALE))
        y = self.aim_y()
        if self.boss:
            won = last and supers >= 1
            if won:
                names = ("blast1", "blast2", "blast1", "blast2")
                self.then = ("down2" if supers >= 5 else "down1",)
                self.beaten = True
            elif strong:
                names = ("blast1", "blast2")
                self.then = ("boss",)
            else:
                names = ("blast1",)
                self.then = ("boss",)
            self.blast = (now, names, not (won or strong))
            if fx is not None:
                fx.hit(x, y, 2 if (won or strong) else 1)
        elif kind == "city":
            if strong:
                names = ("blast1", "blast2", "blast1", "blast2")
                self.then = ("ruins",)
                self.beaten = True
            else:
                names = ("blast1",)
                self.then = ("city",)
            self.blast = (now, names, not strong)
            if fx is not None:
                fx.hit(x, y, 2 if strong else 1)
                if strong:
                    self._pieces(kind)
        else:
            if strong:
                names = ("building_hit1", "building_hit2")
                self.then = (None,)
            else:
                names = ("building_hit1",)
                self.then = ("building",)
            self.blast = (now, names, not strong)
            # The next shot's target: a tower again, the block for the fifth
            # (a tower still standing stays for the next shot)
            if not last:
                coming = "city" if wave + 1 >= 4 else "building"
                self.next = coming if (strong or coming != "building") else None
            if fx is not None:
                fx.hit(x, y, 2 if strong else 1)
                if strong:
                    self._pieces(kind)
        return len(self.blast[1]) * PENGZ_STATE

    def _pieces(self, kind):
        """Flashy Effects: a building destroyed flies apart in its own greys."""
        x = self._left(kind) + self._width(kind) // 2
        y = self._top() + 8 * self.scale
        self.fx.shatter(x, y, ((57, 60, 57), (148, 146, 148), (181, 178, 181), (16, 138, 173)),
                        8 if kind == "building" else 14)

    # ------------------------------------------------------------ drawing
    def draw(self, surface, now):
        self._settle(now)
        top = self._top()
        kind = self.kind
        blast = self.blast
        if kind is not None and (blast is None or blast[2]):
            picture = self._picture(kind, now)
            left = self._left(kind)
            x = left
            if self.came is not None:
                k = max(0.0, min(1.0, (now - self.came) / PENGZ_SLIDE))
                x = left - int((1.0 - k) * (left + picture.get_width()))
            elif self.leaving is not None:
                k = max(0.0, min(1.0, (now - self.leaving) / PENGZ_LEAVE))
                x = left - int(k * (left + picture.get_width()))
            if self.fx is not None:
                self.fx.shadow(surface, x + picture.get_width() // 2,
                               top + picture.get_height() + max(1, int(runtime_globals.UI_SCALE)),
                               int(picture.get_width() * 0.8))
            surface.blit(picture, (x, top))
        if blast is not None:
            start, names, _over = blast
            index = min(len(names) - 1, max(0, int((now - start) / PENGZ_STATE)))
            picture = self.pictures[names[index]]
            surface.blit(picture, (self._left(kind) + (self._width(kind) - picture.get_width()) // 2, top))


class CountMatchTraining(Training):

    #: Played by shaking: A (or a tap) is the shake
    ACTION_EVENT = "SHAKE"
    #: The Pendulum Color's results (ui/banners/penc.py); its READY and
    #: COUNT! are the minigame's own (ui.minigames.count_match)
    BANNERS = "penc"
    #: The hit counter (Training.draw_hud): the first pet's super hits as its
    #: shots fly (a Megahit's five triples are five), MEGAHIT! at five
    HUD_LABEL = "Super Hit"
    HUD_TIMES = True                # the device's own: "Super Hit" and "x" the number

    def __init__(self, ui_manager: UIManager):
        super().__init__(ui_manager)
        self.press_counter = 0
        self.rotation_index = 0
        self.start_time = 0
        self.final_color = 3
        self.correct_color = 0
        self.super_hits = {}
        self.color_band = 0
        self.result_text = None
        self.flash_frame = 0
        self.anim_counter = -1
        
        # Initialize the count match minigame with our AnimatedSprite component
        self.count_match = None
        pet = self.pets[0]
        self.count_match = CountMatch(self.ui_manager, pet, self.animated_sprite)
        # Its READY and COUNT! with their scenery (a battle's charge has none)
        self.count_match.scenery = True
        # The PENGZ variant, a hidden rule of this minigame: a first pet of
        # a PENGZ G-Cell style module plays it (utils.pengz_count_match).
        # Each PENGZ pet's pool row, and whether Anguirus came.
        self.pengz = pengz_count_match.applies(pet)
        self.pengz_rows = {}
        self.anguirus = False
        #: Its targets (PengzTargets, made as the attack is prepared), which
        #: pet threw each wave's shots, which waves the first pet's super
        #: hits are, and the hold on what the fifth shot left
        self.pengz_targets = None
        self._pengz_lanes = []
        self._pengz_supers = []
        self._pengz_launched = False
        self._pengz_end = None
        self._pengz_hold = 0

    def update(self):
        """Override base update to include minigame updates."""
        # Call parent update
        super().update()
        
        # Update minigame and sync counters
        if self.count_match:
            self.count_match.update()
            # Always sync our counters with the minigame in case it processed shake events internally
            self.press_counter = self.count_match.get_press_counter()
            self.rotation_index = self.count_match.get_rotation_index()

    def update_charge_phase(self):
        if self.count_match.phase != "count":
            self.start_count_phase()
        # Use frame-rate independent timing (3 seconds)
        if self.frame_counter > int(3 * game_globals.configuration.frame_rate):
            self.phase = "wait_attack"
            self.calculate_results()
            self.prepare_attack()

    def start_count_phase(self):
        self.phase = "charge"
        self.press_counter = 0
        self.rotation_index = 4  # Start at 4 so first shake goes to 3
        
        # Set minigame to count phase
        self.count_match.set_phase("count")

    def handle_event(self, event):
        """The play's shakes go to the minigame (A is the shake:
        Training.handle_input)."""
        if self.phase == "charge" and event[0] == "SHAKE" and self.count_match \
                and self.count_match.handle_event(event):
            self.press_counter = self.count_match.get_press_counter()
            self.rotation_index = self.count_match.get_rotation_index()

    def get_first_pet_attribute(self):
        pet = self.pets[0]
        attr = getattr(pet, "attribute", "")
        if attr in ["", "Va"]:
            return 0  # Default/Vaccine -> Ready0
        elif attr == "Da":
            return 1  # Data -> Ready1
        elif attr == "Vi":
            return 2  # Virus -> Ready2
        return 0

    def calculate_results(self):
        self.correct_color = self.get_first_pet_attribute()
        self.final_color = self.rotation_index
        pets = self.pets
        if not pets:
            return

        pet = pets[0]
        shakes = self.press_counter
        attr_type = getattr(pet, "attribute", "")

        # One scorer, shared with the battle. The manual's chart is the
        # attribute's ranking of the three colours paying 5 / 3-4 / 2, and
        # this used to work it out from the DISTANCE between the landed
        # colour and the target instead -- which agrees with the ranking but
        # says nothing about it, and was a second copy either way. The battle
        # carried the other copy and had the payouts wrong.
        # The band is shared -- one colour was landed, ranked by the first
        # pet's attribute -- but the ROW it selects is each pet's own, since
        # the table is keyed on the stage as well. So a Child and an Ultimate
        # trained together throw different patterns from the same shake, which
        # is what the device does.
        self.color_band = count_match_rank(self.final_color, attr_type)
        for p in pets:
            self.super_hits[p] = count_match_super_hits(
                self.final_color, attr_type, getattr(p, "stage", 1) or 1)

        if self.pengz:
            # The PENGZ's own table: each PENGZ pet's attribute and G-Cells
            # pick its pool row from the shared shakes; other pets keep the
            # Pendulum Color's reading above.
            for p in pets:
                if pengz_count_match.applies(p):
                    row = pengz_count_match.score(p, shakes)
                    self.pengz_rows[p] = row
                    self.super_hits[p] = pengz_count_match.super_hits(row)
            self.anguirus = pengz_count_match.count_training(pet)
            if self.anguirus:
                runtime_globals.game_console.log("[Training] Anguirus came to this training")

    def prepare_attack(self):
        self.attack_phase = 0
        self.attack_waves = [[] for _ in range(5)]
        pets = self.pets

        s = runtime_globals.UI_SCALE
        shown = {}
        #: Which pet's lane each wave's shots left from, in the waves' order
        lanes = [[] for _ in self.attack_waves]
        for i, pet in enumerate(pets):
            main_sprite = self.get_attack_sprite(pet, pet.atk_main)
            alt_sprite = self.get_attack_sprite(pet, pet.atk_alt) if getattr(pet, "atk_alt", 0) > 0 else main_sprite
            if not main_sprite:
                continue
            queued = [len(wave) for wave in self.attack_waves]
            count = self.super_hits.get(pet, 0)
            if pet in self.pengz_rows:
                # The PENGZ's row: its first five shots, a Megahit drawn as
                # the usual triple.
                pattern = ([3] * 5 if count == 5
                           else pengz_count_match.pattern(self.pengz_rows[pet])[:5])
            else:
                # **The measured rows, keyed on this pet's own stage.** A real
                # Pendulum Color was shaken to every colour at every stage and the
                # shots read off the screen; not one of the 28 rows opens with its
                # super hits, which is what `[2] * count + [1] * (5 - count)`
                # drew. A Megahit keeps its own triple-sprite level -- that is a
                # training picture and not a damage value, and this line spends
                # 1 or 2 in a battle.
                pattern = ([3] * 5 if count == 5
                           else get_penc_training_pattern(
                               getattr(pet, "stage", 1) or 1,
                               getattr(self, "color_band", 0) or 0))
            pet_y = self.pet_slot(i)[1] + runtime_globals.OPTION_ICON_SIZE // 2 - main_sprite.get_height() // 2
            self._queue_attack_waves(pattern, main_sprite, alt_sprite, pet_y, s, pet)
            shown[pet] = pattern
            for j, wave in enumerate(self.attack_waves):
                lanes[j].extend([i] * (len(wave) - queued[j]))
        self.frame_counter = 0
        # The hit counter: the first pet's super hits, a wave at a time (a
        # super or a Megahit's triple adds one), MEGAHIT! once five have flown
        lead = pets[0] if pets else None
        self.hud_values = [1 if kind >= 2 else 0 for kind in shown.get(lead, ())[:5]]
        self.hud_top = "Mega Hit!" if self.super_hits.get(lead, 0) >= 5 else None
        # The attack's scenery, painted now (the charge has just ended)
        # rather than on its first frame
        self._backdrop = self.make_backdrop()
        self._backdrop.prepare()
        if getattr(self, "pengz", False):
            # The PENGZ variant's targets: the buildings, or Anguirus when he
            # came, coming in as the pets wait to fire
            self._pengz_lanes = lanes
            self._pengz_supers = [bool(value) for value in self.hud_values]
            self._pengz_launched = False
            self._pengz_end = None
            self._pengz_hold = 0
            self.pengz_targets = PengzTargets(self.anguirus, self.fx)
            self.pengz_targets.start(pygame.time.get_ticks() / 1000.0)

    def make_backdrop(self):
        """Count Match Color's own scenery under its attacks (training
        only): the Pendulum Color's lake; for the PENGZ variant the Godzilla
        Edition's city."""
        return pengz_scenery() if getattr(self, "pengz", False) else color_scenery()

    def _queue_attack_waves(self, pattern, main_sprite, alt_sprite, pet_y, s, pet=None):
        """One pet's shots into the five waves: 1 a single sprite, 2 (a
        super hit) a pair of the alternate one, 3 (a Megahit's) a critical
        (Training.shot, Training.critical: no triples, nothing drawn bigger
        but the critical)."""
        middle = pet_y + main_sprite.get_height() // 2
        for j, kind in enumerate(pattern):
            x = runtime_globals.SCREEN_WIDTH - runtime_globals.OPTION_ICON_SIZE - (20 * s)
            if kind >= 3:
                sprite = self.critical_for(pet, alt_sprite) if pet is not None else self.critical(alt_sprite)
            elif kind == 2:
                sprite = self.shot(alt_sprite, 2)
            else:
                sprite = main_sprite
            self.attack_waves[j].append((sprite, x, middle - sprite.get_height() // 2))

    def move_attacks(self):
        """The five waves fly off the left edge (Training.move_waves); the
        PENGZ variant's fly into its target."""
        if getattr(self, "pengz_targets", None) is not None:
            self.move_pengz_waves()
        else:
            self.move_waves()

    # ------------------------------------------------------------ the PENGZ variant's attack
    def move_pengz_waves(self):
        """The PENGZ variant: each wave flies at the target on the left (a
        tower, the block, or Anguirus), every shot closing on it from its
        own lane, and they land together: the target takes the hit
        (PengzTargets.hit) while the next wave winds up. After the fifth,
        what it left is shown a moment (the device: the ruins, or Anguirus
        beaten, for a second), then the result. It always ends: the hold
        runs on the clock and, should the clock stand still, on a count of
        frames."""
        targets = self.pengz_targets
        now = pygame.time.get_ticks() / 1000.0
        waves = self.attack_waves
        index = self.current_wave_index
        if index >= len(waves):
            self._pengz_hold += 1
            limit = int(PENGZ_END_LIMIT * max(1, constants.FRAME_RATE))
            if self._pengz_end is None or now >= self._pengz_end or self._pengz_hold > limit:
                self.phase = "result"
                self.frame_counter = 0
            return
        speed = self._shot_speed()
        s = runtime_globals.UI_SCALE
        hit_x = targets.hit_x()
        start_x = runtime_globals.SCREEN_WIDTH - runtime_globals.OPTION_ICON_SIZE - (20 * s)
        lanes = self._pengz_lanes[index] if index < len(self._pengz_lanes) else []
        count = len(self.pets)
        flying = bool(waves[index])
        wave = []
        for n, (sprite, x, _y) in enumerate(waves[index]):
            x -= speed
            if x <= hit_x:
                continue
            lane = lanes[n] if n < len(lanes) else 0
            y0 = self.lane_y(lane) - sprite.get_height() // 2
            ty = targets.aim_y() + int((lane - (count - 1) / 2) * PENGZ_SPREAD * s) - sprite.get_height() // 2
            k = max(0.0, min(1.0, (start_x - x) / max(1.0, start_x - hit_x)))
            wave.append((sprite, x, y0 + (ty - y0) * k))
        waves[index] = wave
        if wave:
            return
        if flying:
            # The wave has landed: the target takes it
            last = index == len(waves) - 1
            strong = index < len(self._pengz_supers) and self._pengz_supers[index]
            lead = self.pets[0] if self.pets else None
            runtime_globals.game_sound.play("attack_hit")
            length = targets.hit(now, index, strong, last, self.super_hits.get(lead, 0))
            if last:
                self._pengz_end = now + length + PENGZ_REMAINS
            self.current_wave_index += 1
            self.frame_counter = 0
        elif self.frame_counter >= int(4 * (constants.FRAME_RATE / 30)):
            # A wave with no shot in it (no pet had a sprite): on to the next
            self.current_wave_index += 1
            self.frame_counter = 0

    def draw_pengz_attack(self, surface):
        """The PENGZ variant's attack: the target, the pets, the shots on
        their way to it. Once the fifth has landed the pets stand, and
        cheer a target brought down (Flashy Effects)."""
        targets = self.pengz_targets
        now = pygame.time.get_ticks() / 1000.0
        targets.draw(surface, now)
        if self.phase == "attack_move" and self.current_wave_index >= len(self.attack_waves):
            frame = PetFrame.IDLE1
            if flashy() and targets.beaten and int(now / 0.27) % 2 == 0:
                frame = PetFrame.HAPPY
            self.draw_pets(surface, frame)
            return
        self.draw_pets(surface, PetFrame.IDLE1 if self.phase == "wait_attack" else None)
        hidden = runtime_globals.SCREEN_WIDTH - (90 * runtime_globals.UI_SCALE)
        for wave in self.attack_waves:
            for sprite, x, y in wave:
                if x < hidden:
                    self.draw_shot(surface, sprite, x, y)

    def draw_attack_ready(self, surface):
        if getattr(self, "pengz_targets", None) is not None:
            self.draw_pengz_attack(surface)
        else:
            super().draw_attack_ready(surface)

    def draw_alert(self, surface):
        # Use the count match minigame to handle ready sprite drawing via AnimatedSprite
        self.count_match.draw(surface)

    def hold_ready(self):
        """READY held at its first moment until its sound starts: the
        minigame draws READY on its own clock, which starts with the sound
        (the first beep's step is shown while held, and only once)."""
        super().hold_ready()
        if self.count_match:
            self.count_match.view.restart()

    def draw_charge(self, surface):
        # Use the count match minigame to handle count sprite drawing via AnimatedSprite
        self.count_match.draw(surface)

    def draw_attack_move(self, surface):
        if getattr(self, "pengz_targets", None) is not None:
            self.draw_pengz_attack(surface)
        else:
            self.draw_waves(surface)

    def draw_result(self, screen):
        pets = self.pets
        pet = pets[0]
        hits = self.super_hits.get(pet, 0)
        
        # The count is over: the minigame draws nothing more
        if self.count_match and self.count_match.phase is not None:
            self.count_match.set_phase(None)

        # The result banner, played once for longer than the phase lasts
        # (the phase ends it; stopping and replaying it every frame held an
        # animated banner on its first frame, and a replay when it ran out
        # before a slow frame rate's phase did started it over)
        if not getattr(self, "_result_banner_played", False):
            self._result_banner_played = True
            self.animated_sprite.stop()
            # The banner of the grade paid, the Megahit on top: on the
            # Pendulum Color 3 super hits pay Great (they read GOOD), and the
            # PENGZ's single super hit is a win (it read BAD).
            duration = combat_constants.RESULT_SCREEN_FRAMES / constants.FRAME_RATE
            getattr(self.animated_sprite, "play_" + grade_banner(self.get_attack_count(), "megahit"))(3 * duration)
        
        # Draw the animated sprite (Anguirus, when he came, was the attack's
        # target: PengzTargets; he is not drawn over the banner any more)
        self.animated_sprite.draw(screen)

        # Trophy notification for megahit
        if hits == 5:
            self.draw_trophy_notification(screen, quantity=1)

    def check_victory(self):
        """Apply training results and return to game. The PENGZ needs a
        single super hit (a building destroyed); the Pendulum Color two."""
        if self.pengz:
            return self.super_hits.get(self.pets[0], 0) >= 1
        return self.super_hits.get(self.pets[0], 0) > 1

    def anguirus_for(self, pet):
        """Whether *pet*'s G-Cells are paid at Anguirus's rate."""
        return self.anguirus and pet in self.pengz_rows

    def check_and_award_trophies(self):
        """Award trophy if super_hits reaches maximum (5)"""
        if self.super_hits.get(self.pets[0], 0) == 5:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Count training perfect score achieved! Trophy awarded.")

    # ...existing code...
    def get_attack_count(self):
        """Outcome level 0-3 from the super-hit count.

        The Pendulum Color manual's own grading: a Megahit is five hits,
        three or four is the next band down, two is the lowest win and
        anything under that is a failed training.
        """
        hits = self.super_hits.get(self.pets[0], 0)
        if self.pengz:
            # The PENGZ's results: none, 1-2, 3-4 super hits, a Megahit.
            return pengz_count_match.grade(hits)
        if hits >= 5:
            return 3
        if hits >= 3:
            return 2
        if hits >= 2:
            return 1
        return 0
