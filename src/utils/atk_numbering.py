"""Attack-sprite ids a saved pet carries, moved to its module's current numbering.

A pet copies `atk_main` / `atk_alt` out of its module when it hatches or
evolves, and the save keeps them. When a module's `atk/` folder is renumbered
those copies would name other pictures, so a pet saved before the change is
moved across here, picture for picture.

**PEN20 (2026-11-12).** The Pendulum Ver.20th numbers 117 attack sprites,
0-116 (the PEN20_ATTACK_INDEX sheet, borne out by its DigiROMs). The module's
folder held 108 of them closed up into a contiguous run, so from file 20 on a
file was not the device's sprite + 1 and the wire carried the wrong number.
The folder now holds all 117 at sprite + 1 -- the same pictures as the global
`assets/atk` -- and `PEN20_OLD_TO_NEW` takes each old file to the new file
with the identical picture (checked by pixels when the folder was rebuilt:
utilities/claude/pen20_attack_sheet_20261112.py).

**DM20 (2026-11-12, step 2).** The Ver.20th draws 46 of the same 117 pictures
and numbers them its own way (`protocol_constants.DM20.SHOT_BANK`). Its folder
held 44 of them closed up into a run; it now holds the same 117 files as
PEN20's, the wire translating through the bank, and `DM20_OLD_TO_NEW` takes
each old file to the new file with the same picture.

A pet is moved only once its module's folder is the new one (`117.png`
present): a game updated before its module keeps drawing from the old folder,
and the pet keeps the numbers that folder means. `atk_numbering` on the pet
is the last step it is on: each module's change is moved once, by its own
step, so a DM20 pet marked at step 1 (before DM20 changed) is still moved.
"""
import os

#: The numbering a pet hatched today carries.
CURRENT = 2

#: Old PEN20 `atk/` file (1-108) -> the new file with the same picture.
PEN20_OLD_TO_NEW = dict(zip(range(1, 109), (
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19,          # 1-19
    21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38,     # 20-38
    39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56,     # 39-56
    57, 58, 59, 60, 61, 62, 63, 64,                                             # 57-63
    66, 67, 68, 70, 73, 74, 75, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87,     # 64-81
    88, 90, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105,       # 82-97
    106, 107, 108, 109, 110, 111, 113, 114, 115, 116, 117,                      # 98-108
)))

#: Old DM20 `atk/` file (1-44) -> the new file with the same picture.
DM20_OLD_TO_NEW = dict(zip(range(1, 45), (
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19,          # 1-19
    21, 22, 23, 24, 25, 26, 27, 28, 30, 31, 32, 33, 34, 37, 38, 40, 41, 42,     # 20-37
    43, 48, 49, 50, 52, 54, 55,                                                 # 38-44
)))

#: module -> (the step that renumbered it, the table, the file whose presence
#: marks the new folder)
RENUMBERED = {"PEN20": (1, PEN20_OLD_TO_NEW, "117.png"),
              "DM20": (2, DM20_OLD_TO_NEW, "117.png")}

ATK_FIELDS = ("atk_main", "atk_alt")


def _module_folder(module_name):
    try:
        from utils.module_utils import get_module
        module = get_module(module_name)
    except Exception:
        return None
    return getattr(module, "folder_path", None) if module else None


def _on_new_folder(module_name, folder_of) -> bool:
    """Whether the module's installed folder is its current numbering."""
    renumbered = RENUMBERED.get(module_name)
    if not renumbered:
        return True
    folder = folder_of(module_name)
    return bool(folder) and os.path.isfile(os.path.join(folder, "atk", renumbered[2]))


def mark_hatched(pet, folder_of=_module_folder) -> None:
    """Mark a pet that just took its ids from its installed module.

    Its ids are whatever that folder means, so it is marked current only when
    the folder is: a pet that took them from a module not yet updated is put
    before that module's step, and `migrate` moves it once the new module is
    installed.
    """
    module = getattr(pet, "module", None)
    if _on_new_folder(module, folder_of):
        pet.atk_numbering = CURRENT
    else:
        pet.atk_numbering = min(getattr(pet, "atk_numbering", 0), RENUMBERED[module][0] - 1)


def migrate(pet, folder_of=_module_folder) -> bool:
    """Move a loaded pet's attack ids to its module's numbering; True if moved.

    A pet already on the current numbering, or from a module never
    renumbered, is only marked. A pet whose module is missing or still has
    the old folder is left unmarked, so it is moved once the module arrives.
    `atk_alt_2` names the crit bank, a different folder, and is never touched.
    """
    marker = getattr(pet, "atk_numbering", 0)
    if marker >= CURRENT:
        return False
    renumbered = RENUMBERED.get(getattr(pet, "module", None))
    if not renumbered or marker >= renumbered[0]:
        pet.atk_numbering = CURRENT
        return False
    if not _on_new_folder(pet.module, folder_of):
        return False
    table = renumbered[1]
    for field in ATK_FIELDS:
        value = int(getattr(pet, field, 0) or 0)
        if value:
            setattr(pet, field, table.get(value, value))
    pet.atk_numbering = CURRENT
    return True
