# -*- coding: utf-8 -*-
"""MOD-18 (tests/release/module_files.py) on the Event's art.

A module's animations/ folder holds the DigiXros frames named in its JSON
and the Event Communication view's art, which the code asks for by name:
event_access, event_ok, event_food, event_train and event_special_egg (each
alone or in frames _1.._5), and event_drop_<sprite> / event_hit_<sprite>
for a Random Feed item, whose sprite the module's item.json names.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "release"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "support"))

import module_files  # noqa: E402


class EventArt(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="module_files_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        with open(os.path.join(self.dir, "module.json"), "w", encoding="utf-8") as fh:
            json.dump({"name": "TEST", "event_communication": True}, fh)
        with open(os.path.join(self.dir, "item.json"), "w", encoding="utf-8") as fh:
            json.dump({"item": [{"id": "Timer", "name": "Timer", "sprite_name": "Timer"}]}, fh)
        os.makedirs(os.path.join(self.dir, "animations"))

    def touch(self, name):
        open(os.path.join(self.dir, "animations", name), "wb").close()

    def errors(self):
        return {path for level, path, _ in module_files.check_module(self.dir) if level == "error"}

    def test_the_views_own_names_are_read(self):
        for name in ("event_access.png", "event_ok.png", "event_food_1.png", "event_food_3.png",
                     "event_train_2.png", "event_special_egg_1.png", "event_special_egg_2.png"):
            self.touch(name)
        self.assertEqual(self.errors(), set())

    def test_feed_art_names_an_item_sprite(self):
        self.touch("event_drop_Timer_1.png")
        self.touch("event_hit_Timer.png")
        self.touch("event_drop_Ghost_1.png")
        self.touch("event_cake.png")
        self.assertEqual(self.errors(), {"animations/event_drop_Ghost_1.png",
                                         "animations/event_cake.png"})


if __name__ == "__main__":
    unittest.main()
