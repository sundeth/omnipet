"""The Digimon Twin's charge and training (owner, 2026-11-11: "it has a
"charge" phase for every attack, training has 3 waves").

The rules are the device's, read by the owner one press count at a time
(utilities/TWIN/datagathering.txt; TWIN_RESEARCH "Training, read off the
device") and nhoko's guide for the score: they are written out here again, as
tables, so a change to ``ui.minigames.twin_charge`` that moves a threshold
shows as a number. Also here: the charge component on a clock (the call, the
2 s window, the pause; presses count in the window only), the shots' sprites
(weak ``atk_main``, strong ``atk_alt`` on the Twin), the banners' device
screens dot for dot against the owner's drawings, and the flash rule's
constants (minigame-rework.md, "Flash safety").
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
pygame.display.set_mode((1, 1))

from core import game_globals, runtime_globals  # noqa: E402

runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
runtime_globals.UI_SCALE = 1

from ui.banners import twin as banners  # noqa: E402
from ui.minigames import twin_charge as tc  # noqa: E402
from ui.minigames.twin_charge import DOUBLE, HYPER, SINGLE, SUPER, TwinCharge  # noqa: E402

ORIGINALS = os.path.join(REPO_ROOT, "utilities", "TWIN", "originals", "minigames")
MODULE = os.path.join(REPO_ROOT, "modules", "TWIN", "monster.json")
NHOKO = os.path.join(REPO_ROOT, "utilities", "TWIN", "sources", "nhoko_twin_guide.html")

#: The owner's readings, presses -> (shot, arrows): YukimiBotamon (Baby I,
#: 2026-11-01), then Gaomon and Agumon (Child, 2026-11-02)
BABY_I = {0: (SINGLE, 0), 1: (SINGLE, 0), 2: (SUPER, 0), 3: (SUPER, 1), 4: (SUPER, 1), 5: (DOUBLE, 1),
          6: (DOUBLE, 2), 7: (DOUBLE, 2), 8: (DOUBLE, 2), 9: (HYPER, 3), 10: (HYPER, 3), 11: (HYPER, 3),
          12: (HYPER, 4), 13: (HYPER, 4), 14: (HYPER, 4)}
CHILD = {**BABY_I, 9: (DOUBLE, 3)}
#: Turn packets a Twin sent in the owner's battles of 2026-11-04 with the
#: presses noted (TWIN_RESEARCH "The first battle recorded whole"; a Child):
#: the value's low two bits are the shot
TURNS = (("0007", 0), ("F017", 3), ("A067", 5), ("F017", 3), ("E027", 6), ("E027", 5), ("D037", 10),
         ("C047", 0), ("B057", 4), ("8087", 0))


def pet(name="Gaomon", module="TWIN", stage=3, main=3, alt=18):
    return SimpleNamespace(name=name, module=module, stage=stage, atk_main=main, atk_alt=alt)


class FakeClock:
    """pygame.time.get_ticks under the test's hand."""

    def __init__(self, case):
        self.now = 1000
        patch = mock.patch.object(pygame.time, "get_ticks", lambda: self.now)
        patch.start()
        case.addCleanup(patch.stop)

    def advance(self, ms):
        self.now += ms


