"""
WiFiComView - Omnipet on the air as a WiFiCom.

The pet is the toy behind a WiFiCom: an app sends a DigiROM through
wificom.dev, the pet answers it on the line the player chose, and a whole
battle plays out in the battle scene the way a DCom one does.

    choose the exact line -> battle items (iC weapons) -> charge minigame
    -> online: answer DigiROMs -> battle scene

The line is the player's choice, as in DCom: wificom.dev's request names
none, and several lines share one wire, so it cannot be read off the ROM.
The Battle scene's WIFICOM screen chooses it (starting on the pet's own
line) and shows this view's state (battle_views.link_core); the view draws
nothing. The charge is played before going online and every DigiROM is
answered with it.

A turn-1 DigiROM has the adapter open the exchange, and the pet answers it at
once. A turn-2 DigiROM has the adapter listen, so the toy has to start the
battle -- on a real one the player presses its button; here it is BATTLE!.

A Twin pet on the IC line links as its device's D-VICE menu does (owner,
2026-12-05: "wificom can have the bomb"): no battle items, no charge; it
answers a turn-1 iC ROM as a Twin in D-VICE (battle.dcom.twin_dvice.
DviceToy), refuses a turn-2 one (it never opens), receives the Bomb and
plays the Event's Bomb screen, as on a DCom cable.

`services/wificom_service.py` owns the MQTT connection on its own thread;
this view only reads its state, plays what it hands over and leaves.
"""
import time

from ui.ui_manager import UIManager
from ui.minigames.minigame_session import MinigameSession
from core import runtime_globals
from scenes.connect_views import Line
from battle.sim import protocol_constants
from services.wificom_service import wificom_service, STATE_ONLINE

#: How long a note replaces the service's status line.
MESSAGE_SECONDS = 4.0


