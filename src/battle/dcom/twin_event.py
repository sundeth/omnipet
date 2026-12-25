"""
TwinEventLink - an Event Communication with a real Digimon Twin over
infrared, through a DCom adapter (dmcomm's iC signal, ``IC``).

What the wire is known to carry (TWIN_RESEARCH, "The wire, listened" and
"Both sides"; the owner's DigiROM list, ``utilities/TWIN/sources/
twin_digiroms_owner_20261102.txt``): an Event is 20 packets a side, taking
turns. In each side's packets 1-4:

    P1  flags 11 on the Twin that started, 00 on the other; a number per
        species; ends 7
    P2  first digit's low bit and second digit's 8 bit: the Event's outcome,
        chosen by the starter (00 Meat, 01 Sandbag, 10 Azulongmon's egg,
        11 Random Feed); second digit's 4 bit: an Event (a battle 0); its
        2 bit: the sender's device, 1 L, 0 R; then a number per species
    P3  per species
    P4  first digit the check: P1-P4's digits sum to 4 mod 16 with P1's two
        flag bits taken out; ends F

and P5-P20 per species. The DigiROM list starts an Event naming its outcome
with species 0 everywhere and P5-P20 zero (``IC1-C007-1C07-0007-300F-0000...``,
a Random Feed claiming R), and the punchbag answers one
(``IC2-0007-^0^207-0007-@400F-0000...``); both work on the device.

So the link claims the pet's own device: an L pet with an L Twin is a
same-device Event (the Banana), as two Twins of one device are. Started
here (START), it sends the outcome rolled for the pet; answering, it reads
the one the Twin chose. Who started is read off the exchange (the P1 flags
on both sides), not taken from START: the adapter takes a new ROM only at
the end of its five-second cycle, so a Twin started in the same few seconds
is answered by the waiting ROM (the owner's Events with a real Twin,
2026-12-04: both were the Twin's, and the L+R one was a Random Feed that the
pet took as START's roll; battle.dcom.twin_battle has the cycle). Either way the Twin's P2 says its device, which
decides the pet's side of the table: on the same device the pet gets the
same-device outcome whatever was chosen. A Random Feed draws the pet's own
item (each Twin draws its own). A Burpmon pet gets the Banana whatever the
devices (owner, 2026-12-06: "if one side is burpmon, both get the
banana"). Nothing else the Twin sends is read: its species numbers are not
mapped to the module's Digimon (TWIN_TODO question 12), and a sickness or a
Burpmon on the Twin does not cross (what a Burpmon Twin sends is unread).
"""

import random
import re

from battle.dcom.twin_battle import claims_to_open, packets_in
from battle.sim import protocol_constants
from battle.sim.twin_wire import EVENT_BIT, L_BIT, digits as _digits, header_check
from utils import event_communication as events

#: P2's two outcome bits (first digit's 1 bit, second digit's 8 bit).
OUTCOME_BITS = {"fill_hunger": 0b00, "fill_strength": 0b01, "egg": 0b10, "item": 0b11}
BITS_OUTCOME = {bits: outcome for outcome, bits in OUTCOME_BITS.items()}
PACKETS = 20
ZERO_TAIL = "-0000" * (PACKETS - 4)

_RECEIVED = re.compile(r'r:([0-9A-Fa-f]{4})(?![0-9A-Fa-f])')


def is_l(module, device_version) -> bool:
    """Whether *device_version* is the Twin L (devices.json's device named
    "... L"; device 1 when the file says nothing)."""
    for device in getattr(module, "devices", None) or []:
        if device.get("device_version") == device_version:
            return str(device.get("name", "")).strip().upper().endswith(" L")
    return device_version == 1


#: P4's first digit for packets 1-3 and P4's last three digits: the same
#: header check as a battle's (battle.sim.twin_wire).
check_digit = header_check


def p2_for(outcome, claims_l) -> str:
    """Our P2: *outcome*'s bits, an Event, the device claimed, species 0."""
    bits = OUTCOME_BITS[outcome]
    second = EVENT_BIT | (0x8 if bits & 0b01 else 0) | (L_BIT if claims_l else 0)
    return "%X%X07" % (1 if bits & 0b10 else 0, second)


def starter_rom(outcome, claims_l) -> str:
    """The code that starts an Event with *outcome* (the DigiROM list's
    starter codes, reproduced: ``starter_rom("item", False)`` is its
    "Liberation: Random Feed")."""
    p1, p2, p3 = "C007", p2_for(outcome, claims_l), "0007"
    return "IC1-%s-%s-%s-%s00F%s" % (p1, p2, p3, check_digit(p1, p2, p3, "00F"), ZERO_TAIL)


