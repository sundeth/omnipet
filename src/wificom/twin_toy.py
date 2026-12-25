"""Omnipet as a Digimon Twin for WiFi-Com's DigiROMs (2026-11-20).

``executor.play`` answers one ROM as one whole battle, which is every other
line. A Twin battle is a header and then a round at a time (the owner: "it
should work like the real device, exchange the header and then go on
exchanging the rounds"), so one ``TwinToy`` keeps a battle across the ROMs
the app sends, and answers each as the Twin would:

    the header ROM   four packets; turn 1 (the app opens): we answer with our
                     header, flags 00; turn 2 (the app listens): we open with
                     flags 11
    a round ROM      one packet; we answer, or open, with this round's shot
                     (``set_shot``, from the round's charge) and, opening, our
                     rolled hit

The role is the header's: a round ROM on the other turn is refused, as a
Twin would not answer it. The wire and its rules are ``battle.sim.twin_wire``;
the adapter's operators (``^``, ``@``) are worked out by
``digirom.resolve_packet`` as for every line. ``s:`` is the app's packet and
``r:`` ours, as ``executor`` prints them.
"""

from battle.sim import protocol_constants, twin_wire
from wificom import digirom as digirom_module
from wificom.digirom import DigiROM
from wificom.executor import format_result

TURN_1 = protocol_constants.DCOM_TURN_GO_FIRST
TURN_2 = protocol_constants.DCOM_TURN_LISTEN


class TwinPlayed:
    """One ROM played: what the adapter prints, and what it settled."""

    def __init__(self, rom, entries=(), timed_out=True, refused=None, header=None, turn=None):
        self.rom = rom
        self.entries = list(entries)
        self.timed_out = timed_out
        self.refused = refused
        #: The app's header, read, when this ROM was the header.
        self.header = header
        #: The ``twin_wire.Turn`` this ROM settled, when it was a round.
        self.turn = turn
        self.result = format_result(self.entries, timed_out=timed_out)
        if isinstance(rom, DigiROM):
            rom.result = self.result


class TwinToy:
    """One battle, our ``twin_wire.TwinSide`` against the app's ROMs."""

    def __init__(self, side):
        self.side = side
        self.phase = "header"
        self.turn_of_rom = None
        self.shot = twin_wire.SINGLE

    @property
    def finished(self):
        return self.side.finished

    @property
    def winner(self):
        return self.side.winner

    def set_shot(self, shot):
        """The round's charge is over: *shot* 0-3 is our next round's."""
        self.shot = max(twin_wire.SINGLE, min(twin_wire.HYPER, int(shot)))

    def fits(self, rom):
        """Why *rom* is not the next ROM of this battle, or None."""
        if not isinstance(rom, DigiROM):
            return "not a DigiROM"
        if rom.signal_type != protocol_constants.TWIN.DCOM_OP:
            return "the %s signal, and the Twin is on %s" % (rom.signal_type,
                                                              protocol_constants.TWIN.DCOM_OP)
        if rom.turn not in (TURN_1, TURN_2):
            return "turn %d only listens" % rom.turn
        if rom.packet_hex_length != 4:
            return "packets of %s digits, and the Twin sends 4" % (rom.packet_hex_length or "mixed")
        if self.finished:
            return "the battle is over"
        if self.phase == "header":
            if len(rom) != twin_wire.HEADER_PACKETS:
                return "%d packets, and a Twin battle's header is 4" % len(rom)
            return None
        if len(rom) != 1:
            return "%d packets, and a round is 1" % len(rom)
        if rom.turn != self.turn_of_rom:
            return "turn %d, and this battle's rounds are turn %d" % (rom.turn, self.turn_of_rom)
        return None

    def play(self, rom):
        problem = self.fits(rom)
        if problem:
            return TwinPlayed(rom, refused=problem)
        if self.phase == "header":
            return self._header(rom)
        return self._round(rom)

    def _exchange(self, rom, ours):
        """Play the ROM's packets against *ours* (a list), in the ROM's order.
        Returns (entries, theirs, timed_out)."""
        state = digirom_module.AdapterState()
        entries, theirs = [], []
        we_open = rom.turn == TURN_2
        queue = list(ours)

        def answer():
            if not queue:
                return False
            packet = queue.pop(0)
            entries.append(("r", packet))
            state.last_received = bytes.fromhex(packet)
            return True

        if we_open:
            answer()
        for template in rom.packets:
            packet = digirom_module.resolve_packet(rom.signal_type, template, state)
            if packet is None:
                entries.append(("s", "?"))
                return entries, theirs, True
            entries.append(("s", packet))
            theirs.append(packet.upper())
            if not we_open and not answer():
                return entries, theirs, True
        # Turn 2 listens once more after its last packet, and we have nothing
        # left to say (every turn-2 capture ends on "t").
        return entries, theirs, we_open

    def _header(self, rom):
        self.side.opens = rom.turn == TURN_2
        entries, theirs, timed_out = self._exchange(rom, self.side.header())
        read = self.side.take_header(theirs)
        if read is None:
            return TwinPlayed(rom, entries, True, refused="the header does not check")
        self.phase = "rounds"
        self.turn_of_rom = rom.turn
        return TwinPlayed(rom, entries, timed_out, header=read)

    def _round(self, rom):
        ours = self.side.turn(self.shot)
        entries, theirs, timed_out = self._exchange(rom, [ours])
        turn = self.side.take_turn(theirs[0], our_packet=ours) if theirs else None
        self.shot = twin_wire.SINGLE
        return TwinPlayed(rom, entries, timed_out if turn else True, turn=turn)
