"""The device_version a saved pet carries, moved to its module's numbering.

**DM20 and DMVR (2026-11-23).** The Ver.20th line sends Versions A-E as 0-4,
and `devices.json` now says so where it listed 1-5 (owner's decision, on
humulos's Copy Get table, whose codes send A-E as 0-4). A pet keeps the
device_version it hatched with, so one saved before the change would announce
the next device.

The test other lines use (device_version == gameplay version) does not work
here: these rosters have 16 gameplay versions, so a pet can hold a form of
another version, and a pet already moved could match it again. So the pet
carries `device_numbering`, the step it is on, and is moved once.

A pet is moved only once its module's `devices.json` is the new one (a device
numbered 0): a game updated before its module keeps the numbers that file means.
"""

#: The numbering a pet hatched today carries.
CURRENT = 1

ZERO_BASED_MODULES = ("DM20", "DMVR", "DMRV")
#: The old numbers. A pet made without hatching may carry a gameplay version
#: above these (6-16), which never named a device and is left alone.
OLD_RANGE = (1, 5)


def _module_devices(module_name):
    try:
        from utils.module_utils import get_module
        module = get_module(module_name)
    except Exception:
        return None
    return getattr(module, "devices", None) if module else None


def _on_new_numbering(module_name, devices_of) -> bool:
    if module_name not in ZERO_BASED_MODULES:
        return True
    for device in devices_of(module_name) or []:
        try:
            if int(device.get("device_version")) == 0:
                return True
        except (AttributeError, TypeError, ValueError):
            continue
    return False


def mark_hatched(pet, devices_of=_module_devices) -> None:
    """Mark a pet that just took its device_version from its installed module."""
    pet.device_numbering = CURRENT if _on_new_numbering(getattr(pet, "module", None), devices_of) else 0


def migrate(pet, devices_of=_module_devices) -> bool:
    """Move a loaded pet to its module's numbering; True if its number changed."""
    if getattr(pet, "device_numbering", 0) >= CURRENT:
        return False
    module = getattr(pet, "module", None)
    if module not in ZERO_BASED_MODULES:
        pet.device_numbering = CURRENT
        return False
    if not _on_new_numbering(module, devices_of):
        return False
    pet.device_numbering = CURRENT
    try:
        number = int(pet.device_version)
    except (AttributeError, TypeError, ValueError):
        return False
    if OLD_RANGE[0] <= number <= OLD_RANGE[1]:
        pet.device_version = number - 1
        return True
    return False
