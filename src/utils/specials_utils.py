"""
What a party module offers beside its battles: today, the Digimon Twin's
Event Communication (Battle > LINK > EVENT) and the name a module gives its
codes.

* ``event``     the Event Communication (module.json ``event_communication``),
                offered while one of the module's pets is in the party;
                ``data["mode"]`` is how it links (utils.event_communication.mode):
                with a serial adapter plugged in, one pet with a real Twin; else
                two or more of them together; one pet and no adapter shows it
                disabled (``enabled`` False, ``description`` says why).

Only the modules of the current party's pets are listed, each once, in party
order, and only when they offer something.

The Specials hub that listed shops, passwords and the iC's minigames here was
removed on 2026-11-21 (the Shop, the Library's Secrets and the Training
scene took them over); its entries and icons went on 2026-11-24.
"""

from dataclasses import dataclass, field

from core import game_globals, runtime_globals
from utils import event_communication


@dataclass
class Special:
    kind: str
    module: object
    title: str
    description: str
    data: dict = field(default_factory=dict)
    #: False shows the tile greyed and refuses it (an Event with nothing to
    #: link with).
    enabled: bool = True


def password_title(module) -> str:
    """What the module calls its codes ("Copymon"), or "Password"."""
    return (getattr(module, "passwords_title", "") or "").strip() or "Password"


def module_specials(module) -> list:
    """Everything *module* offers, in the order it is listed."""
    if module is None:
        return []
    specials = []
    mode = event_communication.mode(game_globals.pet_list, module)
    if mode != event_communication.NONE:
        description = {
            event_communication.SERIAL: "Event Communication with a real device.",
            event_communication.LOCAL: "Event Communication among its Digimon.",
        }.get(mode, "Needs a second Digimon or a connected adapter.")
        specials.append(Special(
            "event", module, "Event", description,
            {"mode": mode}, enabled=mode != event_communication.OFFLINE))
    return specials


def party_specials() -> list:
    """``[(module, [Special, ...]), ...]`` for each party module that offers
    something, in party order."""
    modules = getattr(runtime_globals, "game_modules", None) or {}
    seen, entries = set(), []
    for pet in game_globals.pet_list:
        name = getattr(pet, "module", None)
        if name in seen:
            continue
        seen.add(name)
        module = modules.get(name)
        specials = module_specials(module)
        if specials:
            entries.append((module, specials))
    return entries
