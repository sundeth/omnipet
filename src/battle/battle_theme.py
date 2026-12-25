"""
Battle Theme - a battle's motifs and sounds by the device it is fought on
(owner, 2026-11-11: "apply the motifs and sounds by battle protocol used
(DMX for no protocol), so DMM battles sound and look like DMM ones").

    theme = theme_for(module_name)
    theme.banners        the device's banner set (ui/banners/<name>.py): its
                         READY in the battle's alert phase
    theme.sound(what)    the device's own sound for "ready", "shot", "crit",
                         "win" or "lose", or None for the game's

The device is the module being fought: the adventure's own, or the line a
connection battle is fought on. A module with no screens of its own drawn
yet, and a battle on no line (the arena, WiFi), takes the DMX's, the game's
default line. The banner sets are the trainings' (the minigame rework made
one a device), so a battle's READY is the one its device's training shows;
the device sounds are the ones lifted or transcribed from the owner's
recordings (the iC's, the Twin's, the Mini's): the other devices have none
yet and keep the game's.
"""

DEFAULT = "DMX"

#: theme -> its banner set and its own sounds
THEMES = {
    "DMX": {"banners": "dmx"},
    "DM20": {"banners": "dm20_oem"},
    "DMC": {"banners": "dmc"},
    "DMGZ": {"banners": "dmgz"},
    "DMM": {"banners": "dmm", "ready": "dmm_ready", "shot": "dmm_shot", "crit": "dmm_shot2", "win": "dmm_happy",
            "lose": "dmm_lose"},
    "IC": {"banners": "ic", "ready": "ic20_ready", "shot": "ic_shot", "crit": "ic_crit",
           "win": "ic_success", "lose": "ic_fail"},
    "PENC": {"banners": "penc"},
    "PENOG": {"banners": "penog"},
    "PENZ": {"banners": "penz"},
    "TWIN": {"banners": "twin", "ready": "twin_ready", "shot": "twin_shot", "crit": "twin_shot2",
             "win": "twin_happy", "lose": "twin_lose"},
    "VBE": {"banners": "vbe"},
}

#: module -> the theme it shares (a module not here and not a theme itself
#: takes DEFAULT)
MODULE_THEMES = {
    "DMXW": "DMX",
    "DMVR": "DM20", "DW1": "DM20",
    "DMOG": "DMC", "DMH": "DMC",
    "D-3": "PENC", "PENGZ": "PENC",
    "PEN20": "PENOG", "PENPROG": "PENOG",
    "VB": "VBE", "VH": "VBE",
    # The Mini Xros Wars' battle screens and sounds are the Mini's
    # (utilities/XWM/ui: the same battle, OK, WIN and LOSE screens).
    "XWM": "DMM",
}


class Theme:
    def __init__(self, name):
        self.name = name
        self._data = THEMES[name]
        self.banners = self._data["banners"]

    def sound(self, what):
        """The device's own sound for *what*, or None for the game's. A
        critical with no sound of its own sounds the device's shot."""
        if what == "crit":
            return self._data.get("crit") or self._data.get("shot")
        return self._data.get(what)

    def __repr__(self):
        return f"Theme({self.name!r})"


def theme_name(module_name):
    name = str(module_name or "")
    name = MODULE_THEMES.get(name, name)
    return name if name in THEMES else DEFAULT


def theme_for(module_name):
    """The Theme of a battle fought on *module_name*'s device."""
    return Theme(theme_name(module_name))
