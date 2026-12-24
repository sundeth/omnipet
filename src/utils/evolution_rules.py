"""
Evolution rules shared by the game (GamePet) and the Android offline copy
(services/android_pet_rules.AndroidPetRules).

Added for the Pendulum Color Godzilla Edition (2026-10), and written for any
module that wants them:

  Route criteria
    poops               [min, max] poops on screen when the route is checked
    total_battles       [min, max] battles over the pet's whole life
    total_win_ratio     [min, max] win ratio over the pet's whole life
    defeat_tag          a tag (monster.json ``tags``) the pet must defeat ...
    defeat_tag_amount   ... [min, max] times in this form; such a route is
                        tried at once, not on the evolution timer
    confirm             true on a ``defeat_tag`` route: the player is asked
                        first and may decline, which spends the defeats (the
                        Mini Xros Wars' DigiXros, 2026-10-31). Never taken
                        without the player, so never on the timer
    at_death            a percent: the route is tried only when the pet dies,
                        and taken with that chance instead of the death
    form_minutes        [min, max] minutes in the current form, asleep or
                        awake (Digimon World's Vademon: 240 hours as an Adult)
    virus               [min, max] the pet's virus: poops left uncleaned past
                        the module's care_poop_mistake_time, over its life.
                        Such a route is tried at once, not on the timer, and
                        taking it spends the virus (World's Sukamon at 16)
    life_mistakes       [min, max] care mistakes over the pet's whole life,
                        beside ``mistakes``, its form's (the original
                        Tamagotchi: care_rules.note_mistake)
    discipline_mistakes [min, max] misbehaving calls left to run out, over
                        its whole life (utils.discipline)
    unlock              a module unlock (module.json ``unlocks`` name) the
                        player must hold: progress any Digimon makes. DMGZ's
                        Koromon cannot fight, so its area-7 routes ask for
                        the unlock clearing area 7 grants (owner, 2026-10-15)

  Module fields
    evolution_win_ratio_chance   [[min ratio, chance %], ...]: the chance a
                        route with a win-ratio criterion is taken, by the
                        pet's ratio (the highest row at or below it). Default
                        [[0, 100]]: always, as before.
    failed_evolution_double_needs  once an evolution has failed, hunger and
                        strength drain and poop comes twice as fast, and so
                        at Stage VI+ after 48 hours in the form (the
                        Pendulum Color and Godzilla manuals).

  Failed evolutions (every module; owner, 2026-10-20)
    A pet with a route that reads the win rate (``win_ratio``,
    ``total_win_ratio``) gets one try when its timer runs out: if no route is
    taken it never evolves on the timer again (``evolution_failed``). Items,
    Level Reverse, jogress and armor evolutions, death routes and defeat
    routes still change it, and any new form starts unfailed.

  Form time (every module)
    form_minutes        minutes in the current form, asleep or awake; the
                        "48 hours in this form" rules of Stage VI and up.

  DigiSoul DNA (the iC; owner's 10X, 2026-10-25)
    digisoul_dna        the types a route takes, its group: the route is
                        taken when its group leads the DNA fed
                        (``dna_route_leads``).

  Diet groups (any module; the DinoKun's line by what it eats, owner
  2026-12-17)
    diet                [[group, percent], ...]: each group's least share of
                        the grouped meals this form has eaten; every pair
                        must hold. A pet that has eaten nothing grouped
                        meets none
    total_diet          the same over the pet's whole life
    An item's ``diet_group`` (1-8) names its group; the standard Food counts
    as its module's ``diet_food_group`` (``meal_group``). Every meal a pet
    takes adds 1 to its group (``count_meal``): ``diet_counts`` restart at
    each evolution, ``total_diet_counts`` never do.
"""

from core import constants

UNBOUNDED = 999999
FORM_48_HOURS = 2880
DEFAULT_WIN_RATIO_CHANCE = [[0, 100]]

