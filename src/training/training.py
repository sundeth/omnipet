#=====================================================================
# Training (Base Class for All Training Modes)
#=====================================================================
import pygame

from ui.ui_constants import TEXT_FONT
from core import game_globals, runtime_globals
from models.animation import PetFrame
from ui.fx_settings import flashy
from ui.ui_manager import UIManager
from ui.components.animated_sprite import AnimatedSprite
from battle import combat_constants
from battle.attack_fx import AttackFX, look_of, share_look
import core.constants as constants
from utils.pet_utils import distribute_pets_evenly, get_training_targets
from utils.sprite_utils import resize_pet_frame, snap_pet_sprite_size
from utils.pygame_utils import blit_with_cache, blit_with_shadow, load_attack_sprites, load_crit_attack_sprites, module_attack_sprites, module_crit_attack_sprites
from utils.scene_utils import change_scene
from models.game_quest import QuestType
from utils.quest_event_utils import update_quest_progress
from utils.module_utils import get_module


# Attack-prep timeline lives in battle.combat_constants and is shared with the
# battle encounter so training and battle stay visually consistent. Re-export
# under their old names for any subclass that imports them directly.
from battle.combat_constants import (
    ATTACK_PREP_BASE_FRAMES,
    compute_attack_anim_state,
    shot_formation,
)

TRAINING_READY_SOUND = "training_ready"
#: The currency screen, after the result, stays as long as the result does.
CURRENCY_SCREEN_FRAMES = combat_constants.RESULT_SCREEN_FRAMES
#: The result banner for each outcome grade, 0-3: the grade the training
#: pays (grade_for / get_attack_count), so the screen never says GREAT for a
#: Good or a loss. A minigame whose top result has its own name (the Color
#: line's Megahit) passes it as ``top``.
GRADE_BANNERS = ("bad", "good", "great", "excellent")


