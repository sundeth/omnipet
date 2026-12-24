"""
Event Communication: the Digimon Twin's EVENT link (TWIN_TODO, "Engine
features" 1; TWIN_RESEARCH, "Event Communication" and "Event Communications
on video (2026-11-06)").

Pets of one module with ``event_communication`` link (owner, 2026-11-06):
two or more in the party link all together, one roll for the group, the
extras each playing one side's part (``sides``); a single one links with a
real Twin through a serial (DCom) adapter, and so does one picked from the
party whenever an adapter is connected (``mode``; the wire is
``battle.dcom.twin_event``). The module's ``event_communication_outcomes``
rows are {outcome, item, chance, cross_version}:

  cross_version  which links the row is for: true, pets from different
                 devices (devices.json ``device_version``: an L with an R;
                 a group with both devices in it); false, all from the same
                 device. The device, not the gameplay ``version``: an L
                 Digitama's pet and an L Special Digitama's are both the L.
  chance         the row's weight in the one roll an Event makes (a side's
                 chances need not add up to 100).
  outcome        fill_hunger    every pet ends full (the Giant Meat)
                 fill_strength  every pet at its Strength cap (the Sandbag)
                 item           the Random Feed. The item rows of a side are
                                one outcome, at their chances summed; then
                                each pet draws its own item, weighted by the
                                same chances (the two Twins drew different
                                items in 6 of the video's 7 Feeds).
                 egg            the special Digitama: the unlock the row's
                                ``item`` names, else the ``special_key`` of
                                the module's Digitama that carries one.
                 nothing        only the Event.

Every Event, whatever the outcome, in this order: each pet pays what a
battle costs it (owner, 2026-11-02: an Event costs a Hunger as a battle
does) and counts it (``event_communications``, read by the routes'
``event_communication`` criterion); then the outcome; then what crosses the
link (nhoko; owner 2026-11-06): a sick pet makes the others sick, and a
Burpmon makes the others Burpmon too. **A Burpmon in the link (owner, on
two real Twins, 2026-12-06):** the Event is always the same-device one, the
Banana, for every pet ("if one side is burpmon, both get the banana",
whatever the devices), and every pet in it ends at 80 g, the one that was
much lower too ("they both went to 80g").

A Random Feed's item is applied at once (owner, on the devices,
2026-12-06: "it does apply the food effect for the main stat, but ... the
meat event does not change weight"): its Hunger and Strength changes, never
its weight (nor the injury rate, which the screen does not show), and it is
also put in the inventory as before (the device keeps it in its feed menu).

Who can link (``block_reason``): Baby II or later (the manual:
幼年期2から通信可能; a Baby I refused, owner 2026-11-01), alive, not asleep,
not injured (a sick pet can: the manual's Treatment page). All share the
module.

A special food is one more item in the inventory, gone at midnight (owner,
2026-11-21: it does not replace Protein, which could affect other modules);
a Bomb counts for the pet that drew it as it is received
(``counts_on_receive``). The egg is left once per pet's device, for the next
hatch, like a G-Cell Fragment's (``care_rules.EVENT_EGG_KEY``).

Not modelled yet (TWIN_TODO): the iC (D-VICE) link.
"""

import random
import time
from dataclasses import dataclass, field
from typing import Optional

from utils import ailments, care_rules, evolution_rules

OUTCOMES = ("fill_hunger", "fill_strength", "item", "egg", "nothing")
#: Baby II: the first stage that may link.
MIN_STAGE = 2
#: The weight a Burpmon passes on (constants.BURPMON_WEIGHT).
BURPMON_WEIGHT = 80
#: The stats a Random Feed's item changes at once, in the Event itself
APPLIED_AT_ONCE = ("hunger", "strength")


@dataclass
class EventResult:
    """One Event: its outcome and what it did."""
    outcome: str = "nothing"
    cross: bool = False
    items: tuple = ("", "")          # the item each pet drew (outcome "item"), in order
    unlock: str = ""                 # the unlock the egg opened (outcome "egg")
    sickened: list = field(default_factory=list)   # pets the link made sick
    burpmon: list = field(default_factory=list)    # pets the link made Burpmon


