# -*- coding: utf-8 -*-
"""The evolution cutscene (ui.evolution, scenes.scene_evolution), being built:
for now reached from the main screen's debug shortcut, which plays a demo
playlist (DMC's egg hatching, PEN20's Agumon line, D-3's armor evolution,
PEN20's WarGreymon + MetalGarurumon jogress).

* F11 opens it in debug mode only (players press F11 for fullscreen)
* every playlist entry plays through and goes back to the game, no errors
* its length is seconds, not frames: the same at 30 and 60 fps
* a skip goes to the name card without the skipped sounds
* the demo holds on its card; LEFT/RIGHT walk the playlist
* music: Digimon World 3's evolution music (jogress music for a jogress),
  none for a hatching; each white-out starts on a bar line of it
* the layout follows the render size: the forms are drawn at a whole number
  of screen pixels per dot; a jogress's partners face each other on screen
* what is drawn every frame has no per-pixel alpha (the Pi Zero 2W's pygame
  has no NEON blitters): colour-keyed, RLE-encoded pictures
"""
import colorsys
import copy
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")


def has(*names):
    return all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in names)


def hue(rgb):
    return colorsys.rgb_to_hsv(*(c / 255 for c in rgb))[0] * 360


@unittest.skipUnless(has("DMC", "PEN20", "D-3"), "modules/ is gitignored")
class EvolutionCutscene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        self.gg.configuration.debug_mode = True

    def tearDown(self):
        self.rg.evolution_shows = []
        self.gg.configuration.frame_rate = 30

    def scene_name(self, game):
        return type(game.scene).__name__

    def play(self, index, demo=False):
        """A VirtualPetGame on the cutscene with demo playlist entry *index*."""
        from scenes.scene_evolution import SceneEvolution
        from ui.evolution import demo_show
        show = demo_show(index)
        show.demo = demo
        self.rg.evolution_shows = [show]
        return self.env.game("evolution", SceneEvolution)

    def run_out(self, game, limit=1000):
        """Frames until the game leaves the cutscene; the count."""
        for frame in range(limit):
            if self.scene_name(game) != "SceneEvolution":
                return frame
            self.env.frames(game, 1)
        self.fail("the cutscene never ended")

    # ------------------------------------------------------------ shortcut
    def test_f11_opens_the_cutscene_in_debug_mode_only(self):
        self.gg.configuration.debug_mode = False
        game = self.env.game("game")
        self.env.frames(game, 2)
        self.env.press(game, "F11")
        self.env.frames(game, 2)
        self.assertEqual(self.scene_name(game), "SceneMainGame")

        self.gg.configuration.debug_mode = True
        self.env.press(game, "F11")
        self.env.frames(game, 2)
        self.assertEqual(self.scene_name(game), "SceneEvolution")
        self.assertTrue(game.scene.cutscene.show.demo)
        self.assertEqual(game.scene.cutscene.kind, "hatch")
        self.env.press(game, "B")
        self.env.frames(game, 2)
        self.assertEqual(self.scene_name(game), "SceneMainGame")

    # ------------------------------------------------------------ playing
    def test_every_playlist_entry_plays_through_and_goes_back(self):
        from ui.evolution.demo import PLAYLIST
        from ui.evolution.cutscene import STYLES
        kinds, styles = set(), set()
        for index, (kind, _module, first, second, extra, style) in enumerate(PLAYLIST):
            with self.subTest(entry=f"{first} > {second} {style}"):
                self.env.reset()
                game = self.play(index)
                cutscene = game.scene.cutscene
                self.assertEqual((cutscene.kind, cutscene.board.style), (kind, style))
                self.assertEqual((cutscene.old.name, cutscene.new.name), (first, second))
                kinds.add(kind)
                styles.add(style)
                frames = self.run_out(game)
                self.assertEqual(self.scene_name(game), "SceneMainGame")
                self.assertGreater(frames, 30 * 4, "too short to be a storyboard")
                self.assertEqual(self.env.error_logs(), [])
        self.assertEqual(kinds, {"hatch", "evolution", "digimental", "jogress", "digixros", "release"})
        self.assertEqual(styles, set(STYLES), "the debug viewer shows every style")

    def test_the_length_is_seconds_not_frames(self):
        import harness
        counts = {}
        for rate in (30, 60):
            self.env.reset()
            self.gg.configuration.frame_rate = rate
            saved = harness.FRAME_MS
            harness.FRAME_MS = round(1000 / rate)
            try:
                counts[rate] = self.run_out(self.play(3))
            finally:
                harness.FRAME_MS = saved
        self.assertAlmostEqual(counts[60] / counts[30], 2.0, delta=0.1)

    def test_a_skip_goes_to_the_name_card_without_the_skipped_sounds(self):
        from ui.evolution import audio
        played = []
        with patch.object(audio, "play", played.append):
            game = self.play(4)                     # Greymon > MetalGreymon
            self.env.frames(game, 10)
            self.env.press(game, "A")
            self.env.frames(game, 1)
            self.assertEqual(game.scene.cutscene.beat()[0], "name")
            self.assertEqual(played, [])
            self.env.press(game, "A")               # from the card: leave
            self.run_out(game)

    def test_the_demo_holds_on_its_card_and_walks_the_playlist(self):
        from ui.evolution.demo import PLAYLIST
        game = self.play(2, demo=True)              # Koromon > Agumon, about 150 frames
        self.env.frames(game, 220)
        self.assertTrue(game.scene.cutscene.holding)
        self.assertEqual(self.scene_name(game), "SceneEvolution")
        self.env.press(game, "RIGHT")
        self.assertEqual(game.scene.cutscene.show.demo_index, 3)
        self.assertFalse(game.scene.cutscene.holding)
        for _ in range(4):
            self.env.press(game, "LEFT")
        self.assertEqual(game.scene.cutscene.show.demo_index, len(PLAYLIST) - 1)    # wraps

    def test_up_down_put_any_song_of_the_library_on_the_demo(self):
        from ui.evolution import audio, demo
        self.addCleanup(setattr, demo, "song", None)
        choices = demo.song_choices()
        self.assertIsNone(choices[0])
        self.assertEqual(choices[1:], list(audio.songs()["songs"]))
        game = self.play(2, demo=True)
        started = []
        with patch.object(audio, "start_music", lambda key, start=0.0, module=None: started.append(key) or True):
            self.env.press(game, "DOWN")
            self.env.frames(game, 3)
            self.assertEqual(demo.song, choices[1])
            self.assertEqual(game.scene.cutscene.show.demo_index, 2)     # the same entry, again
            self.assertEqual(game.scene.cutscene.song, choices[1])
            self.assertEqual(started, [choices[1]])
            self.env.press(game, "RIGHT")                                 # kept along the playlist
            self.assertEqual(game.scene.cutscene.song, choices[1])
            self.env.press(game, "UP")                                    # auto: the default again
            self.assertIsNone(demo.song)
            self.assertEqual(game.scene.cutscene.song, audio.default_song("evolution"))
            self.env.press(game, "UP")                                    # wraps to the last
            self.assertEqual(demo.song, choices[-1])
            self.env.frames(game, 2)                                      # the hint draws

    # ------------------------------------------------------------ music
    def started_songs(self, show):
        """The songs a cutscene of *show* starts in its first frames: [(key, from)]."""
        from scenes.scene_evolution import SceneEvolution
        from ui.evolution import audio
        started = []
        self.rg.evolution_shows = [show]
        with patch.object(audio, "start_music", lambda key, start=0.0, module=None: started.append((key, start)) or True):
            game = self.env.game("evolution", SceneEvolution)
            self.env.frames(game, 3)
        return started, game.scene.cutscene

    def test_each_kind_plays_its_default_song_and_the_white_out_on_its_beat(self):
        from ui.evolution import audio, demo_show
        from ui.evolution.demo import PLAYLIST
        for index, (kind, *_rest, style) in enumerate(PLAYLIST):
            with self.subTest(index=index, kind=kind, style=style):
                show = demo_show(index)
                show.music = ""                      # the default, whatever the module names
                started, cutscene = self.started_songs(show)
                # A DigiXros and its release play the devices' sounds; a
                # death's music starts with the flash, a longer armor
                # evolution's so its song peaks on the white-out.
                expected = {"hatch": [], "jogress": [("dw3_jogress", 0.0)], "digixros": [], "release": [],
                            "digimental": [("dw2_digivolve", 0.0)]}.get(kind, [("dw3_evolution", 0.0)])
                # A style may have its own song (songs.json defaults): a
                # death's the SkullGreymon scene's, G-Cells' Godzilla's.
                own = audio.default_song(style) if style else ""
                if own:
                    self.assertEqual(cutscene.song, own)
                    expected = [(own, max(0.0, audio.song_offset(own, cutscene.starts["white"])))]
                if style == "death":
                    expected = []
                    self.assertAlmostEqual(cutscene._music_at, cutscene.starts["flash"])
                elif cutscene.board.music_lead and cutscene._music_at > 0.1:
                    expected = []
                self.assertEqual(started, expected)
                if "white" not in cutscene.starts:
                    # XWM's DigiXros has none (2026-12-01: the flash rule)
                    self.assertIn(style or kind, ("dud", "release", "digixros"))
                    continue
                white = cutscene.starts["white"] - cutscene._music_at
                if kind == "evolution" and not own:
                    # DW3's evolution music: a bar every 1.5 s from 1.25 s.
                    self.assertAlmostEqual(((white - 1.25) / 1.5) % 1, 0, delta=0.01, msg=white)
                elif kind == "jogress":
                    self.assertAlmostEqual(white, 6.4, delta=0.01)     # where DW3's jogress music lifts
                elif kind == "digimental":
                    self.assertAlmostEqual(white, 5.1, delta=0.01)     # DW2's music peaks

    def test_the_module_chooses_the_song_and_its_hit_falls_on_the_white_out(self):
        from ui.evolution import audio, demo_show
        show = demo_show(3)                          # Agumon > Greymon: white-out at 4.25 s
        show.music = "believer"
        self.assertEqual(self.started_songs(show)[0], [("believer", 0.0)])
        believer = dict(audio.song("believer"))
        for hit, expected in ((10.0, [("believer", 10.0 - 4.25)]), (2.0, [])):
            with self.subTest(hit=hit), patch.dict(audio.songs()["songs"], {"believer": dict(believer, hit=hit)}):
                started, cutscene = self.started_songs(show)
                self.assertEqual(started, expected)
                if hit < 4.25:
                    # The hit comes before the white-out: the song waits for it.
                    self.assertAlmostEqual(cutscene._music_at, 4.25 - hit, delta=0.01)

    def test_a_module_names_three_songs_and_an_armor_evolution_is_an_item_one(self):
        import types
        from ui.evolution import audio
        module = types.SimpleNamespace(evolution_music="believer", evolution_music_jogress="evo",
                                       evolution_music_item="break_up", folder_path="")
        self.assertEqual(audio.module_song(module, "evolution"), "believer")
        self.assertEqual(audio.module_song(module, "jogress"), "evo")
        self.assertEqual(audio.module_song(module, "item"), "break_up")
        self.assertEqual(audio.module_song(module, "digimental"), "break_up")
        self.assertEqual(audio.module_song(module, "hatch"), "")         # a hatching has no music
        module.evolution_music = "no-such-song"
        self.assertEqual(audio.module_song(module, "evolution"), "")     # unknown: the default
        self.assertEqual(audio.module_song(None, "evolution"), "")
        dmc = self.rg.game_modules["DMC"]
        self.assertEqual((dmc.evolution_music, dmc.evolution_music_jogress, dmc.evolution_music_item),
                         ("", "", ""))

    def test_evolution_music_off_plays_the_device_jingle_instead(self):
        from ui.evolution import demo_show
        from ui.evolution.demo import PLAYLIST
        self.addCleanup(setattr, self.gg.configuration, "disable_evolution_music", False)
        self.gg.configuration.disable_evolution_music = True
        for index, (kind, *_rest) in enumerate(PLAYLIST):
            with self.subTest(index=index, kind=kind):
                show = demo_show(index)
                show.music = "believer"                  # a module's song is not played either
                started, cutscene = self.started_songs(show)
                self.assertEqual(started, [])
                self.assertEqual(cutscene.song, "")
                jingles = [t for t, sound in cutscene.cues if sound == "evolution"]
                if kind in ("digixros", "release"):
                    self.assertEqual(jingles, [])        # the devices' Xros sounds instead
                else:
                    self.assertEqual(jingles, [cutscene.starts["name"]])   # once, on the name card

    def test_a_modules_own_music_folder_comes_before_the_games(self):
        import shutil
        import tempfile
        import types
        from ui.evolution import audio
        folder = tempfile.mkdtemp(prefix="omnipet_music_")
        self.addCleanup(shutil.rmtree, folder, True)
        os.makedirs(os.path.join(folder, "music"))
        game_clip = audio.song("brave_heart")["file"]
        for name in ("own_theme.ogg", "believer.ogg"):               # its own song, and one over the game's
            shutil.copy(game_clip, os.path.join(folder, "music", name))
        module = types.SimpleNamespace(folder_path=folder, evolution_music="own_theme", evolution_music_item="")
        self.assertEqual(audio.module_song(module, "evolution"), "own_theme")
        own = audio.song("own_theme", module)
        self.assertEqual(os.path.dirname(own["file"]), os.path.join(folder, "music"))
        self.assertIsNone(own["hit"])                                   # plays from its top
        self.assertEqual(os.path.dirname(audio.song("believer", module)["file"]), os.path.join(folder, "music"))
        self.assertEqual(audio.song("evo", module)["file"], audio.song("evo")["file"])   # else the game's
        self.assertIsNone(audio.song("own_theme"))                      # another module has no such song

    def test_the_song_library_holds_every_song_it_lists(self):
        import wave
        from ui.evolution import audio
        library = audio.songs()
        from ui.evolution.cutscene import STYLES
        # Each kind's, and a death's and G-Cells' (owner, 2026-11-03).
        self.assertEqual(set(library["defaults"]), {"evolution", "jogress", "item", "death", "gcell"})
        self.assertTrue({"death", "gcell"} <= set(STYLES))
        for kind, key in library["defaults"].items():
            self.assertIn(key, library["songs"], kind)
        self.assertEqual(audio.game_song_names()[:len(library["songs"])], list(library["songs"]))
        for key in audio.game_song_names():
            entry = audio.song(key)
            path = entry["file"] if entry else ""
            self.assertTrue(os.path.isfile(path), key)
            self.assertEqual(os.path.abspath(os.path.dirname(path)), os.path.join(REPO_ROOT, audio.MUSIC_FOLDER))
            if path.endswith(".ogg"):
                self.assertLess(os.path.getsize(path), 700_000, f"{key}: a 30-second clip")
            else:
                with wave.open(path) as w:
                    self.assertLessEqual(w.getnframes() / w.getframerate(), 30.0, key)
            if entry.get("hit") is not None:
                # inside the clip, with the name card's worth of song after it
                self.assertGreaterEqual(entry["hit"], 0, key)
                self.assertLessEqual(entry["hit"], 30.0 - 5.0, key)
        for name in audio.EFFECTS.values():
            self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, audio.FOLDER, name)), name)

    def test_a_temporary_evolutions_song_replaces_the_device_sounds(self):
        from ui.components.xros_animation import XrosAnimation
        from ui.evolution import audio
        pet = self.gg.pet_list[0]
        evo = {"to": pet.name, "type": "xros"}
        self.addCleanup(setattr, self.gg.configuration, "disable_evolution_music", False)
        for music, music_off, expect_song in (("xros_heart", False, True), ("", False, False),
                                              ("xros_heart", True, False)):
            self.gg.configuration.disable_evolution_music = music_off
            with self.subTest(music=music, music_off=music_off):
                started = []
                del self.env.sounds[:]
                with patch.object(audio, "start_music", lambda key, start=0.0, module=None: started.append(key) or True), \
                        patch.object(audio, "fade_music") as fade:
                    animation = XrosAnimation([(pet, dict(evo, music=music))])
                    while not animation.finished:
                        animation.update()
                self.assertEqual(started, ["xros_heart"] if expect_song else [])
                self.assertEqual(fade.called, expect_song)
                self.assertEqual("xros_evolution" in self.env.sounds, not expect_song)

    # ------------------------------------------------------------ layout
    def test_the_layout_follows_the_render_size(self):
        import pygame
        game = self.play(3)
        self.env.frames(game, 3)
        cutscene = game.scene.cutscene
        sizes = {}
        for size in ((240, 240), (320, 240), (640, 640)):
            surface = pygame.Surface(size)
            cutscene.draw(surface)
            self.assertEqual(cutscene.layout_size, size)
            for hero in (cutscene.old, cutscene.new):
                self.assertEqual(hero.size, (hero.grid[0] * hero.scale, hero.grid[1] * hero.scale))
                self.assertLess(abs(hero.size[1] / min(size) - 0.36), 0.12, f"{hero.name} at {size}")
            self.assertLessEqual(cutscene.banner.top + cutscene.banner.height, size[1])
            sizes[size] = cutscene.new.scale
        self.assertGreater(sizes[(640, 640)], sizes[(240, 240)])

    def test_the_jogress_partners_face_each_other_in_their_own_colours(self):
        import pygame
        from ui.evolution.demo import PLAYLIST
        index = next(i for i, entry in enumerate(PLAYLIST) if entry[0] == "jogress")
        game = self.play(index)
        cutscene = game.scene.cutscene
        for size in ((240, 240), (320, 240), (640, 640)):
            cutscene.draw(pygame.Surface(size))
            left = pygame.Rect(cutscene.old_pos, cutscene.old.size)
            right = pygame.Rect(cutscene.partner_pos, cutscene.partner.size)
            self.assertTrue(cutscene.old.mirror)
            self.assertFalse(left.colliderect(right), size)
            self.assertGreaterEqual(left.left, 0)
            self.assertLessEqual(right.right, size[0])
        hues = [hue(p.theme) for p in (cutscene.fx_old, cutscene.fx_partner)]
        gap = abs(hues[0] - hues[1])
        self.assertGreaterEqual(min(gap, 360 - gap), 50)

    # ------------------------------------------------------------ colours
    def test_the_scene_takes_the_new_forms_colour_or_the_items(self):
        from ui.evolution.layers import Palette, mix
        from ui.evolution.demo import PLAYLIST
        for index, entry in enumerate(PLAYLIST):
            with self.subTest(entry=entry[2:4]):
                cutscene = self.play(index).scene.cutscene
                source = cutscene.item or cutscene.new          # the DigiMental for an armor evolution
                # A style may set the colour (a death's blood red); a dud's
                # drains toward grey.
                colour = cutscene.board.theme or source.colour()
                if cutscene.board.style == "dud":
                    colour = mix(colour, (140, 140, 140), 0.7)
                self.assertEqual(cutscene.palette.theme, Palette(colour, gold=cutscene.board.gold).theme)

    def test_the_forms_colour_is_the_hue_family_with_the_most_pixels(self):
        from ui.evolution.demo import PLAYLIST
        index = next(i for i, entry in enumerate(PLAYLIST) if entry[0] == "jogress")
        cutscene = self.play(index).scene.cutscene
        # MetalGarurumon: 48 blue-violet pixels outweigh its 8 bright yellow ones.
        self.assertTrue(200 <= hue(cutscene.partner.own_colour()) <= 280,
                        cutscene.partner.own_colour())
        # Botamon is black: too little colour of its own, its brightest
        # detail (its eyes) is used.
        hatch = self.play(0).scene.cutscene
        self.assertIsNone(hatch.new.own_colour())
        self.assertEqual(hatch.new.colour(), hatch.new.detail_colour())

    def test_the_egg_hatches_on_its_own_frames(self):
        game = self.play(0)
        cutscene = game.scene.cutscene
        self.assertEqual(cutscene.kind, "hatch")
        # Idle, idle, hatching; never frame 3 (old sheets' traited-egg sparkles).
        self.assertEqual(len(cutscene.old.pixels), 3)
        self.assertIn("shake", cutscene.starts)
        self.assertEqual(cutscene.board.label, "Hatched")

    def test_the_device_sprites_are_drawn_on_their_dot_grid(self):
        from ui.evolution import demo_show
        from ui.evolution.hero import HeroSprite
        show = demo_show(3)                         # PEN20 Agumon
        hero = HeroSprite(show.from_name, show.from_frames)
        self.assertEqual(hero.dot, 3)               # Color: 16 x 16 dots at 3x
        self.assertEqual(hero.grid, (16, 16))
        self.assertTrue(hero.cells)

    def test_every_frame_draws_without_per_pixel_alpha(self):
        import pygame
        from ui.evolution.demo import PLAYLIST
        for index in range(len(PLAYLIST)):
            game = self.play(index)
            self.env.frames(game, 3)
            cutscene = game.scene.cutscene
            palette = cutscene.fx_new
            heroes = [h for h in (cutscene.old, cutscene.new, cutscene.partner, cutscene.item, cutscene.crest,
                                  cutscene.dying, cutscene.dying_pose, cutscene.tomb, cutscene.own_soul,
                                  *cutscene.extras) if h]
            for hero in heroes:
                pictures = list(hero.frames) + [hero.silhouette((255, 255, 255)),
                                                hero.wire(palette.theme, palette.light)]
                for picture in pictures:
                    self.assertFalse(picture.get_flags() & pygame.SRCALPHA, hero.name)
                    self.assertIsNotNone(picture.get_colorkey())
                    self.assertTrue(picture.get_flags() & pygame.RLEACCELOK)
            mini = cutscene.mini            # XWM's DigiXros (ui.evolution.xros_mini): its own pictures
            if mini is not None:
                for picture in list(mini.x) + [mini.base]:
                    self.assertFalse(picture.get_flags() & pygame.SRCALPHA)
                for picture in mini.x:
                    self.assertIsNotNone(picture.get_colorkey())
                    self.assertTrue(picture.get_flags() & pygame.RLEACCELOK)
            if getattr(cutscene, "x_orb", None) is not None:
                for key in ("dim", "lit", "bright"):
                    picture = cutscene.x_orb[key]
                    self.assertFalse(picture.get_flags() & pygame.SRCALPHA, key)
                    self.assertIsNotNone(picture.get_colorkey())
                for patch, _rect, _centre in cutscene.x_orb["orbs"]:
                    self.assertFalse(patch.get_flags() & pygame.SRCALPHA)


