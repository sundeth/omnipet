"""Modules that have been renamed, and the names they used to go by.

A save, an installed folder, an online opponent and a stored arena battle can
all still say a module's old name. Each reads it through here, so the old name
never reaches the game. No imports: the arena engine runs this on the server.
"""

#: Old name -> current name. Read on load and written back under the new name.
#: Mirrors protocol_constants.LEGACY_FORMAT_NAMES, which does the same for the
#: battle format a module declares.
LEGACY_MODULE_NAMES = {"DM": "DMOG", "PEN": "PENOG", "DMRV": "DMVR"}

#: Renames an installed copy follows on disk. DM and PEN are absent: 1.0 made
#: DMOG and PENOG new listings, and an installed Beta copy keeps its folder.
RENAMED_MODULE_FOLDERS = {"DMRV": "DMVR"}

#: The name a module's first-time coin rewards are claimed under. The server
#: remembers a claim by its key, so a renamed module keeps its old key or every
#: reward already paid could be claimed again.
REWARD_KEY_NAMES = {"DMVR": "DMRV"}


def current_module_name(name):
    """*name*, or what that module is called now."""
    return LEGACY_MODULE_NAMES.get(name, name)


def all_module_names(name):
    """Every name *name*'s module goes by: the current one first."""
    current = current_module_name(name)
    return [current] + [old for old, new in LEGACY_MODULE_NAMES.items() if new == current]


def current_module_key(key):
    """A ``module@version`` or ``module@CODE`` key under the current name."""
    if not isinstance(key, str) or "@" not in key:
        return key
    module, _, rest = key.partition("@")
    return "%s@%s" % (current_module_name(module), rest)


def reward_key_name(name):
    """The module name to put in a first-time reward's idempotency key."""
    return REWARD_KEY_NAMES.get(name, name)


def renamed_digidex(entries):
    """(*entries* under the current names, one per Digimon; whether any moved).

    A player who met a Digimon under both names keeps one entry for it.
    """
    result, seen, changed = [], set(), False
    for entry in entries or []:
        if isinstance(entry, dict) and entry.get("module") in LEGACY_MODULE_NAMES:
            entry = dict(entry, module=LEGACY_MODULE_NAMES[entry["module"]])
            changed = True
        if isinstance(entry, dict):
            identity = (entry.get("name"), entry.get("module"), entry.get("version"))
            if identity in seen:
                changed = True
                continue
            seen.add(identity)
        result.append(entry)
    return result, changed
