"""The game's version, and which game a module needs (1.1).

A module.json may say ``"min_game_version": "1.1.0"``: the lowest Omnipet
that can run the module. Missing, null or "" means no minimum (every 1.0
module). This game refuses a module that needs a newer one, at load and at
install (utils.module_utils), and Omninet serves each game the newest
version of a module it can run (utilities/claude/docs/plan-module-min-version.md).

A version is one to three dot-separated whole numbers ("1.1" is 1.1.0);
anything after a space is ignored ("1.1.0 Beta 1" is 1.1.0). The Module
Editor's utils/GameVersion.cs copies these rules and the floor table below,
and Omninet copies the first floor rule: keep the three in step.
"""
import json
import os
import re
import sys

from core.version import VERSION

#: What a client that sends no version counts as: 1.0.0 and 1.0.1 send none.
LEGACY_CLIENT_VERSION = "1.0.1"

_NUMBERS = re.compile(r"([0-9]+)(?:\.([0-9]+))?(?:\.([0-9]+))?")   # ASCII digits, as GameVersion.cs

#: module.json's name_format when it names none: the Digimon frames every game reads.
DEFAULT_NAME_FORMAT = "$_dmc"


def parse(text):
    """(major, minor, patch) for *text*, or None when it is empty or cannot be read."""
    if text is None or isinstance(text, bool):
        return None
    words = str(text).split()
    if not words:
        return None
    match = _NUMBERS.fullmatch(words[0])
    if not match:
        return None
    return tuple(int(part or 0) for part in match.groups())


def text(version):
    """A parsed version written in full: (1, 1, 0) -> "1.1.0"."""
    return ".".join(str(part) for part in version)


def is_blank(minimum):
    """True when *minimum* asks for no game: None, "" or only spaces."""
    return minimum is None or (isinstance(minimum, str) and not minimum.strip())


def game_version():
    """This game's version, parsed (core.version.VERSION)."""
    return parse(VERSION)


def satisfies(minimum, version=None):
    """True when this game (or *version*) runs a module that needs *minimum*.

    No minimum is always met. A minimum this game cannot read is not: it was
    written by something newer than this game knows."""
    if is_blank(minimum):
        return True
    needed = parse(minimum)
    have = parse(VERSION if version is None else version)
    return needed is not None and have is not None and have >= needed


def platform_name():
    """The build the game runs as, for Omninet's X-Omnipet-Platform: the
    release manifest's when the build wrote one (auto-update plan §2.2),
    else android, windows (a frozen exe), gamepi (Linux on ARM) or
    python-desktop."""
    loaded = sys.modules.get("core.runtime_globals")   # only the game's own
    if loaded is not None and getattr(loaded, "IS_ANDROID", False):
        return "android"
    try:
        with open("release_manifest.json", encoding="utf-8") as f:
            platform = json.load(f).get("platform")
        if isinstance(platform, str) and platform.strip():
            return platform.strip()
    except (OSError, ValueError, AttributeError):
        pass
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        return "windows"
    if sys.platform.startswith("linux"):
        try:
            if os.uname().machine.lower().startswith(("arm", "aarch")):
                return "gamepi"
        except AttributeError:
            pass
    return "python-desktop"


def client_headers():
    """The headers every Omninet request carries: who is asking, so the
    server answers with what this game can run (no header means 1.0)."""
    number = text(game_version() or (1, 0, 1))
    platform = platform_name()
    return {
        "User-Agent": f"Omnipet/{number} ({platform})",
        "X-Omnipet-Version": VERSION,
        "X-Omnipet-Platform": platform,
    }


# --------------------------------------------------------------- the floor

def _read(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _battle_format(data):
    if isinstance(data, dict):
        try:
            return int(data.get("format") or 1)
        except (TypeError, ValueError):
            return 1
    return 1


def _items(data):
    if isinstance(data, dict):
        for key in ("items", "item"):
            if isinstance(data.get(key), list):
                return data[key]
        return next((v for v in data.values() if isinstance(v, list)), [])
    return data if isinstance(data, list) else []


#: The Vital Bracelet sets a 1.0 game does not look for (utils.vb_format)
_CARD_SETS = ("_vb", "_vbegg")


def _has_card_sets(module_dir):
    """Whether the module's HD folder holds a `_vb` or `_vbegg` set, zipped or not."""
    try:
        names = os.listdir(os.path.join(module_dir, "monsters_hidef"))
    except OSError:
        return False
    return any((name[:-4] if name.lower().endswith(".zip") else name).endswith(_CARD_SETS) for name in names)


def content(module_dir):
    """What the floor rules read from a module folder: module.json,
    battle.json and item.json (a file missing or unreadable adds nothing)."""
    module = _read(os.path.join(module_dir, "module.json"))
    module = module if isinstance(module, dict) else {}
    name_format = module.get("name_format")
    return {
        "battle_format": _battle_format(_read(os.path.join(module_dir, "battle.json"))),
        "name_format": name_format if isinstance(name_format, str) else "",
        "card_sets": _has_card_sets(module_dir),
        "non_combat": module.get("non_combat") is True,
        "permanent_items": any(isinstance(item, dict) and item.get("permanent") is True
                               for item in _items(_read(os.path.join(module_dir, "item.json")))),
        "declared": module.get("min_game_version"),
    }


#: The floor rules, oldest game first: the game each needs and the reason it
#: gives (the Module Editor's GameVersion.Rules word for word). Each later
#: release adds its own rows.
RULES = (
    ("1.1.0", lambda c: f"battle.json format {c['battle_format']} (journeys)" if c["battle_format"] >= 2 else None),
    ("1.1.0", lambda c: f"sprite format {c['name_format']}"
                        if c["name_format"] and c["name_format"] != DEFAULT_NAME_FORMAT else None),
    ("1.1.0", lambda c: "Vital Bracelet sprite sets (_vb)" if c["card_sets"] else None),
    ("1.1.0", lambda c: "non_combat" if c["non_combat"] else None),
    ("1.1.0", lambda c: "permanent items" if c["permanent_items"] else None),
)


def floor_of(content_):
    """(the lowest game *content_* needs, [its reasons]); ("", []) for none."""
    applying = [(parse(version), reason) for version, rule in RULES
                for reason in [rule(content_)] if reason]
    if not applying:
        return "", []
    highest = max(version for version, _ in applying)
    return text(highest), [reason for version, reason in applying if version == highest]


def module_floor(module_dir):
    """The lowest game the module in *module_dir* needs, with the reasons:
    ("1.1.0", ["battle.json format 2 (journeys)", ...]) or ("", [])."""
    return floor_of(content(module_dir))


def declared_minimum(module_dir):
    """module.json's min_game_version as written ("" for none, or when
    module.json cannot be read: the load reports that itself)."""
    module = _read(os.path.join(module_dir, "module.json"))
    value = module.get("min_game_version") if isinstance(module, dict) else None
    return "" if is_blank(value) else str(value).strip()