def palette_of(sprite, count=3):
    """White and *sprite*'s *count* commonest colours (opaque, not its colour
    key, not near black), e.g. a target's for the debris that flies off it.
    None when it has too few."""
    key = sprite.get_colorkey()
    has_alpha = bool(sprite.get_flags() & pygame.SRCALPHA)
    w, h = sprite.get_size()
    step = max(1, min(w, h) // 24)
    tally = {}
    for y in range(0, h, step):
        for x in range(0, w, step):
            c = sprite.get_at((x, y))
            if (has_alpha and c[3] < 128) or (key is not None and tuple(c)[:3] == tuple(key)[:3]):
                continue
            rgb = (c[0] // 16 * 16, c[1] // 16 * 16, c[2] // 16 * 16)
            if sum(rgb) < 90:
                continue
            tally[rgb] = tally.get(rgb, 0) + 1
    picks = [c for c, _n in sorted(tally.items(), key=lambda item: -item[1])[:count]]
    if len(picks) < 2:
        return None
    return ((255, 255, 255),) + tuple(picks)


def grade_banner(grade, top="excellent"):
    """The banner name (an AnimatedSprite ``play_<name>``) for a 0-3 grade."""
    grade = max(0, min(3, int(grade or 0)))
    return top if grade == 3 else GRADE_BANNERS[grade]


class Training:
    """
    Training mode where players build up strength by holding a bar.

    Every minigame runs the same phases: ``alert`` (READY, its sound),
    ``charge`` (the minigame itself), the attack phases where it has them
    (``wait_attack``, ``attack_move``, ``impact``), ``result`` (BAD, GOOD,
    GREAT or EXCELLENT), and ``currency``, which shows the pets side by side
    with what the training earned in their modules' currencies. A training
    that earned nothing skips it.

    Two buttons, the same in every minigame (owner, 2026-11-07), read by
    ``handle_input`` before the minigame's own ``handle_event``:
        A (ACTION)  the minigame's action, during the play only (PLAY_PHASES):
                    held or mashed past the end it never skips anything. A
                    click or a tap is A. A minigame played by shaking
                    (ACTION_EVENT "SHAKE") takes A as its shake, and Y as it
                    always did (owner, 2026-11-07: a minigame keeps its own
                    buttons unless they conflict with another's).
        B (CANCEL)  ``cancel``: during the play, leave for the training menu
                    without a result (the play's cost stays paid); after it,
                    step past the show (the attack, then the result banner,
                    then the earnings). The pointer's EXIT button is B.
    START, SELECT, X, L, R and the right click do nothing in a minigame (they
    turn the menu's pages and switch its strip), so they cannot reach the
    scene around it either. The arrows reach the minigames steered with them
    (Head to Head, M.O.G.E.R.A.'s counter, the iC's Poop Dodge, Shuffle and
    Digi Whack), which keep them (owner, 2026-11-07).
    """

    #: The two buttons (see the class docstring)
    ACTION = "A"
    CANCEL = "B"
    #: Buttons a minigame never sees
    IGNORED = ("START", "SELECT", "X", "L", "R", "RCLICK")
    #: The phases in which the minigame is played: B leaves from them
    PLAY_PHASES = ("charge",)
    #: The sound a wave (or the volley) makes as it leaves: the game's, or a
    #: device's own (the iC's, the Twin's)
    ATTACK_SOUND = "attack"
    #: The event the minigame plays on, when it is not A (the shaking ones)
    ACTION_EVENT = None
    #: Its own READY and result banners: a set in ui/banners/ (None: the
    #: shared Combat ones)
    BANNERS = None
    #: The minigame's own background under its play (owner, 2026-11-08:
    #: unique drawn ones, as the iC's stages, Count Match Classic's sky and
    #: Count Bar's Mini picture are -- not the modules' pictures reused --
    #: moving very slightly, Gameplay > Animated BGs; training only):
    #: ``make_backdrop()`` returns an object with ``draw(surface)``, drawn in
    #: BACKDROP_PHASES unless a full-screen banner covers it; None, the
    #: scene's own background.
    BACKDROP_PHASES = ("wait_attack", "attack_move", "impact", "result")
    #: The hit counter at the top left, level with EXIT (owner, 2026-11-08:
    #: "for minigames that have their results based on super hits/score ...
    #: show as the pets do their attacks the super-hit or whatever the module
    #: use stats goes up"): what the module calls the hits it counts (SUPER
    #: HIT, SCORE...), None for none. As it prepares its attacks the minigame
    #: sets ``hud_values`` (what each wave adds, in the waves' order; a
    #: volley's one value) and ``hud_top`` (the name shown once every wave has
    #: flown at the top value, e.g. MEGAHIT!, or None); the count goes up as
    #: each wave fires.
    HUD_LABEL = None
    HUD_PHASES = ("wait_attack", "attack_move", "impact")
    #: The counter's LCD window (draw_hud): its glass and its ink (a
    #: minigame's own where its device has an LCD of another colour), the
    #: pixels a dot and the window's height at 1x (the frame's EXIT is 21)
    HUD_COLORS = ((200, 208, 186), (22, 28, 30))
    #: Whether the count is a number of hits, written with the device's
    #: multiplier cross ("Super Hit x3"); a score or a total goes without
    #: ("Score 12")
    HUD_TIMES = False
    HUD_DOT = 2
    HUD_HEIGHT = 21

    #: The pets' column (1x, owner 2026-11-07: "flair to the pet positions"):
    #: under the minigame's EXIT, off the right edge, and with three or four
    #: every other one a step back, so they stand as a group, not a list
    PETS_TOP = 22
    PETS_RIGHT = 16
    PETS_STAGGER = 8
    #: A pet's lunge and recoil as its shot leaves (1x pixels a step, + back),
    #: for a shot of power 2 (power 1 three quarters of it, power 3 more)
    RECOIL = (-4, -2, 3, 4, 3, 2, 1)
    RECOIL_POWER = {1: 0.75, 2: 1.0, 3: 1.4}
    #: The pets move a beat apart (30 fps steps between one pet and the next),
    #: so a volley has a rhythm; a crouch before the jump back (steps, 1x
    #: pixels), and the lunge's overshoot past the rest place (steps, pixels)
    STAGGER = 1.5
    CROUCH_STEPS, CROUCH = 4, 2
    OVERSHOOT_STEPS, OVERSHOOT = 3, 2
    #: A special attack's cut-in round its SPECIAL frame sliding in (owner,
    #: 2026-11-08: "the special attacks (that show the special frame) we can
    #: add some flair"), in 30 fps steps of the prep: the band behind the pet
    #: opens from and is open at CUTIN_OPEN, closes from and is gone at
    #: CUTIN_CLOSE; its colours; the glow round the pet
    CUTIN_OPEN = (5, 10)
    CUTIN_CLOSE = (33, 38)
    CUTIN_DEEP = (20, 14, 46)
    CUTIN_GLOW = (46, 32, 96)
    CUTIN_RIM = (255, 214, 96)
    CUTIN_STREAKS = ((255, 240, 180), (255, 170, 70), (170, 140, 255))
    AURA = (255, 214, 96)

    #: The shots' sizes (owner, 2026-11-10: the attacks "look bigger than the
    #: pets shooting them"; a basic sprite at 2x beside a real critical sprite
    #: was "too out of place"; "in real devices, attack sprites are usually
    #: half of a character"). An ordinary sprite is always drawn at its own
    #: size, half the Digimon's height. Stronger shots are MORE of them, not
    #: bigger ones: a double one under the other, a triple the double with
    #: the third behind (``shot``: combat_constants.shot_formation; owner,
    #: 2026-11-11). A critical is the Digimon's own critical sprite (loaded at
    #: 1.5 times the Digimon's height, utils.pygame_utils.CRIT_SCALE; owner,
    #: 2026-11-11: "the real critical sprites still look smaller than
    #: fallback sprites") or, where it has none, its ordinary sprite grown by
    #: CRIT_GROW (4 pixels for every 3: whole pixels a dot at every screen
    #: scale); either way inside a thin rim (CRIT_RIM) with a few small
    #: sparks twinkling round it in flight (``critical``, ``draw_shot``).
    CRIT_GROW = (4, 3)
    CRIT_RIM = (255, 214, 96)
    #: A critical's sparks in flight: (x, y) as fractions of its picture, and
    #: how long each takes to come and go (30 fps steps)
    CRIT_SPARKS = ((0.92, 0.10), (0.70, 0.96), (1.04, 0.62))
    CRIT_SPARK_STEPS = 14
    #: A volley too weak to reach its target (a Bad charge) falls short of it
    #: by this much (1x), sinking as it comes
    FIZZLE_SHORT = 34

    #: A volley's hit held on screen before the impact screen (steps): 1/3 s,
    #: so the target's lit flash and the impact's first picture are that far
    #: apart (flash safety: utilities/claude/ui_rework/flash_check.py)
    HIT_HOLD = 10

    def __init__(self, ui_manager: UIManager) -> None:
        self.ui_manager = ui_manager
        self.phase = "alert"
        self.frame_counter = 0

        self.attack_positions = []
        self.attack_phase = 1
        self.attack_waves = []
        self.current_wave_index = 0
        self.flash_frame = 0
        self.impact_counter = 0
        self.attacks_prepared = False
        self.phase2_reached = False

        # Animated sprite component for full-screen animations; a minigame
        # with banners of its own plays them through it
        self.animated_sprite = AnimatedSprite(ui_manager)
        if self.BANNERS:
            from ui.components.minigame_banners import MinigameBanners, load_set
            if load_set(self.BANNERS):
                self.animated_sprite = MinigameBanners(ui_manager, self.BANNERS)

        # Pet sprite caching for training display
        self._pet_sprite_cache = {}
        self.pet_state = None

        # Load only the trophy sprite since it's not handled by AnimatedSprite
        self.trophy_sprite = self.ui_manager.load_sprite_integer_scaling(name="Trophies", prefix="Status")

        self.background_color = (0, 0, 0)
        self.flash_color = (255, 216, 0)

        self.attack_sprites = load_attack_sprites()
        self.crit_attack_sprites = load_crit_attack_sprites()
        self._alert_anim_started = False
        self._impact_anim_started = False
        self._ready_sound_triggered = False
        self._ready_sound_started = False
        self._ready_sound_fallback = False
        self.alert_duration_frames = combat_constants.ALERT_DURATION_FRAMES

        self.pets = get_training_targets()
        self.module_attack_sprites = {}
        self.module_crit_attack_sprites = {}
        for pet in self.pets:
            self.module_attack_sprites[pet.module] = module_attack_sprites(pet.module)
            self.module_crit_attack_sprites[pet.module] = module_crit_attack_sprites(pet.module)

        # Crit-slide eligibility flags (set by subclasses in prepare_attacks).
        self.special_attack_active = False
        #: The hit counter's waves, its top name, the count so far (HUD_LABEL)
        self.hud_values = []
        self.hud_top = None
        self._hud_count = 0
        self._hud_fired = 0
        self._hud_pop = 0
        self.attack_wave_kinds = []
        # True during the 35-frame attack-prep window (idle → slide/jump-back →
        # move-forward → TRAIN2). False once the shot has fired and the sprite
        # is flying. Re-armed when the next wave begins.
        self._wave_in_prep = False
        self._costs_paid = False

        # Weight and flash (battle.attack_fx): the pets' recoil, the
        # flashes, the hits
        self.fx = AttackFX()
        self._fired_tick = None
        self._gather_tick = -1
        #: A shot's picture (by id) -> (power 1-3, critical); the pictures made
        self._shot_meta = {}
        self._shot_cache = {}
        #: A Bad charge's volley falls short of the target (prepare_volley)
        self.volley_fizzles = False

    def pay_training_costs(self):
        """Charge each pet that plays this training its module's training cost
        (GamePet.pay_training_cost: the battle cost, where the module says
        training costs the same). Once a play: the training scene calls it as
        the play starts; a minigame that narrows `pets` (the iC's) calls it
        itself once they are known, and the scene's call is then a no-op."""
        if getattr(self, "_costs_paid", False):
            return
        self._costs_paid = True
        from utils.pet_utils import pay_training_cost
        for pet in getattr(self, "pets", None) or []:
            pay_training_cost(pet)

    def _is_dot_pet(self, pet):
        """Return True if this pet is currently rendered using dot sprites."""
        enable_old = getattr(game_globals.configuration, 'enable_old_sprites', False)
        if not enable_old:
            return False
        module = get_module(pet.module)
        if module is None:
            return False
        primary = getattr(module, 'primary_sprite_format', 'Color')
        secondary = getattr(module, 'secondary_sprite_format', 'HD')
        return primary == 'Dot' or secondary == 'Dot'

    def get_attack_sprite(self, pet, attack_id):
        """
        Get attack sprite for a pet, preferring module-specific sprites over defaults.
        Dot variants are selected only for pets currently rendered as dot (enable_old + Dot format).
        """
        is_dot = self._is_dot_pet(pet)

        if pet.module in self.module_attack_sprites:
            module_dict = self.module_attack_sprites[pet.module]
            if is_dot:
                dot_sprite = module_dict.get(f"{attack_id}_dot")
                if dot_sprite:
                    return dot_sprite
            sprite = module_dict.get(str(attack_id))
            if sprite:
                return sprite

        if is_dot:
            dot_sprite = self.attack_sprites.get(f"{attack_id}_dot")
            if dot_sprite:
                return dot_sprite
        return self.attack_sprites.get(str(attack_id))

    def get_crit_attack_sprite(self, pet, attack_id):
        """
        Get a critical-attack sprite for a critical hit.
        Priority: module-specific atk_crit folder → global assets/atk_crit folder.
        Returns None if nothing found — callers should fall back to normal atk + scale2x.
        Dot variants are selected only for pets currently rendered as dot.
        """
        is_dot = self._is_dot_pet(pet)

        crit_dict = self.module_crit_attack_sprites.get(pet.module, {})
        if is_dot:
            dot_sprite = crit_dict.get(f"{attack_id}_dot")
            if dot_sprite:
                return dot_sprite
        sprite = crit_dict.get(str(attack_id))
        if sprite:
            return sprite

        if is_dot:
            dot_sprite = self.crit_attack_sprites.get(f"{attack_id}_dot")
            if dot_sprite:
                return dot_sprite
        return self.crit_attack_sprites.get(str(attack_id))

    def shot(self, sprite, count=1):
        """*count* of *sprite* flying together, all at the sprite's own size
        (a single is the sprite itself), in combat_constants.shot_formation:
        a double one under the other, the lower a little behind; a triple
        the double with the third behind them; none overlapping (owner,
        2026-11-11; they flew in a row, overlapping, until then). Made once;
        its power 2 (only a critical is 3)."""
        if sprite is None or count <= 1:
            return sprite
        cache = self.__dict__.setdefault("_shot_cache", {})
        key = ("formation", id(sprite), count)
        entry = cache.get(key)
        if entry is None or entry[0] is not sprite:
            w, h = sprite.get_size()
            places = shot_formation(count, w, h, runtime_globals.UI_SCALE)
            left, top = min(x for x, _y in places), min(y for _x, y in places)
            right = max(x for x, _y in places) + w
            bottom = max(y for _x, y in places) + h
            picture = pygame.Surface((right - left, bottom - top), pygame.SRCALPHA).convert_alpha()
            for x, y in reversed(places):               # the leader drawn last
                picture.blit(sprite, (x - left, y - top))
            entry = cache[key] = (sprite, picture)
            self.__dict__.setdefault("_shot_meta", {})[id(picture)] = (2, False)
            share_look(sprite, picture)
        return entry[1]

    def critical(self, base, crit=None):
        """A critical shot's picture: *crit* (the Digimon's own critical
        sprite) where it has one, otherwise *base* (its ordinary sprite)
        grown by CRIT_GROW; inside a rim of CRIT_RIM. Made once."""
        source = crit if crit is not None else base
        if source is None:
            return None
        cache = self.__dict__.setdefault("_shot_cache", {})
        key = ("crit", id(source), crit is not None)
        entry = cache.get(key)
        if entry is None or entry[0] is not source:
            picture = source
            if crit is None:
                up, down = self.CRIT_GROW
                w, h = source.get_size()
                picture = pygame.transform.scale(source, (w * up // down, h * up // down))
            d = max(1, int(runtime_globals.UI_SCALE))
            w, h = picture.get_size()
            mask = pygame.mask.from_surface(picture, 127)
            rim = mask.to_surface(setcolor=self.CRIT_RIM + (255,), unsetcolor=(0, 0, 0, 0))
            out = pygame.Surface((w + 2 * d, h + 2 * d), pygame.SRCALPHA).convert_alpha()
            for ox, oy in ((0, d), (2 * d, d), (d, 0), (d, 2 * d), (0, 0), (2 * d, 0), (0, 2 * d), (2 * d, 2 * d)):
                out.blit(rim, (ox, oy))
            out.blit(picture, (d, d))
            entry = cache[key] = (source, out)
            self.__dict__.setdefault("_shot_meta", {})[id(out)] = (3, True)
            share_look(source, out)
        return entry[1]

    def critical_for(self, pet, base=None):
        """*pet*'s critical shot: its critical sprite (``atk_alt_2`` in the
        crit bank) or its strong sprite grown (``critical``)."""
        if base is None:
            alt_id = getattr(pet, "atk_alt", 0) or 0
            base = (self.get_attack_sprite(pet, alt_id) if alt_id > 0 else None) \
                or self.get_attack_sprite(pet, getattr(pet, "atk_main", 0))
        alt2_id = getattr(pet, "atk_alt_2", 0) or 0
        crit = self.get_crit_attack_sprite(pet, alt2_id) if alt2_id > 0 else None
        return self.critical(base, crit)

    def volley_shot(self, pet, grade):
        """What *pet* throws in a volley game (the Dummy, Count Match
        Classic, Punch, M.O.G.E.R.A.) for the charge's 0-3 *grade*: its weak
        sprite once (a Bad's falls short: ``volley_fizzles``), its strong one
        twice for a Great, a critical for the top."""
        main = self.get_attack_sprite(pet, getattr(pet, "atk_main", 0))
        if grade <= 1 or main is None:
            return main
        alt_id = getattr(pet, "atk_alt", 0) or 0
        strong = (self.get_attack_sprite(pet, alt_id) if alt_id > 0 else None) or main
        if grade == 2:
            return self.shot(strong, 2)
        return self.critical_for(pet, strong)

    def prepare_volley(self, grade, fizzle=True):
        """Queue every pet's shot of a volley game for the charge's 0-3
        *grade*, each on its own lane. A Bad (0) still fires (owner,
        2026-11-10: the pets wound up and nothing left them), a weak shot
        that falls short of the target (*fizzle*)."""
        s = runtime_globals.UI_SCALE
        self.volley_fizzles = bool(fizzle) and grade <= 0
        self.attack_positions = []
        for i, pet in enumerate(self.pets):
            sprite = self.volley_shot(pet, grade)
            if sprite is None:
                continue
            x = runtime_globals.SCREEN_WIDTH - int(48 * s) - int(70 * s)
            self.attack_positions.append((sprite, (x, self.lane_y(i) - sprite.get_height() // 2)))

    def line_pattern(self, pet, charge, protocol):
        """The five attacks *pet* really throws at this charge, on *protocol*.

        A training minigame belongs to a device line -- the Xai bar is the
        DMX's and Count Match Z the Pendulum Z's -- so it plays that line's
        table, read for this pet's own stage and level. The four hardcoded
        rows this replaces were the same for every Digimon in the party, so a
        Baby II and an Omnimon trained identically, and neither threw
        anything its device would have thrown.
        """
        from battle.sim.battle_utils import get_attack_pattern
        try:
            level = int(getattr(pet, "level", 1) or 1)
        except (TypeError, ValueError):
            level = 1
        return get_attack_pattern(level, charge, protocol,
                                  stage=getattr(pet, "stage", None))

    def ladder_sprite(self, pet, value):
        """The sprite a pattern value draws, and whether it is the critical.

        The five attack types are two ladders crossed: **a weak shot draws
        `atk_main` and a strong one `atk_alt`**, and each goes out once or
        twice -- 1 weak single, 2 strong single, 3 weak double, 4 strong
        double, 5 the critical. That is the same ladder
        `BattleEncounter._ladder_shot` draws, and the copy this replaces had
        2 and 3 the other way round, so a strong single drew as a weak double
        and a weak double as a strong single. It went unseen because training
        threw made-up rows that no table had to agree with.

        A pet with no `atk_alt` cannot tell the strong shots apart by sprite,
        so it tells them apart by count -- the JSON's own fallbacks, which do
        collide 2 with 3.

        `atk_alt_2` indexes the **crit** bank and not the ordinary one, so an
        id with nothing behind it drops to the ladder's own answer at double
        size rather than naming an unrelated ordinary shot.
        """
        main = self.get_attack_sprite(pet, getattr(pet, "atk_main", 0))
        if not main:
            return None, False
        alt_id = getattr(pet, "atk_alt", 0) or 0
        alt = self.get_attack_sprite(pet, alt_id) if alt_id > 0 else None
        alt2_id = getattr(pet, "atk_alt_2", 0) or 0

        # Sizes (owner, 2026-11-10; see CRIT_GROW): a sprite is never drawn
        # bigger for a stronger shot and there are no triples: weak and
        # strong are the sprite (a pet with no `atk_alt` throws its only
        # one), single and double the count, and only the critical is big.
        if value >= 5:
            crit = (self.get_crit_attack_sprite(pet, alt2_id)
                    if alt2_id > 0 else None)
            return self.critical(alt or main, crit), True
        if value == 4:
            return self.shot(alt or main, 2), False
        if value == 3:
            return self.shot(main, 2), False
        if value == 2:
            return alt or main, False
        return main, False

    def _has_special_frame(self, pet):
        """Check if a pet has a valid SPECIAL frame (PetFrame.SPECIAL = 15)."""
        sprite_list = runtime_globals.pet_sprites.get(pet)
        if sprite_list and len(sprite_list) > PetFrame.SPECIAL.value:
            return sprite_list[PetFrame.SPECIAL.value] is not None
        return False

    def _get_pet_module(self, pet):
        """Get the GameModule object for a pet."""
        return get_module(pet.module)

    def _is_critical_attack(self, pet, anim_hits):
        """Check if this attack should use the special/critical animation."""
        module = self._get_pet_module(pet)
        if not module:
            return False
        return (anim_hits >= 5 and 
                getattr(module, 'enable_special_attack_sprite', False) and 
                self._has_special_frame(pet))

    def update(self):
        # Update animated sprite component
        self.animated_sprite.update()
        self.fx.update()

        if self.phase == "alert":
            self.update_alert_phase()
        elif self.phase == "charge":
            self.update_charge_phase()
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

    def update_alert_phase(self):
        if not self._ready_sound_triggered:
            sound_duration = runtime_globals.game_sound.get_duration(self.READY_TUNE)
            if sound_duration > 0:
                self.alert_duration_frames = max(
                    1,
                    int(round(sound_duration * game_globals.configuration.frame_rate)),
                )

            channel = runtime_globals.game_sound.play(self.READY_TUNE)
            self._ready_sound_triggered = True

            # Muted audio or an unavailable mixer has no real playback start to
            # observe. Keep the visual ready phase at the asset's duration.
            if channel is None:
                self._ready_sound_started = True
                self._ready_sound_fallback = True
                self.frame_counter = 0
                self._alert_anim_started = False        # READY from now (draw_alert)

        if not self._ready_sound_started:
            if runtime_globals.game_sound.is_playing(self.READY_TUNE):
                # Mixer startup may lag behind Sound.play(). Begin both the
                # alert counter and its visual only after playback is active:
                # READY starts again from here (draw_alert), on its sound's
                # beats, whatever was held before
                self._ready_sound_started = True
                self.frame_counter = 0
                self._alert_anim_started = False
            else:
                self.frame_counter = 0
                return

        if (
            not self._ready_sound_fallback
            and not runtime_globals.game_sound.is_playing(self.READY_TUNE)
        ):
            self._finish_alert_phase()
            return

        if self.frame_counter >= self.alert_duration_frames:
            self._finish_alert_phase()

    def _finish_alert_phase(self):
        runtime_globals.game_sound.stop(self.READY_TUNE)
        self.animated_sprite.stop()
        self.phase = "charge"
        self.frame_counter = 0
        self.bar_timer = pygame.time.get_ticks()

    def update_charge_phase(self):
        pass

    def update_wait_attack_phase(self):
        """20-frame idle pause between charge and the first attack burst.

        Applies uniformly to wave-based modes (count/count_z/excite) and
        single-shot modes (dummy/shake/count_classic/mogera). Pets stay in
        IDLE1 for the duration; the per-wave prep inside ``attack_move`` then
        plays the full pre-shot animation (slide/jump → forward → TRAIN2).
        """
        if self.frame_counter >= combat_constants.WAIT_ATTACK_READY_FRAMES:
            self.phase = "attack_move"
            self.frame_counter = 0
            self._wave_in_prep = True

    def update_attack_move_phase(self):
        """Run the per-burst animation prep, then defer to ``move_attacks``.

        Wave-based modes get one prep window per wave (re-armed when
        ``move_attacks`` advances ``current_wave_index``). Single-shot modes
        get one prep window before their first sprite begins moving and then
        run as before.
        """
        if self._wave_in_prep:
            if self.frame_counter >= self._prep_total_frames():
                self._wave_in_prep = False
                self.frame_counter = 0
                # A charge too weak to fire queues no shot at all (dummy, shake
                # and count_classic at 0 attacks): nothing would ever reach the
                # target, so the phase waited forever. Straight to the result.
                if not self.attack_waves and not self.attack_positions:
                    self.phase = "result"
                    return
                # Shot fires NOW — play the attack sound regardless of subclass
                # so single-shot modes (dummy/shake/count_classic/mogera) get it
                # too. Adventure mode keeps its silent shot in battle_encounter.
                runtime_globals.game_sound.play(self.attack_sound())
                self._fire()
                self._hud_fire()
            return

        # All waves done (wave-based) — let move_attacks transition to result.
        if self.attack_waves and self.current_wave_index >= len(self.attack_waves):
            self.move_attacks()
            return

        prev_idx = self.current_wave_index
        self.move_attacks()
        if (self.attack_waves
                and self.current_wave_index != prev_idx
                and self.current_wave_index < len(self.attack_waves)):
            self._wave_in_prep = True
            # Waves after the first skip the idle lead-in of the prep window
            # so the bursts chain faster. Crit waves keep the full timeline —
            # the SPECIAL slide-in starts inside the skipped region.
            if not self._is_current_wave_crit():
                self.frame_counter = int(
                    combat_constants.JUMP_START_F * (constants.FRAME_RATE / 30))

    def attack_sound(self):
        """The sound of the wave (or the volley) leaving now: ATTACK_SOUND,
        unless a minigame's device sounds its attacks apart (the iC's
        critical, the Twin's double shot)."""
        return self.ATTACK_SOUND

    #: READY's sound, and the result's when won and when lost: the game's,
    #: unless a minigame's device has its own (the Twin's, round 13)
    READY_TUNE = TRAINING_READY_SOUND
    WIN_SOUND = "attack_fail"
    LOSE_SOUND = "fail"

    def _prep_total_frames(self):
        """Total frames in the per-wave prep window, scaled to the active FPS."""
        return int(ATTACK_PREP_BASE_FRAMES * (constants.FRAME_RATE / 30))

    def _is_current_wave_crit(self):
        """True if the current wave should trigger the special slide-in."""
        idx = self.current_wave_index
        return (
            self.special_attack_active
            and idx < len(self.attack_wave_kinds)
            and self.attack_wave_kinds[idx] == 5
        )

    def _compute_pet_attack_anim(self, pet, is_crit_wave, delay=0.0):
        """Resolve a pet's prep-frame state at the current ``frame_counter``.

        Thin training-side adapter around the shared timeline in
        ``combat_constants.compute_attack_anim_state``. Translates the abstract
        ``slide_progress`` into the concrete on-screen slide x for the
        right-anchored pet roster. *delay* (30 fps steps) runs this pet's
        timeline that much behind (the pets a beat apart).

        Training's own touches on the jump-back timeline (owner, 2026-11-07:
        the pets' movements "can improve a little"; the battles keep the
        shared one until they take these): a crouch before the jump, the jump
        back eased, the move forward accelerating into a lunge that
        overshoots the rest place and settles.

        Returns ``(frame_enum, forward_offset, jump_offset, slide_x_or_None)``.
        """
        fps_scale = constants.FRAME_RATE / 30.0
        f = self.frame_counter / fps_scale if fps_scale > 0 else float(self.frame_counter)
        f = max(0.0, f - delay)

        frame, fwd, jmp, slide_progress = compute_attack_anim_state(
            f, is_crit_wave, self._has_special_frame(pet)
        )
        flair = flashy()
        if slide_progress is None:
            if flair and not (is_crit_wave and self._has_special_frame(pet)):
                fwd, jmp = self._shape_prep(f, fwd, jmp)
            return frame, fwd, jmp, None

        # Training's slide comes from fully off the screen and eases in (on
        # its cut-in, _draw_cutins); the battles keep theirs, and so does
        # training with Flashy Effects off
        sprite_w = runtime_globals.OPTION_ICON_SIZE * 2
        if flair:
            start_x = float(runtime_globals.SCREEN_WIDTH + int(2 * runtime_globals.UI_SCALE))
        else:
            start_x = float(runtime_globals.SCREEN_WIDTH - sprite_w * 3 // 4)
        target_x = float(
            runtime_globals.SCREEN_WIDTH
            - sprite_w
            - int(2 * runtime_globals.UI_SCALE)
        )
        eased = 1 - (1 - slide_progress) ** 3 if flair else slide_progress
        slide_x = start_x + (target_x - start_x) * eased
        return frame, fwd, jmp, int(slide_x)

    def _shape_prep(self, f, fwd, jmp):
        """The jump-back timeline reshaped (see _compute_pet_attack_anim)."""
        from battle.combat_constants import (BACK_OFFSET_JUMP, JUMP_END_F, JUMP_START_F,
                                             MOVE_FORWARD_START_F, TRAIN2_START_F)
        if JUMP_START_F - self.CROUCH_STEPS <= f < JUMP_START_F:
            return 0.0, -float(self.CROUCH)                     # crouch
        if JUMP_START_F <= f < JUMP_END_F:
            jb = (f - JUMP_START_F) / max(1, JUMP_END_F - JUMP_START_F)
            return BACK_OFFSET_JUMP * (jb * jb * (3 - 2 * jb)), jmp
        if MOVE_FORWARD_START_F <= f < TRAIN2_START_F:
            mf = (f - MOVE_FORWARD_START_F) / max(1, TRAIN2_START_F - MOVE_FORWARD_START_F)
            return BACK_OFFSET_JUMP * (1 - mf * mf), jmp      # accelerating
        if TRAIN2_START_F <= f < TRAIN2_START_F + self.OVERSHOOT_STEPS:
            k = (f - TRAIN2_START_F) / self.OVERSHOOT_STEPS
            return -self.OVERSHOOT * (1 - k), jmp              # past rest, settling
        return fwd, jmp

    def _hit_hold_frames(self):
        return int(self.HIT_HOLD * (constants.FRAME_RATE / 30))

    def update_impact_phase(self):
        self.flash_frame += 1
        if self.flash_frame >= combat_constants.IMPACT_DURATION_FRAMES + self._hit_hold_frames():
            self.animated_sprite.stop()
            self.phase = "result"
            self.frame_counter = 0

    def update_result_phase(self):
        if self.frame_counter >= combat_constants.RESULT_SCREEN_FRAMES:
            self.finish_training()

    def update_currency_phase(self):
        if self.frame_counter >= CURRENCY_SCREEN_FRAMES:
            self.finish_training()

    def move_attacks(self):
        pass

    def finish_training(self):
        """The result is over (or skipped): apply it, then show the currency
        it earned before leaving -- or leave at once when it earned none.
        From the currency screen, leave."""
        if getattr(self, "_results_applied", False):
            self.leave_training()
            return
        self._results_applied = True
        self.earnings = self.apply_training_results() or []
        if self.earnings:
            self.animated_sprite.stop()
            self.phase = "currency"
            self.frame_counter = 0
        else:
            self.leave_training()

    def apply_training_results(self):
        """Apply the outcome: the sound, the quest, trophies, each pet's
        training and the module currencies. Returns what was paid,
        ``[(module name, currency name, amount), ...]``."""
        won = self.check_victory()
        if won:
            runtime_globals.game_sound.play(self.WIN_SOUND)

            # Update TRAINING quest progress when training is won
            update_quest_progress(QuestType.TRAINING, 1)
        else:
            runtime_globals.game_sound.play(self.LOSE_SOUND)

        # Check for trophy conditions and award trophies
        self.check_and_award_trophies()

        results = []
        for pet in self.pets:
            pet_won, grade = self.won_for(pet, won), self.grade_for(pet)
            pet.finish_training(pet_won, grade=grade, phase2=self.phase2_reached,
                                anguirus=self.anguirus_for(pet))
            results.append((pet, pet_won, grade))

        # Module currencies: each module that had a pet in the training is
        # paid once, for the best outcome among its pets.
        from utils.currency_utils import pay_earnings, training_earnings
        return pay_earnings(training_earnings(results))

    def leave_training(self):
        """Back to the game, once: the scene changes on the next frame, and
        the phase timer would call again until it does."""
        if getattr(self, "_left", False):
            return
        self._left = True
        distribute_pets_evenly()
        change_scene("game")

    def grade_for(self, pet):
        """The 0-3 outcome *pet* is credited with. Shared by the whole party
        unless a mode throws each pet its own row (Count Bar)."""
        return self.get_attack_count()

    def play_grade_banner(self, grade, top="excellent"):
        """Play the result banner of the 0-3 *grade* (``grade_banner``)."""
        duration = combat_constants.RESULT_SCREEN_FRAMES / constants.FRAME_RATE
        getattr(self.animated_sprite, "play_" + grade_banner(grade, top))(duration)

    def quit_charge(self):
        """Leave the play without a result (``cancel`` during the play)."""
        self.cancel()

    def cancel(self):
        """B, or the EXIT button. During the play: leave for the training
        menu without a result (phase "exit", which the scene takes back to
        its menu; the play's cost is already paid, as in every minigame).
        After it: on through the show, one step a press -- the attack to the
        result, the result to the earnings, the earnings out."""
        if self.phase in ("alert", "exit"):
            return
        runtime_globals.game_sound.play("cancel")
        if self.phase in self.PLAY_PHASES:
            self.animated_sprite.stop()
            self.phase = "exit"
        elif self.phase in ("result", "currency"):
            self.finish_training()
        else:
            self.animated_sprite.stop()
            self.phase = "result"
            self.frame_counter = 0

    def handle_input(self, event):
        """Every button and pointer event, from the scene: A and B as the
        class docstring says, then the minigame's own ``handle_event``."""
        event_type = event[0]
        if self.phase in ("alert", "exit") or event_type in self.IGNORED:
            return
        if event_type == self.CANCEL:
            self.cancel()
            return
        if event_type == "Y" and not self.ACTION_EVENT:
            return                              # only the shaking minigames' own
        if event_type in (self.ACTION, "LCLICK", "Y"):
            if self.phase not in self.PLAY_PHASES:
                return                          # never a skip
            if self.ACTION_EVENT:
                event = (self.ACTION_EVENT, event[1])
        self.handle_event(event)

    def anguirus_for(self, pet):
        """Whether *pet* trained with Anguirus (the PENGZ Count Match's every
        fifth training), which pays its own G-Cells."""
        return False

    def won_for(self, pet, won):
        """Whether *pet* succeeded; the session's verdict unless a mode grades
        each pet on its own row."""
        return won

    def _any_pet_shows_trophies(self):
        """Whether any pet in this session is on a device with a trophy meter.

        Trophies are a per-device stat, declared through visible_stats the same
        way the status screen decides what to show. Training a pet from a
        device that has no trophies used to flash a "+1 trophy" anyway, which
        promised a reward the player can never see.
        """
        if not hasattr(self, "_shows_trophies"):
            from utils.module_utils import get_module
            shows = False
            for pet in self.pets:
                module = get_module(getattr(pet, "module", None))
                stats = getattr(module, "visible_stats", None) or []
                if any("trophies" in str(s).lower() for s in stats):
                    shows = True
                    break
            self._shows_trophies = shows
        return self._shows_trophies

    def draw_trophy_notification(self, surface, quantity=1):
        if quantity > 0 and self._any_pet_shows_trophies():
            """Draw a small trophy icon with +1 in the bottom right corner"""
            from utils.asset_utils import font_load
            trophy_size = int(24 * runtime_globals.UI_SCALE)
            font = font_load(TEXT_FONT, int(24 * runtime_globals.UI_SCALE))
            plus_text = font.render(f"+{quantity}", True, constants.FONT_COLOR_YELLOW)

            # Draw trophy icon in bottom right
            trophy_x = runtime_globals.SCREEN_WIDTH - trophy_size - plus_text.get_width() - int(4 * runtime_globals.UI_SCALE)
            trophy_y = runtime_globals.SCREEN_HEIGHT - trophy_size
            blit_with_shadow(surface, self.trophy_sprite, (trophy_x, trophy_y))
            # Draw +1 text next to trophy
            
            text_x = trophy_x + trophy_size + int(2 * runtime_globals.UI_SCALE)
            text_y = trophy_y + int(4 * runtime_globals.UI_SCALE)
            blit_with_shadow(surface, plus_text, (text_x, text_y))

    def make_backdrop(self):
        """The minigame's own background (see BACKDROP_PHASES), or None."""
        return None

    def draw_backdrop(self, screen):
        """The minigame's own background under this phase's play."""
        if self.phase not in self.BACKDROP_PHASES:
            return
        if "_backdrop" not in self.__dict__:
            self._backdrop = self.make_backdrop()
        backdrop = self._backdrop
        if backdrop is None or self.animated_sprite.is_animation_playing():
            return                              # none, or a full-screen banner covers it
        backdrop.draw(screen)

    def draw(self, screen: pygame.Surface):
        self.draw_backdrop(screen)
        if self.phase == "alert":
            # READY does not advance before the delayed mixer playback has
            # actually begun (muted/unavailable audio uses the timed
            # fallback); until then it is held at its first moment, so the
            # screen is READY's rather than a blank one (owner, 2026-11-08: a
            # few frames of background only, the first time in)
            self.draw_alert(screen)
            if not self._ready_sound_started:
                self.hold_ready()
        elif self.phase == "charge":
            self.draw_charge(screen)
        elif self.phase == "wait_attack":
            self.draw_attack_ready(screen)
        elif self.phase == "attack_move":
            self.draw_attack_move(screen)
        elif self.phase == "impact":
            self.draw_impact(screen)
        elif self.phase == "result":
            self.draw_result(screen)
        elif self.phase == "currency":
            self.draw_currency(screen)
        self.draw_hud(screen)
        self.draw_fx(screen)

    # ------------------------------------------------------------ the hit counter
    def _hud_fire(self):
        """A wave (or the volley) leaves: the counter adds what it is worth."""
        if not self.HUD_LABEL or not self.hud_values:
            return
        if self.attack_waves:
            index = self.current_wave_index
            value = self.hud_values[index] if index < len(self.hud_values) else 0
        else:
            value = sum(self.hud_values)
        self._hud_fired += 1
        if value:
            self._hud_count += value
            self._hud_pop = self.fx.tick

    def _hud_text(self):
        """The counter's words now: (the label, the count or None, top):
        the label and its count, or the top name alone once every wave has
        flown at the top."""
        waves = len(self.attack_waves) if self.attack_waves else 1
        if self.hud_top and self._hud_fired >= waves:
            return self.hud_top, None, True
        return self.HUD_LABEL, self._hud_count, False

    def _hud_plate(self, label, count, top, pop):
        """The hit counter's picture at 1x: an LCD window (HUD_HEIGHT tall,
        its corners cut like the frame's tiles) with *label* and *count*
        (after the device's cross where HUD_TIMES) in the devices' dots
        (ui.lcd_font). *pop* 2: the count just went up (its digits reversed,
        a pixel up); 1: still reversed, settled. *top*: the whole window
        reversed, the top name alone."""
        from ui.lcd_font import ROWS, lcd_text
        paper, ink = self.HUD_COLORS
        if top:
            paper, ink = ink, paper
        shade = tuple((p * 5 + i) // 6 for p, i in zip(paper, ink))
        dot = self.HUD_DOT
        words = lcd_text(label, dot, ink, shade)
        # The device writes its multiplier apart from the words ("Super Hit",
        # then the cross and the number): three dots before it
        cross = lcd_text("x", dot, ink, shade) if (count is not None and self.HUD_TIMES) else None
        digits = None if count is None else lcd_text(str(count), dot, paper if pop else ink,
                                                     None if pop else shade)
        pad = 4
        # The digits keep a pixel each side for their reversed box, popped
        # or not, so the window never changes width as they pop
        gap = dot + 1
        tail = 0
        if digits:
            tail = 3 * dot + (cross.get_width() + gap if cross else 1) + digits.get_width() + 1
        width = pad + words.get_width() + tail + pad
        height = self.HUD_HEIGHT
        out = pygame.Surface((width, height))
        key = (255, 0, 255)
        out.fill(key)
        casing = tuple(c // 3 for c in ink) if not top else tuple(c // 3 for c in paper)
        out.fill(casing, (1, 0, width - 2, height))
        out.fill(casing, (0, 1, width, height - 2))
        out.fill(paper, (2, 1, width - 4, height - 2))
        out.fill(paper, (1, 2, width - 2, height - 4))
        # The glass: a light edge above and to the left, the shadow under
        light = tuple(min(255, c + 22) for c in paper)
        out.fill(light, (2, 1, width - 4, 1))
        out.fill(light, (1, 2, 1, height - 4))
        out.fill(shade, (2, height - 2, width - 4, 1))
        out.fill(shade, (width - 2, 2, 1, height - 4))
        y = (height - ROWS * dot) // 2 + 1
        out.blit(words, (pad, y))
        if digits:
            x = pad + words.get_width() + 3 * dot
            if cross:
                out.blit(cross, (x, y))
                x += cross.get_width() + gap
            else:
                x += 1
            hop = 1 if pop == 2 else 0
            if pop:
                out.fill(ink, (x - 1, y - 1 - hop, digits.get_width() + 2, (ROWS - 1) * dot + 2))
            out.blit(digits, (x, y - hop))
        out.set_colorkey(key)
        return out

    def draw_hud(self, screen):
        """The hit counter (owner, 2026-11-10: "real devices use sprites
        like [the Pendulum Color's "Super Hit"], we do want to preserve that
        feel"): an LCD window at the top left, level with EXIT, the module's
        own words and the count in the devices' dot-matrix hand
        (ui.lcd_font), as the Pendulum writes "Super Hit x3". It slides in
        as the attack begins; the count's digits reverse and hop as it goes
        up; the top name (Mega Hit!) on the window reversed. With Flashy
        Effects off it simply stands there."""
        if not self.HUD_LABEL or self.phase not in self.HUD_PHASES or not self.hud_values:
            return
        label, count, top = self._hud_text()
        flair = flashy()
        tick = self.fx.tick
        since = tick - self._hud_pop if (flair and self._hud_pop and count is not None) else 99
        pop = 2 if 0 <= since < 2 else (1 if 2 <= since < 5 else 0)
        s = max(1, int(runtime_globals.UI_SCALE))
        cache = self.__dict__.setdefault("_hud_cache", {})
        key = (label, count, top, pop, s)
        picture = cache.get(key)
        if picture is None:
            picture = self._hud_plate(label, count, top, pop)
            if s > 1:
                picture = pygame.transform.scale(picture, (picture.get_width() * s, picture.get_height() * s))
            picture.set_colorkey((255, 0, 255), pygame.RLEACCEL)
            if len(cache) > 24:
                cache.clear()
            cache[key] = picture
        from scenes.base_scene import BaseScene
        x = BaseScene.EDGE_MARGIN * s
        if flair:
            # In from the left edge over a sixth of a second
            shown = self.__dict__.setdefault("_hud_shown", tick)
            k = min(1.0, (tick - shown + 1) / 5)
            x -= int((1 - k) ** 2 * (picture.get_width() + x))
        screen.blit(picture, (x, 0))

    def draw_fx(self, screen):
        """The attack effects over the frame, then the camera shake (a
        minigame with its own draw calls this last)."""
        self.fx.draw(screen)
        self.fx.apply_shake(screen)

    # ------------------------------------------------------------ the pets' places
    def pet_slot(self, i, count=None):
        """Pet *i*'s place at rest: the top-left corner of its
        OPTION_ICON_SIZE square. The one layout every minigame's shots
        start from (each kept its own copy of it before)."""
        n = max(1, count or len(self.pets) or 1)
        s = runtime_globals.UI_SCALE
        size = runtime_globals.OPTION_ICON_SIZE
        top = int(self.PETS_TOP * s)
        available = runtime_globals.SCREEN_HEIGHT - top
        spacing = min(available // n, size + int(20 * s))
        y = top + (available - spacing * n) // 2 + i * spacing
        x = runtime_globals.SCREEN_WIDTH - size - int(self.PETS_RIGHT * s)
        if n >= 3 and i % 2:
            x += int(self.PETS_STAGGER * s)
        return x, y

    def lane_y(self, i):
        """The middle of pet *i*'s lane, where its shots fly."""
        return self.pet_slot(i)[1] + runtime_globals.OPTION_ICON_SIZE // 2

    def shot_power(self, sprite=None):
        """1, 2 or 3: how hard a shot lands (its flash, sparks and shake),
        from the picture's size: a pair or a doubled shot is 2, a triple
        or a critical 3."""
        if sprite is None:
            return 1
        meta = self.__dict__.get("_shot_meta", {}).get(id(sprite))
        if meta is not None:
            return meta[0]
        w, h = sprite.get_width(), sprite.get_height()
        size = runtime_globals.OPTION_ICON_SIZE
        return 1 + (w >= 1.5 * h or h >= size) + (w >= 2.3 * h or (h >= size and w >= 1.5 * h))

    # ------------------------------------------------------------ shots
    def _shots_now(self):
        """The shots flying now, as (sprite, x, y)."""
        if self.attack_waves:
            if self.current_wave_index < len(self.attack_waves):
                return list(self.attack_waves[self.current_wave_index])
            return []
        return [(sprite, x, y) for sprite, (x, y) in self.attack_positions]

    def _fire(self):
        """The shots leave: each firing pet lunges and recoils, a flash and
        sparks at its front, the strong ones shake the screen."""
        self._fired_tick = self.fx.tick
        self._fired_power = max([self.shot_power(sprite) for sprite, _x, _y in self._shots_now()] or [1])
        size = runtime_globals.OPTION_ICON_SIZE
        lanes = [self.lane_y(i) for i in range(len(self.pets))]
        fired = {}
        for sprite, _x, y in self._shots_now():
            centre = y + sprite.get_height() // 2
            if not lanes:
                break
            i = min(range(len(lanes)), key=lambda k: abs(lanes[k] - centre))
            fired[i] = max(fired.get(i, 1), self.shot_power(sprite))
        for i, power in fired.items():
            x, _y = self.pet_slot(i)
            self.fx.launch(x + int(2 * runtime_globals.UI_SCALE), lanes[i] + size // 8, power)

    def draw_shot(self, surface, sprite, x, y):
        """A shot in flight (no streaks behind it: owner, 2026-11-07, too many
        with a battle's pets). A critical has a few small sparks twinkling
        round it (owner, 2026-11-10: "a contourn and some small particles
        for all criticals ... shouldnt be too flashy"): they sit on it, they
        do not trail; none with Flashy Effects off."""
        blit_with_cache(surface, sprite, (int(x), int(y)))
        meta = self.__dict__.get("_shot_meta", {}).get(id(sprite))
        if meta is None or not meta[1] or not flashy():
            return
        from ui.components.minigame_banners import sparkle_picture
        s = max(1, int(runtime_globals.UI_SCALE))
        w, h = sprite.get_size()
        steps = self.CRIT_SPARK_STEPS
        for k, (fx_, fy) in enumerate(self.CRIT_SPARKS):
            age = (self.fx.tick + k * (steps // len(self.CRIT_SPARKS))) % steps
            if age >= steps - 4:
                continue                                # gone a moment
            star = sparkle_picture(2 if (age < 3 or age >= steps - 7) else 1,
                                   (255, 255, 255) if k % 2 else self.CRIT_RIM, s)
            surface.blit(star, (int(x + w * fx_) - star.get_width() // 2,
                                int(y + h * fy) - star.get_height() // 2))

    def move_waves(self):
        """Five waves fly off the left edge, one after another (Count Match
        Color and Z, Count Bar, Excite)."""
        if self.current_wave_index >= len(self.attack_waves):
            self.phase = "result"
            self.frame_counter = 0
            return
        speed = self._shot_speed()
        wave = []
        for sprite, x, y in self.attack_waves[self.current_wave_index]:
            x -= speed
            if x + sprite.get_width() > 0:
                wave.append((sprite, x, y))
        self.attack_waves[self.current_wave_index] = wave
        # A short breather (at 30 fps) before the next wave
        if not wave and self.frame_counter >= int(4 * (constants.FRAME_RATE / 30)):
            self.current_wave_index += 1
            self.frame_counter = 0

    def draw_waves(self, surface):
        """The pets, then the shots out of their way."""
        self.draw_pets(surface)
        for wave in self.attack_waves:
            for sprite, x, y in wave:
                if x < runtime_globals.SCREEN_WIDTH - (90 * runtime_globals.UI_SCALE):
                    self.draw_shot(surface, sprite, x, y)

    #: Where a volley's target stands (1x), and how far into it a shot lands
    TARGET_X = 50
    TARGET_W = 48

    def move_volley(self):
        """One volley off the left edge, then in from the right into the
        target (Dummy, Count Match Classic, Punch, M.O.G.E.R.A.): it lands
        with a hit (``on_hit``), then the impact screen."""
        speed = self._shot_speed()
        shots = [(sprite, (x - speed, y)) for sprite, (x, y) in self.attack_positions]
        if self.attack_phase == 1:
            if any(x <= 0 for _sprite, (x, _y) in shots):
                self.attack_phase = 2
                shots = [(sprite, (x + runtime_globals.SCREEN_WIDTH, y)) for sprite, (x, y) in shots]
            self.attack_positions = shots
        elif self.attack_phase == 2 and self.volley_fizzles:
            # A Bad charge: the shot slows and sinks, and falls short of the
            # target in a puff of smoke; no hit, no impact screen
            s = runtime_globals.UI_SCALE
            reach = (self.TARGET_X + self.TARGET_W + self.FIZZLE_SHORT) * s
            width = runtime_globals.SCREEN_WIDTH
            sunk = []
            for sprite, (x, y) in self.attack_positions:
                near = max(0.0, min(1.0, (width - x) / max(1.0, width - reach)))
                sunk.append((sprite, (x - speed * (1.0 - 0.55 * near), y + speed * 0.5 * near * near)))
            self.attack_positions = sunk
            if any(x <= reach for _sprite, (x, _y) in sunk):
                for sprite, (x, y) in sunk:
                    self.fx.smoke(int(x) + sprite.get_width() // 2, int(y) + sprite.get_height() // 2, 4)
                self.attack_positions = []
                self.phase = "result"
                self.frame_counter = 0
        elif self.attack_phase == 2:
            s = runtime_globals.UI_SCALE
            self.attack_positions = shots
            if any(x <= (self.TARGET_X + self.TARGET_W) * s for _sprite, (x, _y) in shots):
                runtime_globals.game_sound.play("attack_hit")
                self.on_hit()
                self.phase = "impact"
                self.flash_frame = 0

    def draw_volley(self, surface, target):
        """The pets throwing (ATK2, then ATK1), or the *target* the volley
        flies into; then the shots."""
        if self._wave_in_prep:
            self.draw_pets(surface)
            return
        if self.attack_phase == 1:
            early = self.frame_counter < int(10 * (constants.FRAME_RATE / 30))
            self.draw_pets(surface, PetFrame.ATK2 if early else PetFrame.ATK1)
        elif target is not None:
            self._volley_target = target
            if (self.phase == "impact" and self.flash_frame < int(2 * (constants.FRAME_RATE / 30))
                    and flashy()):
                target = self._lit(target)          # struck: it flashes
            blit_with_cache(surface, target, (int(self.TARGET_X * runtime_globals.UI_SCALE),
                                              runtime_globals.SCREEN_HEIGHT // 2 - target.get_height() // 2))
        for sprite, (x, y) in self.attack_positions:
            self.draw_shot(surface, sprite, x, y)

    def _lit(self, sprite):
        """*sprite* lit up by a hit: every colour pushed toward white, its
        detail kept (a solid target's silhouette would be a blank block)."""
        cache = self.__dict__.setdefault("_lit_cache", {})
        entry = cache.get(id(sprite))
        if entry is None or entry[0] is not sprite:
            # From a per-pixel-alpha copy: a colour-keyed sprite brightened as
            # it is would light its key colour too (a pink box)
            lit = sprite.convert_alpha() if sprite.get_colorkey() is not None else sprite.copy()
            lit.fill((140, 140, 140), special_flags=pygame.BLEND_RGB_ADD)
            entry = cache[id(sprite)] = (sprite, lit)
        return entry[1]

    def on_hit(self):
        """A volley lands: the white flash, the ring, the burst and the
        shake, the moment held (HIT_HOLD) before the impact screen."""
        if not self.attack_positions:
            return
        sprite, (x, y) = min(self.attack_positions, key=lambda shot: shot[1][0])
        power = max(self.shot_power(shot) for shot, _pos in self.attack_positions)
        # ... in the attack's own way (battle.attack_fx.look_of: a red shot
        # lands in flames, a grey one blows up)
        self.fx.hit(int(x) + int(4 * runtime_globals.UI_SCALE), int(y) + sprite.get_height() // 2, power,
                    look=look_of(sprite))

    def _shot_speed(self):
        now = pygame.time.get_ticks()
        if not hasattr(self, '_last_atk_tick'):
            self._last_atk_tick = now
        dt_ms = min(100, max(1, now - self._last_atk_tick))
        self._last_atk_tick = now
        return combat_constants.ATTACK_SPEED * 30 * dt_ms / 1000

    def _init_pet_sprite_cache(self):
        """
        Pre-scales all pet sprites for each frame_enum and caches them.
        Also pre-scales the SPECIAL frame at 2× width for the critical-attack
        entrance animation.
        """
        self._pet_sprite_cache = {}
        self._special_sprite_cache = {}  # pet → Surface at (sprite_size*2, sprite_size)
        # Pixel-perfect display size: largest ladder step (16/32/48*k) that
        # fits the OPTION_ICON_SIZE slot; the offset centers the sprite when
        # the slot itself isn't a ladder size.
        # Five or six Digimon (the field limit) are drawn at 32 px, each in
        # the middle of the same slot: the lanes and the shots do not move,
        # and the Digimon no longer overlap (runtime_globals.field_pet_size).
        self._pet_sprite_size = min(snap_pet_sprite_size(runtime_globals.OPTION_ICON_SIZE),
                                    runtime_globals.field_pet_size(len(self.pets)))
        self._pet_slot_offset = (runtime_globals.OPTION_ICON_SIZE - self._pet_sprite_size) // 2
        sprite_size = self._pet_sprite_size
        for pet in self.pets:
            self._pet_sprite_cache[pet] = {}
            frames = runtime_globals.pet_sprites.get(pet, [])
            for frame_enum in PetFrame:
                if frame_enum.value >= len(frames) or frames[frame_enum.value] is None:
                    self._pet_sprite_cache[pet][frame_enum] = None
                    continue
                sprite = frames[frame_enum.value]
                scaled_sprite = resize_pet_frame(sprite, sprite_size)
                self._pet_sprite_cache[pet][frame_enum] = scaled_sprite

            # Pre-scale SPECIAL frame at double width for the slide-in animation
            special_idx = PetFrame.SPECIAL.value
            special_raw = frames[special_idx] if special_idx < len(frames) else None
            if special_raw is not None:
                self._special_sprite_cache[pet] = pygame.transform.scale(
                    special_raw, (sprite_size * 2, sprite_size)
                )
            else:
                self._special_sprite_cache[pet] = None

    def draw_pets(self, surface, frame_enum=None):
        """Draw the pet roster.

        ``frame_enum`` controls the sprite frame in non-prep contexts. If
        omitted (``None``):
          * during the attack_move post-prep window (sprite is flying), pets
            hold ``TRAIN2`` at the rest position;
          * elsewhere they show ``IDLE1``.
        Subclasses that want a specific pose during charge or after the shot
        (e.g. single-shot modes alternating ``ATK1``/``ATK2``) pass it
        explicitly.
        """
        current_pets = tuple(self.pets)
        if (not hasattr(self, '_pet_sprite_cache')
                or not hasattr(self, '_cached_pets_tuple')
                or self._cached_pets_tuple != current_pets):
            self._init_pet_sprite_cache()
            self._cached_pets_tuple = current_pets

        in_attack_prep = (self.phase == "attack_move" and self._wave_in_prep)
        is_crit_wave = in_attack_prep and self._is_current_wave_crit()

        if frame_enum is None:
            frame_enum = (PetFrame.TRAIN2 if self.phase == "attack_move"
                          else PetFrame.IDLE1)
        self.pet_state = frame_enum

        ui_scale = runtime_globals.UI_SCALE
        slot_off = self._pet_slot_offset
        sprite_size = self._pet_sprite_size
        tick = self.fx.tick
        # Waiting, they breathe (IDLE1 and IDLE2, out of step with each other)
        breathing = frame_enum == PetFrame.IDLE1 and not in_attack_prep
        # Their shot just left: a lunge, then the recoil (Flashy Effects)
        flair = flashy()
        recoiling = (flair and self.phase == "attack_move" and not in_attack_prep
                     and self._fired_tick is not None)
        recoil_scale = self.RECOIL_POWER.get(getattr(self, "_fired_power", 2), 1.0)
        gather = in_attack_prep and tick != self._gather_tick and self._strong_shots()
        if gather:
            self._gather_tick = tick
        if is_crit_wave and flair:
            self._draw_cutins(surface)

        # Where the pets take turns (Tag Training), only those in
        # ``acting_pets`` wind up and throw; the others stand and breathe
        acting_pets = self.__dict__.get("acting_pets")
        for i, pet in enumerate(self.pets):
            x_rest, y_base = self.pet_slot(i)
            cache = self._pet_sprite_cache[pet]
            if acting_pets is not None and pet not in acting_pets:
                frame = PetFrame.IDLE2 if ((tick + 5 * i) // 15) % 2 else PetFrame.IDLE1
                pet_sprite = cache.get(frame) or cache.get(PetFrame.IDLE1)
                x, y = x_rest, y_base
            elif in_attack_prep:
                pet_frame, fwd, jmp, slide_x = self._compute_pet_attack_anim(
                    pet, is_crit_wave, i * self.STAGGER)
                if slide_x is not None:
                    special_sprite = self._special_sprite_cache.get(pet)
                    if special_sprite is not None:
                        if flair:
                            self._draw_special(surface, i, pet, special_sprite, slide_x, y_base + slot_off)
                        else:
                            blit_with_cache(surface, special_sprite, (slide_x, y_base + slot_off))
                        continue
                pet_sprite = cache.get(pet_frame) or cache.get(PetFrame.IDLE1)
                x = x_rest + int(fwd * ui_scale)
                y = y_base - int(jmp * ui_scale)
                if gather and pet_frame == PetFrame.TRAIN2:
                    # A strong shot's wind-up: energy drawn into its front
                    self.fx.gather(x + slot_off + int(4 * ui_scale), y + slot_off + sprite_size // 2)
            else:
                frame = frame_enum
                if breathing and ((tick + 5 * i) // 15) % 2:
                    frame = PetFrame.IDLE2
                pet_sprite = cache.get(frame) or cache.get(frame_enum) or cache.get(PetFrame.IDLE1)
                x = x_rest
                if recoiling:
                    # The lunge and recoil, each pet a beat after the last
                    r = int(tick - self._fired_tick - i * self.STAGGER)
                    if 0 <= r < len(self.RECOIL):
                        x += int(self.RECOIL[r] * recoil_scale * ui_scale)
                y = y_base

            if pet_sprite is None:      # no art for this pet yet: skip it, never stop the minigame
                continue
            # Its shadow stays on the ground: a jump lifts the Digimon only
            self.fx.shadow(surface, x + slot_off + sprite_size // 2,
                           y_base + slot_off + sprite_size + int(ui_scale), int(sprite_size * 0.6))
            blit_with_cache(surface, pet_sprite, (x + slot_off, y + slot_off))

    # ------------------------------------------------------------ special attacks
    def _special_f(self, i):
        """Pet *i*'s place in the prep's timeline (30 fps steps)."""
        fps_scale = constants.FRAME_RATE / 30.0
        return max(0.0, self.frame_counter / fps_scale - i * self.STAGGER)

    def _draw_cutins(self, surface):
        """Behind each pet whose SPECIAL frame slides in: a band across the
        screen, its lane, opening and closing round the slide, gold-rimmed,
        speed streaks running through it toward the target. Fills only."""
        s = runtime_globals.UI_SCALE
        width = runtime_globals.SCREEN_WIDTH
        size = self._pet_sprite_size
        a0, a1 = self.CUTIN_OPEN
        c0, c1 = self.CUTIN_CLOSE
        tick = self.fx.tick
        rim = max(1, int(s))
        for i, pet in enumerate(self.pets):
            if self._special_sprite_cache.get(pet) is None:
                continue
            f = self._special_f(i)
            if f < a0 or f >= c1:
                continue
            k = min(1.0, (f - a0) / (a1 - a0)) if f < c0 else 1.0 - (f - c0) / (c1 - c0)
            k = 1 - (1 - k) ** 2
            cy = self.pet_slot(i)[1] + self._pet_slot_offset + size // 2
            full = size // 2 + int(6 * s)
            half = int(full * k)
            if half < rim:
                continue
            surface.fill(self.CUTIN_DEEP, (0, cy - half, width, 2 * half))
            if half > 4 * rim:
                surface.fill(self.CUTIN_GLOW, (0, cy - half + rim, width, 2 * rim))
                surface.fill(self.CUTIN_GLOW, (0, cy + half - 3 * rim, width, 2 * rim))
            surface.fill(self.CUTIN_RIM, (0, cy - half, width, rim))
            surface.fill(self.CUTIN_RIM, (0, cy + half - rim, width, rim))
            for n in range(9):
                y = cy + int((((n * 0.618 + i * 0.29) % 1.0) * 2 - 1) * (full - 3 * s))
                if not cy - half + 2 * rim <= y < cy + half - 2 * rim:
                    continue
                span = width + int(40 * s)
                x = width - int(((tick * 14 + n * 61 + i * 23) * s) % span)
                length = int((10 + (n * 7) % 14) * s)
                surface.fill(self.CUTIN_STREAKS[n % 3], (x, y, length, rim))

    def _special_aura(self, pet, sprite):
        """*sprite*'s silhouette in the glow's colour, keyed (made once)."""
        cache = self.__dict__.setdefault("_aura_cache", {})
        entry = cache.get(pet)
        if entry is None or entry[0] is not sprite:
            mask = pygame.mask.from_surface(sprite, 127)
            key = (255, 0, 255)
            aura = mask.to_surface(setcolor=self.AURA, unsetcolor=key).convert()
            aura.set_colorkey(key, pygame.RLEACCEL)
            entry = cache[pet] = (sprite, aura)
        return entry[1]

    def _draw_special(self, surface, i, pet, sprite, x, y):
        """Pet *i*'s SPECIAL frame sliding in on its cut-in: a gold glow
        round it; it lands with a jolt and sparks at its feet; holding, it
        draws energy into its front."""
        s = runtime_globals.UI_SCALE
        f = self._special_f(i)
        from battle.combat_constants import SLIDE_END_F, SLIDE_HOLD_END_F
        landed = self.__dict__.setdefault("_special_landed", set())
        moment = (self.current_wave_index, i)
        if f >= SLIDE_END_F and moment not in landed:
            landed.add(moment)
            self.fx.shake(2, 6)
            self.fx.sparkle(x + int(10 * s), y + sprite.get_height(), 8, self.AURA)
        drawn_in = self.__dict__.setdefault("_special_gather", {})
        if SLIDE_END_F <= f < SLIDE_HOLD_END_F and drawn_in.get(i) != self.fx.tick:
            drawn_in[i] = self.fx.tick
            self.fx.gather(x + int(6 * s), y + sprite.get_height() // 2, 24)
        aura = self._special_aura(pet, sprite)
        d = max(1, int(s))
        for ox, oy in ((-d, 0), (d, 0), (0, -d), (0, d)):
            surface.blit(aura, (x + ox, y + oy))
        blit_with_cache(surface, sprite, (x, y))

    def _strong_shots(self):
        """Whether the shots about to leave include a strong one."""
        return any(self.shot_power(sprite) >= 2 for sprite, _x, _y in self._shots_now())

    def ready_seconds(self):
        """READY's length: its sound's, read from the sound itself (its beats
        are the sound's). A minigame started from the menu is drawn once
        before its first update has measured the sound, and READY started
        then on the frames' default (2 s) ran twice as fast as the beeps
        (owner, 2026-11-08: "not longer in sync")."""
        duration = runtime_globals.game_sound.get_duration(self.READY_TUNE)
        if duration > 0:
            return duration
        return self.alert_duration_frames / game_globals.configuration.frame_rate

    def draw_alert(self, screen):
        # Use AnimatedSprite component with predefined ready animation
        if not self._alert_anim_started:
            # Start the ready animation (again when its sound starts:
            # update_alert_phase)
            if self.READY_TUNE == TRAINING_READY_SOUND:
                self.animated_sprite.play_ready(self.ready_seconds())
            else:
                # its beats are its own sound's
                self.animated_sprite.play_ready(self.ready_seconds(), sound=self.READY_TUNE)
            self._alert_anim_started = True
        if not self._ready_sound_started:
            self.hold_ready()

        # Only draw if still playing (don't draw after update_alert_phase stopped it)
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(screen)

    def hold_ready(self):
        """READY held just before its first moment while its sound has not
        started: its clock starts with the sound. A minigame drawing its own
        READY on its own clock restarts that clock here too."""
        sprite = self.animated_sprite
        if sprite.is_animation_playing():
            sprite.start_time = pygame.time.get_ticks() + 1

    def draw_attack_ready(self, surface):
        # 20-frame idle pause; per-wave prep drives the actual pre-shot animation.
        self.draw_pets(surface, PetFrame.IDLE1)

    def draw_charge(self, surface):
        pass

    def draw_attack_move(self, surface):
        pass

    def draw_impact(self, screen):
        # The hit held a moment (its flash, burst and shake over the frozen
        # volley), then the impact screen
        if self.flash_frame < self._hit_hold_frames():
            self.draw_attack_move(screen)
            return
        if not self._impact_anim_started:
            duration = combat_constants.IMPACT_DURATION_FRAMES / constants.FRAME_RATE
            # The impact screen's weight: how hard the volley hit, the debris
            # in the target's colours
            sprite = self.animated_sprite
            sprite.impact_power = getattr(self, "_fired_power", 2) or 2
            sprite.impact_colors = self.impact_colors()
            sprite.play_impact(duration)
            self._impact_anim_started = True
        
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(screen)

    def draw_result(self, surface):
        pass

    def impact_colors(self):
        """The impact screen's debris colours: white and the volley's
        target's three commonest (worked out once), or None for the blast's."""
        target = getattr(self, "_volley_target", None)
        if target is None:
            return None
        cache = self.__dict__.setdefault("_impact_colors", {})
        if id(target) not in cache:
            cache[id(target)] = palette_of(target)
        return cache[id(target)]

    def currency_panel(self, module_name, currency_name, amount, factor=None):
        """A device's own picture of what it paid, or None for the text:
        the iC's "50P GET!" (training.ic_minigame.get_panel), each of its
        art's pixels *factor* pixels (the screen's two dots a dot by
        default; the reward card draws it at 1x)."""
        from battle.ic_attacks import is_ic_module
        module = (getattr(runtime_globals, "game_modules", None) or {}).get(module_name)
        if not is_ic_module(module):
            return None
        from training.ic_minigame import ART_DOT, DOT, get_panel
        if factor is None:
            factor = DOT // ART_DOT * runtime_globals.UI_SCALE
        cache = self.__dict__.setdefault("_panel_cache", {})
        key = (module_name, int(amount), factor)
        if key not in cache:
            if len(cache) > 128:
                cache.clear()
            cache[key] = get_panel(amount, factor)
        return cache[key]

    def draw_currency(self, surface):
        """What the training earned: the reward card (training.reward_screen),
        the party cheering on it, each currency counting up to its gain."""
        current_pets = tuple(self.pets)
        if getattr(self, "_cached_pets_tuple", None) != current_pets:
            self._init_pet_sprite_cache()
            self._cached_pets_tuple = current_pets
        if getattr(self, "_reward_screen", None) is None:
            from training.reward_screen import RewardScreen
            self._reward_screen = RewardScreen(self)
        self._reward_screen.draw(surface)

    def handle_event(self, event):
        event_type, event_data = event

        if self.phase == "alert":
            return

        if self.phase == "charge" and event_type == "A":
            runtime_globals.game_sound.play("menu")
            self.strength = min(getattr(self, "strength", 0) + 1, getattr(self, "bar_level", 14))
