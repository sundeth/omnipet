"""File names in git have the case the game asks for.

Windows opens assets/items/Protein.png as protein.png; Android, the GamePi and
Batocera do not. Files renamed to lower case on disk kept their old names in
git (core.ignorecase), so every 1.1.0 package had Food and Vitamin without
their pictures and no tutorial module, and nothing on Windows showed it
(2026-12-25).
"""
import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "support"))
from paths import ROOT  # noqa: E402

#: "assets/..." written out in the code (one with a {placeholder} is not)
LITERAL = re.compile(r"""["'](assets/[^"'{}*%\n]+)["']""")


def tracked():
    try:
        out = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files"], cwd=ROOT,
                             capture_output=True, encoding="utf-8")
    except OSError:
        return []
    return out.stdout.splitlines() if out.returncode == 0 else []


class FileNameCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.files = tracked()
        if not cls.files:
            raise unittest.SkipTest("not a git checkout")
        cls._listed = {}

    def on_disk(self, path):
        """*path* as the disk spells it, or None when it is not there."""
        folder, spelled = ROOT, []
        for part in path.split("/"):
            if folder not in self._listed:
                self._listed[folder] = {n.lower(): n for n in os.listdir(folder)}
            name = self._listed[folder].get(part.lower())
            if name is None:
                return None
            spelled.append(name)
            folder = os.path.join(folder, name)
        return "/".join(spelled)

    def test_git_and_the_disk_agree(self):
        wrong = [f"{f} is {real} on disk" for f in self.files
                 for real in [self.on_disk(f)] if real not in (None, f)]
        self.assertEqual(wrong, [], "git mv them (packages take git's names)")

    def test_paths_in_the_code_match_the_files(self):
        known = set(self.files)
        for f in self.files:
            while "/" in f:
                f = f.rsplit("/", 1)[0]
                known.add(f)
        by_lower = {k.lower(): k for k in known}
        wrong = []
        for f in self.files:
            if not (f.startswith("src/") and f.endswith(".py")) or not os.path.isfile(os.path.join(ROOT, f)):
                continue
            with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
                for path in LITERAL.findall(fh.read()):
                    real = by_lower.get(path.rstrip("/").lower())
                    if real is not None and real != path.rstrip("/"):
                        wrong.append(f"{f}: {path} is {real}")
        self.assertEqual(wrong, [])

    def test_the_base_items_have_their_pictures(self):
        for name in ("assets/items/protein.png", "assets/items/vitamin.png",
                     "assets/tutorial/module.json"):
            self.assertIn(name, self.files)


if __name__ == "__main__":
    unittest.main()