# ----------------------------------------------------------------------------
# Who can link
# ----------------------------------------------------------------------------

def enabled(module) -> bool:
    return bool(module is not None and getattr(module, "event_communication", False))


def block_reason(pet) -> Optional[str]:
    """Why *pet* cannot link, or None."""
    state = getattr(pet, "state", "")
    if state in ("dead", "dying"):
        return "dead"
    if int(getattr(pet, "stage", 0) or 0) < MIN_STAGE:
        return f"stage={getattr(pet, 'stage', 0)}"
    if ailments.doses(pet, "injury") > 0:
        return "injured"
    if state == "nap":
        return "asleep"
    return None


def group_reason(pets, module) -> Optional[str]:
    """Why *pets* cannot link together, or None."""
    pets = list(pets or [])
    if len(pets) < 2 or any(pet is None for pet in pets) or len({id(p) for p in pets}) < len(pets):
        return "two pets needed"
    if len({getattr(pet, "module", None) for pet in pets}) > 1:
        return "different modules"
    if not enabled(module):
        return "no event communication"
    for pet in pets:
        reason = block_reason(pet)
        if reason:
            return f"{getattr(pet, 'name', '?')}: {reason}"
    return None


def link_reason(pet, module) -> Optional[str]:
    """Why *pet* cannot link with a real device, or None."""
    if pet is None:
        return "a pet needed"
    if not enabled(module) or getattr(pet, "module", None) != getattr(module, "name", None):
        return "no event communication"
    reason = block_reason(pet)
    return f"{getattr(pet, 'name', '?')}: {reason}" if reason else None


def candidates(pets, module) -> list:
    """The pets of *module* among *pets*, in order (the ones that cannot link
    included: the view shows them greyed)."""
    name = getattr(module, "name", None)
    return [pet for pet in pets if getattr(pet, "module", None) == name]


#: What the Specials hub's Event does (owner, 2026-11-06):
#:   none     no pet of the module in the party: no Event tile
#:   offline  one pet and no serial adapter: the tile, disabled
#:   serial   an adapter is connected: one pet (picked when there are
#:            several) links with a real Twin
#:   local    two or more and no adapter: they link together
NONE, OFFLINE, SERIAL, LOCAL = "none", "offline", "serial", "local"


def mode(pets, module, serial=None) -> str:
    """How the module's pets among *pets* link; *serial* whether an adapter
    is connected (looked up when None)."""
    if not enabled(module):
        return NONE
    count = len(candidates(pets, module))
    if count == 0:
        return NONE
    if serial is None:
        serial = serial_available()
    if serial:
        return SERIAL
    return LOCAL if count >= 2 else OFFLINE


#: The adapter scan is a USB enumeration: cached briefly, since the hub
#: asks for every module it lists.
_SERIAL_CACHE = {"at": None, "found": False}
SERIAL_CACHE_SECONDS = 2.0


def serial_available() -> bool:
    """Whether a serial (DCom) adapter is plugged in: one the DCom view
    would offer (``DComController.find_dcom_devices``)."""
    now = time.monotonic()
    if _SERIAL_CACHE["at"] is not None and now - _SERIAL_CACHE["at"] < SERIAL_CACHE_SECONDS:
        return _SERIAL_CACHE["found"]
    try:
        from battle.dcom.dcom_controller import DComController
        found = bool(DComController().find_dcom_devices())
    except Exception:
        found = False
    _SERIAL_CACHE.update(at=now, found=found)
    return found


# ----------------------------------------------------------------------------
# The roll
# ----------------------------------------------------------------------------

def device_version(pet, module):
    """The device *pet* hatched on: its own ``device_version``, else the one
    devices.json gives its version, else the version itself."""
    value = getattr(pet, "device_version", None)
    if value is not None:
        return int(value)
    return device_for_version(module, getattr(pet, "version", None))


