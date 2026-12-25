"""core/update_apply.py: an update installs whole or not at all, whenever the
power goes, and never touches the player's folders."""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path[:0] = [os.path.join(REPO_ROOT, "src"), os.path.join(REPO_ROOT, "tests", "support")]
from paths import temp_dir  # noqa: E402
import update_fixture as fx  # noqa: E402
from core import update_apply as ua  # noqa: E402

OLD = {"main.py": b"old main", "src/a.py": b"a1", "src/gone.py": b"gone", "assets/only/old.png": b"old",
       "assets/same.png": b"same", "assets/Case.png": b"case", "tool.exe": b"exe1", "launch.sh": b"#!/bin/sh\n1"}
NEW = {"main.py": b"new main", "src/a.py": b"a2", "src/new/b.py": b"b", "assets/same.png": b"same",
       "assets/case.png": b"case2", "tool.exe": b"exe2", "launch.sh": b"#!/bin/sh\n2"}
PLAYER = {"save/Default/save_data_1.dat": b"pets", "save/updater.json": b"{}", "modules/DMC/module.json": b"{}",
          "logs/omnipet.log": b"log", "my notes.txt": b"mine"}
OURS = ("save", "modules", "logs", "update")


class PowerCut(BaseException):
    """Not an Exception: nothing in the installer may catch it."""


@contextlib.contextmanager
def power_cut(after):
    """The power goes before the change to the disk number *after*."""
    count = [0]

    def guarded(real):
        def call(*args, **kwargs):
            count[0] += 1
            if count[0] > after:
                raise PowerCut()
            return real(*args, **kwargs)
        return call
    names = ("replace", "remove", "rmdir", "link")
    with contextlib.ExitStack() as stack:
        for name in names:
            stack.enter_context(mock.patch.object(os, name, guarded(getattr(os, name))))
        stack.enter_context(mock.patch.object(shutil, "copy2", guarded(shutil.copy2)))
        yield count


class Case(unittest.TestCase):
    def setUp(self):
        self.root = temp_dir("update_apply_")
        self.home = os.getcwd()
        self.addCleanup(os.chdir, self.home)
        self.old = fx.read_tree(fx.make_build(os.path.join(self.root, "old"), "1.1.0", OLD))
        self.new_dir = fx.make_build(os.path.join(self.root, "new"), "1.1.1", NEW)
        self.new = fx.read_tree(self.new_dir)
        mock.patch.object(ua, "log", lambda text: None).start()
        # the cuts here are between steps, not inside the disk: no need to wait for it
        mock.patch.object(os, "fsync", lambda fd: None).start()
        self.addCleanup(mock.patch.stopall)
        self.number = 0

    def game(self):
        """A fresh copy of the old game with the update staged, as the working folder."""
        self.number += 1
        game = os.path.join(self.root, f"game{self.number}")
        fx.write_tree(game, {**self.old, **PLAYER})
        os.chdir(game)
        changed = {p: d for p, d in self.new.items() if self.old.get(p) != d}
        fx.write_tree(ua.work("staged"), changed)
        ua.write_json(ua.work("ready.json"), {
            "from": "1.1.0", "to": "1.1.1", "delete": [p for p in self.old if p not in self.new],
            "files": {p: [len(d), ua.file_sha256(ua.staged(p))] for p, d in changed.items()}})
        return game

    def files(self):
        return fx.read_tree(".", skip=OURS)

    def assertGame(self, expected, note=""):
        self.assertEqual(self.files(), {**expected, "my notes.txt": b"mine"}, note)
        self.assertEqual({p: d for p, d in fx.read_tree(".", skip=("update",)).items() if p in PLAYER}, PLAYER, note)


class Install(Case):
    def test_installs_and_settles(self):
        self.game()
        self.assertTrue(ua._at_start())
        self.assertGame(self.new)
        self.assertFalse(os.path.exists("assets/only"), "an emptied folder goes")
        self.assertEqual(ua.read_json(ua.work("pending.json"))["starts"], 0)
        self.assertFalse(ua._at_start())
        with mock.patch.multiple(ua, _settled=False, _first_ok=None, _frames_ok=0, GOOD_SECONDS=0):
            for _ in range(ua.GOOD_FRAMES):
                ua.frame_ok()
        self.assertFalse(os.path.exists(ua.work("pending.json")))
        for _ in range(4):
            self.assertFalse(ua._at_start())
        self.assertGame(self.new)

    def test_power_cut_at_every_step(self):
        cut = 0
        while True:
            self.game()
            done = False
            with power_cut(cut):
                try:
                    ua._at_start()
                    done = True
                except PowerCut:
                    pass
            self.assertTrue(os.path.isfile("main.py"), f"cut {cut}: no main.py to start from")
            ua._at_start()
            if not done:
                self.assertGame(self.new, f"cut {cut}")
                self.assertIsNone(ua.read_json(ua.work("journal.json")))
            if done:
                break
            cut += 1
        self.assertGreater(cut, 15)

    def test_two_power_cuts(self):
        for first in range(0, 24, 3):
            for second in range(0, 12, 2):
                self.game()
                for cut in (first, second):
                    with power_cut(cut), contextlib.suppress(PowerCut):
                        ua._at_start()
                ua._at_start()
                self.assertGame(self.new, f"cuts {first}, {second}")

    def test_damaged_or_wrong_download_changes_nothing(self):
        for spoil in ("damaged", "missing", "other version", "bad path"):
            with self.subTest(spoil):
                self.game()
                ready = ua.read_json(ua.work("ready.json"))
                if spoil == "damaged":
                    fx.write_tree(ua.work("staged"), {"src/a.py": b"xx"})
                elif spoil == "missing":
                    os.remove(ua.staged("src/a.py"))
                elif spoil == "other version":
                    ua.write_json(ua.work("ready.json"), dict(ready, **{"from": "1.0.9"}))
                else:
                    ready["files"]["save/x.dat"] = ready["files"]["src/a.py"]
                    ua.write_json(ua.work("ready.json"), ready)
                self.assertFalse(ua._at_start())
                self.assertGame(self.old)
                self.assertFalse(os.path.exists(ua.work("ready.json")))
                self.assertFalse(ua.read_json(ua.work("failed.json"))["skip"])

    def test_a_write_that_fails_is_undone(self):
        self.game()
        real = os.replace

        def refuse(source, target):
            if str(target).endswith("b.py") and "staged" in str(source):
                raise PermissionError(13, "antivirus")
            return real(source, target)
        with mock.patch.object(os, "replace", refuse):
            ua._at_start()
        self.assertGame(self.old)
        failed = ua.read_json(ua.work("failed.json"))
        self.assertEqual((failed["version"], failed["skip"]), ("1.1.1", True))
        self.assertFalse(ua._at_start())

    def test_paths(self):
        for path in ("a.py", "src/x y/ü.png", "Module Editor/a.dll", "assets/Apollomon：Whispered.zip"):
            self.assertEqual(ua.safe_path(path), path)
        for path in ("", "/etc/x", "../x", "a/../b", "a//b", "a\\b", "C:/x", "c:x", "save/x", "SAVE/x", "modules/x",
                     "update/x", "logs/x", "save./x", "save /x", "a/.", "a\nb", None, 3):
            with self.subTest(path), self.assertRaises(ua.UpdateError):
                ua.safe_path(path)