def answer_rom(claims_l) -> str:
    """The code that answers an Event the Twin starts: the punchbag's, with
    the device bit set to the pet's own instead of flipped from the Twin's.
    The first digit still echoes the Twin's (``^0``), as the punchbag's
    does; the check is the adapter's (``@4``)."""
    second = EVENT_BIT | (L_BIT if claims_l else 0)
    return "IC2-0007-^0%X07-0007-@400F%s" % (second, ZERO_TAIL)


def parse(packets):
    """The Twin's side of an exchange: {starter, event, device_l, outcome,
    species}, or None when its first four packets do not hold together."""
    if len(packets) < 4 or any(len(p) != 4 for p in packets[:4]):
        return None
    try:
        p1, p2 = _digits(packets[0]), _digits(packets[1])
        p4_rest = packets[3][1:]
        expected = check_digit(packets[0], packets[1], packets[2], p4_rest)
    except ValueError:
        return None
    if expected != packets[3][0].upper():
        return None
    return {
        "starter": (p1[0] >> 2) == 0b11,
        "event": bool(p2[1] & EVENT_BIT),
        "device_l": bool(p2[1] & L_BIT),
        "outcome": BITS_OUTCOME[((p2[0] & 0x1) << 1) | (1 if p2[1] & 0x8 else 0)],
        "species": packets[0][1:3].upper(),
    }


class TwinEventLink:
    """Stands in for the battle simulator in ``DComView`` (as ``DComCapture``
    does) for one pet's Event with a real Twin: builds the code, reads the
    Twin's packets, and settles the pet's result."""

    #: Read by DComView: an Event, not a battle and not a capture.
    event_link = True
    capture_only = False
    minigame = "None"
    #: The Twin normally starts (the player picks EVENT on it); START here
    #: starts it from our side instead.
    goes_first = False
    packet_hex_length = 4

    def __init__(self, module, pet, rng=None):
        self.module = module
        self.pet = pet
        self.rng = rng or random
        self.constants = protocol_constants.TWIN
        self.claims_l = is_l(module, events.device_version(pet, module))
        self.opening = False
        self.sent_version = None
        self.force_version = None
        #: The outcome we start with (rolled from the cross table when we
        #: open: we cannot know the Twin's device before it answers).
        self.planned = None
        self.result = None
        self.twin = None
        self.exchanges = []
        #: Who started differs from what was asked last (see the docstring).
        self.role_changed = False

    @property
    def expected_packet_count(self):
        return PACKETS

    def response_pattern(self):
        return _RECEIVED

    def charge_value(self, session):
        return 0

    def peek_version(self, packet_hex):
        return None

    def cable_command(self):
        if self.opening:
            if self.planned is None:
                self.planned = events.roll(self.module, True, self.rng, count=1)
                if self.planned.outcome not in OUTCOME_BITS:
                    self.planned = events.EventResult("fill_hunger", True)
            return starter_rom(self.planned.outcome, self.claims_l)
        return answer_rom(self.claims_l)

    def take(self, line):
        """One adapter line; the result once the Twin's Event is in, else
        None. A line without a valid Twin header is ignored (the adapter
        retries)."""
        theirs, ours = packets_in(line)
        if not theirs:
            return None
        self.exchanges.append(theirs)
        twin = parse(theirs)
        if twin is None or not twin["event"]:
            return None
        if ours:
            if claims_to_open(ours[0]) == twin["starter"]:
                # Both started, or neither did: no Event on either side.
                return None
            started = not twin["starter"]
        elif twin["starter"]:
            started = False
        else:
            return None
        self.role_changed = started != self.opening
        self.opening = started
        self.twin = twin
        self.result = self.settle(twin)
        return self.result

    def settle(self, twin):
        """The pet's result: the Twin's device against ours picks the table;
        the outcome is the starter's."""
        cross = twin["device_l"] != self.claims_l
        if not cross or events.is_burpmon(self.pet, self.module):
            return events.roll(self.module, False, self.rng, count=1)
        if self.opening and self.planned is not None:
            return self.planned
        outcome = twin["outcome"]
        if outcome == "item":
            return events.EventResult("item", True,
                                      items=events.draw_items(self.module, True, 1, self.rng))
        if outcome == "egg":
            return events.EventResult("egg", True, unlock=events.egg_unlock(self.module))
        return events.EventResult(outcome, True)
