"""
The room's temperature and its AC (2026-12-18; the DinoKun's Temperature,
owner D16; the AC in the Sleep scene and the temperature on its clock, owner
2026-12-18). Shared by the game (GamePet, the Sleep scene, Status) and the
Android offline copy (services.android_pet_rules), so the two cannot drift
apart.

One room for the party: one temperature, one AC. It matters only to Digimon
whose module's ``visible_stats`` names "Temperature" (the DinoKun); with none
in the party the room stands still and nothing shows it.

    the room   ``game_globals.room`` (the Android checkpoint carries it):
               temp    whole degrees C (a new room 25, seen)
               ac      the AC on
               rate    degrees an hour the room warms this hour
               left    minutes left of that hour
               heat    the part of a degree under way
               seed    the room's own stream of hourly rates, and
               hours   the hours drawn from it: each rate is the room's,
                       not the caller's random stream, so the open game
                       and the Android copy (which carries the room over)
                       warm it alike (2026-12-22: the two drew from
                       different streams and a room near hot called at
                       different minutes)
    drift      while any such Digimon is awake (the first of them in the
               party moves it, once a minute): AC off, the room warms
               `rate` degrees an hour, a new rate of 0-3 each hour at random
               (ours, inside the 0-8 a fan gives), up to 40 (ours); AC on, a
               degree cooler every 10 minutes (ours), down to 10, so an AC
               left on chills the room. Asleep, nothing moves.
    too cold   the AC switched off while someone is too cold brings the room
               straight back to 25 (the owner's unit, 2026-12-21: off at 12,
               it read 25)
    comfort    module.json care_temperature_hot (default 32) and
               care_temperature_cold (default 12): at or past either the
               Digimon is uncomfortable (the degrees the owner's unit calls
               at, 2026-12-21)
    a Digimon  awake and uncomfortable, it calls; care_temperature_mistake_time
               minutes ignored (default 10, as hunger's) are one care mistake;
               care_temperature_sick_time awake minutes (default 60, ours)
               make it sick. Each happens once until the room is comfortable
               again.

The pet keeps ``temperature_mistake_timer`` and ``temperature_minutes`` (read
with defaults: old saves need no migration).
"""

import random
import zlib

from core import pet_stats

LABEL = "Temperature"
START, FLOOR, CEILING = 25, 10, 40
#: Minutes the AC takes to cool the room a degree
AC_MINUTES = 10
#: The most degrees an hour the room warms with the AC off
WARM_MAX = 3
DEFAULT_HOT, DEFAULT_COLD = 32, 12
DEFAULT_MISTAKE, DEFAULT_SICK = 10, 60


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------
# The room
# --------------------------------------------------------------------------

def new_room():
    return {"temp": START, "ac": False, "rate": 0, "left": 0, "heat": 0.0}


def ensure(room):
    """*room* with every key (an old save has none: a new room). A room
    without a seed (a new one, or a save from before 2026-12-22) takes one
    read off its own values: the open game and the Android copy may each
    fill the same empty room, and must agree. Nothing here touches the
    global random stream (the Android forecast keeps it untouched)."""
    if not isinstance(room, dict):
        room = {}
    for key, value in new_room().items():
        room.setdefault(key, value)
    if "seed" not in room:
        room["seed"] = zlib.crc32(repr(
            (_int(room["temp"]), bool(room["ac"]), _int(room["rate"]), _int(room["left"]),
             round(float(room["heat"] or 0), 6))).encode())
    room.setdefault("hours", 0)
    return room


def _next_rate(room):
    """The rate of the room's next hour, from its own stream."""
    room["hours"] = _int(room.get("hours")) + 1
    return random.Random(f"{room['seed']}:{room['hours']}").randint(0, WARM_MAX)


def temperature(room) -> int:
    return _int(ensure(room)["temp"], START)


def set_ac(room, on, feel="") -> bool:
    """Switch the AC; whether it changed. The degree under way starts again.
    *feel* is how the room feels to the party (feels()): switched off while
    too cold, the room goes straight back to START."""
    room = ensure(room)
    on = bool(on)
    if room["ac"] == on:
        return False
    room["ac"] = on
    room["heat"] = 0.0
    if not on and feel == "cold":
        room["temp"] = START
    return True


