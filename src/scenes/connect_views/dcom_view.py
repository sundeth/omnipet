"""
DComView - battling a real Digimon toy through a DCom adapter.

The view drives the flow and owns nothing about the protocols:

    scan -> connect -> the device line the D-COM screen chose -> charge
    minigame -> exchange -> hand the result to the PvP battle scene

It draws nothing: the Battle scene's D-COM screens show its state
(battle_views.link_core).

``DComBattleSimulator`` owns every wire decision (which packets, how many to
expect, how to parse them) and ``MinigameSession`` owns the charge.  Both are
shared with the rest of the battle code; this view used to carry its own
copies of both, and they went stale -- the Count Match minigames were built
without the AnimatedSprite they draw through, and PENZ generated six packets
then looked for ten when building the battle log.

The exchange itself is polled a frame at a time rather than run through
``simulate_with_device``: that one blocks for its whole timeout, which would
freeze the game for a minute while the player presses the button on the toy.

The adapter reports why every failed read failed, and those codes are the
only account of a connection that never gets going, so they are counted and
shown to the player instead of a bare countdown.

**An Event Communication with a real Twin** runs through the same view
(``event_module``; the Battle scene's ``event_link`` view, opened from the
Specials hub's Event): connect, then straight to the exchange on the Twin's
line with a ``TwinEventLink`` in the simulator's place -- answering an Event
started on the Twin, or starting one with START -- and the result goes to
the Event view, which plays it. Leaving goes back to the hub.
"""
import time
import re

from ui.ui_manager import UIManager
from ui.minigames.minigame_session import MinigameSession
from core import runtime_globals
from scenes.connect_views import Line
from battle.dcom.dcom_controller import DComController
from battle.dcom.dcom_capture import DComCapture
from battle.dcom.dcom_protocol import EMPTY_PACKET, describe_status
from battle.sim import protocol_constants
from battle.sim.exchange import PacketExchange
from battle.sim.dcom_battle_simulator import (DComBattleSimulator, is_oem_pet,
                                              pet_to_digimon)

#: How long to wait for the player to start the battle on the real toy.
COMM_TIMEOUT_SECONDS = 60.0

#: Half way through the wait, with nothing received, the other turn is tried:
#: some toys open the exchange and some wait to be spoken to, and which is
#: which is exactly what we cannot see from here.
TURN_SWAP_SECONDS = COMM_TIMEOUT_SECONDS / 2

#: An adapter that drops off the bus mid-wait -- a nudged USB connector, most
#: likely, since the player is standing at the toy and not at the keyboard --
#: is worth recovering from quietly. The bus is re-checked this often; the
#: port is only reopened once the adapter is enumerated again, because
#: opening one costs two and a half seconds of frozen game while the Arduino
#: takes its reset.
RECONNECT_INTERVAL_SECONDS = 2.0

#: How long to keep trying before giving up and saying so. Long enough to
#: cover pushing a connector back in, short enough not to retry all session.
RECONNECT_WINDOW_SECONDS = 30.0