class WiFiComView:
    """The WiFiCom screen: choose the line, charge, then answer DigiROMs."""

    def __init__(self, ui_manager: UIManager, change_view_callback,
                 selected_pets=None, discord_module=None, battle_format=None):
        """Initialize the WiFiCom view.

        Args:
            ui_manager: The UI manager instance
            change_view_callback: Callback to change to another view
            selected_pets: The pet that will fight, as a one-item list (a
                temporary evolution when one was chosen)
        """
        self.ui_manager = ui_manager
        self.change_view = change_view_callback
        self.selected_pets = selected_pets or []
        self.pet = self.selected_pets[0] if self.selected_pets else None

        # protocol_select, battle_items, minigame, online, done
        self.phase = "protocol_select"
        self.battle_format = None
        self.minigame = None
        self.charge = 0
        self._settle_at = 0
        #: A turn-2 DigiROM waiting for BATTLE!.
        self.pending = None
        #: Replaces the status line for a few seconds.
        self._message = None
        self._message_until = 0
        self._last_status = None
        self.abort = False
        #: A Twin pet's D-VICE answerer (battle.dcom.twin_dvice.DviceToy),
        #: when it links with an iC on the IC line; its gift once received.
        self.dvice = None
        self.dvice_gift = None

        # What the screen reads (battle_views.link_device_views.
        # WiFiComOnlineView): the service's status line and the line
        # answered on; BATTLE! is offered while a DigiROM waits for it
        self.status_label = Line()
        self.format_label = Line()
        self.battle_button = Line("BATTLE!", enabled=False)

        if self.pet is None:
            runtime_globals.game_console.log("[WiFiComView] No pet selected")
            self.abort = True
            return
        if battle_format:
            # Chosen before this view (the Battle scene's WIFICOM screen)
            self._on_protocol_select(battle_format)
            return
        self._no_line("No device line chosen")

    # ------------------------------------------------------------------
    # The line
    # ------------------------------------------------------------------

    def _no_line(self, note):
        """No line to answer on: the WIFICOM screen chooses a ready one
        before it builds this view (the old device-line grid is gone), so
        this only says why, and LEAVE goes back."""
        runtime_globals.game_console.log(f"[WiFiComView] {note}")
        self.phase = "protocol_select"
        self.status_label.set_text(note)

    def _on_protocol_select(self, battle_format):
        """Line chosen: it is the exact one every DigiROM is answered on."""
        if battle_format not in protocol_constants.BATTLE_FORMATS:
            # Offered ahead of its battle format (TWIN, in debug mode). DCom
            # can record one; a WiFiCom can only answer with a battle.
            self._no_line(f"{battle_format} is not ready yet")
            return
        self.battle_format = battle_format
        runtime_globals.game_console.log(f"[WiFiComView] Battle format: {battle_format}")
        if battle_format == "IC" and self._twin_pet():
            # A Twin links with an iC from its D-VICE menu, as on a cable:
            # no battle, no charge, the Bomb (battle/dcom/twin_dvice.py).
            from battle.dcom.twin_dvice import DviceToy
            module = runtime_globals.game_modules.get(getattr(self.pet, "module", ""))
            self.dvice = DviceToy(module, self.pet)
            runtime_globals.game_console.log(f"[WiFiComView] D-VICE link with an iC, as {self.pet.name}")
            self.charge = 0
            self._go_online()
            return
        self._offer_battle_items()

    def _twin_pet(self):
        """Whether the pet is a Twin's (a module native to the TWIN line)."""
        return getattr(self.pet, "module", None) in protocol_constants.native_modules("TWIN")

    # ------------------------------------------------------------------
    # Battle items and the charge
    # ------------------------------------------------------------------

    def _wire_items(self):
        """The iC's weapons, which this line puts on the wire (packet 3)."""
        if self.battle_format != "IC" or not self.pet:
            return []
        from utils import battle_items
        module = runtime_globals.game_modules.get(getattr(self.pet, "module", None))
        return battle_items.wire_items(module, self.pet) if module is not None else []

    def _offer_battle_items(self):
        rows = self._wire_items()
        if not rows:
            self._start_minigame()
            return
        # The screen offers them, FIGHT under them (_on_battle_item)
        self.phase = "battle_items"

    def _on_battle_item(self, index):
        """Item *index* (from 1; 0 is FIGHT) used, then the offer again."""
        if index == 0:
            self._end_battle_items()
            return
        from utils import battle_items
        rows = self._wire_items()
        if 0 < index <= len(rows):
            item, _quantity = rows[index - 1]
            notes = battle_items.use_battle_item(item, [self.pet])
            runtime_globals.game_sound.play("happy2")
            for note in [f"{item.name} used!"] + list(notes or []):
                runtime_globals.game_message.add_slide(
                    note, (255, 255, 0), 56 * runtime_globals.UI_SCALE,
                    runtime_globals.FONT_SIZE_SMALL)
        self._offer_battle_items()

    def _end_battle_items(self):
        self._start_minigame()

    def _start_minigame(self):
        """The line's charge minigame, if it has one."""
        name = protocol_constants.get_constants(self.battle_format).MINIGAME
        if name == "None" or protocol_constants.turn_based(self.battle_format):
            # The Twin charges before every round, on the battle screen.
            self.charge = 0
            self._go_online()
            return
        self.phase = "minigame"
        self.minigame = MinigameSession(name, self.ui_manager, self.pet)

    def _finish_minigame(self):
        from battle.sim.dcom_battle_simulator import DComBattleSimulator
        self.charge = DComBattleSimulator(
            None, battle_format=self.battle_format).charge_value(self.minigame)
        runtime_globals.game_console.log(f"[WiFiComView] Charge complete: {self.charge}")
        self.minigame = None
        # A short pause so the last press of a mashed minigame cannot fall
        # through onto the LEAVE drawn next.
        self._settle_at = time.monotonic() + 0.5

    def _on_minigame_cancel(self):
        """Backing out of the charge returns to picking a pet, as in DCom."""
        runtime_globals.game_sound.play("cancel")
        self.minigame = None
        self.change_view("pet_selection", is_wificom_mode=True)

    # ------------------------------------------------------------------
    # Online
    # ------------------------------------------------------------------

    def _go_online(self):
        """Bring Omnipet up as a WiFiCom, for this pet on this line."""
        self.phase = "online"
        constants = protocol_constants.get_constants(self.battle_format)
        self.format_label.set_text(getattr(constants, 'DISPLAY_NAME', self.battle_format))
        self.status_label.set_text("Connecting...")
        wificom_service.set_pet(self.pet, self.battle_format, self.charge)
        wificom_service.start()

    def _on_battle(self):
        """BATTLE! -- start the battle a turn-2 DigiROM is waiting for.

        Turn 2 means the adapter listens and the toy opens, as the player
        pressing the toy's button would.
        """
        rom, self.pending = self.pending, None
        if rom is None:
            return
        runtime_globals.game_sound.play("menu")
        self._play(rom)

    def _on_back(self):
        """Back -- take the service down and leave."""
        runtime_globals.game_sound.play("cancel")
        wificom_service.stop()
        self.change_view("main_menu", initial_submenu="local_battle")

    def _show_message(self, text, seconds=MESSAGE_SECONDS):
        """Show *text* in place of the service status for a moment."""
        self._message = text
        self._message_until = time.monotonic() + seconds
        runtime_globals.game_console.log(f"[WiFiComView] {text}")

    def _take_incoming(self):
        rom = wificom_service.take_incoming()
        if rom is None:
            return
        if rom.turn == protocol_constants.DCOM_TURN_GO_FIRST or self.dvice is not None:
            # A D-VICE Twin waits for nothing: it answers a turn-1 ROM and
            # refuses a turn-2 one at once (it never opens).
            # The adapter opens, and the toy answers when spoken to.
            self.pending = None
            self._play(rom)
            return
        self.pending = rom
        self._message = None
        runtime_globals.game_console.log(
            f"[WiFiComView] Turn-2 DigiROM waiting for BATTLE!: {rom}")
        self.battle_button.set_enabled(True)

    def _play(self, rom):
        """Answer *rom*; a whole battle goes to the battle scene."""
        if self.dvice is not None:
            self._play_dvice(rom)
            return
        if protocol_constants.turn_based(self.battle_format):
            self._play_twin_header(rom)
            return
        played = wificom_service.play(rom)
        self.battle_button.set_enabled(False)
        if played.refused:
            self._show_message(f"Not answered: {played.refused}")
            return
        if not played.complete:
            answered = len(played.exchange.sent) if played.exchange else 0
            self._show_message(f"Answered {answered} packet(s)" if answered
                               else "The DigiROM could not be answered")
            return
        result, opponent = played.battle_result(), played.opponent()
        if result is None or opponent is None:
            self._show_message("Their packets did not check out")
            return
        self._start_battle(played, result, opponent)

    def _play_twin_header(self, rom):
        """The Twin's battle: answer the app's header ROM as a Twin and fight
        the rounds on the battle screen, the service kept running (each
        round's ROM waits there for the round's charge; battle/twin_live.py)."""
        from battle import twin_live
        from wificom.twin_toy import TwinToy
        self.battle_button.set_enabled(False)
        toy = TwinToy(twin_live.side_for(self.pet))
        played = toy.play(rom)
        wificom_service.publish(played.result)
        if played.refused or played.header is None:
            self._show_message(f"Not answered: {played.refused or 'not a battle header'}")
            return
        live = twin_live.TwinLiveBattle(
            toy.side, getattr(self.pet, 'name', ''), played.header.get('name') or 'Twin',
            transport=twin_live.TwinWiFiComTransport(
                wificom_service, toy, log=runtime_globals.game_console.log))
        twin_live.build_payload(self.pet, live, opponent_name="WiFiCom",
                                enemy_first=rom.turn == protocol_constants.DCOM_TURN_GO_FIRST)
        runtime_globals.game_console.log(
            f"[WiFiComView] Twin battle against {played.header.get('name')}: the rounds "
            "follow on the battle screen")
        self.phase = "done"
        # The battle screen keeps the service for the rounds and stops it
        # when the battle ends (TwinWiFiComTransport.close).
        self._service_handed_over = True
        from utils.scene_utils import change_scene
        change_scene("battle_pvp")

    def _play_dvice(self, rom):
        """A Twin pet's D-VICE answer to an iC's ROM: a whole link gives it
        the Bomb, and the screen plays what the Twin's does, the Event's
        Bomb and nothing else (as connect_views.dcom_view does)."""
        toy = self.dvice
        played = toy.play(rom)
        wificom_service.publish(played.result)
        self.battle_button.set_enabled(False)
        if played.refused:
            self._show_message(f"Not answered: {played.refused}")
            return
        if not played.complete:
            self._show_message("The iC's packets did not check out")
            return
        gift = toy.give(log=runtime_globals.game_console.log)
        self.dvice_gift = gift
        runtime_globals.game_console.log(
            f"[WiFiComView] D-VICE link with {toy.describe_ic()}: "
            f"{self.pet.name} received {gift or 'nothing'}")
        if not gift:
            self._show_message("D-VICE: linked, but this Digimon's module has no Bomb")
            return
        self.phase = "done"
        # The answer is queued; stopping publishes it on the way out.
        wificom_service.stop(wait=False)
        from utils.event_communication import EventResult
        self.change_view("event_communication", module_name=getattr(self.pet, "module", None),
                         link=(self.pet, EventResult(outcome="item", items=(gift,)), False), dvice=True,
                         back_view="wificom")

    def _start_battle(self, played, result, opponent):
        """Hand the finished exchange to the battle scene, as DCom does."""
        runtime_globals.game_console.log(
            f"[WiFiComView] {played.battle_format} exchange complete: "
            f"winner {result.winner}, {len(result.battle_log)} turn(s)")
        try:
            from battle.dcom import pvp_payload
            simulator = played.exchange.simulator
            simulator.log_battle(result)
            pvp_payload.build(self.pet, opponent, result, played.battle_format,
                              simulator, minigame_result=self.charge,
                              opponent_name="WiFiCom", is_dcom_mode=True,
                              enemy_first=played.enemy_first)
            if played.battle_format == "IC":
                # The weapon sent in this battle is used up with it.
                from utils import battle_items
                battle_items.count_down(getattr(self.pet, "module", ""))
        except Exception as error:  # pylint: disable=broad-except
            import traceback
            runtime_globals.game_console.log(
                f"[WiFiComView] Could not build the battle: {error!r}\n{traceback.format_exc()}")
            self._show_message("Could not start the battle")
            return
        self.phase = "done"
        # The result is already queued; stopping publishes it on the way out,
        # and the battle need not wait for the network to see it go.
        wificom_service.stop(wait=False)
        from utils.scene_utils import change_scene
        change_scene("battle_pvp")

    # ------------------------------------------------------------------
    # Frame
    # ------------------------------------------------------------------

    def update(self):
        """Follow the minigame, then the service."""
        if self.abort:
            self.abort = False
            self.change_view("main_menu", initial_submenu="local_battle")
            return

        if self._settle_at:
            if time.monotonic() >= self._settle_at:
                self._settle_at = 0
                self._go_online()
            return

        if self.phase == "minigame" and self.minigame:
            self.minigame.update()
            if self.minigame.finished:
                self._finish_minigame()
            return

        if self.phase != "online":
            return

        if wificom_service.state == STATE_ONLINE:
            self._take_incoming()
        if self.phase != "online":
            return

        notice, wificom_service.notice = wificom_service.notice, None
        if notice:
            self._show_message(f"Not answered: {notice}")

        if self._message is not None and time.monotonic() >= self._message_until:
            self._message = None
        if self._message is not None:
            status = self._message
        elif self.pending is not None:
            status = "DigiROM received. Press BATTLE!"
        else:
            status = wificom_service.status_text
        if status != self._last_status:
            self._last_status = status
            self.status_label.set_text(status)

        waiting = self.pending is not None and wificom_service.state == STATE_ONLINE
        if self.battle_button.enabled != waiting:
            self.battle_button.set_enabled(waiting)

    def draw(self, surface):
        """The charge draws itself; the screen draws the rest."""
        if self.phase == "minigame" and self.minigame:
            self.minigame.draw(surface)

    def handle_event(self, event):
        """Handle input events."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, _ = event

        if self.phase == "minigame" and self.minigame:
            if event_type == "B":  # B cancels (no input sends "ESC"); X commits the charge
                self._on_minigame_cancel()
                return True
            return self.minigame.handle_event(event)

        if self.phase == "online":
            if event_type == "START" and self.pending is not None:
                self._on_battle()
                return True
            if event_type == "B":
                self._on_back()
                return True
        return False

    def cleanup(self):
        """Cleanup when view is destroyed.

        The service is stopped here as well as in Back, because the view can
        also be left by an error or a scene change, and a live MQTT
        connection must not outlive the screen that owns it. A Twin battle
        took it to the battle screen, which owns it now.
        """
        if not getattr(self, '_service_handed_over', False):
            wificom_service.stop()
        runtime_globals.game_console.log("[WiFiComView] Cleanup complete")
