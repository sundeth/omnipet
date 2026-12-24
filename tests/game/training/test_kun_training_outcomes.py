"""Jokenpo and Study played through the training scene (the RakuRaku
DinoKun's Game and lesson; DINOKUN plan D10 and D11, 2026-12-18).

Started from the training menu with a party of real module pets and played
headless on the harness's fake clock, the way test_minigame_outcomes.py plays
the others; the pet's hands are fixed (training.jokenpo_rules.pet_pick), the
pages' counts read off the game.

Jokenpo, every module's training:

* five rounds, all played; the pet's wins are the grade (three or more
  Excellent, two Great, one Good, none Bad; a draw helps neither), and every
  pet's stats then moved exactly as its own module.json says for that grade
  (minigame_driver.expected_training);
* Digimon play it (DMC, PEN20, DMGZ and the iC) and so do DinoKun pets,
  which also gain a point of Happiness (D17) and react in their own poses;
* five of five wins a trophy (where the module shows trophies);
* it plays by touch (the tiles), it plays itself when left alone (the chosen
  hand thrown), and B during the play leaves for the menu;
* a round's verdict comes a moment after the hands open (the lamp, the
  pets' reaction and the sound together), and A after it goes on to the
  next round (test_kun_training_pointer.py plays it with a real mouse).

Study, the DinoKun's bonus game:

* only the `_kun` pets of the party play it; a Digimon with them neither
  plays nor changes;
* the right answers are the grade, and its effects follow the grade as a
  training's do: the module's tables, and Education by
  training.study.EDUCATION_STEPS (Bad none, Good and Great a grade,
  Excellent two);
* it ends when nobody answers, and plays by touch;
* a party with no DinoKun has no Study and cannot start one.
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
DINOKUN = ["DINOKUN", ("DINOKUN", {"stage": 6}), "DMC"]
ROCK, PAPER, SCISSORS = "rock", "paper", "scissors"


class KunCase(unittest.TestCase):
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

    def start(self, key, party):
        self.env.reset(seed=7, input_mode=self.input_mode)
        self.quests.reset_mock()
        md.make_party(self.env, party)
        self.fm_before = md.balance("IC", "Fight Money")
        self.extra_before = {pet: (getattr(pet, "education", 0), getattr(pet, "happiness", 0))
                             for pet in self.env.gg.pet_list}
        from training.training_modes import BONUS_MODES
        return md.MinigameRun(self.env, key, bonus=key in BONUS_MODES)

    def check(self, run, grade, won, trophies=0):
        """The run ended through its result, once, with *grade* for every pet
        that played, and every one's stats are its module's for it."""
        from core import pet_stats
        from models.game_quest import QuestType
        from utils.module_utils import get_module
        self.assertTrue(run.left(), f"{run.key} did not hand the screen back")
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
                    # A strength gain of -1 fills the meter outright (PEN20's Excellent)
                    self.assertGreaterEqual(after["strength"], 4, "strength meter filled")
                else:
                    self.assertEqual(after["strength"], exp["strength"], "strength")
                module = get_module(pet.module)
                earns = pet_stats.tracks_trophies(getattr(module, "visible_stats", []))
                self.assertEqual(after["trophies"], before["trophies"] + (trophies if earns else 0), "trophies")
                cost = (int(module.battle_cost_amount)
                        if getattr(module, "training_uses_battle_cost", False)
                        and module.battle_cost_type == "Hunger" else 0)
                self.assertEqual(after["hunger"], max(0, before["hunger"] - cost), "the training's hunger cost")
        calls = [c for c in self.quests.call_args_list if c.args and c.args[0] == QuestType.TRAINING]
        self.assertEqual(len(calls), 1 if won else 0, "TRAINING quest progress")
        ic = [p for p in run.pets if p.module == "IC"]
        if ic:
            gain = md.fight_money_gain("IC", grade if won else 0)["Fight Money"]
            self.assertEqual(md.balance("IC", "Fight Money") - self.fm_before, gain, "Fight Money")
        self.assertEqual(self.env.error_logs(), [], "errors logged during the play")

    def happiness_and_education(self, run):
        """{pet: (education gained, happiness gained)}."""
        return {pet: (getattr(pet, "education", 0) - self.extra_before[pet][0],
                      getattr(pet, "happiness", 0) - self.extra_before[pet][1])
                for pet in run.party}


# ====================================================================== Jokenpo
@unittest.skipUnless(md.has_modules(*DIGIMON), "modules folder not present")
class JokenpoTests(KunCase):
    def chooser(self, run, hands, by_touch=False):
        """A step that throws *hands[round]* in each round's choose step."""
        from training.jokenpo_rules import HANDS

        def step():
            mode = run.mode
            if run.phase != "charge" or mode.step != "choose" or len(mode.match.rounds) >= len(hands):
                return
            hand = hands[len(mode.match.rounds)]
            if by_touch:
                rect = mode.tiles[HANDS.index(hand)][0]
                s = mode.s
                run.send("LCLICK", data={"pos": ((rect.centerx) * s, rect.centery * s)})
                return
            while mode.choice != HANDS.index(hand):
                run.send("RIGHT")
            run.send("A")
        return step

    def play(self, hands, party=DIGIMON, pet_hands=ROCK, by_touch=False):
        picks = [pet_hands] * 5 if isinstance(pet_hands, str) else list(pet_hands)
        with mock.patch("training.jokenpo_rules.pet_pick", side_effect=picks):
            run = self.start("jokenpo", party)
            self.rounds = None
            step = self.chooser(run, hands, by_touch)

            def watch():
                step()
                if getattr(run.mode, "match", None) is not None and run.mode.match.over:
                    self.rounds = list(run.mode.match.rounds)
            run.finish(step=watch)
        return run

    def test_five_wins_of_five_are_excellent_with_a_trophy(self):
        run = self.play([SCISSORS] * 5)
        self.assertEqual([r[2] for r in self.rounds], ["pet"] * 5)
        self.check(run, 3, True, trophies=1)

    def test_three_wins_are_already_excellent(self):
        run = self.play([SCISSORS, SCISSORS, PAPER, SCISSORS, PAPER])
        self.assertEqual([r[2] for r in self.rounds], ["pet", "pet", "player", "pet", "player"])
        self.check(run, 3, True)

    def test_two_wins_are_great_and_a_draw_helps_neither(self):
        run = self.play([SCISSORS, ROCK, SCISSORS, ROCK, PAPER])
        self.assertEqual([r[2] for r in self.rounds], ["pet", "draw", "pet", "draw", "player"])
        self.check(run, 2, True)

    def test_the_pets_own_hand_decides(self):
        run = self.play([ROCK] * 5, pet_hands=[PAPER, ROCK, SCISSORS, SCISSORS, ROCK])
        self.assertEqual([r[2] for r in self.rounds], ["pet", "draw", "player", "player", "draw"])
        self.check(run, 1, True)

    def test_no_win_is_bad_and_still_ends(self):
        run = self.play([PAPER] * 5)
        self.assertEqual([r[2] for r in self.rounds], ["player"] * 5)
        self.check(run, 0, False)

    def test_left_alone_it_throws_the_chosen_hand(self):
        run = self.play([])
        self.assertEqual([r[0] for r in self.rounds], [ROCK] * 5)
        self.check(run, 0, False)

    def test_by_touch_on_its_tiles(self):
        from core import runtime_globals
        self.input_mode = runtime_globals.TOUCH_MODE
        run = self.play([SCISSORS] * 5, by_touch=True)
        self.assertEqual([r[0] for r in self.rounds], [SCISSORS] * 5)
        self.check(run, 3, True, trophies=1)

    def test_the_verdict_follows_the_open_hands_and_a_goes_on(self):
        from training import jokenpo_training as jt
        with mock.patch("training.jokenpo_rules.pet_pick", return_value=ROCK):
            run = self.start("jokenpo", DIGIMON)
            run.until_charge()
            mode = run.mode
            run.send("RIGHT")
            run.send("RIGHT")
            run.send("A")
            run.until(lambda: mode.step == "reveal", what="the reveal")
            # The hands open: hand against hand, the verdict still to come
            self.assertEqual(mode.duel()[:3], (SCISSORS, ROCK, None))
            self.assertEqual(mode.pose(), "idle")
            self.assertEqual(len(mode.match.rounds), 1)
            lit = mode.lamp_pictures.copy()
            run.send("A")
            self.assertEqual(mode.step, "reveal", "A waits for the verdict")
            run.until(lambda: mode.elapsed() >= jt.VERDICT_MS + 40, what="the verdict")
            self.assertEqual(mode.duel()[2], "pet")
            self.assertEqual(mode.pose(), "happy")
            self.assertNotEqual(set(mode.lamp_pictures), set(lit), "the round's lamp lit with the verdict")
            run.until(lambda: mode.elapsed() >= jt.SKIP_MS, what="the verdict shown")
            self.assertLess(mode.elapsed(), jt.REVEAL_MS)
            run.send("A")
            self.assertEqual(mode.step, "choose", "A goes on to the next round")
            self.assertEqual(mode.thrown, SCISSORS, "A only went on: nothing thrown yet")

    def test_the_devices_tunes_and_click(self):
        """Its sounds read off the owner's footage (2026-12-19,
        utilities/DINOKUN/tools/make_kun_sounds.py), where the device has
        them: choosing, the hands shaken, won, lost; its click under a press
        that acts; one tune at a time."""
        from core import runtime_globals
        from training import jokenpo_training as jt
        sound = runtime_globals.game_sound
        labels = {label: number for number, label in sound.sound_labels.items()}
        for name in jt.JokenpoTraining.TUNES + ("kun_press",):
            path = os.path.join(sound.base_path, f"{labels[name]}.wav")
            self.assertTrue(os.path.isfile(path), path)
        played, stopped = [], []

        def heard():
            out = list(played)
            played.clear()
            return out
        with mock.patch("training.jokenpo_rules.pet_pick", return_value=ROCK):
            run = self.start("jokenpo", DIGIMON)
            with mock.patch.object(sound, "play", side_effect=lambda name, *a, **k: played.append(name)), \
                    mock.patch.object(sound, "stop", side_effect=stopped.append):
                run.until_charge()
                self.assertEqual(heard()[-1], "kun_choose")
                mode = run.mode
                run.send("RIGHT")
                run.send("RIGHT")
                self.assertEqual(heard(), ["kun_choose", "kun_press"] * 2)
                run.send("A")
                self.assertEqual(heard(), ["kun_press", "kun_hand"])
                stopped.clear()
                run.send("A")
                self.assertEqual(heard(), [], "a press that does nothing is silent")
                run.until(lambda: mode._verdict and mode.step == "reveal", what="the verdict")
                self.assertEqual(heard(), ["kun_win"])
                self.assertIn("kun_hand", stopped, "one tune at a time")
                run.until(lambda: mode.step == "choose", what="the next round")
                self.assertEqual(heard(), ["kun_choose"])
                run.send("RIGHT")     # scissors chosen: on to rock, then paper
                run.send("RIGHT")
                run.send("A")
                run.until(lambda: mode._verdict and mode.step == "reveal", what="the verdict")
                self.assertEqual(heard()[-1], "kun_lose", "the pet's rock against paper")

    def test_b_during_the_play_leaves_for_the_menu(self):
        with mock.patch("training.jokenpo_rules.pet_pick", return_value=ROCK):
            run = self.start("jokenpo", DIGIMON)
            run.until_charge()
            run.send("RIGHT")
            run.send("A")
            run.frames(3)
            run.send("B")
            run.frames(2)
        self.assertTrue(run.at_menu())
        self.assertIsNone(run.result)

    @unittest.skipUnless(md.has_modules("DINOKUN"), "the DINOKUN module is not present")
    def test_a_dinokun_plays_it_in_its_own_poses(self):
        from core import runtime_globals
        from training.jokenpo_training import kun_frame
        from utils import kun_format
        seen = {}
        picks = [ROCK] * 5
        with mock.patch("training.jokenpo_rules.pet_pick", side_effect=picks):
            run = self.start("jokenpo", DINOKUN)
            step = self.chooser(run, [SCISSORS, PAPER, ROCK, PAPER, PAPER])

            def watch():
                step()
                mode = run.mode
                if run.phase == "charge" and mode.step == "reveal":
                    seen[len(mode.match.rounds)] = mode.pose()
            run.finish(step=watch)
        self.assertEqual(seen, {1: "happy", 2: "angry", 3: "idle", 4: "angry", 5: "angry"})
        # The DinoKun's poses are its own frames: happy 3-4, angry 19-3
        kun_pets = [p for p in run.pets if p.module == "DINOKUN"]
        self.assertEqual(len(kun_pets), 2)
        for i, pet in enumerate(run.pets):
            _fmt, kun = runtime_globals.pet_own_frames.get(pet) or (None, None)
            if pet.module != "DINOKUN":
                self.assertFalse(kun)
                continue
            size = run.mode.poses[i]["idle"][0].get_height()
            for pose in ("happy", "angry"):
                want = [kun_frame(f, size) for f in kun_format.play(kun, pose)]
                got = run.mode.poses[i][pose]
                self.assertEqual([self.pixels(p) for p in got], [self.pixels(p) for p in want], pose)
        self.check(run, 1, True)
        gained = self.happiness_and_education(run)
        for pet in kun_pets:
            self.assertEqual(gained[pet], (0, 1), "a training: Happiness up a point (D17), no Education")

    @staticmethod
    def pixels(surface):
        import pygame
        return pygame.image.tostring(surface, "RGBA")


