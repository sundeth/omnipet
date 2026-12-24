"""Look This Way! played through the training scene (the Tamagotchi GEN1's
game, a training for every module: owner 2026-12-21).

Started from the training menu with a party of real module pets and played
headless on the harness's fake clock, the way test_kun_training_outcomes.py
plays Jokenpo; the pet's looks are fixed (training.look_rules.look):

* five rounds, all played; the right guesses are the grade (five Excellent,
  four Great, three Good, fewer Bad), won from three right, and every pet's
  stats then moved exactly as its own module.json says for that grade
  (minigame_driver.expected_training: a Tamagotchi's weight off by its
  training_weight_loss, 1 at every grade);
* Digimon play it (DMC, PEN20, DMGZ and the iC) and so do Tamagotchis, which
  gain a heart of Happiness only from three right (``care_happiness_needs_win``)
  and turn in their own poses (wait, look left, look right, joy, sulk);
* five of five wins a trophy (where the module shows trophies);
* it plays by touch (the strip's halves), it plays itself when left alone (a
  side guessed for the player), and B during the play leaves for the menu;
* the pets look a moment after the guess and the verdict follows the look;
  a press before SKIP_MS waits, LEFT or RIGHT after it guesses the next
  round at once, A only goes on;
* its sounds are the device's (utilities/TAMAGOTCHI/tools/make_chi_sounds.py,
  game sounds 74-79): the tick-tock while choosing, the key, a round right
  or wrong, the count after the fifth round, then right (won) or wrong (lost).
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
LEFT, RIGHT = "left", "right"


def looks_for(right):
    """The pet's looks for a player who always says left: *right* rounds
    right first, then wrong."""
    return [LEFT] * right + [RIGHT] * (5 - right)


@unittest.skipUnless(md.has_modules(*DIGIMON), "modules folder not present")
class LookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        from models.game_pet import GamePet
        self.env.reset(seed=7)
        sleep = mock.patch.object(GamePet, "should_sleep", return_value=False)
        sleep.start()
        self.addCleanup(sleep.stop)
        quests = mock.patch("training.training.update_quest_progress")
        self.quests = quests.start()
        self.addCleanup(quests.stop)
        self.input_mode = None

    def start(self, party):
        self.env.reset(seed=7, input_mode=self.input_mode)
        self.quests.reset_mock()
        md.make_party(self.env, party)
        self.happiness_before = {pet: getattr(pet, "happiness", 0) for pet in self.env.gg.pet_list}
        return md.MinigameRun(self.env, "look")

    def check(self, run, grade, won, trophies=0):
        """The run ended through its result, once, with *grade* for every pet
        that played, and every one's stats are its module's for it."""
        from core import pet_stats
        from models.game_quest import QuestType
        from utils.module_utils import get_module
        self.assertTrue(run.left(), "look did not hand the screen back")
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
        """A step that guesses *guesses[round]* in each round's choose step."""
        def step():
            mode = run.mode
            if run.phase != "charge" or mode.step != "choose" or len(mode.match.rounds) >= len(guesses):
                return
            side = guesses[len(mode.match.rounds)]
            if by_touch:
                s = mode.s
                x = mode.bx + (46 if side == LEFT else 194)
                y = mode.by + 168 + 40
                run.send("LCLICK", data={"pos": (x * s, y * s)})
            else:
                run.send(side.upper())
        return step

    def play(self, looks, party=DIGIMON, guesses=(LEFT,) * 5, by_touch=False):
        with mock.patch("training.look_rules.look", side_effect=list(looks)):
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
        run = self.play(looks_for(5))
        self.assertEqual(self.rounds, [(LEFT, LEFT)] * 5)
        self.check(run, 3, True, trophies=1)

    def test_four_right_are_great(self):
        run = self.play(looks_for(4))
        self.check(run, 2, True)

    def test_three_right_are_good_and_won(self):
        run = self.play([RIGHT, LEFT, LEFT, RIGHT, LEFT])
        self.assertEqual(self.rounds, [(LEFT, RIGHT), (LEFT, LEFT), (LEFT, LEFT), (LEFT, RIGHT), (LEFT, LEFT)])
        self.check(run, 1, True)

    def test_two_right_are_bad_and_lost(self):
        run = self.play(looks_for(2))
        self.check(run, 0, False)

    def test_none_right_is_bad_and_still_ends(self):
        run = self.play(looks_for(0))
        self.check(run, 0, False)

    def test_the_guess_decides_with_the_look(self):
        run = self.play([LEFT, RIGHT, RIGHT, LEFT, RIGHT], guesses=[RIGHT, RIGHT, LEFT, LEFT, RIGHT])
        self.assertEqual([g == lk for g, lk in self.rounds], [False, True, False, True, True])
        self.check(run, 1, True)

    def test_left_alone_it_guesses_for_the_player(self):
        run = self.play(looks_for(0), guesses=())
        self.assertEqual(len(self.rounds), 5)
        self.assertTrue(all(g in (LEFT, RIGHT) for g, _lk in self.rounds))
        right = sum(1 for g, lk in self.rounds if g == lk)
        from training.look_rules import grade
        self.check(run, grade(right), right >= 3)

    def test_by_touch_on_the_strip(self):
        from core import runtime_globals
        self.input_mode = runtime_globals.TOUCH_MODE
        run = self.play([RIGHT, LEFT, RIGHT, LEFT, RIGHT], guesses=[RIGHT, LEFT, RIGHT, LEFT, RIGHT],
                        by_touch=True)
        self.assertEqual([g for g, _lk in self.rounds], [RIGHT, LEFT, RIGHT, LEFT, RIGHT])
        self.check(run, 3, True, trophies=1)

    def test_b_during_the_play_leaves_for_the_menu(self):
        with mock.patch("training.look_rules.look", return_value=LEFT):
            run = self.start(DIGIMON)
            run.until_charge()
            run.send("LEFT")
            run.frames(3)
            run.send("B")
            run.frames(2)
        self.assertTrue(run.at_menu())
        self.assertIsNone(run.result)

    # ------------------------------------------------------------ a round
    def test_the_look_follows_the_guess_and_the_verdict_the_look(self):
        from training import look_training as lt
        with mock.patch("training.look_rules.look", return_value=RIGHT):
            run = self.start(DIGIMON)
            run.until_charge()
            mode = run.mode
            self.assertEqual(mode.pose()[0], "wait")
            run.send("RIGHT")
            self.assertEqual((mode.step, mode.guess), ("turn", RIGHT))
            self.assertEqual(mode.match.rounds, [], "the pets have not looked yet")
            run.until(lambda: mode.step == "look", what="the look")
            self.assertEqual(mode.match.rounds, [(RIGHT, RIGHT)])
            self.assertEqual(mode.pose()[0], RIGHT)
            self.assertEqual(mode.shown_rounds(), [], "the egg waits for the verdict")
            run.until(lambda: mode.step == "verdict", what="the verdict")
            self.assertEqual(mode.shown_rounds(), [(RIGHT, RIGHT)])
            self.assertEqual(mode.pose()[0], "happy")
            run.send("LEFT")
            self.assertEqual(mode.step, "verdict", "a press waits for SKIP_MS")
            run.until(lambda: mode.elapsed() >= lt.SKIP_MS, what="the verdict shown")
            self.assertLess(mode.elapsed(), lt.VERDICT_MS)
            run.send("A")
            self.assertEqual(mode.step, "choose", "A goes on to the next round")
            self.assertEqual(len(mode.match.rounds), 1, "A only went on: nothing guessed")
            run.send("LEFT")
            run.until(lambda: mode.step == "verdict", what="the second verdict")
            self.assertEqual(mode.pose()[0], "angry", "said left, looked right")
            run.until(lambda: mode.elapsed() >= lt.SKIP_MS, what="the verdict shown")
            run.send("RIGHT")
            self.assertEqual((mode.step, mode.guess, len(mode.match.rounds)), ("turn", RIGHT, 2),
                             "RIGHT after a verdict guesses the next round at once")

    # ------------------------------------------------------------ sounds
    def test_the_devices_sounds(self):
        from core import runtime_globals
        from training.look_training import LookTraining
        sound = runtime_globals.game_sound
        labels = {label: number for number, label in sound.sound_labels.items()}
        self.assertEqual([labels[name] for name in ("chi_press", "chi_tick", "chi_tock", "chi_right",
                                                     "chi_wrong", "chi_count")], list(range(74, 80)))
        self.assertEqual(labels["chi_scold"], 73)
        self.assertEqual(labels["chi_death"], 80, "the death show's tone, right after the game's")
        self.assertTrue(os.path.isfile(os.path.join(sound.base_path, "80.wav")))
        for name in LookTraining.TUNES + ("chi_press",):
            path = os.path.join(sound.base_path, f"{labels[name]}.wav")
            self.assertTrue(os.path.isfile(path), path)
        played = []

        def heard():
            out = list(played)
            played.clear()
            return out
        looks = [LEFT, RIGHT, LEFT, LEFT, LEFT]
        with mock.patch("training.look_rules.look", side_effect=looks):
            run = self.start(DIGIMON)
            with mock.patch.object(sound, "play", side_effect=lambda name, *a, **k: played.append(name)), \
                    mock.patch.object(sound, "stop"):
                run.until_charge()
                mode = run.mode
                run.until(lambda: mode.elapsed() >= 3 * 410 + 50, what="three beats")
                self.assertEqual([n for n in heard() if n.startswith("chi_")][-4:],
                                 ["chi_tick", "chi_tock", "chi_tick", "chi_tock"])
                run.send("LEFT")
                self.assertEqual(heard(), ["chi_press"])
                run.until(lambda: mode.step == "verdict", what="the verdict")
                self.assertEqual(heard(), ["chi_right"])
                run.until(lambda: mode.step == "choose", what="the next round")
                run.send("LEFT")
                run.until(lambda: mode.step == "verdict", what="the verdict")
                self.assertEqual(heard()[-1], "chi_wrong")
                step = self.guesser(run, [LEFT] * 5)
                run.until(lambda: (step() or True) and run.phase == "result", what="the result")
                self.assertEqual(heard()[-1], "chi_count")
                run.finish()
                self.assertIn("chi_right", heard(), "won: the round-right run ends it")

    # ------------------------------------------------------------ Tamagotchis
    @unittest.skipUnless(md.has_modules("TAMA", "DMC"), "the TAMA module is not present")
    def test_tamagotchis_turn_in_their_own_poses(self):
        from core import runtime_globals
        from training.jokenpo_training import kun_frame
        with mock.patch("training.look_rules.look", side_effect=looks_for(3)):
            run = self.start(TAMAGOTCHIS)
            run.until_charge()
            mode = run.mode
            chi = [i for i, pet in enumerate(run.pets) if pet.module == "TAMA"]
            self.assertEqual(len(chi), 2)
            for i in chi:
                _fmt, full = runtime_globals.pet_own_frames[run.pets[i]]
                size = mode.poses[i]["idle"][0].get_height()
                want = {"wait": (14, 15), "left": (16,), "right": (17,), "happy": (5, 4), "angry": (7, 6)}
                for pose, frames in want.items():
                    got = mode.poses[i][pose]
                    self.assertEqual([self.pixels(p) for p in got],
                                     [self.pixels(kun_frame(full[f], size)) for f in frames], pose)
            # A Digimon shows its side: frame 0 to the left, mirrored to the right
            dmc = next(i for i, pet in enumerate(run.pets) if pet.module == "DMC")
            import pygame
            left, right = mode.poses[dmc]["left"][0], mode.poses[dmc]["right"][0]
            self.assertEqual(self.pixels(pygame.transform.flip(left, True, False)), self.pixels(right))

    @unittest.skipUnless(md.has_modules("TAMA", "DMC"), "the TAMA module is not present")
    def test_a_tamagotchis_heart_only_from_three_right(self):
        for right, grade, won in ((3, 1, True), (2, 0, False), (5, 3, True)):
            with self.subTest(right=right):
                run = self.play(looks_for(right), party=TAMAGOTCHIS)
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
