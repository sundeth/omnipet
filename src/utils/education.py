"""
Education (2026-12-18; the DinoKun's grade, owner D16; any module can use
it). Shared by the game (GamePet) and the Android offline copy, which only
carries it: nothing changes it with time.

A pet has a grade only where its module's ``visible_stats`` names
"Education". The grade is a step on the module's ladder:

  module.json  education_grades   the steps' names, lowest first (default
                                  the DinoKun's E+ D+ C+ B+ A+)
  the pet      education          the step it is on; a new pet starts on
                                  the first, and it carries through its forms

It rises a step a Study or a petting (the device: "+1 per study or pet",
seen E+ -> D+ -> C+; the care scene and the Study game are still to build),
and the Medicine that empties the needs sets it back to the first step
(utils.care_rules.medicine_empties: "reset ... education to the minimum").
"""

from core import pet_stats

DEFAULT_GRADES = ("E+", "D+", "C+", "B+", "A+")


def shown(module) -> bool:
    """Whether *module*'s Digimon have a grade (visible_stats)."""
    stats = pet_stats.parse_visible_stats(getattr(module, "visible_stats", None) if module else None)
    return pet_stats.shows_stat(stats, "Education")


def grades(module):
    """The module's ladder, lowest first."""
    names = [str(g) for g in (getattr(module, "education_grades", None) or []) if str(g).strip()]
    return tuple(names) or DEFAULT_GRADES


def top(module) -> int:
    return len(grades(module)) - 1


def value(pet, module=None) -> int:
    try:
        step = max(0, int(getattr(pet, "education", 0) or 0))
    except (TypeError, ValueError):
        step = 0
    return min(step, top(module)) if module is not None else step


def label(pet, module) -> str:
    """The grade's name: "E+"."""
    return grades(module)[value(pet, module)]


def raise_grade(pet, module, steps=1) -> bool:
    """Up *steps* (a Study, a petting), not past the top; nothing where the
    module has no grade. Whether it changed."""
    if not shown(module):
        return False
    old = value(pet, module)
    pet.education = max(0, min(top(module), old + int(steps)))
    return pet.education != old


def reset(pet, module) -> bool:
    """Back to the first step (the Medicine). Whether it changed."""
    if not shown(module):
        return False
    old = value(pet, module)
    pet.education = 0
    return old != 0


def migrate(state):
    """A save from before the grade (a pet's ``__dict__``): the first step."""
    state.setdefault("education", 0)
