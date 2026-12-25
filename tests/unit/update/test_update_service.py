"""services/update_service.py against the fake Omninet: what is offered, what
is refused, and a download that installs."""
import json
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path[:0] = [os.path.join(REPO_ROOT, "src"), os.path.join(REPO_ROOT, "tests", "support")]
from paths import temp_dir  # noqa: E402
import update_fixture as fx  # noqa: E402
from fake_omninet import FakeOmninet  # noqa: E402
from core import runtime_globals, update_apply as ua  # noqa: E402
from services import update_service as us  # noqa: E402
from utils import game_version  # noqa: E402

OLD = {"main.py": b"old", "src/a.py": b"a1", "src/gone.py": b"g", "assets/x.png": b"x", "assets/y.png": b"y"}
NEW = {"main.py": b"new", "src/a.py": b"a2", "src/copy.py": b"a2", "assets/x.png": b"x", "assets/y.png": b"y"}


class Order(unittest.TestCase):
    def test_order(self):
        made = ["1.0.1", "1.1.0 Beta 1", "1.1.0 Beta 2", "1.1.0 Beta 10", "1.1.0 RC 1", "1.1.0", "1.1.1", "1.10"]
        self.assertEqual(sorted(reversed(made), key=us.order), made)
        self.assertIsNone(us.order("soon"))


