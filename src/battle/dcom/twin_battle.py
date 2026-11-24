"""
TwinBattleLink - a battle with a real Digimon Twin over infrared, through a
DCom adapter (dmcomm-python on a WiFiCom or a Pico; dmcomm's ``IC`` signal).

The wire and its rules are ``battle.sim.twin_wire``; this is the adapter's
half. A Twin battle is not one exchange: the two sides swap a four-packet
header, then one packet each a turn, every turn charged first (the official
manual: "after turn 1 ... they power up again"; the devices wait for each
other). So the link runs one DigiROM after another on the same adapter:

    the header   ``IC2-<our four>`` answering a Twin that opened, or
                 ``IC1-<our four>`` opening (flags 11)
    each turn    ``IC2-<our turn>`` / ``IC1-<our turn>``: the shot this
                 turn's charge chose (``set_shot``), with our rolled hit
                 when we opened

and reads each adapter line (``take``) into the header or a turn. A turn ROM
is ready before the charge ends: it carries a Single, which is what no
presses give, and a charge re-arms it. wificom runs a ROM on a five-second
cycle, so a new one takes effect within that; the Twin waits for its answer.
The same packet heard again on the next cycle is the Twin resending that
turn (capture 514), and is not a second turn.

The battle power our header sends is ``twin_wire.battle_power(pet)`` (the
species' base and its Strength arrows; 2026-11-24, from every capture).
"""

import re
import time

from battle.sim import protocol_constants, twin_wire

_PACKETS = re.compile(r'([rs]):([0-9A-Fa-f]{4})(?![0-9A-Fa-f])')


def packets_in(line):
    """The adapter line's packets: (theirs, ours) in the order each came."""
    theirs, ours = [], []
    for kind, packet in _PACKETS.findall(line or ""):
        (theirs if kind == "r" else ours).append(packet.upper())
    return theirs, ours


class TwinBattleLink:
    """One pet's battle with a real Twin over a DCom adapter."""

    #: Read by DComView: a battle run turn by turn on one adapter.
    turn_link = True
    event_link = False
    capture_only = False
    #: The Twin's charge, before every turn.
    minigame = "Command"
    goes_first = False
    packet_hex_length = 4

    def __init__(self, module, pet, power=None, rng=None, clock=time.monotonic):
        from battle.dcom import twin_event
        from utils import event_communication as events

        self.module = module
        self.pet = pet
        self.clock = clock
        self.constants = protocol_constants.TWIN
        claims_l = (twin_event.is_l(module, events.device_version(pet, module))
                    if module is not None else False)
        if power is None:
            power = twin_wire.battle_power(pet)
        self.side = twin_wire.TwinSide(twin_wire.species_number(getattr(pet, "name", "")),
                                       claims_l, power, getattr(pet, "attribute", "") or "",
                                       rng=rng)
        self.phase = "header"
        self.shot = twin_wire.SINGLE
        self._armed = None
        self.exchanges = []

    # -- DComView's side
    @property
    def opening(self):
        return self.side.opens

    @opening.setter
    def opening(self, value):
        if self.phase == "header":
            self.side.opens = bool(value)

    @property
    def expected_packet_count(self):
        return twin_wire.HEADER_PACKETS if self.phase == "header" else 1

    def response_pattern(self):
        return _PACKETS

    def charge_value(self, session):
        return 0

    def peek_version(self, packet_hex):
        return None

    @property
    def finished(self):
        return self.side.finished

    @property
    def winner(self):
        return self.side.winner

    @property
    def opponent(self):
        """The Twin's header as read (species, name, attribute, power, L)."""
        return self.side.theirs

    def set_shot(self, shot):
        """This turn's charge is over: *shot* 0-3 goes on the next turn ROM."""
        self.shot = max(twin_wire.SINGLE, min(twin_wire.HYPER, int(shot)))
        self._armed = None

    def _turn_packet(self):
        # The opener rolls once a turn: keep the packet until the turn is in.
        if self._armed is None:
            self._armed = self.side.turn(self.shot)
        return self._armed

    def cable_command(self):
        op = "IC%d" % (protocol_constants.DCOM_TURN_GO_FIRST if self.opening
                       else protocol_constants.DCOM_TURN_LISTEN)
        packets = self.side.header() if self.phase == "header" else [self._turn_packet()]
        return "%s-%s" % (op, "-".join(packets))

    def take(self, line, now=None):
        """One adapter line. Returns the Twin's header once it is in, a
        ``twin_wire.Turn`` for each turn, else None (a line without the
        Twin's packets, one that does not check, or a resend)."""
        theirs, ours = packets_in(line)
        if not theirs:
            return None
        self.exchanges.append((theirs, ours))
        if self.phase == "header":
            read = self.side.take_header(theirs[:twin_wire.HEADER_PACKETS])
            if read is None:
                return None
            self.phase = "turns"
            return read
        turn = self.side.take_turn(theirs[0], now=self.clock() if now is None else now,
                                   our_packet=ours[0] if ours else self._armed)
        if turn is not None:
            # The next turn starts from no presses until its charge is over.
            self.shot = twin_wire.SINGLE
            self._armed = None
        return turn
