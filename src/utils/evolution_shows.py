"""
Evolution cutscenes for real evolutions
=======================================

Timer evolutions (and the routes that act on their own: immediate, death, an
offer the player accepts), item evolutions (the Armor / Item menu, the
inventory's evolving items) and jogress (local and serial) play the evolution
cutscene (owner, 2026-10-31), and a hatching its hatching cutscene (owner,
2026-11-28). The tutorial keeps the device jingle. Evolutions while the game
was closed are not replayed: Android applies
only the final state (`GamePet.android_apply_offline`).

`evolve` evolves a pet and queues its show in
``runtime_globals.evolution_shows``; `scenes.scene_evolution` plays the queue.
The main screen starts it as soon as a pet has evolved there, and a screen
where the player evolved one goes straight to it (`leave`). The queue holds
plain records (`record`: names, module, kind); the sprites are read when a
show plays (`ui.evolution.shows.build`), so nothing here needs the display.

On Android, the evolutions taken while the game was away
(``runtime_globals.away_evolutions``, services.android_progress) are offered
before the main screen (scenes.scene_away_evolutions); watched, they play the
same way, one after another.

A route chooses its cutscene (owner, 2026-11-03: module creators control
their evolution sequences): its ``cutscene`` (`CUTSCENES` by the kind of
route; absent, the default, never written) and, with one chosen, its
``music`` (a song name, as a temporary evolution's). A death route plays the
death, and a DigiSoul DNA route the DigiSoul charge, by themselves: an
easter egg and a sequence that needs the DigiSoul fed, neither offered. The
one exception: the Mini Xros Wars' death route undoes a DigiXros, and plays
its release (owner, 2026-12-03).
"""
from core import game_globals, runtime_globals
from utils import evolution_rules
from utils.scene_utils import change_scene

#: The cutscenes a route may choose (its `cutscene`), by the kind of route,
#: each the cutscene's style (ui.evolution.cutscene.STYLES); absent or any
#: other value plays the kind's default. An item route's default is "item";
#: "armor" is an armor evolution's card; "holy" on an item, the golden
#: DigiMentals' storyboard (Miracles, Destiny). A jogress has only its own
#: for now.
CUTSCENES = {
    "evolution": {"night": "night", "day": "day", "dark": "dark", "holy": "holy", "demon": "demon",
                  "dud": "dud", "virus": "virus", "gcell": "gcell", "x_antibody": "x"},
    "item": {"item": "", "armor": "", "holy": "holy", "dark": "dark"},
    "jogress": {},
}
#: The value each kind of route plays when it names none (left out of the
#: JSON when chosen).
DEFAULT_CUTSCENES = {"evolution": "", "item": "item", "jogress": ""}


def form(pet):
    """What *pet* is now, for a show: {name, module, stage}. Take it before
    the pet evolves (a jogress partner's too)."""
    return {"name": getattr(pet, "name", "") or "", "module": getattr(pet, "module", "") or "",
            "stage": int(getattr(pet, "stage", 0) or 0)}


def record(kind, module, from_name, to_name, to_stage, partner=None, item="", style="", music=""):
    """A queued show: *partner* a jogress partner's `form`, *item* the item
    used, *style* and *music* its route's cutscene and song (`route_show`).
    A death's adds the party slot of the pet (``pet``), a DigiSoul charge
    the DigiSoul fed (``digisoul``)."""
    return {"kind": kind, "module": module or "", "from": from_name or "", "to": to_name or "",
            "to_stage": int(to_stage or 0), "partner": dict(partner) if partner else None,
            "item": item or "", "style": style or "", "music": music or ""}


def item_kind(module_name, item_name):
    """"digimental" for an armor item (a DigiMental), else "item"."""
    from utils.inventory_utils import get_item_by_name
    item = get_item_by_name(module_name, item_name) if item_name else None
    return "digimental" if getattr(item, "effect", "") == "digimental" else "item"