class TwinRuleTests(unittest.TestCase):
    def test_the_presses_pick_the_shot_as_the_owner_read_them(self):
        for name, table, hyper in (("Baby I", BABY_I, 9), ("Child", CHILD, 10)):
            for presses, (shot, arrows) in table.items():
                with self.subTest(stage=name, presses=presses):
                    self.assertEqual(tc.shot_for(presses, hyper), shot)
                    self.assertEqual(tc.arrows_for(presses), arrows)

    def test_the_arrows_stop_at_four(self):
        self.assertEqual(tc.MAX_ARROWS, 4)
        self.assertEqual([tc.arrows_for(n) for n in (12, 15, 30, 99)], [4, 4, 4, 4])

    def test_a_later_stage_needs_more_presses_for_its_hyper_only(self):
        for hyper in (12, 13, 14, 15):
            with self.subTest(hyper=hyper):
                self.assertEqual(tc.shot_for(hyper - 1, hyper), DOUBLE)
                self.assertEqual(tc.shot_for(hyper, hyper), HYPER)
                # The lower thresholds are the measured ones at every stage (inferred)
                self.assertEqual([tc.shot_for(n, hyper) for n in (1, 2, 4, 5)], [SINGLE, SUPER, SUPER, DOUBLE])

    def test_a_shot_is_numbered_as_the_wire_numbers_it(self):
        """The low two bits of a turn packet's value are the shot the
        presses gave (0 Single .. 3 Hyper)."""
        for packet, presses in TURNS:
            with self.subTest(packet=packet, presses=presses):
                value = int(packet[1:3], 16)
                self.assertEqual(sum(int(d, 16) for d in packet) % 16, 7, "the packet's check")
                self.assertEqual(tc.shot_for(presses, 10), value & 3)

    def test_the_score_and_its_bands_are_nhokos(self):
        self.assertEqual(tc.SHOT_SCORE, (0, 1, 2, 4))
        self.assertEqual(tc.SHOT_DAMAGE, (1, 2, 3, 4))
        self.assertEqual(tc.SHOT_NAMES, ("Single", "Super", "Double", "Hyper"))
        bands = {0: 0, 1: 0, 2: 0, 3: 1, 4: 1, 5: 1, 6: 2, 7: 2, 8: 2, 9: 3, 10: 3, 11: 3, 12: 3}
        for score, grade in bands.items():
            with self.subTest(score=score):
                self.assertEqual(tc.grade_of(score), grade)
        self.assertEqual(tc.score_of([HYPER, HYPER, HYPER]), 12)
        self.assertEqual(tc.score_of([SUPER, DOUBLE, SINGLE]), 3)
        # Every grade can be reached with three shots, and three of a kind
        # land on the band the device's own special rows start from
        self.assertEqual({tc.grade_of(tc.score_of([a, b, c]))
                          for a in range(4) for b in range(4) for c in range(4)}, {0, 1, 2, 3})
        self.assertEqual([tc.grade_of(tc.score_of([shot] * 3)) for shot in range(4)], [0, 1, 2, 3])

    def test_the_battle_damage_is_the_protocols(self):
        from battle.sim.protocol_constants import TWIN
        for shot in range(4):
            self.assertEqual(TWIN.HIT_DAMAGE[tc.pattern_value(shot)], tc.SHOT_DAMAGE[shot])

    def test_the_hyper_threshold_is_10_at_every_stage(self):
        """Owner, 2026-11-24: the thresholds stay constant (the Children's 10;
        the Baby I's 9 of 2026-11-01 is the conflict, settled towards 10)."""
        for name, stage in (("YukimiBotamon", 1), ("Nyaromon", 2), ("Gaomon", 3), ("Agumon", 3),
                            ("GeoGreymon", 4), ("Vegiemon", 4), ("Piximon", 5), ("VictoryGreymon", 6)):
            with self.subTest(name):
                self.assertEqual(tc.hyper_presses(pet(name, stage=stage)), 10)
        for stage in range(9):
            self.assertEqual(tc.hyper_presses(pet("Agumon", module="DMC", stage=stage)), 10)
        self.assertEqual(tc.hyper_presses(), tc.DEFAULT_HYPER)

    def test_the_vegiemon_battles_fit_the_constant_thresholds(self):
        """527-533 (an Adult): 0 arrows Single, 2 arrows Double, 4 arrows Hyper,
        and 3 arrows a Double three times (9 presses; at 10-11 it is a Hyper).
        The one note that fits no threshold, 529's 1 arrow (3-5 presses) for a
        Single, is in TWIN_RESEARCH."""
        for arrows, shot in ((0, SINGLE), (2, DOUBLE), (3, DOUBLE), (4, HYPER)):
            presses = range(arrows * tc.ARROW_PRESSES,
                            arrows * tc.ARROW_PRESSES + (3 if arrows < tc.MAX_ARROWS else 10))
            self.assertIn(shot, {tc.shot_for(n, tc.hyper_presses()) for n in presses}, arrows)
        self.assertEqual(tc.shot_for(9, tc.hyper_presses()), DOUBLE)
        self.assertEqual(tc.arrows_for(9), 3)
        self.assertNotIn(SINGLE, {tc.shot_for(n, tc.hyper_presses()) for n in (3, 4, 5)})


class TwinChargeTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock(self)
        sound = mock.patch.object(runtime_globals, "game_sound", mock.Mock(), create=True)
        sound.start()
        self.addCleanup(sound.stop)
        self.charge = TwinCharge(None)

    def test_the_times_are_the_recordings(self):
        self.assertEqual((tc.ALERT_MS, tc.WINDOW_MS, tc.SETTLE_MS), (250, 2000, 500))

    def test_it_runs_the_call_the_window_and_the_pause(self):
        charge = self.charge
        self.assertEqual(charge.stage(), "idle")
        self.assertFalse(charge.is_done())
        charge.start(10)
        steps = ((0, "alert"), (tc.ALERT_MS - 1, "alert"), (1, "window"), (tc.WINDOW_MS - 1, "window"),
                 (1, "settle"), (tc.SETTLE_MS - 1, "settle"), (1, "done"))
        for ms, stage in steps:
            self.clock.advance(ms)
            with self.subTest(elapsed=charge.elapsed()):
                self.assertEqual(charge.stage(), stage)
        self.assertTrue(charge.is_done())

    def test_presses_count_in_the_window_only(self):
        charge = self.charge
        charge.start(10)
        self.assertTrue(charge.handle_event(("A", None)), "a press during the call is taken, not counted")
        self.assertEqual(charge.presses, 0)
        self.clock.advance(tc.ALERT_MS)
        for n in range(1, 11):
            charge.handle_event(("A", None) if n % 2 else ("LCLICK", {"pos": (120, 120)}))
            self.assertEqual(charge.presses, n)
            self.assertEqual(charge.arrows, n // 3)
        self.assertFalse(charge.handle_event(("UP", None)))
        self.assertFalse(charge.handle_event(("B", None)))
        self.clock.advance(tc.WINDOW_MS)
        charge.handle_event(("A", None))
        self.assertFalse(charge.press())
        self.assertEqual(charge.presses, 10)
        self.assertEqual(charge.shot(), HYPER)
        self.assertEqual(charge.shot(13), DOUBLE, "the same presses, an Adult's threshold")

    def test_a_new_charge_starts_empty(self):
        charge = self.charge
        charge.start(9)
        self.clock.advance(tc.ALERT_MS)
        for _ in range(9):
            charge.press()
        self.assertEqual(charge.shot(), HYPER)
        self.clock.advance(tc.WINDOW_MS + tc.SETTLE_MS)
        self.assertTrue(charge.is_done())
        charge.start(10)
        self.assertEqual((charge.presses, charge.arrows, charge.stage()), (0, 0, "alert"))
        self.assertEqual(charge.shot(), SINGLE)

    def test_no_press_ends_on_a_single(self):
        self.charge.start(10)
        self.clock.advance(tc.ALERT_MS + tc.WINDOW_MS + tc.SETTLE_MS)
        self.assertTrue(self.charge.is_done())
        self.assertEqual(self.charge.shot(), SINGLE)

    def test_it_stands_beside_its_digimon_as_on_the_devices_screen(self):
        """The Twin's screen is 24 dots: the stack's six, two clear, the
        Digimon's sixteen; the stack's foot is the Digimon's."""
        charge = self.charge
        self.assertEqual(charge.dot, 3)
        self.assertEqual(charge.beside((100, 50, 48, 48)), (100 - 15, 98))
        self.assertEqual(charge.beside((100, 50, 48, 48), towards="right"), (148 + 15, 98))
        self.assertEqual((6 + charge.GAP_DOTS + 16), banners.DOTS_W)

    def draw_at(self, flashy, in_training=True, scale=1):
        runtime_globals.UI_SCALE = scale
        self.addCleanup(setattr, runtime_globals, "UI_SCALE", 1)
        config = mock.patch.object(game_globals, "configuration",
                                   SimpleNamespace(flashy_animations=flashy), create=True)
        config.start()
        self.addCleanup(config.stop)
        charge = self.charge
        charge.in_training = in_training
        surface = pygame.Surface((240 * scale, 240 * scale))
        ground = (10, 200, 10)
        seen = {}

        def look(stage):
            surface.fill(ground)
            charge.update()
            charge.draw(surface, (120 * scale, 150 * scale))
            self.assertEqual(charge.stage(), stage)
            box = pygame.Rect(0, 0, 240 * scale, 240 * scale)
            colours = {tuple(surface.get_at((x, y)))[:3] for x in range(box.x, box.w, scale)
                       for y in range(box.y, box.h, scale)}
            seen[stage] = colours - {ground}
        charge.start(10)
        look("alert")
        self.clock.advance(tc.ALERT_MS)
        for _ in range(7):
            charge.press()
        self.clock.advance(400)                    # past the pop of the arrow just won
        look("window")
        self.clock.advance(tc.WINDOW_MS)
        look("settle")
        self.clock.advance(tc.SETTLE_MS)
        look("done")
        return seen

    def test_it_draws_the_call_then_the_arrows(self):
        for scale in (1, 3):
            with self.subTest(scale=scale):
                seen = self.draw_at(flashy=True, scale=scale)
                self.assertTrue(seen["alert"], "the call's mark")
                self.assertTrue(seen["window"], "the arrows")
                self.assertTrue(seen["settle"], "the arrows held")
                self.assertFalse(seen["done"])

    def test_flashy_off_shows_only_what_the_device_does(self):
        """Two arrows for seven presses, in the art's own colours; no empty
        slot, no part-filled arrow, no timer; nothing once the window closes."""
        seen = self.draw_at(flashy=False, in_training=False)
        art = {c for name in ("arrow_1", "arrow_2") for row in tc.dots(name) for c in row if c}
        self.assertEqual(seen["window"], art | {tc.INK})
        self.assertFalse(seen["settle"], "the arrows go with the window")
        mark = {c for row in tc.dots("alert") for c in row if c}
        self.assertEqual(seen["alert"], mark | {tc.INK})

    def test_panic_shows_its_mark_then_four_arrows_escape_it(self):
        """A battle's Digimon in Panic (owner, 2026-12-07): Panic's mark a
        little while, no call; then the minigame as any, each press the
        Event's laugh. 4 arrows escape it (a Hyper goes out), less does not
        (a Single, and it is hit)."""
        runtime_globals.UI_SCALE = 1
        config = mock.patch.object(game_globals, "configuration",
                                   SimpleNamespace(flashy_animations=False), create=True)
        config.start()
        self.addCleanup(config.stop)
        charge = self.charge
        charge.start(10, panicked=True)
        runtime_globals.game_sound.play.assert_not_called()
        surface = pygame.Surface((240, 240))
        mark = {c for row in tc.dots("panic") for c in row if c} | {tc.INK}

        def colours():
            surface.fill((10, 200, 10))
            charge.update()
            charge.draw(surface, (120, 150))
            return {tuple(surface.get_at((x, y)))[:3] for x in range(240) for y in range(240)} - {(10, 200, 10)}

        def art(count):
            return {c for i in range(1, count + 1) for row in tc.dots("arrow_%d" % i) for c in row if c}
        self.assertEqual(colours(), mark)
        self.clock.advance(tc.ALERT_MS)
        for _ in range(10):
            self.assertTrue(charge.handle_event(("A", {})))
        runtime_globals.game_sound.play.assert_called_with(TwinCharge.PANIC_PRESS_SOUND)
        self.assertEqual(runtime_globals.game_sound.play.call_count, 10, "the laugh, a press each")
        self.assertNotIn(mock.call(TwinCharge.PRESS_SOUND, loops=-1),
                         runtime_globals.game_sound.play.call_args_list)
        self.assertEqual(colours(), art(3) | {tc.INK}, "the arrows, as any charge")
        # A Hyper's presses are not enough: 3 arrows, no escape, a Single goes out
        self.assertEqual(charge.shot(), HYPER)
        self.assertFalse(charge.recovered)
        self.assertEqual(charge.battle_shot(), SINGLE)
        for _ in range(2):
            charge.press()
        self.assertTrue(charge.recovered, "4 arrows: 12 presses")
        self.assertEqual(charge.battle_shot(), HYPER)
        self.assertEqual(colours(), art(4) | {tc.INK})
        # Not in Panic: recovered from the start, the call sounds, the shot is the charge's
        charge.start(10)
        self.assertTrue(charge.recovered)
        runtime_globals.game_sound.play.assert_called_with(TwinCharge.CALL_SOUND)
        self.clock.advance(tc.ALERT_MS)
        for _ in range(5):
            charge.press()
        self.assertEqual(charge.battle_shot(), charge.shot())

    def test_a_battle_gets_no_helpers(self):
        with_helpers = self.draw_at(flashy=False, in_training=True)["window"]
        self.clock.advance(5000)
        self.charge = TwinCharge(None)
        without = self.draw_at(flashy=False, in_training=False)["window"]
        self.assertTrue(with_helpers - without, "training's button")


class TwinShotTests(unittest.TestCase):
    """Which sprites a shot throws (TwinTraining.weak_and_strong, twin_shot)."""

    def setUp(self):
        from training.twin_training import TwinTraining
        self.cls = TwinTraining
        self.stub = SimpleNamespace(
            get_attack_sprite=lambda pet, attack_id: f"atk{attack_id}" if attack_id else None,
            shot=lambda sprite, count=1: (sprite, count))
        self.stub.weak_and_strong = lambda pet: self.cls.weak_and_strong(self.stub, pet)

    def with_protocol(self, protocol):
        patch = mock.patch("training.twin_training.get_module",
                           return_value=SimpleNamespace(battle_protocol=protocol))
        patch.start()
        self.addCleanup(patch.stop)

    def test_on_the_twin_the_weak_shot_is_atk_main(self):
        self.with_protocol("TWIN")
        gaomon = pet("Gaomon", main=3, alt=18)
        self.assertEqual(self.cls.weak_and_strong(self.stub, gaomon), ("atk3", "atk18"))
        shots = [self.cls.twin_shot(self.stub, gaomon, shot) for shot in range(4)]
        self.assertEqual(shots, [("atk3", 1), ("atk18", 1), ("atk3", 2), ("atk18", 2)])

    def test_a_ver20th_digimon_keeps_its_own_weak_shot(self):
        self.with_protocol("DM20")
        self.assertEqual(self.cls.weak_and_strong(self.stub, pet(module="DM20", main=5, alt=9)), ("atk9", "atk5"))

    def test_a_digimon_with_one_sprite_throws_it_once_or_twice(self):
        self.with_protocol("TWIN")
        lone = pet(main=10, alt=0)
        shots = [self.cls.twin_shot(self.stub, lone, shot) for shot in range(4)]
        self.assertEqual(shots, [("atk10", 1), ("atk10", 1), ("atk10", 2), ("atk10", 2)])

    def test_the_pattern_values_are_the_ladders(self):
        self.assertEqual([tc.pattern_value(shot) for shot in range(4)], [1, 2, 3, 4])


def original_rows(name, block):
    art = pygame.image.load(os.path.join(ORIGINALS, name + ".png")).convert_alpha()
    rows = []
    for y in range(art.get_height() // block):
        row = ""
        for x in range(art.get_width() // block):
            c = art.get_at((x * block + block // 2, y * block + block // 2))
            row += "#" if c[3] > 127 and c[0] + c[1] + c[2] < 384 else "."
        rows.append(row)
    return tuple(rows)


class TwinBannerTests(unittest.TestCase):
    @unittest.skipUnless(os.path.isdir(ORIGINALS), "the Twin's originals are not present")
    def test_the_screens_are_the_devices_dot_for_dot(self):
        for name, rows, block in (("ready", banners.TWIN_READY, 3), ("start", banners.TWIN_START, 3),
                                  ("win", banners.TWIN_WIN, 1), ("lose", banners.TWIN_LOSE, 1)):
            with self.subTest(screen=name):
                self.assertEqual(rows, original_rows(name, block))

    def test_the_screens_are_the_twins_24_by_16(self):
        for rows in (banners.TWIN_READY, banners.TWIN_START, banners.TWIN_WIN, banners.TWIN_LOSE):
            self.assertEqual((len(rows), {len(row) for row in rows}), (16, {24}))

    def test_the_letters_the_device_has_are_its_own(self):
        ready = dict(zip("READY", (g for _c, g in banners.cut_letters(banners.TWIN_READY, *banners.READY_WORD))))
        start = dict(zip("START", (g for _c, g in banners.cut_letters(banners.TWIN_START, *banners.START_WORD))))
        for letter, glyph in list(ready.items()) + list(start.items()):
            with self.subTest(letter=letter):
                self.assertEqual(banners.GLYPHS[letter], glyph)

    def test_every_letter_is_nine_rows(self):
        for letter, glyph in banners.GLYPHS.items():
            self.assertEqual((len(glyph), len({len(row) for row in glyph})), (banners.WORD_ROWS, 1), letter)

    def test_the_set_has_every_banner_a_training_plays(self):
        for name in ("ready", "bad", "good", "great", "excellent", "megahit"):
            self.assertTrue(hasattr(banners.SET[name], "draw"), name)

    def test_the_banners_are_the_games_normal_ones(self):
        """Owner, 2026-11-11: "the checkered ready and result phases dont
        look good, use normal sprites like the rest of the game": a word on a
        band (minigame_banners.Banner), in the Twin's own letters."""
        from ui.components.minigame_banners import BLOCK, GAP, LONG_BLOCK, Banner, trim
        for name in ("ready", "bad", "good", "great", "excellent"):
            banner = banners.SET[name]
            with self.subTest(banner=name):
                self.assertIs(type(banner), Banner)
                self.assertIs(banner.glyphs, banners.GLYPHS)
                block = BLOCK if len(banner.word) <= 6 else LONG_BLOCK
                width = sum(len(trim(banners.GLYPHS[ch])[0]) * block for ch in banner.word) \
                    + GAP * (len(banner.word) - 1)
                self.assertLessEqual(width, 232)                    # the word fits the 240 layout
                self.assertLessEqual(banners.WORD_ROWS * block, 56)  # and the band's 64 rows


class TwinFlashRuleTests(unittest.TestCase):
    """minigame-rework.md, "Flash safety": a state lasts 0.2 s or more, a
    one-off flash 0.1 s at most, and nothing that lights is bigger than
    1/16 of the screen (60 x 60 at 240)."""

    STEP_MS = 1000 / 30

    def test_the_call_is_a_state_not_a_flash(self):
        self.assertGreaterEqual(tc.ALERT_MS, 200)

    def test_an_arrow_won_is_lit_a_tenth_of_a_second(self):
        self.assertLessEqual(TwinCharge.POP_STEPS * self.STEP_MS, 100 + 1)

    def test_what_lights_is_small(self):
        charge = TwinCharge(None)
        arrow = tc.picture("arrow_1", charge.dot, 1, "lit")
        self.assertLessEqual(arrow.get_width() * arrow.get_height(), 60 * 60 // 4)

    def test_readys_steps_are_the_beeps(self):
        from ui.components.minigame_banners import beat_steps
        beats = (0.0, 1.0, 2.0, 3.0)
        lit = [beat_steps(beats, t, tc.MAX_ARROWS) for t in (-0.1, 0.0, 0.5, 1.0, 2.0, 2.9, 3.0, 3.9)]
        self.assertEqual(lit, [0, 1, 1, 2, 3, 3, 4, 4])

    def test_readys_word_has_landed_by_a_third_of_a_second(self):
        from ui.components.minigame_banners import letter_timing
        start, stagger, drop = letter_timing((0.0, 1.0, 2.0, 3.0))
        self.assertLessEqual(start + stagger * (len(banners.SET["ready"].word) - 1) + drop, 0.35)

    def test_the_call_sounds_the_alert_and_is_cut_with_the_window(self):
        """Owner, 2026-11-11: "we should play the alert sound on every round
        when the sprite appears"."""
        from unittest import mock
        import pygame
        from core import runtime_globals
        sound = mock.Mock()
        clock = [1000]
        with mock.patch.object(runtime_globals, "game_sound", sound), \
                mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: clock[0]):
            charge = TwinCharge(None)
            charge.start()
            sound.play.assert_called_once_with(TwinCharge.CALL_SOUND)
            clock[0] += tc.ALERT_MS + tc.WINDOW_MS - 50
            charge.update()
            sound.stop.assert_not_called()
            clock[0] += 100
            charge.update()
            sound.stop.assert_called_once_with(TwinCharge.CALL_SOUND)
            # the window closing sounds the rising run, once (round 13)
            self.assertEqual(sound.play.call_args_list[-1], mock.call(TwinCharge.CHARGED_SOUND))
            charge.update()
            self.assertEqual(sound.play.call_count, 2)
            quiet = TwinCharge(None)
            quiet.start(sound=False)
            clock[0] += tc.ALERT_MS + tc.WINDOW_MS + 10
            quiet.update()
            self.assertEqual(sound.play.call_count, 2)

    def test_the_training_has_three_rounds(self):
        from training.twin_training import TwinTraining
        self.assertEqual(TwinTraining.ROUNDS, 3)
        self.assertEqual(TwinTraining.BANNERS, "twin")
        self.assertEqual(TwinTraining.HUD_LABEL, "Score")


class CommandInBattle(unittest.TestCase):
    """Owner, 2026-11-11: "set it as the TWIN minigame (battle included)":
    the module's `battle_minigame` is Command, a battle's charge phase plays
    one charge, and its presses are graded as the shot they give."""

    def test_it_is_a_battle_minigame(self):
        from ui.minigames.minigame_session import MINIGAMES
        from training.training_modes import TRAINING_MODES
        self.assertIn("Command", MINIGAMES)
        self.assertEqual(TRAINING_MODES["twin"]["minigames"], ("Command",))

    def test_the_presses_are_graded_as_their_shot(self):
        from types import SimpleNamespace
        from ui.minigames.minigame_session import minigame_result
        pet = SimpleNamespace(module="TWIN", name="Agumon", stage=3)
        hyper = tc.hyper_presses(pet)
        for presses in (0, 1, tc.SUPER_AT, tc.DOUBLE_AT, hyper - 1, hyper, hyper + 4):
            self.assertEqual(minigame_result("Command", strength=presses, pet=pet),
                             tc.shot_for(presses, hyper), presses)
        self.assertEqual(minigame_result("Command", strength=0), tc.SINGLE)
        self.assertEqual(minigame_result("Command", strength=tc.DEFAULT_HYPER), tc.HYPER)

    def test_the_module_asks_for_it(self):
        import json
        path = os.path.join(REPO_ROOT, "modules", "TWIN", "module.json")
        if not os.path.exists(path):
            self.skipTest("modules folder not present")
        with open(path, encoding="utf-8-sig") as fh:
            self.assertEqual(json.load(fh)["battle_minigame"], "Command")


class AttackSounds(unittest.TestCase):
    """Owner, 2026-11-11: the attacks must sound like the devices'. Each
    wave plays its device's own: the Twin's single shot for one sprite, its
    double for two; the iC's normal attack, its critical for a Hyper."""

    def test_the_twin_sounds_its_single_and_its_double(self):
        from types import SimpleNamespace
        from training.twin_training import TwinTraining
        pet = object()
        training = TwinTraining.__new__(TwinTraining)
        training.pets = [pet]
        training.shots = {pet: [tc.SINGLE, tc.SUPER, tc.DOUBLE, tc.HYPER]}
        heard = []
        for index in range(4):
            training.current_wave_index = index
            heard.append(training.attack_sound())
        self.assertEqual(heard, ["twin_shot", "twin_shot", "twin_shot2", "twin_shot2"])

    def test_rpm_sounds_the_ics_attack_and_its_critical(self):
        from types import SimpleNamespace
        from training.rpm_training import RPMTraining
        pet = object()
        training = RPMTraining.__new__(RPMTraining)
        training.pets = [pet]
        training.patterns = {pet: [1, 2, 3, 4, 1]}
        heard = []
        for index in range(5):
            training.current_wave_index = index
            heard.append(training.attack_sound())
        self.assertEqual(heard, ["ic_shot"] * 3 + ["ic_crit", "ic_shot"])

    def test_the_sounds_are_there(self):
        for number in (37, 39, 40, 41):
            path = os.path.join(REPO_ROOT, "assets", "dmc_sounds", "%d.wav" % number)
            self.assertTrue(os.path.exists(path), path)



class TwinRound13(unittest.TestCase):
    """Owner, 2026-11-11 (round 13): "clicks sometimes dont get read, a
    buttom works fine in the minigame, also add the ready and button press
    sounds"."""

    def setUp(self):
        self.clock = FakeClock(self)
        self.sound = mock.Mock()
        patch = mock.patch.object(runtime_globals, "game_sound", self.sound, create=True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_drag_end_is_a_press(self):
        """A pointer that moves over 5 pixels between press and release makes
        a drag (input_manager); mashing a mouse or a screen does."""
        charge = TwinCharge(None)
        charge.start(10)
        self.clock.advance(tc.ALERT_MS)
        self.assertTrue(charge.handle_event(("DRAG_END", {"pos": (100, 100)})))
        charge.handle_event(("LCLICK", {"pos": (100, 100)}))
        charge.handle_event(("A", None))
        self.assertEqual(charge.presses, 3)

    def test_the_press_ticks_from_the_first_press_until_a_hold_after_the_last(self):
        charge = TwinCharge(None)
        charge.start(10)
        self.clock.advance(tc.ALERT_MS)
        self.sound.reset_mock()
        charge.handle_event(("A", None))
        self.sound.play.assert_called_once_with(TwinCharge.PRESS_SOUND, loops=-1)
        self.clock.advance(300)
        charge.handle_event(("A", None))
        self.assertEqual(self.sound.play.call_count, 1, "one loop, kept going")
        self.clock.advance(TwinCharge.PRESS_HOLD_MS - 1)
        charge.update()
        self.sound.stop.assert_not_called()
        self.clock.advance(2)
        charge.update()
        self.sound.stop.assert_called_once_with(TwinCharge.PRESS_SOUND)
        charge.handle_event(("A", None))
        self.assertEqual(self.sound.play.call_count, 2, "a press after a pause ticks again")

    def test_the_ticking_ends_with_the_window(self):
        charge = TwinCharge(None)
        charge.start(10)
        self.clock.advance(tc.ALERT_MS + tc.WINDOW_MS - 10)
        charge.handle_event(("A", None))
        self.clock.advance(20)
        charge.update()
        self.assertIn(mock.call(TwinCharge.PRESS_SOUND), self.sound.stop.call_args_list)
        self.assertEqual(self.sound.play.call_args_list[-1], mock.call(TwinCharge.CHARGED_SOUND))

    def test_a_silent_charge_makes_no_sound(self):
        """A battle's other side (start(sound=False))."""
        charge = TwinCharge(None)
        charge.start(10, sound=False)
        self.clock.advance(tc.ALERT_MS)
        charge.handle_event(("A", None))
        self.clock.advance(tc.WINDOW_MS + tc.SETTLE_MS)
        charge.update()
        self.sound.play.assert_not_called()

    def test_leaving_cuts_every_sound(self):
        charge = TwinCharge(None)
        charge.start(10)
        self.clock.advance(tc.ALERT_MS)
        charge.handle_event(("A", None))
        charge.stop_sound()
        stopped = [c.args[0] for c in self.sound.stop.call_args_list]
        self.assertIn(TwinCharge.CALL_SOUND, stopped)
        self.assertIn(TwinCharge.PRESS_SOUND, stopped)
        self.clock.advance(tc.WINDOW_MS + tc.SETTLE_MS)
        plays = self.sound.play.call_count
        charge.update()
        self.assertEqual(self.sound.play.call_count, plays, "nothing sounds after it")

    def test_the_training_sounds_the_twins_ready_and_results(self):
        from training.training import TRAINING_READY_SOUND, Training
        from training.twin_training import TwinTraining
        self.assertEqual((Training.READY_TUNE, Training.WIN_SOUND, Training.LOSE_SOUND),
                         (TRAINING_READY_SOUND, "attack_fail", "fail"))
        self.assertEqual((TwinTraining.READY_TUNE, TwinTraining.WIN_SOUND, TwinTraining.LOSE_SOUND),
                         ("twin_ready", "twin_happy", "twin_lose"))

    def test_a_command_battle_sounds_the_twins_ready(self):
        from battle.battle_encounter import BattleEncounter
        from training.training import TRAINING_READY_SOUND
        battle = BattleEncounter.__new__(BattleEncounter)
        with mock.patch.object(BattleEncounter, "_minigame", return_value="Command"):
            self.assertEqual(battle._ready_sound(), "twin_ready")
        with mock.patch.object(BattleEncounter, "_minigame", return_value="Dummy Bar"):
            self.assertEqual(battle._ready_sound(), TRAINING_READY_SOUND)

    def test_the_twin_ready_has_its_four_beeps(self):
        """Four beats for the banner's steps: the pulses inside a C5 (round
        14) are not beats of their own."""
        import wave
        from utils.sound_beats import beat_fractions
        path = os.path.join(REPO_ROOT, "assets", "dmc_sounds", "42.wav")
        with wave.open(path) as w:
            ms = w.getnframes() / w.getframerate() * 1000
        found = beat_fractions(path)
        self.assertEqual(len(found), 4)
        for got, want in zip(found, (0.0, 689.5, 1379.0, 2069.0)):
            self.assertAlmostEqual(got * ms, want, delta=25)

    def test_the_press_loops_on_whole_ticks(self):
        import wave
        with wave.open(os.path.join(REPO_ROOT, "assets", "dmc_sounds", "43.wav")) as w:
            ms = w.getnframes() / w.getframerate() * 1000
        self.assertAlmostEqual(ms / 36.7, 27, delta=0.01)


def _maker(folder, name):
    """A sound maker of utilities/<folder>/ (gitignored: skipped when absent)."""
    import importlib.util
    path = os.path.join(REPO_ROOT, "utilities", folder, name + ".py")
    if not os.path.exists(path):
        raise unittest.SkipTest(path + " is not here")
    import sys
    for extra in ("IC", "claude"):
        folder_path = os.path.join(REPO_ROOT, "utilities", extra)
        if folder_path not in sys.path:
            sys.path.insert(0, folder_path)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Round14(unittest.TestCase):
    """Owner, 2026-11-11 (round 14): "Command - the ready sound is more
    complex in the device"; RPM: "each character does its own shot, if at
    least one of them is shooting a crit, then we should play the crit
    sound"."""

    def test_each_ready_c5_is_three_pulses_and_a_hold(self):
        twin = _maker("TWIN", "make_twin_sounds")
        first = [n for n in twin.READY if n[0] < 600]
        self.assertEqual([(s, n) for s, n, _hz in first], [(0.0, 71.5), (78.5, 71.5), (157.0, 71.5), (235.5, 188.0)])
        self.assertEqual(len(twin.READY), 13)
        self.assertEqual(twin.READY[-1], (2069.0, 1020.0, twin.C6))

    def test_any_pets_critical_sounds_the_critical(self):
        from training.rpm_training import RPMTraining
        first, second = object(), object()
        training = RPMTraining.__new__(RPMTraining)
        training.pets = [first, second]
        training.patterns = {first: [1, 1, 2], second: [1, 4, 2]}
        heard = []
        for index in range(3):
            training.current_wave_index = index
            heard.append(training.attack_sound())
        self.assertEqual(heard, ["ic_shot", "ic_crit", "ic_shot"])

    def test_any_pets_double_sounds_the_double(self):
        from training.twin_training import TwinTraining
        first, second = object(), object()
        training = TwinTraining.__new__(TwinTraining)
        training.pets = [first, second]
        training.shots = {first: [tc.SINGLE, tc.SINGLE], second: [tc.SINGLE, tc.DOUBLE]}
        heard = []
        for index in range(2):
            training.current_wave_index = index
            heard.append(training.attack_sound())
        self.assertEqual(heard, ["twin_shot", "twin_shot2"])

    def test_rpm_ends_with_the_ics_results(self):
        from training.rpm_training import RPMTraining
        self.assertEqual((RPMTraining.WIN_SOUND, RPMTraining.LOSE_SOUND), ("ic_success", "ic_fail"))


if __name__ == "__main__":
    unittest.main()
