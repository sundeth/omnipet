"""
Scene Battle PvP
A scene for network battles against other Omnipet devices.
"""
import pygame
from ui.windows.window_background import WindowBackground
from core import game_globals, runtime_globals
from utils import ailments
from battle.battle_encounter import BattleEncounter
from battle.battle_encounter_dcom import BattleEncounterDCom
from utils.module_names import current_module_name
from utils.scene_utils import change_scene
from ui.components import versus_intro
from ui.components.versus_intro import VersusIntro
from ui import ui_constants

class SceneBattlePvP:
    """
    Scene for PvP network battles using simulation data.
    """

    def __init__(self) -> None:
        """
        Initializes the PvP battle scene.
        """
        self.background = WindowBackground()
        self.battle_encounter = None
        self.alert_timer = 0  # Initialize alert_timer early to prevent AttributeError
        
        runtime_globals.game_console.log("[SceneBattlePvP] Initializing PvP battle scene...")
        
        # Get PvP battle data from runtime globals
        if hasattr(runtime_globals, 'pvp_battle_data') and runtime_globals.pvp_battle_data:
            try:
                pvp_data = runtime_globals.pvp_battle_data
                self.is_host = pvp_data.get('is_host', False)
                self.my_pets = pvp_data.get('my_pets', [])
                self.my_team_data = pvp_data.get('my_team_data', [])
                self.enemy_team_data = pvp_data.get('enemy_team_data', [])
                self.simulation_data = pvp_data.get('simulation_data', {})
                self.module_name = current_module_name(pvp_data.get('module', 'DMC'))
                self.my_player_name = pvp_data.get('my_player_name', 'YOU')
                self.enemy_player_name = pvp_data.get('enemy_player_name', 'ENEMY')
                self.is_online_mode = pvp_data.get('is_online_mode', False)
                self.is_dcom_mode = pvp_data.get('is_dcom_mode', False)  # DCom battle flag
                # The device line the exchange was fought on. It decides the
                # battle's presentation (round count, how a damage value is
                # drawn), which belongs to the wire and not to the module.
                self.battle_format = pvp_data.get('battle_format')
                self.is_oem_mode = pvp_data.get('is_oem_mode', False)  # DCom OEM mode flag
                self.enemy_first = pvp_data.get('enemy_first', False)  # Enemy attacks first flag
                # An arena replay: a stored server result, the HP it was
                # fought with and the connect view to return to.
                self.arena_replay = pvp_data.get('arena_replay')
                # A WiFi battle plays its host's result the same way, but
                # with the real pets and counting like any connection battle.
                self.lan_battle = pvp_data.get('lan_battle')
                
                # Validate required data
                if not self.my_pets:
                    runtime_globals.game_console.log("[SceneBattlePvP] No my_pets data found")
                    change_scene("game")
                    return
                    
                if not self.enemy_team_data:
                    runtime_globals.game_console.log("[SceneBattlePvP] No enemy_team_data found")
                    change_scene("game")
                    return
                
                # For non-DCom battles, simulation_data is required
                # For DCom battles, simulation_data will be created during the battle
                if not self.is_dcom_mode and not self.simulation_data:
                    runtime_globals.game_console.log("[SceneBattlePvP] No simulation_data found")
                    change_scene("game")
                    return
                
                runtime_globals.game_console.log("[SceneBattlePvP] PvP data loaded:")
                runtime_globals.game_console.log(f"  - Is Host: {self.is_host}")
                runtime_globals.game_console.log(f"  - My pets: {len(self.my_pets)}")
                runtime_globals.game_console.log(f"  - Enemy team data: {len(self.enemy_team_data)}")
                runtime_globals.game_console.log(f"  - Module: {self.module_name}")
                
                # Play online battle sound
                runtime_globals.game_sound.play("battle_online")
                
                # Create battle encounter for PvP
                self.setup_pvp_battle()
                
                # Setup alert screen components
                self.setup_alert_components()
                
                runtime_globals.game_console.log("[SceneBattlePvP] PVP battle scene initialized successfully")
                
            except Exception as e:
                runtime_globals.game_console.log(f"[SceneBattlePvP] Error initializing PvP data: {e}")
                import traceback
                runtime_globals.game_console.log(f"[SceneBattlePvP] Traceback: {traceback.format_exc()}")
                change_scene("game")
        else:
            runtime_globals.game_console.log("[SceneBattlePvP] No PvP battle data found, returning to game")
            change_scene("game")

    def setup_pvp_battle(self) -> None:
        """Sets up the PvP battle encounter with simulation data."""
        try:
            runtime_globals.game_console.log("[SceneBattlePvP] Setting up PvP battle encounter...")
            
            # Check if this is a DCom battle
            if self.is_dcom_mode:
                runtime_globals.game_console.log("[SceneBattlePvP] Creating DCom battle encounter...")
                # Create DCom battle encounter (no controller/protocol needed - already connected by the D-Com link)
                self.battle_encounter = BattleEncounterDCom(
                    self.module_name,
                    dcom_controller=None,  # Will use existing connection if needed
                    dcom_protocol=None,    # Will use existing protocol if needed
                    area=0,
                    round=0,
                    version=1
                )
            else:
                runtime_globals.game_console.log("[SceneBattlePvP] Creating standard PvP battle encounter...")
                # Create standard PvP battle encounter
                self.battle_encounter = BattleEncounter(
                    self.module_name, 
                    area=0, 
                    round=0, 
                    version=1, 
                    pvp_mode=True
                )
            
            runtime_globals.game_console.log(f"[SceneBattlePvP] Battle encounter created for module: {self.module_name}")

            # A connection battle wakes a sleeping pet, as every other mode
            # does -- DCom, WiFiCom and online battles all arrive here. A
            # temporary evolution carries the real pet underneath.
            for pet in self.my_pets:
                real = getattr(pet, "pet", pet)
                if hasattr(real, "check_disturbed_sleep"):
                    real.check_disturbed_sleep()
            
            # Both devices should show the same visual arrangement:
            # Team1 (left) = device1 pets, Team2 (right) = device2 pets
            # Determine which pets belong to device1 and device2 from the battle log
            
            if self.is_host:
                # Host created the battle log: device1 = host pets, device2 = client pets
                team1_pets = self.my_pets  # Host pets (GamePet objects)
                team2_pet_data = self.enemy_team_data  # Client pets (pet data dicts)
            else:
                # Client: device1 = host pets, device2 = client pets (same as host perspective)
                # For client, we need to convert host's pet data to GamePet objects for team1
                # and convert client's GamePet objects to pet data dicts for team2
                
                # Convert host pet data dicts to GamePet objects for team1
                from models.game_pet import GamePet
                team1_pets = []
                for pet_data in self.enemy_team_data:  # Host pets (pet data dicts)
                    # Add missing keys that GamePet constructor expects
                    complete_pet_data = pet_data.copy()
                    complete_pet_data.setdefault("version", 1)  # Default version
                    complete_pet_data.setdefault("special", False)  # Default special
                    complete_pet_data.setdefault("evolve", [])  # Default evolve list
                    complete_pet_data.setdefault("sleeps", None)  # Default sleep time
                    complete_pet_data.setdefault("wakes", None)  # Default wake time
                    complete_pet_data.setdefault("time", 0)  # Default time
                    complete_pet_data.setdefault("poop_timer", 60)  # Default poop timer
                    complete_pet_data.setdefault("min_weight", 10)  # Default min weight
                    complete_pet_data.setdefault("evol_weight", 0)  # Default evol weight
                    complete_pet_data.setdefault("stomach", 4)  # Default stomach
                    complete_pet_data.setdefault("hunger_loss", 60)  # Default hunger loss
                    complete_pet_data.setdefault("strength_loss", 60)  # Default strength loss
                    complete_pet_data.setdefault("energy", 100)  # Default energy
                    complete_pet_data.setdefault("heal_doses", 1)  # Default heal doses
                    complete_pet_data.setdefault("condition_hearts", 0)  # Default condition hearts
                    complete_pet_data.setdefault("jogress_available", 0)  # Default jogress
                    
                    # Create GamePet object using complete pet_data
                    temp_pet = GamePet(complete_pet_data)
                    team1_pets.append(temp_pet)
                
                # Convert client GamePet objects to pet data dicts for team2
                team2_data = []
                for pet in self.my_pets:  # Client pets (GamePet objects)
                    pet_data = {
                        "name": pet.name,
                        "stage": pet.stage,
                        "level": pet.level,
                        "hp": pet.get_hp() if hasattr(pet, "get_hp") else getattr(pet, "hp", 100),
                        "power": pet.get_power() if hasattr(pet, "get_power") else getattr(pet, "power", 1),
                        "attribute": pet.attribute,
                        "atk_main": pet.atk_main,
                        "atk_alt": pet.atk_alt,
                        "atk_alt_2": getattr(pet, "atk_alt_2", 0),
                        "module": pet.module,
                        "sick": ailments.ailing(pet),
                        "traited": getattr(pet, "traited", False),
                        "shook": getattr(pet, "shook", False)
                    }
                    team2_data.append(pet_data)
                team2_pet_data = team2_data
            
            runtime_globals.game_console.log(f"[SceneBattlePvP] Setting up teams: team1_pets={len(team1_pets)}, team2_pet_data={len(team2_pet_data)}")
            # Host uses pvp_host HP bar, client uses pvp_client
            # Only when we have one: BattleEncounterDCom reads the same value
            # out of pvp_battle_data for itself, and None must not clobber it.
            if getattr(self, 'battle_format', None):
                self.battle_encounter.battle_format = self.battle_format
            replay = getattr(self, 'arena_replay', None)
            playback = replay or getattr(self, 'lan_battle', None)
            if playback:
                self.battle_encounter.presentation_format = playback.get('presentation_format')
            if replay:
                self.battle_encounter.replay_return = (
                    replay.get('return_view', 'arena'), replay.get('return_kwargs') or {},
                    replay.get('return_scene', 'battle'))
            self.battle_encounter.setup_pvp_teams(team1_pets, team2_pet_data, is_host=self.is_host)
            if playback:
                self.battle_encounter.apply_replay_hp(playback.get('team1_hp'), playback.get('team2_hp'))
                if playback.get('enemy_first'):
                    # The attacker shot first every round, and from the
                    # defender's seat the attacker is the enemy side.
                    self.battle_encounter.prime_enemy_first()
                    for i in range(len(self.battle_encounter.battle_player.phase)):
                        self.battle_encounter.battle_player.phase[i] = "enemy_charge"
            
            # Set flag for which team to show in result phase
            # Host should show team1 (their pets), client should show team2 (their pets)
            self.battle_encounter.show_team2_in_result = not self.is_host
            
            # For DCom battles, don't set simulation data - let the battle run naturally
            if self.is_dcom_mode:
                runtime_globals.game_console.log("[SceneBattlePvP] DCom mode: Using pre-generated battle data")
                runtime_globals.game_console.log("[SceneBattlePvP] Skipping alert and charge phases, going straight to entry->battle->result")
                
                # Set DCom mode flag on battle encounter for device mapping
                self.battle_encounter.is_dcom_mode = True
                self.battle_encounter.is_oem_mode = getattr(self, 'is_oem_mode', False)
                # The charge minigame was played in the connection flow and
                # its value is already inside the packets the device answered.
                self.battle_encounter.skip_charge = True
                self._register_xros_forms()
                runtime_globals.game_console.log(f"[SceneBattlePvP] Set is_dcom_mode flag on battle encounter (OEM={self.battle_encounter.is_oem_mode})")
                
                # Apply enemy_first flag for DCom battles (enemy attacks first in V2 protocol)
                if self.enemy_first:
                    # Prime enemy first (sets up shot flags and phases)
                    self.battle_encounter.prime_enemy_first()
                    runtime_globals.game_console.log("[SceneBattlePvP] Called prime_enemy_first() for DCom battle")
                    
                    # Adjust phases to start with enemy_charge for proper animation sequence
                    # (prime_enemy_first sets phase to "enemy_attack", but we want the full charge->attack sequence)
                    for i in range(len(self.battle_encounter.battle_player.phase)):
                        self.battle_encounter.battle_player.phase[i] = "enemy_charge"
                    runtime_globals.game_console.log("[SceneBattlePvP] Set phases to enemy_charge for animation sequence")
                
                # The exchange was fought in the connection view; adopting it
                # swaps device1/device2 into the order a battle scene reads
                # (device1 = team1 = the player).
                self.battle_encounter.adopt_battle_result(
                    runtime_globals.pvp_battle_data.get('original_battle_log'))
                # A battle fought a turn at a time (the Digimon Twin's): the
                # log grows as it is fought, and the screen waits on it.
                live = runtime_globals.pvp_battle_data.get('twin_live')
                if live is not None:
                    self.battle_encounter.attach_turn_source(live)

                # And it fights with the HP the two devices agreed on, not
                # the pet module's adventure-battle HP.
                self.battle_encounter.apply_exchange_hp(
                    (self.my_team_data[0].get('hp') if self.my_team_data else None),
                    (self.enemy_team_data[0].get('hp') if self.enemy_team_data else None))
                
                runtime_globals.game_console.log(f"[SceneBattlePvP] Victory status: {self.battle_encounter.victory_status}")
                runtime_globals.game_console.log(f"[SceneBattlePvP] Battle log has {len(self.battle_encounter.global_battle_log.battle_log)} turns")
                
                # Process results for animations (skip XP in PvP)
                if hasattr(self.battle_encounter, 'process_battle_results'):
                    self.battle_encounter.process_battle_results()
                
                # Start at entry phase (will go entry -> battle -> result)
                self.battle_encounter.phase = "entry"
                self.battle_encounter.frame_counter = 0
                if live is not None and live.clocked:
                    self._start_live_intro(live)
                    return
                runtime_globals.game_console.log("[SceneBattlePvP] DCom battle setup completed, starting at entry phase")
                return
            
            # A non-DCom PvP battle plays back a finished simulation: keep the
            # lanes in the simulator's round order.
            self.battle_encounter.battle_player.lockstep = True

            # Set the simulation data for non-DCom battles
            # Try to use original battle log object first (for host)
            original_battle_log = runtime_globals.pvp_battle_data.get('original_battle_log', None)
            if original_battle_log is not None:
                runtime_globals.game_console.log("[SceneBattlePvP] Using original battle log object")
                self.battle_encounter.global_battle_log = original_battle_log
                # Log the winner from the battle log
                if hasattr(original_battle_log, 'winner'):
                    runtime_globals.game_console.log(f"[SceneBattlePvP] Battle log winner: {original_battle_log.winner}")
            else:
                # Fallback to serialized data (for non-host)
                battle_log = self.simulation_data.get('battle_log', {})
                runtime_globals.game_console.log("[SceneBattlePvP] Using serialized battle log data")
                # Log the winner from serialized data
                if isinstance(battle_log, dict) and 'winner' in battle_log:
                    runtime_globals.game_console.log(f"[SceneBattlePvP] Serialized battle log winner: {battle_log['winner']}")

                # Deserialize the battle log data
                try:
                    from battle.sim.models import battle_result_from_serialized
                    self.battle_encounter.global_battle_log = battle_result_from_serialized(battle_log)
                except Exception as e:
                    runtime_globals.game_console.log(f"[SceneBattlePvP] Failed to deserialize battle log: {e}")
                    self.battle_encounter.global_battle_log = battle_log
                
            # The simulation payload's victory_status represents the canonical result:
            # "Victory" = device1 won, "Defeat" = device2 won
            # Since both devices now show device1 pets on left, device2 pets on right:
            # - Host sees their pets (device1) on left, so "Victory" = their victory
            # - Client sees host pets (device1) on left, so "Victory" = host victory = client defeat
            original_victory_status = self.simulation_data.get('victory_status', 'Victory')
            runtime_globals.game_console.log(f"[SceneBattlePvP] Original victory status from simulation: {original_victory_status}")
            
            self.battle_encounter.victory_status = original_victory_status

            if not self.is_host:
                # Client: since they see host pets (device1) on left side:
                # The victory_status represents: "Victory" = device1 won, "Defeat" = device2 won
                # Client sees device1 pets on left, device2 pets (theirs) on right
                # So if device1 won ("Victory"), client lost and should see "Defeat"
                # If device2 won ("Defeat"), client won and should see "Victory"
                vs = self.battle_encounter.victory_status
                if vs == "Victory":  # device1 (host) won
                    self.battle_encounter.victory_status = "Defeat"  # client lost
                elif vs == "Defeat":  # device2 (client) won
                    self.battle_encounter.victory_status = "Victory"  # client won
                # Handle legacy device labels
                elif vs == "device1":
                    self.battle_encounter.victory_status = "Defeat" 
                elif vs == "device2":
                    self.battle_encounter.victory_status = "Victory"
                runtime_globals.game_console.log(f"[SceneBattlePvP] Client flipped victory status from {vs} to {self.battle_encounter.victory_status}")
            else:
                runtime_globals.game_console.log(f"[SceneBattlePvP] Host perspective. Victory status: {self.battle_encounter.victory_status}")
            
            # Log battle data info
            if hasattr(self.battle_encounter.global_battle_log, 'battle_log'):
                log_length = len(self.battle_encounter.global_battle_log.battle_log)
            elif isinstance(self.battle_encounter.global_battle_log, list):
                log_length = len(self.battle_encounter.global_battle_log)
            elif isinstance(self.battle_encounter.global_battle_log, dict) and 'battle_log' in self.battle_encounter.global_battle_log:
                log_length = len(self.battle_encounter.global_battle_log['battle_log'])
            else:
                log_length = 0
                
            runtime_globals.game_console.log(f"[SceneBattlePvP] Loaded {log_length} battle log entries")
            runtime_globals.game_console.log(f"[SceneBattlePvP] Victory status: {self.battle_encounter.victory_status}")
            
            # Process results for animations (but skip XP/level ups in PvP mode)
            if hasattr(self.battle_encounter, 'process_battle_results'):
                self.battle_encounter.process_battle_results()
            
            # Start at alert phase to show team preview
            self.battle_encounter.phase = "alert"
            self.battle_encounter.frame_counter = 0
            self.alert_timer = 0
            
            runtime_globals.game_console.log("[SceneBattlePvP] Battle setup completed successfully")
                
        except Exception as e:
            runtime_globals.game_console.log(f"[SceneBattlePvP] Error setting up PvP battle: {e}")
            import traceback
            runtime_globals.game_console.log(f"[SceneBattlePvP] Traceback: {traceback.format_exc()}")
            change_scene("game")
    
    def _register_xros_forms(self):
        """Hand any temporary evolutions to the encounter so they revert.

        The connection flow chooses the DigiXros form before the exchange, so
        the pets that arrive here can already be XrosPet stand-ins. Telling
        the encounter about them lets the result screen's devolution flash and
        the end-of-battle cleanup work exactly as they do in an adventure
        battle -- nothing is written to the real pet either way.
        """
        forms = {pet.pet: pet for pet in self.my_pets if hasattr(pet, 'pet')}
        if not forms:
            return
        self.battle_encounter.xros_forms = forms
        runtime_globals.game_console.log(
            f"[SceneBattlePvP] {len(forms)} temporary evolution(s) registered")

    def setup_alert_components(self):
        """The teams before the battle (ui.components.versus_intro, the
        owner's pick of 2026-11-25): the opponent's team on a plate in the
        top left corner, the player's in the bottom right, each with its
        player's name, and a band across the middle with the link (the
        arena's replay, WiFi, Discord: OMNIPET battles; else the line's
        device and DigiROM), VS and the count of each side.

        WiFi: the host sees ENEMY at the top and YOU at the bottom, the
        client YOU then ENEMY. Online (Discord, the arena) and the rest: the
        opponent's name at the top, the player's at the bottom. The top team
        is team2, facing right; the bottom one team1. The player's side is
        BLUE, the opponent's RED, as the HP bar of the battle that follows
        (and the old bands) have them."""
        try:
            if self.is_online_mode or self.is_host:
                top_label = (self.enemy_player_name or "ENEMY") if self.is_online_mode else "ENEMY"
                bottom_label = (self.my_player_name or "YOU") if self.is_online_mode else "YOU"
                top_color, bottom_color = versus_intro.RED, versus_intro.BLUE
            else:
                top_label, bottom_label = "YOU", "ENEMY"
                top_color, bottom_color = versus_intro.BLUE, versus_intro.RED
            if getattr(self, 'arena_replay', None):
                mode = "arena"
            elif getattr(self, 'lan_battle', None):
                mode = "discord" if self.is_online_mode else "wifi"
            else:
                mode = None
            line = getattr(self, 'battle_format', None) or self.module_name
            player = self.battle_encounter.battle_player
            self.alert_intro = VersusIntro(
                (top_label, [p for p in player.team2 if hasattr(p, 'get_sprite')], True, top_color),
                (bottom_label, [p for p in player.team1 if hasattr(p, 'get_sprite')], False, bottom_color),
                versus_intro.band_for(mode, line))
            self.battle_encounter.ui_manager.add_component(self.alert_intro)
            runtime_globals.game_console.log(
                f"[SceneBattlePvP] Alert: top='{top_label}', bottom='{bottom_label}', host={self.is_host}, "
                f"online={self.is_online_mode}, band={mode or line}")
        except Exception as e:
            runtime_globals.game_console.log(f"[SceneBattlePvP] Error setting up alert components: {e}")
            import traceback
            runtime_globals.game_console.log(f"[SceneBattlePvP] Traceback: {traceback.format_exc()}")

    #: How long the teams show, then the OK plays, before the battle
    TEAMS_SECONDS = 3
    OK_SECONDS = 1.5
    #: A battle fought against a device's clock (a Twin over DCom) opens as
    #: the device does (the 2026-11-02 video: OK!, READY, START, the mash):
    #: its OK! (about 1 s), shortened when the device leaves less time and
    #: left out under LIVE_OK_MIN, then its READY (the Twin's training READY
    #: on its own sound, READY's beeps and START's tone: LIVE_READY_SOUND,
    #: 3.09 s) when it fits whole. The charge's shot is to be out LIVE_SPARE
    #: seconds before the link's deadline.
    LIVE_OK_SECONDS = 1.0
    LIVE_OK_MIN = 0.4
    LIVE_SPARE = 0.3
    LIVE_READY_SOUND = "twin_ready"
    LIVE_READY_BANNERS = "twin"
    LIVE_READY_DEVICE = "TWIN"
    #: READY's length when its sound cannot be measured (no mixer)
    LIVE_READY_SECONDS = 3.09

    def _live_ready_seconds(self):
        seconds = runtime_globals.game_sound.get_duration(self.LIVE_READY_SOUND)
        return seconds if seconds > 0 else self.LIVE_READY_SECONDS

    def _live_steps(self, left):
        """The intro's steps [(name, start s, length s)] for *left* seconds
        before the link must answer (None: no deadline, we opened): OK! and
        READY when both fit, else READY alone, else the OK! (shortened),
        else none."""
        from ui.minigames import twin_charge
        ok, ready = self.LIVE_OK_SECONDS, self._live_ready_seconds()
        if left is None:
            room = ok + ready
        else:
            room = left - (twin_charge.ALERT_MS + twin_charge.WINDOW_MS) / 1000.0 - self.LIVE_SPARE
        if room >= ok + ready:
            return [("OK", 0.0, ok), ("READY", ok, ready)]
        if room >= ready:
            return [("READY", 0.0, ready)]
        if room >= self.LIVE_OK_MIN:
            return [("OK", 0.0, min(ok, room))]
        return []

    def _start_live_intro(self, live):
        """The intro of a battle fought live against a device that keeps its
        own time (a Twin over DCom: it sends turn 1 about 8 s after the
        header, battle.twin_live): no intimidate and no team plates, the
        device's OK! and READY (owner, 2026-12-05: "add the ready phase";
        the first minigame came "a little out of nowhere" after the OK!
        alone), then turn 1's charge, which must be over before the link
        answers the Twin with a Single (the minigame had played "only from
        the second round up", the whole intro outlasting turn 1)."""
        encounter = self.battle_encounter
        left = live.answer_left()
        steps = self._live_steps(left)
        encounter.enemy_entry_counter = 0
        encounter.battle_player.reset_frame_counters()
        said = " (%.1f s left)" % left if left is not None else ""
        if not steps:
            self._begin_battle("[SceneBattlePvP] Live battle: straight to turn 1's charge" + said)
            return
        self._live_intro = steps
        self._live_started = set()
        self._live_banners = None
        encounter.phase = "alert"
        self.alert_timer = 0
        runtime_globals.game_console.log(
            "[SceneBattlePvP] Live battle: %s, then turn 1's charge%s" % (
                ", ".join("%s for %.2f s" % (name, length) for name, _at, length in steps), said))

    def _ready_banners(self):
        """The Twin's READY (its training's: ui.banners.twin), whatever the
        pet's module shows."""
        if self._live_banners is None:
            from ui.battle_banners import BattleBanners, device_for
            from ui.components.minigame_banners import load_set
            encounter = self.battle_encounter
            banners = (self.LIVE_READY_BANNERS
                       if encounter.show.on() and load_set(self.LIVE_READY_BANNERS) else None)
            self._live_banners = BattleBanners(encounter.ui_manager, banners,
                                               device_for(self.LIVE_READY_DEVICE))
        return self._live_banners

    def _update_live_intro(self, rate):
        seconds = self.alert_timer / max(1, rate)
        for name, at, length in self._live_intro:
            if name in self._live_started or seconds < at:
                continue
            self._live_started.add(name)
            if name == "OK":
                self.battle_encounter._play_banner("OK", length)
            else:
                self.battle_encounter.animated_sprite.stop()
                self._ready_banners().play_ready(length, sound=self.LIVE_READY_SOUND)
                runtime_globals.game_sound.play(self.LIVE_READY_SOUND)
        if seconds >= max(at + length for _name, at, length in self._live_intro):
            self._begin_battle("[SceneBattlePvP] Live battle: turn 1's charge")

    def _begin_battle(self, why):
        encounter = self.battle_encounter
        encounter.animated_sprite.stop()
        if getattr(self, '_live_banners', None) is not None:
            self._live_banners.stop()
        self._live_intro = None
        encounter.phase = "battle"
        encounter.frame_counter = 0
        runtime_globals.game_console.log(why)

    def update(self) -> None:
        """
        Updates the PvP battle scene.
        """
        if self.battle_encounter:
            # Handle alert phase
            if self.battle_encounter.phase == "alert":
                self.alert_timer += 1
                rate = game_globals.configuration.frame_rate
                if getattr(self, '_live_intro', None):
                    self._update_live_intro(rate)
                    return
                intro = getattr(self, 'alert_intro', None)
                if intro is not None:
                    intro.show_at(self.alert_timer / max(1, rate))
                # The teams for 3 s, then the device's OK (ui.battle_banners;
                # owner, 2026-11-18: "the OK would replace the Battle one for
                # non local pvp battles"), then the battle
                if self.alert_timer == int(rate * self.TEAMS_SECONDS) + 1:
                    self.battle_encounter._play_banner("OK", self.OK_SECONDS)
                if self.alert_timer > rate * (self.TEAMS_SECONDS + self.OK_SECONDS):
                    self._begin_battle("[SceneBattlePvP] Transitioning from alert to battle phase")
                return

            self.battle_encounter.update()

    def draw(self, surface: pygame.Surface) -> None:
        """
        Draws the PvP battle scene.
        """
        self.background.draw(surface)
        if self.battle_encounter:
            # Handle alert phase drawing
            if self.battle_encounter.phase == "alert":
                ready = getattr(self, '_live_banners', None)
                if ready is not None and ready.is_animation_playing():
                    ready.draw(surface)
                elif self.battle_encounter.animated_sprite.is_animation_playing():
                    self.battle_encounter.animated_sprite.draw(surface)
                elif getattr(self, '_live_intro', None):
                    # Between the device's steps: no team plates
                    surface.fill(ui_constants.COMBAT_BLUE)
                else:
                    intro = getattr(self, 'alert_intro', None)
                    surface.fill(getattr(intro, 'background', ui_constants.COMBAT_BLUE))
                    self.battle_encounter.ui_manager.draw(surface)
            else:
                self.battle_encounter.draw(surface)

    def plays_own_input_sounds(self):
        """The whole scene is a battle (dispatch_input leaves its presses be)."""
        return True

    def handle_event(self, event) -> None:
        """
        Handles keyboard and GPIO button inputs for the PvP battle scene.
        """
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        
        if self.battle_encounter:
            # The encounter owns its result screen: B ends the wait and the
            # result records what it must (the PvP counts, an arena replay's
            # return) before it leaves. A branch here compared the (action,
            # data) tuple to "A"/"B"/"START", so it never ran; made to work,
            # it would have left before the result was recorded.
            self.battle_encounter.handle_event(event)
        else:
            # If no battle encounter, return to game on any input
            if event:
                runtime_globals.game_console.log("[SceneBattlePvP] No battle encounter, returning to game")
                if hasattr(runtime_globals, 'pvp_battle_data'):
                    delattr(runtime_globals, 'pvp_battle_data')
                change_scene("game")
