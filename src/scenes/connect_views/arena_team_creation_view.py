"""
Arena team creation - which pets may join a season's team, and how one is sent.

The TEAM screen (battle_views.arena_screens.TeamView) picks them. The season
decides the team size (``min_team_size`` / ``max_team_size`` in its config:
1-3, or exactly one size). Pets are disabled in the strip
when the server cannot field them this season (their module is not
published there), when they break the season's restrictions, or when they
already fought a season in their current form (they may come back once they
evolve). The server rebuilds every Digimon from its own module data and
re-checks all of this; the client check only saves a rejected round trip.

Confirming asks twice: the second press registers the team, and the
chosen pets go to the freezer, locked until the season ends
(``game_globals.lock_pets_for_arena``).

The 1.0 screen this module held (ArenaTeamCreationView) was never opened since the arena
moved to the Battle scene (battle_views.arena_screens) and was removed on
2026-11-24 (the UI audit); its helpers below are what the arena screens,
the tests and the arena simulator use.
"""
from datetime import datetime

from utils import ailments
from battle.arena.engine import ArenaError, TEAM_SIZE, normalize_attribute
from utils import arena_pets


# The largest arena team (the battle has three lanes); the season's config
# narrows it. A server that sends no size rule takes exactly three.
MAX_TEAM_SIZE = TEAM_SIZE
REQUIRED_TEAM_SIZE = TEAM_SIZE

_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
           "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def team_size_range(season: dict | None) -> tuple:
    """(min, max) Digimon per team for *season*."""
    config = (season or {}).get('config') or {}
    if 'min_team_size' not in config and 'max_team_size' not in config:
        return REQUIRED_TEAM_SIZE, REQUIRED_TEAM_SIZE
    low = int(config.get('min_team_size') or 1)
    high = int(config.get('max_team_size') or MAX_TEAM_SIZE)
    low = max(1, min(MAX_TEAM_SIZE, low))
    high = max(low, min(MAX_TEAM_SIZE, high))
    return low, high


def size_text(low: int, high: int) -> str:
    return f"{low}" if low == high else f"{low}-{high}"


def _attribute_set(values) -> set:
    allowed = set()
    for value in values or []:
        try:
            allowed.add(normalize_attribute(value))
        except ArenaError:
            pass
    return allowed


def _pet_passes(pet, restrictions: dict, server_modules=None,
                season_id=None) -> tuple[bool, str]:
    """Return ``(ok, reason)`` for whether *pet* may join an arena team.

    Covers:
        * Universal arena eligibility -- a living pet that can attack and
          has power, and has not been edited.
        * The server's module list: a module the server cannot field
          (not published there) cannot battle this season
          (*server_modules* None = not loaded).
        * One season per form: a pet that already fought a season in its
          current form must evolve first (*season_id* is the running one).
        * Season restrictions (``allowed_stages`` / ``allowed_attributes``
          / ``allowed_modules``), as the server engine reads them.

    Returns ``True, ""`` if the pet is eligible, or ``False, reason``
    with a short human-readable reason ready for the status label.
    """
    if getattr(pet, 'edited', False):
        return False, "Edited pets aren't allowed"
    if getattr(pet, 'state', None) == "dead":
        return False, "Pet is dead"
    if int(getattr(pet, 'power', 0) or 0) <= 0 or int(getattr(pet, 'atk_main', 0) or 0) <= 0:
        return False, "Pet cannot battle"
    if server_modules is not None and getattr(pet, 'module', None) not in server_modules:
        return False, "Module not in this arena season"
    fought = arena_pets.fought_form(pet, season_id)
    if fought:
        return False, "Fought last season: evolve it first"

    restrictions = restrictions or {}
    stages = restrictions.get('allowed_stages')
    if stages and getattr(pet, 'stage', None) not in stages:
        return False, "Wrong stage for this season"
    attributes = restrictions.get('allowed_attributes')
    if attributes:
        try:
            attribute = normalize_attribute(getattr(pet, 'attribute', ''))
        except ArenaError:
            attribute = None
        if attribute not in _attribute_set(attributes):
            return False, "Wrong attribute for this season"
    modules = restrictions.get('allowed_modules')
    if modules and getattr(pet, 'module', None) not in modules:
        return False, "Wrong module for this season"
    return True, ""


def _version(pet) -> int:
    """The pet's species version as monster.json writes it (0 included)."""
    try:
        return int(getattr(pet, 'version', 1))
    except (TypeError, ValueError):
        return 1


def _pet_to_upload(pet) -> dict:
    """What the /teams endpoint takes for one pet: who it is and its care.

    The battle uses the species stats (stage, attribute, power, HP,
    attacks) from the server's own module copy; the game's own values ride
    in ``base`` only so the server can refuse a pet whose data was edited.
    ``uid`` follows the Digimon across seasons and ``pet_json`` is its full
    save copy, which the server keeps with the team.
    """
    try:
        from utils.module_utils import get_module
        module_version = str(get_module(pet.module).version)
    except Exception:
        module_version = None
    return {
        'name': pet.name,
        'module_name': pet.module,
        'module_version': module_version,
        # Version 0 is a real version (PENC's Agumon): never `or 1`.
        'pet_version': _version(pet),
        'uid': arena_pets.pet_uid(pet),
        'base': arena_pets.pet_base(pet),
        'pet_json': arena_pets.pet_snapshot(pet),
        'status': {
            'level': int(getattr(pet, 'level', 1) or 1),
            'strength': int(getattr(pet, 'strength', 0) or 0),
            'hunger': int(getattr(pet, 'hunger', 0) or 0),
            'weight': int(getattr(pet, 'weight', 0) or 0),
            'effort': int(getattr(pet, 'effort', 0) or 0),
            'traited': bool(getattr(pet, 'traited', False)),
            'shook': bool(getattr(pet, 'shook', False)),
            'vital_values': int(getattr(pet, 'vital_values', 0) or 0),
            'sick': ailments.ailing(pet),
            'state': getattr(pet, 'state', ''),
            'edited': bool(getattr(pet, 'edited', False)),
        },
    }


def _parse_server_time(value) -> float | None:
    """A server ISO datetime as unix time, or None."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).timestamp()
    except (TypeError, ValueError):
        return None


def format_local_moment(unix_time) -> str:
    """``OCT 20 14:00`` in local time, for lock and season messages."""
    if not unix_time:
        return "?"
    moment = datetime.fromtimestamp(unix_time)
    return f"{_MONTHS[moment.month - 1]} {moment.day:02d} {moment.hour:02d}:{moment.minute:02d}"