# ====================================================================== Study
@unittest.skipUnless(md.has_modules("DINOKUN", "DMC"), "modules folder not present")
class StudyTests(KunCase):
    def answerer(self, run, right, by_touch=False):
        """A step that answers each page: right where *right[page]* is True,
        wrong where False, not at all where None (or past the list)."""

        def step():
            mode = run.mode
            if run.phase != "charge" or mode.step != "answer" or mode.page >= len(right):
                return
            want = right[mode.page]
            if want is None:
                return
            count, _spots, choices = mode.question()
            k = choices.index(count) if want else next(i for i, c in enumerate(choices) if c != count)
            if by_touch:
                rect = mode.tile_rects[k]
                s = mode.s
                run.send("LCLICK", data={"pos": (rect.centerx * s, rect.centery * s)})
                return
            while mode.choice != k:
                run.send("LEFT")
            run.send("A")
        return step

    def play(self, right, party=DINOKUN, by_touch=False):
        run = self.start("study", party)
        run.finish(step=self.answerer(run, right, by_touch))
        return run

    def test_three_right_pages_are_excellent_and_raise_education(self):
        run = self.play([True, True, True])
        self.assertEqual([p.module for p in run.pets], ["DINOKUN", "DINOKUN"], "the Digimon does not study")
        self.assertEqual(run.mode.answers, [True, True, True])
        self.check(run, 3, True)
        gained = self.happiness_and_education(run)
        for pet in run.party:
            if pet.module == "DINOKUN":
                self.assertEqual(gained[pet], (2, 1), "Excellent: Education up two grades, Happiness a point")
            else:
                self.assertEqual(run.after[pet], {k: run.before[pet][k] for k in run.after[pet]},
                                 "the Digimon is left as it was")
                self.assertEqual(gained[pet], (0, 0))

    def test_each_right_page_is_a_grade(self):
        from training.study import EDUCATION_STEPS
        self.assertEqual(EDUCATION_STEPS, (0, 1, 1, 2))
        for right, grade in (([True, False, True], 2), ([False, True, False], 1)):
            run = self.play(right)
            self.check(run, grade, True)
            for pet in run.pets:
                self.assertEqual(self.happiness_and_education(run)[pet], (EDUCATION_STEPS[grade], 1),
                                 f"grade {grade}: Education by the grade, Happiness a point")

    def test_no_right_page_is_bad_and_raises_nothing(self):
        run = self.play([False, False, False])
        self.check(run, 0, False)
        for pet in run.pets:
            self.assertEqual(self.happiness_and_education(run)[pet][0], 0, "no Education")

    def test_nobody_answering_it_still_ends(self):
        run = self.play([])
        self.assertEqual(run.mode.answers, [False, False, False])
        self.check(run, 0, False)

    def test_by_touch_on_its_tiles(self):
        from core import runtime_globals
        self.input_mode = runtime_globals.TOUCH_MODE
        run = self.play([True, True, False], by_touch=True)
        self.check(run, 2, True)

    def test_the_pages_ask_for_counts_the_tiles_offer(self):
        import random
        from training.study import make_questions
        for seed in range(40):
            questions = make_questions(random.Random(seed))
            for count, spots, choices in questions:
                self.assertIn(count, choices)
                self.assertEqual(len(spots), count)
                self.assertEqual(len(set(choices)), 3)
                self.assertEqual(list(choices), sorted(choices))
            counts = [q[0] for q in questions]
            self.assertTrue(all(a != b for a, b in zip(counts, counts[1:])), "no count twice in a row")

    def test_a_party_with_no_dinokun_has_no_study(self):
        from harness import quiet
        self.env.reset(seed=7)
        md.make_party(self.env, ["DMC", "PEN20"])
        game = self.env.game("training")
        self.env.frames(game, 2)
        scene = game.scene
        self.assertNotIn("study", [card.key for card in scene.grid.cards])
        with quiet():
            self.assertFalse(scene.select_training("study"))
        self.assertIsNone(scene.mode)
        self.assertEqual(scene._playable("study"), "No DinoKun pet can play it now")


if __name__ == "__main__":
    unittest.main()
