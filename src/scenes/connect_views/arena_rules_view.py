"""
Arena rules - how a season's rules read (its name, dates, attributes).

The RULES screen (battle_views.arena_screens.RulesView) shows the season's
start/end times, its battle settings (attacks per day, charge, team size,
rank prizes) and any restrictions that constrain which pets can join: allowed
stages, attributes, or modules. The restriction keys are the ones the
server's arena engine (``battle.arena.engine.restriction_error``) checks:

    {
        "allowed_stages":    [3, 4, 5],
        "allowed_attributes":["Vaccine", "Data"],
        "allowed_modules":   ["DMX", "DM20"],
    }

The 1.0 screen this module held (ArenaRulesView) was never opened since the arena
moved to the Battle scene (battle_views.arena_screens) and was removed on
2026-11-24 (the UI audit); its helpers below are what the arena screens,
the tests and the arena simulator use.
"""
from datetime import date as _date, datetime as _datetime



_MONTH_ABBR = [
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
]


def _parse_iso_date(value: str):
    """Parse an ISO date or datetime string into a date object; None on failure."""
    if not value:
        return None
    try:
        if "T" in value:
            return _datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        return _date.fromisoformat(value)
    except Exception:
        return None


def _format_week_label(value: str) -> str:
    """Format a season date as e.g. ``MAY WEEK 1`` (no year, 3-letter month).

    Falls back to the raw string if the date can't be parsed.
    """
    d = _parse_iso_date(value)
    if not d:
        return value or "?"
    month = _MONTH_ABBR[d.month - 1]
    # 1-indexed week-of-month: day 1-7 = WEEK 1, 8-14 = WEEK 2, etc.
    week = ((d.day - 1) // 7) + 1
    return f"{month} WEEK {week}"


def _attribute_name(value) -> str:
    """Vaccine / Data / Virus / Free, however the season wrote it."""
    from battle.arena.engine import ATTRIBUTE_NAMES, ArenaError, normalize_attribute
    try:
        return ATTRIBUTE_NAMES[normalize_attribute(value)]
    except ArenaError:
        return str(value)


def _format_moment(value: str) -> str:
    """A season boundary in local time, e.g. ``OCT 05 14:00``."""
    if not value or "T" not in value:
        return _format_week_label(value)
    try:
        moment = _datetime.fromisoformat(value.replace("Z", "+00:00"))
        if moment.tzinfo is not None:
            moment = moment.astimezone()
        return f"{_MONTH_ABBR[moment.month - 1]} {moment.day:02d} {moment.hour:02d}:{moment.minute:02d}"
    except Exception:
        return value


def _format_season_name(season: dict) -> str:
    """Display-friendly season name.

    The server auto-generates names like ``"Week of May 10, 2026"`` which
    overflow the 240px-wide title: those become a derived ``MAY WEEK 1``
    label from the season's start date. A season with a name of its own (a
    themed or special-rules season) shows that name.
    """
    import re

    raw = (season.get('name', 'No season') if season else 'No season') or ''
    automatic = re.match(r"\s*Week\s+of\s+", raw, re.IGNORECASE) or not raw.strip()
    start = season.get('start_date') if season else None
    if start and automatic:
        derived = _format_week_label(start)
        if derived and derived != "?":
            return derived
    if not automatic:
        return raw
    # Match patterns like "Week of May 10, 2026"
    m = re.match(
        r"\s*Week\s+of\s+([A-Za-z]+)\s+(\d{1,2})(?:\s*,\s*\d{4})?\s*$",
        raw, re.IGNORECASE,
    )
    if m:
        month_name = m.group(1).upper()[:3]
        day = int(m.group(2))
        week = ((day - 1) // 7) + 1
        return f"{month_name} WEEK {week}"
    return raw
