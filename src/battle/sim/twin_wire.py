"""
The Digimon Twin's battle on the wire (2026-11-20): one engine for every path.

The Twin rides the iC's infrared signal (dmcomm's ``IC``) in a layout of its
own, read off the owner's two Twins, BladeSabre's irplot traces and the
Digimon Database's captures (utilities/TWIN/TWIN_RESEARCH.md, "Both sides",
"Battle turns", "More captures"; the official manual, sources/manual/b_1:
"after turn 1 ... they power up again ... until one side's HP runs out").
Measured unless marked:

**The header**, four packets a side, taking turns (opener P1, answerer P1,
...)::

    P1  Flags(2): 11 on the Twin that opens, 00 on the other | species
        number (8 bits) | 7
    P2  outcome bits (an Event's), Event bit (0 in a battle), the sender's
        device (1 L, 0 R), a number (unread), 7
    P3  per species (unread; Agumon Expert sends Agumon's), 7
    P4  check | battle power (8 bits) | F; P1-P4's digits sum to 4 mod 16
        with P1's flag bits taken out

**Then one packet a side a turn** (the opener first, the answerer about
21 ms later): Check(4) | Value(8) | 7, the four digits summing to 7 mod 16.
The value's low two bits are the shot the turn's mash chose (0 Single,
1 Super, 2 Double, 3 Hyper: damage 1-4); the **opener's** bit 2 is the turn's
hit, rolled by the opener's Twin: 1 the other side is hit, 0 the opener is.
Exactly one side is hit a turn, by the hitter's shot. The answerer's bits
2-3 are unread; 0 there is what the adapter sent in every capture the Twin
played to the end. Each side has 6 HP (nhoko); 0 ends the battle.

**P4's middle byte is the side's battle power** (2026-11-20, from the
captures: it grows with the stage, L and R raised together send the same).
The opener's roll is the shared ``protocol_constants.hit_rate`` formula over
the two bytes (owner, 2026-11-20: every line's hit rate is that formula; only
what feeds it differs).

**How the power and the roll are made** (2026-11-24, every capture read again
after the owner's answers: no more capture runs, the hit flags are reliable,
the protein counts in the notes may not be; TWIN_RESEARCH "The battle power
and the hit, from every capture"):

    power     the species' base plus 4 for every full Strength arrow (4 points
              an arrow, at most 3 paying: +0/+4/+8/+12). MEASURED: a Vegiemon
              fed up from 0 arrows sent 42, 46, 50, 54, and 54 again at 4.
              The base is the lowest byte each species sent (``BASE_POWER``,
              INFERENCE: the lowest reading taken to be 0 arrows, as the
              Vegiemon's was); a species never read takes 8 x nhoko's 強さ
              (INFERENCE: the eleven read average 7.99 a point)
    hunger    does not count: MEASURED 2026-11-26 (877), a ZeedGarurumon with
              an empty Hunger meter sent DE, its byte at 3 arrows. (The old
              INFERENCE, empty Hunger sends 0, is wrong; what made the 00s on
              record, a Nyaromon's and two Agumon Events', is unread.)
    attribute +10 to the opener's chance with the advantage, -10 against
              (INFERENCE: the Digimon Mini's measured rule, which the four
              Twin-against-Twin battles on record cannot decide)
    ceiling   99 (INFERENCE: the Twin missed the adapter, power 0, once in 48
              turns, which 100 forbids; PENC's manual states 99)

**Species numbers** (P1): one number a species on both devices, the guide's
order from 1, each R species before its L partner (the owner's rule,
2026-11-24: "Digimon that repeat have the same index on both devices and the
others should follow slots too"; 12 of 31 read, all on it).

**A resend.** Capture 514 heard the same turn packet on two consecutive
adapter cycles (about 5 s apart) where real turns came 8.1 s or more apart;
read as one turn sent twice, every battle on record fits 6 HP and damage
1/2/3/4. An identical packet from the Twin sooner than ``MIN_TURN_GAP``
after the last is that turn again.

**Panic** (captured 2026-12-07; ``panic_chance``, ``PANIC_BIT``): a hit
that leaves a side standing may leave it in Panic for the next turn, more
often the stronger the hitter's shot. That turn's charge is the escape:
4 arrows escape it, and the side fires a Hyper that lands while the other's
shot misses; fewer, and it fires nothing and is hit. Its packet that turn
carries bit 3 and a Hyper (escaped) or a Single (not), and that decides the
turn's hit, the opener's roll included (TWIN_RESEARCH "Panic, captured").
"""
from dataclasses import dataclass