def device_for_version(module, version):
    """The device_version of the device whose eggs hatch *version*, else
    the version itself."""
    for device in getattr(module, "devices", None) or []:
        if any(egg.get("version") == version for egg in device.get("eggs") or []):
            if device.get("device_version") is not None:
                return int(device["device_version"])
    return version


def group_cross(pets, module) -> bool:
    """Whether the group mixes devices (an L with an R)."""
    return len({device_version(pet, module) for pet in pets}) > 1


def sides(pets, module):
    """The two sides of a group's Event, (left, right): the first pet's
    device on the left, the other device on the right; a group from one
    device split in half, the extra on the left (owner, 2026-11-06: three
    in a Feed, two on the left and one on the right)."""
    pets = list(pets)
    if not pets:
        return [], []
    first = device_version(pets[0], module)
    left = [pet for pet in pets if device_version(pet, module) == first]
    right = [pet for pet in pets if device_version(pet, module) != first]
    if not right:
        half = (len(pets) + 1) // 2
        left, right = pets[:half], pets[half:]
    return left, right


def _chance(row) -> float:
    try:
        return max(0.0, float(row.get("chance", 0) or 0))
    except (TypeError, ValueError):
        return 0.0


def rows_for(module, cross) -> list:
    """The outcome rows for pets from different devices (*cross*) or the
    same one, with a chance above 0."""
    rows = []
    for row in getattr(module, "event_communication_outcomes", None) or []:
        if not isinstance(row, dict) or row.get("outcome") not in OUTCOMES:
            continue
        if bool(row.get("cross_version", True)) != bool(cross) or _chance(row) <= 0:
            continue
        rows.append(row)
    return rows


def _weighted(rows, rng):
    total = sum(_chance(row) for row in rows)
    if total <= 0:
        return None
    pick = rng.random() * total
    for row in rows:
        pick -= _chance(row)
        if pick < 0:
            return row
    return rows[-1]


def egg_unlock(module, row=None) -> str:
    """The unlock the egg outcome opens: the row's item, else the
    ``special_key`` of the module's Digitama (stage 0) that carries one."""
    named = str((row or {}).get("item") or "").strip()
    if named:
        return named
    eggs = getattr(module, "get_monsters_by_stage", None)
    for monster in (eggs(0) if callable(eggs) else []) or []:
        if monster.get("special_key"):
            return monster["special_key"]
    return ""


def draw_items(module, cross, count, rng=None) -> tuple:
    """*count* Random Feed items, one per pet, from the side's item rows."""
    rng = rng or random
    item_rows = [row for row in rows_for(module, cross) if row["outcome"] == "item"]
    if not item_rows:
        return ("",) * count
    return tuple(str(_weighted(item_rows, rng).get("item") or "") for _ in range(count))


def roll(module, cross, rng=None, count=2) -> EventResult:
    """Draw an Event's outcome for pets from different devices (*cross*) or
    the same one; a Feed draws *count* items, one per pet."""
    rng = rng or random
    rows = rows_for(module, cross)
    item_rows = [row for row in rows if row["outcome"] == "item"]
    # The item rows draw as one outcome, the Random Feed.
    choices = [row for row in rows if row["outcome"] != "item"]
    if item_rows:
        choices.append({"outcome": "item", "chance": sum(_chance(r) for r in item_rows)})
    chosen = _weighted(choices, rng)
    if chosen is None:
        return EventResult("nothing", cross)
    outcome = chosen["outcome"]
    if outcome == "item":
        return EventResult("item", cross, items=draw_items(module, cross, count, rng))
    if outcome == "egg":
        return EventResult("egg", cross, unlock=egg_unlock(module, chosen))
    return EventResult(outcome, cross)


# ----------------------------------------------------------------------------
# What it does
# ----------------------------------------------------------------------------

def _pay(pet, module):
    """A battle's cost (the module's ``battle_cost_type``/``_amount``), never
    below 0. No weight is shed: that is a battle's own."""
    cost_type = getattr(module, "battle_cost_type", "Nothing")
    amount = getattr(module, "battle_cost_amount", 0) or 0
    if cost_type == "Hunger":
        pet.hunger = max(0, int(getattr(pet, "hunger", 0) or 0) - int(amount))
    elif cost_type == "DP":
        pet.dp = max(0, (getattr(pet, "dp", 0) or 0) - amount)


