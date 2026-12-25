"""
The Digivice Burst's Burst Points and Air Signal
================================================

**Burst Points (BP).** monster.json's ``burst_points`` is a form's BP maximum:
the Digivice Burst gives every Digimon that can Burst Evolve 200, and its
Status page shows them as a ten-segment meter and "190/200" (the owner's
photo, utilities/IC/burst minigame/BP screen.jpeg). 0 or absent: the Digimon
has no BP, so no Air Signal and nothing on Status. The pet carries the BP it
holds as ``bp`` (GamePet.set_attributes keeps it across an evolution, full
for a form that had none).

**The Air Signal** (``ui.minigames.air_signal``) is the Burst's light-sensor
minigame: point the device at a light, block the light with a hand while a
shadow crosses the middle of the screen. Each wave that scores is a point
(the owner calls them "blocks" while developing; the game says only "Air
Signal", owner 2026-12-03). Its result runs 0-15 (the owner's readings and
recordings, 2026-12-02, utilities/IC/burst minigame/):

    0-3    nothing
    4-8    Aura (8: the bar inverts and the sound changes)
    9-11   Burst Evolution 1   (9.mp4: MegaSeadramon -> Leviamon, Wikimon's "Level 1";
                                capture 2930, 9 blocks: Leviamon, 22, Dark)
    12-14  Burst Evolution 2   (12.mp4: MegaSeadramon -> Boltmon, its "Level 2";
                                capture 2931, 12 blocks: Boltmon, 17, Dark)
    15     F-Burst: the Full Burst Evolution AND an Aura (owner, 2026-12-02:
           "F-Burst is 15 air signal blocks"; capture 2927, "F-Burst type 2
           plus aura": Boltmon, MegaSeadramon's Full Burst and Level 2 alike)

An earlier reading put the F-Burst at 10; the owner's later one says 15, and
capture 2927's shots (24444) are not 10's row (13333), so 10 is Burst
Evolution 1 as their first table had it.

Which form a result gives is the module's: a temporary evolution of type
"Burst" names the results that give it (``air_signal``, [min, max]); the
first whose range holds the result wins (``utils.xros_utils.burst_evolution_for``):
the iC writes its Full Burst first, [15, 15], then Level 1 [9, 11] and
Level 2 [12, 14] (an Ultimate's Burst Mode [9, 15] for all three).

**In battle** (owner, 2026-12-02/03) the Burst first shows a prompt: A, or
nothing at all, skips it and the battle charges as the iC does (READY, the
RPM); a wave plays the Air Signal *instead of* the RPM, never both, and the
battle throws the result's own row (``PATTERNS``). MegaSeadramon's captures
send those shots, starting at a round of their own: 2930 (9) 13333 as read,
2931 (12) 23441 for 34412, 2747 (an Aura, 7 or 8) 42444 (``battle_row``).
MirageGaogamon's do not (2026-12-03: 2933 and 2937, Auras, 44222 and 42422;
2934 a Burst Evolution 1, 33333; 2936 the Full Burst, 34434): open, so the
rows stand. A Burst lasts one battle (owner, 2026-12-03): its form and its
Aura end with it, a round of a run too, and the next battle offers the Air
Signal again.

**The Aura is for battle** (owner, 2026-12-03: "we should expect power
bonuses"). On the wire it adds 15 to packet 3 and leaves packet 2 alone
(three captures: 2747, 2933, 2937), exactly as an Attack +1 weapon of the
Digimon's own family does (``IC.FAMILY_WEAPON_POWER``), and such a weapon
adds 1 to every hit that lands. So an Air Signal Aura gives ``AURA_ATTACK``
(INFERENCE). The 10X/20X Aura item put nothing on the wire (battle 84): it
stays a look.

**BP.** The Air Signal training earns them (``AWARDS``; owner's readings: on
2026-12-02 a result of 0 gave 0 BP, 1 gave 5, 8 gave 10; on 2026-12-06, read
off the BP screen before and after, 6 gave 5, 9 and 11 gave 15, 14 gave 20 and
the F-Burst's 15 gave 50, 65 to 115, where their first word had been 40); the
results between are ASSUMED from their neighbours. A battle's Air Signal spends them by its
outcome (``COSTS``), so a pet whose BP cannot pay for a result cannot reach
it.
"""
import random