# ------------------------------------------------------------------ the frame
HEADER_PACKETS = 4
#: P1-P4's digits, P1's two flag bits out, sum to this mod 16.
HEADER_REMAINDER = 4
#: A turn packet's four digits sum to this mod 16.
TURN_REMAINDER = 7
EOL = 0x7
HEADER_P4_EOL = 0xF
OPENER_FLAGS = 0b11
#: P2's second digit.
EVENT_BIT = 0x4
L_BIT = 0x2
#: A turn value's bits.
SHOT_MASK = 0x3
HIT_BIT = 0x4
#: Set on a turn played in Panic (2026-12-07: 3 of the R's 57 turns, the
#: three the owner saw it panic, and no other; TWIN_RESEARCH "Panic,
#: captured"). INFERENCE, strong.
PANIC_BIT = 0x8

SINGLE, SUPER, DOUBLE, HYPER = range(4)
SHOTS = ("Single", "Super", "Double", "Hyper")
#: Damage by shot (nhoko: シングル1 スーパー2 ダブル3 ハイパー4).
SHOT_DAMAGE = (1, 2, 3, 4)
HP = 6
#: The fewest seconds between two real turns: 8.1 from the header to the
#: first turn, 9.8-13.8 between turns (2026-11-04 sessions). Capture 514's
#: duplicate came on the adapter's next 5-second cycle.
MIN_TURN_GAP = 8.0

#: The Twin's attributes in the 2-bit code ``protocol_constants`` reads
#: (Va 0, Da 1, Vi 2, none 3), so the triangle is the shared one.
ATTRIBUTE_CODES = {"Va": 0, "Da": 1, "Vi": 2, "": 3}

#: device number -> (name, attribute), nhoko's guide (Garurumon Vaccine, as
#: its note says and the module has it). The numbers are the owner's rule
#: (2026-11-24, above); READ marks the ones a capture also showed.
SPECIES = {
    1: ("YukimiBotamon", ""),
    2: ("Nyaromon", ""),            # READ (506, 507, the traces)
    3: ("Agumon", "Va"),            # READ (the 11-02 Events)
    4: ("Gaomon", "Da"),            # READ (505, E5)
    5: ("Guilmon", "Vi"),           # READ (509)
    6: ("Gabumon", "Da"),           # READ (508, the 11-04 battles)
    7: ("Gotsumon", "Da"),          # READ (882)
    8: ("Agumon Expert", "Va"),     # READ (525)
    9: ("GeoGreymon", "Va"),
    10: ("Gaogamon", "Da"),
    11: ("Growlmon", "Vi"),         # READ (534, 865-868)
    12: ("Garurumon", "Va"),        # READ (883)
    13: ("Flymon", "Vi"),           # READ (510, 884)
    14: ("Kokatorimon", "Da"),
    15: ("Vegiemon", "Vi"),         # READ (527-533; owner, 2026-11-23)
    16: ("Wizardmon", "Da"),
    17: ("RizeGreymon", "Va"),
    18: ("MachGaogamon", "Da"),
    19: ("WarGrowlmon", "Vi"),       # READ (871)
    20: ("WereGarurumon", "Va"),
    21: ("Scorpiomon", "Da"),       # READ (886)
    22: ("Digitamamon", "Da"),
    23: ("Piximon", "Da"),           # READ (863, 864, 869, 870)
    24: ("ShineGreymon", "Va"),
    25: ("MirageGaogamon", "Da"),
    26: ("Gallantmon", "Vi"),
    27: ("MetalGarurumon", "Da"),
    28: ("Puppetmon", "Vi"),         # READ (513, 514)
    29: ("Minervamon", "Vi"),
    30: ("VictoryGreymon", "Va"),
    31: ("ZeedGarurumon", "Da"),    # READ (872-877)
}
NUMBERS = {name: number for number, (name, _attribute) in SPECIES.items()}
#: P3 as each species sent it. A species not read sends the DigiROM list's
#: 0007, which the Twin answers (its starter codes).
P3_BY_SPECIES = {2: "7007", 3: "2C17", 4: "1507", 5: "44A7", 6: "29F7", 7: "4057",
                 8: "2C17", 11: "2C27", 12: "4C27", 13: "7C37", 15: "1837", 19: "2D27",
                 21: "75B7", 23: "35F7", 28: "4087", 31: "5547"}