class DComView:
    """DCom view for device battles."""

    def __init__(self, ui_manager: UIManager, change_view_callback,
                 selected_pets=None, is_dcom_mode=True, discord_module=None,
                 event_module=None, battle_format=None, port=None):
        """Initialize the DCom view.

        Args:
            ui_manager: The UI manager instance
            change_view_callback: Callback to change to another view
            selected_pets: List of selected pets for battle
            is_dcom_mode: Whether this is DCom mode (always True for this view)
        """
        self.ui_manager = ui_manager
        self.change_view = change_view_callback
        self.selected_pets = selected_pets or []
        #: An Event Communication with a real Twin, for this module's pet,
        #: instead of a battle (see the module docstring).
        self.event_module = event_module
        #: Chosen before this view (the Battle scene's D-COM screen, UI
        #: rework 3.0): the line, and the adapter's port; the device menu
        #: and the protocol grid are then skipped.
        self._preset_format = battle_format
        self._preset_port = port

        # device_list, protocol_select, minigame, communicating
        self.phase = "device_list"
        self.dcom_controller = None
        self.dcom_selected_device = None
        self.simulator = None
        self.battle_format = None

        # Device discovery
        self.discovered_devices = []

        # Charge minigame
        self.minigame = None
        self.minigame_result = 0
        self._minigame_settle_at = 0

        # Communication state
        self.communicating = False
        #: What a Twin pet's D-VICE link gave it (the item's name), once made.
        self.dvice_gift = None
        self.comm_start_time = 0
        self.response_packets = []
        self.player_packets = []
        # What the adapter has been reporting: {code: (count, explanation)}.
        # Its status codes are the only diagnosis a connection that never gets
        # going ever produces, so they are counted rather than discarded.
        self.status_counts = {}
        #: Set when the chosen format needs a transport this adapter lacks.
        self._transport_warning = None
        self.empty_reads = 0
        self.turn = None
        self._turn_swapped = False
        #: Who attacks first in the battle we hand to the scene. The toy
        #: normally opens the exchange, so it normally strikes first; if we
        #: open it, we do.
        self.enemy_first = True
        self._version_retried = False
        self._device_answered = False
        self._last_status_log = 0
        self._last_comm_log = 0
        # Set while the adapter is missing from the bus (see _on_port_lost).
        self._port_lost = False
        #: Set when the adapter answers as a Python prompt rather than as
        #: firmware -- see _looks_like_repl.
        self._repl_seen = False
        #: Set when the adapter said outright that it refused the command --
        #: see _looks_like_refusal.
        self._refused = False
        #: What to tell the player when the device that answered speaks
        #: another line on the same signal -- see _other_device.
        self._wrong_device = None
        self._port_lost_at = 0
        self._next_reconnect_at = 0
        self._last_reconnect_log = 0
        self._reconnect_attempts = 0

        # What the screens read (battle_views.link_device_views.DComLinkView,
        # link_event_view.EventLinkView): the status line, the START the
        # exchange offers (LOADING once used), and the adapters to choose
        # from while there are several (their descriptions; None otherwise)
        self.status_label = Line("Scanning for DCom...")
        self.start_button = Line("START", visible=False)
        self.device_menu = None

        # Set when the view cannot run at all. The hand-off waits for the
        # first update(): changing views from inside a constructor leaves the
        # scene overwriting the new view with this one.
        self.abort = False

        # Pets should be selected before reaching this view
        if not self.selected_pets:
            runtime_globals.game_console.log("[DComView] ERROR: No pets selected!")
            self.abort = True
            return

        # Start device scan
        self._start_dcom_scan()

    @property
    def pet(self):
        """The pet fighting this battle (a temporary evolution, if one was chosen)."""
        return self.selected_pets[0] if self.selected_pets else None

    # ------------------------------------------------------------------
    # Device discovery and connection
    # ------------------------------------------------------------------

    def _start_dcom_scan(self):
        """Scan for DCom devices."""
        runtime_globals.game_console.log("[DComView] Starting DCom device scan...")

        try:
            import serial.tools.list_ports  # noqa: F401
        except ImportError:
            runtime_globals.game_console.log("[DComView] pyserial not installed")
            self.status_label.set_text("ERROR: pyserial not installed!")
            return

        try:
            if not self.dcom_controller:
                self.dcom_controller = DComController()

            # List all ports
            all_ports = DComController.list_all_ports()
            runtime_globals.game_console.log(f"[DComView] Found {len(all_ports)} serial ports")

            # Find DCom devices
            self.discovered_devices = self.dcom_controller.find_dcom_devices()

            if not self.discovered_devices:
                if all_ports:
                    self.status_label.set_text(f"No DCom found ({len(all_ports)} ports)")
                else:
                    self.status_label.set_text("No serial ports found!")
                return

            runtime_globals.game_console.log(f"[DComView] Found {len(self.discovered_devices)} DCom device(s)")
            self.status_label.set_text(f"Found {len(self.discovered_devices)} device(s)")

            # The port chosen before this view, else the only one
            ports = [port for port, _desc in self.discovered_devices]
            if self._preset_port in ports:
                self._on_device_select(ports.index(self._preset_port))
                return
            if len(self.discovered_devices) == 1:
                self._on_device_select(0)
                return

            # Several adapters: the screen offers them (_on_device_select)
            self.device_menu = [desc for port, desc in self.discovered_devices]

        except Exception as e:
            runtime_globals.game_console.log(f"[DComView] Scan error: {e}")
            self.status_label.set_text(f"Scan error: {str(e)}")

    def _on_device_select(self, index):
        """Adapter *index* chosen: the only one, the preset port, or the screen's pick."""
        if index >= len(self.discovered_devices):
            return

        port, desc = self.discovered_devices[index]
        runtime_globals.game_console.log(f"[DComView] Selected: {desc} on {port}")
        self.dcom_selected_device = (port, desc)

        self.device_menu = None

        # Connect to device
        try:
            if not self.dcom_controller:
                self.dcom_controller = DComController()

            if not self.dcom_controller.connect(port):
                raise Exception("Failed to connect")

            runtime_globals.game_console.log("[DComView] Connected!")
            if self.event_module:
                self._start_event_link()
            elif self._preset_format:
                self._on_protocol_select(self._preset_format)
            else:
                self._no_line("No device line chosen")

        except Exception as e:
            runtime_globals.game_console.log(f"[DComView] Connection error: {e}")
            self.status_label.set_text(f"Error: {str(e)}")
            if self.dcom_controller:
                self.dcom_controller.disconnect()

    # ------------------------------------------------------------------
    # Device line
    # ------------------------------------------------------------------

    def _no_line(self, note):
        """No line this battle can be fought on: the D-COM screen chooses a
        ready one before it builds this view (the old device-line grid is
        gone), so this only says why, and CANCEL leaves."""
        runtime_globals.game_console.log(f"[DComView] {note}")
        self.phase = "protocol_select"
        self.status_label.set_text(note)

    def _on_protocol_select(self, battle_format):
        """Device line chosen (by the D-COM screen)."""
        if battle_format == "IC" and self._twin_pet():
            # A Twin links with an iC from its D-VICE menu, as its device
            # does: no battle, no charge, the Bomb (battle/dcom/twin_dvice.py).
            self._start_dvice_link()
            return
        if protocol_constants.turn_based(battle_format):
            # The Twin's battle is a header, then a ROM a turn, each turn
            # charged on the battle screen (battle/twin_live.py): no charge
            # here and no battle items.
            self._start_turn_link(battle_format)
            return
        if battle_format in protocol_constants.BATTLE_FORMATS:
            self.simulator = DComBattleSimulator(self.dcom_controller,
                                                 battle_format=battle_format)
        elif protocol_constants.capture_constants(battle_format):
            # No battle format yet, but a code that makes the device talk:
            # record what it sends instead (see DComCapture).
            self.simulator = DComCapture(battle_format)
        else:
            # Offered ahead of its battle format (see OFFERED_UPCOMING). Say
            # so: the simulator would otherwise fight it as DM20.
            self._no_line(f"{battle_format} is not ready yet")
            return

        self.battle_format = battle_format
        runtime_globals.game_console.log(
            f"[DComView] {'Capturing' if self._capturing else 'Battle format:'} "
            f"{self.battle_format}")
        self._transport_warning = self._transport_mismatch()
        self._offer_battle_items()

    def _start_turn_link(self, battle_format):
        """A battle with a real Twin: the header exchange here, the turns on
        the battle screen with the adapter kept open."""
        from battle.dcom.twin_battle import TwinBattleLink
        module = runtime_globals.game_modules.get(getattr(self.pet, 'module', ''))
        self.simulator = TwinBattleLink(module, self.pet)
        self.battle_format = battle_format
        self._transport_warning = self._transport_mismatch()
        runtime_globals.game_console.log(
            f"[DComView] Battle with a Twin, as {self.pet.name}: power "
            f"{self.simulator.side.power}, species {self.simulator.side.species}")
        self.minigame_result = 0
        self._start_communication()

    @property
    def _turn_link(self):
        """True while opening a battle fought a turn at a time (the Twin)."""
        return getattr(self.simulator, 'turn_link', False)

    def _start_twin_battle(self):
        """The Twin's header is in: arm the first turn and hand the battle,
        and the adapter, to the battle screen."""
        from battle import twin_live
        link = self.simulator
        transport = twin_live.TwinDComTransport(self.dcom_controller, link,
                                                log=runtime_globals.game_console.log)
        if link.role_changed:
            runtime_globals.game_console.log(
                f"[DComView] The Twin {'answered' if link.opening else 'opened'}: the adapter "
                f"ran the ROM before START's; the one START queued runs once more")
        transport.between_turns()
        live = twin_live.TwinLiveBattle(link.side, getattr(self.pet, 'name', ''),
                                        (link.opponent or {}).get('name') or 'Twin',
                                        transport=transport)
        twin_live.build_payload(self.pet, live, enemy_first=not link.opening)
        runtime_globals.game_console.log(
            f"[DComView] Twin battle: {(link.opponent or {}).get('name')} "
            f"(power {(link.opponent or {}).get('power')}), "
            f"{'we' if link.opening else 'it'} opened")
        # The battle screen keeps the adapter: this view must not close it.
        self.dcom_controller = None
        self.communicating = False
        from utils.scene_utils import change_scene
        change_scene("battle_pvp")

    def _start_event_link(self):
        """An Event with a real Twin: no line to pick, no charge."""
        from battle.dcom.twin_event import TwinEventLink
        from utils.module_utils import get_module
        self.simulator = TwinEventLink(get_module(self.event_module), self.pet)
        self.battle_format = "TWIN"
        self._transport_warning = self._transport_mismatch()
        runtime_globals.game_console.log(
            f"[DComView] Event Communication with a Twin, as {self.pet.name} "
            f"(claims {'L' if self.simulator.claims_l else 'R'})")
        self.minigame_result = 0
        self._start_communication()

    @property
    def _event_link(self):
        """True while linking a pet with a real Twin for an Event."""
        return getattr(self.simulator, 'event_link', False)

    def _twin_pet(self):
        """Whether the pet is a Twin's (a module native to the TWIN line)."""
        return getattr(self.pet, 'module', None) in protocol_constants.native_modules("TWIN")

    def _start_dvice_link(self):
        """A Twin pet's D-VICE link with a real iC: the iC opens, the pet's
        side answers as the Twin does, and the pet receives the Bomb."""
        from battle.dcom.twin_dvice import TwinDviceLink
        module = runtime_globals.game_modules.get(getattr(self.pet, 'module', ''))
        self.simulator = TwinDviceLink(module, self.pet)
        self.battle_format = "IC"
        self.dvice_gift = None
        self._transport_warning = self._transport_mismatch()
        runtime_globals.game_console.log(
            f"[DComView] D-VICE link with an iC, as {self.pet.name}")
        self.minigame_result = 0
        self._start_communication()

    @property
    def _dvice_link(self):
        """True while a Twin pet links with a real iC (D-VICE)."""
        return getattr(self.simulator, 'dvice_link', False)

    # ------------------------------------------------------------------
    # Battle items
    # ------------------------------------------------------------------

    def _wire_items(self):
        """The pet's battle items this line puts on the wire (the iC's
        weapons, packet 3); none while capturing."""
        if self._capturing or self.battle_format != "IC" or not self.pet:
            return []
        from utils import battle_items
        module = runtime_globals.game_modules.get(getattr(self.pet, "module", None))
        return battle_items.wire_items(module, self.pet) if module is not None else []

    def _offer_battle_items(self):
        """Before the charge: the pet's weapons, as before an adventure
        round (owner, 2026-10-17: battle items are chosen before a battle,
        not from the inventory). Nothing to offer goes straight on."""
        rows = self._wire_items()
        if not rows:
            self._start_minigame()
            return
        # The screen offers them, FIGHT under them (_on_battle_item)
        self.phase = "battle_items"
        self.status_label.set_text("Battle items")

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
        """Fight: on to the charge."""
        self.status_label.set_text("")
        self._start_minigame()

    @property
    def _capturing(self):
        """True while recording a line DCom cannot battle yet."""
        return getattr(self.simulator, 'capture_only', False)

    def _transport_mismatch(self):
        """A short line for a format this adapter cannot physically carry.

        The iC's wire is infrared and its signal is two letters; classic
        dmcomm firmware dispatches on one and knows V, X, Y and C only, so
        it refuses the command. Nothing about that looks different from a
        device that is not answering -- the adapter reports no packets
        either way -- so it is worth saying before the sixty seconds run
        down rather than after.

        Returns None when the format needs nothing special, or when the
        adapter has not said what it is: an unknown adapter is not a
        mismatch, and refusing to try one would be worse than letting it
        fail with the note already in the log.
        """
        limits = self.simulator.constants
        if not getattr(limits, 'TRANSPORT_NOTE', None):
            return None
        info = getattr(self.dcom_controller, 'device_info', None) or ''
        if 'dmcomm-original' not in str(info):
            return None
        runtime_globals.game_console.log(
            "[DComView] %s needs %s -- this adapter reports %s"
            % (self.battle_format, limits.TRANSPORT_NOTE, str(info).strip()))
        return "%s needs an infrared adapter; this one is V/X/Y/C only." % (
            self.battle_format,)

    # ------------------------------------------------------------------
    # Charge minigame
    # ------------------------------------------------------------------

    def _start_minigame(self):
        """Play the charge minigame this device line uses, if it has one."""
        name = self.simulator.minigame
        if name == "None":
            # No charge to make: the boost comes from items on these devices.
            self.minigame_result = 0
            self._start_communication()
            return

        self.phase = "minigame"
        self.minigame = MinigameSession(name, self.ui_manager, self.pet)
        if self.start_button:
            self.start_button.visible = False

    def _finish_minigame(self):
        """Take the charge value and move on after a short settle."""
        # The wire decides what the charge means: a raw 0-14 meter on the
        # DM20 line, a 0-3 quality on the DMX one.
        self.minigame_result = self.simulator.charge_value(self.minigame)
        runtime_globals.game_console.log(
            f"[DComView] Charge complete: {self.minigame_result}")
        self.minigame = None
        # A short pause so the last press of a mashed minigame cannot fall
        # through onto whatever is drawn next.
        self._minigame_settle_at = time.time() + 0.5

    # ------------------------------------------------------------------
    # Serial exchange
    # ------------------------------------------------------------------

    def _start_communication(self):
        """Send our packets and start listening for the toy's reply."""
        runtime_globals.game_console.log(
            f"[DComView] ===== {self.battle_format} EXCHANGE =====")
        self.phase = "communicating"
        self.communicating = True
        self.comm_start_time = time.time()
        self.response_packets = []
        self.status_counts = {}
        self.empty_reads = 0
        # The Twin starts an Event unless START starts it from here.
        self.turn = 2 if (self._event_link or self._turn_link) else (
            1 if PacketExchange.cable_opens(self.battle_format) else 2)
        self.simulator.opening = self.turn == 1
        if hasattr(self.simulator, "opener_packets"):
            self.simulator.opener_packets = None        # IcOpener sets it again
        self.enemy_first = self.turn != 1
        self._turn_swapped = False
        self._version_retried = False
        self._device_answered = False
        self._wrong_device = None
        self._last_status_log = time.time()
        self._last_comm_log = time.time()

        #: What the wait says besides its countdown: the adapter mismatch, the
        #: turn-swap advice or what START did. The countdown line used to
        #: overwrite it on the next frame.
        self._wait_notice = getattr(self, '_transport_warning', None) or (
            "Pick EVENT on the Twin, or press START." if self._event_link else
            "Start a battle on the iC." if self._dvice_link else
            self.PREROLLED_WAIT if self._opens_prerolled else None)
        self.status_label.set_text(self._wait_notice or "Waiting for device...")
        self._arm_start_button()

        if not self.pet:
            runtime_globals.game_console.log("[DComView] ERROR: No pet selected!")
            self.status_label.set_text("Error: No pet selected")
            self.communicating = False
            return

        if not self._build_and_send():
            return

        runtime_globals.game_console.log(
            f"[DComView] {COMM_TIMEOUT_SECONDS:.0f}s window open - "
            + ("hold your device to the adapter now!"
               if self.simulator.goes_first or self.turn == protocol_constants.DCOM_TURN_GO_FIRST
               else "press START to begin, or start it on your device"))

    def _build_and_send(self) -> bool:
        """Build this turn's packets and hand them to the adapter.

        The packets depend on the turn: whoever opens the exchange carries
        Order 1, so swapping turns means regenerating, not just resending.
        """
        if self._capturing or self._event_link or self._turn_link or self._dvice_link:
            # A fixed code with nothing of the pet's in it (a capture), or
            # the Twin's Event, battle or D-VICE code (TwinEventLink,
            # TwinBattleLink, TwinDviceLink): its own exchange.
            self.exchange = self.simulator
            self._send_packets()
            return True

        if (self.battle_format == "IC" and self.turn == protocol_constants.DCOM_TURN_GO_FIRST
                and not PacketExchange.cable_opens(self.battle_format)):
            # START opened as an iC: its own fixed ROM (_open_as_ic).
            return self._send_ic_opener()

        if self.turn == protocol_constants.DCOM_TURN_GO_FIRST and self._opens_prerolled:
            # START opened the Xros Mini's line: its fixed ROM (_open_prerolled).
            return self._send_xwm_opener()

        digimon = pet_to_digimon(self.pet, self.battle_format, self.minigame_result)
        self.exchange = PacketExchange(self.battle_format, digimon,
                                       opens=self.turn == 1, peer=False,
                                       simulator=self.simulator)
        self.player_packets = self.exchange._planned
        if not self.player_packets:
            self.status_label.set_text("Error: could not build packets")
            self.communicating = False
            return False
        self._send_packets()
        return True

    def _swap_turn(self):
        """Keep the stock adapter in its supported role after an idle wait."""
        self._turn_swapped = True
        if self._event_link:
            return
        # Stock firmware cannot calculate our final outcome mid-exchange.
        # Keep the role whose reply can be encoded, rather than send a
        # placeholder merely because the peer has not answered yet.
        self._say_while_waiting(self.PREROLLED_WAIT if self._opens_prerolled else
                                'Start battle on the device, then connect it.')

    def _say_while_waiting(self, text):
        """Put *text* on the status line for the rest of the wait: the
        countdown is added to it rather than replacing it."""
        self._wait_notice = text
        self.status_label.set_text(text)

    def _arm_start_button(self):
        """Offer START, ready to be pressed (the screen shows it as its
        first tile, under the cursor: it is the one thing to do there, and
        the sixty-second window runs down while a player hunts for it).
        """
        if not self.start_button:
            return
        self.start_button.set_text("START")
        self.start_button.set_enabled(True)
        self.start_button.visible = True

    def _on_start(self):
        """START pressed: open the exchange, and say that we did.

        The button goes to LOADING and stops accepting input, because a
        turn-1 command can take several seconds to echo and several more to
        complete. Nothing visibly happening is what makes people press again,
        and a second press was never going to help.
        """
        if not self.communicating:
            # The wait is over (timed out, refused, the adapter gone): there
            # is no exchange left to open and the port may be closed.
            return
        if self.start_button:
            self.start_button.set_text("LOADING")
            self.start_button.set_enabled(False)
        runtime_globals.game_sound.play("menu")
        self._open_exchange()

    def _open_exchange(self):
        """Open only when the adapter can send this protocol role without guessing a result."""
        if self._turn_link:
            # We open the battle (flags 11); the Twin answers.
            self.simulator.opening = True
            self._turn_swapped = True
            self._say_while_waiting("Opening the battle - hold the Twin to the adapter")
            self._build_and_send()
            return
        if self._dvice_link:
            # The iC opens a D-VICE link; the Twin only answers.
            self._say_while_waiting("The iC starts the link: start a battle on the iC.")
            return
        if self._event_link:
            # We start the Event: the outcome is rolled now and sent.
            self.simulator.opening = True
            self._turn_swapped = True
            self._say_while_waiting("Starting the Event - hold the Twin to the adapter")
            self._build_and_send()
            runtime_globals.game_console.log(
                f"[DComView] Starting the Event: {self.simulator.planned.outcome}")
            return
        if self._opens_prerolled:
            self._open_prerolled()
            return
        if not PacketExchange.cable_opens(self.battle_format):
            if self.battle_format == "IC" and not self._capturing:
                self._open_as_ic()
                return
            self._say_while_waiting('Start battle on the device. This adapter must answer.')
            return
        if self.turn == protocol_constants.DCOM_TURN_GO_FIRST and \
                self.simulator.opening:
            # Already opened when the wait began (this format's cable opens).
            self._say_while_waiting("Opening the battle - hold your device "
                                    "to the adapter")
            return
        self.turn = protocol_constants.DCOM_TURN_GO_FIRST
        self.simulator.opening = True
        self._turn_swapped = True      # do not let the timer swap us back
        # **We opened, so we strike first.** A DCom battle is presented with
        # the toy attacking first because the toy is normally the one that
        # opens; when it is us, the order follows.
        self.enemy_first = False
        runtime_globals.game_console.log(
            "[DComView] START pressed: opening the exchange ourselves "
            "(turn 1, and Player 1 where the wire has roles)")
        self._say_while_waiting("Opening the battle - hold your device "
                                "to the adapter")
        self._build_and_send()

    def _open_as_ic(self):
        """START on the IC line: open as an iC does, for a device that waits
        to be spoken to -- a Twin in its D-VICE link, which never opens
        (owner, 2026-12-05). The ROM is fixed, its hits rolled now
        (battle.dcom.twin_dvice.IcOpener); the answer is read as any other."""
        if self.turn == protocol_constants.DCOM_TURN_GO_FIRST and self.simulator.opening:
            self._say_while_waiting("Opening as an iC - hold the device to the adapter")
            return
        self.turn = protocol_constants.DCOM_TURN_GO_FIRST
        self.simulator.opening = True
        self._turn_swapped = True
        # We opened, so we strike first.
        self.enemy_first = False
        if self._send_ic_opener():
            self._say_while_waiting("Opening as an iC - a Twin: pick D-VICE and hold it to the adapter")

    def _send_ic_opener(self) -> bool:
        """Build and send the iC opener's ROM (START, or a rebuild once the
        device's version is learnt). False when it cannot be built."""
        from battle.dcom.twin_dvice import IcOpener
        digimon = pet_to_digimon(self.pet, self.battle_format, self.minigame_result)
        try:
            opener = IcOpener(self.simulator, digimon)
        except ValueError as error:
            runtime_globals.game_console.log(f"[DComView] Cannot open as an iC: {error}")
            self._say_while_waiting("Start battle on the device. This adapter must answer.")
            return False
        self.exchange = opener
        self.player_packets = opener.packets
        runtime_globals.game_console.log(
            f"[DComView] Opening as an iC (flags 11); our hits {opener.hits:05b} rolled "
            f"at {opener.rate}% against our own stats (a Twin echoes them; a real iC's power "
            f"takes no part)")
        self._send_packets()
        return True

    #: The wait on a line START opens with a fixed ROM (_opens_prerolled).
    PREROLLED_WAIT = "Start a battle on the device, then connect it. START: the game goes first."

    @property
    def _opens_prerolled(self):
        """True on a line START opens with one fixed ROM, its hits rolled in
        advance: the Xros Mini (XWM.DCOM_OPENS_PREROLLED). The wait itself
        answers, so the adapter listens all the time (XWM.DCOM_TURN)."""
        return (not self._capturing and not (self._event_link or self._turn_link or self._dvice_link)
                and bool(getattr(protocol_constants.get_constants(self.battle_format),
                                 'DCOM_OPENS_PREROLLED', False)))

    def _send_xwm_opener(self) -> bool:
        """Open the Xros Mini's C Battle: one fixed Y1 ROM, our HitMe rolled
        now (battle.sim.exchange.XwmOpener), as the adapter opened in every
        capture. False when it cannot be built."""
        from battle.sim.exchange import XwmOpener
        digimon = pet_to_digimon(self.pet, self.battle_format, self.minigame_result)
        try:
            opener = XwmOpener(self.simulator, digimon)
        except ValueError as error:
            runtime_globals.game_console.log(f"[DComView] Cannot send the XWM DigiROM: {error}")
            return False
        self.exchange = opener
        self.player_packets = opener.packets
        runtime_globals.game_console.log(
            f"[DComView] Sending the XWM DigiROM (Y1); our hits {opener.hits:05b} (HitMe "
            f"{(~opener.hits) & 0x1F:05b}) rolled at {opener.rate}%, our Power against itself "
            f"(the device answers with the inverse; its Power takes no part)")
        self._send_packets()
        return True

    def _open_prerolled(self):
        """START on the Xros Mini's line: open it (Y1, XwmOpener), for a
        device left waiting on its CONNECT screen. The adapter tries about
        every six seconds and is deaf in between, so the player is told to
        leave the device connected. One that opens against it is read too
        (_adopt_device_opening)."""
        waiting = "The game goes first - leave the device connected and waiting"
        if self.turn != protocol_constants.DCOM_TURN_GO_FIRST:
            if not self._send_xwm_opener():
                self._say_while_waiting(self.PREROLLED_WAIT)
                return
            self._turn_swapped = True
            self._take_roles(opened=True)
            runtime_globals.game_console.log(
                "[DComView] START pressed: the game opens (turn 1); the adapter takes "
                "the DigiROM within 3 s and first sends it 5 s after that")
        self._say_while_waiting(waiting)

    def _take_roles(self, opened):
        """Who opened the exchange, *opened* when we did: the opener strikes
        first."""
        self.turn = (protocol_constants.DCOM_TURN_GO_FIRST if opened
                     else protocol_constants.DCOM_TURN_LISTEN)
        self.simulator.opening = opened
        self.enemy_first = not opened

    def _send_packets(self):
        """Send the exchange command with our packets."""
        try:
            command = self.exchange.cable_command()
            runtime_globals.game_console.log(f"[DComView] TX: {command}")
            self.dcom_controller._send_raw(command + '\r')
        except OSError as e:
            # The port went away mid-write. Not an error to abort on: the
            # recovery below reopens it and sends these same packets again.
            self._on_port_lost(e)
        except Exception as e:
            import traceback
            runtime_globals.game_console.log(f"[DComView] Error sending packets: {e}")
            runtime_globals.game_console.log(f"Traceback:\n{traceback.format_exc()}")
            self.status_label.set_text(f"Error: {str(e)}")
            self.communicating = False

    def _check_dcom_response(self) -> bool:
        """Drain the adapter; True once every packet has arrived.

        Everything waiting is read each frame rather than one line per frame:
        a real exchange arrives as a burst, and taking it a frame at a time
        spreads ten packets over ten frames for no reason.
        """
        try:
            port = getattr(self.dcom_controller, 'serial_port', None) if self.dcom_controller else None
            if not port:
                return False

            while port.in_waiting > 0:
                line = port.readline().decode('utf-8', errors='ignore').strip()
                if not line:
                    continue
                if self._consume_line(line):
                    return True
            return False
        except OSError as e:
            # The handle itself is stale -- an unplugged or nudged connector
            # raises this on every frame, for as long as it is held. Report it
            # once and go and get the adapter back instead.
            self._on_port_lost(e)
            return False
        except Exception as e:
            runtime_globals.game_console.log(f"[DComView] Error checking response: {e}")
            return False

    def _on_port_lost(self, error):
        """The adapter stopped answering the OS; start trying to get it back.

        The stale handle is dropped here so Windows can hand the port back
        when the device re-enumerates, and so the poll stops raising. The
        exchange is left running: ``_attempt_reconnect`` reopens the port and
        resends, and the player need never know it happened.
        """
        if self._port_lost:
            return

        self._port_lost = True
        self._port_lost_at = time.time()
        self._next_reconnect_at = self._port_lost_at + RECONNECT_INTERVAL_SECONDS
        runtime_globals.game_console.log(
            f"[DComView] Adapter stopped responding ({error}); reconnecting")

        self._release_port()

        if self.status_label:
            self.status_label.set_text("Reconnecting...")

    def _release_port(self):
        """Drop the adapter's handle, even if pyserial cannot close it.

        A CH340 that vanishes mid-read can make pyserial's close() raise
        before it reaches CloseHandle -- SetCommTimeouts on a dead handle is
        enough to do it. The OS handle then leaks for the life of the
        process, Windows keeps reporting the port as busy, and every
        reconnect fails with the same "access denied" that started all this.
        Closing it by hand is the only way back without restarting the game.
        """
        port = getattr(self.dcom_controller, 'serial_port', None) if self.dcom_controller else None
        try:
            if self.dcom_controller:
                self.dcom_controller.disconnect()
        except Exception:
            pass          # the handle is already unusable, which is the point

        handle = getattr(port, '_port_handle', None)
        if not handle:
            return        # close() got there first, which is the normal case
        try:
            import serial.win32 as win32
            win32.CloseHandle(handle)
            runtime_globals.game_console.log(
                "[DComView] pyserial could not close the port; released the handle by hand")
        except Exception as e:
            runtime_globals.game_console.log(
                f"[DComView] Could not release the port handle: {e}")
        try:
            port._port_handle = None
        except Exception:
            pass

    def _attempt_reconnect(self):
        """Reopen the adapter and resend the exchange, if it is back."""
        now = time.time()
        self._next_reconnect_at = now + RECONNECT_INTERVAL_SECONDS
        self._reconnect_attempts += 1

        remembered = self.dcom_selected_device[0] if self.dcom_selected_device else None

        # Candidates, best first: the port it had, then anything else on the
        # bus, since Windows can hand the adapter a different COM number when
        # it re-enumerates. Opening a port that is not there fails before the
        # two-and-a-half second Arduino reset, so trying the remembered one
        # blind costs nothing and works even when the scan cannot see it yet.
        try:
            devices = self.dcom_controller.find_dcom_devices()
        except Exception as e:
            self._log_reconnect(f"could not enumerate the ports: {e}")
            return

        candidates = []
        if remembered:
            candidates.append((remembered, remembered))
        candidates.extend((p, d) for p, d in devices if p != remembered)

        failures = []
        port = desc = None
        for candidate, label in candidates:
            try:
                if self.dcom_controller.connect(candidate):
                    port, desc = candidate, label
                    break
                failures.append(f"{candidate}: refused")
            except Exception as e:
                failures.append(f"{candidate}: {e}")

        if port is None:
            seen = ", ".join(p for p, _ in devices) or "none"
            self._log_reconnect(
                f"attempt {self._reconnect_attempts}: ports on the bus [{seen}]; "
                + ("; ".join(failures) if failures else "nothing to try"))
            return

        outage = time.time() - self._port_lost_at
        self._port_lost = False
        self.dcom_selected_device = (port, desc)
        runtime_globals.game_console.log(
            f"[DComView] Adapter back on {port} after {outage:.1f}s; resending")

        # Reopening the port resets the Arduino, so the command it was running
        # is gone and the packets have to go out again. The turn has not
        # changed, so they are the same packets.
        self._send_packets()

        # The player spent the outage waiting, not failing to press a button,
        # so the time it ate is given back instead of counted against them.
        self.comm_start_time += outage
        self._reconnect_attempts = 0

        # Reopening resets the adapter, so whatever exchange was in flight is
        # gone -- including one the toy may have finished on its own while we
        # were off the bus. The packets are back on the wire, but the battle
        # has to be started again on the device.
        runtime_globals.game_console.log(
            "[DComView] The exchange was lost with the port; start the battle "
            "on your device again")

    def _log_reconnect(self, message):
        """Report a failed reconnect, at most once every few seconds.

        Quiet enough not to become the flood this whole path exists to stop,
        loud enough that a recovery which never lands says so.
        """
        now = time.time()
        if self._reconnect_attempts > 1 and now - self._last_reconnect_log < 5.0:
            return
        self._last_reconnect_log = now
        runtime_globals.game_console.log(f"[DComView] Reconnect: {message}")

    #: What a CircuitPython prompt says when our command reaches it instead
    #: of the firmware. The adapter drops here if code.py stops -- a crash, a
    #: Ctrl-C during boot -- and then every DigiROM we send is typed at a
    #: Python prompt, which answers with a SyntaxError and nothing else.
    #: Without this the symptom is a silent minute and "No response from the
    #: adapter", which points at the toy rather than at the adapter.
    REPL_MARKERS = (">>>", "Traceback (most recent call last)",
                    'File "<stdin>"', "SyntaxError:", "NameError:")

    @classmethod
    def _looks_like_repl(cls, line: str) -> bool:
        stripped = line.strip()
        return any(stripped.startswith(marker) or marker in stripped
                   for marker in cls.REPL_MARKERS)

    #: What an adapter says when it **refused the command itself** -- as
    #: opposed to accepting it and finding nothing on the line. The two look
    #: identical from here otherwise: no packets either way.
    #:
    #: `dmcomm.ino` deactivates a command whose signal letter it does not
    #: know, silently, with no error and no transmission -- it knows V, X, Y
    #: and C -- and then prints `(paused)` because it has nothing to run. A
    #: Pico Terminal says `CommandError('incomplete: ')` instead.
    #: `utilities/claude/dcom_middleman.py` measured both and carries the
    #: same list; this is the game learning what that tool already knew.
    #:
    #: **An IC command on classic firmware lands here**, which is the whole
    #: reason it is worth detecting: the wire is infrared and its signal is
    #: two letters, so a prong adapter refuses it -- and the player watched
    #: sixty seconds of "No response from the adapter" for a command that
    #: was never going to be sent.
    REFUSAL_MARKERS = ("(paused)", "commanderror", "syntaxerror", "invalid")

    @classmethod
    def _looks_like_refusal(cls, line: str) -> bool:
        lowered = line.strip().lower()
        return any(marker in lowered for marker in cls.REFUSAL_MARKERS)

    def _consume_line(self, line: str) -> bool:
        """Handle one line from the adapter; True when the exchange is done."""
        if self._looks_like_repl(line):
            if not self._repl_seen:
                self._repl_seen = True
                runtime_globals.game_console.log(
                    "[DComView] The adapter answered as a Python prompt, not "
                    "as firmware: it has dropped to the CircuitPython REPL. "
                    "Reset it (Ctrl-D at the prompt, or unplug and replug) so "
                    "code.py runs again -- nothing will answer until it does.")
            runtime_globals.game_console.log(f"[DComView] RX: {line}")
            return False

        # Checked before the status codes, and before the packet scan: a
        # refusal carries no packets and never will, so waiting out the
        # window teaches nothing. It is reported once and the phase ends.
        if self._looks_like_refusal(line):
            runtime_globals.game_console.log(f"[DComView] RX: {line}")
            if not self._refused:
                self._refused = True
                note = getattr(self.simulator.constants, 'TRANSPORT_NOTE', None)
                runtime_globals.game_console.log(
                    "[DComView] ===== THE ADAPTER REFUSED THE COMMAND ====="
                    "\n[DComView] It answered %r, which is what firmware says "
                    "when it does not recognise what it was given -- it never "
                    "drove the line, so no device could have answered. %s"
                    % (line.strip(),
                       ("%s needs %s" % (self.battle_format, note)) if note
                       else "Check that this adapter's firmware carries "
                            "%s." % self.battle_format))
            return False

        status = describe_status(line)
        if status:
            # These arrive several times a second for as long as nothing is
            # connected, so they are tallied and only logged occasionally.
            code, explanation = status
            count, _ = self.status_counts.get(code, (0, explanation))
            self.status_counts[code] = (count + 1, explanation)
            if time.time() - self._last_status_log > 2.0:
                runtime_globals.game_console.log(
                    f"[DComView] DCom status: {line} -> {explanation} "
                    f"({count + 1} so far)")
                self._last_status_log = time.time()
            return False

        runtime_globals.game_console.log(f"[DComView] RX: {line}")

        # Data got through, so whatever the adapter reported up to now was
        # just the wait, not a fault worth telling the player about.
        self.status_counts.clear()

        if self._capturing:
            self._record_capture(line)
            return False

        if self._turn_link or self._dvice_link:
            read = self.simulator.take(line)
            if isinstance(read, dict):
                self._device_answered = True
                return True
            self._check_other_device(line)
            return False

        if self._event_link:
            if self.simulator.take(line):
                self._device_answered = True
                return True
            self._check_other_device(line)
            if self.simulator.exchanges:
                runtime_globals.game_console.log(
                    "[DComView] Not a Twin Event: " + " ".join(self.simulator.exchanges[-1][:4]))
            return False

        # ONE LINE IS ONE EXCHANGE ATTEMPT. The adapter prints a whole
        # attempt and ends it with a newline, so a line that carries fewer
        # packets than the format needs is a failed attempt, not the first
        # part of a good one. Accumulating across lines turned six failed
        # attempts -- each one packet long -- into "six packets received",
        # six copies of the same packet that then failed validation.
        expected = self.simulator.expected_packet_count
        received = []
        aborted = False
        for hex_data in self.simulator.response_pattern().findall(line):
            if hex_data.upper() == 'FF00':
                # Not a terminator: the device sends this to abort, having
                # objected to something we sent it.
                aborted = True
                runtime_globals.game_console.log(
                    "[DComView] Device sent FF00 - it rejected the exchange")
                continue
            if hex_data.upper() == EMPTY_PACKET:
                # A read that came back empty; the device sent nothing, so
                # counting it as data would only fail validation later.
                self.empty_reads += 1
                runtime_globals.game_console.log(
                    f"[DComView] empty read (ignored, {self.empty_reads} so far)")
                continue
            received.append(hex_data)

        if not received:
            return False

        # The device is talking to us, whatever else is wrong.
        self._device_answered = True

        if len(received) == expected and not aborted:
            sent = re.findall(r's:([0-9A-Fa-f]{%d})(?![0-9A-Fa-f])' % self.simulator.packet_hex_length, line)
            if len(sent) != expected:
                self.status_label.set_text('Incomplete adapter transcript. Retry the connection.')
                return False
            self.player_packets = [bytes.fromhex(p) for p in sent]
            self.response_packets = received
            if self._opens_prerolled:
                # The line says who opened: the adapter runs the ROM it has
                # until it takes START's, so a device can still open then.
                self._take_roles(opened=line.find('s:') < line.find('r:'))
            runtime_globals.game_console.log(
                f"[DComView] ===== ALL {expected} PACKETS RECEIVED =====")
            runtime_globals.game_console.log(
                f"[DComView] {' '.join(self.response_packets)}")
            return True

        if not aborted and len(received) == expected - 1 and self._adopt_device_opening(line):
            return True

        runtime_globals.game_console.log(
            f"[DComView] Exchange {'refused' if aborted else 'stopped'} after "
            f"{len(received)}/{expected} packet(s): {' '.join(received)}")
        if aborted:
            self.status_label.set_text("Device refused the battle. Retrying...")
        if self._check_other_device(line):
            return False
        self._learn_from_partial(received)
        return False

    def _adopt_device_opening(self, line) -> bool:
        """Our Xros Mini ROM met a device that opened first (one packet
        late, XwmOpener.device_opened): the battle it played is the one
        read, the device opening and striking first. False for any other
        line, which stays a failed attempt."""
        read = getattr(self.exchange, 'device_opened', None)
        heard = read(line) if read else None
        if not heard:
            return False
        theirs, ours = heard
        self._take_roles(opened=False)
        self.player_packets = ours
        self.response_packets = theirs
        runtime_globals.game_console.log(
            "[DComView] ===== THE DEVICE OPENED: its packet 1 came before ours =====")
        runtime_globals.game_console.log(
            f"[DComView] Device {' '.join(theirs)} (packet 1 {theirs[0]} rebuilt from its "
            f"Power and check); our answer {' '.join(p.hex().upper() for p in ours)} (its "
            f"HitMe inverted: the device ignores the bits we sent, "
            f"{self.exchange.packets[3].hex().upper()})")
        return True

    #: The Twin's battle header is 4 packets, its Event 20; the iC's battle 5
    TWIN_PACKETS = (4, 20)

    def _other_device(self, line):
        """The IC line and the Twin's share the iC's signal, so a device of
        the other line answers and is heard. The two never battle each other
        (a Twin links with an iC only from its D-VICE menu, as an iC): the
        player is told which device answered rather than left waiting
        (owner, 2026-12-05: "better to get an error than a broken
        animation"). Returns the player's message, or None."""
        from battle.dcom.twin_battle import packets_in
        from battle.sim import twin_wire
        theirs, _ours = packets_in(line)
        if not theirs:
            return None
        is_twin = (len(theirs) in self.TWIN_PACKETS
                   and twin_wire.parse_header(theirs[:twin_wire.HEADER_PACKETS]) is not None)
        if self._turn_link or self._event_link:
            if len(theirs) == protocol_constants.IC.PACKET_COUNT and not is_twin:
                if self._twin_pet():
                    # Owner, 2026-12-06: a Twin pet on the TWIN line against a
                    # Burst failed on both; its link with an iC is the IC line's.
                    return ("That is an iC-series Digivice. A Twin links with it on the IC line "
                            "(D-VICE): pick IC, then start the battle on the iC.")
                return "That is an iC-series Digivice, not a Twin: pick IC to battle it."
        elif self.battle_format == "IC" and is_twin:
            return "That is a Digimon Twin: pick TWIN to battle it."
        return None

    def _check_other_device(self, line):
        """Note a device of the other line (see _other_device); the wait
        ends on the next frame. True when one answered."""
        if self._wrong_device:
            return True
        message = self._other_device(line)
        if message:
            self._wrong_device = message
            self._device_answered = True
            runtime_globals.game_console.log(f"[DComView] Another line's device answered: {message}")
        return bool(message)

    def _record_capture(self, line):
        """Keep one exchange of a line DCom can only record, and listen on.

        The adapter answers every exchange the device starts, so each
        battle or event run on the toy is another capture. Each one keeps
        the window open for the next.
        """
        report = self.simulator.record(line)
        if not report:
            return
        self._device_answered = True
        for entry in report:
            runtime_globals.game_console.log(f"[DComCapture] {entry}")
        runtime_globals.game_sound.play("menu")
        self.comm_start_time = time.time()

    def _learn_from_partial(self, received):
        """Use a broken-off exchange to correct what we are sending.

        The device announces its own version in its first packet. If ours
        says something else it can simply stop answering, which looks exactly
        like a dead connection -- so the version it told us is adopted and
        the packets rebuilt. It retries every few seconds, so the corrected
        reply is waiting for the next attempt.
        """
        if not received:
            return

        # Outcome data from an earlier attempt must never determine the next
        # exchange. Only compatibility version negotiation survives a retry.
        if is_oem_pet(self.pet, self.battle_format):
            return

        if self._version_retried:
            return
        try:
            theirs = self.simulator.peek_version(received[0])
        except Exception as exc:
            runtime_globals.game_console.log(f"[DComView] Could not read their version: {exc}")
            return
        if theirs is None or theirs == self.simulator.sent_version:
            return

        self._version_retried = True
        runtime_globals.game_console.log(
            f"[DComView] Device reports version {theirs}, we sent "
            f"{self.simulator.sent_version}; matching it and retrying")
        self.simulator.force_version = theirs
        self._build_and_send()

    def _connection_diagnosis(self) -> str:
        """The adapter's own account of why nothing arrived."""
        if self._port_lost:
            return "Adapter disconnected - check the USB cable."
        if self._repl_seen:
            return ("Adapter is at the CircuitPython REPL - reset it so "
                    "code.py runs.")
        if self._refused:
            if getattr(self.simulator.constants, 'TRANSPORT_NOTE', None):
                return ("This adapter cannot send %s - it needs infrared "
                        "firmware." % self.battle_format)
            return "Adapter refused the %s command." % self.battle_format
        if not self.status_counts:
            return "No response from the adapter."
        # The code it reported most is the one describing the connection.
        _, explanation = max(self.status_counts.values(), key=lambda entry: entry[0])
        return explanation

    def _update_dcom_communication(self):
        """Update loop for DCom communication phase."""
        current_time = time.time()

        # Nothing else can run while the adapter is off the bus: the poll
        # would only raise again, and swapping the turn or timing out would
        # blame the player for a cable.
        if self._port_lost:
            lost_for = current_time - self._port_lost_at
            if lost_for >= RECONNECT_WINDOW_SECONDS:
                runtime_globals.game_console.log(
                    "[DComView] ===== ADAPTER DID NOT COME BACK =====")
                self.status_label.set_text("Adapter disconnected - check the cable")
                self.communicating = False
                return
            if current_time >= self._next_reconnect_at:
                self._attempt_reconnect()
            if self._port_lost:
                self.status_label.set_text(
                    f"Reconnecting... ({int(RECONNECT_WINDOW_SECONDS - lost_for)}s)")
                return
            # Reopening cost a couple of seconds of wall clock, and the window
            # was moved to match, so both are re-read.
            current_time = time.time()

        elapsed = current_time - self.comm_start_time

        if current_time - self._last_comm_log >= 5.0:
            runtime_globals.game_console.log(
                f"[DComView] Still listening... {elapsed:.1f}s, "
                f"{len(self.response_packets)} packet(s), "
                f"adapter says: {self._connection_diagnosis()}")
            self._last_comm_log = current_time

        # A refused command is finished, not pending. Sitting out the rest
        # of the window would only repeat a diagnosis already made.
        if self._refused:
            runtime_globals.game_console.log(
                "[DComView] ===== ENDING: THE ADAPTER WILL NOT SEND THIS =====")
            self.status_label.set_text(self._connection_diagnosis())
            self.communicating = False
            if self.dcom_controller:
                self.dcom_controller.disconnect()
            return

        # A device of the other line answered: waiting on cannot help.
        if self._wrong_device:
            runtime_globals.game_console.log(
                "[DComView] ===== ENDING: A DEVICE OF ANOTHER LINE ANSWERED =====")
            self.status_label.set_text(self._wrong_device)
            self._stop_adapter()
            return

        if elapsed >= COMM_TIMEOUT_SECONDS:
            runtime_globals.game_console.log("[DComView] ===== EXCHANGE TIMED OUT =====")
            runtime_globals.game_console.log(
                f"[DComView] {len(self.response_packets)} packet(s), "
                f"{self.empty_reads} empty read(s) before timeout")
            for code, (count, explanation) in sorted(self.status_counts.items()):
                runtime_globals.game_console.log(
                    f"[DComView]   {code}: {count}x - {explanation}")
            if self._capturing and self.simulator.captures:
                self.status_label.set_text(
                    f"Recorded {len(self.simulator.captures)} exchange(s) - "
                    "they are in the log.")
            else:
                self.status_label.set_text(self._connection_diagnosis())
            self.communicating = False
            if self.dcom_controller:
                self.dcom_controller.disconnect()
            return

        # The adapter reports a failed read several times a second for as
        # long as nothing is connected, and those reports are perfectly
        # normal while the player is still walking over to press the button.
        # So the wait says only that it is waiting; the codes become a
        # diagnosis at the timeout, when nothing did arrive.
        remaining = int(COMM_TIMEOUT_SECONDS - elapsed)
        # Nothing at all half way through: the toy may be waiting to be
        # spoken to rather than opening the exchange itself. Try it the other
        # way round before giving up -- but only in silence. Once the device
        # has answered, the turn is evidently right and swapping it would
        # abandon an exchange that is part way through.
        if (not self._turn_swapped and not self._device_answered
                and elapsed >= TURN_SWAP_SECONDS):
            self._swap_turn()

        if self._capturing and self.simulator.captures:
            self.status_label.set_text(
                f"Recorded {len(self.simulator.captures)} - run another on "
                f"the device ({remaining}s)")
        elif getattr(self, '_wait_notice', None):
            self.status_label.set_text(f"{self._wait_notice} ({remaining}s)")
        else:
            self.status_label.set_text(f"Waiting for device... ({remaining}s)")

        if self._check_dcom_response():
            self.communicating = False
            self._process_battle_result()

    # ------------------------------------------------------------------
    # Result
    # ------------------------------------------------------------------

    def _finish_event(self):
        """The Twin's Event is in: carry it out on the pet and let the Event
        view play it."""
        from utils import event_communication as events
        from utils.module_utils import get_module
        link = self.simulator
        module = get_module(self.event_module)
        events.apply(link.result, [self.pet], module, log=runtime_globals.game_console.log)
        twin = link.twin or {}
        if link.role_changed:
            runtime_globals.game_console.log(
                f"[DComView] The Twin {'answered' if link.opening else 'started'}: the adapter "
                f"ran the ROM before START's; the one START queued runs once more")
        runtime_globals.game_console.log(
            f"[DComView] Event with a Twin {'L' if twin.get('device_l') else 'R'} "
            f"(species {twin.get('species')}, {'we' if link.opening else 'it'} started): "
            f"{link.result.outcome} {link.result.items if link.result.outcome == 'item' else ''}")
        self._cleanup_dcom()
        self.change_view("event_communication", module_name=self.event_module,
                         link=(self.pet, link.result, bool(twin.get("device_l"))))

    def _finish_dvice(self):
        """The iC's exchange is in: the pet receives the D-VICE link's gift,
        and the Twin's screen plays what it plays, the Event's Bomb and
        nothing else (owner, 2026-12-05: "exactly the bomb animation from the
        event communication"): the EVENT view, from its show."""
        link = self.simulator
        gift = link.give(log=runtime_globals.game_console.log)
        runtime_globals.game_console.log(
            f"[DComView] D-VICE link with {link.describe_ic()}: "
            f"{self.pet.name} received {gift or 'nothing'}")
        self._cleanup_dcom()
        self.dvice_gift = gift
        if not gift:
            # The screen stays and says why; BACK leaves.
            self.phase = "dvice_done"
            self.status_label.set_text("D-VICE: linked, but this Digimon's module has no Bomb.")
            return
        from utils.event_communication import EventResult
        self.change_view("event_communication", module_name=getattr(self.pet, "module", None),
                         link=(self.pet, EventResult(outcome="item", items=(gift,)), False), dvice=True)

    def _process_battle_result(self):
        """Turn the exchange into battle data and open the battle scene."""
        if self._event_link:
            self._finish_event()
            return
        if self._dvice_link:
            self._finish_dvice()
            return
        if self._turn_link:
            self._start_twin_battle()
            return
        runtime_globals.game_console.log("[DComView] ===== PROCESSING DCOM BATTLE RESULT =====")

        try:
            pet = self.pet
            player_digimon = pet_to_digimon(pet, self.battle_format, self.minigame_result)

            opponent = self.simulator.parse_opponent(self.response_packets, player_digimon)
            if not opponent:
                self.status_label.set_text("ERROR: corrupt data from device")
                if self.dcom_controller:
                    self.dcom_controller.disconnect()
                return

            exchange = PacketExchange.from_transcript(
                self.battle_format, player_digimon, self.player_packets,
                self.response_packets, simulator=self.simulator)
            result = exchange.result()
            if not result:
                raise Exception("Battle result is None")

            runtime_globals.game_console.log(
                f"[DComView] Winner={result.winner}, {len(result.battle_log)} turn(s)")
            self.simulator.log_battle(result)

            self._create_dcom_pvp_data(pet, opponent, result)
            if self.battle_format == "IC":
                # The weapon sent in this battle is used up with it.
                from utils import battle_items
                battle_items.count_down(getattr(pet, "module", ""))

            self.dcom_controller.disconnect()

            runtime_globals.game_console.log("[DComView] Transitioning to PvP battle scene...")
            from utils.scene_utils import change_scene
            change_scene("battle_pvp")

        except Exception as e:
            import traceback
            runtime_globals.game_console.log(f"[DComView] Error processing battle result: {e}")
            runtime_globals.game_console.log(f"[DComView] Traceback: {traceback.format_exc()}")
            self.status_label.set_text(f"Error: {str(e)[:50]}")
            if self.dcom_controller:
                self.dcom_controller.disconnect()

    def _create_dcom_pvp_data(self, my_pet, opponent, battle_result):
        """Hand the finished exchange to the battle scene.

        **This was a third copy of `pvp_payload.build`** and had drifted from
        it in the two ways that decide how the opponent's shots are drawn: it
        crossed `shot1`/`shot2` the wrong way into `atk_main`/`atk_alt`, and
        it gave the opponent the PLAYER's module instead of the one
        reproducing the device -- so a real Digimon Mini fought from a
        Pendulum Colour save drew Colour shots from the global library. It
        also never set `attack_sprite_module`, and dropped `atk_alt_2`, which
        is a DMX critical's own sprite.

        The DCom cable is the only pipe that came through here, so those bugs
        were invisible to the WiFiCom path, which has always called `build`.
        """
        from battle.dcom import pvp_payload

        pvp_payload.build(
            my_pet, opponent, battle_result, self.battle_format, self.simulator,
            minigame_result=self.minigame_result,
            is_dcom_mode=True, enemy_first=self.enemy_first)
        runtime_globals.game_console.log("[DComView] PvP battle data created")

    # ------------------------------------------------------------------
    # View lifecycle
    # ------------------------------------------------------------------

    def _on_minigame_cancel(self):
        """Backing out of the charge returns to picking a pet.

        The charge is played after the line has been chosen, so cancelling it
        is "not this battle" rather than "not any battle" -- and dropping the
        player at the main menu makes them walk the whole flow again. It used
        to call `_on_cancel`, which leaves the connection screen entirely.
        """
        runtime_globals.game_sound.play("cancel")
        self.minigame = None
        self._cleanup_dcom()
        self.change_view("pet_selection", is_dcom_mode=True)

    def _on_cancel(self):
        """Cancel button clicked."""
        runtime_globals.game_sound.play("cancel")
        self._cleanup_dcom()
        self._leave()

    def _leave(self):
        """Back where the connection was opened from."""
        if self.event_module:
            self.change_view("event", module_name=self.event_module)
        else:
            self.change_view("main_menu", initial_submenu="local_battle")

    def _stop_adapter(self):
        """End the wait on this screen: the adapter paused (it goes on
        running its last ROM once the port shuts) and let go."""
        self.communicating = False
        if self.dcom_controller:
            try:
                from battle.dcom.twin_battle import PAUSE
                self.dcom_controller._send_raw(PAUSE + '\r')
            except Exception:
                pass
            try:
                self.dcom_controller.disconnect()
            except Exception:
                pass

    def _cleanup_dcom(self):
        """Cleanup DCom resources."""
        self.communicating = False
        if self.dcom_controller:
            if self._event_link or self._turn_link or self._dvice_link:
                # The adapter goes on running its last ROM, or one still
                # queued, after the port shuts: pause it, or a Twin Event
                # starter keeps offering the Twin an Event the pet never gets.
                try:
                    from battle.dcom.twin_battle import PAUSE
                    self.dcom_controller._send_raw(PAUSE + '\r')
                except Exception:
                    pass
            try:
                self.dcom_controller.disconnect()
            except Exception:
                pass
            self.dcom_controller = None

    def update(self):
        """Update the view."""
        if self.abort:
            self.abort = False
            self._leave()
            return

        if self._minigame_settle_at:
            if time.time() >= self._minigame_settle_at:
                self._minigame_settle_at = 0
                self._start_communication()
            return

        if self.phase == "minigame" and self.minigame:
            self.minigame.update()
            if self.minigame.finished:
                self._finish_minigame()
            return

        if self.phase == "communicating" and self.communicating:
            self._update_dcom_communication()
        if (self.phase == "communicating" and not self.communicating
                and self.start_button and self.start_button.visible):
            # The wait is over (timed out, refused, the adapter gone, an
            # error): START has nothing left to open.
            self.start_button.visible = False

    def draw(self, surface):
        """Draw view-specific elements."""
        if self.phase == "minigame" and self.minigame:
            self.minigame.draw(surface)

    def handle_event(self, event):
        """Handle input events."""
        if not isinstance(event, tuple) or len(event) != 2:
            return
        event_type, _ = event

        if self.phase == "minigame" and self.minigame:
            if event_type == "B":  # B cancels (no input sends "ESC"); X commits the charge
                runtime_globals.game_console.log("[DComView] Minigame cancelled")
                self._on_minigame_cancel()
                return True
            return self.minigame.handle_event(event)

        # **A as well as START.** START is the natural name for "open the
        # battle", but A is this game's confirm button everywhere else, and
        # reaching for it first is the obvious mistake to make -- so it is
        # not a mistake.
        # The keypress still works -- some players will reach for it, and it
        # goes through the same handler so the button changes to LOADING
        # whichever way it was triggered.
        if event_type in ("START", "A") and self.communicating:
            if not (self.start_button and not self.start_button.enabled):
                self._on_start()
            return True

        if event_type == "B":
            self._on_cancel()
            return True
        return False

    def cleanup(self):
        """Cleanup when view is destroyed."""
        self._cleanup_dcom()
        runtime_globals.game_console.log("[DComView] Cleanup complete")