def is_xros_route(route):
    """A permanent DigiXros (the Mini Xros Wars): a `defeat_tag` route with
    `confirm`, a material beaten and taken."""
    return bool((route or {}).get("defeat_tag")) and evolution_rules.asks_first(route)


def route_show(route, kind="evolution", module_name="", item="", routes=()):
    """How *route* (a monster.json route, or None) taken as *kind* is shown:
    (kind, style, music). *kind* "evolution", "item" (an item route: it
    turns "digimental" for "armor", and for "holy" or "dark" when *item* is
    a DigiMental, so the card says so) or "jogress". A death route plays the
    death, unless the form it leaves (*routes*: its routes) holds a
    DigiXros: then it is the DigiXros undone, kind "release" (the Mini Xros
    Wars' revert to the starter; owner, 2026-12-03). A DigiSoul DNA route
    plays the DigiSoul charge, whatever it names; a DigiXros (`is_xros_route`)
    its own, kind "digixros" (owner, 2026-12-01); otherwise its `cutscene` if
    the kind offers it (`CUTSCENES`), else the default, and its `music` only
    with a cutscene chosen."""
    route = route or {}
    if evolution_rules.is_death_route(route):
        if any(is_xros_route(other) for other in routes or ()):
            return "release", "", ""
        return "evolution", "death", ""
    if kind == "evolution" and is_xros_route(route):
        return "digixros", "", ""
    if kind == "evolution" and route.get("digisoul_dna"):
        return kind, "digisoul", ""
    group = "item" if kind in ("item", "digimental") else kind
    choice = str(route.get("cutscene") or "").strip().lower()
    style = CUTSCENES.get(group, {}).get(choice)
    if style is None or choice == DEFAULT_CUTSCENES.get(group):
        choice, style = "", ""
    if group == "item":
        armor = choice == "armor" or (choice in ("holy", "dark") and item_kind(module_name, item) == "digimental")
        kind = "digimental" if armor else "item"
    music = str(route.get("music") or "").strip() if choice else ""
    return kind, style, music


def fed_digisoul(route, dna):
    """The DigiSoul of *route*'s ``digisoul_dna`` the pet was fed (*dna*, its
    feeds, oldest first): the most fed first, the latest on a tie; at most
    three (the DigiSoul charge's icons)."""
    wanted = {str(t).casefold(): str(t) for t in (route or {}).get("digisoul_dna") or ()}
    counts, last = {}, {}
    for position, fed in enumerate(dna or ()):
        name = wanted.get(str(fed).casefold())
        if name:
            counts[name] = counts.get(name, 0) + 1
            last[name] = position
    return sorted(counts, key=lambda name: (-counts[name], -last[name]))[:3]


def route_between(module, from_name, to_name, version=None):
    """The route *from_name* most likely took to *to_name* on its own (an
    evolution taken while the game was away): its first route there that is
    no jogress and needs no item; None when there is none."""
    from utils.jogress_utils import is_jogress
    data = ((module.get_monster(from_name, version) or module.find_monster(from_name)) if module else None) or {}
    for evo in data.get("evolve") or ():
        if evo.get("to") == to_name and not is_jogress(evo) and not evo.get("item"):
            return evo
    return None


def xros_materials(module, starter, fused, version=None):
    """The material a release gives back: what the DigiXros into *fused*
    took, as the module records it, the `defeat_tag` of *starter*'s DigiXros
    route into it ([] none). Where two materials grant the form (XWM's first
    rung: Pickmon or Chibickmon) the one beaten is not kept: [] too."""
    data = ((module.get_monster(starter, version) or module.find_monster(starter)) if module else None) or {}
    tags = []
    for evo in data.get("evolve") or ():
        if evo.get("to") == fused and is_xros_route(evo) and str(evo["defeat_tag"]) not in tags:
            tags.append(str(evo["defeat_tag"]))
    return tags if len(tags) == 1 else []