#: The Air Signal's best result (the F-Burst)
MAX_RESULT = 15
#: The outcomes, by result
NOTHING, AURA, BURST_1, BURST_2, FULL_BURST = "nothing", "aura", "burst1", "burst2", "fullburst"
OUTCOMES = ((0, 3, NOTHING), (4, 8, AURA), (9, 11, BURST_1), (12, 14, BURST_2), (15, 15, FULL_BURST))
#: The outcomes that Burst Evolve, and the level each shows (3: the Full Burst)
BURST_LEVELS = {BURST_1: 1, BURST_2: 2, FULL_BURST: 3}
#: The outcomes that wrap the Digimon in an Aura (the F-Burst with its form)
AURA_OUTCOMES = (AURA, FULL_BURST)
#: The result where the bar inverts and the sound changes (owner's reading)
INVERT_AT = 8
#: What the outcome is called on screen
OUTCOME_WORDS = {NOTHING: "", AURA: "AURA", BURST_1: "BURST", BURST_2: "BURST", FULL_BURST: "F-BURST"}
#: Each result's own five shots: the owner's readings off the minigame,
#: 2026-12-02; 15's off capture 2927 (the F-Burst, its one battle). The
#: digits are the RPM's row values (1-3 that many shots, 4 the critical).
PATTERNS = {
    0: (1, 1, 1, 1, 1), 1: (3, 1, 3, 3, 3), 2: (1, 3, 3, 3, 3), 3: (1, 3, 3, 3, 3),
    4: (3, 2, 1, 4, 4), 5: (3, 1, 4, 4, 2), 6: (3, 4, 1, 2, 4), 7: (4, 4, 2, 4, 4),
    8: (2, 4, 4, 4, 4), 9: (1, 3, 3, 3, 3), 10: (1, 3, 3, 3, 3), 11: (1, 3, 3, 3, 3),
    12: (3, 4, 4, 1, 2), 13: (2, 1, 4, 4, 3), 14: (1, 3, 4, 2, 4), 15: (2, 4, 4, 4, 4),
}
#: BP the Air Signal training gives, by result (first, last, BP). Read: 0 ->
#: 0, 1 -> 5, 8 -> 10 (owner, 2026-12-02); 6 -> 5, 9 -> 15, 11 -> 15, 14 -> 20,
#: 15 -> 50 (owner, 2026-12-06, before and after on the BP screen). 2-5, 7,
#: 10, 12 and 13 ASSUMED from their neighbours (7 could be 10: the bar turns
#: at 8).
AWARDS = ((0, 0, 0), (1, 7, 5), (8, 8, 10), (9, 11, 15), (12, 14, 20), (15, 15, 50))
#: BP a battle's Air Signal spends, by result (first, last, BP): an Aura 10
#: (capture 2937, a 6: 10 BP), every Burst Evolution 20, the Full Burst too
#: (owner, 2026-12-03); nothing (0-3) ASSUMED free.
COSTS = ((0, 3, 0), (4, 8, 10), (9, 15, 20))
#: What an Air Signal Aura adds to every hit that lands: an Attack +1
#: weapon's (``IC.FAMILY_WEAPON_ATTACK[1]``), whose packet 3 it sends
#: (INFERENCE, 2026-12-03).
AURA_ATTACK = 1


def clamp_result(result) -> int:
    try:
        return max(0, min(MAX_RESULT, int(result)))
    except (TypeError, ValueError):
        return 0


def outcome(result) -> str:
    """NOTHING, AURA, BURST_1, BURST_2 or FULL_BURST for an Air Signal result."""
    result = clamp_result(result)
    for low, high, name in OUTCOMES:
        if low <= result <= high:
            return name
    return NOTHING


def pattern(result) -> list:
    """The five shots *result* gives, as the minigame shows them."""
    return list(PATTERNS[clamp_result(result)])


def battle_row(result, rng=None) -> list:
    """The five shots a battle throws after an Air Signal of *result*: its
    row, from a round of its own (the captures start it at the first or the
    second; INFERENCE: any)."""
    row = pattern(result)
    start = (rng or random).randrange(len(row))
    return row[start:] + row[:start]


def award(result) -> int:
    """The BP an Air Signal of *result* is worth in training (``AWARDS``)."""
    result = clamp_result(result)
    return next((bp for low, high, bp in AWARDS if low <= result <= high), 0)


def cost(result) -> int:
    """The BP an Air Signal of *result* spends in battle (``COSTS``)."""
    result = clamp_result(result)
    return next((bp for low, high, bp in COSTS if low <= result <= high), 0)


def burst_points(pet) -> int:
    """*pet*'s BP maximum (its form's ``burst_points``; 0: none)."""
    real = getattr(pet, "pet", pet)
    try:
        return max(0, int(getattr(real, "burst_points", 0) or 0))
    except (TypeError, ValueError):
        return 0


def bp(pet) -> int:
    """The BP *pet* holds, within its maximum."""
    real = getattr(pet, "pet", pet)
    try:
        held = int(getattr(real, "bp", 0) or 0)
    except (TypeError, ValueError):
        held = 0
    return max(0, min(held, burst_points(real)))


def has_bp(pet) -> bool:
    """Whether *pet*'s form has Burst Points at all (the Air Signal's
    Digimon; Status shows the meter only for these)."""
    return burst_points(pet) > 0


def max_points(pet) -> int:
    """The best result *pet*'s BP can pay for in battle."""
    held = bp(pet)
    return max((r for r in range(MAX_RESULT + 1) if cost(r) <= held), default=0)


def can_play(pet) -> bool:
    """Whether the Burst offers *pet* the Air Signal before a battle: it has
    BP and they pay for an Aura at least (ASSUMED: below that it could only
    score nothing)."""
    return has_bp(pet) and outcome(max_points(pet)) != NOTHING


def spend(pet, result) -> int:
    """Pay for an Air Signal *result* in battle (``COSTS``); returns the BP
    spent."""
    real = getattr(pet, "pet", pet)
    paid = min(bp(real), cost(result))
    real.bp = bp(real) - paid
    return paid


def earn(pet, result) -> int:
    """The Air Signal training's BP for *result*; returns the BP gained."""
    real = getattr(pet, "pet", pet)
    gain = max(0, min(burst_points(real) - bp(real), award(result)))
    real.bp = bp(real) + gain
    return gain


def carry_over(previous_max, held, new_max) -> int:
    """The BP a pet holds after it becomes a form with *new_max*: what it
    held, within the new maximum; full when the old form had none (a Baby I
    becoming a Burst Digimon). Unknown on the device: ASSUMED."""
    new_max = max(0, int(new_max or 0))
    if held is None or int(previous_max or 0) <= 0:
        return new_max
    return max(0, min(int(held), new_max))