def advance(room, minutes, awake, rng):
    """*minutes* of the room's drift (above); *awake* whether any such
    Digimon is awake. Each hour's rate is the room's own (`_next_rate`);
    *rng* is no longer read. Whether the degrees changed."""
    room = ensure(room)
    if not awake or minutes <= 0:
        return False
    before = room["temp"]
    for _ in range(int(minutes)):
        if room["ac"]:
            room["heat"] += 1.0 / AC_MINUTES
            while room["heat"] >= 1.0 - 1e-9:
                room["heat"] -= 1.0
                room["temp"] = max(FLOOR, room["temp"] - 1)
        else:
            if room["left"] <= 0:
                room["rate"] = _next_rate(room)
                room["left"] = 60
            room["left"] -= 1
            room["heat"] += room["rate"] / 60.0
            while room["heat"] >= 1.0 - 1e-9:
                room["heat"] -= 1.0
                room["temp"] = min(CEILING, room["temp"] + 1)
    return room["temp"] != before


def text(room, degree="°") -> str:
    """"25°C" (*degree* "" where the font has no degree sign)."""
    return f"{temperature(room)}{degree}C"


# --------------------------------------------------------------------------
# Who feels it
# --------------------------------------------------------------------------

def shown(module) -> bool:
    """Whether *module*'s Digimon feel the room (visible_stats)."""
    stats = pet_stats.parse_visible_stats(getattr(module, "visible_stats", None) if module else None)
    return pet_stats.shows_stat(stats, LABEL)


def _alive(pet):
    return pet is not None and getattr(pet, "state", "") != "dead" and _int(getattr(pet, "stage", 0)) > 0


def feeling(pets, get_module):
    """The party's Digimon that feel the room (alive, hatched)."""
    out = []
    for pet in pets or ():
        if not _alive(pet):
            continue
        try:
            module = get_module(pet.module)
        except Exception:
            module = None
        if shown(module):
            out.append(pet)
    return out


def in_use(pets, get_module) -> bool:
    """Whether the room matters to anyone in the party (the Sleep scene's
    AC and clock, the weather)."""
    return bool(feeling(pets, get_module))


def minute(pet, pets, get_module, room, minutes, rng) -> bool:
    """A Digimon's minute moves the room when it is the first in the party
    that feels it, while any of them is awake."""
    who = feeling(pets, get_module)
    if not who or who[0] is not pet:
        return False
    awake = any(getattr(p, "state", "") != "nap" for p in who)
    return advance(room, minutes, awake, rng)


def comfort(module):
    """(cold, hot): at or past either the Digimon is uncomfortable."""
    return (_int(getattr(module, "care_temperature_cold", DEFAULT_COLD), DEFAULT_COLD),
            _int(getattr(module, "care_temperature_hot", DEFAULT_HOT), DEFAULT_HOT))


def feels(pet, module, room) -> str:
    """"hot", "cold" or "" for *pet* in *room*."""
    if not shown(module):
        return ""
    cold, hot = comfort(module)
    degrees = temperature(room)
    return "hot" if degrees >= hot else "cold" if degrees <= cold else ""


def mistake_time(module) -> int:
    return max(0, _int(getattr(module, "care_temperature_mistake_time", DEFAULT_MISTAKE), DEFAULT_MISTAKE))


def sick_time(module) -> int:
    return max(0, _int(getattr(module, "care_temperature_sick_time", DEFAULT_SICK), DEFAULT_SICK))


def tick(pet, module, room, sleeping):
    """A minute of *pet* in *room*: (care mistake now, sick now). Awake and
    uncomfortable its call runs to one care mistake and its minutes to one
    sickness; comfortable, both start again; asleep, they wait."""
    if not shown(module) or _int(getattr(pet, "stage", 0)) <= 0:
        return False, False
    if not feels(pet, module, room):
        pet.temperature_mistake_timer = 0
        pet.temperature_minutes = 0
        return False, False
    if sleeping:
        return False, False
    mistake = sick = False
    timer, limit = _int(getattr(pet, "temperature_mistake_timer", 0)), mistake_time(module)
    if limit and timer < limit:
        timer += 1
        mistake = timer == limit
    pet.temperature_mistake_timer = timer
    spent, until = _int(getattr(pet, "temperature_minutes", 0)), sick_time(module)
    if until and spent < until:
        spent += 1
        sick = spent == until
    pet.temperature_minutes = spent
    return mistake, sick


def calling(pet, module, room) -> bool:
    """Whether *pet* calls about the room: uncomfortable, its care mistake
    not come yet."""
    limit = mistake_time(module)
    return bool(limit and feels(pet, module, room)
                and _int(getattr(pet, "temperature_mistake_timer", 0)) < limit)