DEFAULT_P3 = "0007"

# --------------------------------------------------------------- the power
#: Each species' battle power with no Strength arrow: the lowest byte it sent
#: (2026-11-24). MEASURED for Vegiemon (527, at 0 arrows) and those below;
#: INFERENCE for the rest, whose lowest reading is taken to be 0 arrows. Every reading on
#: record is one of these plus 0, 4, 8 or 12, or 00 (an empty Hunger meter):
#: Nyaromon 0E (506, 507), 16 (+8, BladeSabre's), 00; Agumon 24 (B1,
#: BladeSabre's), 00 (E1, E2); Gaomon 24 (505, E5, BladeSabre's); Guilmon 14
#: (509); Gabumon 14 (508), 20 (+12, the 11-04 battles); Agumon Expert 19
#: (525); Growlmon 32 (534, 865-868); Flymon 3A (510); Vegiemon 2A-36 (527-533);
#: Piximon 70 (863, 864, 869, 870); Puppetmon B2 (513, 514). WarGrowlmon sent
#: 7E (871), less than an hour after the owner read its Growlmon at four
#: arrows (2026-11-24 log), so its base is 7E - 12 = 114 (INFERENCE: Strength
#: carries over the evolution, the Mini's rule; 8 x its 強さ 14 is 112).
#: ZeedGarurumon MEASURED at 0 arrows (872, 2026-11-26): D2, then D6, DA, DE
#: and DE again at 1-4 arrows (873-876), the Vegiemon's +4 an arrow; 8 x its
#: 強さ 24 would be 192, 18 short, as Puppetmon's B2 is of 160.
#: MEASURED at 0 arrows 2026-12-12: Nyaromon 0A on the L and the R (879,
#: 880), so its 0E was one arrow and BladeSabre's 16 three; Gabumon 14 (881);
#: Gotsumon 10 (882, first read). MEASURED since, arrows stated (2026-12-14 to
#: 12-18): Garurumon 32 at 0 (883) and Flymon 2E at 0 (884), so the 3A of 510
#: was three arrows; Agumon 24 at a full meter (887), so its base is 18, as
#: every 24 on record followed a Punching bag Event that set Strength to MAX.
#: By the mirror rule (an R species and the L one on its slot share a base:
#: Guilmon/Gabumon and Growlmon/Garurumon read equal; INFERENCE): Gaomon 18
#: (Agumon's; its own 24 followed the same Event), WereGarurumon 72
#: (WarGrowlmon's) and VictoryGreymon D2 (ZeedGarurumon's). Scorpiomon sent 6A
#: once (886), its arrows not noted and 8-10 over its stage's line as Flymon's
#: 3A was: left to the rule below until one is read with its arrows.
BASE_POWER = {2: 0x0A, 3: 0x18, 4: 0x18, 5: 0x14, 6: 0x14, 7: 0x10, 8: 0x19, 11: 0x32,
              12: 0x32, 13: 0x2E, 15: 0x2A, 19: 114, 20: 114, 23: 0x70, 28: 0xB2,
              30: 0xD2, 31: 0xD2}
#: A species never read: this many a point of nhoko's 強さ (INFERENCE: the
#: eleven read on 2026-11-24 sent 591 at base over 74 points of 強さ, 7.99 a
#: point; WarGrowlmon, read later, 114 for 14). The
#: module's ``power`` is 強さ x 10 (build_twin.power_of), so a pet's base is
#: its power x 8 / 10; a Digimon of another line takes the same scale.
POWER_PER_TSUYOSA = 8
#: The Strength meter (0-15, nhoko) pays by the status screen's arrows: one
#: arrow every 4 points (owner, 2026-11-24: "4 for 1 arrow in the stats
#: screen and that should be considered the segments where bonus applies"),
#: 4 power an arrow, the third the last that pays (MEASURED: 527-533, the
#: Vegiemon at 4 arrows sent the same 54 as at 3). The Mini's top band pays
#: 15 instead (utilities/DMM/protocol.txt); the Twin's does not.
STRENGTH_MAX = 15
STRENGTH_PER_ARROW = 4
POWER_PER_ARROW = 4
PAYING_ARROWS = 3

