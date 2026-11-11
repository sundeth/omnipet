"""Classic Shuffle played through the training scene: each of the Digital
Monster Color's five trainings can be won and lost, and pays by outcome.

Owner, 2026-11-11: "only a max score is a win, otherwise its a loss"; "we
want to give the player one at random when he picks it". Each training is
started from the training menu with a party of real module pets (its own
device's first, then modules whose tables differ and an iC pet, which is
paid Fight Money) and played headless the way the player plays it:

* its max is grade 3 (EXCELLENT), a win, with the trophy the Dummy's top
  grade gives, and every pet's stats move as its own module.json says;
* anything else is grade 0 (BAD), a loss, paid as one: the bar stopped
  short, a tick or a number from the top, the count run out, the guard
  where the attack went;
* a play nobody plays still ends, and is never the max;
* a tap plays it as A does (touch mode), Ver.1's by the half of the screen;
* B leaves the play for the menu; the pick is the game's random numbers.

The expected numbers are read from the module files themselves
(minigame_driver.expected_training); the checks are
test_minigame_outcomes.MinigameOutcomeTests.check, the same every other
minigame is held to.
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, HERE)

import minigame_driver as md  # noqa: E402
import test_minigame_outcomes as outcomes  # noqa: E402

KEY = "classic_shuffle"
PARTY = ["DMC", "DM20", "DMGZ", "IC"]
HIGH, LOW = 0, 1


@unittest.skipUnless(md.has_modules(*PARTY), "modules folder not present")
class ClassicShuffleOutcomeTests(unittest.TestCase):
    #: The checks every minigame's outcome is held to
    check = outcomes.MinigameOutcomeTests.check

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        from models.game_pet import GamePet
        from training.classic_shuffle import ClassicShuffleTraining
        self.env.reset(seed=7)
        sleep = mock.patch.object(GamePet, "should_sleep", return_value=False)
        sleep.start()
        self.addCleanup(sleep.stop)
        quests = mock.patch("training.training.update_quest_progress")
        self.quests = quests.start()
        self.addCleanup(quests.stop)
        self.input_mode = None
        self.training_class = ClassicShuffleTraining
        self.addCleanup(lambda: setattr(ClassicShuffleTraining, "VERSION", None))

    # ------------------------------------------------------------ playing
    def start(self, version, party=None, seed=7):
        """The party in the save, then Classic Shuffle started from its menu
        button, *version* picked (None: at random)."""
        self.env.reset(seed=seed, input_mode=self.input_mode)
        self.quests.reset_mock()
        md.make_party(self.env, party or PARTY)
        self.fm_before = md.balance("IC", "Fight Money")
        self.training_class.VERSION = version
        run = md.MinigameRun(self.env, KEY)
        if version is not None:
            self.assertEqual(run.mode.version, version)
        return run

    def play(self, version, charge=None, party=None):
        run = self.start(version, party)
        run.until_charge()
        if charge is not None:
            charge(run)
        run.finish()
        return run

    def press(self, run):
        """A, or a tap in the middle of the screen in the pointer modes."""
        if self.input_mode is None:
            run.send("A")
        else:
            self.env.tap(run.game, (120, 120))

    def stop_at(self, run, level):
        """Stop a sweeping bar or number when it shows *level*."""
        play = run.mode.play
        run.until(lambda: play.strength == level and not play.done, what=f"level {level}")
        self.press(run)
        self.assertTrue(play.done)

    def mash(self, run, presses):
        for _ in range(presses):
            self.press(run)
            run.frames(2)

    def throw(self, run, aim, guard):
        """Ver.1: point at *aim* and throw, the mirror image guarding *guard*."""
        run.mode.guard = guard
        if self.input_mode is None:
            run.send("DOWN" if aim == LOW else "UP")
            run.send("A")
        else:
            self.env.tap(run.game, (120, 170 if aim == LOW else 70))
        self.assertTrue(run.mode.play.done)
        self.assertEqual(run.mode.play.aim, aim)

    # ================================================================ the max
    def test_ver1_an_attack_past_the_guard_is_excellent(self):
        for aim, guard in ((HIGH, LOW), (LOW, HIGH)):
            with self.subTest(aim=aim):
                run = self.play(1, charge=lambda r: self.throw(r, aim, guard))
                self.check(run, grade=3, won=True, trophies=1)

    def test_ver2_the_bar_stopped_full_is_excellent(self):
        run = self.play(2, charge=lambda r: self.stop_at(r, 14))
        self.assertEqual(run.mode.play.strength, 14)
        self.check(run, grade=3, won=True, trophies=1)

    def test_ver3_a_full_bar_at_the_end_of_the_count_is_excellent(self):
        run = self.play(3, charge=lambda r: self.mash(r, 14))
        self.assertEqual(run.mode.play.strength, 14)
        self.check(run, grade=3, won=True, trophies=1)

    def test_ver4_a_hundred_percent_is_excellent(self):
        run = self.play(4, charge=lambda r: self.stop_at(r, 10))
        self.assertEqual(run.mode.play.percent, 100)
        self.check(run, grade=3, won=True, trophies=1)

    def test_ver5_the_bar_stopped_full_is_excellent(self):
        run = self.play(5, charge=lambda r: self.stop_at(r, 14))
        self.assertEqual(run.mode.play.strength, 14)
        self.check(run, grade=3, won=True, trophies=1)

    # ================================================================ anything else
    def test_ver1_an_attack_into_the_guard_is_bad(self):
        for aim in (HIGH, LOW):
            with self.subTest(aim=aim):
                run = self.play(1, charge=lambda r: self.throw(r, aim, aim))
                self.check(run, grade=0, won=False)

    def test_ver2_and_ver5_a_bar_stopped_short_is_bad(self):
        for version in (2, 5):
            for level in (0, 6, 12):
                with self.subTest(version=version, level=level):
                    run = self.play(version, charge=lambda r: self.stop_at(r, level))
                    self.assertLess(run.mode.play.strength, 14)
                    self.check(run, grade=0, won=False)

    def test_ver3_a_tick_short_is_bad(self):
        for presses in (0, 5, 13):
            with self.subTest(presses=presses):
                run = self.play(3, charge=lambda r: self.mash(r, presses))
                self.assertEqual(run.mode.play.strength, presses)
                self.check(run, grade=0, won=False)

    def test_ver4_anything_under_a_hundred_is_bad(self):
        for level in (0, 5, 9):
            with self.subTest(percent=level * 10):
                run = self.play(4, charge=lambda r: self.stop_at(r, level))
                self.assertLess(run.mode.play.percent, 100)
                self.check(run, grade=0, won=False)

    def test_a_play_nobody_plays_still_ends_and_is_bad(self):
        for version in (1, 2, 3, 4, 5):
            with self.subTest(version=version):
                run = self.play(version)
                self.assertTrue(run.mode.play.done)
                self.check(run, grade=0, won=False)

    # ================================================================ the rest
    def test_one_digimon_plays_it_too(self):
        for version, charge in ((1, lambda r: self.throw(r, HIGH, LOW)), (4, lambda r: self.stop_at(r, 10))):
            with self.subTest(version=version):
                run = self.play(version, charge=charge, party=["DMC"])
                self.assertEqual(len(run.pets), 1)
                self.check(run, grade=3, won=True, trophies=1)

    def test_by_touch(self):
        """A tap plays as A does; Ver.1's by the half of the screen tapped."""
        self.input_mode = self.env.rg.TOUCH_MODE
        plays = {
            1: lambda r: self.throw(r, LOW, HIGH),
            2: lambda r: self.stop_at(r, 14),
            3: lambda r: self.mash(r, 14),
            4: lambda r: self.stop_at(r, 10),
            5: lambda r: self.stop_at(r, 14),
        }
        for version, charge in plays.items():
            with self.subTest(version=version):
                run = self.play(version, charge=charge)
                self.check(run, grade=3, won=True, trophies=1)
        run = self.play(1, charge=lambda r: self.throw(r, HIGH, HIGH))
        self.check(run, grade=0, won=False)

    def test_b_leaves_the_play_for_the_menu(self):
        for version in (1, 2, 3, 4, 5):
            with self.subTest(version=version):
                run = self.start(version)
                run.until_charge()
                run.frames(5)
                run.send("B")
                run.frames(3)
                self.assertTrue(run.at_menu())
                self.assertIsNone(run.result, "no result for a play that was left")

    def test_a_held_past_the_play_skips_nothing(self):
        """A mashed on after the bar has stopped never reaches the result early."""
        run = self.start(4)
        run.until_charge()
        self.stop_at(run, 10)
        seen = set()

        def step():
            seen.add(run.phase)
            run.send("A")
        run.finish(step=step)
        self.assertTrue({"wait_attack", "attack_move", "impact", "result"} <= seen, seen)
        self.check(run, grade=3, won=True, trophies=1)

    def test_the_pick_is_the_games_random_numbers(self):
        from training.classic_shuffle import VERSIONS
        picked = []
        for seed in range(12):
            run = self.start(None, seed=seed)
            picked.append(run.mode.version)
            self.assertIn(run.mode.version, VERSIONS)
        self.assertGreater(len(set(picked)), 2, picked)
        again = [self.start(None, seed=seed).mode.version for seed in range(12)]
        self.assertEqual(again, picked, "the same seed, the same pick")


if __name__ == "__main__":
    unittest.main()