#: Criteria that read the win rate: a pet with a route using one fails for
#: good when the timer's try takes no route.
WIN_RATE_KEYS = ("win_ratio", "total_win_ratio")


def in_range(value, bounds):
    return bounds[0] <= value <= bounds[1]


def total_win_ratio(pet):
    battles = getattr(pet, "totalBattles", 0) or 0
    return (getattr(pet, "totalWin", 0) or 0) * 100 // battles if battles else 0


# --------------------------------------------------------------------------
# Route kinds
# --------------------------------------------------------------------------

def is_death_route(evo):
    """A route tried only when the pet dies."""
    try:
        return int(evo.get("at_death") or 0) > 0
    except (TypeError, ValueError):
        return False


def is_immediate_route(evo):
    """A route tried at once (every minute and after battles), not on the
    evolution timer: a defeat count, or a virus count."""
    return bool(evo.get("defeat_tag")) or "virus" in evo


def route_chance(evo, pet, module):
    """A route's ``chance`` for this pet: a pet hatched from a Traited Egg
    adds the module's ``traited_chance_bonus`` (the Digimon Mini's +10:
    20/45/80% become 30/55/90%, nhoko), up to 100. A 0 stays 0."""
    chance = evo["chance"]
    bonus = int(getattr(module, "traited_chance_bonus", 0) or 0)
    if chance > 0 and bonus and getattr(pet, "traited", False):
        chance = min(100, chance + bonus)
    return chance


def asks_first(evo):
    """A route the player confirms before it is taken (``confirm``)."""
    return bool(evo.get("confirm"))


def uses_win_rate(evo):
    return any(key in evo for key in WIN_RATE_KEYS)


def route_wanted(evo, kind):
    """Whether a route belongs to this kind of check: "normal" (the timer),
    "immediate" (defeat counts) or "death"."""
    if kind == "death":
        return is_death_route(evo)
    if is_death_route(evo):
        return False
    if kind == "immediate":
        return is_immediate_route(evo)
    return not asks_first(evo)


# --------------------------------------------------------------------------
# DigiSoul DNA
# --------------------------------------------------------------------------

#: Route keys that only say how the evolution is shown, never what it asks
#: for: its cutscene and that cutscene's song (utils.evolution_shows).
PRESENTATION_KEYS = ("cutscene", "music")

#: Left out when two routes are compared as siblings: everything else they
#: ask for is the same.
DNA_SIBLING_IGNORED = ("to", "version", "digisoul_dna", "digisoul_amount", "digisoul_latest",
                       "chance") + PRESENTATION_KEYS


def _dna_group(evo):
    return frozenset(str(t).casefold() for t in evo.get("digisoul_dna") or ())


def _dna_siblings(evo):
    return {k: v for k, v in evo.items() if k not in DNA_SIBLING_IGNORED}


def dna_route_leads(routes, evo, dna):
    """Whether *evo* is met as far as DigiSoul goes: True for a route without
    ``digisoul_dna``. *routes* are the pet's routes, *dna* the DNA it was
    fed, oldest first.

    A route's types are its group, and the devices add the DigiSoul given up
    by group: the group given most leads, the one fed latest on a tie. The
    owner's 10X (2026-10-25): fed Bird, Holy and Water, an Adult still went
    to RizeGreymon (Dragon/Bird/Holy 2, Beast/Water/Dark 1). The group is
    compared with its siblings' (the routes that ask for the same apart from
    their DigiSoul, target and chance, and share no type with it) and with
    each type in none of these groups on its own, so routes of one type each
    (the Burst) follow the type fed most. One feed is enough.

    A route with ``digisoul_latest`` is decided by the DigiSoul fed last
    instead: it is met when that one is of its types. The owner's 20X
    (2026-11-06), a Perfect at Reliability 11-20 fed one at a time:
    MetalGarurumon after each Dragon, Holy, Machine or Beast, Barbamon after
    each Insect, Dark, Bird or Water, however many of the other side came
    before (Insect, Dragon, Holy, Dark, Machine, Beast, then Bird gave
    Barbamon at 4 to 3 against it).
    """
    group = _dna_group(evo)
    if not group:
        return True
    if evo.get("digisoul_latest"):
        fed = [str(d).casefold() for d in (dna if isinstance(dna, (list, tuple)) else ())]
        return bool(fed) and fed[-1] in group
    asks = _dna_siblings(evo)
    rivals = []
    for other in routes or ():
        other_group = _dna_group(other)
        if (other_group and not other_group & group and other_group not in rivals
                and _dna_siblings(other) == asks):
            rivals.append(other_group)
    covered = group.union(*rivals)
    rivals += [frozenset([t.casefold()]) for t in constants.DIGISOUL_DNA_TYPES
               if t.casefold() not in covered]
    fed = [str(d).casefold() for d in (dna if isinstance(dna, (list, tuple)) else ())]

    def standing(types):
        positions = [i for i, d in enumerate(fed) if d in types]
        return len(positions), (positions[-1] if positions else -1)

    own = standing(group)
    return own[0] > 0 and all(own > standing(r) for r in rivals)


