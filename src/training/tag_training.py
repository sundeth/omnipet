#=====================================================================
# TagTraining (the Ver.20th's tag battle charge: two meters and the wall)
#=====================================================================

import pygame

from core import runtime_globals
from training.dm20_wall import WallAttack
from training.training import Training
from ui.ui_manager import UIManager
from battle import combat_constants
from ui.minigames.dummy_charge import DummyCharge
from ui.minigames.tag_meter import TagMeter


class TagTraining(WallAttack, Training):
    """
    Tag Training: the charge of the Ver.20th's tag battles (two Digimon in
    the device), as a training (owner, 2026-11-10: "we will still not
    implement tag battle protocol, for now just the minigame").

    On the device: the alert, then a meter of four sections runs up and down
    until A freezes it, then the strength bar of the single battles (seven
    arrows of two presses). The two pick the attack pattern from the tag
    battles' own table (battle_utils.get_dm20_tag_pattern: the meter's row,
    the presses' column), which has what single battles never do: the
    critical, one sprite for every Digimon. The Digimon then take turns
    through the pattern.

    Ours: READY (the Ver.20th's set), the meter (ui.minigames.tag_meter; it
    stops itself after METER_MS), the Dummy's bar beside it, then the
    Dummy's attack (training.dm20_wall): the first attack thrown by every
    Digimon together (owner, 2026-11-24), then all five into the wall, the
    Digimon taking turns.

    The grade (ours: the device grades a battle, not a training) is the
    Dummy's for the presses (10 or fewer a loss, 11-12 GOOD, 13 GREAT, 14
    EXCELLENT) raised one step by each critical in the pattern, so the first
    meter can win what the bar alone would not: 9 presses on three arrows
    (two criticals) is a GREAT, 12 on three an EXCELLENT.
    """

    BANNERS = "dm20_oem"
    BACKDROP_PHASES = ("charge", "wait_attack", "attack_move", "impact", "result")
    #: The first meter stops itself after this long (the device waits; owner,
    #: 2026-11-11: "a few seconds for the first bar and the same amount of
    #: time the dummy uses for the dummy part", which is BAR_HOLD_TIME_MS)
    METER_MS = 3000

    def make_backdrop(self):
        """Its own background (training only): the DM20's Ver.2 background,
        its desert, in pixels, as Head to Head's (the two games of two
        Digimon; training.dm20_dmgz_backdrops)."""
        stage = self.__dict__.get("_stage")
        if stage is None:
            from training.dm20_dmgz_backdrops import Desert
            stage = self._stage = Desert().prepare()
        return stage

    def __init__(self, ui_manager: UIManager) -> None:
        super().__init__(ui_manager)
        self.make_backdrop()
        self.meter = TagMeter()
        # The strength bar: the Dummy's (``minigame``, as DummyTraining names it)
        self.minigame = DummyCharge(ui_manager)
        self.strength = 0
        self.bar_level = self.minigame.bar_level
        self.bar_timer = 0
        #: "meter" until the first meter has stopped, then "bar"
        self.step = "meter"
        self._meter_running = False
        self.pattern = []

    # ------------------------------------------------------------ the play
    def update_charge_phase(self):
        now = pygame.time.get_ticks()
        if self.step == "meter":
            if not self._meter_running:
                self._meter_running = True
                self.meter.restart()
                self.bar_timer = now
            self.meter.update()
            if not self.meter.frozen and now - self.bar_timer > self.METER_MS:
                self.meter.freeze()
            if self.meter.frozen:
                self._start_bar()
            return
        self.minigame.update()
        self.strength = self.minigame.strength
        if now - self.bar_timer > combat_constants.BAR_HOLD_TIME_MS:
            self.phase = "wait_attack"
            self.frame_counter = 0
            self.prepare_attacks()

    def _start_bar(self):
        self.step = "bar"
        self.bar_timer = pygame.time.get_ticks()

    def handle_event(self, event):
        """The play's presses: the first stops the meter, the rest fill the
        bar (A and B: Training.handle_input)."""
        if self.phase != "charge":
            return
        if self.step == "meter":
            if self.meter.handle_event(event):
                self._start_bar()
            return
        self.minigame.handle_event(event)

    # ------------------------------------------------------------ the result
    def tag_level(self):
        """Where the first meter stopped: 1-4 arrows."""
        return self.meter.level

    def tag_pattern(self):
        from battle.sim.battle_utils import get_dm20_tag_pattern
        return get_dm20_tag_pattern(self.tag_level(), self.minigame.strength)

    def prepare_attacks(self):
        """The tag table's five attacks for the two meters, thrown in turns,
        and the wall they leave for the grade."""
        self.strength = self.minigame.strength
        self.pattern = self.tag_pattern()
        self.prepare_wall_attack(self.pattern, self.get_attack_count(), turns=True)

    def get_attack_count(self):
        """The 0-3 grade: the Dummy's for the presses, a step up for each
        critical in the pattern (see the class docstring)."""
        from battle.sim.battle_utils import DM20_CRITICAL
        strength = self.strength = self.minigame.strength
        base = 0 if strength <= 10 else (1 if strength < 13 else (2 if strength < 14 else 3))
        pattern = self.pattern or self.tag_pattern()
        return min(3, base + sum(1 for value in pattern if value >= DM20_CRITICAL))

    def check_victory(self):
        return self.get_attack_count() > 0

    def check_and_award_trophies(self):
        """A trophy for the top grade."""
        if self.get_attack_count() >= 3:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Tag training perfect score achieved! Trophy awarded.")

    # ------------------------------------------------------------ drawing
    def draw_charge(self, surface):
        self.meter.draw(surface)
        if self.step == "bar":
            self.minigame.draw(surface)
        self.draw_pets(surface)

    def draw_result(self, surface):
        if self.wall_outcome_showing():
            self.draw_wall_outcome(surface)
            return
        if not getattr(self, "_banner_started", False):
            self._banner_started = True
            self.play_grade_banner(self.get_attack_count())
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)
        if self.get_attack_count() >= 3:
            self.draw_trophy_notification(surface)
