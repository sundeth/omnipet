"""
The Twin's D-VICE link with a Digivice iC, through a DCom adapter (dmcomm's
iC signal, ``IC``), from both ends: TwinDviceLink, a Twin pet answering a real
iC; IcOpener, an iC-line pet opening for a real Twin. Over WiFiCom a Twin pet
answers the same way (DviceToy); local Versus stays a normal battle (owner,
2026-12-05: one screen playing the Bomb while the other is hit "will look
really strange").

The Twin's only link with an iC (TWIN_RESEARCH "Odds and ends": the manual's
D-VICE menu and its ACCESS prompt, which gets "a special food"; nhoko's guide:
the Twin gets the **Bomb**, the iC its rare shop; File Island: the iC always
registers the win). A Twin pet picked on the IC line links this way, as its
device does, instead of battling as an iC Digimon.

What the Twin sends is read off the Database's captures 511, 512, 583 and
657 (an adapter playing an iC opened with ``IC1-C067-4257-0197-0007-@F007``):

    P1     1467   flags 00, version 1 (a 20X's), index 0x46: the opener's
                  index (6) plus 0x40, which no iC roster reaches
                  (protocol_constants.IC.TWIN_DVICE_INDEX_BIT; 2026-12-06,
                  the owner's Twin answered Omnipet's C017, index 1, with
                  1417, index 0x41)
    P2-P4  the iC's own, echoed
    P5     0007   its own check, then the iC's P5 echoed: hits 00000 against
                  the adapter's 5007 (hits 00000)

The owner's real Twin against a real Burst (2026-12-05, listened: the Twin's
side `1467 4317 0B37 0007 8077` in one link, the Burst's `E067 4317 0B37 0007
61B7` in another) bears the echo out: an iC answering inverts the opener's
hits, which would have made the capture's 11111, and the hits seen on the
Burst (2 and 1) are the rounds its own hits leave to the Twin, not the
inverse's. INFERENCE (no link was heard from both sides at once). The check
makes the Twin's 20 digits sum to 3 (the iC's rule for flags 00).
So the link answers with ``IC2-1^4^07-^0^0^0^0-^0^0^0^0-^0^0^0^0-@3^0^07`` (P1's
second digit the opener's XOR 4, its third the opener's: index plus 0x40;
until 2026-12-06 a fixed 1467, right only for a Burst) and,
once a whole iC exchange is in (five packets, each ending 7, the iC's check
holding), the pet receives the Bomb: into the inventory, counted at once (the
Bomb counts when received, as from an Event).

**The owner's answers (2026-12-05):** the iC has to start the link ("I tested
again and the ic indeed seem to have to start the battle"); the Twin shows
"exactly the bomb animation from the event communication, nothing else" (the
EVENT view plays it: connect_views.dcom_view); the Burst won both links (its
Digimon the stronger) and the Twin got a Bomb each time; the win opened the
Burst's DigiShop 4. Whether the link costs the Twin anything is unknown
(nothing is taken).

**An iC-line pet opening** (``IcOpener``): START on the IC line opens as an
iC does, P1's flags 11 (protocol_constants.IC.OPENER_FLAGS), and the whole
ROM is fixed before anyone answers: a stock adapter cannot work out P5's
hits between packets. So the hits are rolled first, at the rate our Digimon
has against its own stats -- what a D-VICE Twin sends back (P2-P4 echoed),
50% a round at equal power (ASSUMED: how the iC rolls against a Twin is not
read; the Burst's 3 and 4 hits of 5 fit it). A Twin echoes them and lands
where ours are 0 (DComBattleSimulator._simulate_dmm_turns). A real iC that
answers instead follows them too (it inverts the opener's hits), but its own
power took no part in the roll: the battle is ours to roll, the log says so.
"""

import random
import re

from battle.dcom.twin_battle import packets_in
from battle.sim import protocol_constants

