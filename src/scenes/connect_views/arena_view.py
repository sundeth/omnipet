"""
ArenaView - the Omninet arena hub's data: the season, the player's team, a
finished team waiting for its results, and what to say about them, fetched on
a worker thread (``_refresh_async``).

It was the Connect scene's hub screen (FIND BATTLE, CREATE TEAM, RULES,
RANKS, HISTORY over a 1.0 TitleScene); that screen went with the Connect
scene and was removed on 2026-11-24 (the UI audit), and the labels and
buttons it still filled for nobody on 2026-12-01 (the unused-code cleanup).
Its only subclass is the Battle scene's ``battle_views.arena_data.ArenaData``:
the ARENA tab and its screens (arena_screens) read the data and the info line
(``info_label``).

A team from a finished season whose results were not seen yet takes the hub
over (RESULTS: the coins are claimed there). Team pets never leave the save:
they sit locked in the freezer until their season ends. When the server
reports a season finished, the record of the team's server copies is added
to the pets and their locks are released
(``utils.arena_pets.apply_season_results``).
"""
import threading
import time
from datetime import datetime

from core import runtime_globals, game_globals
from scenes.connect_views import Line
from services.omninet_service import UNREADABLE_ANSWER, omninet_service


def _parse_time(value):
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    return moment


