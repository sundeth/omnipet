"""Evolution items: what the Armor / Item menu offers (owner, 2026-10-15).

One menu evolves a pet with an item, whatever kind of item it is:

    a route item      an `item` route of the pet (D-3's DigiMentals, the
                      Twin's Bombs): each use counts, and the route is taken
                      once its `item_amount` is reached (GamePet.use_evolution_item);
    an evolve item    item.json effect "evolve" (the iC's Ouryujin, Digimon
                      World's Black Wing): the item's own target, for a pet
                      within its stages (item_effects.evolve_target);
    a random one      effect "random_evolve" (the iC's R-Shinka): one of the
                      pet's next-stage forms.

The inventory uses them: evolving items by their own target, DigiMentals by
the pet's routes (2026-12-24; the Battle scene's ARMOR screen has no entry
since the scene's rework).
"""
from utils import item_effects

#: Item effects that evolve a pet by themselves.
ITEM_EVOLUTIONS = ("evolve", "random_evolve")
#: The armor items' effect (their routes name them).
DIGIMENTAL = "digimental"


def route_items(pet):
    """Names of the items this pet's routes ask for."""
    return {evo.get("item") for evo in getattr(pet, "evolve", None) or [] if evo.get("item")}


def is_evolution_item(item, pets=()):
    """Whether *item* belongs in the menu: an armor or evolving item, or one
    a route of a party pet names."""
    # Counted when it was received: there is nothing to use it for here.
    if getattr(item, "counts_on_receive", False):
        return False
    effect = getattr(item, "effect", "")
    if effect == DIGIMENTAL or effect in ITEM_EVOLUTIONS:
        return True
    name = getattr(item, "name", None)
    return any(name in route_items(pet) for pet in pets)


def can_use(pet, item):
    """Whether using *item* on *pet* does something: its own target or a
    next-stage form for an evolving item, a route naming it otherwise."""
    if pet is None or item is None or getattr(item, "counts_on_receive", False):
        return False
    if getattr(item, "effect", "") in ITEM_EVOLUTIONS:
        return getattr(item, "module", getattr(pet, "module", None)) == pet.module and item_effects.fits(item, pet)
    return getattr(item, "name", None) in route_items(pet)


def has_open_route(pet, item):
    """Whether a route of *pet* names *item* and its form can be taken: it
    exists on the pet's version and, a special one, is unlocked (the same
    routes GamePet.use_evolution_item passes over)."""
    from utils.module_utils import get_module
    from utils.utils_unlocks import is_unlocked
    module = get_module(pet.module)
    for evo in getattr(pet, "evolve", None) or []:
        if module is None or evo.get("item") != getattr(item, "name", None):
            continue
        target = module.get_monster(evo["to"], evo.get("version", pet.version))
        key = target.get("special_key") if target else None
        if target and not (target.get("special") and key and not is_unlocked(pet.module, None, key)):
            return True
    return False


def use(pet, item):
    """Use *item* on *pet*. Returns (consumed, evolved): an evolving item is
    consumed only when it evolves the pet; a route item's use always counts."""
    if getattr(item, "effect", "") in ITEM_EVOLUTIONS:
        took = item_effects.apply_pet_effect(item, pet)
        return bool(took), bool(took)
    before = pet.name
    pet.use_evolution_item(item.name)
    return True, pet.name != before
