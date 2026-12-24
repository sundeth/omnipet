# -*- coding: utf-8 -*-
"""The Egg Selection's progress figures (utils.egg_rules, ui.components.egg_board):
Adventure shows for a module with an adventure journey and is left out for one
without (owner, 2026-12-23), the figures left centred in the head."""
import json
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")


def has(*names):
    return all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in names)


@unittest.skipUnless(has("DMC", "TAMA", "TWIN"), "modules/ is gitignored")
class EggProgress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def test_adventure_is_shown_only_where_there_is_one(self):
        from ui.components.egg_board import EggBoard
        from utils.egg_rules import EggRules
        self.env.reset()
        rules = EggRules()
        for name in sorted(self.env.rg.game_modules):
            path = os.path.join(MODULES, name, "battle.json")
            journeys = []
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    journeys = json.load(f).get("journeys", [])
            has_adventure = any(j.get("type", "adventure") == "adventure" for j in journeys)
            board = EggBoard.__new__(EggBoard)
            board.rules = rules
            page = {"art_loaded": False, "module": self.env.rg.game_modules[name], "name": name, "devices": []}
            board.load_art(page)
            words = [word for word, _value, _color in page["stats"]]
            with self.subTest(module=name):
                self.assertEqual("Adventure" in words, has_adventure)
                self.assertEqual(words[:3], ["Digidex", "Backgrounds", "Secrets"])


if __name__ == "__main__":
    unittest.main()
