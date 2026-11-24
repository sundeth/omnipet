"""
Care rules a module switches on, shared by the game (GamePet) and the Android
offline copy (services.android_pet_rules.AndroidPetRules). All default off.

Requested by the Digimon Twin (nhoko's guide; the owner's logs, TWIN_RESEARCH
"Owner's second log"):

``death_mistakes_per_kind``
    ``death_care_mistake`` counts each kind on its own: that many hunger
    penalties, or bedtime penalties (a sleep disturbance adds one), or sleep
    disturbances. A Strength penalty is not among them (空腹ペナルティ20回・
    就寝ペナルティ20回・睡眠妨害20回). Off, it is the one total of every mistake.

``care_baby_sick_minutes``, ``care_baby_nap_minutes``, ``care_baby_nap_length``
    A Baby I's fixed first hour, counted from the start of the form: it falls
    sick once at the first, falls asleep at the second for the third's
    minutes. Read three times off the Twin (sick at 30, asleep at 40-41, awake
    about 5 minutes later). 0 is no such event. A module with one evolves its
    Baby I on time whatever its care: nhoko, 幼年期Ⅰは完全放置してても問題ない.

Burpmon (``care_99g_effect`` "Burpmon"): see ``burpmon`` and the weights in
``core.constants``.
"""

from datetime import timedelta

#: The special key of an egg an Event Communication leaves: offered once,
#: for the next hatch, and it does not stock (nhoko: チンロンモンイベントを起こした
#: 次の世代のみ). Held beside the G-Cell Fragments, in the same one-time list.
EVENT_EGG_KEY = "event_egg"
#: Eggs offered only while their "module@version" is in that list.
ONE_TIME_EGG_KEYS = ("gcell_fragment", EVENT_EGG_KEY)


def burpmon(pet) -> bool:
    """Whether *pet* is a Burpmon now: it cannot become full, gain Strength,
    battle or evolve until its weight falls back (nhoko)."""
    return bool(getattr(pet, "burpmon_active", False))


def hunger_cap(pet) -> int:
    """The most Hunger *pet* can hold: a Burpmon never becomes full."""
    stomach = int(getattr(pet, "stomach", 0) or 0)
    return max(0, stomach - 1) if burpmon(pet) else stomach


# --------------------------------------------------------------------------
# Care mistakes by kind
# --------------------------------------------------------------------------

def note_mistake(pet, kind):
    """Count a care mistake under its kind; a sleep disturbance is also a
    bedtime penalty."""
    key = "sleep" if kind == "disturbance" else kind
    kinds = dict(getattr(pet, "mistake_kinds", None) or {})
    kinds[key] = kinds.get(key, 0) + 1
    pet.mistake_kinds = kinds


def mistakes_kill(pet, module) -> bool:
    """Whether *pet*'s care mistakes have reached ``death_care_mistake``."""
    limit = int(getattr(module, "death_care_mistake", 0) or 0)
    if limit <= 0:
        return False
    if not getattr(module, "death_mistakes_per_kind", False):
        return int(getattr(pet, "mistakes", 0) or 0) >= limit
    kinds = getattr(pet, "mistake_kinds", None) or {}
    return (kinds.get("hunger", 0) >= limit or kinds.get("sleep", 0) >= limit
            or int(getattr(pet, "sleep_disturbances", 0) or 0) >= limit)


def undo_mistake(pet, module):
    """A death save took back what was killing the pet: a mistake off the
    total and, by kind, one off each count at the limit."""
    pet.mistakes = max(0, int(getattr(pet, "mistakes", 0) or 0) - 1)
    if not getattr(module, "death_mistakes_per_kind", False):
        return
    limit = int(getattr(module, "death_care_mistake", 0) or 0)
    kinds = dict(getattr(pet, "mistake_kinds", None) or {})
    for key in ("hunger", "sleep"):
        if kinds.get(key, 0) >= limit:
            kinds[key] -= 1
    pet.mistake_kinds = kinds
    if int(getattr(pet, "sleep_disturbances", 0) or 0) >= limit:
        pet.sleep_disturbances -= 1


# --------------------------------------------------------------------------
# Battles lost in a row (the Mini Xros Wars)
# --------------------------------------------------------------------------

def note_battle(pet, won):
    """A battle's result on the losses in a row (``losses_in_row``, this
    form's): a win ends the run, a loss adds one."""
    pet.losses_in_row = 0 if won else int(getattr(pet, "losses_in_row", 0) or 0) + 1


def losses_kill(pet, module) -> bool:
    """Whether *pet* has lost ``death_losses_in_row`` battles in a row in this
    form: the Mini Xros Wars' "losing battle after battle releases the
    DigiXros" (nhoko, who gives no number; "in a row" is the reading of
    負け続ける). 0: never."""
    limit = int(getattr(module, "death_losses_in_row", 0) or 0)
    return limit > 0 and int(getattr(pet, "losses_in_row", 0) or 0) >= limit


def undo_loss(pet):
    """A death save from the losses: one loss off the run."""
    pet.losses_in_row = max(0, int(getattr(pet, "losses_in_row", 0) or 0) - 1)


# --------------------------------------------------------------------------
# A Baby I's fixed hour
# --------------------------------------------------------------------------

def _minutes(module, name) -> int:
    return max(0, int(getattr(module, name, 0) or 0))


def has_baby_hour(module) -> bool:
    return bool(_minutes(module, "care_baby_sick_minutes") or _minutes(module, "care_baby_nap_minutes"))


def evolves_uncared(pet, module) -> bool:
    """A Baby I on a fixed hour evolves on time, cared for or not."""
    return int(getattr(pet, "stage", 0) or 0) == 1 and has_baby_hour(module)


def update_baby_hour(pet, module, minutes, now):
    """The events of the fixed hour that fall in the *minutes* just added to
    ``form_minutes``. *now* is the clock a nap ends on."""
    if int(getattr(pet, "stage", 0) or 0) != 1 or getattr(pet, "state", "") in ("dead", "dying"):
        return
    reached = int(getattr(pet, "form_minutes", 0) or 0)
    before = reached - int(minutes)
    sick_at = _minutes(module, "care_baby_sick_minutes")
    if sick_at and before < sick_at <= reached:
        pet.add_ailment("sick")
    nap_at = _minutes(module, "care_baby_nap_minutes")
    length = _minutes(module, "care_baby_nap_length")
    if nap_at and length and before < nap_at <= reached and pet.state != "nap":
        pet.set_state("nap")
        pet.nap_until = now + timedelta(minutes=length)
