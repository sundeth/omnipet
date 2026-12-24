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


class Overrides(unittest.TestCase):
    """overrides/: the module's own basic art (utils.art_overrides), asked for
    by kind, device, format and frame; nothing else belongs there."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="module_files_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        with open(os.path.join(self.dir, "module.json"), "w", encoding="utf-8") as fh:
            json.dump({"name": "TEST"}, fh)
        os.makedirs(os.path.join(self.dir, "overrides"))

    def test_kind_device_and_format_names(self):
        for name in ("food_1.png", "vitamin_3.png", "food_d2_4.png", "vitamin_d4_dot_1.png", "food_hd_2.png",
                     "meat_1.png", "food_d_1.png", "food_v2_1.png", "food_anim.png", "food.png", "food_5.png",
                     "dead_1.png", "dead_dot_1.png", "dead_2.png", "jumbo_poop_dot_2.png",
                     "injury_d1_dot_2.png", "sick_3.png", "cheer_2.png", "poop_jumbo_1.png"):
            open(os.path.join(self.dir, "overrides", name), "wb").close()
        errors = {path for level, path, _ in module_files.check_module(self.dir) if level == "error"}
        self.assertEqual(errors, {"overrides/meat_1.png", "overrides/food_d_1.png", "overrides/food_v2_1.png", "overrides/food_anim.png",
                                  "overrides/food.png", "overrides/food_5.png", "overrides/dead_2.png",
                                  "overrides/sick_3.png", "overrides/poop_jumbo_1.png"})

    def test_kinds_are_the_games(self):
        sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "src"))
        from utils import art_overrides
        self.assertEqual(module_files.OVERRIDE_KINDS, art_overrides.KIND_FRAMES)


class Music(unittest.TestCase):
    """music/: the module's songs, played before the game's of the same name
    (ui/evolution/audio.song); a song nothing names and that replaces no
    game song is never played."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="module_files_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        with open(os.path.join(self.dir, "module.json"), "w", encoding="utf-8") as fh:
            json.dump({"name": "TEST", "evolution_music": "own_theme"}, fh)
        os.makedirs(os.path.join(self.dir, "music"))

    def test_named_or_replacing_a_game_song(self):
        game = sorted(module_files.game_songs())
        if not game:
            self.skipTest("the game's assets/music/ is not here")
        for name in ("own_theme.ogg", game[0] + ".wav", "stray.ogg", "notes.txt"):
            open(os.path.join(self.dir, "music", name), "wb").close()
        errors = {path for level, path, _ in module_files.check_module(self.dir) if level == "error"}
        self.assertEqual(errors, {"music/stray.ogg", "music/notes.txt"})


class Documentation(unittest.TestCase):
    """documentation/: the Module Editor's generated pages and the pictures
    they show (owner, 2026-11-24: "the docs stay in the module"), nothing
    else; DOC-01 (build_checks.documentation_age) for how old they are."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="module_files_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.docs = os.path.join(self.dir, "documentation")
        os.makedirs(os.path.join(self.docs, "assets"))
        self.write("module.json", json.dumps({"name": "TEST"}))
        for page in module_files.DOC_PAGES:
            self.write(f"documentation/{page}", "<html></html>")
        self.write("documentation/module.css", "")
        self.write("documentation/logo.png", "")
        self.write("documentation/charts.html", '<img src="assets/Agumon.png"><img src="assets/Tom&#39;s_Mon.png">')
        for name in ("Agumon", "Tom's_Mon", "missing"):
            self.write(f"documentation/assets/{name}.png", "")

    def write(self, rel, text):
        with open(os.path.join(self.dir, rel), "w", encoding="utf-8") as fh:
            fh.write(text)

    def errors(self):
        return {path for level, path, _ in module_files.check_module(self.dir) if level == "error"}

    def test_the_editors_output(self):
        self.assertEqual(self.errors(), set())

    def test_anything_else(self):
        os.makedirs(os.path.join(self.docs, "img"))
        os.makedirs(os.path.join(self.docs, "backup"))
        for rel in ("extra.html", "notes.md", "assets/Old_Name.png", "assets/sheet.gif"):
            self.write(f"documentation/{rel}", "")
        self.assertEqual(self.errors(), {
            "documentation/extra.html", "documentation/notes.md", "documentation/img/", "documentation/backup/",
            "documentation/assets/Old_Name.png", "documentation/assets/sheet.gif"})

    def test_the_pages_are_the_editors(self):
        template = r"E:/Omnipet Module Editor/OmnipetModuleEditor/template"
        if not os.path.isdir(template):
            self.skipTest("the Module Editor is not here")
        self.assertEqual(module_files.DOC_PAGES, {n for n in os.listdir(template) if n.endswith(".html")})

    def test_its_age(self):
        from build_checks import documentation_age
        data = os.path.join(self.dir, "module.json")
        pages = [os.path.join(self.docs, p) for p in module_files.DOC_PAGES]
        for path in pages:
            os.utime(path, (2000, 2000))
        os.utime(data, (1000, 1000))
        self.assertEqual(documentation_age(self.dir), "")
        os.utime(pages[0], (500, 500))          # a run that stopped half way
        self.assertIn("older than module.json", documentation_age(self.dir))
        os.remove(pages[0])
        self.assertIn("lacks " + os.path.basename(pages[0]), documentation_age(self.dir))
        shutil.rmtree(self.docs)
        self.assertIn("no generated documentation", documentation_age(self.dir))


class Props(unittest.TestCase):
    """props/: the device's care props (the Care scene, ui.spa_art.props_for):
    props.json and a frame for each place it gives a prop its poses name."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="module_files_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        with open(os.path.join(self.dir, "module.json"), "w", encoding="utf-8") as fh:
            json.dump({"name": "TEST"}, fh)
        os.makedirs(os.path.join(self.dir, "props"))
        with open(os.path.join(self.dir, "props", "props.json"), "w", encoding="utf-8") as fh:
            json.dump({"format": 1, "poses": {"bath": "shower", "petted": "hand"},
                       "place": {"Blob": {"bath": [[0, 0]] * 4, "petted": [[1, 2], [1, 2]]}}}, fh)

    def test_the_frames_props_json_asks_for(self):
        for name in ("shower_1.png", "shower_4.png", "shower_dot_2.png", "hand_2.png", "hand_dot_1.png",
                     "shower_5.png", "hand_3.png", "syringe_1.png", "shower.png"):
            open(os.path.join(self.dir, "props", name), "wb").close()
        errors = {path for level, path, _ in module_files.check_module(self.dir) if level == "error"}
        self.assertEqual(errors, {"props/shower_5.png", "props/hand_3.png", "props/syringe_1.png",
                                  "props/shower.png"})


if __name__ == "__main__":
    unittest.main()