class Undo(Case):
    def installed(self):
        self.game()
        self.assertTrue(ua._at_start())

    def test_an_update_that_never_runs_is_taken_back(self):
        self.installed()
        self.assertFalse(ua._at_start())
        fx.write_tree("save", {"Default/save_data_1.dat": b"spoilt"})
        self.assertFalse(ua._at_start())
        self.assertTrue(ua._at_start(), "the third start")
        self.assertGame(self.old)
        aside = [n for n in os.listdir("update") if n.startswith("save_from_")]
        self.assertEqual(fx.read_tree(ua.work(aside[0]))["Default/save_data_1.dat"], b"spoilt")
        self.assertEqual(ua.read_json(ua.work("failed.json"))["version"], "1.1.1")
        self.assertFalse(ua._at_start())

    def test_the_player_goes_back_and_keeps_the_saves(self):
        self.installed()
        ua.settle()
        self.assertEqual(ua.previous_version("1.1.1"), "1.1.0")
        fx.write_tree("save", {"Default/save_data_1.dat": b"older pets"})
        ua.ask_restore()
        self.assertTrue(ua._at_start())
        self.assertEqual(self.files(), {**self.old, "my notes.txt": b"mine"})
        self.assertEqual(fx.read_tree("save")["Default/save_data_1.dat"], b"older pets")
        self.assertFalse(os.path.exists(ua.work("failed.json")))
        self.assertEqual(ua.previous_version("1.1.0"), "")

    def test_power_cut_at_every_step_of_the_undo(self):
        cut = 0
        while True:
            self.installed()
            ua.write_json(ua.work("pending.json"), {"from": "1.1.0", "to": "1.1.1", "starts": ua.MAX_STARTS})
            done = False
            with power_cut(cut):
                try:
                    ua._at_start()
                    done = True
                except PowerCut:
                    pass
            self.assertTrue(os.path.isfile("main.py"), f"cut {cut}")
            for _ in range(2):
                ua._at_start()
            self.assertGame(self.old, f"cut {cut}")
            if done:
                break
            cut += 1
        self.assertGreater(cut, 15)


MAIN = '''import os, sys
sys.path.insert(0, "src")
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from core import update_apply
if __name__ == "__main__":
    update_apply.at_start()
    %s
    print("VERSION %s", sys.argv[1:], flush=True)
'''


class RealProcess(Case):
    """The restart itself, with a small game of its own."""

    def play(self, body_new=""):
        with open(os.path.join(REPO_ROOT, "src", "core", "update_apply.py"), "rb") as f:
            core = {"src/core/__init__.py": b"", "src/core/update_apply.py": f.read()}
        self.old = fx.read_tree(fx.make_build(os.path.join(self.root, "p_old"), "1.1.0",
                                              {"main.py": (MAIN % ("", "1.1.0")).encode(), **core}))
        self.new = fx.read_tree(fx.make_build(os.path.join(self.root, "p_new"), "1.1.1",
                                              {"main.py": (MAIN % (body_new, "1.1.1")).encode(), **core}))
        return self.game()

    def start(self, game):
        done = subprocess.run([sys.executable, "-B", os.path.join(game, "main.py"), "--x"], cwd=self.root,
                              capture_output=True, text=True, timeout=60)
        return done.stdout

    def test_restarts_into_the_new_version(self):
        game = self.play()
        out = self.start(game)
        self.assertIn("VERSION 1.1.1 ['--x']", out)
        self.assertNotIn("VERSION 1.1.0", out)

    def test_a_version_that_crashes_goes_back_by_itself(self):
        game = self.play("raise SystemExit('broken')")
        outs = [self.start(game) for _ in range(4)]
        self.assertTrue(any("VERSION 1.1.0" in out for out in outs), outs)
        self.assertIn("VERSION 1.1.0", outs[-1])


if __name__ == "__main__":
    unittest.main()