@unittest.skipUnless(has("DMC", "PEN20", "D-3", "DMX", "PENGZ", "IC", "DW1", "XWM", "PENPROG"),
                     "modules/ is gitignored")
class Styles(unittest.TestCase):
    """The storyboard's variants by route (cutscene.STYLES, 2026-11-03), each
    in the debug viewer, and the fifth tier (Super Ultimate)."""

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.rg = self.env.rg

    def tearDown(self):
        self.rg.evolution_shows = []

    def cutscene(self, style=None, kind=None):
        """The debug viewer's entry of *style* (or *kind*), as it plays."""
        from scenes.scene_evolution import SceneEvolution
        from ui.evolution import demo_show
        from ui.evolution.demo import PLAYLIST
        index = next(i for i, entry in enumerate(PLAYLIST)
                     if (style is None or entry[5] == style) and (kind is None or entry[0] == kind))
        self.rg.evolution_shows = [demo_show(index)]
        game = self.env.game("evolution", SceneEvolution)
        self.env.frames(game, 2)
        return game.scene.cutscene

    def beats(self, cutscene):
        return [name for name, _length in cutscene.board.beats]

    def test_stage_7_and_up_is_the_super_ultimate_tier(self):
        from ui.evolution import demo_show
        from ui.evolution.cutscene import EvolutionCutscene, tier_for_stage
        from ui.evolution.demo import PLAYLIST
        self.assertEqual([tier_for_stage(s) for s in (3, 4, 5, 6, 7, 8)], [1, 2, 3, 4, 5, 5])
        index = next(i for i, e in enumerate(PLAYLIST) if e[3] == "Imperialdramon: Fighter Mode")
        cut = EvolutionCutscene(demo_show(index))
        self.assertEqual((cut.tier, cut.board.label, cut.board.crown), (5, "Super Ultimate Evolution", True))
        # Its own (owner, 2026-11-03: "too similar with stage 5>6 ... can be
        # longer"; then "maybe too much"): the rainbow prism, the implosion
        # and the nova instead of the storm; the white-out two bars after
        # tier 4's.
        beats = self.beats(cut)
        for beat in ("prism", "implode", "nova"):
            self.assertIn(beat, beats)
        self.assertNotIn("storm", beats)
        self.assertAlmostEqual(cut.starts["white"], 10.25)
        tier4 = EvolutionCutscene(demo_show(next(i for i, e in enumerate(PLAYLIST) if e[3] == "WarGreymon")))
        self.assertEqual(tier4.tier, 4)
        self.assertGreater(cut.total, tier4.total + 3)
        # A jogress into one keeps its own look: no crown, no halo (owner,
        # 2026-11-03).
        jogress = self.cutscene(kind="jogress")
        self.assertEqual((jogress.tier, jogress.board.crown), (5, False))

    def test_a_death_evolution_dies_on_the_main_screen_then_rises_from_the_dark(self):
        # The owner's order (2026-11-03): the main screen as usual with the
        # death sound; from about 5 s the pet glitches with its tomb on the
        # sound's beeps, harder and harder; from 10 s the fade to black; at
        # about 12 s the evolution.
        from models.game_pet import GamePet
        from scenes.scene_evolution import MainScreen
        from ui.evolution.cutscene import DEATH_TONES, FADE_FROM, HAUNT_FROM
        if not self.env.gg.pet_list:
            # A class run after HookUp starts with the party it left.
            data = dict(self.rg.game_modules["DMC"].find_monster("Agumon"), module="DMC")
            self.env.gg.pet_list[:] = [GamePet(data)]
        cut = self.cutscene(style="death")
        self.assertEqual(cut.board.label, "Dark Evolution")
        self.assertEqual(self.beats(cut)[:5], ["omen", "haunt", "fade", "flash", "bones"])
        self.assertTrue(4 <= cut.starts["haunt"] == HAUNT_FROM <= 5.5)
        self.assertAlmostEqual(cut.starts["fade"], FADE_FROM)
        self.assertAlmostEqual(cut.starts["flash"], DEATH_TONES[-1][1])   # as the sound's main part ends
        self.assertIsNotNone(cut.pose, "it falls in its lose pose (frame 14)")
        self.assertIsNotNone(cut.tomb)
        self.assertEqual((cut.board.flash, cut.board.pieces, cut.board.dark), ("black", "below", True))
        self.assertIn((0.0, "death"), cut.cues)                     # the device's death sound from the start
        self.assertIn((cut.starts["flash"], "!death"), cut.cues)    # cut by the flash
        self.assertAlmostEqual(cut._music_at, cut.starts["flash"])
        # The main screen goes on behind it, live, without the dying pet,
        # which the cutscene draws.
        pet = self.env.gg.pet_list[0]
        self.assertIsInstance(cut.world, MainScreen)
        self.assertNotIn(pet, cut.world.pets)
        # In the middle of the screen, on its ground, in its lose pose
        # (owner, 2026-11-03).
        self.assertEqual(cut.world.spot.centerx, self.rg.SCREEN_WIDTH // 2)
        self.assertEqual(cut.world.spot.bottom, pet.y + self.rg.PET_HEIGHT)
        self.assertEqual(cut.spot, cut.world.spot)
        self.assertIsNotNone(cut.dying_pose)
        # The glitches follow the tones, harder and harder.
        self.assertEqual(cut._haunting(3.5), 0, "nothing changes at first")
        self.assertGreater(cut._haunting(9.5), cut._haunting(8.7), "on a tone, not in the gap after it")
        self.assertGreater(cut._haunting(11.5), cut._haunting(7.5))

    def test_the_death_tones_are_the_death_sounds(self):
        """DEATH_TONES, measured from the device's death sound: loud within
        each tone, silent between them."""
        import array
        import wave
        from ui.evolution.cutscene import DEATH_TONES
        with wave.open(os.path.join(REPO_ROOT, "assets", "dmc_sounds", "16.wav")) as w:
            rate = w.getframerate()
            self.assertEqual(w.getnchannels(), 1)
            samples = array.array("h", w.readframes(int(rate * 13)))

        def loud(t):
            return max(abs(x) for x in samples[int(t * rate):int((t + 0.02) * rate)]) > 8000

        for start, end in DEATH_TONES:
            self.assertTrue(loud(start + 0.05) and loud(end - 0.08), (start, end))
            self.assertFalse(loud(end + 0.08), end)

    def test_no_sound_outlasts_the_cutscene(self):
        """The device's death sound runs 58 s and xros_evolution 5.4 s: what a
        cutscene played stops with it (or with the beat that cuts it)."""
        from ui.evolution import audio
        for style, kind in (("death", None), ("", "digixros")):
            with self.subTest(style=style, kind=kind):
                played, stopped = [], []
                with patch.object(audio, "play", lambda name: played.append(name)), \
                        patch.object(audio, "stop", lambda name, fade_ms=200: stopped.append(name)):
                    cut = self.cutscene(style=style or None, kind=kind)
                    cut.show.demo = False                     # the demo would hold on its card
                    game_frames = 0
                    while not cut.finished and game_frames < 2000:
                        cut.update()
                        cut.t += 0.05                         # run it out quickly
                        game_frames += 1
                self.assertTrue(cut.finished)
                self.assertTrue(played)
                for name in played:
                    self.assertIn(name, stopped, f"{name} would go on after the cutscene")
                if style == "death":
                    self.assertEqual(stopped.count("death"), 1, "cut by the flash, once")

    def test_an_x_antibody_evolution_lights_the_x_orb_and_crosses_its_scans(self):
        # The owner (2026-11-03): a fixed X, its orbs lighting up; the cut
        # across the screen belongs to the DigiXros.
        import pygame
        from ui.evolution.cutscene import X_ORBS, XORB
        cut = self.cutscene(style="x")
        beats = self.beats(cut)
        self.assertEqual(cut.board.label, "X Evolution")
        for beat in ("xorb", "xscan", "xfill"):
            self.assertIn(beat, beats)
        self.assertNotIn("scan", beats)
        self.assertNotIn("xslash", beats)
        self.assertEqual(beats.index("xorb"), beats.index("charge") + 1)
        self.assertAlmostEqual(cut.lengths["xorb"], XORB)
        white = cut.starts["white"]
        self.assertAlmostEqual(((white - 1.25) / 1.5) % 1, 0, delta=0.01, msg=white)   # on a bar
        cut.draw(pygame.Surface((240, 240)))
        self.assertEqual(len(cut.x_orb["orbs"]), len(X_ORBS))
        blips = [t for t, sound in cut.cues if sound == "menu"]
        self.assertEqual(len(blips), len(X_ORBS), "a blip as each orb lights")
        self.assertEqual([cut._x_lit(t - cut.starts["xorb"] + 0.01) for t in blips], list(range(1, 8)))

    def test_the_digisoul_fed_charges_in_for_a_bar_more(self):
        cut = self.cutscene(style="digisoul")
        # Only what was fed (one to three); the new form's own faint behind.
        self.assertEqual([soul.name for soul in cut.souls], ["Dragon", "Holy"])
        self.assertEqual(cut.own_soul.name, "Dragon")                # Agumon's DigiSoul
        self.assertGreaterEqual(min(cut.own_soul.size), 240, "fullscreen")
        self.assertAlmostEqual(cut.lengths["soul"], 0.7 + 1.5)
        self.assertAlmostEqual(cut.starts["white"], 4.25)

    def test_the_other_styles_vary_the_light(self):
        expected = {"dark": ("black", True), "gcell": ("atomic", False), "virus": ("static", False),
                    "holy": ("white", False), "demon": ("black", True), "night": ("white", False)}
        for style, (flash, dark) in expected.items():
            with self.subTest(style=style):
                cut = self.cutscene(style=style, kind="evolution" if style == "holy" else None)
                self.assertEqual((cut.board.flash, cut.board.dark), (flash, dark))
                if dark:
                    self.assertFalse(cut.board.gold, "darkness is never golden")
        self.assertIn("erode", self.beats(self.cutscene(style="gcell")))
        self.assertIn("glitch", self.beats(self.cutscene(style="virus")))
        self.assertIsNotNone(self.cutscene(style="night").night)

    def test_a_dud_fizzles_and_the_music_with_it(self):
        cut = self.cutscene(style="dud")
        self.assertEqual(self.beats(cut), ["enter", "focus", "charge", "fizzle", "smoke", "drop", "name", "exit"])
        self.assertAlmostEqual(cut._fade_at, cut.starts["fizzle"])
        self.assertIn("fail", [sound for _t, sound in cut.cues])

    def test_the_darkness_and_golden_digimentals_have_their_own(self):
        # The owner (2026-11-03): the special DigiMentals, more distinct and a
        # little longer; the song still peaks on the white-out. Holy on an
        # item route is the golden ones' (Miracles, Destiny).
        from ui.evolution.cutscene import RAINBOW, EvolutionCutscene, storyboard
        plain = self.cutscene(kind="digimental", style="")
        dark, destiny = self.cutscene(style="dark"), self.cutscene(kind="digimental", style="holy")
        self.assertEqual(self.beats(dark)[:6], ["enter", "focus", "descend", "bind", "merge", "corrupt"])
        self.assertIn("crest", self.beats(destiny))
        self.assertEqual(destiny.board.label, "Golden Armor Evolution")
        self.assertEqual(dark.board.label, "Armor Evolution")
        for cut in (dark, destiny):
            self.assertGreater(cut.total, plain.total + 1.5)
            self.assertAlmostEqual(cut.starts["white"] - cut._music_at, 5.1, delta=0.01)
        self.assertFalse(dark.board.gold, "never golden in the dark")
        if dark.board.crown:
            self.assertNotIn(dark.spectrum[0], RAINBOW, "a dark Super Ultimate in its own shades")
        self.assertTrue(destiny.board.gold)
        self.assertIsNotNone(destiny.crest)
        self.assertEqual(len(dark.tendrils), 6)
        # A fallen form by an evolution: the darkness spreads for the scan.
        show = copy.copy(plain.show)
        show.kind, show.style = "evolution", "dark"
        self.assertIn("corrupt", [name for name, _ in storyboard(show)[1].beats])
        EvolutionCutscene(show).draw(__import__("pygame").Surface((240, 240)))
        # Holy on an item that is no DigiMental: its storyboard, its own card.
        show = copy.copy(destiny.show)
        show.kind = "item"
        board = storyboard(show)[1]
        self.assertEqual((board.label, "crest" in dict(board.beats)), ("Evolution", True))
        # Holy on an evolution: the light from above, not the crest.
        self.assertNotIn("crest", self.beats(self.cutscene(kind="evolution", style="holy")))

    def test_the_new_form_is_revealed_in_its_mood(self):
        # The owner (2026-11-03): happy into stages 3 and 4, angry from 5 up,
        # after an armor evolution and on both sides of a jogress.
        from types import SimpleNamespace
        from ui.evolution.cutscene import moods
        for kind, stage, expected in (("evolution", 2, (None, None)), ("evolution", 3, (None, "happy")),
                                      ("evolution", 4, (None, "happy")), ("evolution", 5, (None, "angry")),
                                      ("evolution", 7, (None, "angry")), ("digimental", 3, (None, "angry")),
                                      ("jogress", 6, ("angry", "angry")), ("hatch", 1, (None, None)),
                                      ("digixros", 4, (None, None)), ("release", 3, (None, None))):
            with self.subTest(kind=kind, stage=stage):
                self.assertEqual(moods(SimpleNamespace(kind=kind, to_stage=stage)), expected)
        cut = self.cutscene(kind="jogress")
        self.assertEqual(len(cut.new.frames), 4, "idle, idle, happy, angry")
        cut.clock = 0.1                                             # the mood's half second
        self.assertIs(cut._acting(cut.new, "angry"), cut.new.frames[3])
        self.assertIs(cut._acting(cut.old, cut.mood_old), cut.old.frames[3])
        cut.clock = 0.6
        self.assertIs(cut._acting(cut.new, "angry"), cut.new.frames[0])

    def test_a_digixros_of_more_materials_brings_them_in_turn(self):
        import pygame
        from ui.evolution.cutscene import ARRIVE_EACH
        from ui.evolution.demo import PLAYLIST
        index = next(i for i, e in enumerate(PLAYLIST) if e[0] == "digixros" and isinstance(e[4], tuple))
        cut = self.cutscene(kind="digixros")
        self.rg.evolution_shows = []
        from ui.evolution import demo_show
        from ui.evolution.cutscene import EvolutionCutscene
        many = EvolutionCutscene(demo_show(index))
        self.assertEqual([h.name for h in [many.partner] + many.extras], ["Ballistamon", "Dorulumon", "Starmon"])
        self.assertAlmostEqual(many.lengths["arrive"], cut.lengths["arrive"] + 2 * ARRIVE_EACH)
        self.assertAlmostEqual(ARRIVE_EACH, 0.4, msg="the devices' friend beat")
        self.assertEqual([s for _t, s in many.cues].count("menu"), 3, "a call as each arrives")
        # XWM's DigiXros (ui.evolution.xros_mini, 2026-12-01): the materials
        # stand on the right half of the panel, the leader lands on the left
        mini = many.mini
        panel = mini.cell.panel
        for x in mini.spots:
            self.assertLess(panel.centerx, x)
            self.assertLess(x, panel.right)
        self.assertLess(mini.leader_x, panel.centerx)
        for size in ((240, 240), (320, 240)):
            many.t = many.starts["leader"] + 0.4
            many.draw(pygame.Surface(size))
            self.assertEqual([d for what, d in mini.shown if what == "material"],
                             ["Ballistamon", "Dorulumon", "Starmon"], size)
            self.assertIn(("leader", "Shoutmon"), mini.shown)

    def test_a_permanent_digixros_brings_its_material_in_on_its_beat(self):
        cut = self.cutscene(kind="digixros")
        self.assertEqual(cut.board.label, "DigiXros")
        self.assertEqual(cut.partner.name, "Ballistamon")
        self.assertTrue(cut.show.partner_frames, "drawn from the DMXW: XWM has no sprite of its own")
        import pygame
        surface = pygame.Surface((240, 240))
        for at, materials in ((cut.starts["start"] + 0.1, []), (cut.starts["arrive"] + 0.1, ["Ballistamon"])):
            cut.t = at
            cut.draw(surface)
            self.assertEqual([d for what, d in cut.mini.shown if what == "material"], materials,
                             "the material comes on its own beat")
        sounds = [sound for _t, sound in cut.cues]
        self.assertEqual(sounds, ["xros_start", "menu", "xros_animation", "xros_evolution"])
        # Its release (2026-12-03, ui.evolution.xros_mini): the DigiXros in
        # reverse, the demo's Sparrowmon given back on its own beat
        release = self.cutscene(kind="release")
        self.assertEqual(self.beats(release), ["enter", "start", "xslash", "split", "leave", "back", "name", "exit"])
        self.assertEqual([sound for _t, sound in release.cues], ["xros_start", "xros_animation", "menu", "fail"])
        self.assertEqual(type(release.mini).__name__, "MiniRelease")

    def test_a_style_leaves_a_hatching_alone(self):
        from ui.evolution import demo_show
        from ui.evolution.cutscene import storyboard
        show = demo_show(0)
        show.style = "death"
        self.assertEqual(storyboard(show)[1].label, "Hatched")


@unittest.skipUnless(has("DMC", "PEN20", "D-3", "DW1"), "modules/ is gitignored")
class HookUp(unittest.TestCase):
    """Real evolutions play the cutscene (owner, 2026-10-31: timer evolutions,
    jogress and item evolutions; utils.evolution_shows); a hatching plays the
    hatching cutscene (owner, 2026-11-28)."""

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg

    def pet(self, module_name, name):
        from models.game_pet import GamePet
        data = dict(self.rg.game_modules[module_name].find_monster(name))
        data["module"] = module_name
        return GamePet(data)

    def shown(self, game):
        """Play the cutscene out; it must go back to the main screen."""
        for _ in range(1500):
            if type(game.scene).__name__ != "SceneEvolution":
                break
            self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        self.assertEqual(self.rg.evolution_shows, [])
        self.assertEqual(self.env.error_logs(), [])

    def queued(self):
        """The one record queued, and its show (the forms' sprites read)."""
        from ui.evolution.shows import build
        record, = self.rg.evolution_shows
        show = build(record)
        self.assertTrue(show.from_frames and show.to_frames, record)
        return record, show

    def test_a_timer_evolution_plays_on_the_main_screen_and_goes_back(self):
        pet = self.pet("PEN20", "Greymon")
        module = self.rg.game_modules["PEN20"]
        route = next(e for e in pet.evolve if not e.get("jogress") and not e.get("item")
                     and module.get_monster(e["to"], e.get("version", pet.version)))
        self.gg.pet_list[:] = [pet]
        game = self.env.game("game")
        self.env.frames(game, 2)
        del self.env.sounds[:]
        pet._apply_evolution(route)                 # what update_evolution does
        self.assertNotIn("evolution", self.env.sounds, "the cutscene plays, not the jingle")
        record, show = self.queued()
        self.assertEqual((record["kind"], record["from"], record["to"]), ("evolution", "Greymon", route["to"]))
        self.assertEqual(show.to_stage, pet.stage)
        self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneEvolution")
        cutscene = game.scene.cutscene
        self.assertEqual((cutscene.kind, cutscene.old.name, cutscene.new.name), ("evolution", "Greymon", route["to"]))
        self.assertIsNotNone(cutscene.snapshot, "it breaks up the main screen")
        self.shown(game)

    def test_a_hatching_plays_the_hatching_cutscene(self):
        """Owner, 2026-11-28: a real hatching plays its cutscene; the device
        jingle sounds on its card, not at the hatch."""
        egg = self.pet("DMC", "DmC Ver 1")
        self.gg.pet_list[:] = [egg]
        game = self.env.game("game")
        self.env.frames(game, 2)
        del self.env.sounds[:]
        egg._apply_evolution({"to": "Botamon"})
        self.assertEqual(egg.name, "Botamon")
        self.assertNotIn("evolution", self.env.sounds, "the jingle waits for the card")
        record, show = self.queued()
        self.assertEqual((record["kind"], record["from"], record["to"], record["style"], record["music"]),
                         ("hatch", "DmC Ver 1", "Botamon", "", ""))
        self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneEvolution")
        self.assertEqual(game.scene.cutscene.kind, "hatch")
        self.shown(game)
        self.assertIn("evolution", self.env.sounds, "the jingle on the card")

    def test_a_jogress_plays_both_partners_into_the_new_form(self):
        from scenes.battle_views.jogress_view import JogressView
        from scenes.scene_evolution import SceneEvolution
        first, second = self.pet("PEN20", "WarGreymon"), self.pet("PEN20", "MetalGarurumon")
        self.gg.pet_list[:] = [first, second]
        view = JogressView.__new__(JogressView)
        view.selectable_pets, view.selected_pets = [first, second], [0, 1]
        view._perform_jogress()
        self.assertEqual(self.rg.game_state, "evolution")
        record, show = self.queued()
        self.assertEqual((record["kind"], record["from"], record["to"], record["partner"]["name"]),
                         ("jogress", "WarGreymon", "Omnimon", "MetalGarurumon"))
        self.assertTrue(show.partner_frames)
        self.assertEqual(self.gg.pet_list, [first], "the partner was absorbed")
        game = self.env.game("evolution", SceneEvolution)
        cutscene = game.scene.cutscene
        self.assertEqual((cutscene.kind, cutscene.partner.name), ("jogress", "MetalGarurumon"))
        self.shown(game)

    def test_an_armor_evolution_plays_with_its_digimental(self):
        from types import SimpleNamespace
        from scenes.battle_views.armor_view import ArmorView
        from utils.inventory_utils import get_item_by_name
        veemon = self.pet("D-3", "Veemon")
        route = next(e for e in veemon.evolve if e.get("item") == "Courage DigiMental")
        view = ArmorView.__new__(ArmorView)
        view.pet_selector = SimpleNamespace(pets=[veemon])
        view.selected_armor_pet = 0
        view.selected_armor_item = get_item_by_name("D-3", "Courage DigiMental")
        view._on_confirm()
        self.assertEqual(self.rg.game_state, "evolution")
        record, show = self.queued()
        self.assertEqual((record["kind"], record["to"], record["item"]),
                         ("digimental", route["to"], "Courage DigiMental"))
        self.assertTrue(show.item_frames, "the DigiMental's sprite")

    def test_an_evolving_item_from_the_inventory_plays_the_item_storyboard(self):
        from scenes.scene_inventory import SceneInventory
        from utils import item_effects
        from utils.inventory_utils import get_item_by_name
        agumon = self.pet("DW1", "Agumon")
        claws = get_item_by_name("DW1", "Grey Claws")
        self.assertTrue(item_effects.apply_pet_effect(claws, agumon))
        record, show = self.queued()
        self.assertEqual((record["kind"], record["from"], record["to"], record["item"]),
                         ("item", "Agumon", agumon.name, "Grey Claws"))
        scene = SceneInventory.__new__(SceneInventory)
        scene.item_list = None
        scene._return_to_game()
        self.assertEqual(self.rg.game_state, "evolution")

    # ------------------------------------------ a route chooses its cutscene
    def test_a_route_chooses_its_cutscene_by_its_kind(self):
        # Owner, 2026-11-03: module creators choose each route's sequence;
        # evolutions night, day, dark, holy, demon, dud, virus, gcell,
        # x_antibody;
        # items item (the default), armor, holy, dark; a jogress its own; a
        # death route the death and a DNA route the DigiSoul charge, by
        # themselves; a song only with a cutscene chosen.
        from utils.evolution_shows import route_show
        cases = (
            ({}, "evolution", "", ("evolution", "", "")),
            ({"cutscene": "night"}, "evolution", "", ("evolution", "night", "")),
            ({"cutscene": "day"}, "evolution", "", ("evolution", "day", "")),
            ({"cutscene": "x_antibody", "music": "believer"}, "evolution", "", ("evolution", "x", "believer")),
            ({"music": "believer"}, "evolution", "", ("evolution", "", "")),
            ({"cutscene": "armor"}, "evolution", "", ("evolution", "", "")),
            ({"cutscene": "demon"}, "evolution", "", ("evolution", "demon", "")),
            ({"cutscene": "destiny"}, "evolution", "", ("evolution", "", "")),
            ({"cutscene": "night", "at_death": 30}, "evolution", "", ("evolution", "death", "")),
            ({"cutscene": "night", "digisoul_dna": ["Dragon"]}, "evolution", "", ("evolution", "digisoul", "")),
            ({"item": "Courage DigiMental"}, "item", "Courage DigiMental", ("item", "", "")),
            ({"item": "Courage DigiMental", "cutscene": "item", "music": "evo"}, "item", "Courage DigiMental",
             ("item", "", "")),
            ({"item": "Courage DigiMental", "cutscene": "armor", "music": "evo"}, "item", "Courage DigiMental",
             ("digimental", "", "evo")),
            ({"item": "Destiny DigiMental", "cutscene": "holy"}, "item", "Destiny DigiMental",
             ("digimental", "holy", "")),
            ({"item": "Darkness DigiMental", "cutscene": "dark"}, "item", "Darkness DigiMental",
             ("digimental", "dark", "")),
            ({"item": "Courage DigiMental", "cutscene": "night"}, "item", "Courage DigiMental", ("item", "", "")),
            ({"jogress": "Single", "cutscene": "dark"}, "jogress", "", ("jogress", "", "")),
            # The Mini Xros Wars' DigiXros: a material beaten, then taken
            ({"defeat_tag": "Pickmon", "confirm": True}, "evolution", "", ("digixros", "", "")),
            ({"defeat_tag": "Pickmon", "confirm": True, "cutscene": "night"}, "evolution", "",
             ("digixros", "", "")),
            ({"defeat_tag": "Pickmon"}, "evolution", "", ("evolution", "", "")),
        )
        for route, kind, item, expected in cases:
            with self.subTest(route=route, kind=kind):
                self.assertEqual(route_show(dict(route, to="X"), kind, "D-3", item), expected)
        # Its release (2026-12-03): the death route of a form that holds a
        # DigiXros; any other form's death route is still the death
        xros = [{"to": "Guilmon", "defeat_tag": "Pickmon", "confirm": True}, {"to": "Shoutmon", "at_death": 100}]
        death = {"to": "Shoutmon", "at_death": 100}
        self.assertEqual(route_show(death, "evolution", "XWM", routes=xros), ("release", "", ""))
        for routes in ((), None, [{"to": "Y", "defeat_tag": "Pickmon"}, death], [{"to": "Y"}, death]):
            with self.subTest(routes=routes):
                self.assertEqual(route_show(death, "evolution", "PENGZ", routes=routes), ("evolution", "death", ""))
        # Holy on an item that is no DigiMental keeps the item's card.
        self.assertEqual(route_show({"to": "X", "item": "Grey Claws", "cutscene": "holy"}, "item", "DW1",
                                    "Grey Claws"), ("item", "holy", ""))

    def test_the_cutscene_is_no_requirement(self):
        """A route's cutscene and song say how it is shown: DNA routes that
        differ only there stay siblings, and the audit counts neither as a
        requirement and knows the same choices as the game."""
        import importlib.util
        from utils import evolution_rules
        from utils.evolution_shows import CUTSCENES, DEFAULT_CUTSCENES
        plain, chosen = {"to": "A", "digisoul_dna": ["Dragon"]}, {"to": "B", "digisoul_dna": ["Beast"],
                                                                    "cutscene": "night", "music": "evo"}
        self.assertEqual(evolution_rules._dna_siblings(plain), evolution_rules._dna_siblings(chosen))
        spec = importlib.util.spec_from_file_location(
            "module_audit", os.path.join(REPO_ROOT, "tests", "release", "module_audit.py"))
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)
        self.assertTrue({"cutscene", "music"} <= audit.NON_CRITERIA)
        self.assertEqual(audit.ROUTE_CUTSCENES, {kind: set(choices) for kind, choices in CUTSCENES.items()})
        self.assertEqual(audit.DEFAULT_ROUTE_CUTSCENES, DEFAULT_CUTSCENES)

    def test_a_timer_route_plays_its_cutscene_and_song(self):
        from ui.evolution.cutscene import EvolutionCutscene
        pet = self.pet("PEN20", "Greymon")
        module = self.rg.game_modules["PEN20"]
        route = dict(next(e for e in pet.evolve if not e.get("jogress") and not e.get("item")
                          and module.get_monster(e["to"], e.get("version", pet.version))),
                     cutscene="night", music="believer")
        self.gg.pet_list[:] = [pet]
        pet._apply_evolution(route)
        record, show = self.queued()
        self.assertEqual((record["style"], record["music"]), ("night", "believer"))
        self.assertEqual((show.style, show.music), ("night", "believer"))
        cut = EvolutionCutscene(show)
        self.assertEqual((cut.board.style, cut.song), ("night", "believer"))

    def test_an_accepted_digixros_plays_xwms_own_with_the_material_beaten(self):
        """The Mini Xros Wars (2026-12-01): a material beaten and taken plays
        the DigiXros kind, the material its partner (XWM lacks Ballistamon's
        sprite: the DMXW's is drawn), on the devices' beats and sounds."""
        if not has("XWM", "DMXW"):
            self.skipTest("modules/ is gitignored")
        pet = self.pet("XWM", "Shoutmon")
        route = next(e for e in pet.evolve if e.get("defeat_tag") == "Ballistamon")
        self.gg.pet_list[:] = [pet]
        game = self.env.game("game")
        self.env.frames(game, 2)
        pet.evolution_offer = route
        self.assertTrue(pet.accept_offer())
        record, show = self.queued()
        self.assertEqual((record["kind"], record["from"], record["to"], record["partner"]["name"]),
                         ("digixros", "Shoutmon", "Shoutmon X2", "Ballistamon"))
        self.assertTrue(show.partner_frames)
        self.env.frames(game, 1)
        cutscene = game.scene.cutscene
        self.assertEqual((cutscene.kind, cutscene.board.label), ("digixros", "DigiXros"))
        self.assertIsNotNone(cutscene.mini)
        self.assertTrue(cutscene.mini.x_borrowed, "the DMXW's own X")
        del self.env.sounds[:]
        self.shown(game)
        self.assertEqual([s for s in self.env.sounds if s.startswith("xros") or s == "menu"],
                         ["xros_start", "menu", "xros_animation", "xros_evolution"])
        self.assertEqual(pet.name, "Shoutmon X2")

    def test_the_golden_digimentals_play_theirs_from_the_armor_menu(self):
        # D-3's DigiMental routes name theirs (d3_evolution_cutscenes_20261103):
        # Miracles and Destiny holy, Darkness dark, the others armor.
        from types import SimpleNamespace
        from scenes.battle_views.armor_view import ArmorView
        from ui.evolution.cutscene import EvolutionCutscene
        from utils.inventory_utils import get_item_by_name
        import json
        with open(os.path.join(self.rg.game_modules["D-3"].folder_path, "monster.json"), encoding="utf-8") as f:
            monsters = json.load(f)["monster"]
        named = {}
        for monster in monsters:
            for e in monster.get("evolve") or []:
                if str(e.get("item", "")).endswith("DigiMental"):
                    named.setdefault(e["item"], set()).add(e.get("cutscene"))
        self.assertEqual(named["Destiny DigiMental"], {"holy"})
        self.assertEqual(named["Miracles DigiMental"], {"holy"})
        self.assertEqual(named["Darkness DigiMental"], {"dark"})
        self.assertEqual(named["Courage DigiMental"], {"armor"})
        rapidmon = self.pet("D-3", "Rapidmon")
        view = ArmorView.__new__(ArmorView)
        view.pet_selector = SimpleNamespace(pets=[rapidmon])
        view.selected_armor_pet = 0
        view.selected_armor_item = get_item_by_name("D-3", "Destiny DigiMental")
        view._on_confirm()
        record, show = self.queued()
        self.assertEqual((record["kind"], record["style"]), ("digimental", "holy"))
        cut = EvolutionCutscene(show)
        self.assertEqual(cut.board.label, "Golden Armor Evolution")
        self.assertIsNotNone(cut.crest)

    def test_a_death_route_plays_the_death_where_the_pet_stood(self):
        from utils import evolution_rules
        if "PENGZ" not in self.rg.game_modules:
            self.skipTest("PENGZ is not installed")
        other, dying = self.pet("PEN20", "Agumon"), self.pet("PENGZ", "Metal Greymon: G-Erosion Mode")
        self.gg.pet_list[:] = [other, dying]
        route = next(e for e in dying.evolve if evolution_rules.is_death_route(e))
        dying._apply_evolution(route)
        record, show = self.queued()
        self.assertEqual((record["style"], record["pet"]), ("death", 1))
        self.assertEqual((show.style, show.pet_index), ("death", 1))
        self.assertTrue(show.pose_frames, "its lose pose")

    def test_a_dna_route_charges_the_digisoul_fed(self):
        if "IC" not in self.rg.game_modules:
            self.skipTest("IC is not installed")
        koromon = self.pet("IC", "Koromon")
        koromon.dna = ["Holy", "Dragon", "Beast", "Dragon"]
        route = next(e for e in koromon.evolve if e.get("digisoul_dna") == ["Dragon", "Bird", "Holy"])
        self.gg.pet_list[:] = [koromon]
        koromon._apply_evolution(route)
        record, show = self.queued()
        self.assertEqual((record["style"], record["digisoul"]), ("digisoul", ["Dragon", "Holy"]))
        self.assertEqual((show.digisoul, show.digisoul_own), (["Dragon", "Holy"], "Dragon"))
        self.assertTrue(all(show.digisoul_frames) and show.digisoul_own_frame is not None)

    def test_an_evolution_while_away_plays_its_routes_cutscene(self):
        from utils.evolution_shows import route_between
        module = self.rg.game_modules["DMC"]
        agumon = module.find_monster("Agumon")
        first = next(e for e in agumon["evolve"] if not e.get("item"))
        self.assertEqual(route_between(module, "Agumon", first["to"]), first)
        self.assertIsNone(route_between(module, "Agumon", "No Such Form"))

    # ---------------------------------------------------- Android: while away
    def away(self):
        """A party whose Agumon became MetalGreymon while the game was away
        (services.android_progress.away_evolutions), and its state."""
        from utils.evolution_shows import record
        pet = self.pet("PEN20", "MetalGreymon (Vaccine)")
        pet.evolution_history = ["Agumon", "Greymon"]
        self.gg.pet_list[:] = [pet]
        self.rg.away_evolutions = [record("evolution", "PEN20", "Agumon", "Greymon", 4),
                                   record("evolution", "PEN20", "Greymon", "MetalGreymon (Vaccine)", 5)]
        keys = ("name", "stage", "state", "evolution_history", "hunger", "strength", "_evol_minutes")
        return pet, {k: copy.copy(getattr(pet, k, None)) for k in keys}

    def test_evolutions_while_away_are_offered_and_watched_before_the_main_screen(self):
        pet, before = self.away()
        game = self.env.game("game")
        self.assertEqual(type(game.scene).__name__, "SceneAwayEvolutions", "never the main screen first")
        self.env.frames(game, 2)
        self.env.press(game, "A")                   # WATCH (focused)
        self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneEvolution")
        self.assertEqual(self.rg.away_evolutions, [])
        seen = []
        for _ in range(3000):
            cutscene = getattr(game.scene, "cutscene", None)
            if cutscene is None:
                break
            if (cutscene.old.name, cutscene.new.name) not in seen:
                seen.append((cutscene.old.name, cutscene.new.name))
            self.env.frames(game, 1)
        self.assertEqual(seen, [("Agumon", "Greymon"), ("Greymon", "MetalGreymon (Vaccine)")])
        self.shown(game)
        self.assertEqual({k: getattr(pet, k, None) for k in before}, before, "the pets stay as they were")

    def test_evolutions_while_away_can_be_skipped(self):
        pet, before = self.away()
        game = self.env.game("game")
        self.assertEqual(type(game.scene).__name__, "SceneAwayEvolutions")
        self.env.frames(game, 2)
        self.env.press(game, "B")
        self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        self.assertEqual((self.rg.away_evolutions, self.rg.evolution_shows), ([], []))
        self.assertEqual(self.env.error_logs(), [])

    def test_the_scene_plays_every_queued_evolution_in_turn(self):
        from scenes.scene_evolution import SceneEvolution
        from utils import evolution_shows
        first, second = self.pet("PEN20", "Agumon"), self.pet("PEN20", "Gabumon")
        module = self.rg.game_modules["PEN20"]
        for pet in (first, second):
            route = next(e for e in pet.evolve if not e.get("jogress") and not e.get("item")
                         and module.get_monster(e["to"], e.get("version", pet.version)))
            self.assertTrue(evolution_shows.evolve(pet, route["to"], route.get("version", pet.version)))
        game = self.env.game("evolution", SceneEvolution)
        names = [game.scene.cutscene.old.name]
        for _ in range(3000):
            self.env.frames(game, 1)
            cutscene = getattr(game.scene, "cutscene", None)
            if cutscene is None:
                break
            if cutscene.old.name not in names:
                names.append(cutscene.old.name)
        self.assertEqual(names, ["Agumon", "Gabumon"])
        self.shown(game)


if __name__ == "__main__":
    unittest.main()