# --------------------------------------------------------------------------
# Diet groups
# --------------------------------------------------------------------------

#: The groups an item may name (the editor's eight colour chips).
DIET_GROUPS = tuple(range(1, 9))


def meal_group(item, module=None):
    """The diet group a meal of *item* counts in, 0 for none: its own
    ``diet_group``, or for the standard Food (a core item filling Hunger)
    the eating pet's *module*'s ``diet_food_group``."""
    try:
        group = int(getattr(item, "diet_group", 0) or 0)
    except (TypeError, ValueError):
        group = 0
    if not group and getattr(item, "module", "") == "core" and getattr(item, "status", "") == "hunger":
        try:
            group = int(getattr(module, "diet_food_group", 0) or 0)
        except (TypeError, ValueError):
            group = 0
    return group if group in DIET_GROUPS else 0


def diet_counts(pet, attr="diet_counts"):
    """The pet's meals by group, {group: count}, for its form
    (``diet_counts``) or its life (``total_diet_counts``). Keys are read as
    numbers, whatever a save kept them as."""
    counts = {}
    for key, value in (getattr(pet, attr, None) or {}).items():
        try:
            counts[int(key)] = counts.get(int(key), 0) + int(value or 0)
        except (TypeError, ValueError):
            continue
    return counts


def count_meal(pet, group):
    """One meal of *group* eaten: +1 to the form's and the life's counts."""
    if group not in DIET_GROUPS:
        return
    for attr in ("diet_counts", "total_diet_counts"):
        counts = diet_counts(pet, attr)
        counts[group] = counts.get(group, 0) + 1
        setattr(pet, attr, counts)


def diet_met(counts, pairs):
    """Whether every [group, percent] in *pairs* holds for *counts*: the
    group's meals are at least that share of all the grouped meals. No pairs
    ask for nothing; no grouped meal meets no pair."""
    pairs = [p for p in pairs or () if isinstance(p, (list, tuple)) and len(p) >= 2]
    if not pairs:
        return True
    total = sum(counts.values())
    if total <= 0:
        return False
    for group, percent in pairs:
        if counts.get(int(group), 0) * 100 < int(percent) * total:
            return False
    return True


# --------------------------------------------------------------------------
# Criteria
# --------------------------------------------------------------------------

