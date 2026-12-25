"""The arena against the fake Omninet, through the Battle scene's ARENA:
what tests/game/online/test_battle_arena.py does not already play.

Protects ARN-05 (a team's upload names the species and carries only care
status; registering moves the pets into the freezer locked until the season
ends; a pet the season's modules cannot field is refused in the picker; a
season the server reports completed releases them, and no lock outlives its
date even when Omninet never answers), ARN-06 client side (no attacks left
today: BATTLE is off and asks the server nothing) and ARN-07 (the results
screen shows the finished team's Digimon; its battles stay in HISTORY).
The fake fights battles with the game's own arena engine
(src/battle/arena/engine.py), as the server does.

Ported 2026-11-21 from the Connect scene's arena hub (removed). Its tests
that test_battle_arena.py already plays through the ARENA were dropped
there: the hub offering CREATE TEAM (test_no_team_offers_create_team), FIND
BATTLE's replay coming back (test_battle_plays_the_replay_and_comes_back_to_
the_tab), HISTORY's WATCH coming back to it (test_ranks_history_and_rules)
and the results paying once (test_a_finished_season_shows_results_and_pays_
once).

Checklist: ONL-03 (Arena works against a server), ARN-05, ARN-06, ARN-07.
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

from fake_omninet import (FakeOmninet, isolate_client, login_service, reset_service)  # noqa: E402
from online_ui import freezer_pets, progress_mode  # noqa: E402
import battle_flow as bf  # noqa: E402


class ArenaCase(unittest.TestCase):
    """The Battle scene's ARENA against the fake server: a season running,
    a rival team, an account signed in in Progress Mode."""

    ARENA_MODULES = ARENA_MODULES
    TIMEOUT = 3.0

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", network="local")
        cls.fake = FakeOmninet(arena_modules=cls.ARENA_MODULES).start()
        cls._iso = isolate_client(cls.env, cls.fake, timeout=cls.TIMEOUT)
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
        self.acc = fake.add_account(f"Arena{len(fake.accounts)}", coins=100)
        login_service(self.svc, fake, self.acc)
        progress_mode(env, self.acc["id"])
        env.gg.coins = 100
        with __import__("harness").quiet():
            env.gg.save()
        self.log_mark = len(env.logs)

    def tearDown(self):
        from scenes.battle_views.arena_data import ArenaData
        ArenaData.forget()
        tracebacks = [line for line in self.env.logs[self.log_mark:] if "Traceback" in line]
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

    def tab(self, settled=True):
        """The Battle scene on its ARENA tab, the season loaded (or failed)."""
        env = self.env
        game = env.game("battle")
        env.frames(game, 3)
        tabs = game.scene.current_view
        tabs.turn_to("arena")
        if settled:
            self.assertTrue(self.until(game, lambda: tabs._arena_data is not None and tabs._arena_data.rendered
                                       and not tabs._arena_data._loading
                                       and tabs._arena_version == tabs._arena_data.version),
                            "the arena never loaded")
        env.frames(game, 3)
        return game, game.scene.current_view

    def card(self, view, key):
        return next(c for c in view.grid.cards if c.key == key)

    def tap(self, game, view, key, frames=30):
        rect = view.card_rect(key)
        self.assertIsNotNone(rect, f"{key} is not on screen")
        self.env.tap(game, rect.center)
        self.env.frames(game, frames)

    def team_screen(self):
        """TEAM from the tab, the season's modules in."""
        game, tabs = self.tab()
        self.tap(game, tabs, "arena:team")
        self.assertEqual(game.scene.current_view_name, "arena_team")
        team = game.scene.current_view
        self.assertTrue(self.until(game, lambda: team.server_modules is not None or team.modules_note
                                   not in (None, "Checking the arena's modules...")), "arena modules never came")
        self.env.frames(game, 2)
        return game, team

    def register(self):
        """TEAM: three tapped in the strip, REGISTER, SURE?; back on the tab."""
        env = self.env
        game, team = self.team_screen()
        self.chosen = list(env.gg.pet_list[:3])
        bf.pick_pets(env, game, team.strip, (0, 1, 2))
        self.tap(game, team, "go")
        self.assertTrue(team.armed)
        self.tap(game, team, "go", frames=1)
        self.assertTrue(self.until(game, lambda: game.scene.current_view_name == "main_menu"),
                        "registering never came back to the tab")
        self.assertTrue(self.until(game, lambda: game.scene.current_view._arena_state == "team"),
                        "the tab never showed the team")
        env.frames(game, 3)
        return game, game.scene.current_view

    def my_team(self):
        return next(t for t in self.fake.teams.values() if t["owner"] == self.acc["id"])


