"""The iC minigames' art in assets/ (owner, 2026-10-06): every file there at
its size, its black original kept in utilities/IC/originals/<game>/
(utilities/IC/make_*_sprites.py), and the coloured ones coloured.

Since the 2026-11-21 asset folders a game's art is assets/minigames/<game>/
(ic_minigame.picture), the "P GET!" panel's assets/minigames/ic/, and the
full screens assets/ui/combat/<name>.png (Combat_<Name>); the cursors
(shuffle_cursor, digi_whack_cursor, building_cursor) are drawn in code."""

import os
import unittest

from PIL import Image

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
ASSETS = os.path.join(REPO_ROOT, "assets")
ORIGINALS = os.path.join(REPO_ROOT, "utilities", "IC", "originals")

#: The games' art is at 2x since the minigame rework (93ab0fb9: the owner's
#: "iC game art at 2x"); the panel's at its 3 px a dot
SIZES = {
    "poop_dodge_sukamon.png": (192, 192),
    "poop_dodge_sukamon_throw.png": (192, 192),
    "poop_dodge_player.png": (42, 48),
    "shuffle_chuumon.png": (96, 96),
    "shuffle_bucket.png": (90, 96),
    os.path.join("minigames", "ic", "get.png"): (96, 96),
    os.path.join("minigames", "ic", "digits.png"): (129, 15),
}
#: A game's art folder by its files' prefix (assets/minigames/<game>/)
GAMES = ("poop_dodge", "shuffle", "building", "digi_whack", "digi_mash", "gotcha", "digi_press")
#: The full screens: Combat_<Name> -> assets/ui/combat/<file>
SCREENS = {"ShuffleTitle1": "shuffle_title1", "ShuffleTitle2": "shuffle_title2",
           "ShuffleSelect1": "shuffle_select1", "ShuffleSelect2": "shuffle_select2",
           "IC20Ready": "ic20_ready", "IC20Start": "ic20_start", "IC20Clear": "ic20_clear"}


def art(name):
    """assets/<path> of an iC minigame file named as its original is."""
    if os.sep in name:
        return os.path.join(ASSETS, name)
    game = next(g for g in GAMES if name.startswith(g))
    return os.path.join(ASSETS, "minigames", "building_smash" if game == "building" else game, name)


def screen(name):
    return os.path.join(ASSETS, "ui", "combat", SCREENS[name] + ".png")