# --------------------------------------------------------------- Panic
#: **Panic.** nhoko's guide: after the enemy's attack lands a Twin now and
#: then panics and can neither counter nor dodge; mash A at once to recover;
#: a favourable attribute lowers the rate 5 %, an unfavourable one raises it
#: 5 %. The owner's session of 2026-12-07 (two Twins, the adapter listening;
#: TWIN_RESEARCH "Panic, captured") and the owner on the device:
#:
#:   the rate    "clearly related to the minigame, 4 arrows had panics in
#:               almost all battles, with 2 having only rarely, no 1 arrow
#:               attack triggered a panic"; the packets: after a hit the L
#:               took and survived, Single 0 of 3, Double 2 of 6, Hyper 0 of
#:               1, and both sides panicked at 54 against 42, so the power
#:               lead does not drive it. ``PANIC_BY_SHOT`` (ASSUMED numbers
#:               from those words: a Super is at most one arrow), then
#:               PANIC_ATTRIBUTE either way where there is a chance at all.
#:   the escape  the Panic sprite a moment, then the charge's minigame on A
#:               presses with the laugh each press; "hitting 4 arrows avoids
#:               the enemies next attack, anything les is a guaranted hit".
#:               Escaped, it "sents a hyper that seem to be a guaranted hit
#:               and the enemy attack misses the panicked"; not, "it
#:               aniamtes no attack and the opposite device also dont
#:               receive any attack".
#:   the wire    the panicked side's packet sets PANIC_BIT and sends a Hyper
#:               (escaped: `10F7`) or a Single (not: `40C7`, `8087`); the
#:               three on record were the answerer's, and its result stood
#:               over the opener's roll (INFERENCE: the only way both
#:               devices agree, as the opener sends first). An opener in
#:               Panic sets its own bit 2 by the escape (INFERENCE: none on
#:               record).
#:
#: Panic lasts the one turn.
PANIC_BY_SHOT = (0.0, 0.0, 35.0, 75.0)
PANIC_ATTRIBUTE = 5.0


# ------------------------------------------------------------------- packets
def digits(packet):
    return [int(c, 16) for c in packet]


def header_check(p1, p2, p3, p4_rest):
    """P4's first digit for packets 1-3 and P4's last three digits."""
    first = digits(p1)
    first[0] &= 0x3                    # P1's two flag bits are not counted
    total = sum(first) + sum(digits(p2)) + sum(digits(p3)) + sum(digits(p4_rest))
    return "%X" % ((HEADER_REMAINDER - total) % 16)


def header(species, claims_l, opener, power, p3=None):
    """Our four header packets for a battle."""
    if not 0 <= int(power) <= 0xFF:
        raise ValueError("battle power %r is not a byte" % power)
    p1 = "%X%02X%X" % ((OPENER_FLAGS if opener else 0) << 2, int(species) & 0xFF, EOL)
    p2 = "0%X0%X" % (L_BIT if claims_l else 0, EOL)
    p3 = p3 or P3_BY_SPECIES.get(int(species), DEFAULT_P3)
    rest = "%02X%X" % (int(power), HEADER_P4_EOL)
    return [p1, p2, p3, header_check(p1, p2, p3, rest) + rest]


def parse_header(packets):
    """A side's header: {opener, species, name, attribute, event, device_l,
    power, p2, p3}, or None when its four packets do not check."""
    if len(packets) < HEADER_PACKETS or any(len(p) != 4 for p in packets[:4]):
        return None
    try:
        p1, p2 = digits(packets[0]), digits(packets[1])
        expected = header_check(packets[0], packets[1], packets[2], packets[3][1:])
    except ValueError:
        return None
    if expected != packets[3][0].upper() or p1[3] != EOL:
        return None
    species = int(packets[0][1:3], 16)
    name, attribute = SPECIES.get(species, (None, None))
    return {
        "opener": (p1[0] >> 2) == OPENER_FLAGS,
        "species": species,
        "name": name,
        "attribute": attribute,
        "event": bool(p2[1] & EVENT_BIT),
        "device_l": bool(p2[1] & L_BIT),
        "power": int(packets[3][1:3], 16),
        "p2": packets[1].upper(),
        "p3": packets[2].upper(),
    }


