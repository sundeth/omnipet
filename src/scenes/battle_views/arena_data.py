"""
The arena hub's data for the Battle scene (UI rework 3.0, 2026-11-17): the
ARENA tab and its screens (arena_screens) read the season, the team, a
finished team waiting for its results and what to say, as the Connect
scene's ArenaView fetches them.

ArenaData is ArenaView with the readings the tab wants: the same worker
(``_refresh_async``), the same server calls, the freezer locks it repairs and
the season results it applies to the pets (``_apply_finished``).
One instance lives while the Battle scene shows the ARENA (``ArenaData.get``),
shared by the tab and the screens it opens, refreshed when the tab opens.
"""
from datetime import datetime

from core import runtime_globals
from scenes.connect_views.arena_view import ArenaView, _parse_time, _short_delta


#: The tab's states (state())
LOADING, OFFLINE, NO_SEASON, CLOSING, PENDING, NO_TEAM, TEAM, SPENT = (
    "loading", "offline", "no_season", "closing", "pending", "no_team", "team", "spent")


class ArenaData(ArenaView):
    """ArenaView's data and worker; ``version`` grows whenever something
    new arrived (the tab rebuilds on it)."""

    _current = None

    @classmethod
    def get(cls, refresh=True):
        """The shared instance (made, or refreshed when *refresh*)."""
        if cls._current is None:
            cls._current = cls()
        elif refresh and not cls._current._loading:
            cls._current._notice = getattr(runtime_globals, "arena_notice", None) or cls._current._notice
            runtime_globals.arena_notice = None
            cls._current._refresh_async()
        return cls._current

    @classmethod
    def peek(cls):
        return cls._current

    @classmethod
    def forget(cls):
        if cls._current is not None:
            cls._current._drop_sprites()
        cls._current = None

    def __init__(self):
        self.version = 0
        self.rendered = False
        super().__init__()

    def _render_state(self):
        super()._render_state()
        self.rendered = True
        self.version += 1

    def _show_notice(self):
        self.version += 1

    def cleanup(self):
        self._drop_sprites()

    # ------------------------------------------------------------ reading
    @property
    def season(self):
        return self._season

    @property
    def team(self):
        return self._team

    @property
    def pending(self):
        return self._pending_team

    @property
    def sprites(self):
        return getattr(self, "_sprites", None) or []

    def state(self):
        if not self.rendered:
            return LOADING
        if self._pending_team:
            return PENDING
        if not self._season:
            if self._closing_team:
                return CLOSING
            return OFFLINE if self._season_unreachable else NO_SEASON
        if not self._team:
            return NO_TEAM
        if self._team.get("daily_battles_remaining") == 0:
            return SPENT
        return TEAM

    def message(self):
        """What to say in the description bar: the last action's notice, else
        the info line (new defences, the next attacks, defences so far)."""
        notice = self._notice
        if isinstance(notice, dict):
            return notice.get("text", "")
        if notice:
            return str(notice)
        return self.info_label.text

    def attacks(self):
        """(left, per day) attacks, either None when unknown."""
        team = self._team or {}
        left = team.get("daily_battles_remaining")
        per_day = ((self._season or {}).get("config") or {}).get("attacks_per_day")
        return left, per_day

    def next_attacks(self):
        """How long until the next attacks ("2h 10m"), or ""."""
        nxt = _parse_time((self._team or {}).get("next_attacks_at"))
        if nxt is None:
            return ""
        return _short_delta((nxt - datetime.now(nxt.tzinfo)).total_seconds())

    def time_left(self):
        """The season's time left, short ("6d 4h"), or ""."""
        season = self._season or {}
        end = _parse_time(season.get("ends_at")) if season.get("ends_at") else None
        if end is None and season.get("end_date"):
            end = _parse_time(str(season["end_date"]) + "T23:59:59")
        if end is None:
            return ""
        now = datetime.now(end.tzinfo) if end.tzinfo else datetime.now()
        seconds = (end - now).total_seconds()
        return "ending" if seconds <= 0 else _short_delta(seconds)

    def rank(self, team=None):
        team = team or self._team or {}
        rank = team.get("rank") or team.get("final_rank")
        total = team.get("season_teams")
        if rank and total:
            return f"{rank}/{total}"
        return str(rank) if rank else "-"