class ArtTests(unittest.TestCase):
    def test_every_file_is_there_at_its_size(self):
        for name, size in SIZES.items():
            with self.subTest(name=name):
                self.assertEqual(Image.open(art(name)).size, size)

    def test_the_new_games_keep_their_originals(self):
        for name in SIZES:
            game = ("poop_dodge" if name.startswith("poop_dodge") else
                    "shuffle" if name.startswith("shuffle") else None)
            if game:
                with self.subTest(name=name):
                    self.assertTrue(os.path.exists(os.path.join(ORIGINALS, game, name)))

    def test_the_shuffle_art_is_coloured(self):
        screens = [screen(n) for n in ("ShuffleTitle1", "ShuffleTitle2", "ShuffleSelect1", "ShuffleSelect2")]
        for path in [art("shuffle_chuumon.png"), art("shuffle_bucket.png")] + screens:
            with self.subTest(name=path):
                image = Image.open(path).convert("RGBA")
                used = {c for _, c in image.getcolors(100000) if c[3]}
                self.assertGreater(len(used), 2)
                self.assertNotEqual(used, {(0, 0, 0, 255)})

    def test_the_screens_live_in_ui_only(self):
        """The full-screen screens are the animated sprite's (assets/ui/combat),
        not loose art in assets/ or a minigame's folder."""
        for name in ("shuffle_title_1", "shuffle_title_2", "shuffle_select_1", "shuffle_select_2",
                     "ic20_ready", "ic20_start", "ic20_clear"):
            self.assertFalse(os.path.exists(os.path.join(ASSETS, f"{name}.png")), name)
            self.assertFalse(os.path.exists(os.path.join(ASSETS, "minigames", "shuffle", f"{name}.png")), name)
        for name in SCREENS:
            image = Image.open(screen(name))
            self.assertEqual(image.size, (240, 240), name)

    def test_my_colours_are_the_games(self):
        """utilities/IC/game_palette.py: the colours of the combat screens."""
        import sys
        sys.path.insert(0, os.path.join(REPO_ROOT, "utilities", "IC"))
        import game_palette
        names = ["shuffle_bucket.png", "poop_dodge_sukamon.png", "poop_dodge_sukamon_throw.png",
                 "building_1.png", "building_2.png", "building_3.png", "building_explosion_1.png",
                 "building_explosion_2.png", "digi_whack_hole.png", "digi_whack_peek.png",
                 "digi_whack_out.png", "digi_whack_hit.png",
                 "digi_mash_digits.png", "digi_mash_puwamon.png", "digi_mash_falcomon.png",
                 "digi_mash_peckmon.png", "digi_mash_chirinmon.png", "digi_mash_metalgarurumon.png",
                 "gotcha_chuumon.png", "gotcha_trap.png", "gotcha_arrow.png"]
        names += [f"digi_press_{part}.png" for part in
                  ("housing", "head", "shaft", "skull_1", "skull_1_flat", "skull_2", "skull_2_flat",
                   "botamon", "botamon_flat")]
        paths = [art(name) for name in names] + [screen(n) for n in SCREENS]
        for path in paths:
            name = os.path.relpath(path, ASSETS)
            with self.subTest(name=name):
                image = Image.open(path).convert("RGBA")
                colours = {"#%02x%02x%02x" % c[:3] for _, c in image.getcolors(100000) if c[3]}
                game_palette.check(colours, name)

    def test_the_peeking_chuumon_is_an_original_only(self):
        self.assertFalse(os.path.exists(os.path.join(ASSETS, "shuffle_bucket_chuumon.png")))
        self.assertFalse(os.path.exists(art("shuffle_bucket_chuumon.png")))
        self.assertTrue(os.path.exists(os.path.join(ORIGINALS, "shuffle", "shuffle_bucket_chuumon.png")))

    def test_the_ic_sounds_are_registered(self):
        """utilities/IC/make_ic_sounds.py: its sounds for the game; since
        2026-11-11 the iC's key chirp too (it was the Digimon Database's
        only), and the shot, for the iC's minigames (owner: "use IC sounds
        for all IC minigames"); the Twin's two (utilities/TWIN/
        make_twin_sounds.py)."""
        import ast
        source = open(os.path.join(REPO_ROOT, "src", "models", "game_sound.py"), encoding="utf-8").read()
        labels = {}
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Dict) and node.keys and all(isinstance(k, ast.Constant) for k in node.keys):
                labels.update({k.value: v.value for k, v in zip(node.keys, node.values)
                               if isinstance(v, ast.Constant)})
        expected = {24: "ic_shuffle", 25: "ic_fail", 26: "ic_success",
                    27: "ic_building_break", 28: "ic_poop_start", 29: "ic_poop_stage",
                    30: "ic20_ready", 31: "ic20_start", 32: "ic_press",
                    36: "twin_call", 37: "twin_shot", 38: "ic_menu", 39: "ic_shot", 40: "ic_crit",
                    41: "twin_shot2", 42: "twin_ready", 43: "twin_press", 44: "twin_charged",
                    45: "twin_happy", 46: "twin_lose", 47: "dmm_ready", 48: "dmm_press",
                    49: "dmm_happy", 50: "dmm_lose", 51: "dmm_shot", 52: "dmm_shot2", 53: "dmm_crit"}
        for number, label in expected.items():
            self.assertEqual(labels.get(number), label)
            self.assertTrue(os.path.exists(os.path.join(ASSETS, "dmc_sounds", f"{number}.wav")))

    def test_the_device_sounds_are_near_the_games_loudness(self):
        """Owner, round 14 (RPM): "some sounds are not as loud as the base
        game ones". The game's own are full-scale squares (0 dB over their
        sounding part); the devices' sat 7-19 dB under. Now the synthesized
        ones within about 7 dB (a sound of short pulses measures lower, its
        gaps counted), those lifted from recordings (the Twin's shots, READY,
        charge ending, happy and lose; the Mini's) within 9: their lines
        beat, peaking over their level."""
        import wave
        import numpy as np
        lifted = (37, 41, 42, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53)
        for number in list(range(24, 33)) + list(range(36, 54)):
            with wave.open(os.path.join(ASSETS, "dmc_sounds", f"{number}.wav")) as w:
                rate = w.getframerate()
                x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float) / 32768
            hop = rate // 100
            frames = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2)) for i in range(0, len(x) - hop, hop)])
            level = 20 * np.log10(np.mean(frames[frames > 0.1 * frames.max()]))
            if 33 <= number <= 35:
                continue                                  # the card sounds: the shop's, not a device's
            floor = -9.0 if number in lifted else -7.0
            self.assertGreater(level, floor, number)

    def test_the_ic_games_sound_the_ic_not_the_game(self):
        """Owner, 2026-11-11: "shuffle still plays non ic ready", "building
        smash also plays non ic sounds": their keys, shot and SELECT! are the
        iC's own."""
        for name in ("building_smash", "digi_whack", "gotcha", "shuffle", "digi_press"):
            with open(os.path.join(REPO_ROOT, "src", "training", name + ".py"), encoding="utf-8") as fh:
                source = fh.read()
            for game_sound in ('"menu"', '"attack"', '"attack_hit"', '"training_ready"'):
                self.assertNotIn(game_sound, source, name)
        with open(os.path.join(REPO_ROOT, "src", "training", "shuffle.py"), encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("SELECT_SOUND = READY_20X_SOUND", source)
        self.assertIn("SELECT_END_SOUND = START_20X_SOUND", source)
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "utilities", "IC", "sounds", "ic_menu.wav")))

    def test_rpms_presses_chirp_as_the_ic_does(self):
        """Owner, round 13: "IC menu pressed for the mini game could also use
        the same sound as the IC"."""
        with open(os.path.join(REPO_ROOT, "src", "ui", "minigames", "rpm.py"), encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotIn('play("menu")', source)
        self.assertIn('play("ic_menu")', source)

    def test_building_smashs_shot_is_the_normal_attack(self):
        """Owner, round 13: "crits are using standard sound and vice versa":
        the pulse run (Building Smash's shot on the device) is the normal
        attack, ic_shot; the twelve-note run is the critical."""
        with open(os.path.join(REPO_ROOT, "src", "training", "building_smash.py"), encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("play(SHOT_SOUND)", source)
        self.assertNotIn("CRIT_SOUND", source)
        import sys
        sys.path.insert(0, os.path.join(REPO_ROOT, "utilities", "IC"))
        try:
            import make_ic_sounds as ic
        finally:
            sys.path.pop(0)
        made = ic.sounds()
        self.assertEqual(len(made["ic_shot"]), 30)          # 15 C6 pulses, 14 falling, the held A4
        self.assertEqual(len(made["ic_crit"]), 12)          # the twelve held notes

    def test_the_purse_is_gone(self):
        self.assertFalse(os.path.exists(os.path.join(ASSETS, "ic_purse.png")))


if __name__ == "__main__":
    unittest.main()