def extra_criteria_fail(pet, evo, poops_on_screen):
    """True when one of this module's added criteria is not met."""
    if "total_battles" in evo and not in_range(getattr(pet, "totalBattles", 0) or 0,
                                               evo["total_battles"]):
        return True
    # As win_ratio: only tested once the pet has fought.
    if ("total_win_ratio" in evo and (getattr(pet, "totalBattles", 0) or 0)
            and not in_range(total_win_ratio(pet), evo["total_win_ratio"])):
        return True
    if "poops" in evo and not in_range(poops_on_screen, evo["poops"]):
        return True
    if "form_minutes" in evo and not in_range(getattr(pet, "form_minutes", 0) or 0,
                                              evo["form_minutes"]):
        return True
    if "virus" in evo and not in_range(getattr(pet, "virus", 0) or 0, evo["virus"]):
        return True
    if evo.get("defeat_tag"):
        amount = evo.get("defeat_tag_amount") or [1, UNBOUNDED]
        defeats = (getattr(pet, "tag_defeats", None) or {}).get(evo["defeat_tag"], 0)
        if not in_range(defeats, amount):
            return True
    # The mistakes of the pet's whole life (care_rules.note_mistake,
    # utils.discipline), beside `mistakes`, its form's.
    for life in ("life_mistakes", "discipline_mistakes"):
        if life in evo and not in_range(getattr(pet, life, 0) or 0, evo[life]):
            return True
    if evo.get("unlock") and not unlock_held(pet, evo["unlock"]):
        return True
    if evo.get("diet") and not diet_met(diet_counts(pet, "diet_counts"), evo["diet"]):
        return True
    if evo.get("total_diet") and not diet_met(diet_counts(pet, "total_diet_counts"), evo["total_diet"]):
        return True
    return False


def unlock_held(pet, name):
    """Whether the player holds module unlock *name* for the pet's module: the
    Android copy asks its world, the game the save (utils_unlocks)."""
    world = getattr(pet, "world", None)
    if world is not None and hasattr(world, "is_unlocked"):
        return bool(world.is_unlocked(pet.module, None, name))
    from utils.utils_unlocks import is_unlocked
    return is_unlocked(pet.module, None, name)


def win_ratio_chance(module, pet, evo):
    """The percent chance the module's table gives this route (100 when the
    route has no win-ratio criterion or the pet has not fought)."""
    if "total_win_ratio" in evo:
        if not (getattr(pet, "totalBattles", 0) or 0):
            return 100
        ratio = total_win_ratio(pet)
    elif "win_ratio" in evo:
        battles = getattr(pet, "battles", 0) or 0
        if not battles:
            return 100
        ratio = (getattr(pet, "win", 0) or 0) * 100 // battles
    else:
        return 100
    table = getattr(module, "evolution_win_ratio_chance", None) or DEFAULT_WIN_RATIO_CHANCE
    best = None
    for row in table:
        try:
            low, chance = int(row[0]), int(row[1])
        except (TypeError, ValueError, IndexError):
            continue
        if ratio >= low and (best is None or low > best[0]):
            best = (low, chance)
    return best[1] if best else 0


def once(roll):
    """*roll*, drawn the first time and repeated after: the table's roll is
    one per evolution check, so a pet meeting two routes is not given two
    chances (the device decides once)."""
    drawn = []

    def again():
        if not drawn:
            drawn.append(roll())
        return drawn[0]
    return again


def rolls_fail(module, pet, evo, roll, kind, table_roll=None):
    """The rolls a route makes after its criteria pass: the module's
    win-ratio table (*table_roll*, one per check: see `once`), then the
    death chance (*roll*). Each returns 0-100."""
    chance = win_ratio_chance(module, pet, evo)
    if chance < 100 and (table_roll or roll)() >= chance:
        return True
    if kind == "death" and roll() >= int(evo.get("at_death") or 0):
        return True
    return False


# --------------------------------------------------------------------------
# Failure and form time
# --------------------------------------------------------------------------

def doubles_needs(module):
    return bool(getattr(module, "failed_evolution_double_needs", False))


def counts_on_receive(module, name) -> bool:
    """Whether the module's item *name* counts as used when it is received
    (item.json ``counts_on_receive``: the Twin's Bomb)."""
    return any(getattr(item, "name", None) == name and getattr(item, "counts_on_receive", False)
               for item in getattr(module, "items", None) or [])


