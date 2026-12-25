"""Online screens when Omninet is down, slow, broken or half-way through a request.

Every online screen must degrade gracefully: no exception, a readable
status, buttons usable again afterwards, no coins lost, nothing granted that
was not paid for, no pet left locked, nothing half-installed. Faults come
from the fake server: a dead port (connection refused), a reset connection,
HTTP 500 / 502, malformed JSON, and answers slower than the client's
timeout, including one that arrives after the server already acted.

The screens: the login scene; the Shop's Omninet shelves (scenes.scene_shop,
scenes.shop_views.stock); the Battle scene's ARENA tab and screens
(battle_views.battle_tabs_view, arena_screens). The shop and arena tests were
ported 2026-11-21 from the Connect scene's views (removed); its menu's
availability probe went with it (the Shop's shelves ask the server
themselves, and say so when it does not answer).

Checklist: ARN-08 (arena offline / server errors), ONL-01..04 failure paths,
BLD-04 (the shop asks the server the game talks to, never
OMNINET_LOCAL_URL's).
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
ARENA_MODULES = ["DMC", "PENC", "IC", "VB"]

from fake_omninet import (FakeOmninet, isolate_client, login_service, module_zip,  # noqa: E402
                          modules_dir, reset_service, wait_for)
from online_ui import (act, button, freezer_pets, goods, idle, login_messages, login_tab,  # noqa: E402
                       pick, press_good, progress_mode, settle, shelf_settled, shop, shop_line, tap_button,
                       type_into)
from test_online_arena import ArenaCase  # noqa: E402
import battle_flow as bf  # noqa: E402

#: Omninet's shelves (scenes.shop_views.stock) and the listing each asks for
LISTINGS = {"items": "/api/v1/shop/items", "cosmetics": "/api/v1/shop/cosmetics",
            "modules": "/api/v1/shop/modules", "gameplay": "/api/v1/shop/gameplay",
            "specials": "/api/v1/shop/specials"}
#: Faults a listing / page load must survive (slow = longer than the timeout).
PAGE_FAULTS = ("500", "502", "malformed", "html", "reset", "slow")


@unittest.skipUnless(all(os.path.isdir(os.path.join(MODULES, m)) for m in ARENA_MODULES + ["DMOG"]),
                     "modules not present")
class OnlineFailureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", network="local")
        cls.fake = FakeOmninet(arena_modules=ARENA_MODULES).start()
        cls._iso = isolate_client(cls.env, cls.fake, timeout=0.5)
        cls.svc = cls._iso.__enter__()
        cls.module = cls.fake.add_module("DMOG", module_zip(os.path.join(MODULES, "DMOG")),
                                         version="1.0.3")
        cls.item = cls.fake.add_item("Super Meat", price=10)
        cls.cosmetic = cls.fake.add_cosmetic("Starry Night", price=20)
        cls.fake.add_gameplay("Extra Slot", price=30)
        cls.fake.add_special("Halloween Egg", price=40)

    @classmethod
    def tearDownClass(cls):
        cls._iso.__exit__(None, None, None)
        cls.fake.stop()

    def setUp(self):
        env, fake = self.env, self.fake
        env.reset(input_mode=env.rg.TOUCH_MODE)      # online_ui.shop: keys in the Shop
        fake.clear_faults()
        fake.reset_log()
        reset_service(self.svc)
        from services.shop_image_cache import shop_image_cache
        shop_image_cache.clear()                     # sprites are fetched afresh per test
        self.acc = fake.add_account(f"Unlucky{len(fake.accounts)}", coins=100)
        login_service(self.svc, fake, self.acc)
        progress_mode(env, self.acc["id"])
        env.gg.coins = 100
        self.log_mark = len(env.logs)

    def tearDown(self):
        idle()
        errors = [l for l in self.env.error_logs(self.log_mark) if "Traceback" in l]
        self.assertEqual(errors, [], "a screen logged a traceback")

    def _server_coins(self):
        return self.fake.account(self.acc)["coins"]

    def _shelf(self, key, timeout=10):
        """The Shop inside Omninet's shop on shelf *key*, its listing in (or
        failed)."""
        game = shop(self.env, key)
        self.assertTrue(shelf_settled(self.env, game, timeout), f"{key} stayed loading")
        return game, game.scene.board.shelf

    def _done(self, game, timeout=10):
        """Wait until the purchase or download running is over."""
        ok = settle(self.env, game, lambda: game.scene.stock.busy is None, timeout)
        idle()
        self.env.frames(game, 1)
        return ok

    # ------------------------------------------------------------ the Shop offline
    def test_the_shop_with_omninet_down(self):
        """The shelf says Omninet did not answer, A asks again, and the
        player can leave (the Connect scene's menu greyed its SHOP out)."""
        env = self.env
        with isolate_client(env, FakeOmninet.dead_url(), timeout=0.5) as svc:
            svc._device_key, svc._user_info = "dk_offline", {"nickname": "x"}
            game, shelf = self._shelf("items", timeout=15)
            self.assertEqual(shelf.status, "failed")
            self.assertEqual(goods(game), [])
            self.assertEqual(game.scene.board.describe(), "Omninet did not answer. A tries again")
            act(env, game, "A")
            self.assertIn(shelf.status, ("loading", "failed"), "A did not ask again")
            self.assertTrue(shelf_settled(env, game, 15))
            self.assertEqual(shelf.status, "failed")
            act(env, game, "B")
            self.assertEqual(game.scene.board.place, "front")
            act(env, game, "B")
            env.frames(game, 2)
            self.assertEqual(env.rg.game_state, "game", "B on the front leaves the Shop")
        self.assertEqual(env.gg.coins, 100)

    # BUG BLD-04: the connect menu decided that Omninet (and the shop) was
    # available by probing constants.OMNINET_LOCAL_URL (the dev server)
    # first, while OmninetService talks to production. With dev up and
    # production down, the shop opened and every call failed.
    # Fixed 2026-10-13; kept as a regression test (the Shop since 2026-11-21:
    # its shelves ask the service, never the dev server).
    def test_the_shop_asks_the_server_the_game_uses(self):
        env = self.env
        from core import constants
        with isolate_client(env, FakeOmninet.dead_url(), timeout=0.5) as svc:
            svc._device_key, svc._user_info = "dk_offline", {"nickname": "x"}
            constants.OMNINET_LOCAL_URL = self.fake.url + "/"      # the dev server answers
            self.fake.reset_log()
            game, shelf = self._shelf("items", timeout=15)
            self.assertEqual(shelf.status, "failed", "the shelf listed while production is down")
            self.assertEqual(self.fake.calls("/api/v1/shop"), [], "the shop asked the dev server")

    # ------------------------------------------------------------ login scene
    def test_the_login_scene_with_omninet_down(self):
        env = self.env
        reset_service(self.svc)
        progress_mode(env)
        with isolate_client(env, FakeOmninet.dead_url(), timeout=0.5):
            game = env.game("login")
            env.frames(game, 1)
            scene = game.scene
            self.assertTrue(wait_for(lambda: "Cannot reach Omninet" in scene._conn_label.text, timeout=15))
            login_tab(env, game, "LINK")
            type_into(env, game, scene.code_entry, "AB12")
            tap_button(env, game, "LINK", frames=0)
            self.assertTrue(wait_for(lambda: scene._async_result is not None, timeout=10))
            env.frames(game, 2)
            self.assertEqual(scene.phase, "link_device")
            shown = login_messages(game)
            self.assertTrue({"Cannot connect to server", "Connection timeout"} & set(shown), shown)
            self.assertTrue(button(game, "LINK").enabled)
            self.assertFalse(self.svc.is_logged_in())

    def test_a_login_that_times_out_says_so_and_can_be_retried(self):
        env = self.env
        reset_service(self.svc)
        progress_mode(env)
        acc = self.fake.add_account("Retry")
        code = self.fake.pairing_code(acc)
        self.fake.fault("/api/v1/auth/validate-pairing-code", "slow", delay=1.5, times=1)
        game = env.game("login")
        env.frames(game, 1)
        scene = game.scene
        login_tab(env, game, "LINK")
        type_into(env, game, scene.code_entry, code)
        said = []
        shown = scene._show_status
        scene._show_status = lambda text, color: (said.append(text), shown(text, color))
        tap_button(env, game, "LINK", frames=0)
        self.assertTrue(wait_for(lambda: scene._async_result is not None, timeout=10))
        env.frames(game, 2)
        # The answer came late: the code may be spent, and the player is told
        # so. (Told, not shown: the 1.1 scene's refusal focuses the boxes
        # again and that clears it; test_online_login.test_a_refused_pairing_code_says_why.)
        from scenes.scene_login import SLOW_PAIRING
        self.assertIn(SLOW_PAIRING, said)
        self.assertTrue(scene.code_entry.frame_error, "the code's boxes turn red")
        # the server consumed the code after the client gave up: a new one works
        code = self.fake.pairing_code(acc)
        scene.code_entry.reset()
        type_into(env, game, scene.code_entry, code)
        tap_button(env, game, "LINK", frames=0)
        self.assertTrue(wait_for(lambda: scene._async_result is not None, timeout=10))
        env.frames(game, 3)
        self.assertTrue(self.svc.is_logged_in(), login_messages(game))

    # BUG online-raw-parser-error-shown: an HTML error page (a 502 from the
    # proxy) makes response.json() raise inside OmninetService, and its
    # message ("Expecting value: line 1 column 1 (char 0)") is what the login
    # form shows the player.
    # Fixed 2026-10-13; kept as a regression test.
    def test_a_gateway_error_page_shows_a_readable_message(self):
        env = self.env
        reset_service(self.svc)
        progress_mode(env)
        acc = self.fake.add_account("Gateway")
        self.fake.fault("/api/v1/auth/login", "502")
        game = env.game("login")
        env.frames(game, 1)
        scene = game.scene
        self.assertEqual(scene.phase, "login", "SIGN IN is the first tab")
        type_into(env, game, scene.inp_email, acc["email"])
        type_into(env, game, scene.inp_password, acc["password"])
        tap_button(env, game, "SIGN IN", frames=0)
        self.assertTrue(wait_for(lambda: scene._async_result is not None))
        env.frames(game, 2)
        shown = " ".join(login_messages(game))
        self.assertTrue(shown.strip(), "the failure says nothing")
        self.assertNotIn("Expecting value", shown)

    # ------------------------------------------------------------ shop
    def test_every_shelf_survives_every_fault(self):
        env = self.env
        for key, listing in LISTINGS.items():
            for mode in PAGE_FAULTS:
                with self.subTest(shelf=key, fault=mode):
                    self.fake.clear_faults()
                    self.fake.fault(listing, mode, delay=1.0)
                    game, shelf = self._shelf(key)
                    self.assertEqual((shelf.status, shelf.goods), ("failed", []))
                    env.frames(game, 2)
                    act(env, game, "B")
                    self.assertEqual(game.scene.board.place, "front")
        self.assertEqual(env.gg.coins, 100)
        self.assertEqual(self._server_coins(), 100)

    def test_a_purchase_that_never_reaches_the_server_costs_nothing(self):
        env = self.env
        for mode in ("reset", "500", "502", "malformed"):
            with self.subTest(fault=mode):
                self.fake.clear_faults()
                game, shelf = self._shelf("items")
                good = pick(env, game, "Super Meat")
                self.fake.fault("/api/v1/shop/purchase", mode, delay=1.0)
                before = len([s for s in env.sounds if s == "cancel"])
                press_good(env, game)
                self.assertTrue(self._done(game), "the purchase never ended")
                self.assertGreater(len([s for s in env.sounds if s == "cancel"]), before, "no failure feedback")
                self.assertEqual(env.gg.coins, 100)
                self.assertFalse(good.count)
                self.assertFalse(env.gg.purchases.has_item(self.item["id"]))
                self.assertEqual(shelf.label(good), ("BUY", True), "BUY cannot be pressed again")
        self.assertEqual(self._server_coins(), 100)
        self.assertEqual(self.fake.owned(self.acc), [])

    def test_a_purchase_answered_too_late_is_recovered_at_the_next_sync(self):
        """The server took the coins, the client timed out: the next start's
        sync gives the player the item and the server's balance."""
        env = self.env
        game, _shelf = self._shelf("items")
        pick(env, game, "Super Meat")
        self.fake.fault("/api/v1/shop/purchase", "slow_after", delay=1.0)
        press_good(env, game)
        self.assertTrue(wait_for(lambda: self.fake.owned(self.acc, "item"), timeout=5))
        self.assertTrue(self._done(game))
        self.assertIn("cancel", env.sounds)
        self.assertEqual(env.gg.coins, 100)
        self.assertFalse(env.gg.purchases.has_item(self.item["id"]))
        self.fake.clear_faults()
        # what boot does after auto-login
        self.assertTrue(self.svc.validate_device()[0])
        from utils.module_utils import sync_account_data
        sync_account_data(download_missing=False)
        self.assertEqual(env.gg.coins, self._server_coins())
        self.assertTrue(env.gg.purchases.has_item(self.item["id"]))

    def test_a_failed_module_download_can_be_retried(self):
        env = self.env
        env.rg.game_modules = {k: m for k, m in env.rg.game_modules.items() if k != "DMOG"}
        self.fake.purchases[self.acc["id"]].append({
            "id": "p1", "item_id": self.module["id"], "purchase_type": "module", "price_paid": 0,
            "purchased_at": "2026-10-01T10:00:00.000000Z"})
        env.gg.purchases.add_module(self.module["id"], "DMOG")
        for mode in ("reset", "500", "502"):
            with self.subTest(fault=mode):
                self.fake.clear_faults()
                game, shelf = self._shelf("modules")
                good = pick(env, game, "DMOG")
                self.assertEqual(shelf.label(good), ("GET", True), "the account's module is not offered")
                self.fake.fault(f"/api/v1/modules/{self.module['id']}/download", mode)
                press_good(env, game)
                self.assertTrue(self._done(game), "the download never ended")
                self.assertEqual(game.scene.stock.line, "Download failed, try again")
                self.assertEqual(shelf.label(good), ("GET", True), "retry impossible")
                act(env, game, "B")
                self.assertEqual(game.scene.board.place, "front", "BACK stays locked")
                self.assertNotIn("DMOG", env.rg.game_modules)
                self.assertTrue(env.gg.purchases.owns_module(self.module["id"]))
        self.fake.clear_faults()
        act(env, game, "A")                              # into Omninet's shop again, where it was
        good = pick(env, game, "DMOG")
        press_good(env, game)
        self.assertTrue(self._done(game, timeout=20))
        self.assertIn(good.state, ("owned", "update"), shop_line(game))
        self.assertIn("DMOG", env.rg.game_modules)

    # BUG online-late-logo-resets-download: the module detail fetched its
    # logo in the background and, when it landed, rebuilt the whole detail
    # view; during a download that reset the status line and re-enabled the
    # Download button, so a second tap started a second install into the same
    # folder. Fixed 2026-10-14; kept as a regression test (the Shop since
    # 2026-11-21: the logo is the good's picture, the download its state).
    def test_a_logo_arriving_during_a_download_keeps_the_download_state(self):
        env = self.env
        env.gg.game_mode = env.gg.GAME_MODE_FREE
        env.rg.game_modules = {k: m for k, m in env.rg.game_modules.items() if k != "DMOG"}
        mid = self.module["id"]
        self.fake.fault(f"/api/v1/modules/{mid}/logo", "slow", delay=0.3)
        self.fake.fault(f"/api/v1/modules/{mid}/download", "slow", delay=1.5)
        game, shelf = self._shelf("modules")
        good = pick(env, game, "DMOG")
        press_good(env, game)
        try:
            self.assertTrue(wait_for(lambda: good.big is not None, timeout=5), "logo never came")
            env.frames(game, 2)
            self.assertIs(game.scene.stock.busy, good, "precondition: the download is still running")
            self.assertTrue(str(good.busy).startswith("Downloading"), good.busy)
            self.assertEqual(shelf.label(good), ("...", False), "the button came back mid-download")
            self.assertFalse(shelf.press(good), "a second press started a second install")
        finally:
            self._done(game, timeout=20)

    def test_a_corrupt_module_zip_installs_nothing(self):
        env = self.env
        env.rg.game_modules = {k: m for k, m in env.rg.game_modules.items() if k != "DMOG"}
        broken = self.fake.add_module("Brokenmon", b"PK\x03\x04 this is not a zip", version="1.0")
        env.gg.game_mode = env.gg.GAME_MODE_FREE
        try:
            game, _shelf = self._shelf("modules")
            pick(env, game, "Brokenmon")
            press_good(env, game)
            self.assertTrue(self._done(game))
            self.assertIn(game.scene.stock.line, ("Install failed, try again", "Download failed, try again"))
            self.assertNotIn("Brokenmon", env.rg.game_modules)
            self.assertFalse(os.path.exists(os.path.join(modules_dir(), "Brokenmon", "module.json")))
        finally:
            self.fake.catalog["module"].pop(broken["id"])

    # BUG online-failed-update-deletes-module: installing an update first
    # deleted the installed module folder and only then opened the zip, so a
    # broken or interrupted download left the player with no module at all.
    # Fixed 2026-10-13; kept as a regression test.
    def test_a_failed_update_keeps_the_installed_module(self):
        env = self.env
        env.gg.game_mode = env.gg.GAME_MODE_FREE
        env.rg.game_modules = {k: m for k, m in env.rg.game_modules.items() if k != "DMOG"}
        game, _shelf = self._shelf("modules")
        pick(env, game, "DMOG")
        press_good(env, game)
        self.assertTrue(self._done(game, timeout=20))
        installed = os.path.join(modules_dir(), "DMOG", "module.json")
        self.assertTrue(os.path.exists(installed))
        good_zip = self.fake.module_files[self.module["id"]]
        self.fake.catalog["module"][self.module["id"]]["version"] = "9.9.9"
        self.fake.module_files[self.module["id"]] = b"PK\x03\x04 truncated"
        try:
            game, shelf = self._shelf("modules")
            good = pick(env, game, "DMOG")
            self.assertEqual(shelf.label(good), ("UPDATE", True))
            press_good(env, game)
            self.assertTrue(self._done(game, timeout=20))
            self.assertIn(game.scene.stock.line, ("Install failed, try again", "Download failed, try again"))
            self.assertTrue(os.path.exists(installed), "the failed update deleted the installed module")
        finally:
            self.fake.catalog["module"][self.module["id"]]["version"] = "1.0.3"
            self.fake.module_files[self.module["id"]] = good_zip


@unittest.skipUnless(all(os.path.isdir(os.path.join(MODULES, m)) for m in ARENA_MODULES),
                     "party modules not present")
class ArenaFailureTests(ArenaCase):
    """The Battle scene's ARENA when Omninet fails (ARN-08)."""

    TIMEOUT = 0.5

    def _team_with_battle(self):
        """A team registered straight through the service, and one battle."""
        from battle.arena import engine
        uploads = engine.random_team(self.fake.arena_catalog, 3, modules=["DMC"])
        ok, team = self.svc.create_team(uploads)
        self.assertTrue(ok, team)
        self.fake.fight(self.fake.teams[team["id"]], self.rival)
        return team

    def test_the_arena_with_omninet_down(self):
        env = self.env
        with isolate_client(env, FakeOmninet.dead_url(), timeout=0.5) as svc:
            svc._device_key, svc._user_info = "dk_offline", {"nickname": "x"}
            game, tabs = self.tab()
            # A failed fetch is not "No active season" (2026-10-22 doc pass, 25).
            self.assertEqual(tabs._arena_state, "offline")
            self.assertEqual(self.card(tabs, "arena:battle").name, "RETRY")
            for key in ("team", "ranks", "history", "rules"):
                self.assertEqual(self.card(tabs, f"arena:{key}").disabled, "Cannot reach Omninet", key)
            self.tap(game, tabs, "arena:battle")             # RETRY asks again
            self.assertEqual(game.scene.current_view_name, "main_menu")
            self.assertTrue(self.until(game, lambda: not game.scene.current_view._arena_data._loading))
            self.assertEqual(game.scene.current_view._arena_state, "offline")
            game.scene.on_back()
            env.frames(game, 2)
            self.assertEqual(env.rg.game_state, "game", "the tab cannot be left")

    def test_the_arena_survives_every_fault(self):
        from scenes.battle_views.arena_data import ArenaData
        for mode in PAGE_FAULTS:
            with self.subTest(fault=mode):
                self.fake.clear_faults()
                ArenaData.forget()
                self.fake.fault("/api/v1/seasons", mode, delay=1.0)
                self.fake.fault("/api/v1/teams", mode, delay=1.0)
                game, tabs = self.tab()
                # Offline (RETRY), or no season (a server's own error answer)
                self.assertIn(tabs._arena_state, ("offline", "no_season"), "the season read through a fault")
                self.assertTrue(self.card(tabs, "arena:team").disabled)
                battle = self.card(tabs, "arena:battle")
                self.assertTrue(battle.name == "RETRY" or battle.disabled, battle.name)
        self.fake.clear_faults()

    def test_a_refused_or_failed_team_leaves_the_pets_in_the_party(self):
        env = self.env
        party = list(env.gg.pet_list)
        for mode in ("500", "reset", "malformed", "slow"):     # slow last: it creates the team
            with self.subTest(fault=mode):
                self.fake.clear_faults()
                env.gg.pet_list = list(party)
                game, team = self.team_screen()
                bf.pick_pets(env, game, team.strip, (0, 1, 2))
                self.fake.fault("/api/v1/teams", mode, delay=1.0, method="POST")
                self.tap(game, team, "go")
                self.assertTrue(team.armed)
                cancels = len([s for s in env.sounds if s == "cancel"])
                self.svc.ARENA_TIMEOUT = 0                    # only the test's short timeout
                try:
                    posts = len(self.fake.calls("/api/v1/teams", "POST"))
                    self.tap(game, team, "go")               # the tile's press, then the request
                    self.assertTrue(self.until(game, lambda: len(self.fake.calls("/api/v1/teams", "POST")) > posts
                                               and not team.submitting), "the registration never ended")
                finally:
                    del self.svc.ARENA_TIMEOUT
                idle()
                env.frames(game, 2)
                self.assertEqual(game.scene.current_view_name, "arena_team")
                self.assertGreater(len([s for s in env.sounds if s == "cancel"]), cancels, "no failure feedback")
                self.assertIsNone(self.card(team, "go").refusal, "REGISTER cannot be pressed again")
                self.assertEqual(len(env.gg.pet_list), 4)
                self.assertFalse(any(getattr(p, "arena_lock", None) for p in env.gg.pet_list))
                self.assertEqual(freezer_pets(env), [])
        self.fake.clear_faults()
        wait_for(lambda: False, timeout=1.2)
        self.fake.teams.clear()

    # BUG online-team-timeout-pets-unlocked: when the server creates the team
    # but its answer arrives after the client's timeout, the screen reports a
    # failure and the pets stay in the party, unlocked; the hub then shows
    # the team (from GET /teams/current) and nothing ever locks them.
    # Fixed 2026-10-16: the hub locks party pets whose uid is on the current
    # team (ArenaView._lock_loose_pets, ArenaData's worker).
    def test_a_team_created_after_a_timeout_still_locks_its_pets(self):
        from scenes.battle_views.arena_data import ArenaData
        env = self.env
        game, team = self.team_screen()
        bf.pick_pets(env, game, team.strip, (0, 1, 2))
        self.fake.fault("/api/v1/teams", "slow_after", delay=1.0, method="POST")
        self.tap(game, team, "go")
        self.svc.ARENA_TIMEOUT = 0          # only the test's short timeout
        try:
            self.tap(game, team, "go")                       # the tile's press, then the request
            self.assertTrue(self.until(game, lambda: self.fake.calls("/api/v1/teams", "POST")
                                       and not team.submitting))
        finally:
            del self.svc.ARENA_TIMEOUT
        self.assertTrue(wait_for(lambda: self.fake.teams, timeout=5))
        self.fake.clear_faults()
        ArenaData.forget()
        game, tabs = self.tab()
        self.assertEqual(tabs._arena_state, "team", "the tab does not show the created team")
        self.assertEqual(len(env.gg.pet_list), 1, "team pets are still free in the party")

    def test_arena_modules_unavailable_keeps_register_off(self):
        env = self.env
        self.fake.fault("/api/v1/arena/modules", "500")
        game, team = self.team_screen()
        self.assertIsNone(team.server_modules)
        bf.pick_pets(env, game, team.strip, (0, 1, 2))
        self.assertTrue(self.card(team, "go").refusal, "REGISTER is open without the season's modules")
        self.tap(game, team, "go")
        self.tap(game, team, "go")
        self.assertEqual(self.fake.calls("/api/v1/teams", "POST"), [])
        game.scene.on_back()
        env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "main_menu")

    def test_battle_and_history_errors_are_shown_and_recoverable(self):
        env = self.env
        team = self._team_with_battle()
        game, tabs = self.tab()
        self.assertEqual(tabs._arena_state, "team")
        self.fake.fault("/api/v1/battles/find", "500")
        self.tap(game, tabs, "arena:battle")
        self.assertEqual(game.scene.current_view_name, "arena_match")
        match = game.scene.current_view
        self.assertTrue(self.until(game, lambda: match.phase == "failed"), "the failure was not shown")
        self.assertTrue(match.message)
        self.assertEqual(env.rg.game_state, "battle")
        self.tap(game, match, "go")                          # BACK
        self.assertEqual(game.scene.current_view_name, "main_menu")
        tabs = game.scene.current_view
        self.assertTrue(self.until(game, lambda: not tabs._arena_data._loading))
        env.frames(game, 3)
        tabs = game.scene.current_view
        self.assertFalse(self.card(tabs, "arena:battle").disabled, "BATTLE stays off after an error")

        self.fake.fault("/api/v1/battles/team", "reset")
        self.tap(game, tabs, "arena:history")
        self.assertEqual(game.scene.current_view_name, "arena_history")
        history = game.scene.current_view
        self.assertTrue(self.until(game, lambda: history.rows is not None and history.grid.cards))
        env.frames(game, 3)
        self.assertEqual(history.rows, [])
        self.assertNotEqual(self.card(history, "none").description, "Loading the battles...")
        self.fake.clear_faults()
        game.scene._change_view("arena_history", team_id=team["id"], team_name=team["name"])
        history = game.scene.current_view
        self.assertTrue(self.until(game, lambda: history.rows and history.grid.cards[0].key != "none"))
        self.fake.fault("/api/v1/battles/", "malformed")
        self.tap(game, history, "row:0", frames=1)
        self.assertTrue(self.until(game, lambda: history.watching is None
                                   and self.card(history, "row:0").description not in ("Loading the battle...",)
                                   and not str(self.card(history, "row:0").description).startswith("You")),
                        "WATCH's failure was not shown")
        self.assertEqual(env.rg.game_state, "battle", "a broken battle opened the replay")
        game.scene.on_back()
        env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "main_menu")

    # BUG online-history-error-reads-as-empty: when the history request
    # failed, the history showed the error and then overwrote it with "No
    # battles yet", so an outage told the player their team never fought.
    # Fixed 2026-10-14; kept as a regression test.
    def test_a_history_that_failed_to_load_does_not_read_as_empty(self):
        env = self.env
        team = self._team_with_battle()
        self.fake.fault("/api/v1/battles/team", "reset")
        env.rg.scene_battle_initial_view = ("arena_history", {"team_id": team["id"], "team_name": team["name"]})
        game = env.game("battle")
        history = game.scene.current_view
        self.assertTrue(self.until(game, lambda: history.rows is not None))
        env.frames(game, 3)
        text = self.card(history, "none").description
        self.assertTrue(text)
        self.assertNotEqual(text, "No battles yet")

    def test_a_failed_reward_claim_loses_nothing_and_can_be_retried(self):
        env = self.env
        team = self._team_with_battle()
        self.fake.end_season(self.season)
        reward = self.fake.teams[team["id"]]["rewarded_coins"]
        game, tabs = self.tab()
        self.assertEqual(tabs._arena_state, "pending")
        self.tap(game, tabs, "arena:battle")
        self.assertEqual(game.scene.current_view_name, "arena_results")
        self.fake.fault("/api/v1/teams/claim-rewards", "reset")
        self.tap(game, game.scene.current_view, "claim", frames=1)
        self.assertTrue(self.until(game, lambda: game.scene.current_view_name == "main_menu"), "CLAIM never ended")
        tabs = game.scene.current_view
        self.assertTrue(self.until(game, lambda: not tabs._arena_data._loading))
        env.frames(game, 3)
        tabs = game.scene.current_view
        self.assertEqual(env.gg.coins, 100)
        self.assertFalse(self.fake.teams[team["id"]]["reward_claimed"])
        self.assertEqual(tabs._arena_state, "pending", "the results cannot be claimed again")
        self.fake.clear_faults()
        self.tap(game, tabs, "arena:battle")
        self.tap(game, game.scene.current_view, "claim", frames=1)
        self.assertTrue(self.until(game, lambda: game.scene.current_view_name == "main_menu"))
        self.assertEqual(env.gg.coins, 100 + reward)
        self.assertEqual(self._server_coins(), 100 + reward)

    def _server_coins(self):
        return self.fake.account(self.acc)["coins"]


if __name__ == "__main__":
    unittest.main()