@unittest.skipUnless(all(os.path.isdir(os.path.join(MODULES, m)) for m in ARENA_MODULES),
                     "party modules not present")
class OnlineArenaTests(ArenaCase):
    def test_registering_uploads_care_status_only_and_locks_until_the_season_ends(self):
        """ARN-05."""
        env = self.env
        self.register()
        team = self.my_team()
        upload = self.fake.calls("/api/v1/teams", "POST")[-1][2]["pets"]
        self.assertEqual([(p["name"], p["module_name"]) for p in upload],
                         [(p.name, p.module) for p in self.chosen])
        for p in upload:
            self.assertFalse({"power", "hp", "attribute", "stage", "atk_main"} & set(p))
        # pets left the party for the freezer, still in the save, locked
        self.assertEqual(len(env.gg.pet_list), 1)
        until = self.season["ends_at"].timestamp()
        for pet in freezer_pets(env):
            self.assertEqual(pet.arena_lock["team_id"], team["id"])
            self.assertAlmostEqual(pet.arena_lock["until"], until, delta=1)
            self.assertTrue(env.gg.is_pet_arena_locked(pet))

    def test_a_pet_the_server_cannot_field_is_refused_in_the_picker(self):
        self.fake._arena_names = ["DMC"]
        self.fake._arena_catalog = None
        try:
            _game, team = self.team_screen()
            self.assertEqual(team.server_modules, {"DMC"})
            reasons = {pet.module: team._reason(pet) for pet in self.env.gg.pet_list}
            self.assertIsNone(reasons.pop("DMC"))
            for module, reason in reasons.items():
                self.assertTrue(reason and reason.endswith("Module not in this arena season"), (module, reason))
        finally:
            self.fake._arena_names = list(ARENA_MODULES)
            self.fake._arena_catalog = None

    def test_no_attacks_left_today_turns_battle_off(self):
        """ARN-06 client side: the tab shows the server's daily allowance."""
        self.register()
        from fake_omninet import MAX_DAILY_BATTLES
        self.my_team()["attacks_today"] = MAX_DAILY_BATTLES
        game, tabs = self.tab()
        self.assertEqual(tabs._arena_state, "spent")
        battle = self.card(tabs, "arena:battle")
        self.assertTrue(battle.disabled)
        self.assertTrue(battle.disabled.startswith("No attacks left"), battle.disabled)
        self.tap(game, tabs, "arena:battle")
        self.assertEqual(game.scene.current_view_name, "main_menu")
        self.assertEqual(self.fake.calls("/api/v1/battles/find"), [])

    def test_a_finished_season_frees_the_pets_and_keeps_its_history(self):
        """ARN-05 release + ARN-07: the server said completed, so the locks
        go before their date; the season's battles stay watchable."""
        env, fake = self.env, self.fake
        self.register()
        mine = self.my_team()
        fake.fight(mine, self.rival)
        fake.end_season(self.season)
        game, tabs = self.tab()
        self.assertEqual(tabs._arena_state, "pending")
        for pet in freezer_pets(env):
            self.assertIsNone(pet.arena_lock, f"{pet.name} still locked after the season ended")
        self.assertEqual(self.card(tabs, "arena:battle").name, "RESULTS")
        self.assertFalse(self.card(tabs, "arena:history").disabled, "the season's battles stay watchable")
        lines, _live = tabs._arena_lines(tabs._arena_data, tabs._arena_state)
        self.assertIn("HAS ENDED", [text for text, _color in lines])

    # BUG online-results-without-pets: the results takeover reads the team's
    # pets from GET /teams?include_past=true, whose rows (TeamListResponse)
    # carry only pet_count, so the finished team is shown without its pets.
    # Fixed 2026-10-14; kept as a regression test.
    def test_the_results_show_the_finished_teams_digimon(self):
        self.register()
        mine = self.my_team()
        self.fake.fight(mine, self.rival)
        self.fake.end_season(self.season)
        game, tabs = self.tab()
        self.tap(game, tabs, "arena:battle")
        self.assertEqual(game.scene.current_view_name, "arena_results")
        results = game.scene.current_view
        self.assertEqual([getattr(p, "name", None) for p in results.pets], [e["name"] for e in mine["entries"]])

    def test_a_lock_past_its_date_frees_the_pet_without_the_server(self):
        """No pet stays locked past its season even if Omninet never answers."""
        env = self.env
        self.register()
        pets = freezer_pets(env)
        self.assertTrue(pets)
        later = self.season["ends_at"].timestamp() + 1
        for pet in pets:
            self.assertTrue(env.gg.is_pet_arena_locked(pet, now=time.time()))
            self.assertFalse(env.gg.is_pet_arena_locked(pet, now=later))


if __name__ == "__main__":
    unittest.main()