def received_item_route(evo, pet, module) -> bool:
    """Whether an ``item`` route is met by what *pet* has received: its item
    counts when received, and ``item_amount`` have come. Such a route is
    taken at the evolution like any other, ahead of those listed after it
    (nhoko: a Bomb condition met outranks every other evolution)."""
    name = evo.get("item")
    if not name or not counts_on_receive(module, name):
        return False
    try:
        needed = int(evo.get("item_amount") or 1)
    except (TypeError, ValueError):
        needed = 1
    return (getattr(pet, "item_uses", None) or {}).get(name, 0) >= needed


def kept_item_uses(pet, module) -> dict:
    """What an evolution leaves of *pet*'s item counts: only those of items
    that count when received (the Twin's running Bomb total)."""
    return {name: count for name, count in (getattr(pet, "item_uses", None) or {}).items()
            if counts_on_receive(module, name)}


def should_fail(routes):
    """After the timer's try took no route: whether the pet now never
    evolves on the timer (it has a route that reads the win rate)."""
    return any(route_wanted(evo, "normal") and not is_immediate_route(evo)
               and not evo.get("jogress") and "item" not in evo
               and uses_win_rate(evo) for evo in routes)


# --------------------------------------------------------------------------
# Generations (traited_egg_rule "Generation": the Digivice iC)
# --------------------------------------------------------------------------

#: The most a generation gives: from the second generation on, each Child or
#: later form evolves an hour earlier and the pet starts with a point more
#: Reliability per generation, up to eight (the 10X playbook).
GENERATION_BONUS_MAX = 8


def generation_bonus(module, pet):
    """The hours and Reliability points *pet*'s generation gives, 0-8; 0 on
    a module whose Traited Egg rule is not "Generation"."""
    if getattr(module, "traited_egg_rule", "") != "Generation":
        return 0
    return max(0, min(GENERATION_BONUS_MAX, (getattr(pet, "generation", 1) or 1) - 1))


def generation_time(module, pet, stage, minutes):
    """A form's evolution time, shortened by its generation from Child on."""
    bonus = generation_bonus(module, pet)
    if not bonus or (stage or 0) < 3 or not minutes:
        return minutes
    return max(1, minutes - 60 * bonus)


def form_aged(pet, minutes=FORM_48_HOURS):
    return (getattr(pet, "form_minutes", 0) or 0) >= minutes


def poop_factor(pet, module):
    """Poop runs twice as fast at Stage VI+ after 48 hours in the form, and
    (where the module doubles needs) once an evolution has failed."""
    if getattr(pet, "stage", 0) >= 6 and form_aged(pet):
        return 2
    if doubles_needs(module) and getattr(pet, "evolution_failed", False):
        return 2
    return 1


def needs_factor(pet, module):
    """Hunger and strength drain twice as fast, on a module that doubles
    needs, once an evolution has failed or at Stage VI+ after 48 hours."""
    if not doubles_needs(module):
        return 1
    if getattr(pet, "evolution_failed", False):
        return 2
    if getattr(pet, "stage", 0) >= 6 and form_aged(pet):
        return 2
    return 1


# --------------------------------------------------------------------------
# Tags and defeats
# --------------------------------------------------------------------------

def tags_of(module, name, version=None):
    """A species' ``tags`` in a module's monster.json (empty when none)."""
    if module is None or not name:
        return []
    record = None
    finder = getattr(module, "find_monster", None)
    if finder is not None:
        record = finder(name, version)
    elif version is not None:
        record = module.get_monster(name, version)
    tags = (record or {}).get("tags") or []
    return [str(t) for t in tags] if isinstance(tags, list) else [str(tags)]


def record_defeat(pet, module, name, version=None):
    """Count a defeated opponent's tags on the pet, for ``defeat_tag``."""
    tags = tags_of(module, name, version)
    if not tags:
        return
    counts = getattr(pet, "tag_defeats", None)
    if counts is None:
        counts = {}
        pet.tag_defeats = counts
    for tag in tags:
        counts[tag] = counts.get(tag, 0) + 1