#: The Twin's answer (see the docstring).
ANSWER_ROM = "IC2-1^4^07-^0^0^0^0-^0^0^0^0-^0^0^0^0-@3^0^07"
#: What the link gives the Twin (the manual's "special food"; nhoko's guide).
GIFT = "Bomb"

_RECEIVED = re.compile(r'r:([0-9A-Fa-f]{4})(?![0-9A-Fa-f])')


def read_ic(packets):
    """The iC's side of an exchange: {flags, version, index}, or None when
    its five packets do not hold together (each ends 7; the 20 digits sum to
    3, plus 12 when its P1 flags are set: protocol_constants.IC)."""
    ic = protocol_constants.IC
    if len(packets) != ic.PACKET_COUNT or any(len(p) != 4 for p in packets):
        return None
    try:
        digits = [int(d, 16) for p in packets for d in p]
    except ValueError:
        return None
    if any(int(p[3], 16) != ic.EOL for p in packets):
        return None
    flags = digits[0] >> 2
    if sum(digits) % 16 != (ic.CHECKSUM_REMAINDER + flags * 4) % 16:
        return None
    return {"flags": flags, "version": digits[0] & 0b11, "index": (digits[1] << 4) | digits[2]}


class TwinDviceLink:
    """Stands in for the battle simulator in ``DComView`` (as
    ``TwinEventLink`` does) for a Twin pet's D-VICE link with a real iC."""

    #: Read by DComView: neither a battle nor an Event nor a capture.
    dvice_link = True
    event_link = False
    turn_link = False
    capture_only = False
    minigame = "None"
    #: The iC opens; the Twin answers (every capture).
    goes_first = False
    packet_hex_length = 4

    def __init__(self, module, pet):
        self.module = module
        self.pet = pet
        self.constants = protocol_constants.IC
        self.opening = False
        self.sent_version = None
        self.force_version = None
        self.exchanges = []
        #: The iC's {flags, version, index} once the link is made.
        self.ic = None
        #: The item received (GIFT), or None (the module has none).
        self.gift = None

    @property
    def expected_packet_count(self):
        return protocol_constants.IC.PACKET_COUNT

    def response_pattern(self):
        return _RECEIVED

    def charge_value(self, session):
        return 0

    def peek_version(self, packet_hex):
        return None

    def cable_command(self):
        return ANSWER_ROM

    def take(self, line):
        """One adapter line; the iC's {flags, version, index} once a whole
        exchange is in (our five packets sent), else None (the adapter
        retries)."""
        theirs, ours = packets_in(line)
        if not theirs:
            return None
        self.exchanges.append(theirs)
        ic = read_ic(theirs)
        if ic is None or len(ours) != protocol_constants.IC.PACKET_COUNT:
            return None
        self.ic = ic
        return ic

    def give(self, log=None):
        """The pet receives the link's gift; its name, or None."""
        from utils import event_communication as events
        if self.module is not None and events.receive_item(self.pet, self.module, GIFT, log):
            self.gift = GIFT
        return self.gift

    def describe_ic(self):
        """The iC that answered, for the log: "a 20X (index 37)"."""
        if not self.ic:
            return "an iC"
        names = {0: "10X", 1: "20X", 2: "Burst"}
        return "a %s (index %d)" % (names.get(self.ic["version"], "iC"), self.ic["index"])


class DvicePlayed:
    """One WiFiCom DigiROM a D-VICE Twin played: what the adapter prints,
    and the iC's {flags, version, index} once a whole link is made."""

    def __init__(self, rom, entries=(), timed_out=True, refused=None, ic=None):
        from wificom.executor import format_result
        self.rom = rom
        self.entries = list(entries)
        self.timed_out = timed_out
        self.refused = refused
        self.ic = ic
        self.result = format_result(self.entries, timed_out=timed_out)
        rom.result = self.result

    @property
    def complete(self):
        return self.ic is not None


