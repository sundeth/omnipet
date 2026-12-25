"""The Twin minigame played through the training scene (the Digimon Twin's
training: three rounds, a charge before every attack; owner, 2026-11-11).

Started from the training menu with a party of real module pets and played
headless on the harness's fake clock, the way test_minigame_outcomes.py plays
the others:

* each grade can be reached, by the device's own score (Single 0, Super 1,
  Double 2, Hyper 4 a round; 0-2 / 3-5 / 6-8 / 9 and more), and every pet's
  stats then moved exactly as its own module.json says for that grade
  (minigame_driver.expected_training, read from the module files);
* a success is the owner's reading of the device: three presses in one
  window succeed even where the score pays the lowest band;
* each Digimon is graded on its own module's row, its shot from the same
  thresholds at every stage (a Hyper from 10 presses; owner, 2026-11-24);
* three Hypers win a trophy;
* nobody pressing, it still ends (three Singles, BAD) and hands the screen back;
* it plays by touch;
* B leaves for the menu until the third window has closed, from the attacks
  between the charges too; after it B steps through the show.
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

PARTY = ["TWIN", "DMC", "DMGZ", "IC"]
SINGLE, SUPER, DOUBLE, HYPER = 0, 1, 2, 3


@unittest.skipUnless(md.has_modules(*PARTY), "modules folder not present")
class TwinOutcomeTests(unittest.TestCase):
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

    # ------------------------------------------------------------ playing
    def start(self, party=None):
        self.env.reset(seed=7, input_mode=self.input_mode)
        self.quests.reset_mock()
        md.make_party(self.env, party or PARTY)
        self.fm_before = md.balance("IC", "Fight Money")
        return md.MinigameRun(self.env, "twin")

    def presser(self, run, presses, press=None):
        """A step that presses *presses[round]* times in each round's window."""
        press = press or (lambda: run.send("A"))

        def step():
            mode = run.mode
            if run.phase != "charge" or mode.round >= len(presses):
                return
            charge = mode.charge
            while charge.is_open() and charge.presses < presses[mode.round]:
                press()
        return step

    def play(self, presses, party=None, press=None):
        run = self.start(party)
        self.phases = []
        step = self.presser(run, presses, press)

        def watch():
            self.phases.append(run.phase)
            step()
        run.finish(step=watch)
        return run

    # ------------------------------------------------------------ checking
    def check(self, run, grades, won, trophies=None):
        """The run ended through its result, once; every pet got its grade
        (*grades*: one for all, or {module: grade}) and its module's row."""
        from core import pet_stats
        from models.game_quest import QuestType
        from utils.module_utils import get_module
        self.assertTrue(run.left(), "twin did not hand the screen back")
        self.assertEqual(type(run.game.scene).__name__, "SceneMainGame")
        self.assertIsNotNone(run.result, "ended without applying a result")
        self.assertEqual(run.applied, 1, "the result was applied more than once")
        self.assertEqual(run.result.won, won, "verdict")
        trophies = trophies or {}
        for pet in run.pets:
            grade = grades[pet.module] if isinstance(grades, dict) else grades
            with self.subTest(module=pet.module, pet=pet.name):
                self.assertEqual(run.result.grades[pet], grade, "grade")
                self.assertEqual(run.result.won_for[pet], won, "verdict")
                before, after = run.before[pet], run.after[pet]
                exp = md.expected_training(pet.module, before, grade, won)
                self.assertEqual(after["effort"], exp["effort"], "effort")
                self.assertEqual(after["strength"], exp["strength"], "strength")
                self.assertEqual(after["weight"], exp["weight"], "weight")
                self.assertEqual(after["reliability"], exp["reliability"], "reliability")
                self.assertEqual(after["gcell_points"], exp["gcell_points"], "G-Cells")
                self.assertEqual(after["disturbance_penalty"], exp["disturbance_penalty"], "disturbance penalty")
                module = get_module(pet.module)
                earns = pet_stats.tracks_trophies(getattr(module, "visible_stats", []))
                gained = trophies.get(pet.module, 0) if earns else 0
                self.assertEqual(after["trophies"], before["trophies"] + gained, "trophies")
                cost = (int(module.battle_cost_amount)
                        if getattr(module, "training_uses_battle_cost", False)
                        and module.battle_cost_type == "Hunger" else 0)
                self.assertEqual(after["hunger"], max(0, before["hunger"] - cost), "the training's hunger cost")
                self.assertEqual(after["state"], exp["state"], "mood after the result")
                self.assertEqual(after["vital_activities"], exp["vital_activities"])
        self.assertEqual(run.result.grade, run.result.grades[run.pets[0]], "the screen shows the first pet's grade")
        calls = [c for c in self.quests.call_args_list if c.args and c.args[0] == QuestType.TRAINING]
        self.assertEqual(len(calls), 1 if won else 0, "TRAINING quest progress")
        ic = [p for p in run.pets if p.module == "IC"]
        if ic:
            level = run.result.grades[ic[0]] if won else 0
            gain = md.fight_money_gain("IC", level)["Fight Money"]
            self.assertEqual(md.balance("IC", "Fight Money") - self.fm_before, gain, "Fight Money")
        self.assertEqual(self.env.error_logs(), [], "errors logged during the play")

    # ------------------------------------------------------------ the grades
    def test_three_hypers_are_excellent_with_a_trophy(self):
        run = self.play((10, 10, 10))
        self.assertEqual(run.mode.round_presses, [10, 10, 10])
        self.assertEqual({tuple(shots) for shots in run.mode.shots.values()}, {(HYPER, HYPER, HYPER)})
        self.assertEqual(run.mode.hud_top, "Hyper x3")
        self.check(run, 3, True, trophies={p.module: 1 for p in run.pets})

    def test_each_band_of_the_score_pays_its_own_grade(self):
        """The device's bands: 0-2, 3-5, 6-8, 9 and more."""
        cases = (((5, 5, 5), 6, 2), ((3, 3, 3), 3, 1), ((10, 5, 0), 6, 2), ((10, 10, 3), 9, 3),
                 ((10, 3, 0), 5, 1), ((5, 5, 3), 5, 1), ((10, 10, 0), 8, 2))
        for presses, score, grade in cases:
            with self.subTest(presses=presses):
                run = self.play(presses)
                self.assertEqual(run.mode.score_for(run.pets[0]), score)
                self.assertIsNone(run.mode.hud_top)
                self.check(run, grade, True)

    def test_three_presses_in_one_window_are_a_success_in_the_lowest_band(self):
        """The owner's reading of the device: "at least 1 shot with 1 arrow
        seems to result in success"; the score (1) still pays the 0-2 row."""
        run = self.play((3, 0, 0))
        self.assertEqual(run.mode.score_for(run.pets[0]), 1)
        self.check(run, 0, True)

    def test_two_presses_a_window_are_three_supers(self):
        """No arrow (two presses), three Supers: 3 points, a paid band, which
        is taken as a success (inferred: TwinTraining's docstring)."""
        run = self.play((2, 2, 2))
        self.assertEqual(list(run.mode.shots[run.pets[0]]), [SUPER, SUPER, SUPER])
        self.check(run, 1, True)

    def test_a_weak_training_is_bad(self):
        for presses in ((2, 0, 0), (1, 1, 1), (2, 2, 0)):
            with self.subTest(presses=presses):
                run = self.play(presses)
                self.check(run, 0, False)

    def test_no_input_still_ends(self):
        """Nobody presses: three windows close on a Single each, the three
        waves fly, BAD, and the screen is handed back."""
        run = self.play(())
        self.assertEqual(run.mode.round_presses, [0, 0, 0])
        self.assertEqual({tuple(shots) for shots in run.mode.shots.values()}, {(SINGLE, SINGLE, SINGLE)})
        self.check(run, 0, False)

    def test_each_digimon_is_graded_on_its_own_row(self):
        """Nine presses a window: a Double at every stage, ten a Hyper (owner,
        2026-11-24: the thresholds stay constant; the Baby I's 9 of
        2026-11-01 was the conflict). Each pet moves by its own module's row."""
        party = [("TWIN", {"stage": 1}), "TWIN", ("TWIN", {"stage": 4}), "IC"]
        run = self.play((9, 9, 9), party=party)
        by_stage = {pet.stage: (list(run.mode.shots[pet]), run.result.grades[pet]) for pet in run.pets
                    if pet.module == "TWIN"}
        self.assertEqual(by_stage, {1: ([DOUBLE] * 3, 2), 3: ([DOUBLE] * 3, 2), 4: ([DOUBLE] * 3, 2)})
        self.assertEqual(run.result.grade, 2, "the first Digimon's")
        for pet in run.pets:
            before, after = run.before[pet], run.after[pet]
            exp = md.expected_training(pet.module, before, run.result.grades[pet], True)
            with self.subTest(pet=pet.name):
                self.assertEqual((after["strength"], after["weight"], after["effort"]),
                                 (exp["strength"], exp["weight"], exp["effort"]))

    # ------------------------------------------------------------ the play
    def test_three_rounds_a_charge_before_every_attack(self):
        run = self.play((10, 5, 3))
        runs = [phase for i, phase in enumerate(self.phases) if i == 0 or self.phases[i - 1] != phase]
        self.assertEqual(runs[:9], ["alert", "charge", "attack_move", "charge", "attack_move",
                                    "charge", "attack_move", "result", "currency"])
        self.assertNotIn("impact", self.phases)
        mode = run.mode
        self.assertEqual(list(mode.shots[run.pets[0]]), [HYPER, DOUBLE, SUPER])
        self.assertEqual(mode.hud_values, [4, 2, 1])
        self.check(run, 2, True)

    def test_every_digimon_throws_on_its_lane_each_round(self):
        run = self.start()
        step = self.presser(run, (10, 10, 10))
        seen = []

        def watch():
            step()
            mode = run.mode
            if run.phase == "attack_move" and mode._wave_in_prep and len(seen) == mode.round:
                seen.append([round(y + sprite.get_height() / 2) for sprite, _x, y in mode.attack_waves[mode.round]])
        run.finish(step=watch)
        lanes = [run.mode.lane_y(i) for i in range(len(run.pets))]
        self.assertEqual(seen, [lanes] * 3)

    def test_presses_outside_the_window_do_not_count(self):
        run = self.start()
        run.until_charge()
        run.until(lambda: run.mode.charge.stage() == "alert", what="the call")
        run.send("A", 5)
        self.assertEqual(run.mode.charge.presses, 0)
        run.until(lambda: run.mode.charge.is_open(), what="the window")
        run.send("A", 4)
        run.until(lambda: run.mode.charge.stage() == "settle", what="the pause")
        run.send("A", 5)
        self.assertEqual(run.mode.charge.presses, 4)
        run.finish()
        self.assertEqual(run.mode.round_presses, [4, 0, 0])

    def test_by_touch(self):
        """Tapping the screen mashes as A does."""
        self.input_mode = self.env.rg.TOUCH_MODE
        run = self.start()
        run.finish(step=self.presser(run, (10, 10, 10), press=lambda: self.env.tap(run.game, (120, 120))))
        self.assertEqual(run.mode.round_presses, [10, 10, 10])
        self.check(run, 3, True, trophies={p.module: 1 for p in run.pets})

    def test_by_mouse(self):
        self.input_mode = self.env.rg.MOUSE_MODE
        run = self.start()
        run.finish(step=self.presser(run, (5, 5, 5), press=lambda: self.env.tap(run.game, (60, 150), motion=True)))
        self.check(run, 2, True)

    def test_b_leaves_for_the_menu_until_the_last_window_closes(self):
        for where in ("charge", "attack_move"):
            with self.subTest(during=where):
                run = self.start()
                run.until(lambda: run.phase == where, what=where)
                run.send("B")
                run.frames(2)
                self.assertTrue(run.at_menu(), "back at the training menu")
                self.assertIsNone(run.result, "no result for a play that was left")

    def test_b_after_the_last_window_steps_through_the_show(self):
        run = self.start()
        step = self.presser(run, (10, 10, 10))
        run.until(lambda: (step(), run.mode.play_over)[1], what="the third window's end")
        self.assertEqual(run.phase, "attack_move")
        run.send("B")
        self.assertEqual(run.phase, "result")
        run.finish()
        self.check(run, 3, True, trophies={p.module: 1 for p in run.pets})

    def test_a_during_the_attack_does_nothing(self):
        run = self.start()
        step = self.presser(run, (5, 5, 5))
        run.until(lambda: (step(), run.phase == "attack_move")[1], what="the first attack")
        run.send("A", 6)
        self.assertEqual(run.phase, "attack_move")
        run.finish(step=step)
        self.check(run, 2, True)


if __name__ == "__main__":
    unittest.main()