def turn_packet(shot, hit_other=False, panic=False):
    """One turn's packet: *shot* 0-3; *hit_other* is the opener's roll (an
    answerer sends 0 in bit 2, as the adapter did); *panic*: the turn is
    played in Panic (PANIC_BIT)."""
    value = (int(shot) & SHOT_MASK) | (HIT_BIT if hit_other else 0) | (PANIC_BIT if panic else 0)
    check = (TURN_REMAINDER - (value >> 4) - (value & 0xF) - EOL) % 16
    return "%X%02X%X" % (check, value, EOL)


def parse_turn(packet):
    """{value, shot, hit_other, panic, upper} for a turn packet, or None
    when it does not check (``upper`` is bits 2-3: the opener's hit in bit
    0, Panic in bit 1)."""
    if len(packet) != 4:
        return None
    try:
        d = digits(packet)
    except ValueError:
        return None
    if d[3] != EOL or sum(d) % 16 != TURN_REMAINDER:
        return None
    value = (d[1] << 4) | d[2]
    return {"value": value, "shot": value & SHOT_MASK,
            "hit_other": bool(value & HIT_BIT), "panic": bool(value & PANIC_BIT),
            "upper": (value >> 2) & 0x3}


# -------------------------------------------------------------- the species
def species_number(name):
    """The device number for a Digimon *name*, or 0 (a species the Twin does
    not have: the DigiROM list's codes send 0, and the Twin answers them)."""
    return NUMBERS.get(name, 0)