def release_partner(module_name, starter, fused, version=None):
    """A release's partner for its `record`: the material given back (a
    `form`), or None."""
    tags = xros_materials(runtime_globals.game_modules.get(module_name or ""), starter, fused, version)
    return {"name": tags[0], "module": module_name or "", "stage": 0} if tags else None


def party_slot(pet):
    """*pet*'s place in the party, or -1."""
    party = list(getattr(game_globals, "pet_list", None) or [])
    return party.index(pet) if pet in party else -1


def evolve(pet, name, version, kind="evolution", partner=None, item="", reward=True, route=None):
    """``pet.evolve_to(name, version)`` with its cutscene: *kind* "evolution",
    "item", "digimental" or "jogress"; *partner* a jogress partner's `form`
    taken before it changed; *item* the item used; *route* the route taken,
    whose cutscene it plays (`route_show`). An egg's evolution is a hatching:
    it plays the hatching cutscene (kind "hatch", no style or song; the
    device jingle sounds on its card). Returns evolve_to's result."""
    before = form(pet)
    # What the show needs from before the change: the DigiSoul fed (an
    # evolution clears it) and where the pet stands.
    dna, slot = list(getattr(pet, "dna", None) or []), party_slot(pet)
    style, music = "", ""
    hatching = kind == "evolution" and before["stage"] == 0
    if hatching:
        kind = "hatch"
    elif route is not None:
        # The form's routes, before it changes: a death route from a form
        # that holds a DigiXros is its release
        kind, style, music = route_show(route, kind, before["module"], item, routes=getattr(pet, "evolve", None))
        if kind == "digixros" and partner is None:
            # The material beaten: its tag is its name (XWM's build)
            partner = {"name": str(route.get("defeat_tag") or ""), "module": before["module"], "stage": 0}
        elif kind == "release" and partner is None:
            partner = release_partner(before["module"], name, before["name"], version)
    if not pet.evolve_to(name, version, reward=reward, jingle=False):
        return False
    show = record(kind, before["module"], before["name"], pet.name, getattr(pet, "stage", 0),
                  partner=partner, item=item, style=style, music=music)
    if style == "death" or kind == "release" or drawn_chi(pet):
        # (a Tamagotchi's plays on the main screen, ui.evolution.chi_evolution)
        show["pet"] = slot
    elif style == "digisoul":
        show["digisoul"] = fed_digisoul(route, dna)
    runtime_globals.evolution_shows.append(show)
    return True


def drawn_chi(pet):
    """Whether *pet* is drawn in the `_chi` format (a Tamagotchi): its death
    is its farewell (ui.evolution.chi_farewell), its form changes and its
    hatching its own (ui.evolution.chi_evolution)."""
    from utils import chi_format, pet_formats
    try:
        return pet_formats.of_pet(pet) is chi_format.FORMAT
    except Exception:
        return False


def plays_farewell(pet):
    """Whether *pet*'s death is its farewell: a pet drawn in the `_chi`
    format (a Tamagotchi; ui.evolution.chi_farewell)."""
    return drawn_chi(pet)


def farewell(pet):
    """Queue *pet*'s farewell, as it dies (owner, 2026-12-21: "a custom
    animation for death"): kind "farewell", with where it stood in the
    party, its age, its weight and the format it is drawn in."""
    show = record("farewell", getattr(pet, "module", ""), getattr(pet, "name", ""), "",
                  getattr(pet, "stage", 0))
    show.update(pet=party_slot(pet), age=int(getattr(pet, "age", 0) or 0),
                weight=int(getattr(pet, "weight", 0) or 0), format=getattr(pet, "sprite_format", None))
    runtime_globals.evolution_shows.append(show)
    return show


def pending():
    """Whether a show is waiting."""
    return bool(runtime_globals.evolution_shows)


def leave(default="game"):
    """Leave for the waiting shows (the cutscene goes back to the game), else
    for *default*."""
    change_scene("evolution" if pending() else default)
