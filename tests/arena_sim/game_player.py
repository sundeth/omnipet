# -*- coding: utf-8 -*-
"""One simulated player running the real game, headless, through the UI.

Started by ``run_seasons.py`` as its own process (one game instance each).
It boots Omnipet with ``tests/support/harness.Env`` (SDL dummy drivers, a
fake clock, sockets limited to this machine), logs in to the simulation
server with a device key and then obeys one JSON command per stdin line,
answering one JSON line on stdout. Every action goes through the Battle
scene's ARENA with taps, as a player would (battle_views.battle_tabs_view
and arena_screens; the Connect scene's arena hub until 2026-11-21): the
tab, TEAM, BATTLE with the replay played to its end in the battle scene,
HISTORY and its replays, RANKS, RULES and the season's RESULTS.

Commands: boot, prepare, create_team, attack, history, ranks, rules,
results, evolve, state, quit. See ``Player.cmd_<name>``.
"""
import contextlib
import io
import json
import os
import random
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import simlib  # noqa: E402  (sets sys.path for src/ and tests/support)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "game", "battle"))  # battle_flow

REAL_STDOUT = sys.stdout


def reply(obj):
    REAL_STDOUT.write(json.dumps(obj, default=str) + "\n")
    REAL_STDOUT.flush()


class Player:
    def __init__(self):
        self.env = None
        self.svc = None
        self.game = None
        self.rng = random.Random()
        self.shots = None
        self.name = "?"

    # ------------------------------------------------------------ helpers
    def ui(self):
        import online_ui
        return online_ui

    def shot(self, label):
        if not self.shots:
            return None
        import pygame
        os.makedirs(self.shots, exist_ok=True)
        path = os.path.join(self.shots, f"{time.strftime('%H%M%S')}_{self.name}_{label}.png")
        try:
            pygame.image.save(self.env.rg.render_surface, path)
        except Exception:  # pylint: disable=broad-except
            return None
        return path

    def until(self, cond, timeout=60):
        """Step frames until *cond* (the screens take the workers' answers
        on the main thread)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if cond():
                return True
            self.env.frames(self.game, 1)
            time.sleep(0.002)
        return bool(cond())

    def view(self):
        return self.game.scene.current_view

    def card(self, view, key):
        return next((c for c in view.grid.cards if c.key == key), None)

    def tap(self, view, key, frames=30):
        """A tap on tile *key* of *view* (its press, then what it does)."""
        rect = view.card_rect(key)
        if rect is None:
            view.focus(key)
            self.env.frames(self.game, 2)
            rect = view.card_rect(key)
        if rect is None:
            raise RuntimeError(f"{key} is not on screen")
        self.env.tap(self.game, rect.center)
        self.env.frames(self.game, frames)

    def data(self):
        return getattr(self.view(), "_arena_data", None)

    def hub(self, fresh=True):
        """The Battle scene on its ARENA tab, the season loaded (a fresh
        read from the server when *fresh*)."""
        from scenes.battle_views.arena_data import ArenaData
        from scenes.battle_views.battle_tabs_view import BattleTabsView
        if fresh:
            ArenaData.forget()
        BattleTabsView._tab = "arena"
        self.game = self.env.game("battle")
        self.env.frames(self.game, 3)
        return self.tab()

    def tab(self):
        """The ARENA tab shown now, once its data is in."""
        tabs = self.view()
        tabs.turn_to("arena")
        if not self.until(lambda: self.game.scene.current_view_name == "main_menu"
                          and self.data() is not None and self.data().rendered and not self.data()._loading
                          and self.view()._arena_version == self.data().version):
            raise RuntimeError("the arena never loaded")
        self.env.frames(self.game, 3)
        return self.view()

    def texts(self):
        """What the screen says: the ARENA header's lines on the tab, then
        the tiles' descriptions."""
        view = self.view()
        out = []
        if getattr(view, "_arena_data", None) is not None and getattr(view, "tab", None) == "arena":
            lines, _live = view._arena_lines(view._arena_data, view._arena_state)
            out += [text for text, _color in lines if text]
        grid = getattr(view, "grid", None)
        out += [str(c.description) for c in (grid.cards if grid else []) if c.description]
        return out

    def wait_view(self, name, timeout=60):
        if not self.until(lambda: self.game.scene.current_view_name == name, timeout):
            raise RuntimeError(f"view {name!r} never opened (at {self.game.scene.current_view_name!r})")
        self.env.frames(self.game, 2)
        return self.view()

    def freezer(self):
        return self.ui().freezer_pets(self.env)

    # ------------------------------------------------------------ commands
    def cmd_boot(self, device_key, nickname, seed=0, shots=None):
        from harness import Env, quiet
        from fake_omninet import isolate_client
        self.name = nickname
        self.shots = shots
        self.rng = random.Random(seed)
        self.env = Env("240x240", network=simlib.network_mode())
        self.env.reset(input_mode=self.env.rg.TOUCH_MODE)
        self._iso = isolate_client(self.env, simlib.URL, timeout=60)
        self.svc = self._iso.__enter__()
        self.svc._device_key = device_key
        with quiet():
            ok, msg, info = self.svc.validate_device()
        if not ok:
            raise RuntimeError(f"login failed: {msg}")
        self.ui().progress_mode(self.env, self.svc.get_player_id())
        gg = self.env.gg
        gg.pet_list = []
        gg.coins = int((info or {}).get("coins") or 0)
        with quiet():
            gg.save()
        return {"player_id": self.svc.get_player_id(), "coins": gg.coins}

    def cmd_prepare(self, season, server_modules, size, veteran=True, exclude=()):
        """Make the party the pets this season needs: *size*+1 eligible
        pets (raised as needed) and, when one exists, a veteran that fought
        in its current form, to see the picker refuse it."""
        from harness import quiet
        import players
        from players import Catalog, make_pet
        players.DRIFTED.update(tuple(x) for x in exclude or ())
        from scenes.connect_views.arena_team_creation_view import _pet_passes
        from utils import arena_pets
        gg = self.env.gg
        restrictions = season.get("restrictions") or {}
        catalog = Catalog(server_modules)
        everyone = list(gg.pet_list) + [p for p in self.freezer()
                                        if not gg.is_pet_arena_locked(p)]
        # A species the server holds other data for stays out of the party.
        everyone = [p for p in everyone
                    if (getattr(p, "module", None), p.name, getattr(p, "version", None))
                    not in players.DRIFTED]
        eligible = [p for p in everyone
                    if _pet_passes(p, restrictions, set(server_modules), season.get("id"))[0]]
        veterans = [p for p in everyone if arena_pets.fought_form(p, season.get("id"))]
        cap = gg.configuration.max_pets
        want = min(cap - (1 if veteran and veterans else 0), size + 1)
        options = catalog.matching(restrictions)
        while len(eligible) < want and options:
            module, monster = self.rng.choice(options)
            eligible.append(make_pet(module, monster, self.rng))
        party = eligible[:want] + (veterans[:1] if veteran else [])
        party = party[:cap]
        # Everyone else waits in the freezer.
        with quiet():
            stay = [p for p in gg.pet_list if not any(p is q for q in party)]
            frozen = self.freezer()
            new_in_party = [p for p in party if not any(p is q for q in gg.pet_list)]
            # Pets coming out of the freezer leave it.
            if any(any(p is q for q in frozen) or any(p.uid == getattr(q, "uid", None) for q in frozen)
                   for p in new_in_party):
                self._remove_from_freezer([p for p in new_in_party])
            if stay:
                gg.freezer_deposit_pets(stay)
            gg.pet_list = party
            from utils.pet_utils import refresh_pet_sizes
            refresh_pet_sizes()
            gg.save()
        return {"party": [f"{p.name}/{p.module} s{p.stage}" for p in party],
                "party_species": [[p.module, p.name, p.version] for p in party],
                "veteran": veterans[0].name if veterans and veteran else None}

    def _remove_from_freezer(self, pets):
        import pickle
        path = os.path.join(self.env.gg.get_save_dir(), "freezer.pkl")
        if not os.path.exists(path):
            return
        with open(path, "rb") as f:
            pages = pickle.load(f) or []
        uids = {getattr(p, "uid", None) for p in pets} - {None}
        for page in pages:
            page.pets = [p for p in (getattr(page, "pets", None) or [])
                         if getattr(p, "uid", None) not in uids]
        with open(path, "wb") as f:
            pickle.dump(pages, f)

    def cmd_create_team(self, size, probe_veteran=True):
        import battle_flow as bf
        env = self.env
        tabs = self.hub()
        out = {"hub_labels": self.texts(), "claimed_first": []}
        # Results of a finished season come first, as for any player.
        for _ in range(3):
            if tabs._arena_state != "pending":
                break
            claimed = self.cmd_results()
            out["claimed_first"].append({k: claimed.get(k) for k in ("ok", "coins_before", "coins_after")})
            tabs = self.hub()
        battle = self.card(tabs, "arena:battle")
        if battle is None or battle.name != "CREATE TEAM":
            return dict(out, ok=False, error=f"no CREATE TEAM ({battle.name if battle else None})")
        self.tap(tabs, "arena:team")
        team = self.wait_view("arena_team")
        self.until(lambda: team.server_modules is not None
                   or team.modules_note not in (None, "Checking the arena's modules..."))
        self.env.frames(self.game, 2)
        filt = self.card(team, "filter")
        out["rules_line"] = filt.description if filt else ""
        out["slots"] = team.high
        party = list(team.strip.selector.pets)
        reasons = {i: team._reason(pet) for i, pet in enumerate(party)}
        enabled = [i for i, why in reasons.items() if why is None]
        out["enabled"] = len(enabled)
        out["reasons"] = sorted({why.split(": ", 1)[-1] for why in reasons.values() if why})
        if probe_veteran and len(enabled) < len(party):
            idx = next(i for i, why in reasons.items() if why)
            env.tap(self.game, bf.pet_cell_center(team.strip.selector, idx))
            env.frames(self.game, 1)
            out["refused_tap"] = team.strip.message
        if len(enabled) < size:
            self.shot("team_short")
            return dict(out, ok=False, error=f"{len(enabled)} eligible for {size}")
        bf.pick_pets(env, self.game, team.strip, enabled[:size])
        out["selected"] = list(team.strip.selector.selected_pets)
        go = self.card(team, "go")
        if go.refusal:
            self.shot("register_off")
            return dict(out, ok=False, error=f"REGISTER stayed off: {go.refusal}")
        chosen = list(team.strip.chosen)
        self.tap(team, "go")
        out["confirm_warning"] = self.card(team, "go").description
        self.shot("team_confirm")
        self.tap(team, "go")
        if not self.until(lambda: self.game.scene.current_view_name == "main_menu"
                          or (not team.submitting and team.outcome is None)):
            return dict(out, ok=False, error="registration never answered")
        if self.game.scene.current_view_name != "main_menu":
            env.frames(self.game, 2)
            self.shot("team_refused")
            return dict(out, ok=False, error=self.card(team, "go").description)
        tabs = self.tab()
        self.until(lambda: self.view()._arena_state == "team")
        tabs = self.view()
        self.shot("hub_after_team")
        data = self.data()
        frozen = self.freezer()
        locked = [p for p in frozen if any(p is c or getattr(p, "uid", 1) == getattr(c, "uid", 2)
                                           for c in chosen)]
        out.update(ok=True, notice=data.message(), find=self.card(tabs, "arena:battle").name,
                   pets=[p.name for p in chosen],
                   locked=[bool(env.gg.is_pet_arena_locked(p)) for p in locked],
                   in_party_after=[p.name for p in env.gg.pet_list],
                   rank=data.rank(), team_display=bool(data.team))
        return out

    def _play_replay(self, max_frames=40000):
        """Run the battle scene to its result and back; returns the check."""
        ui = self.ui()
        env, game = self.env, self.game
        env.frames(game, 2)
        if ui.scene_name(game) != "SceneBattlePvP":
            return {"played": False, "scene": ui.scene_name(game)}
        enc = game.scene.battle_encounter
        frames = 0
        while frames < max_frames and enc.phase != "result":
            env.frames(game, 20)
            frames += 20
        log = enc.global_battle_log
        check = {"played": enc.phase == "result", "frames": frames,
                 "victory": enc.victory_status}
        if log is not None:
            mine = [max(0, h) for h in enc.battle_player.team1_hp]
            theirs = [max(0, h) for h in enc.battle_player.team2_hp]
            want1 = [s.hp for s in log.device1_final]
            want2 = [s.hp for s in log.device2_final]
            # A side with fewer Digimon has empty lanes, at zero.
            check.update(
                sizes=[len(want1), len(want2)],
                hp_ok=(mine[:len(want1)] == want1 and theirs[:len(want2)] == want2
                       and not any(mine[len(want1):]) and not any(theirs[len(want2):])),
                hp_scene=[mine, theirs],
                hp_log=[[s.hp for s in log.device1_final], [s.hp for s in log.device2_final]],
                verdict_ok=enc.victory_status == {"device1": "Victory", "device2": "Defeat"}.get(
                    log.winner, "Draw"))
        self.shot("replay_result")
        # Let the result screen hand back to the Battle scene by itself.
        returned = False
        for i in range(600):
            env.frames(game, 5)
            if ui.scene_name(game) == "SceneBattle":
                returned = True
                break
            if i % 40 == 39:
                env.press(game, "A")
        if not returned:
            enc.finish_replay()
            env.frames(game, 2)
        check["returned_by_itself"] = returned
        return check

    def cmd_attack(self, times=1):
        ui = self.ui()
        env = self.env
        results = []
        for _ in range(times):
            tabs = self.hub()
            battle = self.card(tabs, "arena:battle")
            if battle.disabled or tabs._arena_state != "team":
                results.append({"ok": False, "button": battle.name, "info": battle.disabled or battle.description})
                break
            self.tap(tabs, "arena:battle")
            match = self.wait_view("arena_match")
            if not self.until(lambda: env.rg.game_state == "battle_pvp" or match.phase == "failed"):
                results.append({"ok": False, "error": "find battle never answered"})
                break
            if env.rg.game_state != "battle_pvp":
                env.frames(self.game, 2)
                results.append({"ok": False, "status": match.message})
                break
            check = self._play_replay()
            if ui.scene_name(self.game) == "SceneBattle" and self.game.scene.current_view_name == "main_menu":
                back = self.tab()
                data = self.data()
                team = data.team or {}
                check["notice"] = data.message()
                check["after_button"] = self.card(back, "arena:battle").name
                check["score"] = str(team.get("score", ""))
                check["record"] = f"{team.get('wins', 0)}-{team.get('losses', 0)}-{team.get('draws', 0)}"
                check["info"] = data.info_label.text
                self.shot("hub_after_battle")
            results.append(dict(check, ok=True, button=battle.name))
        return {"attacks": results}

    def cmd_history(self, watch_role="defense"):
        env = self.env
        tabs = self.hub()
        history_card = self.card(tabs, "arena:history")
        if history_card.disabled:
            return {"ok": False, "error": f"HISTORY off: {history_card.disabled}"}
        self.tap(tabs, "arena:history")
        v = self.wait_view("arena_history")
        self.until(lambda: v.rows is not None)
        env.frames(self.game, 3)
        rows = list(v.rows)
        lines = [str(c.description) for c in v.grid.cards if c.key.startswith("row:")]
        out = {"ok": True, "rows": len(rows),
               "attacks": sum(1 for r in rows if r.get("role") == "attack"),
               "defences": sum(1 for r in rows if r.get("role") != "attack"),
               "first_lines": lines[:3],
               "detail": v.error or ""}
        self.shot("history")
        target = next((i for i, r in enumerate(rows) if (r.get("role") == "attack") ==
                       (watch_role == "attack")), None)
        if target is None:
            return dict(out, watched=None)
        v.focus(f"row:{target}")
        env.frames(self.game, 2)
        self.tap(v, f"row:{target}", frames=1)
        if not self.until(lambda: env.rg.game_state == "battle_pvp"
                          or (v.watching is None and self.card(v, f"row:{target}").description
                              not in (lines[target], "Loading the battle..."))):
            return dict(out, watched={"error": "never loaded"})
        if env.rg.game_state != "battle_pvp":
            return dict(out, watched={"error": self.card(v, f"row:{target}").description})
        check = self._play_replay()
        check["back_to"] = self.game.scene.current_view_name
        return dict(out, watched=dict(check, role=rows[target].get("role")))

    def cmd_ranks(self):
        env = self.env
        tabs = self.hub()
        ranks_card = self.card(tabs, "arena:ranks")
        if ranks_card.disabled:
            return {"ok": False, "error": f"RANKS off: {ranks_card.disabled}"}
        self.tap(tabs, "arena:ranks")
        v = self.wait_view("arena_ranks")
        self.until(lambda: v.rows is not None and (bool(v.rows) or v.grid.cards))
        env.frames(self.game, 3)
        self.shot("ranks")
        rows = list(v.rows or [])
        mine = next((r for r in rows if r.get("is_you")), None)
        return {"ok": True, "rows": len(rows), "mine": mine,
                "lines": [str(c.description) for c in v.grid.cards]}

    def cmd_rules(self):
        tabs = self.hub()
        self.tap(tabs, "arena:rules")
        self.wait_view("arena_rules")
        self.shot("rules")
        return {"ok": True, "labels": self.texts()}

    def cmd_results(self):
        """The finished season: RESULTS, CLAIM, pets released."""
        env = self.env
        gg = env.gg
        before = {p.uid: (int(getattr(p, "pvp_battles", 0) or 0), int(getattr(p, "pvp_wins", 0) or 0))
                  for p in self.freezer() + list(gg.pet_list) if getattr(p, "uid", None)}
        coins_before = gg.coins
        tabs = self.hub()
        data = self.data()
        out = {"hub_button": self.card(tabs, "arena:battle").name, "hub_status": data.message(),
               "hub_info": data.info_label.text}
        self.shot("hub_season_over")
        after_pets = {p.uid: p for p in self.freezer() + list(gg.pet_list) if getattr(p, "uid", None)}
        out["records_added"] = {
            p.name: [int(getattr(p, "pvp_battles", 0) or 0) - before.get(uid, (0, 0))[0],
                     int(getattr(p, "pvp_wins", 0) or 0) - before.get(uid, (0, 0))[1]]
            for uid, p in after_pets.items()
            if (int(getattr(p, "pvp_battles", 0) or 0), int(getattr(p, "pvp_wins", 0) or 0))
            != before.get(uid, (0, 0))}
        out["still_locked"] = [p.name for p in self.freezer() if gg.is_pet_arena_locked(p)]
        out["still_pending"] = [p.name for p in after_pets.values()
                                if getattr(p, "arena_pending", None)]
        if tabs._arena_state != "pending":
            return dict(out, ok=False, error="no RESULTS")
        self.tap(tabs, "arena:battle")
        results = self.wait_view("arena_results")
        out["results_screen"] = [results.screen_text()] + self.texts()
        self.shot("results")
        self.tap(results, "claim", frames=1)
        if not self.until(lambda: self.game.scene.current_view_name == "main_menu"):
            return dict(out, ok=False, error="results never closed")
        tabs = self.tab()
        data = self.data()
        self.shot("hub_after_results")
        out.update(ok=True, coins_before=coins_before, coins_after=gg.coins,
                   hub_after=self.card(tabs, "arena:battle").name, notice_after=data.message(),
                   create_visible=self.card(tabs, "arena:battle").name == "CREATE TEAM")
        return out

    def cmd_evolve(self, chance=0.7):
        """Evolve released veterans (party and freezer)."""
        from harness import quiet
        from utils.module_utils import get_module
        import pickle
        gg = self.env.gg
        evolved = []
        path = os.path.join(gg.get_save_dir(), "freezer.pkl")
        pages = []
        if os.path.exists(path):
            with open(path, "rb") as f:
                pages = pickle.load(f) or []
        pets = list(gg.pet_list) + [p for page in pages for p in (getattr(page, "pets", None) or [])]
        with quiet():
            for pet in pets:
                if getattr(pet, "arena_pending", None) or gg.is_pet_arena_locked(pet):
                    continue
                if not getattr(pet, "arena_history", None) or self.rng.random() > chance:
                    continue
                module = get_module(pet.module)
                data = module.get_monster(pet.name, pet.version) if module else None
                targets = [e.get("to") for e in (data or {}).get("evolve", [])
                           if e.get("to") and module.get_monster(e.get("to"), pet.version)]
                if targets:
                    before = pet.name
                    if pet.evolve_to(self.rng.choice(targets), pet.version, reward=False) is not False:
                        evolved.append(f"{before}->{pet.name}")
            if pages:
                with open(path, "wb") as f:
                    pickle.dump(pages, f)
            gg.save()
        return {"evolved": evolved}

    def cmd_state(self):
        gg = self.env.gg
        def row(p):
            return {"name": p.name, "module": p.module, "stage": p.stage,
                    "uid": getattr(p, "uid", None),
                    "locked": bool(gg.is_pet_arena_locked(p)),
                    "pending": bool(getattr(p, "arena_pending", None)),
                    "pvp": [getattr(p, "pvp_battles", 0), getattr(p, "pvp_wins", 0)],
                    "seasons": len(getattr(p, "arena_history", None) or [])}
        return {"coins": gg.coins, "party": [row(p) for p in gg.pet_list],
                "freezer": [row(p) for p in self.freezer()]}


def main():
    player = Player()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply({"ok": False, "error": "bad json"})
            continue
        cmd = msg.pop("cmd", "")
        if cmd == "quit":
            reply({"ok": True, "bye": True})
            break
        handler = getattr(player, f"cmd_{cmd}", None)
        if handler is None:
            reply({"ok": False, "error": f"unknown command {cmd}"})
            continue
        started = time.monotonic()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                result = handler(**msg)
            errors = player.env.error_logs() if player.env else []
            if player.env:
                del player.env.logs[:]
            reply({"ok": True, "result": result, "seconds": round(time.monotonic() - started, 1),
                   "error_logs": [e[:300] for e in errors if "Traceback" in e or "Error" in e][:10]})
        except Exception as exc:  # pylint: disable=broad-except
            reply({"ok": False, "error": repr(exc), "trace": traceback.format_exc()[-2000:],
                   "seconds": round(time.monotonic() - started, 1)})


if __name__ == "__main__":
    main()
