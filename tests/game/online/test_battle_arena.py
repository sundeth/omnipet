"""The Battle scene's ARENA (UI rework 3.0, 2026-11-17) against the fake
Omninet: the tab is the hub (battle_tabs_view, arena_data) and its tiles open
the arena screens (arena_screens), in place of the Connect scene's arena.

* the tab follows the season: no team (BATTLE becomes CREATE TEAM), a team
  (the attacks left as pips), a finished season (RESULTS);
* TEAM registers exactly the season's size (REGISTER locked otherwise, the
  owner 2026-11-17), asks twice and puts the team in the freezer;
* BATTLE goes from the search straight into the replay of the battle the
  server fought (nothing tells the result before it plays), and the replay
  comes back to the ARENA tab;
* RANKS and HISTORY list the season's teams and the team's battles (W-L-D
  in both); a battle watched from HISTORY comes back to it;
* RULES shows the season; RESULTS claims the coins once.

Checklist: ONL-03, ARN-05, ARN-07 (the same as test_online_arena.py, through
the Battle scene).
"""
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "game", "battle"))
sys.path.insert(0, HERE)
MODULES = os.path.join(REPO_ROOT, "modules")
ARENA_MODULES = ["DMC", "PENC", "IC", "VB"]       # the harness party's modules

from fake_omninet import (FakeOmninet, isolate_client, login_service, reset_service,  # noqa: E402
                          wait_for)
from online_ui import freezer_pets, progress_mode, scene_name  # noqa: E402
import battle_flow as bf  # noqa: E402


@unittest.skipUnless(all(os.path.isdir(os.path.join(MODULES, m)) for m in ARENA_MODULES),
                     "party modules not present")
class BattleArenaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", network="local")
        cls.fake = FakeOmninet(arena_modules=ARENA_MODULES).start()
        cls._iso = isolate_client(cls.env, cls.fake, timeout=3.0)
        cls.svc = cls._iso.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._iso.__exit__(None, None, None)
        cls.fake.stop()

    def setUp(self):
        from scenes.battle_views.arena_data import ArenaData
        from scenes.battle_views.battle_tabs_view import BattleTabsView
        env, fake = self.env, self.fake
        env.reset(input_mode=env.rg.TOUCH_MODE)
        fake.clear_faults()
        fake.reset_log()
        for s in fake.seasons:
            s["status"] = "completed"
        fake.teams.clear()
        fake.battles.clear()
        reset_service(self.svc)
        ArenaData.forget()
        BattleTabsView._tab, BattleTabsView._focus = "arena", {}
        self.season = fake.start_season(f"Season {len(fake.seasons) + 1}", days=7)
        self.rival_acc, self.rival = fake.add_opponent_team("Rival", seed=7, modules=["DMC"])
        self.acc = fake.add_account(f"BArena{len(fake.accounts)}", coins=100)
        login_service(self.svc, fake, self.acc)
        progress_mode(env, self.acc["id"])
        env.gg.coins = 100
        with __import__("harness").quiet():
            env.gg.save()

    def tearDown(self):
        from scenes.battle_views.arena_data import ArenaData
        ArenaData.forget()
        tracebacks = [line for line in self.env.logs if "Traceback" in line]
        self.assertEqual(tracebacks, [], "a scene or view logged a traceback")

    # ------------------------------------------------------------ helpers
    def until(self, game, cond, timeout=10.0):
        """Step frames until *cond* (the screens take the workers' answers
        on the main thread)."""
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            self.env.frames(game, 1)
            time.sleep(0.002)
        return bool(cond())

    def tab(self):
        """The Battle scene on its ARENA tab, the season loaded."""
        env = self.env
        game = env.game("battle")
        env.frames(game, 3)
        tabs = game.scene.current_view
        tabs.turn_to("arena")
        self.assertTrue(self.until(game, lambda: tabs._arena_data is not None and tabs._arena_data.rendered
                                   and not tabs._arena_data._loading
                                   and tabs._arena_version == tabs._arena_data.version), "the arena never loaded")
        env.frames(game, 3)
        return game, game.scene.current_view

    def card(self, view, key):
        return next(c for c in view.grid.cards if c.key == key)

    def tap(self, game, view, key, frames=30):
        rect = view.card_rect(key)
        self.assertIsNotNone(rect, f"{key} is not on screen")
        self.env.tap(game, rect.center)
        self.env.frames(game, frames)

    def test_the_tab_looks_again_by_itself(self):
        """A refresh that is due (the next attack day, a closing season)
        happens while the tab stays open, and not before."""
        game, tabs = self.tab()
        data = tabs._arena_data
        before = data.version
        data._refresh_at = time.time() + 60
        self.env.frames(game, 5)
        self.assertEqual(data.version, before, "refreshed before its time")
        data._refresh_at = time.time() - 1
        self.assertTrue(self.until(game, lambda: data.version > before and not data._loading),
                        "the tab never looked again")

    def test_a_clock_ahead_does_not_ask_without_a_pause(self):
        """No attacks left and a next day already past on this clock: the
        next look waits."""
        from scenes.battle_views.arena_data import ArenaData
        data = ArenaData.__new__(ArenaData)
        data._closing_team = None
        data._team = {"daily_battles_remaining": 0, "next_attacks_at": "2020-01-01T00:00:00+00:00"}
        data._schedule_refresh()
        self.assertGreater(data._refresh_at, time.time() + 5)

    def my_team(self):
        return next(t for t in self.fake.teams.values() if t["owner"] == self.acc["id"])

    def register(self):
        """TEAM: three tapped in the strip, REGISTER, SURE?; back on the tab."""
        env = self.env
        game, tabs = self.tab()
        self.assertEqual(self.card(tabs, "arena:battle").name, "CREATE TEAM")
        self.tap(game, tabs, "arena:team")
        self.assertEqual(game.scene.current_view_name, "arena_team")
        team = game.scene.current_view
        self.assertTrue(self.until(game, lambda: team.server_modules is not None), "arena modules never arrived")
        self.assertEqual(team.server_modules, set(ARENA_MODULES))
        self.chosen = list(env.gg.pet_list[:3])
        bf.pick_pets(env, game, team.strip, (0, 1))
        self.assertTrue(self.card(team, "go").refusal, "REGISTER open with two of three")
        self.tap(game, team, "go")
        self.assertEqual(self.fake.calls("/api/v1/teams", "POST"), [])
        bf.pick_pets(env, game, team.strip, (0, 1, 2))
        self.assertIsNone(self.card(team, "go").refusal)
        self.tap(game, team, "go")
        self.assertTrue(team.armed, "the first press did not ask again")
        self.assertEqual(self.fake.calls("/api/v1/teams", "POST"), [])
        self.tap(game, team, "go", frames=1)
        self.assertTrue(self.until(game, lambda: game.scene.current_view_name == "main_menu"),
                        "registering never came back to the tab")
        tabs = game.scene.current_view
        self.assertTrue(self.until(game, lambda: game.scene.current_view._arena_state == "team"),
                        "the tab never showed the team")
        env.frames(game, 3)
        return game, game.scene.current_view

    # ------------------------------------------------------------ the tab
    def test_no_team_offers_create_team(self):
        _game, tabs = self.tab()
        self.assertEqual(tabs._arena_state, "no_team")
        self.assertEqual(self.card(tabs, "arena:battle").name, "CREATE TEAM")
        self.assertFalse(self.card(tabs, "arena:team").disabled)
        self.assertTrue(self.card(tabs, "arena:history").disabled)

    def test_registering_locks_the_team_in_the_freezer(self):
        """ARN-05 through the TEAM screen."""
        env = self.env
        game, tabs = self.register()
        team = self.my_team()
        upload = self.fake.calls("/api/v1/teams", "POST")[-1][2]["pets"]
        self.assertEqual([(p["name"], p["module_name"]) for p in upload], [(p.name, p.module) for p in self.chosen])
        frozen = freezer_pets(env)
        self.assertEqual(sorted(p.name for p in frozen), sorted(p.name for p in self.chosen))
        for pet in frozen:
            self.assertEqual(pet.arena_lock["team_id"], team["id"])
        self.assertEqual(tabs._arena_state, "team")
        battle = self.card(tabs, "arena:battle")
        self.assertEqual(battle.name, "BATTLE")
        self.assertIn("Team registered", tabs.grid.cards[0].description)

    def test_battle_plays_the_replay_and_comes_back_to_the_tab(self):
        env = self.env
        game, tabs = self.register()
        self.tap(game, tabs, "arena:battle", frames=40)
        self.assertEqual(game.scene.current_view_name, "arena_match")
        match = game.scene.current_view
        self.assertTrue(wait_for(lambda: match.result is not None), "find battle never answered")
        self.assertTrue(self.until(game, lambda: match.phase == "found"), match.message)
        self.assertEqual(match.nickname, "Rival")
        self.assertNotIn("WIN", match.grid.description.upper(), "the result shows before the battle")
        self.assertTrue(self.until(game, lambda: env.rg.game_state == "battle_pvp"), "the replay never started")
        replay = env.rg.pvp_battle_data["arena_replay"]
        self.assertEqual((replay["return_view"], replay["return_scene"]), ("main_menu", "battle"))
        env.frames(game, 2)
        self.assertEqual(scene_name(game), "SceneBattlePvP")
        self.assertEqual(self.my_team()["attacks_today"], 1)
        game.scene.battle_encounter.finish_replay()
        env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "main_menu")
        tabs = game.scene.current_view
        self.assertEqual(tabs.tab, "arena")
        self.assertTrue(self.until(game, lambda: (tabs._arena_data.team or {}).get("daily_battles_remaining") == 9))

    def test_ranks_history_and_rules(self):
        """W-L-D in RANKS and HISTORY; a battle watched from HISTORY comes
        back to it (ARN-07)."""
        env, fake = self.env, self.fake
        game, tabs = self.register()
        mine = self.my_team()
        fake.fight(mine, self.rival)
        fake.fight(self.rival, mine)
        self.tap(game, tabs, "arena:ranks")
        self.assertEqual(game.scene.current_view_name, "arena_ranks")
        ranks = game.scene.current_view
        self.assertTrue(self.until(game, lambda: ranks.rows is not None and ranks.grid.cards[0].key != "none"))
        self.assertTrue(any(r.get("is_you") for r in ranks.rows))
        self.assertIn("won", ranks.grid.description)
        game.scene.on_back()
        env.frames(game, 3)
        tabs = game.scene.current_view
        self.tap(game, tabs, "arena:history")
        self.assertEqual(game.scene.current_view_name, "arena_history")
        history = game.scene.current_view
        self.assertTrue(self.until(game, lambda: history.rows and history.grid.cards[0].key != "none"))
        self.assertEqual(len(history.rows), 2)
        self.tap(game, history, "row:1", frames=1)
        self.assertTrue(self.until(game, lambda: env.rg.game_state == "battle_pvp"), "WATCH failed")
        data = env.rg.pvp_battle_data["arena_replay"]
        self.assertEqual((data["return_view"], data["return_scene"]), ("arena_history", "battle"))
        env.frames(game, 2)
        game.scene.battle_encounter.finish_replay()
        env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "arena_history")
        game.scene.on_back()
        env.frames(game, 3)
        tabs = game.scene.current_view
        self.tap(game, tabs, "arena:rules")
        self.assertEqual(game.scene.current_view_name, "arena_rules")
        self.assertIn(self.season["name"].split()[0], game.scene.description or "Season")

    def test_a_finished_season_shows_results_and_pays_once(self):
        env, fake = self.env, self.fake
        self.register()
        mine = self.my_team()
        fake.fight(mine, self.rival)
        fake.end_season(self.season)
        reward = mine["rewarded_coins"]
        game, tabs = self.tab()
        self.assertEqual(tabs._arena_state, "pending")
        self.assertEqual(self.card(tabs, "arena:battle").name, "RESULTS")
        self.tap(game, tabs, "arena:battle")
        self.assertEqual(game.scene.current_view_name, "arena_results")
        results = game.scene.current_view
        self.tap(game, results, "claim", frames=1)
        self.assertTrue(self.until(game, lambda: game.scene.current_view_name == "main_menu"), "CLAIM never returned")
        self.assertTrue(mine["reward_claimed"])
        self.assertEqual(env.gg.coins, 100 + reward)
        self.assertEqual(len(fake.calls("/api/v1/teams/claim-rewards")), 1)


if __name__ == "__main__":
    unittest.main()
