"""HIGHER OR LOWER played through the training scene (the Tamagotchi GEN2's
game, a training for every module: owner 2026-12-22).

Started from the training menu with a party of real module pets and played
headless on the harness's fake clock, as test_look_training_outcomes.py plays
Look This Way!; the numbers drawn are fixed (training.higher_lower_rules.draw):

* five rounds, all played; the right guesses are the grade (five Excellent,
  four Great, three Good, fewer Bad), won from three right, and every pet's
  stats then moved exactly as its own module.json says for that grade
  (minigame_driver.expected_training);
* each round starts from the number the last one drew, and the next game
  from the last game's last number;
* Digimon play it and so do Tamagotchis, which gain a heart of Happiness only
  from three right and look to the right in their own pose (17) at the reveal;
* five of five wins a trophy (where the module shows trophies);
* it plays by touch (the strip's halves), it plays itself when left alone, and
  B during the play leaves for the menu;
* the number turns up a moment after the guess and the verdict follows; a
  press before SKIP_MS waits, a guess after it guesses the next round at
  once, A only goes on;
* its sounds are Look This Way!'s, the device's (the GEN2 is the GEN1's program).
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

DIGIMON = ["DMC", "PEN20", "DMGZ", "IC"]
TAMAGOTCHIS = [("TAMA", {"happiness": 1}), ("TAMA", {"stage": 4, "happiness": 1}), "DMC"]
LOWER, HIGHER = "lower", "higher"
DRAW = "training.higher_lower_rules.draw"


#: (numbers drawn from 5, the guesses): five, four... none right, each a
#: draw the device can make (never the number shown)
FIVE = ([6, 7, 8, 9, 1], [HIGHER] * 4 + [LOWER])
FOUR = ([6, 7, 8, 9, 1], [HIGHER] * 5)
THREE = ([4, 6, 7, 3, 8], [HIGHER] * 5)
TWO = ([6, 7, 3, 2, 1], [HIGHER] * 5)
NONE = ([4, 6, 3, 7, 2], [HIGHER, LOWER, HIGHER, LOWER, HIGHER])
BY_RIGHT = {5: FIVE, 4: FOUR, 3: THREE, 2: TWO, 0: NONE}


@unittest.skipUnless(md.has_modules(*DIGIMON), "modules folder not present")
class HigherLowerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        from models.game_pet import GamePet
        from training import higher_lower_rules
        self.env.reset(seed=7)
        sleep = mock.patch.object(GamePet, "should_sleep", return_value=False)
        sleep.start()
        self.addCleanup(sleep.stop)
        quests = mock.patch("training.training.update_quest_progress")
        self.quests = quests.start()
        self.addCleanup(quests.stop)
        self.input_mode = None
        higher_lower_rules.remember(5)
        self.addCleanup(higher_lower_rules.remember, 5)

    def start(self, party):
        self.env.reset(seed=7, input_mode=self.input_mode)
        self.quests.reset_mock()
        md.make_party(self.env, party)
        self.happiness_before = {pet: getattr(pet, "happiness", 0) for pet in self.env.gg.pet_list}
        return md.MinigameRun(self.env, "higher_lower")

    def check(self, run, grade, won, trophies=0):
        """As test_look_training_outcomes.check."""
        from core import pet_stats
        from models.game_quest import QuestType
        from utils.module_utils import get_module
        self.assertTrue(run.left(), "higher_lower did not hand the screen back")
        self.assertEqual(type(run.game.scene).__name__, "SceneMainGame")
        self.assertIsNotNone(run.result, "ended without applying a result")
        self.assertEqual(run.applied, 1, "the result was applied more than once")
        self.assertEqual(run.result.won, won, "verdict")
        self.assertEqual(run.result.grade, grade, "grade on the result screen")
        for pet in run.pets:
            with self.subTest(module=pet.module, pet=pet.name):
                self.assertEqual(run.result.grades[pet], grade, "grade")
                before, after = run.before[pet], run.after[pet]
                exp = md.expected_training(pet.module, before, grade, won)
                for field in ("effort", "weight", "reliability", "gcell_points",
                              "disturbance_penalty", "state", "vital_activities"):
                    self.assertEqual(after[field], exp[field], field)
                if exp["strength"] is None:
                    self.assertGreaterEqual(after["strength"], 4, "strength meter filled")
                else:
                    self.assertEqual(after["strength"], exp["strength"], "strength")
                module = get_module(pet.module)
                earns = pet_stats.tracks_trophies(getattr(module, "visible_stats", []))
                self.assertEqual(after["trophies"], before["trophies"] + (trophies if earns else 0), "trophies")
        calls = [c for c in self.quests.call_args_list if c.args and c.args[0] == QuestType.TRAINING]
        self.assertEqual(len(calls), 1 if won else 0, "TRAINING quest progress")
        self.assertEqual(self.env.error_logs(), [], "errors logged during the play")

    def guesser(self, run, guesses, by_touch=False):
        """A step that says *guesses[round]* in each round's choose step."""
        def step():
            mode = run.mode
            if run.phase != "charge" or mode.step != "choose" or len(mode.match.rounds) >= len(guesses):
                return
            guess = guesses[len(mode.match.rounds)]
            if by_touch:
                s = mode.s
                x = mode.bx + (46 if guess == LOWER else 194)
                y = mode.by + 168 + 40
                run.send("LCLICK", data={"pos": (x * s, y * s)})
            else:
                run.send("DOWN" if guess == LOWER else "UP")
        return step

    def play(self, draws, guesses=(HIGHER,) * 5, party=DIGIMON, by_touch=False):
        with mock.patch(DRAW, side_effect=list(draws)):
            run = self.start(party)
            self.rounds = None
            step = self.guesser(run, list(guesses), by_touch)

            def watch():
                step()
                if getattr(run.mode, "match", None) is not None and run.mode.match.over:
                    self.rounds = list(run.mode.match.rounds)
            run.finish(step=watch)
        return run

    # ------------------------------------------------------------ the grades
    def test_five_right_are_excellent_with_a_trophy(self):
        run = self.play(*FIVE)
        self.assertEqual(self.rounds, [(HIGHER, 5, 6), (HIGHER, 6, 7), (HIGHER, 7, 8), (HIGHER, 8, 9),
                                       (LOWER, 9, 1)])
        self.check(run, 3, True, trophies=1)

    def test_four_right_are_great(self):
        run = self.play(*FOUR)
        self.check(run, 2, True)

    def test_three_right_are_good_and_won(self):
        run = self.play(*THREE)
        self.assertEqual([g == HIGHER and d > s for g, s, d in self.rounds], [False, True, True, False, True])
        self.check(run, 1, True)

    def test_two_right_are_bad_and_lost(self):
        run = self.play(*TWO)
        self.check(run, 0, False)

    def test_none_right_is_bad_and_still_ends(self):
        run = self.play(*NONE)
        self.check(run, 0, False)

    def test_each_round_starts_from_the_last_and_the_next_game_too(self):
        from training import higher_lower_rules
        self.play([2, 8, 3, 9, 4], guesses=[LOWER, HIGHER, LOWER, HIGHER, LOWER])
        self.assertEqual([(s, d) for _g, s, d in self.rounds], [(5, 2), (2, 8), (8, 3), (3, 9), (9, 4)])
        self.assertEqual(higher_lower_rules.last(), 4)
        run = self.start(DIGIMON)
        run.until_charge()
        self.assertEqual(run.mode.match.shown, 4, "the next game starts from the last number")
        self.assertEqual(run.mode.numbers(), (4, None))

    def test_left_alone_it_guesses_for_the_player(self):
        run = self.play(NONE[0], guesses=())
        self.assertEqual(len(self.rounds), 5)
        self.assertTrue(all(g in (LOWER, HIGHER) for g, _s, _d in self.rounds))
        from training.higher_lower_rules import grade, right_of
        right = sum(1 for row in self.rounds if right_of(row))
        self.check(run, grade(right), right >= 3)

    def test_by_touch_on_the_strip(self):
        from core import runtime_globals
        self.input_mode = runtime_globals.TOUCH_MODE
        run = self.play([2, 8, 3, 9, 4], guesses=[LOWER, HIGHER, LOWER, HIGHER, LOWER], by_touch=True)
        self.assertEqual([g for g, _s, _d in self.rounds], [LOWER, HIGHER, LOWER, HIGHER, LOWER])
        self.check(run, 3, True, trophies=1)

    def test_every_key_says_its_guess(self):
        """DOWN and LEFT say lower, UP and RIGHT higher."""
        for key, guess in (("DOWN", LOWER), ("LEFT", LOWER), ("UP", HIGHER), ("RIGHT", HIGHER)):
            with self.subTest(key=key), mock.patch(DRAW, return_value=3):
                run = self.start(DIGIMON)
                run.until_charge()
                run.send(key)
                self.assertEqual((run.mode.step, run.mode.guess), ("turn", guess))
                run.send("B")
                run.frames(2)

    def test_b_during_the_play_leaves_for_the_menu(self):
        with mock.patch(DRAW, return_value=3):
            run = self.start(DIGIMON)
            run.until_charge()
            run.send("UP")
            run.frames(3)
            run.send("B")
            run.frames(2)
        self.assertTrue(run.at_menu())
        self.assertIsNone(run.result)

    # ------------------------------------------------------------ a round
    def test_the_number_follows_the_guess_and_the_verdict_the_number(self):
        from training import higher_lower_training as ht
        with mock.patch(DRAW, side_effect=[8, 2, 7]):
            run = self.start(DIGIMON)
            run.until_charge()
            mode = run.mode
            self.assertEqual(mode.pose()[0], "wait")
            self.assertEqual(mode.numbers(), (5, None), "a question mark on the right")
            run.send("UP")
            self.assertEqual((mode.step, mode.guess), ("turn", HIGHER))
            self.assertEqual(mode.match.rounds, [], "nothing drawn yet")
            run.until(lambda: mode.step == "look", what="the reveal")
            self.assertEqual(mode.match.rounds, [(HIGHER, 5, 8)])
            self.assertEqual(mode.numbers(), (5, 8))
            self.assertEqual(mode.pose()[0], "right", "they look at the new number")
            self.assertEqual(mode.shown_rounds(), [], "the egg waits for the verdict")
            run.until(lambda: mode.step == "verdict", what="the verdict")
            self.assertEqual(mode.shown_rounds(), [(HIGHER, 5, 8)])
            self.assertEqual(mode.pose()[0], "happy")
            run.send("DOWN")
            self.assertEqual(mode.step, "verdict", "a press waits for SKIP_MS")
            run.until(lambda: mode.elapsed() >= ht.SKIP_MS, what="the verdict shown")
            self.assertLess(mode.elapsed(), ht.VERDICT_MS)
            run.send("A")
            self.assertEqual(mode.step, "choose", "A goes on to the next round")
            self.assertEqual(len(mode.match.rounds), 1, "A only went on: nothing guessed")
            self.assertEqual(mode.numbers(), (8, None), "the next round starts from 8")
            run.send("UP")
            run.until(lambda: mode.step == "verdict", what="the second verdict")
            self.assertEqual(mode.pose()[0], "angry", "said higher, drew 2")
            run.until(lambda: mode.elapsed() >= ht.SKIP_MS, what="the verdict shown")
            run.send("DOWN")
            self.assertEqual((mode.step, mode.guess, len(mode.match.rounds)), ("turn", LOWER, 2),
                             "a guess after a verdict guesses the next round at once")

    def test_it_plays_on_the_p2s_print_with_its_own_banners(self):
        from training.look_backdrop import PICTURE_GEN2
        run = self.start(DIGIMON)
        run.until_charge()
        self.assertEqual(run.mode.make_backdrop().name, PICTURE_GEN2)
        self.assertEqual(run.mode.BANNERS, "higher_lower")
        from ui.components.minigame_banners import load_set
        self.assertEqual(load_set("higher_lower")["ready"].PRINT, PICTURE_GEN2)

    # ------------------------------------------------------------ sounds
    def test_the_devices_sounds(self):
        from core import runtime_globals
        sound = runtime_globals.game_sound
        played = []

        def heard():
            out = list(played)
            played.clear()
            return out
        with mock.patch(DRAW, side_effect=[8, 9, 1, 2, 3]):
            run = self.start(DIGIMON)
            with mock.patch.object(sound, "play", side_effect=lambda name, *a, **k: played.append(name)), \
                    mock.patch.object(sound, "stop"):
                run.until_charge()
                mode = run.mode
                run.until(lambda: mode.elapsed() >= 3 * 410 + 50, what="three beats")
                self.assertEqual([n for n in heard() if n.startswith("chi_")][-4:],
                                 ["chi_tick", "chi_tock", "chi_tick", "chi_tock"])
                run.send("UP")
                self.assertEqual(heard(), ["chi_press"])
                run.until(lambda: mode.step == "verdict", what="the verdict")
                self.assertEqual(heard(), ["chi_right"])
                run.until(lambda: mode.step == "choose", what="the next round")
                run.send("DOWN")
                run.until(lambda: mode.step == "verdict", what="the verdict")
                self.assertEqual(heard()[-1], "chi_wrong")
                step = self.guesser(run, [HIGHER, LOWER, HIGHER, HIGHER, HIGHER])
                run.until(lambda: (step() or True) and run.phase == "result", what="the result")
                self.assertEqual(heard()[-1], "chi_count")
                run.finish()
                self.assertIn("chi_right", heard(), "won: the round-right run ends it")

    # ------------------------------------------------------------ Tamagotchis
    @unittest.skipUnless(md.has_modules("TAMA", "DMC"), "the TAMA module is not present")
    def test_tamagotchis_look_at_the_number_in_their_own_pose(self):
        from core import runtime_globals
        from training.jokenpo_training import kun_frame
        with mock.patch(DRAW, side_effect=THREE[0]):
            run = self.start(TAMAGOTCHIS)
            run.until_charge()
            mode = run.mode
            chi = [i for i, pet in enumerate(run.pets) if pet.module == "TAMA"]
            self.assertEqual(len(chi), 2)
            for i in chi:
                _fmt, full = runtime_globals.pet_own_frames[run.pets[i]]
                size = mode.poses[i]["idle"][0].get_height()
                want = {"wait": (14, 15), "right": (17,), "happy": (5, 4), "angry": (7, 6)}
                for pose, frames in want.items():
                    got = mode.poses[i][pose]
                    self.assertEqual([self.pixels(p) for p in got],
                                     [self.pixels(kun_frame(full[f], size)) for f in frames], pose)

    @unittest.skipUnless(md.has_modules("TAMA", "DMC"), "the TAMA module is not present")
    def test_a_tamagotchis_heart_only_from_three_right(self):
        for right, grade, won in ((3, 1, True), (2, 0, False), (5, 3, True)):
            with self.subTest(right=right):
                from training import higher_lower_rules
                higher_lower_rules.remember(5)
                draws, guesses = BY_RIGHT[right]
                run = self.play(draws, party=TAMAGOTCHIS, guesses=guesses)
                self.check(run, grade, won, trophies=1 if right == 5 else 0)
                for pet in run.party:
                    gained = getattr(pet, "happiness", 0) - self.happiness_before[pet]
                    if pet.module == "TAMA":
                        self.assertEqual(gained, 1 if won else 0, f"{pet.name}: a heart only when won")
                        self.assertEqual(run.after[pet]["weight"], run.before[pet]["weight"] - 1,
                                         "its module's weight off at every grade")

    @staticmethod
    def pixels(surface):
        import pygame
        return pygame.image.tostring(surface, "RGBA")


if __name__ == "__main__":
    unittest.main()
