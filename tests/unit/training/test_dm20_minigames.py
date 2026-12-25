"""The Ver.20th's own minigames (owner, 2026-11-10: "we want to finally add the
proper minigames to their respective owners"): the Dummy's and Tag Training's
attack on the wall, the tag battles' table, the tag meter, and READY in the
devices' own letters.

- the tag table (`tag_grid` in DM20.json) is the owner's picture
  utilities/minigames/DM20TagPattern.PNG: four rows for the first meter, nine
  columns for the taps, five attacks a cell with their double shots and the
  critical;
- a Ver.20th attack is 1 weak, 2 strong, 3 two weak, 4 two strong, 5 the
  critical (one sprite for every Digimon); which sprite is the weak one is
  the module's (DM20: `atk_alt`);
- the first meter runs 1 to 4 arrows and back, and A stops it;
- READY! is the devices' standard one, dot for dot (30 x 7 dots).
"""

import json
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

from battle.sim import battle_utils  # noqa: E402
from core import game_globals, runtime_globals  # noqa: E402
from training.dm20_wall import WallAttack  # noqa: E402
from training.training import Training  # noqa: E402

runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
runtime_globals.UI_SCALE = 1
runtime_globals.OPTION_ICON_SIZE = 48

MAIN, ALT = 1, 2


class TagTable(unittest.TestCase):
    def test_its_shape(self):
        with open(os.path.join(SRC, "data", "attack_patterns", "DM20.json"), encoding="utf-8") as fh:
            grid = json.load(fh)["tag_grid"]
        self.assertEqual(grid["taps"], [[0, 2], [3, 4], [5, 6], [7, 8], [9, 9], [10, 10], [11, 11], [12, 12],
                                        [13, 14]])
        self.assertEqual(len(grid["rows"]), 4)
        for row in grid["rows"]:
            self.assertEqual(len(row), 9)
            for cell in row:
                self.assertEqual(len(cell), 5)
                self.assertTrue(all(1 <= value <= 5 for value in cell), cell)

    def test_cells_read_off_the_picture(self):
        pattern = battle_utils.get_dm20_tag_pattern
        self.assertEqual(pattern(1, 0), [1, 2, 3, 1, 1])
        self.assertEqual(pattern(1, 10), [3, 2, 4, 5, 3])
        self.assertEqual(pattern(1, 14), [4, 4, 3, 5, 4])
        self.assertEqual(pattern(2, 12), [4, 5, 4, 4, 4])
        self.assertEqual(pattern(2, 13), [4, 5, 3, 4, 4])
        self.assertEqual(pattern(3, 9), [5, 4, 3, 4, 5])
        self.assertEqual(pattern(3, 11), [5, 1, 4, 4, 4])
        self.assertEqual(pattern(3, 12), [5, 3, 4, 4, 5])
        self.assertEqual(pattern(4, 10), [3, 2, 5, 4, 3])
        self.assertEqual(pattern(4, 11), [4, 1, 5, 4, 4])
        self.assertEqual(pattern(4, 14), [4, 4, 3, 4, 4])

    def test_out_of_range_meters_are_clamped(self):
        pattern = battle_utils.get_dm20_tag_pattern
        self.assertEqual(pattern(0, -3), pattern(1, 0))
        self.assertEqual(pattern(9, 99), pattern(4, 14))

    def test_below_nine_taps_the_first_meter_changes_nothing(self):
        for taps in range(9):
            rows = {tuple(battle_utils.get_dm20_tag_pattern(arrows, taps)) for arrows in (1, 2, 3, 4)}
            self.assertEqual(len(rows), 1, taps)

    def test_only_tag_battles_have_the_critical(self):
        for meter in range(15):
            self.assertNotIn(battle_utils.DM20_CRITICAL,
                             battle_utils.get_dm20_single_battle_attack_pattern(meter))
        criticals = sum(1 for arrows in (1, 2, 3, 4) for taps in (9, 10, 11, 12, 13)
                        for value in battle_utils.get_dm20_tag_pattern(arrows, taps) if value == 5)
        self.assertEqual(criticals, 11)                                 # the picture's yellow cells

    def test_the_older_list_agrees_but_for_one_cell(self):
        """`tag` (no doubles: 1 weak, 2 strong, 3 critical) is the same
        table; the picture differs from it at 2 arrows / 13-14 taps only."""
        kind = {1: 1, 2: 2, 3: 1, 4: 2, 5: 3}
        differ = []
        for entry in battle_utils.load_dm20_tag_patterns():
            ours = [kind[v] for v in battle_utils.get_dm20_tag_pattern(entry["bar1"] + 1, entry["taps"][0])]
            if ours != entry["pattern"]:
                differ.append((entry["bar1"] + 1, entry["taps"]))
        self.assertEqual(differ, [(2, [13, 14])])


