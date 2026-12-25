# -*- coding: utf-8 -*-
"""The `_kun` devices' evolution, the egg of light (ui.evolution.kun_egg
through the evolution cutscene's kind "kun"; owner, 2026-12-18: "make a new
animation more in line with the others with 2 variations for the
angel/demon" and "it should be applied to all including the egg hatch"),
on the DinoKun, and its hatching, the device's own burst in the dark
(ui.evolution.kun_burst; owner, 2026-12-19: "can we replace the hatch
animation with an analogous to the real device?"):

* every form change of a `_kun` pet is the egg, its hatching the burst (the
  egg where the module has no drawings of it); the route's cutscene picks the
  variant (the module's routes into Angekun choose "holy", into the
  Devikun "demon"); another module's evolutions and hatchings are
  untouched
* the beats of each variant, the burst on a bar line of the evolution music
  (4.25 s; the endings 7.25 s), the evolution music (none for a hatching:
  the device's jingle on its card), the labels
* what each beat draws: the old form, the egg closing, leaning, cracking,
  its pieces flying, the new form a row of dots at a time (the Demon's from
  the bottom), the card; the Angel's beams, feathers and halo, the Demon's
  smoke and eyes, the hatching egg's own frames
* the burst: the device's drawings in their order, dark to the screen's
  edges, the newborn's art where its outline was, the light once; nothing of
  one drawing left under the next, and no green scene anywhere (owner,
  2026-12-20: "some 'ghosting' effect and the green gives an lcd look")
* every route of the module plays at 240 and 480, the egg round both forms
  and under a quarter of the screen
* the scene: a press skips to the card, another ends it, back to the game
* flash safety (test_flash_safety.py's rule) for each variant; no per-pixel
  alpha in its pictures
"""
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
MODULES = os.path.join(REPO_ROOT, "modules")

from test_xros_animation import MOST, changes, luminance, worst_second  # noqa: E402

TEEN = ("Gabukun", "Gaokun")
HATCH = ("DinoKun Egg", "Babykun")
ANGEL = ("Tricerakun", "Angekun")
DEMON = ("Rexkun", "Devikun")
CASES = {"": TEEN, "burst": HATCH, "hatch": HATCH, "angel": ANGEL, "demon": DEMON}


def has(*names):
    return all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in names)


