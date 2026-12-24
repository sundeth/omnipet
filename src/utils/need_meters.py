"""
Need meters beside Hunger and Strength (2026-12-18; the DinoKun's Thirst
and Happiness, owner D16; any module can use them). Shared by the game
(GamePet) and the Android offline copy (services.android_pet_rules), so the
two cannot drift apart.

A meter exists for a pet only where its module's ``visible_stats`` names it
("Thirst", "Happiness"): there it drains, calls, costs care mistakes, can
kill and is shown; anywhere else its value means nothing and an item filling
it is refused. Each works as Hunger does:

  monster.json  <meter>_loss        minutes one point lasts in this form;
                                    0: it never drains
  module.json   care_<meter>_max    the meter's top (default 4)
                care_<meter>_mistake_time  minutes an empty meter calls
                                    (awake) before one care mistake; 0: the
                                    meter is no basic need: empty, it never
                                    calls, costs nothing and holds up no
                                    evolution (the DinoKun's Happiness;
                                    owner, 2026-12-19: "only thirst and
                                    hunger are basic needs")
                death_<meter>_timer awake minutes empty that kill; 0: never
  the pet       <meter>             the value; a new pet starts at 0 and
                                    calls, as its Hunger does
                _cd_<meter>         minutes to the next point lost
                <meter>_mistake_timer   the call's minutes (stops at the
                                    care mistake until the meter is filled)
                <meter>_empty_minutes   awake minutes empty, for the death

The meters drain awake only, with Hunger's speed-ups (a failed evolution,
48 hours at Stage VI+). Items fill them: an item whose ``status`` is the
meter is eaten like a food (``GamePet.set_eating``; the Drink, Ice Cream).
A module that shows Happiness also gains a point of it from every training
(``train``; D17).
"""

from core import pet_stats
from utils import care_rules, lifespan_rules

#: The meters, by the name of the pet's attribute, and the stat name a
#: module's visible_stats gives each.
METERS = ("thirst", "happiness")
LABELS = {"thirst": "Thirst", "happiness": "Happiness"}
DEFAULT_CAP = 4


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def shown(module, meter) -> bool:
    """Whether *module*'s Digimon have the meter (visible_stats)."""
    stats = pet_stats.parse_visible_stats(getattr(module, "visible_stats", None) if module else None)
    return meter in LABELS and pet_stats.shows_stat(stats, LABELS[meter])


def meters_of(module):
    """The meters *module*'s Digimon have, in order."""
    return [m for m in METERS if shown(module, m)]


def cap(module, meter) -> int:
    return max(1, _int(getattr(module, f"care_{meter}_max", DEFAULT_CAP), DEFAULT_CAP))


def mistake_time(module, meter) -> int:
    return max(0, _int(getattr(module, f"care_{meter}_mistake_time", 0)))


def death_timer(module, meter) -> int:
    return max(0, _int(getattr(module, f"death_{meter}_timer", 0)))


def value(pet, meter) -> int:
    return max(0, _int(getattr(pet, meter, 0)))


# --------------------------------------------------------------------------
# The pet's fields
# --------------------------------------------------------------------------

def read_form(pet, data):
    """A form's drain times from its monster.json record (set_data)."""
    for meter in METERS:
        setattr(pet, f"{meter}_loss", max(0, _int((data or {}).get(f"{meter}_loss"), 0)))


def reset_form(pet):
    """A new form's clocks (reset_variables): its drain starts over, its
    calls and empty minutes clear. The values carry on, as Hunger's do."""
    for meter in METERS:
        if not hasattr(pet, meter):
            setattr(pet, meter, 0)
        setattr(pet, f"_cd_{meter}", _int(getattr(pet, f"{meter}_loss", 0)))
        setattr(pet, f"{meter}_mistake_timer", 0)
        setattr(pet, f"{meter}_empty_minutes", 0)


def migrate(state):
    """A save from before the meters (a pet's ``__dict__``): every field at
    its start."""
    for meter in METERS:
        state.setdefault(meter, 0)
        state.setdefault(f"{meter}_loss", 0)
        state.setdefault(f"_cd_{meter}", state.get(f"{meter}_loss", 0) or 0)
        state.setdefault(f"{meter}_mistake_timer", 0)
        state.setdefault(f"{meter}_empty_minutes", 0)


