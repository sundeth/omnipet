# core/combat/battle_encounter_versus.py

import pygame
from battle.battle_encounter import BattleEncounter, GameBattle
from battle.sim.battle_simulator import BattleSimulator, BattleProtocol
from battle.sim.dcom_battle_simulator import pet_to_digimon
from battle.sim import protocol_constants
from utils.scene_utils import change_scene
from core import game_globals, runtime_globals
import ui.ui_constants as ui_constants
from ui.components import versus_intro
from ui.components.versus_intro import VersusIntro

class BattleEncounterVersus(BattleEncounter):
    def __init__(self, pet1, pet2, protocol: BattleProtocol, battle_format: str = None):
        """
        Initializes the Versus encounter for PvP battles.
        """
        self.pet1 = pet1
        self.pet2 = pet2
        self.pet2.x = 2 * (runtime_globals.SCREEN_WIDTH / 240)
        self.protocol = protocol
        
        # Set pvp_mode flag before calling parent init
        self.pvp_mode = True
        
        # The encounter's module only presents the battle here: each pet keeps
        # its own rules (finish_versus) and the chosen format fights it. It was
        # "DMC", so without the DMC module every versus battle raised KeyError
        # (BAT-F6); the first pet's module is always installed, as DCom uses.
        module = getattr(pet1, "module", None) or "DMC"

        super().__init__(module, 0, 0, pvp_mode=True)
        # The device line this battle is fought on. The base class sets it to
        # None, so it has to be filled in after super().__init__ -- without it
        # a versus battle had no format at all, and the presentation fell back
        # to whichever module the encounter happened to be built with.
        self.battle_format = battle_format or self.BATTLE_FORMATS.get(protocol)
        self.enemy_entry_counter = 0

        # Override the BattlePlayer with the two pets for versus mode
        self.battle_player = GameBattle([pet1], [pet2], 0, 0, self.module)
        # The HP a versus battle is fought with belongs to the wire, exactly
        # as it does over a cable, and so does the round count. This was a
        # chain of literals keyed on the protocol, and PENOG had simply never
        # been added to it -- so the simulation fought at its fixed 3 HP
        # while the pets on screen kept their own, which is the DMX's
        # variable-HP behaviour. Read from the format now, where the values
        # already lived and where nothing new can be forgotten.
        #
        # FIXED_HP of None means the wire has no fixed HP (DMX, PENZ) and the
        # pets keep theirs.
        limits = protocol_constants.get_constants(self.battle_format)
        fixed_hp = getattr(limits, 'FIXED_HP', None) if limits else None
        # A format whose rounds repeat past its pattern (DMM) declares how
        # far they can run; every other format fights its TURNS once.
        self.turn_limit = (getattr(limits, 'MAX_ROUNDS', getattr(limits, 'TURNS', 5))
                           if limits else 5)

        if fixed_hp is not None:
            self.battle_player.team1_hp[0] = fixed_hp
            self.battle_player.team2_hp[0] = fixed_hp
            self.battle_player.team1_max_hp[0] = fixed_hp
            self.battle_player.team2_max_hp[0] = fixed_hp
            self.battle_player.team1_total_hp = fixed_hp
            self.battle_player.team2_total_hp = fixed_hp
        else:
            team1hp = pet1.get_hp()
            team2hp = pet2.get_hp()
            self.battle_player.team1_hp[0] = team1hp
            self.battle_player.team2_hp[0] = team2hp
            self.battle_player.team1_max_hp[0] = team1hp
            self.battle_player.team2_max_hp[0] = team2hp
            self.battle_player.team1_total_hp = team1hp
            self.battle_player.team2_total_hp = team2hp

        # The VS screen for the alert phase, on the UI manager
        self.setup_alert_components()

        # Initialize the BattleSimulator with the given protocol
        self.simulator = BattleSimulator(protocol, battle_format=battle_format)

        # Configure the global HPBar for versus mode and initialize totals
        self.hp_bar.set_mode('versus')
        self.hp_bar.set_totals(self.battle_player.team2_total_hp, self.battle_player.team1_total_hp)
        self.hp_bar.set_values(self.battle_player.team2_total_hp, self.battle_player.team1_total_hp)
        
        # Initialize result timer
        self.result_timer = 0
        
        # Set initial state
        self.phase = "alert"

    def calculate_combat_for_pairs(self):
        self.simulate_combat()
        
        # Load battle turns from simulation into BattlePlayer for animations
        self._load_protocol_turns_into_battle_player()

        self.process_battle_results()
    
    def _load_protocol_turns_into_battle_player(self):
        """
        Load battle turns from global_battle_log into BattlePlayer so animations can play.
        Sets up the battle system to use short cooldowns for rapid attack sequences.
        """
        if not self.global_battle_log or not self.global_battle_log.battle_log:
            runtime_globals.game_console.log("[BattleEncounterVersus] No battle log to load")
            return
        
        # Set short cooldowns for protocol battles to trigger rapid attacks
        for i in range(len(self.battle_player.team1)):
            self.battle_player.cooldowns[i] = 10  # Very short cooldown for fast attacks
            self.battle_player.phase[i] = "pet_charge"  # Start with charge phase
            self.battle_player.turns[i] = 1
        
        runtime_globals.game_console.log(f"[BattleEncounterVersus] Loaded protocol turns for {len(self.global_battle_log.battle_log)} turns")

    def setup_alert_components(self):
        """The VS screen for the alert phase (ui.components.versus_intro,
        the owner's pick of 2026-11-25): pet2 on a GREEN plate in the top
        left corner facing right, pet1 on a BLUE one in the bottom right,
        each with its name; across the middle the chosen line's device,
        "<line> DigiROM", VS and "1 v 1". On the UI manager, which draws
        it; update_alert gives it the time."""
        self.alert_intro = VersusIntro(
            (getattr(self.pet2, 'name', ''), [self.pet2], True, versus_intro.GREEN),
            (getattr(self.pet1, 'name', ''), [self.pet1], False, versus_intro.BLUE),
            versus_intro.band_for(None, self.battle_format or getattr(self.pet1, 'module', None)))
        self.ui_manager.add_component(self.alert_intro)

    #: The device line each versus protocol builds its packets for. The
    #: packets are the real ones, so the payload has to be built the same way
    #: a DCom battle builds it.
    BATTLE_FORMATS = {
        BattleProtocol.DMOG_BS: 'DMOG',
        BattleProtocol.PENOG_BS: 'PENOG',
        BattleProtocol.DMM_BS: 'DMM',
        BattleProtocol.XWM_BS: 'XWM',
        BattleProtocol.IC_BS: 'IC',
        BattleProtocol.DM20_BS: 'DM20',
        BattleProtocol.PEN20_BS: 'PEN20',
        BattleProtocol.DMX_BS: 'DMX',
        BattleProtocol.DMC_BS: 'DMC',
        BattleProtocol.TWIN_BS: 'TWIN',
    }

    #: Versus has no charge minigame; both sides get the same charge so the
    #: fight is decided by the pets rather than by a bar nobody played.
    #:
    #: A format may name its own, because a flat number does not mean the
    #: same thing on every scale: 3 is a full meter where the wire carries
    #: the banded 0-3 quality, and a tenth of one where it carries the raw
    #: shake count. `VERSUS_CHARGE` is that per-format value and is meant to
    #: be a fixed, deliberate choice rather than a maximum -- PENOG sets 10
    #: of its 40. Anything not naming one keeps the flat 3 it has always had.
    FIXED_CHARGE = 3

    @property
    def fixed_charge(self):
        constants = protocol_constants.get_constants(
            self.battle_format or 'DM20')
        return getattr(constants, 'VERSUS_CHARGE', self.FIXED_CHARGE)

    def simulate_combat(self):
        """Run the protocol simulation over both pets' packets."""
        # The chosen line, not the shared wire enum: PENC and DMXW share
        # DMC's, PENZ shares DMX's (BAT-F5)
        battle_format = self.battle_format or 'DM20'

        if protocol_constants.turn_based(battle_format):
            # The Digimon Twin's: played whole on its own rules (no charge,
            # one random shot a turn for both; battle/twin_live.py), and
            # replayed as any versus battle.
            from battle import twin_live
            self.global_battle_log = twin_live.versus_result(
                self.battle_player.team1[0], self.battle_player.team2[0])
            self.turn_limit = max(self.turn_limit, len(self.global_battle_log.battle_log))
            self.victory_status = "Victory" if self.global_battle_log.winner == "device1" else "Defeat"
            return

        # Built by the same conversion a DCom battle uses, so a versus packet
        # says the same thing about a pet as a packet sent to a real device.
        # Building it here by hand had drifted: the attack sprite ids went out
        # 1-based (the protocols are 0-based, and Omnipet reserves 0 for "no
        # sprite"), a pet with no second attack sent sprite 1 rather than
        # none, `index` carried the pet's position in the team instead of its
        # real index, and power was never clamped to the 8 bits the field has.
        charge = self.fixed_charge
        attacker = pet_to_digimon(self.battle_player.team1[0], battle_format,
                                  charge)
        defender = pet_to_digimon(self.battle_player.team2[0], battle_format,
                                  charge)
        defender.order = 1

        # Run simulation
        self.global_battle_log = self.simulator.simulate(attacker, defender)
        # A level iC battle runs a round past MAX_ROUNDS (IC.TIE_ROUNDS);
        # the animation has to play every round the simulation fought.
        self.turn_limit = max(self.turn_limit, len(self.global_battle_log.battle_log or []))

        # Store the attacker's turns as the combat log for animation
        self.victory_status = "Victory" if self.global_battle_log.winner == "device1" else "Defeat"

    def update_alert(self):
        """
        Handles the alert phase, transitioning to the battle phase.
        """
        rate = game_globals.configuration.frame_rate
        intro = getattr(self, 'alert_intro', None)
        if intro is not None:
            intro.show_at(self.frame_counter / max(1, rate))
        if self.frame_counter > rate * 3:  # Wait for 3 seconds
            self.frame_counter = 0
            self.phase = "battle"
            self.calculate_combat_for_pairs()

    #: The result: the device's WIN (DRAW) banner, then the VS screen as the
    #: result for RESULT_SECONDS before the game returns to the main screen
    RESULT_BANNER_SECONDS = 1.5
    RESULT_SECONDS = 2.5

    def _winner_side(self):
        """The winner's plate on the VS screen: pet1 stands on the bottom
        one, pet2 on the top one; None for a draw."""
        winner = getattr(self.global_battle_log, 'winner', None)
        return {"device1": "bottom", "device2": "top"}.get(winner)

    def update_result(self):
        """
        Handles the result phase, displaying the winner and transitioning back to the main scene.
        """
        self.result_timer += 1
        if self.result_timer == 2:
            won = self._winner_side() is not None
            runtime_globals.game_sound.play((self.theme.sound("win") if won else None) or "happy")
        rate = max(1, game_globals.configuration.frame_rate)
        if self.result_timer > int((self.RESULT_BANNER_SECONDS + self.RESULT_SECONDS) * rate):
            # Process the result
            winner = self.pet1 if self.global_battle_log.winner == "device1" else self.pet2
            loser = self.pet2 if winner == self.pet1 else self.pet1

            winner.finish_versus(True, opponent=loser)
            loser.finish_versus(False, opponent=winner)

            # Connect Points and "connection" events, each pet against the
            # other's device.
            try:
                from utils.event_utils import after_connection
                for pet, won, other in ((winner, True, loser), (loser, False, winner)):
                    after_connection([(pet, won)], getattr(other, 'device_version',
                                                           getattr(other, 'version', None)),
                                     battle_format=self.battle_format)
            except Exception as exc:
                runtime_globals.game_console.log(f"[Events] connection trigger failed: {exc}")

            self._record_versus_unlocks(winner)
            # Return to the main scene
            change_scene("game")

    def _record_versus_unlocks(self, winner):
        """Connection (`versus`) unlocks for this battle (utils_unlocks).

        Each side is the device its pet was hatched on (device_version, the
        hardware, not the gameplay version). Two pets of one module count the
        battle once for it, whichever pet meets the record ("battle XA with
        XB" pairs either way round). Pets of two modules are two devices
        meeting: each module counts the battle against the other pet, but only
        for records that name the `protocol` fought on (PENGZ's backgrounds,
        battling a Pendulum Color); older records stay same-module only."""
        from utils.utils_unlocks import record_connection_battle

        def side(pet):
            version = getattr(pet, 'version', 0)
            return {"device_version": getattr(pet, 'device_version', version), "version": version,
                    "name": getattr(pet, 'name', None)}

        pet1_module = getattr(self.pet1, 'module', None)
        pet2_module = getattr(self.pet2, 'module', None)
        one, two = side(self.pet1), side(self.pet2)
        won1 = winner is self.pet1
        try:
            if pet1_module and pet1_module == pet2_module:
                record_connection_battle(pet1_module, [(one, two, won1), (two, one, not won1)],
                                         self.battle_format)
                return
            for module_name, own, other, won in ((pet1_module, one, two, won1),
                                                 (pet2_module, two, one, not won1)):
                if module_name:
                    record_connection_battle(module_name, [(own, other, won)], self.battle_format,
                                             protocol_records_only=True)
        except Exception as exc:
            runtime_globals.game_console.log(f"[Versus] connection unlocks failed: {exc}")

    def draw_result(self, surface: pygame.Surface):
        """The result (UI rework, 2026-11-29; it was the static
        Combat_VersusResult band with the winner in the middle): the battle
        device's WIN banner (DRAW for a tie, ui.battle_banners), then the VS
        screen again as the result (VersusIntro.show_result: the winner's
        plate lit and its Digimon cheering, the loser's grey on its LOSE
        frame, "<name> WINS!" where VS was)."""
        if not self.result_animation_started:
            self.animated_sprite.stop()
            self._play_banner("WIN" if self._winner_side() else "DRAW", self.RESULT_BANNER_SECONDS)
            self.result_animation_started = True
        if self.animated_sprite.is_playing:
            self.animated_sprite.draw(surface)
            return
        intro = getattr(self, 'alert_intro', None)
        if intro is None:
            return
        if intro.result is None:
            intro.show_result(self._winner_side())
            self._result_shown_at = self.result_timer
        rate = max(1, game_globals.configuration.frame_rate)
        intro.show_at((self.result_timer - self._result_shown_at) / rate)
        surface.fill(intro.background)
        self.ui_manager.draw(surface)

    def draw_alert(self, surface):
        """
        Draws the alert phase overlay.
        """
        # The screen around the UI square in the intro's background; the UI
        # manager draws the VS screen (`setup_alert_components`).
        surface.fill(getattr(getattr(self, 'alert_intro', None), 'background', ui_constants.COMBAT_BLUE))
        self.ui_manager.draw(surface)