@unittest.skipUnless(has("DINOKUN", "DMC"), "modules/ is gitignored")
class KunEgg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg

    def tearDown(self):
        self.rg.evolution_shows = []

    # ------------------------------------------------------------ helpers
    def record(self, first, second, module="DINOKUN"):
        """The record the game queues for *first* > *second*: a hatching
        from an egg, else the module's route between them (its cutscene),
        the pet already changed in the party."""
        from models.game_pet import GamePet
        from utils import evolution_shows
        mod = self.rg.game_modules[module]
        row = mod.find_monster(second) or {}
        self.gg.pet_list = [GamePet(dict(row, module=module))]
        if int((mod.find_monster(first) or {}).get("stage", 1)) == 0:
            kind, style, music = "hatch", "", ""
        else:
            route = evolution_shows.route_between(mod, first, second)
            kind, style, music = evolution_shows.route_show(route, "evolution", module)
        return evolution_shows.record(kind, module, first, second, row.get("stage", 3), style=style, music=music)

    def show(self, first, second, module="DINOKUN"):
        from ui.evolution.shows import build
        return build(self.record(first, second, module))

    def cut(self, case=TEEN, variant=None):
        """*variant* "hatch": the hatching of a module with no drawings of
        its device's (the egg of light)."""
        from ui import spa_art
        from ui.evolution.cutscene import EvolutionCutscene
        if variant == "hatch":
            with patch.object(spa_art, "hatching_screens", lambda module: None):
                return EvolutionCutscene(self.show(*case), seed=3)
        return EvolutionCutscene(self.show(*case), seed=3)

    @staticmethod
    def at(cut, seconds, size=(240, 240)):
        """What the show drew *seconds* in: {what: detail} (the last of each)."""
        import pygame
        cut.t = cut.clock = seconds
        cut.draw(pygame.Surface(size))
        return dict(cut.mini.shown)

    @staticmethod
    def during(cut, beat, p):
        return cut.starts[beat] + cut.lengths[beat] * p

    # ------------------------------------------------------------ the hook
    def test_every_form_change_and_the_hatch_is_the_egg(self):
        for variant, case in CASES.items():
            with self.subTest(case=case):
                show = self.cut(case, variant).show
                self.assertEqual((show.kind, show.style), ("kun", variant))
        self.assertEqual(self.show("Mochikun", "Shizukun").style, "")

    def test_the_endings_are_told_by_the_module_routes(self):
        """The routes into the Angel name the cutscene "holy" and into the
        Demon "demon" (modules/DINOKUN/monster.json, build_module.py ENDING);
        a style the egg has no variant for plays the plain one."""
        from ui.evolution.shows import kun_variant
        module = self.rg.game_modules["DINOKUN"]
        for adult in ("Rexkun", "Brontokun", "Tricerakun"):
            routes = {r["to"]: (r.get("cutscene"), r.get("music")) for r in module.find_monster(adult)["evolve"]}
            self.assertEqual(routes, {"Angekun": ("holy", "kun_angel"), "Devikun": ("demon", "kun_demon")})
        self.assertEqual([kun_variant("evolution", s) for s in ("", "holy", "demon", "dark", "night", "death")],
                         ["", "angel", "demon", "demon", "", ""])
        self.assertEqual(kun_variant("hatch", "holy"), "hatch")
        self.assertEqual(kun_variant("hatch", "holy", module), "burst")
        self.assertEqual(kun_variant("hatch", "", self.rg.game_modules["DMC"]), "hatch")

    def test_other_modules_are_untouched(self):
        from ui.evolution.shows import build
        from utils import evolution_shows
        self.assertEqual(self.show("Koromon", "Agumon", module="DMC").kind, "evolution")
        egg = build(evolution_shows.record("hatch", "DMC", "DmC Ver 1", "Botamon", 1))
        self.assertEqual(egg.kind, "hatch")

    # ------------------------------------------------------------ the storyboards
    def test_the_beats_and_the_music(self):
        # The module's own songs (modules/DINOKUN/music, tools/build_music.py):
        # module.json `evolution_music`, the ending routes' `music`
        expect = {
            "": (["enter", "focus", "gather", "shell", "rock", "crack", "burst", "fill", "name", "exit"],
                 "Evolution", 4.25, "kun_evolution"),
            "angel": (["enter", "focus", "gather", "shell", "rise", "rock", "crack", "burst", "fill", "name",
                       "exit"], "Holy Evolution", 7.25, "kun_angel"),
            "demon": (["enter", "focus", "gather", "shell", "gloom", "rock", "crack", "burst", "fill", "name",
                       "exit"], "Dark Evolution", 7.25, "kun_demon"),
            "hatch": (["enter", "focus", "rock", "crack", "burst", "fill", "name", "exit"], "Hatched", None, ""),
            "burst": (["enter", "spark", "blaze", "close", "grow", "born", "name", "exit"], "Hatched", None, ""),
        }
        from ui.evolution import audio
        for variant, (beats, label, burst, song) in expect.items():
            with self.subTest(variant=variant):
                cut = self.cut(CASES[variant], variant)
                self.assertEqual([b for b, _l in cut.board.beats], beats)
                self.assertEqual(cut.board.label, label)
                self.assertNotIn("white", cut.starts, "no white-out")
                self.assertEqual(cut.prelude_end, 0, "no main screen prelude")
                if burst is not None:
                    # On a bar line of its song (120 bpm: the evolution's bars
                    # from 0.25 s, the endings' from 1.25 s), which starts
                    # with the show
                    self.assertAlmostEqual(cut.starts["burst"], burst, places=6)
                    self.assertEqual(cut.song, song)
                    entry = audio.song(song, "DINOKUN")
                    self.assertTrue(entry and entry["file"].replace("\\", "/").endswith(
                        f"modules/DINOKUN/music/{song}.ogg"), entry)
                    self.assertEqual((cut._music_at, cut._music_from), (0.0, 0.0), "from its top, with the show")
                    # its beats on the music's: the evolution's on eighth
                    # notes (0.25 s), the endings' on beats (0.5 s)
                    grid = 0.25 if variant == "" else 0.5
                    for beat in [b for b, _l in cut.board.beats if b not in ("enter", "focus")]:
                        at = (cut.starts[beat] - 0.25) / grid
                        self.assertAlmostEqual(at, round(at), places=6, msg=beat)
                    sounds = [sound for _t, sound in cut.cues]
                    self.assertIn("digitama", sounds)
                    self.assertNotIn("evolution", sounds, "the music, not the jingle")
                else:
                    self.assertEqual(cut.song, "", "a hatching has no music")
                    self.assertEqual(cut.cues[-1], (cut.starts["name"], "evolution"), "the jingle on its card")
        self.assertLess(self.cut(TEEN).total, 8.0)
        self.assertLess(self.cut(ANGEL).total, 12.0)

    def test_music_off_plays_the_jingle(self):
        from ui.evolution import audio
        with patch.object(audio, "evolution_music_on", lambda: False):
            cut = self.cut(TEEN)
        self.assertEqual(cut.song, "")
        self.assertIn((cut.starts["name"], "evolution"), cut.cues)

    # ------------------------------------------------------------ the drawing
    def test_the_evolution_beat_by_beat(self):
        cut = self.cut(TEEN)
        d = self.during
        focus = self.at(cut, d(cut, "focus", 0.6))
        self.assertEqual(focus.get("form"), "Gabukun")
        self.assertIn("ring", focus)
        gather = [self.at(cut, d(cut, "gather", p)).get("motes", 0) for p in (0.2, 0.6, 0.99)]
        self.assertEqual(gather, sorted(gather), "the dots land one after another")
        shell = self.at(cut, d(cut, "shell", 0.9))
        self.assertIn("egg", shell)
        leans = {self.at(cut, d(cut, "rock", p / 40))["egg"][0] for p in range(40)}
        self.assertTrue({-1, 1} <= leans and {-2, 2} <= leans, leans)
        cracks = [self.at(cut, d(cut, "crack", p)).get("crack", 0) for p in (0.1, 0.4, 0.9)]
        self.assertEqual(cracks, sorted(cracks))
        self.assertGreater(cracks[0], 0)
        self.assertEqual(cracks[-1], len(cut.mini.crack))
        burst = self.at(cut, d(cut, "burst", 0.3))
        self.assertGreater(burst.get("pieces", 0), 3, "the cap, the halves and chips fly")
        self.assertEqual(burst.get("fill"), 0, "the new form in light")
        rows = [self.at(cut, d(cut, "fill", p)).get("fill", 0) for p in (0.1, 0.5, 0.9)]
        self.assertEqual(rows, sorted(rows))
        self.assertGreater(rows[0], 0)
        name = self.at(cut, d(cut, "name", 0.5))
        self.assertEqual((name.get("form"), name.get("name")), ("Gaokun", "Gaokun"))

    def test_the_demon_rises_from_below(self):
        import pygame
        cut = self.cut(DEMON)
        d = self.during
        gloom = self.at(cut, d(cut, "gloom", 0.8))
        self.assertIn("smoke", gloom)
        self.assertIn("eyes", gloom)
        surface = pygame.Surface((240, 240))
        cut.t = cut.clock = d(cut, "fill", 0.3)
        cut.draw(surface)
        new = cut.mini.new
        x, y = cut.mini.new_pos
        # Its feet in colour, its head still in the dark violet light
        foot = [surface.get_at((x + i, y + new.size[1] - 2))[:3] for i in range(new.size[0])]
        head = [surface.get_at((x + i, y + 2 * cut.mini.scale))[:3] for i in range(new.size[0])]
        self.assertNotIn(cut.mini.glow, foot)
        self.assertIn(cut.mini.glow, head)

    def test_the_angel_rises_into_the_light_and_floats_down(self):
        cut = self.cut(ANGEL)
        d = self.during
        rise = self.at(cut, d(cut, "rise", 0.9))
        self.assertTrue({"beams", "feathers", "halo"} <= set(rise), rise)
        self.assertGreater(cut.mini._lift(cut), 0)
        self.at(cut, d(cut, "fill", 0.05))
        high = cut.mini._lift(cut)
        self.at(cut, d(cut, "fill", 0.99))
        self.assertLess(cut.mini._lift(cut), high)
        self.at(cut, d(cut, "name", 0.2))
        self.assertEqual(cut.mini._lift(cut), 0, "on the floor for its card")

    def test_the_endings_differ_from_the_first_second(self):
        """Told apart in the call, not only later (owner, 2026-12-19: "didnt
        see much difference between animations"): the plain show's rings
        pulse out round the pet; the Angel's dawn, its pillar of light, the
        halos coming down and the feathers; the Demon's darkening sky, its
        split floor, the thorned rings closing in and its shake."""
        seen = {}
        for variant in ("", "angel", "demon"):
            cut = self.cut(CASES[variant])
            things = set()
            for t in (0.6, 0.9, 1.2, 1.5):
                things |= set(self.at(cut, t))
            seen[variant] = things
        self.assertIn("ring", seen[""])
        self.assertFalse({"pillar", "halo_down", "feathers", "split", "thorns", "shake"} & seen[""])
        self.assertTrue({"pillar", "halo_down", "feathers"} <= seen["angel"], seen["angel"])
        self.assertFalse({"ring", "split", "thorns"} & seen["angel"])
        self.assertTrue({"split", "thorns", "shake"} <= seen["demon"], seen["demon"])
        self.assertFalse({"ring", "pillar", "halo_down"} & seen["demon"])
        # The skies differ from the first frame after the blocks: the Angel's
        # dawn lighter than the plain show's dusk, the Demon's darker
        import pygame

        def sky(case):
            cut = self.cut(case)
            surface = pygame.Surface((240, 240))
            cut.t = cut.clock = 0.4
            cut.draw(surface)
            colours = [surface.get_at((x, y))[:3] for x in (8, 232) for y in range(10, 130, 12)]
            return sum(0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in colours) / len(colours)
        plain, angel, demon = sky(TEEN), sky(ANGEL), sky(DEMON)
        self.assertGreater(angel, plain + 40)
        self.assertLess(demon, plain)
        # The Demon's sky goes dark band by band through the call
        cut = self.cut(DEMON)
        surface = pygame.Surface((240, 240))
        cut.t = cut.clock = cut.starts["shell"]
        cut.draw(surface)
        self.assertEqual(surface.get_at((4, 4))[:3], tuple(cut.mini.dark_bands[0]))

    def test_the_endings_pieces_float_up_and_drop_into_the_floor(self):
        for case, up in ((ANGEL, True), (DEMON, False)):
            cut = self.cut(case)
            self.at(cut, cut.starts["burst"] + 0.05)
            mini = cut.mini
            s = 0.4
            g = 520 * mini.unit * (-0.3 if up else 1.4)
            _picture, _vx, vy = mini.pieces[1]
            moved = vy * s + 0.5 * g * s * s
            self.assertEqual(moved < -30 * mini.unit, up, (case, moved))

    def test_the_hatching_is_the_devices_burst(self):
        """The device's drawings in their order (utilities/DINOKUN/video/
        notes_owner.md), then its newborn in the light."""
        import pygame
        from ui import spa_art
        cut = self.cut(HATCH)
        d = self.during
        grid, light, _spark, steps = spa_art.hatching_screens("DINOKUN")
        self.assertEqual(grid, (19, 16), "the device's screen")
        self.assertEqual({step: len(steps[step]) for step in steps},
                         {"spark": 6, "blaze": 2, "close": 4, "grow": 4, "born": 1})
        for beat in ("spark", "blaze", "close", "grow"):
            seen = []
            for f in range(200):
                at = self.at(cut, d(cut, beat, f / 200)).get(beat)
                if at is not None and (not seen or seen[-1] != at):
                    seen.append(at)
            expect = [0, 1] * 4 if beat == "blaze" else list(range(len(steps[beat])))
            self.assertEqual(seen, expect, beat)
        # The outline the newborn's art then takes the place of, dot for dot
        surface = pygame.Surface((240, 240))
        cut.t = cut.clock = d(cut, "grow", 0.95)
        cut.draw(surface)
        mini = cut.mini

        def box(colours):
            dots = [(x, y) for y in range(0, 240, 4) for x in range(0, 240, 4)
                    if surface.get_at((x, y))[:3] in colours]
            return min(x for x, _y in dots), min(y for _x, y in dots), max(x for x, _y in dots), max(
                y for _x, y in dots)
        outline = box({light})
        for corner in ((0, 0), (239, 0), (0, 239), (239, 239)):
            self.assertEqual(surface.get_at(corner)[:3], tuple(mini.night)[:3], "dark to the edges: no window")
        cut.t = cut.clock = d(cut, "born", 0.05)
        self.assertEqual(self.at(cut, cut.t).get("form"), "Babykun")
        cut.draw(surface)
        art = {rgb for rgb in cut.new.pixels[0].values()}
        self.assertEqual(box(art), outline, "the newborn stands where its outline was")
        # The light spreads once, never back
        radii = [self.at(cut, d(cut, "born", p / 20)).get("light") for p in range(20)]
        self.assertEqual(radii, sorted(radii))
        name = self.at(cut, d(cut, "name", 0.5))
        self.assertEqual((name.get("form"), name.get("name")), ("Babykun", "Babykun"))

    def test_a_drawing_leaves_nothing_behind(self):
        """No ghosting (owner, 2026-12-20): while a drawing of the hatching
        shows, its dots are lit and no others, in solid fire colours."""
        import pygame
        from ui import spa_art
        from ui.evolution import kun_burst
        _grid, light, _spark, steps = spa_art.hatching_screens("DINOKUN")
        cut = self.cut(HATCH)
        surface = pygame.Surface((240, 240))
        for beat in ("spark", "blaze", "grow"):
            shown = set()
            for f in range(40):
                cut.t = cut.clock = self.during(cut, beat, f / 40)
                cut.draw(surface)
                mini = cut.mini
                seen = dict(mini.shown).get(beat)
                if seen is None:
                    continue
                shown.add(seen)
                small = {mini.night, *mini.stars[0][3], *(kun_burst.EMBER_COLOURS if beat == "blaze" else ())}
                for y in range(16):
                    for x in range(19):
                        # A dot's corner: an ember or a star is smaller than it
                        rgb = surface.get_at((mini.ox + x * mini.dot, mini.oy + y * mini.dot))[:3]
                        if (x, y) in steps[beat][seen]:
                            self.assertIn(rgb, (light, *kun_burst.FIRE), (beat, seen, x, y))
                        else:
                            self.assertIn(rgb, small, (beat, seen, x, y))
            self.assertEqual(shown, set(range(len(steps[beat]))), beat)

    def test_no_scene_is_green(self):
        """The green LCD look is out (owner, 2026-12-20): whatever the form's
        colour (the Triceratops line is teal), the scene round it is not."""
        import pygame
        for case in (HATCH, ("Babykun", "Mochikun"), ("Mochikun", "Korokun"),
                     ("Tsunokun", "Tricerakun"), ("Mochikun", "Shizukun"), TEEN, ANGEL, DEMON):
            cut = self.cut(case)
            surface = pygame.Surface((240, 240))
            for beat, length in cut.board.beats:
                cut.t = cut.clock = cut.starts[beat] + length / 2
                cut.draw(surface)
                green = 0
                for spot in ((2, 2), (237, 2), (2, 120), (237, 120), (2, 237), (237, 237)):
                    r, g, b = surface.get_at(spot)[:3]
                    green += g > max(r, b) + 4
                with self.subTest(case=case, beat=beat):
                    # The egg's own ring of light may cross two of them
                    self.assertLessEqual(green, 2)

    def test_the_burst_at_other_sizes(self):
        cut = self.cut(HATCH)
        for size in ((160, 160), (480, 320), (320, 480), (480, 480)):
            for beat, length in cut.board.beats:
                with self.subTest(size=size, beat=beat):
                    self.at(cut, cut.starts[beat] + length / 2, size)
            mini = cut.mini
            x, y = mini.new_pos
            w, h = cut.new.size
            self.assertGreaterEqual(x, 0)
            self.assertLessEqual(x + w, size[0])
            self.assertLessEqual(y + h, size[1])
            self.assertLessEqual(mini.banner.top + mini.banner.height, size[1])

    def test_the_hatch_is_the_real_egg(self):
        """A `_kun` module with no hatching of its device's: the egg's."""
        cut = self.cut(HATCH, "hatch")
        d = self.during
        self.assertEqual(self.at(cut, d(cut, "focus", 0.5)).get("form"), "DinoKun Egg")
        self.assertIn("egg", self.at(cut, d(cut, "rock", 0.8)))
        self.assertIn("crack", self.at(cut, d(cut, "crack", 0.4)))
        self.assertIn("hatching", self.at(cut, d(cut, "crack", 0.9)), "its own hatching frame")
        self.assertIn("pieces", self.at(cut, d(cut, "burst", 0.4)))
        self.assertEqual(self.at(cut, d(cut, "name", 0.5)).get("form"), "Babykun")
        # The egg's dots are the sprite's own
        self.assertEqual(cut.mini.egg_grid, cut.old.grid)

    def test_every_route_of_the_module_plays(self):
        """Every form change the module has (hatching included), drawn at
        240 and 480 on each beat; the egg holds both forms and stays under a
        quarter of the screen (the flash rule's light area)."""
        module = self.rg.game_modules["DINOKUN"]
        pairs = [(m["name"], r["to"]) for m in module.get_all_monsters() for r in m.get("evolve") or ()]
        self.assertGreaterEqual(len(pairs), 20)
        for first, second in pairs:
            for size in ((240, 240), (480, 480)):
                with self.subTest(case=(first, second), size=size):
                    cut = self.cut((first, second))
                    for beat, length in cut.board.beats:
                        self.at(cut, cut.starts[beat] + length / 2, size)
                    mini = cut.mini
                    if cut.show.style == "burst":
                        continue
                    ew, eh = mini.egg_size
                    self.assertLess(ew * eh * 0.8, 0.25 * size[0] * size[1])
                    ex, ey = mini.egg_pos
                    for hero, (x, y) in ((cut.old, mini.old_pos), (cut.new, mini.new_pos)):
                        dots = hero.pixels[0]
                        s = mini.scale
                        left = x + min(px for px, _py in dots) * s
                        right = x + (max(px for px, _py in dots) + 1) * s
                        top = y + min(py for _px, py in dots) * s
                        self.assertGreaterEqual(left, ex)
                        self.assertLessEqual(right, ex + ew)
                        self.assertGreaterEqual(top, ey)

    # ------------------------------------------------------------ the scene
    def test_a_press_skips_to_the_card_then_ends(self):
        from scenes.scene_evolution import SceneEvolution
        from ui.evolution import audio
        played = []
        self.rg.evolution_shows = [self.record(*HATCH)]
        with patch.object(audio, "play", played.append):
            game = self.env.game("evolution", SceneEvolution)
            self.env.frames(game, 10)
            cut = game.scene.cutscene
            self.assertEqual((cut.kind, cut.show.style), ("kun", "burst"))
            self.env.press(game, "A")
            self.assertEqual(cut.beat()[0], "name")
            self.env.frames(game, 1)
            self.assertEqual(played[-1], "evolution", "the jingle on the card")
            self.env.press(game, "A")
            self.assertGreaterEqual(cut.t, cut.starts["exit"])
            for _ in range(60):
                if type(game.scene).__name__ != "SceneEvolution":
                    break
                self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")

    def test_it_plays_to_the_end(self):
        from scenes.scene_evolution import SceneEvolution
        self.rg.evolution_shows = [self.record(*TEEN)]
        game = self.env.game("evolution", SceneEvolution)
        cut = game.scene.cutscene
        for _ in range(int(cut.total * 30) + 40):
            if type(game.scene).__name__ != "SceneEvolution":
                break
            self.env.frames(game, 1)
        self.assertTrue(cut.finished)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")

    # ------------------------------------------------------------ safety and cost
    def test_flash_safety(self):
        import pygame
        for variant, case in CASES.items():
            cut = self.cut(case, variant)
            surface = pygame.Surface((240, 240))
            series = [[] for _ in range(16)]
            for f in range(int(cut.total * 60) + 1):
                cut.t = cut.clock = f / 60
                cut.draw(surface)
                small = pygame.transform.smoothscale(surface, (4, 4))
                for y in range(4):
                    for x in range(4):
                        series[y * 4 + x].append(luminance(small.get_at((x, y))))
            worst = max(worst_second(changes(s), 60) for s in series)
            with self.subTest(variant=variant):
                self.assertLessEqual(worst, MOST)

    def test_no_per_pixel_alpha_a_frame(self):
        import pygame
        for case, variant in ((TEEN, ""), (HATCH, "hatch")):
            cut = self.cut(case, variant)
            self.at(cut, self.during(cut, "burst", 0.2), (480, 480))
            mini = cut.mini
            pictures = (list(mini.eggs.values()) + [mini.rim] + [p for p, _vx, _vy in mini.pieces]
                        + list(cut.old.frames) + list(cut.new.frames))
            for picture in pictures:
                self.assertFalse(picture.get_flags() & pygame.SRCALPHA)
                self.assertIsNotNone(picture.get_colorkey())
        cut = self.cut(HATCH)
        self.at(cut, self.during(cut, "blaze", 0.2), (480, 480))
        mini = cut.mini
        for picture in [p for pictures in mini.pictures.values() for p in pictures]:
            self.assertFalse(picture.get_flags() & pygame.SRCALPHA)
            self.assertIsNotNone(picture.get_colorkey())


if __name__ == "__main__":
    unittest.main()