# --------------------------------------------------------------------------
# The minute
# --------------------------------------------------------------------------

def drain(pet, module, minutes, sleeping):
    """*minutes* of drain (already sped up by the caller), awake and
    hatched only. The points lost: an empty meter loses none, but may call
    again (care_rules.call_again)."""
    if sleeping or _int(getattr(pet, "stage", 0)) <= 0:
        return 0
    lost = 0
    for meter in meters_of(module):
        loss = _int(getattr(pet, f"{meter}_loss", 0))
        if loss <= 0:
            continue
        left = _int(getattr(pet, f"_cd_{meter}", loss), loss) - minutes
        while left <= 0:
            if value(pet, meter) > 0:
                setattr(pet, meter, value(pet, meter) - 1)
                lost += 1
            else:
                care_rules.call_again(pet, module, f"{meter}_mistake_timer")
            left += lifespan_rules.aged(pet, loss)
        setattr(pet, f"_cd_{meter}", left)
    return lost


def tick(pet, module, sleeping):
    """One minute of calls and empty time. Returns the meters whose call has
    just cost a care mistake (the caller counts them). An egg has none."""
    mistakes = []
    if _int(getattr(pet, "stage", 0)) <= 0:
        return mistakes
    for meter in meters_of(module):
        empty = value(pet, meter) <= 0
        if not empty:
            setattr(pet, f"{meter}_empty_minutes", 0)
            continue
        if sleeping:
            continue
        setattr(pet, f"{meter}_empty_minutes", _int(getattr(pet, f"{meter}_empty_minutes", 0)) + 1)
        limit = mistake_time(module, meter)
        timer = _int(getattr(pet, f"{meter}_mistake_timer", 0))
        if limit and timer < limit:
            timer += 1
            setattr(pet, f"{meter}_mistake_timer", timer)
            if timer == limit:
                mistakes.append(meter)
    return mistakes


def empty(pet, module):
    """The pet's meters that are empty."""
    return [m for m in meters_of(module) if value(pet, m) <= 0]


def needed(pet, module):
    """The pet's empty meters that are basic needs, the ones that call
    (``care_<meter>_mistake_time``): what GamePet.need_care counts beside
    Hunger."""
    return [m for m in empty(pet, module) if mistake_time(module, m)]


def calling(pet, module) -> bool:
    """Whether an empty meter is calling: its care mistake has not come."""
    return any(_int(getattr(pet, f"{m}_mistake_timer", 0)) < mistake_time(module, m)
               for m in needed(pet, module))


def undo(pet, cause) -> bool:
    """A death save from an empty meter (``_death_saved``): its call and
    empty minutes start again. Whether *cause* was a meter."""
    if cause not in METERS:
        return False
    setattr(pet, f"{cause}_mistake_timer", 0)
    setattr(pet, f"{cause}_empty_minutes", 0)
    return True


def death_cause(pet, module) -> str:
    """The meter that has been empty long enough to kill, or ""."""
    for meter in meters_of(module):
        limit = death_timer(module, meter)
        if limit and _int(getattr(pet, f"{meter}_empty_minutes", 0)) >= limit:
            return meter
    return ""


# --------------------------------------------------------------------------
# Filling
# --------------------------------------------------------------------------

def full(pet, module, meter) -> bool:
    return value(pet, meter) >= cap(module, meter)


def fill(pet, module, meter, amount) -> bool:
    """Change the meter by *amount* within 0 and its top. A pet without the
    meter takes nothing, nor a full one more. Returns whether it changed;
    a filled meter's call and empty minutes clear."""
    if not shown(module, meter):
        return False
    amount = _int(amount)
    old = value(pet, meter)
    if amount > 0 and old >= cap(module, meter):
        return False
    new = max(0, min(cap(module, meter), old + amount))
    setattr(pet, meter, new)
    if new > 0:
        setattr(pet, f"{meter}_mistake_timer", 0)
        setattr(pet, f"{meter}_empty_minutes", 0)
    return new != old


def train(pet, module, won=True) -> bool:
    """A training done (any kind, Jokenpo too): a point of Happiness where
    the module shows it (D17, owner 2026-12-17), won or lost, unless only a
    win cheers its pets up (``care_happiness_needs_win``: the Tamagotchi's
    game)."""
    if not won and getattr(module, "care_happiness_needs_win", False):
        return False
    return fill(pet, module, "happiness", 1)