def strength_bonus(strength, full=STRENGTH_MAX):
    """The power *strength* adds: 4 a full arrow, 3 arrows at most. *full* is
    the pet's own meter (15 on the Twin); another device's is read on the
    Twin's 0-15 scale."""
    try:
        strength, full = int(strength or 0), int(full or 0)
    except (TypeError, ValueError):
        return 0
    if full <= 0:
        return 0
    points = max(0, min(STRENGTH_MAX, strength * STRENGTH_MAX // full))
    return POWER_PER_ARROW * min(PAYING_ARROWS, points // STRENGTH_PER_ARROW)


def base_power(pet):
    """*pet*'s battle power with no Strength arrow: its species' read base
    on the Twin, else 8 a point of 強さ (its ``power`` / 10)."""
    number = species_number(getattr(pet, "name", ""))
    if getattr(pet, "module", "TWIN") == "TWIN" and number in BASE_POWER:
        return BASE_POWER[number]
    try:
        power = int(getattr(pet, "power", 0) or 0)
    except (TypeError, ValueError):
        power = 0
    return max(0, power * POWER_PER_TSUYOSA // 10)


def battle_power(pet):
    """The battle power *pet* sends in P4: its base plus its Strength
    arrows, a byte at most. Hunger does not count (877, 2026-11-26)."""
    full = STRENGTH_MAX
    cap = getattr(pet, "strength_cap", None)
    if callable(cap):
        try:
            full = int(cap() or 0) or STRENGTH_MAX
        except Exception:
            full = STRENGTH_MAX
    bonus = strength_bonus(getattr(pet, "strength", 0), full)
    return max(0, min(0xFF, base_power(pet) + bonus))


def hit_chance(power, attribute, opponent_power, opponent_attribute):
    """The opener's chance (0-99) to hit the other side this turn: the
    shared formula over the two battle powers, the attribute triangle's 10
    and the Twin's ceiling (``protocol_constants.TWIN``)."""
    from battle.sim import protocol_constants

    return protocol_constants.hit_rate(
        protocol_constants.TWIN, int(power), ATTRIBUTE_CODES.get(attribute or "", 3),
        int(opponent_power), ATTRIBUTE_CODES.get(opponent_attribute or "", 3))


def panic_chance(shot, power, attribute, victim_power, victim_attribute):
    """The chance (0-100) that a hit with *shot* (0-3) from a side of
    *attribute* leaves the side it hit (*victim_attribute*) in Panic for the
    next turn: PANIC_BY_SHOT, ASSUMED. The powers are taken for callers and
    do not count (2026-12-07: both sides panicked at 54 against 42)."""
    from battle.sim import protocol_constants

    rate = PANIC_BY_SHOT[max(SINGLE, min(HYPER, int(shot)))]
    if rate <= 0:
        return 0.0                  # "no 1 arrow attack triggered a panic"
    # The victim's edge in the triangle (nhoko: 5 % less against a foe it
    # beats, 5 % more against one that beats it)
    edge = protocol_constants.attribute_advantage(
        protocol_constants.TWIN, ATTRIBUTE_CODES.get(victim_attribute or "", 3),
        ATTRIBUTE_CODES.get(attribute or "", 3))
    if edge > 0:
        rate -= PANIC_ATTRIBUTE
    elif edge < 0:
        rate += PANIC_ATTRIBUTE
    return max(0.0, min(100.0, rate))


# ----------------------------------------------------------------- a battle
@dataclass
class Turn:
    """One turn, from our side."""
    number: int
    our_packet: str
    their_packet: str
    our_shot: int
    their_shot: int
    #: "them" when the other side was hit, "us" when we were.
    hit: str
    damage: int
    our_hp: int
    their_hp: int
    #: We were in Panic this turn and did not escape: we fired nothing and
    #: were hit
    our_panic: bool = False
    #: The other side was (its packet's PANIC_BIT with a Single)
    their_panic: bool = False
    #: This turn's hit left us in Panic for the next one
    panic_next: bool = False
    #: We were in Panic and escaped (4 arrows): our Hyper landed, theirs missed
    our_escaped: bool = False
    #: The other side did (its packet's PANIC_BIT with a Hyper)
    their_escaped: bool = False


class TwinSide:
    """Our side of one Twin battle, whatever carries it (a DCom adapter,
    WiFi-Com's ROMs, or Versus, which plays both sides).

    Build our header with ``header()``, read theirs with ``take_header``;
    then each turn build ours with ``turn(shot)`` and settle it with
    ``take_turn(their_packet)``. The opener rolls each turn's hit
    (``hit_chance``); the answerer reads it from the opener's packet.
    """

    def __init__(self, species, claims_l, power, attribute="", opens=False, rng=None):
        import random

        self.species = int(species)
        self.claims_l = bool(claims_l)
        self.power = int(power)
        self.attribute = attribute or ""
        self.opens = bool(opens)
        self.rng = rng or random
        self.theirs = None
        self.our_hp = HP
        self.their_hp = HP
        self.turns = []
        self._pending = None
        self._last_seen = None
        #: In Panic for the next turn (panic_chance): rolled as a hit leaves
        #: us standing, over once that turn is in
        self.panicked = False

    # the header
    def header(self):
        return header(self.species, self.claims_l, self.opens, self.power)

    def take_header(self, packets):
        theirs = parse_header(packets)
        if theirs is None or theirs["event"] or theirs["opener"] == self.opens:
            return None
        self.theirs = theirs
        return theirs

    # the turns
    @property
    def finished(self):
        return self.our_hp <= 0 or self.their_hp <= 0

    @property
    def winner(self):
        """"us", "them", or None while it runs."""
        if self.their_hp <= 0:
            return "us"
        if self.our_hp <= 0:
            return "them"
        return None

    def recovers(self, shot):
        """Whether *shot* escapes Panic: a Hyper, which the screen sends for
        a Panic charge only at 4 arrows (twin_charge.TwinCharge.battle_shot;
        a Versus, with no charge, escapes on a Hyper turn). True when we are
        not in Panic."""
        return not self.panicked or int(shot) >= HYPER

    def turn(self, shot):
        """Our packet for the next turn, the shot the charge chose. The opener
        rolls the turn's hit here. In Panic the packet says so (PANIC_BIT):
        escaped, a Hyper that lands; not, a Single, and we are hit (opening,
        our bit 2 says so; answering, our packet overrides the roll)."""
        if self.theirs is None:
            raise RuntimeError("no header from the other side yet")
        panic = self.panicked
        hit_other = False
        if panic:
            escaped = self.recovers(shot)
            shot = HYPER if escaped else SINGLE
            hit_other = self.opens and escaped
        elif self.opens:
            chance = hit_chance(self.power, self.attribute,
                                self.theirs["power"], self.theirs["attribute"])
            hit_other = self.rng.random() * 100 < chance
        self._pending = turn_packet(shot, hit_other, panic)
        return self._pending

    def take_turn(self, their_packet, now=None, our_packet=None):
        """Settle a turn with *their_packet*; returns the ``Turn``, or None for
        a packet that does not check, a resend of the last turn (the same
        packet sooner than MIN_TURN_GAP after it: give *now* in seconds), or
        a battle already over."""
        their_packet = their_packet.upper()
        ours = (our_packet or self._pending or "").upper()
        theirs = parse_turn(their_packet)
        mine = parse_turn(ours)
        if theirs is None or mine is None or self.finished:
            return None
        if (now is not None and self._last_seen is not None
                and self._last_seen[0] == their_packet and now - self._last_seen[1] < MIN_TURN_GAP):
            return None
        if now is not None:
            self._last_seen = (their_packet, now)
        # The opener's bit says who is hit; the hitter's shot is the damage.
        opener = mine if self.opens else theirs
        we_are_hit = opener["hit_other"] != self.opens
        answerer = theirs if self.opens else mine
        if answerer["panic"]:
            # An answerer in Panic decides the turn whatever the opener
            # rolled (sent first, it could not know): escaped (a Hyper) its
            # shot lands, not (a Single) it is hit. Both ends read the same.
            answerer_hit = answerer["shot"] != HYPER
            we_are_hit = answerer_hit if not self.opens else not answerer_hit
        if we_are_hit:
            damage = SHOT_DAMAGE[theirs["shot"]]
            self.our_hp = max(0, self.our_hp - damage)
        else:
            damage = SHOT_DAMAGE[mine["shot"]]
            self.their_hp = max(0, self.their_hp - damage)
        turn = Turn(len(self.turns) + 1, ours, their_packet, mine["shot"], theirs["shot"],
                    "us" if we_are_hit else "them", damage, self.our_hp, self.their_hp,
                    our_panic=mine["panic"] and mine["shot"] != HYPER,
                    their_panic=theirs["panic"] and theirs["shot"] != HYPER,
                    our_escaped=mine["panic"] and mine["shot"] == HYPER,
                    their_escaped=theirs["panic"] and theirs["shot"] == HYPER)
        # Panic lasts the one turn; a hit that leaves us standing may bring it
        # on for the next (panic_chance)
        self.panicked = False
        if we_are_hit and self.our_hp > 0 and self.theirs is not None:
            chance = panic_chance(theirs["shot"], self.theirs["power"], self.theirs["attribute"],
                                  self.power, self.attribute)
            self.panicked = self.rng.random() * 100 < chance
        turn.panic_next = self.panicked
        self.turns.append(turn)
        self._pending = None
        return turn


def versus(first, second, rng=None):
    """A local Versus between two ``TwinSide``s (``first`` opens). No
    minigame: each turn one random shot, the same for both (owner,
    2026-11-20: "every turn both should use the same value so the battles
    are fair"). Returns the first side's turns.

    Panic plays on both sides: nobody mashes in a Versus, so a side in Panic
    escapes only when the turn's shot is a Hyper (``TwinSide.recovers``);
    each side's packet says so, as on the wire."""
    import random

    rng = rng or random
    first.rng = second.rng = rng
    first.opens, second.opens = True, False
    first.take_header(second.header())
    second.take_header(first.header())
    while not first.finished:
        shot = rng.randrange(4)
        ours = first.turn(shot)
        theirs = second.turn(shot)
        first.take_turn(theirs)
        second.take_turn(ours)
    return first.turns


def settle_log(header, cycles, our_turn="0007"):
    """A whole battle logged by an adapter answering *our_turn* every turn,
    replayed from our side: *header* the Twin's four packets, *cycles* its
    turn packet on each adapter cycle as logged (None for a cycle that heard
    nothing). Returns (``TwinSide``, the cycles taken as resends).

    **A resend** (2026-11-24, Database capture 871 and 514): the Twin sends a
    turn, does not take our answer, and sends the same packet again on our
    next cycle, with no idle cycle between; on its screen the round plays
    once (871's owner: three rounds logged, two played, the first did not).
    A log has no clock, and two real turns can also come back to back with
    the same shot (866, 867: two Hypers, the battle over at the second), so a
    back-to-back repeat counts as a resend only when counting it would run
    the battle past its end (a turn packet after 0 HP). The earlier of the
    pair is the one the Twin did not take."""
    def play(skip):
        side = TwinSide(0, False, 0, opens=False)
        if side.take_header(list(header)) is None:
            return None, False
        overran = False
        for index, packet in enumerate(cycles):
            if packet is None or index in skip:
                continue
            if side.finished:
                overran = True
                break
            side.take_turn(packet, our_packet=our_turn)
        return side, overran

    repeats = [i for i in range(1, len(cycles))
               if cycles[i] is not None and cycles[i] == cycles[i - 1]]
    skipped = []
    side, overran = play(skipped)
    for index in repeats:
        if not overran:
            break
        skipped.append(index - 1)
        side, overran = play(skipped)
    return side, skipped
