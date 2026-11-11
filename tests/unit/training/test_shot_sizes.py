"""The trainings' shots, their sizes and their backgrounds (owner, 2026-11-10).

- "attack sprites ... look bigger than the pets shooting them"; a basic
  sprite at 2x beside a real critical sprite was "too out of place"; "in real
  devices, attack sprites are usually half of a character": an ordinary
  sprite is always drawn at its own size; a stronger shot is more of them,
  never a bigger one; only a critical is big (the Digimon's own critical
  sprite, or its ordinary one grown 4 pixels for every 3), rimmed.
- 2026-11-11: "doubles should be 1 under the other, they dont need to be in
  the same x position, tripples should be the double shape with the third
  attack behind, sprites should not overlap"; "the real critical sprites
  still look smaller than fallback sprites, so lets try increase their size
  to 1.5".
- "Count Match classic on bad shot no attacks at all": a Bad charge of a
  volley game still fires, a weak shot that falls short of the target.
- "add score or super hit count to all minigames that have multiple shot
  waves": every wave game has a counter.
- "our custom backgrounds for minigames must be related to a real backgound
  for the specific module": the Dummy's and Head to Head's are the DM20's
  Ver.1 and Ver.2 backgrounds in pixels.
"""

import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)
os.chdir(REPO_ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((240, 240))

from core import game_globals, runtime_globals  # noqa: E402
from training.training import Training  # noqa: E402

runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
runtime_globals.UI_SCALE = 1
runtime_globals.OPTION_ICON_SIZE = 48

MAIN, ALT, CRIT = 1, 2, 7


def formation_size(count, n):
    """The size of *count* n x n sprites flying together."""
    from battle.combat_constants import shot_formation
    places = shot_formation(count, n, n, runtime_globals.UI_SCALE)
    return (max(x for x, _y in places) - min(x for x, _y in places) + n,
            max(y for _x, y in places) - min(y for _x, y in places) + n)


DOUBLE = formation_size(2, 24)


class FakeManager:
    ui_scale = 1
    theme = "GREEN"

    def load_sprite_integer_scaling(self, *args, **kwargs):
        return pygame.Surface((24, 24))

    def get_theme_colors(self):
        return {}


def sprite(size, color):
    surface = pygame.Surface((size, size), pygame.SRCALPHA)
    surface.fill(color)
    return surface


class Shots(unittest.TestCase):
    def setUp(self):
        self.clock = [0]
        for target, value in ((pygame.time, "get_ticks"),):
            patch = mock.patch.object(target, value, side_effect=lambda: self.clock[0])
            patch.start()
            self.addCleanup(patch.stop)
        self.sound = SimpleNamespace(play=mock.Mock(), stop=mock.Mock(), is_playing=lambda *_: False,
                                     get_duration=lambda *_: 0)
        patch = mock.patch.object(runtime_globals, "game_sound", self.sound)
        patch.start()
        self.addCleanup(patch.stop)
        self.pet = SimpleNamespace(module="X", atk_main=MAIN, atk_alt=ALT, atk_alt_2=0, stage=5, level=1)
        patch = mock.patch("training.training.get_training_targets", lambda: [self.pet])
        patch.start()
        self.addCleanup(patch.stop)
        self.main, self.alt, self.crit = sprite(24, (255, 0, 0)), sprite(24, (0, 0, 255)), sprite(48, (0, 255, 0))
        with mock.patch("training.training.module_attack_sprites", lambda m: {}), \
                mock.patch("training.training.module_crit_attack_sprites", lambda m: {}):
            self.training = Training(FakeManager())
        self.training.get_attack_sprite = lambda pet, attack_id: {MAIN: self.main, ALT: self.alt}.get(attack_id)
        self.training.get_crit_attack_sprite = lambda pet, attack_id: self.crit if attack_id == CRIT else None

    # -- sizes
    def test_a_double_is_one_under_the_other_a_triple_one_behind(self):
        from battle.combat_constants import SHOT_GAP, shot_formation
        training = self.training
        self.assertIs(training.shot(self.main, 1), self.main)
        two, three = training.shot(self.main, 2), training.shot(self.main, 3)
        self.assertEqual(two.get_size(), (24 + 24 // 3, 2 * 24 + SHOT_GAP))
        self.assertEqual(three.get_size(), (24 // 3 + 2 * 24 + SHOT_GAP, 2 * 24 + SHOT_GAP))
        self.assertIs(training.shot(self.main, 2), two)             # made once
        self.assertEqual([training.shot_power(p) for p in (self.main, two, three)], [1, 2, 2])
        # Nothing overlaps: every sprite's pixels are there
        for count, picture in ((2, two), (3, three)):
            self.assertEqual(pygame.mask.from_surface(picture).count(), count * 24 * 24)
        # The second under the first (a little behind), the third behind both, between them
        (x1, y1), (x2, y2), (x3, y3) = shot_formation(3, 24, 24)
        self.assertGreaterEqual(y2 - y1, 24)
        self.assertGreater(x2, x1)
        self.assertGreaterEqual(x3, x2 + 24)
        self.assertTrue(y1 < y3 < y2)
        # Five, in the battles: pairs, the odd one behind; still no overlap
        places = shot_formation(5, 24, 24)
        boxes = [pygame.Rect(x, y, 24, 24) for x, y in places]
        self.assertFalse(any(a.colliderect(b) for i, a in enumerate(boxes) for b in boxes[i + 1:]))

    def test_a_critical_without_art_is_the_sprite_grown_and_rimmed(self):
        training = self.training
        picture = training.critical(self.alt)
        self.assertEqual(picture.get_size(), (24 * 4 // 3 + 2, 24 * 4 // 3 + 2))
        self.assertLess(picture.get_height(), runtime_globals.OPTION_ICON_SIZE)      # smaller than the Digimon
        self.assertEqual(tuple(picture.get_at((0, picture.get_height() // 2)))[:3], training.CRIT_RIM)
        self.assertEqual(tuple(picture.get_at((picture.get_width() // 2, picture.get_height() // 2)))[:3],
                         (0, 0, 255))
        self.assertEqual(training.shot_power(picture), 3)

    def test_a_critical_with_art_keeps_its_size_and_gets_the_rim(self):
        training = self.training
        picture = training.critical(self.alt, self.crit)
        self.assertEqual(picture.get_size(), (50, 50))
        self.assertEqual(tuple(picture.get_at((25, 25)))[:3], (0, 255, 0))
        self.assertEqual(tuple(picture.get_at((0, 25)))[:3], training.CRIT_RIM)

    def test_the_ladder_has_one_sprite_size_but_the_critical(self):
        training, pet = self.training, self.pet
        pictures = {value: training.ladder_sprite(pet, value) for value in (1, 2, 3, 4, 5)}
        self.assertIs(pictures[1][0], self.main)                    # weak single
        self.assertIs(pictures[2][0], self.alt)                     # strong single
        for value in (3, 4):                                        # doubles: one under the other
            picture, critical = pictures[value]
            self.assertFalse(critical)
            self.assertEqual(picture.get_size(), DOUBLE)
        picture, critical = pictures[5]
        self.assertTrue(critical)
        self.assertEqual(picture.get_height(), 24 * 4 // 3 + 2)
        # Its own critical sprite where it has one
        pet.atk_alt_2 = CRIT
        self.assertEqual(training.ladder_sprite(pet, 5)[0].get_size(), (50, 50))

    def test_a_pet_without_a_strong_sprite_has_no_triple(self):
        training, pet = self.training, self.pet
        pet.atk_alt = 0
        self.assertIs(training.ladder_sprite(pet, 2)[0], self.main)
        for value in (3, 4):
            self.assertEqual(training.ladder_sprite(pet, value)[0].get_size(), DOUBLE)

    def test_a_single_is_half_the_digimon_a_double_about_its_height(self):
        from battle.combat_constants import SHOT_GAP
        training, pet = self.training, self.pet
        half, full = runtime_globals.OPTION_ICON_SIZE // 2, runtime_globals.OPTION_ICON_SIZE
        for value in (1, 2):
            self.assertLessEqual(training.ladder_sprite(pet, value)[0].get_height(), half)
        for value in (3, 4):
            self.assertLessEqual(training.ladder_sprite(pet, value)[0].get_height(), full + SHOT_GAP)
        for grade in (0, 1):
            self.assertLessEqual(training.volley_shot(pet, grade).get_height(), half)
        self.assertLessEqual(training.volley_shot(pet, 2).get_height(), full + SHOT_GAP)

    def test_critical_sprites_load_at_one_and_a_half_the_digimon(self):
        """Their art scaled from its own pixels: a 16-dot picture drawn in
        3x3 blocks comes out 72 px tall at 1x, every art pixel alike."""
        from utils import pygame_utils
        self.assertEqual(pygame_utils.CRIT_SCALE, 1.5)
        folder = pygame_utils.load_crit_attack_sprites()
        self.assertEqual(folder._target_height, 72)
        self.assertTrue(folder._sharp)
        art = pygame.Surface((16, 16), pygame.SRCALPHA)
        art.fill((0, 0, 0, 0))
        art.fill((255, 0, 0), (4, 4, 8, 8))
        blocky = pygame.transform.scale(art, (48, 48))
        grown = pygame_utils.sharp_scale(blocky, 72)
        self.assertEqual(grown.get_size(), (72, 72))
        box = grown.get_bounding_rect()
        self.assertEqual((box.w, box.h), (36, 36))                  # 8 art pixels at 4.5 each

    # -- the volley games
    def test_a_volleys_shot_by_grade(self):
        training, pet = self.training, self.pet
        self.assertIs(training.volley_shot(pet, 0), self.main)
        self.assertIs(training.volley_shot(pet, 1), self.main)
        self.assertEqual(training.volley_shot(pet, 2).get_size(), DOUBLE)
        top = training.volley_shot(pet, 3)
        self.assertEqual(training.shot_power(top), 3)

    def test_a_bad_charge_fires_a_shot_that_falls_short(self):
        """It flies to the target's screen, sinks and goes out before the
        target: the result follows, with no hit and no impact screen."""
        training = self.training
        training.prepare_volley(0)
        self.assertTrue(training.volley_fizzles)
        self.assertEqual(len(training.attack_positions), 1)
        training.phase = "attack_move"
        training.fx.hit = mock.Mock()
        start_y = training.attack_positions[0][1][1]
        phases, lowest = [], start_y
        for _ in range(600):
            self.clock[0] += 33
            training.move_volley()
            phases.append(training.phase)
            if training.attack_positions:
                lowest = max(lowest, training.attack_positions[0][1][1])
            if training.phase != "attack_move":
                break
        self.assertEqual(training.phase, "result")
        self.assertNotIn("impact", phases)
        self.assertGreater(lowest, start_y)                         # it sank
        self.assertEqual(training.attack_positions, [])
        training.fx.hit.assert_not_called()
        self.assertNotIn(mock.call("attack_hit"), self.sound.play.call_args_list)

    def test_a_good_charge_still_hits(self):
        training = self.training
        training.prepare_volley(1)
        self.assertFalse(training.volley_fizzles)
        training.phase = "attack_move"
        for _ in range(600):
            self.clock[0] += 33
            training.move_volley()
            if training.phase != "attack_move":
                break
        self.assertEqual(training.phase, "impact")

    def test_mogeras_volley_never_falls_short(self):
        training = self.training
        training.prepare_volley(0, fizzle=False)
        self.assertFalse(training.volley_fizzles)

    def test_every_volley_game_uses_the_shared_volley(self):
        import inspect
        from training import mogera_training, shake_training
        for module in (mogera_training, shake_training):
            source = inspect.getsource(module)
            self.assertIn("prepare_volley(", source, module.__name__)
            self.assertNotIn("scale2x", source, module.__name__)

    def test_count_match_classic_throws_the_pendulums_five_rounds(self):
        """Owner, 2026-11-11: "fix to work like the device": five rounds for
        the shakes (the PENOG's own table), a strong round a Super Hit of two
        shots in a line, counted in the window; no target, no bigger sprite."""
        import inspect
        from battle.sim.battle_utils import get_penog_pattern
        from training import count_classic_training
        from training.count_classic_training import CountMatchClassicTraining
        source = inspect.getsource(count_classic_training)
        self.assertIn("get_penog_pattern(", source)
        self.assertNotIn("prepare_volley(", source)
        self.assertNotIn("scale2x", source)
        self.assertEqual((CountMatchClassicTraining.HUD_LABEL, CountMatchClassicTraining.HUD_TIMES,
                          CountMatchClassicTraining.ROUNDS), ("Super Hit", True, 5))
        self.assertEqual(get_penog_pattern(0), [1, 1, 1, 1, 1])
        self.assertEqual(get_penog_pattern(40), [2, 2, 2, 2, 2])

    def test_the_ver20ths_games_throw_the_shared_shot_sizes(self):
        """The Dummy and Tag Training left the volley for the Ver.20th's
        five attacks into the wall (2026-11-10, training.dm20_wall): still
        one sprite size, a double a line of two, only the critical big."""
        import inspect
        from training import dm20_wall, dummy_training, tag_training
        for module in (dm20_wall, dummy_training, tag_training):
            self.assertNotIn("scale2x", inspect.getsource(module), module.__name__)
        for module in (dummy_training, tag_training):
            self.assertIn("prepare_wall_attack(", inspect.getsource(module), module.__name__)

    # -- the counters
    def test_every_wave_game_has_a_counter(self):
        from training.count_bar_training import CountBarTraining
        from training.count_training import CountMatchTraining
        from training.count_z_training import CountMatchZTraining
        from training.excite_training import ExciteTraining
        from training.rpm_training import RPMTraining
        labels = {cls.__name__: cls.HUD_LABEL for cls in (CountBarTraining, CountMatchTraining, CountMatchZTraining,
                                                          ExciteTraining, RPMTraining)}
        self.assertEqual(labels, {"CountBarTraining": "Score", "CountMatchTraining": "Super Hit",
                                  "CountMatchZTraining": "Damage", "ExciteTraining": "Damage",
                                  "RPMTraining": "Score"})

    def test_critical_sparks_only_with_flashy_effects(self):
        training = self.training
        picture = training.critical(self.alt)
        saved = game_globals.configuration.flashy_animations
        self.addCleanup(lambda: setattr(game_globals.configuration, "flashy_animations", saved))

        def drawn(flashy):
            game_globals.configuration.flashy_animations = flashy
            seen = set()
            for tick in range(training.CRIT_SPARK_STEPS):
                training.fx.tick = tick
                screen = pygame.Surface((120, 120))
                training.draw_shot(screen, picture, 40, 40)
                seen.add(pygame.image.tostring(screen, "RGB"))
            return seen
        self.assertEqual(len(drawn(False)), 1)                      # the picture alone
        self.assertGreater(len(drawn(True)), 1)                     # its sparks come and go


MODULES = os.path.join(REPO_ROOT, "modules")


def thirds(surface):
    """The mean colour of the top and the bottom third."""
    w, h = surface.get_size()
    out = []
    for y0, y1 in ((0, h // 3), (2 * h // 3, h)):
        total = [0, 0, 0]
        n = 0
        for y in range(y0, y1, 3):
            for x in range(0, w, 3):
                c = surface.get_at((x, y))
                total = [t + v for t, v in zip(total, c[:3])]
                n += 1
        out.append(tuple(t / n for t in total))
    return out


@unittest.skipUnless(os.path.exists(os.path.join(MODULES, "DM20", "backgrounds", "bg_ver1_day.png")),
                     "modules/ is gitignored")
class Backgrounds(unittest.TestCase):
    def test_the_dm20_trainings_use_the_dm20s_own_pictures(self):
        import inspect
        from training import dummy_training, head_training
        self.assertIn("Grassland", inspect.getsource(dummy_training))
        self.assertIn("Desert", inspect.getsource(head_training))

    def test_they_keep_their_pictures_colours(self):
        """Sky and ground stay near the real picture's (a different
        landscape, an arena's stone and banners, would not)."""
        from training.dm20_dmgz_backdrops import Desert, Grassland
        for cls, name in ((Grassland, "bg_ver1_day.png"), (Desert, "bg_ver2_day.png")):
            with self.subTest(picture=name):
                real = pygame.image.load(os.path.join(MODULES, "DM20", "backgrounds", name)).convert()
                ours = pygame.Surface((240, 240))
                with mock.patch("training.dm20_dmgz_backdrops.animated_backgrounds", lambda: False):
                    cls().draw(ours)
                for mine, theirs in zip(thirds(ours), thirds(real)):
                    self.assertLess(max(abs(a - b) for a, b in zip(mine, theirs)), 36, (mine, theirs))


if __name__ == "__main__":
    unittest.main()
