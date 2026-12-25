"""
Discipline (2026-12-20; the original Tamagotchi's, measured on its running
program; any module can use it). Shared by the game (GamePet) and the Android
offline copy (services.android_pet_rules), so the two cannot drift apart.

A pet has it only where its module's ``visible_stats`` names "Discipline".
Every so many hearts lost the pet thinks of misbehaving: the lower its
Discipline, the more often it does. It then calls with nothing wrong and
refuses its meal and to play, until the player scolds it (the Care scene's
SCOLD: Discipline up a step) or the call's minutes run out (a discipline
mistake, which its evolution reads). Scolding a pet that behaves does nothing.

  module.json   care_discipline_call_time   awake minutes a misbehaving pet
                                    calls before it counts as ignored
                                    (default 14; 0: it never misbehaves)
                care_discipline_step   percent a scolding adds (default 25)
  monster.json  discipline_drops    points of Hunger, Strength, Thirst and
                                    Happiness lost between two thoughts of
                                    misbehaving in this form; 0: never
                discipline_start    percent this form begins with; absent:
                                    it keeps what it had
                a route's discipline_mistakes [min, max]  (evolution_rules)
  the pet       discipline          percent, 0-100
                discipline_mistakes misbehaving calls ignored in its life:
                                    no evolution clears them
                misbehaving         minutes left of the call; 0: it behaves
                _cd_discipline      points to lose before the next thought
                discipline_carry    what decides it (``_thinks``)
"""

from core import pet_stats

DEFAULT_CALL_TIME = 14
DEFAULT_STEP = 25
TOP = 100


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def shown(module) -> bool:
    """Whether *module*'s pets have Discipline (visible_stats)."""
    stats = pet_stats.parse_visible_stats(getattr(module, "visible_stats", None) if module else None)
    return pet_stats.shows_stat(stats, "Discipline")


def call_time(module) -> int:
    return max(0, _int(getattr(module, "care_discipline_call_time", DEFAULT_CALL_TIME), DEFAULT_CALL_TIME))


def step(module) -> int:
    return max(1, _int(getattr(module, "care_discipline_step", DEFAULT_STEP), DEFAULT_STEP))


def value(pet) -> int:
    """The pet's Discipline, in percent."""
    return max(0, min(TOP, _int(getattr(pet, "discipline", 0))))


def label(pet) -> str:
    """Its Discipline as the screens write it: "25%"."""
    return f"{value(pet)}%"


def mistakes(pet) -> int:
    return max(0, _int(getattr(pet, "discipline_mistakes", 0)))


# --------------------------------------------------------------------------
# The pet's fields
# --------------------------------------------------------------------------

def read_form(pet, data):
    """A form's own numbers from its monster.json record (set_data)."""
    data = data or {}
    pet.discipline_drops = max(0, _int(data.get("discipline_drops"), 0))
    start = data.get("discipline_start")
    pet.discipline_start = None if start is None else max(0, min(TOP, _int(start)))


def reset_form(pet):
    """A new form (reset_variables): it behaves, its count starts over and
    its Discipline is the one its form begins with. Mistakes carry on."""
    migrate(pet.__dict__)
    pet.misbehaving = 0
    pet._cd_discipline = pet.discipline_drops
    if pet.discipline_start is not None:
        pet.discipline = pet.discipline_start


def migrate(state):
    """A save from before Discipline (a pet's ``__dict__``)."""
    state.setdefault("discipline", 0)
    state.setdefault("discipline_drops", 0)
    state.setdefault("discipline_start", None)
    state.setdefault("discipline_mistakes", 0)
    state.setdefault("discipline_carry", 0)
    state.setdefault("misbehaving", 0)
    state.setdefault("_cd_discipline", state.get("discipline_drops", 0) or 0)


# --------------------------------------------------------------------------
# Misbehaving
# --------------------------------------------------------------------------

def _thinks(pet) -> bool:
    """Whether the pet misbehaves this time. The device keeps Discipline in
    16ths and adds it, plus one, to a count of 16 each time: the count
    running over is a pet that behaves. At 0 % it all but always misbehaves,
    at 50 % about every other time, at 100 % never."""
    total = min(15, value(pet) * 16 // TOP) + _int(getattr(pet, "discipline_carry", 0)) + 1
    pet.discipline_carry = total & 15
    return total <= 15


def point_lost(pet, module, points=1) -> bool:
    """*points* of a meter lost (an empty meter loses none, as on the
    device). Whether the pet has just begun to misbehave."""
    drops = _int(getattr(pet, "discipline_drops", 0))
    if drops <= 0 or not call_time(module) or not shown(module):
        return False
    began = False
    for _ in range(max(0, _int(points))):
        left = _int(getattr(pet, "_cd_discipline", drops), drops) - 1
        if left <= 0:
            left = drops
            if not misbehaving(pet) and _thinks(pet):
                pet.misbehaving = call_time(module)
                began = True
        pet._cd_discipline = left
    return began


def misbehaving(pet) -> bool:
    """Whether the pet is misbehaving now: it calls, and refuses its meal
    and to play."""
    return _int(getattr(pet, "misbehaving", 0)) > 0


def tick(pet, module, sleeping) -> bool:
    """One minute of the misbehaving call, awake only. Whether it has just
    run out, ignored: a discipline mistake (counted here), no care mistake."""
    if sleeping or not misbehaving(pet):
        return False
    pet.misbehaving = _int(pet.misbehaving) - 1
    if pet.misbehaving > 0:
        return False
    pet.discipline_mistakes = mistakes(pet) + 1
    return True


def scold(pet, module) -> bool:
    """The player scolds the pet. Whether it was misbehaving: it stops, and
    its Discipline goes up a step. A pet that behaved only sulks."""
    if not shown(module) or not misbehaving(pet):
        return False
    pet.misbehaving = 0
    pet.discipline = min(TOP, value(pet) + step(module))
    return True
