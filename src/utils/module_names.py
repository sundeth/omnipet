"""Modules, and Digimon inside a module, that have been renamed, and the
names they used to go by.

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


#: Digimon renamed inside a module, old name -> current name, by module. A
#: module's Digimon carry the Digimon Database's English name (the owner,
#: 2026-12-16: "if a module has non normalized digimon names, those names need
#: to be normalized"); DMXW 1.0 shipped humulos's Japanese spellings, and
#: PENZ its Japanese Scorpiomon (スコピオモン), which is the Database's
#: SkullScorpiomon (its English Scorpiomon is another Digimon). A save,
#: the freezer, the Digidex, a Friend list, an online opponent and a stored
#: arena battle can still say the old name: each reads it through here.
#: Apollomon：Whispered is digimon.net's spelling (a full-width colon), which
#: the Database files it under; the game's fonts draw it as ":"
#: (asset_utils._PixelFont.SUBSTITUTES).
#: DINOKUN's pets had stand-in names until 2026-12-20 (the owner: "more
#: creative names instead of a generic 'blob'").
#: Whamon (Adult) was Whamon (Champion), the dub's stage name, until 2026-12-22.
RENAMED_DIGIMON = {
    "DINOKUN": {
        "Small Blob": "Babykun",
        "Big Blob": "Mochikun",
        "T-Rex Tail": "Piyokun",
        "T-Rex Feet": "Gabukun",
        "T-Rex Teen": "Gaokun",
        "T-Rex": "Rexkun",
        "Bronto Tail": "Shizukun",
        "Bronto Feet": "Happakun",
        "Bronto Teen": "Nobikun",
        "Brontosaurus": "Brontokun",
        "Tricera Tail": "Korokun",
        "Tricera Feet": "Potekun",
        "Tricera Teen": "Tsunokun",
        "Triceratops": "Tricerakun",
        "Dino Angel": "Angekun",
        "Dino Demon": "Devikun",
    },
    "DMXW": {
        "Ancient Volcamon": "AncientVolcanomon",
        "Anubimon": "Anubismon",
        "Apollomon Whispered": "Apollomon：Whispered",
        "Belial Vamdemon": "MaloMyotismon",
        "Daipenmon": "DaiPenmon",
        "Dark Knightmon": "DarkKnightmon",
        "Darkness Bagramon": "DarknessBagramon",
        "Deadly Axemon": "DeadlyAxemon",
        "Death Meramon": "SkullMeramon",
        "Gran Kuwagamon": "GranKuwagamon",
        "Grand Locomon": "GroundLocomon",
        "Huanglongmon": "Fanglongmon",
        "Ice Devimon": "IceDevimon",
        "Lady Devimon": "LadyDevimon",
        "Lucemon: Falldown Mode": "Lucemon: Chaos Mode",
        "Mad Leomon": "MadLeomon",
        "Mammon": "Mammothmon",
        "Marin Devimon": "MarineDevimon",
        "Mugendramon": "Machinedramon",
        "Neo Vamdemon": "NeoMyotismon",
        "Octmon": "Octomon",
        "Skull Knightmon": "SkullKnightmon",
        "Slash Angemon": "SlashAngemon",
        "Valvemon": "Bulbmon",
        "Venom Vamdemon": "VenomMyotismon",
        "Waru Monzaemon": "WaruMonzaemon",
    },
    "PENZ": {
        "Scorpiomon": "SkullScorpiomon",
    },
    **{module: {"Whamon (Champion)": "Whamon (Adult)"}
       for module in ("DMC", "DM20", "DMVR", "DMOG", "DW1")},
}


def current_digimon_name(module, name):
    """What the Digimon *name* of *module* is called now (*name* when it was
    never renamed). *module* may be an old module name."""
    return RENAMED_DIGIMON.get(current_module_name(module), {}).get(name, name)


def all_digimon_names(module, name):
    """Every name the Digimon *name* of *module* goes by: the current one
    first. A module installed from before the rename still holds an old one
    (module_utils.installed_digimon_name picks the one it holds)."""
    renames = RENAMED_DIGIMON.get(current_module_name(module), {})
    current = renames.get(name, name)
    return [current] + [old for old, new in renames.items() if new == current and old != current]


def renamed_digidex(entries, name_of=current_digimon_name):
    """(*entries* under the current names, one per Digimon; whether any moved).

    *name_of(module, name)* gives a Digimon's name; the game passes
    module_utils.installed_digimon_name, the name its installed module holds.
    A player who met a Digimon under both names keeps one entry for it.
    """
    result, seen, changed = [], set(), False
    for entry in entries or []:
        if isinstance(entry, dict) and entry.get("module") in LEGACY_MODULE_NAMES:
            entry = dict(entry, module=LEGACY_MODULE_NAMES[entry["module"]])
            changed = True
        if isinstance(entry, dict):
            current = name_of(entry.get("module"), entry.get("name"))
            if current != entry.get("name"):
                entry = dict(entry, name=current)
                changed = True
        if isinstance(entry, dict):
            identity = (entry.get("name"), entry.get("module"), entry.get("version"))
            if identity in seen:
                changed = True
                continue
            seen.add(identity)
        result.append(entry)
    return result, changed