class Service(unittest.TestCase):
    def setUp(self):
        self.root = temp_dir("update_service_")
        self.addCleanup(os.chdir, os.getcwd())
        self.game = fx.make_build(os.path.join(self.root, "game"), "1.1.0", OLD)
        self.build = fx.make_build(os.path.join(self.root, "new"), "1.1.1", NEW)
        self.site = os.path.join(self.root, "site")
        os.makedirs(self.site)
        os.makedirs(os.path.join(self.game, "save"))
        os.chdir(self.game)
        self.fake = FakeOmninet()
        self.fake.updates_root = self.site
        self.fake.start()
        self.addCleanup(self.fake.stop)
        self.slides = []
        for patch in (mock.patch.object(us, "VERSION", "1.1.0"), mock.patch.object(game_version, "VERSION", "1.1.0"),
                      mock.patch.object(us, "_base_url", lambda: self.fake.url),
                      mock.patch.object(us, "_settings_path", lambda: os.path.join("save", "updater.json")),
                      mock.patch.object(us, "_slide", lambda text, color: self.slides.append(text)),
                      mock.patch.object(us, "CHUNK_REST", 0), mock.patch.object(ua, "log", lambda text: None)):
            patch.start()
        self.addCleanup(mock.patch.stopall)
        for cache in (us._settings, us._build):
            cache.clear()
        us._offer = None
        us._set("idle")

    def publish(self, **changes):
        fx.publish(self.site, self.build, **changes)

    def go(self, start):
        self.assertTrue(start())
        us._worker.join(30)
        self.assertFalse(us.busy())
        return us.state["status"]

    def test_check_download_install(self):
        self.publish()
        self.assertEqual(self.go(us.check), "available")
        self.assertEqual(us.action()[0], "Download")
        self.fake.reset_log()
        self.assertEqual(self.go(us.download), "ready", us.state)
        blobs = self.fake.calls("/api/v1/updates/blobs/")
        self.assertEqual(len(blobs), 2, "main.py, and a2 once for its two paths")
        with open(os.path.join("assets", "x.png"), "wb") as f:
            f.write(b"synced")                # the sprite sync's: the release does not change it
        self.assertTrue(ua._at_start())
        with open(os.path.join(self.build, ua.MANIFEST), "rb") as f:
            manifest = f.read()
        self.assertEqual(fx.read_tree(".", skip=("save", "update")),
                         {**NEW, "assets/x.png": b"synced", ua.MANIFEST: manifest})

    def test_the_game_says_which_it_is(self):
        self.publish()
        self.go(us.check)
        _method, _path, _body, headers = self.fake.calls("/api/v1/updates/check")[0]
        self.assertEqual((headers["X-Omnipet-Version"], headers["X-Omnipet-Platform"]), ("1.1.0", "python-desktop"))

    def test_a_manifest_for_another_build(self):
        self.publish(platform="gamepi")
        self.assertEqual(self.go(us.check), "error")

    def test_nothing_newer(self):
        self.assertEqual(self.go(us.check), "current", "nothing published")
        self.publish()
        for version in ("1.1.1", "1.2.0"):
            with mock.patch.object(us, "VERSION", version):
                self.assertEqual(self.go(us.check), "current", "never down, whatever the server says")
                with mock.patch.object(game_version, "VERSION", version):
                    self.assertEqual(self.go(us.check), "current")

    def test_rollout(self):
        self.publish(rollout=0)
        self.assertEqual(self.go(us.check), "current", "0 stops it, asked or not")
        manifest = {"version": "1.1.1", "rollout": 30}
        share = 0
        for n in range(400):
            us._settings[us._settings_path()] = {"mode": "ask", "skip": [], "install_id": f"id{n}"}
            first = us._in_rollout(manifest, False)
            self.assertEqual(first, us._in_rollout(manifest, False))
            self.assertTrue(us._in_rollout(manifest, True))
            self.assertTrue(us._in_rollout(dict(manifest, rollout=100), False))
            share += first
        self.assertTrue(80 < share < 160, share)

    def test_by_hand(self):
        for changes, reason in (({"min_from": "1.1.0.0"}, "by hand"), ({"min_from": "1.1.1"}, "by hand"),
                                ({"requires": {"python": "9.0"}}, "python 9.0"),
                                ({"requires": {"pygame": "9.0"}}, "pygame 9.0"),
                                ({"requires": {"imports": ["no_such_package"]}}, "no_such_package")):
            with self.subTest(changes):
                self.publish(manual_url="https://example.org/x", **changes)
                self.assertEqual(self.go(us.check), "manual")
                self.assertIn(reason, us.state["text"])
                self.assertEqual(us.action()[0], "Get It")
        self.publish(manual_url="file:///c:/x.exe", min_from="9.9")
        self.go(us.check)
        self.assertEqual(us.link(), "")

    def test_a_bad_download_is_not_installed(self):
        self.publish()
        sha = ua.read_json(os.path.join(self.build, ua.MANIFEST))["files"]["main.py"][1]
        blob = os.path.join(self.site, "blobs", sha[:2], sha)
        for data in (b"bad", b"longer than it says", b""):
            with self.subTest(data):
                with open(blob, "wb") as f:
                    f.write(data)
                self.go(us.check)
                self.assertEqual(self.go(us.download), "error")
                self.assertFalse(os.path.exists(ua.work("ready.json")))
        with open(blob, "wb") as f:
            f.write(b"new")
        self.fake.reset_log()
        self.assertEqual(self.go(us.download), "ready", "tried again from the error")
        self.assertLessEqual(len(self.fake.calls("/api/v1/updates/blobs/")), 2)

    def test_a_list_with_a_forbidden_path(self):
        with open(os.path.join(self.build, ua.MANIFEST)) as f:
            listed = json.load(f)
        listed["files"]["save/updater.json"] = listed["files"]["main.py"]
        with open(os.path.join(self.build, ua.MANIFEST), "w") as f:
            json.dump(listed, f)
        fx.write_tree(self.build, {"save/updater.json": b"new"})
        self.publish()
        self.go(us.check)
        self.assertEqual(self.go(us.download), "error")
        self.assertFalse(os.path.exists(ua.work("staged")))

    def test_no_room(self):
        self.publish()
        self.go(us.check)
        with mock.patch.object(us.shutil, "disk_usage", lambda p: mock.Mock(free=1000)):
            self.assertEqual(self.go(us.download), "error")
        self.assertIn("Free ", us.state["text"])

    def test_offline_and_broken_answers(self):
        for mode in ("500", "reset", "malformed", "html", "empty"):
            with self.subTest(mode):
                self.publish()
                self.fake.fault("/api/v1/updates", mode)
                self.assertEqual(self.go(us.check), "error")
                self.assertNotIn("last_check", us.settings())
                self.fake.clear_faults()

    def daily(self):
        us.start_daily()
        if us._worker:
            us._worker.join(30)

    def test_daily(self):
        self.publish()
        self.daily()
        self.assertEqual((us.state["status"], len(self.slides)), ("available", 1))
        self.fake.reset_log()
        self.daily()
        self.assertEqual(self.fake.calls("/api/v1/updates"), [], "once a day")
        us._save(last_check="", mode="off")
        self.daily()
        self.assertEqual(self.fake.calls("/api/v1/updates"), [], "off")
        us._save(mode="auto")
        self.daily()
        self.assertEqual(us.state["status"], "ready")
        self.assertIn("installs at the next start", self.slides[-1])

    def test_a_failed_update_is_told_once_and_left_alone(self):
        self.publish()
        ua.write_json(ua.work("failed.json"), {"version": "1.1.1", "back": "1.1.0", "reason": "did not start",
                                               "skip": True})
        self.daily()
        self.assertEqual(self.slides, ["Update 1.1.1 did not start: back on 1.1.0"])
        self.assertEqual(us.state["status"], "current")
        self.assertEqual(self.go(us.check), "available", "a player who asks may try again")

    def test_a_checkout_never_asks(self):
        os.remove(ua.MANIFEST)
        us._build.clear()
        self.daily()
        self.assertFalse(us.supported())
        self.assertEqual(self.fake.calls(), [])

    def test_android_is_told_and_given_a_link(self):
        url = "https://omnipet.app.br/api/v1/updates/apk/Omnipet-1.1.1.apk"
        self.publish(platform="android", apk={"url": url})
        body = fx.read_tree(os.path.join(self.site, "stable"))["python-desktop.json"]
        fx.write_tree(self.site, {"stable/android.json": body})
        with mock.patch.object(runtime_globals, "IS_ANDROID", True):
            self.assertEqual(self.go(us.check), "manual")
            self.assertEqual((us.action()[0], us.link()), ("Get It", url))
            for _ in range(3):
                us.cycle_mode(1)
                self.assertIn(us.settings()["mode"], ("ask", "off"))


if __name__ == "__main__":
    unittest.main()
