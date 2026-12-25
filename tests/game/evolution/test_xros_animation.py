# -*- coding: utf-8 -*-
"""The DigiXros (ui.components.xros_animation, DEVICE: the owner's choice of
2026-12-01, utilities/claude/ui_rework/xros_mockups.py option 1), on the
DMXW's real temporary evolutions:

* the device's beats, each as long as its sound: the start 1.1 s, a friend
  0.4 s with a blip, the leader 0.5 s, the X 1.2 s, the reveal 5.4 s, at 30
  and 60 fps
* Flashy Effects on: the friends stay in a row behind, the leader hops in
  front, the forms stay under the X a moment; off, the device exactly: one
  friend at a time, the leader alone, the X alone
* two at once: two stacked bands, the X at 2x in each
* a Mode Change: no friends, no X or background in the module; the
  fallback: the silhouette twice (0.3 s a state) and a ring (Flashy only)
* the skip (A, B, START, a click or a tap): to the reveal, then the end;
  the X's sound is not played; a song still waiting comes in where it would
  be; the chooser and the battle pass the press on
* flash safety (tests/unit/training/test_flash_safety.py's rule: 4 x 4
  regions, at most six opposing brightness swings of 10% in any second)
* the Pi budget: nothing with per-pixel alpha drawn a frame; the X frames'
  own ground keyed out; the curtains under a quarter of the screen
* drawn at 1x and scaled whole: 480 is the 240 picture doubled; 320 x 240
  has it in the middle
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")

X4 = ("Shoutmon", "Shoutmon X4")
DECKER = ("Greymon (2010 Anime Version)", "DeckerGreymon")
X7 = ("OmniShoutmon", "Shoutmon X7")
TWO = (("Shoutmon", "Shoutmon X2"), ("Greymon (2010 Anime Version)", "MetalGreymon (2010 Anime Version)"))
MODE = ("Arresterdramon", "Arresterdramon: Superior Mode")
CASES = {"X4": (X4,), "DeckerGreymon": (DECKER,), "X7": (X7,), "two at once": TWO, "Mode Change": (MODE,)}

# ---------------------------------------------------------------- the flash rule
STEP, DARK, MOST = 0.1, 0.8, 6


def _linear(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = rgb[:3]
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def changes(series):
    """test_flash_safety.changes: the opposing changes of at least STEP whose
    darker side is under DARK."""
    out = []
    low = high = extreme = series[0]
    direction = 0
    for i, value in enumerate(series[1:], 1):
        if direction == 0:
            low, high = min(low, value), max(high, value)
            if high - low >= STEP and low < DARK:
                out.append(i)
                direction, extreme = (1 if value == high else -1), value
        elif direction > 0:
            if value > extreme:
                extreme = value
            elif extreme - value >= STEP and value < DARK:
                out.append(i)
                direction, extreme = -1, value
        else:
            if value < extreme:
                extreme = value
            elif value - extreme >= STEP and extreme < DARK:
                out.append(i)
                direction, extreme = 1, value
    return out


def worst_second(times, rate):
    best = 0
    for k, start in enumerate(times):
        best = max(best, sum(1 for t in times[k:] if t - start < rate))
    return best


@unittest.skipUnless(os.path.exists(os.path.join(MODULES, "DMXW", "module.json")), "modules/ is gitignored")
class XrosDevice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        config = self.gg.configuration
        config.disable_evolution_music = True
        config.flashy_animations = True
        config.frame_rate = 30

    def tearDown(self):
        config = self.gg.configuration
        config.disable_evolution_music = False
        config.flashy_animations = True
        config.frame_rate = 30

    # ------------------------------------------------------------ helpers
    def selections(self, *pairs, music=False):
        from models.game_pet import GamePet
        from utils.module_utils import get_module
        module = get_module("DMXW")
        out = []
        for leader, to in pairs:
            row = module.find_monster(leader)
            evo = next(e for e in row.get("temporary-evolution") or [] if e.get("to") == to)
            if not music:
                evo = {k: v for k, v in evo.items() if k != "music"}
            out.append((GamePet(dict(row, module="DMXW")), evo))
        return out

    def anim(self, *pairs, **kwargs):
        from ui.components.xros_animation import XrosAnimation
        return XrosAnimation(self.selections(*pairs), **kwargs)

    def shown_at(self, anim, seconds, size=(240, 240)):
        """What is on screen *seconds* in: {(cell, what, detail)} (the
        background left out)."""
        import pygame
        target = round(seconds * anim.fps)
        self.assertGreaterEqual(target, anim.frame, "time only runs forward")
        while anim.frame < target:
            anim.update()
        anim.draw(pygame.Surface(size))
        return {(c, what, detail) for c, what, detail in anim.shown
                if what not in ("background", "curtains", "ring")} | \
            {(c, what) for c, what, _d in anim.shown if what in ("curtains", "ring")}

    @staticmethod
    def kinds(shown, cell=0):
        return sorted(item[1] for item in shown if item[0] == cell)

    # ------------------------------------------------------------ the beats
    def test_the_beats_are_the_devices_sounds(self):
        for fps in (30, 60):
            self.gg.configuration.frame_rate = fps
            with self.subTest(fps=fps):
                del self.env.sounds[:]
                anim = self.anim(X4)
                self.assertEqual(anim.max_friends, 3)
                for name, frames, seconds in (("start", anim.t_friends, 1.1),
                                              ("friends", anim.t_pet - anim.t_friends, 3 * 0.4),
                                              ("leader", anim.t_anim - anim.t_pet, 0.5),
                                              ("X", anim.t_evolved - anim.t_anim, 1.2),
                                              ("reveal", anim.t_end - anim.t_evolved, 5.4)):
                    self.assertLessEqual(abs(frames / fps - seconds), 1.0 / fps, name)
                for k, at in enumerate(anim.friend_at):
                    self.assertLessEqual(abs(at - (1.1 + 0.4 * k)), 1.0 / fps)
                blips = []
                while not anim.finished:
                    before = len(self.env.sounds)
                    anim.update()
                    blips += [anim.frame / fps for s in self.env.sounds[before:] if s == "menu"]
                self.assertEqual(self.env.sounds, ["menu"] * 3 + ["xros_animation", "xros_evolution"])
                for at, heard in zip(anim.friend_at, blips):
                    self.assertAlmostEqual(at, heard, delta=1.0 / fps, msg="a friend arrives on its blip")
                self.assertAlmostEqual(anim.end_at, 1.1 + 1.2 + 0.5 + 1.2 + 5.4, delta=2.0 / fps)

    def test_flashy_effects_keep_the_team_on_screen(self):
        anim = self.anim(X4)
        friends = ["Ballistamon", "Dorulumon", "Starmons"]
        on = self.shown_at(anim, 1.4)
        self.assertEqual({item[2] for item in on if item[1] == "friend"}, {"Ballistamon"})
        on = self.shown_at(anim, anim.friend_at[2] + 0.3)
        self.assertEqual(sorted(item[2] for item in on if item[1] == "friend"), sorted(friends), "they stay")
        on = self.shown_at(anim, anim.lead_at + 0.3)
        self.assertIn((0, "leader", "Shoutmon"), on)
        self.assertEqual(self.kinds(on).count("friend"), 3)
        on = self.shown_at(anim, anim.x_at + 0.35)
        self.assertIn("x", self.kinds(on))
        self.assertIn("leader", self.kinds(on), "the forms stay under the X a moment")
        on = self.shown_at(anim, anim.x_at + 0.95)
        self.assertEqual(self.kinds(on), ["x"])
        on = self.shown_at(anim, anim.rev_at + 1.2)
        self.assertEqual(self.kinds(on), ["curtains", "form", "name"])
        self.assertIn((0, "form", "Shoutmon X4"), on)
        on = self.shown_at(anim, anim.rev_at + 3.2)
        self.assertEqual(self.kinds(on), ["form", "name"], "the curtains are open after 3 s")

    def test_flashy_effects_off_is_the_device(self):
        self.gg.configuration.flashy_animations = False
        anim = self.anim(X4)
        for k, name in enumerate(["Ballistamon", "Dorulumon", "Starmons"]):
            on = self.shown_at(anim, anim.friend_at[k] + 0.2)
            self.assertEqual(on, {(0, "friend", name)}, "one friend at a time")
        self.assertEqual(self.shown_at(anim, anim.lead_at + 0.2), {(0, "leader", "Shoutmon")}, "the leader alone")
        for t in (0.1, 0.5, 1.1):
            on = self.shown_at(anim, anim.x_at + t)
            self.assertEqual(self.kinds(on), ["x"], "the X alone")
        on = self.shown_at(anim, anim.rev_at + 0.1)
        self.assertEqual(self.kinds(on), ["curtains", "form"])
        # no wipe: the background is whole from the first frame
        import pygame
        first = self.anim(X4)
        first.draw(pygame.Surface((240, 240)))
        self.assertIn((0, "background", 192), first.shown)

    def test_the_background_wipes_in_with_flashy_effects(self):
        import pygame
        anim = self.anim(X4)
        rows = []
        while anim.frame < round(0.4 * anim.fps):
            anim.draw(pygame.Surface((240, 240)))
            rows.append(next((d for _c, w, d in anim.shown if w == "background"), 0))
            anim.update()
        self.assertEqual(rows, sorted(rows))
        self.assertTrue(all(r % 16 == 0 for r in rows), "16 px at a time")
        self.assertEqual(rows[-1], 192)

    def test_two_at_once_are_stacked_bands(self):
        anim = self.anim(*TWO)
        self.assertEqual([tuple(c.rect) for c in anim.cells], [(0, 0, 240, 120), (0, 120, 240, 120)])
        for form in anim.forms:
            self.assertEqual(len(form.x), 5)
            self.assertEqual(form.x[0].get_size(), (192, 96), "the X at 2x")
            self.assertEqual(form.to_hero.size, (48, 48), "the forms at 3x")
        on = self.shown_at(anim, anim.x_at + 0.95)
        self.assertEqual({(c, w) for c, w, *_ in on}, {(0, "x"), (1, "x")})
        on = self.shown_at(anim, anim.rev_at + 1.5)
        self.assertIn((0, "name", "Shoutmon X2"), on)
        self.assertIn((1, "name", "MetalGreymon (2010 Anime Version)"), on)
        # the friends' beats are the longest list's: a cell with fewer holds its last
        self.assertEqual(anim.max_friends, 1)

    def test_up_to_eight_at_once_fit_the_screen(self):
        import pygame
        for n in (3, 4, 5, 8):
            anim = self.anim(*([("Shoutmon", "Shoutmon X2")] * n))
            with self.subTest(n=n):
                self.assertEqual(len(anim.cells), n)
                screen = pygame.Rect(0, 0, 240, 240)
                for cell in anim.cells:
                    self.assertTrue(screen.contains(cell.panel.inflate(8, 8)))
                for a, b in zip(anim.cells, anim.cells[1:]):
                    self.assertFalse(a.panel.colliderect(b.panel))
                self.assertLess(sum(f.curtain.w * f.curtain.h for f in anim.forms), 240 * 240 / 4)
                while not anim.finished:
                    anim.update()
                    if anim.frame % 15 == 0:
                        anim.draw(pygame.Surface((240, 240)))

    def test_a_mode_change_has_its_fallback(self):
        anim = self.anim(MODE)
        form = anim.forms[0]
        self.assertEqual(form.kind, "Mode Change")
        self.assertEqual((form.friends, form.x, form.background), ([], [], None))
        self.assertEqual(anim.t_pet, anim.t_friends, "no friend beats")
        states = [(0.1, True), (0.4, False), (0.7, True), (1.0, False)]
        for t, lit in states:
            on = self.shown_at(anim, anim.x_at + t)
            self.assertEqual((0, "silhouette", "Arresterdramon") in on, lit, t)
        on = self.shown_at(anim, anim.rev_at + 0.5)
        self.assertEqual(self.kinds(on), ["curtains", "form"])
        self.assertEqual(form.x_colour, form.colour, "the curtains in the new form's colour")
        # the ring with Flashy Effects only
        anim = self.anim(MODE)
        self.assertIn((0, "ring"), self.shown_at(anim, anim.x_at + 0.8))
        self.gg.configuration.flashy_animations = False
        anim = self.anim(MODE)
        on = self.shown_at(anim, anim.x_at + 0.8)
        self.assertNotIn((0, "ring"), on)
        self.assertIn((0, "silhouette", "Arresterdramon"), on)

    # ------------------------------------------------------------ the Burst
    def burst(self, *levels):
        """An iC Agumon (version 3) taking its Burst forms, one a level."""
        from models.game_pet import GamePet
        from ui.components.xros_animation import XrosAnimation
        from utils.module_utils import get_module
        module = get_module("IC")
        row = module.find_monster("Agumon", 3)
        entries = [e for e in row.get("temporary-evolution") or [] if e.get("type") == "Burst"]
        out = []
        for level in levels:
            first = {1: 9, 2: 12, 3: 15}[level]          # the F-Burst: 15 blocks
            evo = next(e for e in entries if (e.get("air_signal") or [0])[0] == first)
            out.append((GamePet(dict(row, module="IC")), dict(evo, burst_level=level)))
        return XrosAnimation(out)

    def test_a_burst_is_the_devices_beat_on_its_own_sound(self):
        del self.env.sounds[:]
        anim = self.burst(2)
        self.assertTrue(anim.burst)
        fps = anim.fps
        for name, frames, seconds in (("background", anim.t_friends, 0.5),
                                      ("leader", anim.t_anim - anim.t_pet, 0.4),
                                      ("blink", anim.t_evolved - anim.t_anim, 1.2),
                                      ("the new form", anim.t_end - anim.t_evolved, 3.0)):
            self.assertLessEqual(abs(frames / fps - seconds), 1.0 / fps, name)
        self.assertAlmostEqual(anim.rev_at, 2.1, delta=1.0 / fps, msg="on burst_evolution's held tone")
        form = anim.forms[0]
        self.assertEqual((form.friends, form.x), ([], []), "no friends, no X")
        while not anim.finished:
            anim.update()
        self.assertEqual(self.env.sounds, [], "no xros sounds: the battle plays burst_evolution")

    def test_a_bursts_level_shows(self):
        for level in (1, 2, 3):
            anim = self.burst(level)
            form = anim.forms[0]
            self.assertEqual(form.kind, f"Burst Evolution {level}" if level < 3 else "Full Burst")
            seen = set()
            for t in range(0, 13):
                self.shown_at(anim, anim.x_at + t / 10)
                seen |= {d for c, what, d in anim.shown if what == "ring"}
            self.assertEqual(seen, set(range(level)), f"a ring a level ({level})")
            on = self.shown_at(anim, anim.rev_at + 1.5)
            self.assertIn((0, "name", form.to), on)

    def test_a_burst_blinks_out(self):
        anim = self.burst(1)
        for t, what in ((0.1, "leader"), (0.4, "silhouette"), (0.7, "leader"), (1.0, "silhouette")):
            self.assertIn(what, self.kinds(self.shown_at(anim, anim.x_at + t)), t)
        self.gg.configuration.flashy_animations = False
        anim = self.burst(1)
        self.assertEqual(self.kinds(self.shown_at(anim, anim.x_at + 0.4)), [], "the device: nothing")
        self.assertEqual(self.kinds(self.shown_at(anim, anim.x_at + 0.7)), ["leader"])

    def test_a_burst_is_flash_safe(self):
        import pygame
        self.gg.configuration.frame_rate = 60
        for lively in (True, False):
            self.gg.configuration.flashy_animations = lively
            anim = self.burst(2)
            surface = pygame.Surface((240, 240))
            series = [[] for _ in range(16)]
            while True:
                anim.draw(surface)
                small = pygame.transform.smoothscale(surface, (4, 4))
                for y in range(4):
                    for x in range(4):
                        series[y * 4 + x].append(luminance(small.get_at((x, y))))
                if anim.finished:
                    break
                anim.update()
            worst = max(worst_second(changes(s), 60) for s in series)
            with self.subTest(flashy=lively):
                self.assertLessEqual(worst, MOST)

    def test_a_mode_change_brings_no_friends_in(self):
        anim = self.anim(("OmniShoutmon", "Shoutmon X7: Superior Mode"))
        self.assertEqual(anim.forms[0].friends, [], "its `friend` is a requirement")
        self.assertEqual(anim.max_friends, 0)

    def test_the_x_is_the_modules_own_at_whole_scales_on_no_ground(self):
        import pygame
        anim = self.anim(X4)
        form = anim.forms[0]
        self.assertEqual(len(form.x), 5)
        self.assertEqual(form.x[0].get_size(), (192, 96), "cross1 (96 x 48) at 2x")
        key = form.x[0].get_colorkey()
        self.assertIsNotNone(key)
        ground = pygame.mask.from_threshold(form.x[0], key[:3], (1, 1, 1, 255))
        self.assertEqual(ground.count(), 192 * 96, "cross1's first frame is all white ground: keyed out")
        white = pygame.mask.from_threshold(form.x[4], (255, 255, 255), (8, 8, 8, 255))
        self.assertEqual(white.count(), 0, "no white left in the X")
        self.assertEqual(form.x_colour, (214, 0, 0), "the curtains in the X's red")

    def test_the_curtains_cover_under_a_quarter_of_the_screen(self):
        for label, pairs in CASES.items():
            anim = self.anim(*pairs)
            while anim.frame < anim.t_evolved + 1:
                anim.update()
            import pygame
            anim.draw(pygame.Surface((240, 240)))
            covered = sum(r.w * r.h for _c, w, r in anim.shown if w == "curtains")
            with self.subTest(label):
                self.assertGreater(covered, 0)
                self.assertLess(covered, 240 * 240 / 4)

    # ------------------------------------------------------------ the skip
    def test_a_press_skips_to_the_reveal_then_ends(self):
        for action in ("A", "B", "START", "LCLICK"):           # a tap reaches the game as LCLICK
            with self.subTest(action):
                del self.env.sounds[:]
                anim = self.anim(X4)
                anim.update()
                self.assertFalse(anim.handle_event(("LEFT", None)), "only the skip inputs")
                self.assertTrue(anim.handle_event((action, {"pos": (120, 120)} if "CLICK" in action else None)))
                self.assertEqual(anim.frame, anim.t_evolved)
                self.assertFalse(anim.finished)
                anim.update()
                self.assertNotIn("xros_animation", self.env.sounds, "the skipped sounds stay unplayed")
                self.assertEqual(self.env.sounds[-1:], ["xros_evolution"], "the reveal's sound")
                self.assertTrue(anim.handle_event((action, None)))
                self.assertTrue(anim.finished)

    def test_a_skip_brings_a_waiting_song_in_where_it_would_be(self):
        from ui.evolution import audio
        from ui.components.xros_animation import XrosAnimation
        self.gg.configuration.disable_evolution_music = False
        started = []
        with patch.object(audio, "song_offset", return_value=-2.0), \
                patch.object(audio, "start_music", lambda key, start=0.0, module=None: started.append((key, start))), \
                patch.object(audio, "fade_music") as fade:
            anim = XrosAnimation(self.selections(X4, music=True))
            self.assertEqual(anim.song, "xros_heart")
            anim.update()
            self.assertEqual(started, [], "it waits for its hit")
            anim.skip()
            self.assertEqual(len(started), 1)
            self.assertAlmostEqual(started[0][1], anim.rev_at - 2.0, places=3)
            anim.skip()
            fade.assert_called_once()
        self.assertTrue(anim.finished)

    def test_the_chooser_and_the_battle_pass_the_press_on(self):
        from battle.battle_encounter import BattleEncounter
        from scenes.connect_views.xros_view import XrosView
        anim = self.anim(X4)
        view = XrosView.__new__(XrosView)
        view.animation, view.selector, view.skip = anim, None, False
        self.assertTrue(view.handle_event(("A", None)))
        self.assertEqual(anim.frame, anim.t_evolved)
        anim = self.anim(X4)
        encounter = SimpleNamespace(phase="xros_anim", xros_animation=anim, _minigame=lambda: None)
        BattleEncounter.handle_event(encounter, ("LCLICK", {"pos": (10, 10)}))
        self.assertEqual(anim.frame, anim.t_evolved)
        BattleEncounter.handle_event(encounter, ("B", None))
        self.assertTrue(anim.finished)

    # ------------------------------------------------------------ safety and cost
    def test_flash_safety(self):
        """Every case, Flashy Effects on and off, sixty frames a second."""
        import pygame
        self.gg.configuration.frame_rate = 60
        for label, pairs in CASES.items():
            for lively in (True, False):
                self.gg.configuration.flashy_animations = lively
                anim = self.anim(*pairs)
                surface = pygame.Surface((240, 240))
                series = [[] for _ in range(16)]
                while True:
                    anim.draw(surface)
                    small = pygame.transform.smoothscale(surface, (4, 4))
                    for y in range(4):
                        for x in range(4):
                            series[y * 4 + x].append(luminance(small.get_at((x, y))))
                    if anim.finished:
                        break
                    anim.update()
                worst = max(worst_second(changes(s), 60) for s in series)
                with self.subTest(label, flashy=lively):
                    self.assertLessEqual(worst, MOST)

    def test_nothing_drawn_a_frame_has_per_pixel_alpha(self):
        import pygame
        for label, pairs in CASES.items():
            anim = self.anim(*pairs)
            pictures = [anim.base]
            for form in anim.forms:
                pictures += list(form.x)
                if form.background is not None:
                    pictures.append(form.background)
                heroes = [form.leader_hero, form.to_hero] + [h for d in form.friend_heroes for h in d.values()]
                for hero in heroes:
                    pictures += hero.frames
                if form.silhouette is not None:
                    pictures.append(form.silhouette)
            with self.subTest(label):
                for picture in pictures:
                    self.assertFalse(picture.get_flags() & pygame.SRCALPHA)
                    self.assertIsNone(picture.get_alpha())
                for form in anim.forms:
                    for picture in list(form.x) + form.to_hero.frames:
                        self.assertIsNotNone(picture.get_colorkey())
                        self.assertTrue(picture.get_flags() & (pygame.RLEACCEL | pygame.RLEACCELOK), "RLE")

    def test_it_is_drawn_at_1x_and_scaled_whole(self):
        import pygame
        for label in ("X4", "two at once"):
            small, big, wide = self.anim(*CASES[label]), self.anim(*CASES[label]), self.anim(*CASES[label])
            for anim in (small, big, wide):
                while anim.frame < anim.t_anim + 10:
                    anim.update()
            a, b, c = pygame.Surface((240, 240)), pygame.Surface((480, 480)), pygame.Surface((320, 240))
            small.draw(a)
            big.draw(b)
            wide.draw(c)
            with self.subTest(label):
                doubled = pygame.transform.scale(a, (480, 480))
                same = pygame.mask.from_threshold(b, (0, 0, 0), (1, 1, 1, 255), doubled, 1)
                self.assertEqual(same.count(), 480 * 480, "480: the 240 picture doubled")
                middle = c.subsurface((40, 0, 240, 240))
                same = pygame.mask.from_threshold(middle, (0, 0, 0), (1, 1, 1, 255), a, 1)
                self.assertEqual(same.count(), 240 * 240, "320 x 240: the 240 picture in the middle")
                self.assertEqual(tuple(c.get_at((5, 120)))[:3], (14, 14, 18))


if __name__ == "__main__":
    unittest.main()