def _short_delta(seconds: float) -> str:
    minutes = max(1, int(seconds // 60))
    if minutes >= 24 * 60:
        return f"{minutes // (24 * 60)}d {(minutes // 60) % 24}h"
    if minutes >= 60:
        return f"{minutes // 60}h {minutes % 60}m"
    return f"{minutes}m"


def _sprite_pets(team: dict) -> list:
    """Throwaway pets to draw a team's sprites (from its battle entries)."""
    from utils.arena_replay import _local_pet
    pets = []
    for row in (team or {}).get('pets') or []:
        entry = ((row or {}).get('extra_data') or {}).get('arena_entry')
        if not entry:
            entry = {"module": row.get('module_name'), "name": row.get('name'),
                     "version": int(row.get('pet_version') if row.get('pet_version') not in (None, "") else 1),
                     "level": row.get('level', 1)}
        try:
            pets.append(_local_pet(entry))
        except Exception:  # module not installed here: the name still shows
            pets.append(None)
    return pets


#: What OmninetService returns when no answer came, or one it cannot read.
_FETCH_FAILURES = ("Cannot connect to server", "Connection timeout", UNREADABLE_ANSWER,
                   "Omninet request failed, try again later")


def season_fetch_failed(message) -> bool:
    """Whether a refused current-season request failed to reach Omninet
    (no answer, a gateway error, a page it cannot read) rather than being
    told that no season is running (404 "No arena season is running")."""
    text = str(message or "")
    return text in _FETCH_FAILURES or text.startswith("Request failed: 5")


class ArenaView:
    """The arena hub's data and its worker (see the module doc)."""

    def __init__(self):
        # Server data (filled in by background fetch)
        self._season = None
        #: The season could not be fetched (no answer, an error page), as
        #: opposed to the server saying no season is running.
        self._season_unreachable = False
        self._team = None
        # Finished-season team whose results were not seen yet. When set,
        # the view shows those results before anything else.
        self._pending_team = None
        self._loading = True
        self._fetch_lock = threading.Lock()
        # A finished team whose season the server has not closed yet (its
        # clock runs once a minute), and when to look again by itself: at
        # the next attack day, or every few seconds while results are due.
        self._closing_team = None
        self._refresh_at = None
        # What the last action left to say (a battle result, a registered
        # team), shown once.
        self._notice = getattr(runtime_globals, 'arena_notice', None)
        runtime_globals.arena_notice = None
        #: The line about the team: new defences, the next attacks, or what
        #: to do (ArenaData.message reads it)
        self.info_label = Line()

        self._show_notice()
        self._refresh_async()

    def _show_notice(self):
        """Something new to say in ``_notice`` (ArenaData counts it)."""

    # ------------------------------------------------------------------
    # Background data fetch
    # ------------------------------------------------------------------

    def _refresh_async(self):
        if not self._fetch_lock.acquire(blocking=False):
            return
        self._loading = True

        def _worker():
            sprites = None
            try:
                ok_s, season = omninet_service.get_current_season()
                if ok_s and isinstance(season, dict):
                    self._season = season
                    self._season_unreachable = False
                else:
                    self._season = None
                    self._season_unreachable = not ok_s and season_fetch_failed(season)

                ok_t, team = omninet_service.get_current_team()
                if ok_t and isinstance(team, dict):
                    self._team = team
                    self._lock_loose_pets(team)
                    sprites = _sprite_pets(team)
                else:
                    self._team = None

                # Finished seasons: their results go onto the pets, and
                # unclaimed results are shown first.
                self._pending_team = self._fetch_pending_past_team()
                if self._pending_team:
                    sprites = _sprite_pets(self._pending_team)
            except Exception as exc:
                runtime_globals.game_console.log(f"[ArenaView] Refresh error: {exc}")
            finally:
                self._loading = False
                self._fetch_lock.release()
                self._drop_sprites()
                self._sprites = sprites
                self._render_state()

        threading.Thread(target=_worker, daemon=True).start()

    def _lock_loose_pets(self, team: dict) -> None:
        """Lock party pets that are on the current team but still free.

        A registration whose answer never arrived (a timeout) leaves the
        team on the server and its pets in the party; the team's rows name
        the pets by uid, so they are found and locked here.
        """
        try:
            from utils import arena_pets
            from scenes.connect_views.arena_team_creation_view import _parse_server_time
            uids = {row.get('uid') for row in team.get('pets') or [] if row.get('uid')}
            loose = [p for p in game_globals.pet_list
                     if getattr(p, 'uid', None) in uids and not game_globals.is_pet_arena_locked(p)]
            if not loose:
                return
            until = _parse_server_time(team.get('season_ends_at'))
            if until is None:
                return
            arena_pets.mark_team(loose, team)
            lock = {'until': until, 'team_id': str(team.get('id') or ''),
                    'season_id': str(team.get('season_id') or ''),
                    'season_name': team.get('season_name') or ''}
            if game_globals.lock_pets_for_arena(loose, lock):
                runtime_globals.game_console.log(
                    f"[ArenaView] locked {len(loose)} team pets left in the party")
        except Exception as exc:  # pylint: disable=broad-except
            runtime_globals.game_console.log(f"[ArenaView] lock check failed: {exc}")

    def _fetch_pending_past_team(self) -> dict | None:
        """Return the first finished-season team with unclaimed results.

        Every finished team some local pets still wait on gives them its
        record and releases them (the lock's own end time is only an upper
        bound: a season may close early).
        """
        try:
            ok, payload = omninet_service.get_user_teams(include_past=True)
        except Exception as exc:
            runtime_globals.game_console.log(
                f"[ArenaView] past-teams fetch error: {exc}")
            return None
        if not ok:
            return None
        teams = payload if isinstance(payload, list) else (
            payload.get('teams') if isinstance(payload, dict) else None
        )
        if not teams:
            return None

        finished = [t for t in teams if isinstance(t, dict)
                    and t.get('season_status') == 'completed']
        now = datetime.now().astimezone()
        self._closing_team = next(
            (t for t in teams if isinstance(t, dict) and t.get('season_status') == 'active'
             and _parse_time(t.get('season_ends_at')) is not None
             and _parse_time(t.get('season_ends_at')) <= now), None)
        self._apply_finished(finished)
        for team in finished:
            if not team.get('reward_claimed'):
                return self._with_team_details(team)
        return None

    def _apply_finished(self, finished: list) -> None:
        """Add finished teams' records to the pets still waiting on them."""
        try:
            from utils import arena_pets
            waiting = arena_pets.pending_team_ids()
            details = []
            for team in finished:
                if str(team.get('id')) in waiting:
                    detail = self._with_team_details(dict(team, pets=None))
                    if detail.get('pets'):
                        details.append(detail)
            applied = arena_pets.apply_season_results(details) if details else []
            # Pets whose team the server lists as finished but sent no rows
            # for still leave the lock (the old release behaviour).
            game_globals.release_arena_locks([t.get('id') for t in finished])
            if applied:
                battles = sum(a['battles'] for a in applied)
                runtime_globals.game_console.log(
                    f"[ArenaView] season results applied to {len(applied)} pets "
                    f"({battles} battles)")
                self._notice = {"kind": "info", "text":
                                f"Season over: {len(applied)} pets back with "
                                f"+{battles // max(1, len(applied))} battles each."}
                self._show_notice()
        except Exception as exc:
            runtime_globals.game_console.log(f"[ArenaView] season results error: {exc}")

    def _with_team_details(self, team: dict) -> dict:
        """List rows carry only a pet count: fetch the team's pets (and final
        rank) for the results screen. The row is kept if the fetch fails."""
        if team.get('pets') or not team.get('id'):
            return team
        try:
            ok, detail = omninet_service.get_team(team['id'])
        except Exception as exc:
            runtime_globals.game_console.log(f"[ArenaView] team fetch error: {exc}")
            return team
        if not ok or not isinstance(detail, dict):
            return team
        merged = dict(team)
        merged['pets'] = detail.get('pets') or []
        if merged.get('rank') is None:
            merged['rank'] = detail.get('final_rank', detail.get('rank'))
        for key in ('attacks', 'defences', 'defence_wins'):
            if detail.get(key) is not None:
                merged[key] = detail[key]
        return merged

    def _render_state(self):
        """The info line after a fetch, and when to look again."""
        pending = self._pending_team

        # A past-season team still waiting to be reclaimed takes over: the
        # player deals with it before anything of the new season.
        if pending:
            coins = int(pending.get('rewarded_coins') or 0)
            self.info_label.set_text(f"{coins} coins waiting for you." if coins
                                     else "See how your team finished.")
            return

        self._schedule_refresh()
        self.info_label.set_text(self._info_text() if self._team else (
            "Register a team to battle." if self._season else ""))

    def _info_text(self) -> str:
        """New defences, defences so far, or when the next attacks arrive."""
        team = self._team or {}
        try:
            from utils import arena_pets
            new = arena_pets.unseen_defences(team)
        except Exception:  # pylint: disable=broad-except
            new = 0
        if new:
            return f"Attacked {new}x while away! See HISTORY."
        remaining = team.get('daily_battles_remaining')
        if remaining == 0:
            nxt = _parse_time(team.get('next_attacks_at'))
            if nxt is not None:
                now = datetime.now(nxt.tzinfo)
                return f"No attacks left. New ones in {_short_delta((nxt - now).total_seconds())}."
            return "No attacks left today."
        defences = team.get('defences')
        if defences:
            return f"Defended {defences}x, won {team.get('defence_wins', 0)}."
        if defences == 0:
            return "Not attacked yet."
        return ""

    # ------------------------------------------------------------------
    # Looking again by itself
    # ------------------------------------------------------------------

    def _schedule_refresh(self):
        """Look again by itself when something is due: a closing season's
        results (every 10 s) or the next attack day."""
        due = None
        if self._closing_team:
            due = time.time() + 10
        elif self._team and self._team.get('daily_battles_remaining') == 0:
            nxt = _parse_time(self._team.get('next_attacks_at'))
            if nxt is not None:
                # Never at once: a clock ahead of the server's would ask
                # without a pause until the server's day turned.
                due = max(nxt.timestamp() + 2, time.time() + 10)
        self._refresh_at = due

    def update(self):
        due = self._refresh_at
        if due is not None and not self._loading and time.time() >= due:
            self._refresh_at = None
            self._refresh_async()

    def _drop_sprites(self):
        """Forget the throwaway sprite pets' art (GamePet keeps it in the
        global sprite cache, keyed by the pet)."""
        for pet in getattr(self, '_sprites', None) or []:
            if pet is not None:
                runtime_globals.pet_sprites.pop(pet, None)
        self._sprites = None

def battle_notice(battle: dict, team_id) -> dict:
    """The hub's line about a battle this team just fought."""
    is_attacker = str(battle.get('team1_id')) == str(team_id)
    result = battle.get('result')
    log = battle.get('battle_log') or {}
    other = (log.get('defender') if is_attacker else log.get('attacker')) or {}
    nickname = other.get('nickname') or "a rival"
    change = battle.get('team1_score_change' if is_attacker else 'team2_score_change') or 0
    sign = "+" if change >= 0 else ""
    if result == 'draw':
        kind, word = "draw", "DRAW"
    elif (result == 'team1_win') == is_attacker:
        kind, word = "win", "WIN"
    else:
        kind, word = "loss", "LOSS"
    return {"kind": kind, "text": f"{word} vs {nickname}  {sign}{change}"}