class FakeManager:
    ui_scale = 1
    theme = "GREEN"

    def load_sprite_integer_scaling(self, *args, **kwargs):
        return pygame.Surface((24, 24))

    def get_theme_colors(self):
        return {}


class Wall(WallAttack, Training):
    def check_victory(self):
        return True

    def get_attack_count(self):
        return 1


def sprite(color):
    surface = pygame.Surface((24, 24), pygame.SRCALPHA)
    surface.fill(color)
    return surface


class WallAttackTests(unittest.TestCase):
    def setUp(self):
        self.clock = [0]
        patch = mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: self.clock[0])
        patch.start()
        self.addCleanup(patch.stop)
        self.sound = SimpleNamespace(play=mock.Mock(), stop=mock.Mock(), is_playing=lambda *_: False,
                                     get_duration=lambda *_: 0)
        patch = mock.patch.object(runtime_globals, "game_sound", self.sound)
        patch.start()
        self.addCleanup(patch.stop)
        self.pets = [SimpleNamespace(module="DM20", atk_main=MAIN, atk_alt=ALT, atk_alt_2=0, stage=5, level=1),
                     SimpleNamespace(module="DM20", atk_main=MAIN, atk_alt=0, atk_alt_2=0, stage=5, level=1)]
        patch = mock.patch("training.training.get_training_targets", lambda: list(self.pets))
        patch.start()
        self.addCleanup(patch.stop)
        # The DM20 module keeps its weak shot in atk_alt
        patch = mock.patch("training.dm20_wall.get_module", lambda name: SimpleNamespace(battle_protocol="DM20"))
        patch.start()
        self.addCleanup(patch.stop)
        self.main, self.alt = sprite((255, 0, 0)), sprite((0, 0, 255))
        with mock.patch("training.training.module_attack_sprites", lambda m: {}), \
                mock.patch("training.training.module_crit_attack_sprites", lambda m: {}):
            self.training = Wall(FakeManager())
        self.training.get_attack_sprite = lambda pet, attack_id: {MAIN: self.main, ALT: self.alt}.get(attack_id)

    def test_the_five_attacks(self):
        from battle.combat_constants import SHOT_GAP
        training, pet = self.training, self.pets[0]
        double = (24 + 24 // 3, 2 * 24 + SHOT_GAP)                      # one under the other
        self.assertIs(training.dm20_shot(pet, 1), self.alt)             # weak: the DM20's atk_alt
        self.assertIs(training.dm20_shot(pet, 2), self.main)            # strong: atk_main
        self.assertEqual(training.dm20_shot(pet, 3).get_size(), double)
        self.assertEqual(training.dm20_shot(pet, 4).get_size(), double)
        self.assertIsNot(training.dm20_shot(pet, 3), training.dm20_shot(pet, 4))
        critical = training.dm20_shot(pet, 5)
        self.assertEqual(training.shot_power(critical), 3)
        self.assertEqual(critical.get_size(), (24 + 2, 48 + 2))        # the device's 8x16 dots, rimmed
        self.assertIs(training.dm20_shot(self.pets[1], 5), critical)    # one sprite for every Digimon

    def test_a_digimon_with_one_sprite_tells_them_apart_by_count(self):
        training, pet = self.training, self.pets[1]
        self.assertIs(training.dm20_shot(pet, 1), self.main)
        self.assertIs(training.dm20_shot(pet, 2), self.main)
        from battle.combat_constants import SHOT_GAP
        self.assertEqual(training.dm20_shot(pet, 4).get_size(), (24 + 24 // 3, 2 * 24 + SHOT_GAP))

    def play(self, training):
        training.phase = "attack_move"
        phases = []
        for _ in range(900):
            self.clock[0] += 33
            training.fx.update()
            training.move_attacks()
            phases.append((training.phase, training.attack_phase))
            if training.phase != "attack_move":
                break
        return phases

    def test_every_digimon_throws_every_attack_at_its_wall(self):
        training = self.training
        training.prepare_wall_attack([4, 1, 4, 4, 4], 1)
        self.assertEqual(len(training.attack_positions), 2)             # the pet step: the first attack
        self.assertEqual([[lane for _s, lane in wave] for wave in training.wall_waves], [[0, 1]] * 5)
        phases = self.play(training)
        self.assertEqual(training.phase, "result")
        self.assertNotIn("impact", [phase for phase, _step in phases])
        self.assertEqual(sorted(training.wall_first_hit), [0, 1])
        self.assertEqual(self.sound.play.call_args_list.count(mock.call("attack_hit")), 5)
        self.assertEqual(training.wall_state, 1)

    def test_in_turns_one_digimon_throws_each_attack(self):
        """Tag Training: the first view's attack is every Digimon's (owner,
        2026-11-24), the wall's five come in turns."""
        training = self.training
        training.prepare_wall_attack([5, 3, 4, 4, 5], 3, turns=True)
        self.assertEqual(len(training.attack_positions), 2)
        self.assertIsNone(training.acting_pets)
        self.assertEqual([[lane for _s, lane in wave] for wave in training.wall_waves],
                         [[0], [1], [0], [1], [0]])
        self.play(training)
        self.assertEqual(training.phase, "result")
        self.assertIsNone(training.acting_pets)
        self.assertEqual(training.wall_state, 2)

    def test_what_is_left_of_the_wall(self):
        training = self.training
        for grade, state in ((0, 0), (1, 1), (2, 2), (3, 2)):
            training.prepare_wall_attack([1, 1, 3, 1, 1], grade)
            self.assertEqual(training.wall_state, state)

    def test_the_hits_two_pictures_hold_a_fifth_of_a_second_or_more(self):
        self.assertGreaterEqual(WallAttack.DAMAGE_STEPS / 30, 0.2)

    def test_it_draws_with_and_without_flashy_effects(self):
        training = self.training
        saved = game_globals.configuration.flashy_animations
        self.addCleanup(lambda: setattr(game_globals.configuration, "flashy_animations", saved))
        training._init_pet_sprite_cache = lambda: None
        screen = pygame.Surface((240, 240))
        for flashy in (True, False):
            game_globals.configuration.flashy_animations = flashy
            training.prepare_wall_attack([4, 4, 3, 4, 4], 3)
            training.phase = "attack_move"
            training.attack_phase = 2
            training.wall_start = training.fx.tick
            for _ in range(200):
                self.clock[0] += 33
                training.fx.update()
                training.move_attacks()
                training.draw_wall_step(screen)
                if training.phase != "attack_move":
                    break
            training.draw_wall_outcome(screen)
            self.assertEqual(training.phase, "result")


class TagMeterTests(unittest.TestCase):
    def setUp(self):
        self.clock = [0]
        patch = mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: self.clock[0])
        patch.start()
        self.addCleanup(patch.stop)
        patch = mock.patch.object(runtime_globals, "game_sound", SimpleNamespace(play=mock.Mock()))
        patch.start()
        self.addCleanup(patch.stop)

    def test_it_runs_up_and_down(self):
        from ui.minigames.tag_meter import STEP_MS, TagMeter
        self.assertEqual([TagMeter.level_at(k * STEP_MS) for k in range(8)], [1, 2, 3, 4, 3, 2, 1, 2])
        self.assertGreaterEqual(STEP_MS, 200)                           # the flash rule

    def test_a_press_stops_it_where_it_is(self):
        from ui.minigames.tag_meter import STEP_MS, TagMeter
        meter = TagMeter()
        self.clock[0] += 2 * STEP_MS + 10
        self.assertTrue(meter.handle_event(("A", None)))
        self.assertTrue(meter.frozen)
        self.assertEqual(meter.level, 3)
        self.clock[0] += 5 * STEP_MS
        meter.update()
        self.assertEqual(meter.level, 3)
        self.assertFalse(meter.handle_event(("A", None)))               # a second press is the bar's
        meter.draw(pygame.Surface((240, 240)))


class ReadyLetters(unittest.TestCase):
    def test_ready_is_the_devices_own(self):
        """READY! as the devices write it: the owner's extracted sprite
        (30 x 7 dots, three pixels a dot), dot for dot."""
        from ui.banners.dm20_oem import GLYPHS, SET
        path = os.path.join(REPO_ROOT, "utilities", "DM20", "originals", "minigames", "ready.png")
        if not os.path.exists(path):
            self.skipTest("utilities/ not present")
        art = pygame.image.load(path)
        rows = ["".join("#" if art.get_at((x * 3 + 1, y * 3 + 1))[3] > 128 else "." for x in range(30))
                for y in range(7)]
        ours = [""] * 7
        for index, ch in enumerate("READY!"):
            for j in range(7):
                ours[j] += ("." if index else "") + GLYPHS[ch][j]
        self.assertEqual(ours, rows)
        self.assertIs(SET["ready"].glyphs, GLYPHS)
        for name in ("bad", "good", "great", "excellent"):
            self.assertTrue(all(ch in GLYPHS for ch in SET[name].word), name)


if __name__ == "__main__":
    unittest.main()