def _strength_cap(pet):
    cap = getattr(pet, "strength_cap", None)
    if callable(cap):
        return cap()
    return int(getattr(pet, "stomach", 0) or 0)


def _give_item(module, name):
    """One of the module's item *name* into the inventory. False when the
    module has no such item."""
    from utils.inventory_utils import add_to_inventory, get_item_by_name
    item = get_item_by_name(getattr(module, "name", ""), name)
    if item is None:
        return False
    add_to_inventory(item.id, 1)
    return True


def _count_received(pet, module, name):
    """An item that counts when received counts now, for the pet that drew
    it (the Twin's Bomb)."""
    if evolution_rules.counts_on_receive(module, name):
        uses = dict(getattr(pet, "item_uses", None) or {})
        uses[name] = uses.get(name, 0) + 1
        pet.item_uses = uses


def apply_at_once(pet, module, name):
    """The Event's own part of a Random Feed item *name*: its Hunger and
    Strength changes (APPLIED_AT_ONCE), the item's main one and its extra
    ones, never its weight. Returns whether anything changed."""
    from utils.inventory_utils import get_item_by_name
    item = get_item_by_name(getattr(module, "name", ""), name)
    if item is None or getattr(item, "effect", "") != "status_change":
        return False
    from utils import item_effects
    changes = [(getattr(item, "status", ""), getattr(item, "amount", 0))]
    changes += [(row.get("status", ""), row.get("amount", 0)) for row in getattr(item, "extra_effects", None) or []
                if row.get("effect") == "status_change"]
    changed = False
    for status, amount in changes:
        if status in APPLIED_AT_ONCE and amount:
            changed = item_effects.apply_status(pet, status, amount) or changed
    return changed


def receive_item(pet, module, name, log=None) -> bool:
    """One of *module*'s item *name* received by *pet* over a link: into
    the inventory, and counted now if it counts when received (an Event's
    item; the Bomb of the Twin's D-VICE link). False when the module has no
    such item."""
    if _give_item(module, name):
        _count_received(pet, module, name)
        return True
    if log:
        log(f"[Event] {getattr(module, 'name', '?')} has no item {name}")
    return False


def _leave_one_time_eggs(module, key, pets):
    """Each pet's device leaves its egg of *key* for the next hatch, once:
    a second Event before then stocks nothing."""
    from core import game_globals
    held = getattr(game_globals, "gcell_fragments", None)
    if held is None:
        held = game_globals.gcell_fragments = []
    versions = [egg.get("version") for egg in module.get_monsters_by_stage(0)
                if egg.get("special_key") == key]
    left = False
    for pet in pets:
        device = device_version(pet, module)
        for version in versions:
            if device_for_version(module, version) == device:
                entry = f"{module.name}@{version}"
                if entry not in held:
                    held.append(entry)
                left = True
    return left


def _open_egg(module, name, pets=()):
    """The egg: left once for the next hatch where it is a one-time egg,
    else the unlock *name*, whatever its type in module.json."""
    if name in care_rules.ONE_TIME_EGG_KEYS:
        return _leave_one_time_eggs(module, name, pets)
    from utils.utils_unlocks import unlock_item
    for unlock in getattr(module, "unlocks", None) or []:
        if unlock.get("name") == name:
            unlock_item(module.name, unlock.get("type"), name)
            return True
    return False


def _make_sick(pet):
    add = getattr(pet, "add_ailment", None)
    if callable(add):
        return add("sick")
    return ailments.onset(pet, "sick")


def is_burpmon(pet, module):
    """Whether *pet* is a Burpmon (the module's 99 g effect, over 80 g)."""
    if getattr(module, "care_99g_effect", "") != "Burpmon":
        return False
    return bool(getattr(pet, "burpmon_active", False)) or \
        int(getattr(pet, "weight", 0) or 0) > BURPMON_WEIGHT