class DviceToy:
    """A Twin pet behind a WiFiCom on the IC line (connect_views.wificom_view;
    owner, 2026-12-05: "wificom can have the bomb"): it answers an iC's
    DigiROM as a Twin in its D-VICE menu does, the same packets as
    ``ANSWER_ROM`` gives on a cable, and a whole link gives the pet the Bomb
    (``TwinDviceLink.give``). The iC starts the link, so only a turn-1 ROM
    (the app's side opening as the iC) is answered; a Twin in D-VICE never
    opens one. ``s:`` is the app's packet and ``r:`` ours, as
    ``wificom.executor`` prints them."""

    def __init__(self, module, pet):
        self.link = TwinDviceLink(module, pet)

    def play(self, rom):
        import types
        from battle.sim.exchange import PacketExchange
        from wificom import digirom, executor
        problem = executor.fits(rom, "IC")
        if problem is None and rom.turn != protocol_constants.DCOM_TURN_GO_FIRST:
            problem = "a Twin in D-VICE only answers: the iC starts the link (a turn-1 DigiROM)"
        if problem is not None:
            unanswered = executor.unanswered(rom, "IC", problem)
            return DvicePlayed(rom, unanswered.entries, True, refused=problem)
        templates = ANSWER_ROM.split("-")[1:]
        state = digirom.AdapterState()
        entries, theirs, ours = [], [], []
        for index, template in enumerate(rom.packets):
            packet = digirom.resolve_packet(rom.signal_type, template, state)
            if packet is None:
                entries.append(("s", executor.UNREADABLE_PACKET))
                return DvicePlayed(rom, entries, True)
            entries.append(("s", packet))
            theirs.append(bytes.fromhex(packet))
            context = types.SimpleNamespace(sent=theirs, received=ours)
            mine = PacketExchange._resolve_incoming(context, templates[index], index)
            if mine is None:
                return DvicePlayed(rom, entries, True)
            ours.append(bytes.fromhex(mine))
            entries.append(("r", mine.upper()))
            state.last_received = ours[-1]
        ic = read_ic([p.hex().upper() for p in theirs])
        if ic is not None:
            self.link.ic = ic
        return DvicePlayed(rom, entries, False, ic=ic)

    def give(self, log=None):
        return self.link.give(log)

    def describe_ic(self):
        return self.link.describe_ic()


class IcOpener:
    """An iC-line pet's opening of the iC's battle, as one fixed ROM (see the
    docstring): our five packets with P1's opener flags and P5's hits rolled
    in advance. Stands in for ``PacketExchange`` in ``DComView`` for the
    command; the exchange the adapter reports is read as any other."""

    def __init__(self, simulator, digimon, rng=random):
        from battle.sim.battle_simulator import ICDevice
        ic = protocol_constants.IC
        planned = simulator.generate_player_packets(
            digimon, turn=protocol_constants.DCOM_TURN_GO_FIRST, peer=False)
        if not planned or len(planned) != ic.PACKET_COUNT:
            raise ValueError("no iC packets for this Digimon")
        first = int.from_bytes(planned[0], "big") | (ic.OPENER_FLAGS << 14)
        earlier = [first.to_bytes(2, "big")] + list(planned[1:4])
        mine = ICDevice.parse(earlier)
        #: Our chance a round: against our own stats, which a Twin echoes.
        self.rate = protocol_constants.hit_rate(ic, mine["power"], mine["attribute"],
                                                mine["power"], mine["attribute"])
        #: Our hits, a round a bit, least significant first.
        self.hits = sum(1 << turn for turn in range(ic.TURNS) if rng.randint(0, 99) < self.rate)
        self.packets = earlier + [ICDevice.generate_packet5(earlier, self.hits)]
        # The parser tells a Twin's echo from a DigiWindow by them (index 0x57).
        simulator.opener_packets = list(self.packets)
        self.turn = protocol_constants.DCOM_TURN_GO_FIRST
        self._command = simulator.build_command(self.packets, turn=self.turn)

    def cable_command(self):
        return self._command