def _make_burpmon(pet):
    pet.weight = BURPMON_WEIGHT
    become = getattr(pet, "become_burpmon", None)
    if callable(become):
        become()
    else:
        pet.burpmon_active = True


def apply(result, pets, module, log=None) -> EventResult:
    """Carry *result* out on *pets* (see the module docstring for the
    order); ``result.items`` holds one item per pet, in order. Returns
    *result*, its spread lists filled in. A single pet (a link with a real
    Twin) catches nothing: what the other device carries is not read."""
    pets = list(pets)
    sick_before = [ailments.doses(pet, "sick") > 0 for pet in pets]
    burpmon_before = [is_burpmon(pet, module) for pet in pets]

    for pet in pets:
        _pay(pet, module)
        pet.event_communications = int(getattr(pet, "event_communications", 0) or 0) + 1

    if result.outcome == "fill_hunger":
        for pet in pets:
            pet.hunger = max(int(getattr(pet, "hunger", 0) or 0), care_rules.hunger_cap(pet))
    elif result.outcome == "fill_strength":
        for pet in pets:
            if not care_rules.burpmon(pet):
                pet.strength = max(int(getattr(pet, "strength", 0) or 0), _strength_cap(pet))
    elif result.outcome == "item":
        for pet, name in zip(pets, result.items):
            if name:
                receive_item(pet, module, name, log)
                apply_at_once(pet, module, name)
    elif result.outcome == "egg":
        if not (result.unlock and _open_egg(module, result.unlock, pets)) and log:
            log(f"[Event] {getattr(module, 'name', '?')}: no unlock {result.unlock or '(none)'}")

    # What crosses the link reaches every other pet in it.
    for index, pet in enumerate(pets):
        others = [k for k in range(len(pets)) if k != index]
        if any(sick_before[k] for k in others) and not sick_before[index] and _make_sick(pet):
            result.sickened.append(pet)
        if any(burpmon_before[k] for k in others) and not burpmon_before[index]:
            _make_burpmon(pet)
            result.burpmon.append(pet)
    # With a Burpmon in it, every pet in the Event ends at 80 g.
    if any(burpmon_before):
        for pet in pets:
            pet.weight = BURPMON_WEIGHT
    return result


def table_cross(pets, module) -> bool:
    """Which table the Event rolls on: the cross one for pets of different
    devices, unless a Burpmon is among them (then the same-device one, the
    Banana, for all)."""
    return group_cross(pets, module) and not any(is_burpmon(pet, module) for pet in pets)


def run(pets, module, rng=None, log=None) -> Optional[EventResult]:
    """One Event among *pets*: None when they cannot link."""
    pets = list(pets)
    reason = group_reason(pets, module)
    if reason:
        if log:
            log(f"[Event] Refused: {reason}")
        return None
    result = roll(module, table_cross(pets, module), rng, count=len(pets))
    apply(result, pets, module, log)
    if log:
        items = f" {result.items}" if result.outcome == "item" else ""
        log(f"[Event] {' + '.join(p.name for p in pets)} "
            f"({'cross' if result.cross else 'same'} device): {result.outcome}{items}"
            f"{' ' + result.unlock if result.unlock else ''}")
    return result


def describe(result, pets) -> list:
    """The lines the result screen shows."""
    if result is None:
        return ["No link."]
    pets = list(pets)
    full = {1: "Full.", 2: "Both are full."}.get(len(pets), "All are full.")
    lines = {
        "fill_hunger": ["Giant Meat!", full],
        "fill_strength": ["Sandbag!", "Strength MAX."],
        "egg": ["Azulongmon!", "A Special Digitama."],
        "nothing": ["Event over."],
    }.get(result.outcome)
    if result.outcome == "item":
        lines = ["Random Feed!"]
        for pet, item in zip(pets, result.items):
            lines.append(f"{pet.name}: {item or 'nothing'}")
    for pet in result.sickened:
        lines.append(f"{pet.name} caught it.")
    for pet in result.burpmon:
        lines.append(f"{pet.name}: Burpmon!")
    return lines
