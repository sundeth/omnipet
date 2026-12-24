"""Jokenpo and Study played with a real mouse (2026-12-19; the owner, in the
UI tester: "the study minigame, options are not responding with mouse (joken
po has the same issue)").

Real pygame events (MOUSEMOTION, MOUSEBUTTONDOWN, MOUSEBUTTONUP) go in
through VirtualPetGame.handle_event, the input manager's own mapping and the
training scene, at a tile's position as it is drawn on the screen, at 240
and at 480:

* the highlight follows the pointer over the tiles (as every menu of the
  game's does: Grid.get_mouse_sub_rect);
* a click on a tile plays it: Jokenpo throws that hand, Study answers that
  count;
* a tile is out of play (darkened) while the hands shake and the round is
  shown, and in play again once the verdict has shown: a click then goes on
  to the next round and throws the tile clicked; Study's page turns the same
  way;
* the tile clicked is where the screen shows it (the pixel under the pointer
  is the tile's plate).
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

ROCK, PAPER, SCISSORS = "rock", "paper", "scissors"
RESOLUTIONS = ("240x240", "480x480")


@unittest.skipUnless(md.has_modules("DINOKUN", "DMC"), "modules folder not present")
class PointerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        from models.game_pet import GamePet
        sleep = mock.patch.object(GamePet, "should_sleep", return_value=False)
        sleep.start()
        self.addCleanup(sleep.stop)
        quests = mock.patch("training.training.update_quest_progress")
        quests.start()
        self.addCleanup(quests.stop)

    def start(self, res, key, party):
        from core import runtime_globals as rg
        from training.training_modes import BONUS_MODES
        env = self.env
        env.w, env.h = (int(x) for x in res.split("x"))
        env.reset(seed=7, input_mode=rg.MOUSE_MODE)
        md.make_party(env, party)
        # The dummy video driver has no mouse; a PC has one (InputManager's
        # detection says so on Windows, Linux and macOS)
        rg.game_input.mouse_enabled = True
        rg.game_input.mouse_detection_done = True
        # The window's size, as display_utils.apply_window_size tells the
        # input manager when the window changes (the harness's reset sets the
        # mode without it)
        rg.game_input.display_width, rg.game_input.display_height = env.w, env.h
        run = md.MinigameRun(env, key, bonus=key in BONUS_MODES)
        run.until_charge()
        return run

    # -- the mouse, as pygame delivers it
    def move(self, run, pos):
        import pygame
        with md.quiet():
            run.game.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))

    def click(self, run, pos):
        import pygame
        self.move(run, pos)
        with md.quiet():
            run.game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
            run.game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))

    def centre(self, run, rect):
        s = run.mode.s
        return (rect.centerx * s, rect.centery * s)

    def assert_drawn_at(self, run, rect, colours):
        """The screen, as drawn, shows the tile at *rect*: its plate's rim
        (one of *colours*) at its top-left corner, inside the screen."""
        from core import runtime_globals as rg
        run.frames(1)
        s = run.mode.s
        x, y = rect.x * s, rect.y * s
        surface = rg.render_surface
        self.assertTrue(surface.get_rect().collidepoint(x, y), "the tile is on the screen")
        self.assertIn(tuple(surface.get_at((x, y)))[:3], colours, f"the tile's rim at {(x, y)}")


class JokenpoPointerTests(PointerCase):
    def tiles(self, run):
        return [t[0] for t in run.mode.tiles]

    def test_hover_moves_the_highlight_and_a_click_throws(self):
        from training import jokenpo_training as jt
        for res in RESOLUTIONS:
            with self.subTest(res=res), mock.patch("training.jokenpo_rules.pet_pick", return_value=ROCK):
                run = self.start(res, "jokenpo", ["DINOKUN", "DMC"])
                mode = run.mode
                self.assertEqual(mode.step, "choose")
                rects = self.tiles(run)
                for k in (2, 1, 0, 2):
                    self.move(run, self.centre(run, rects[k]))
                    self.assertEqual(mode.choice, k, "the highlight under the pointer")
                    self.assert_drawn_at(run, rects[k], {jt.HIGHLIGHT})
                self.assert_drawn_at(run, rects[0], {jt.PLATE[1]})
                self.click(run, self.centre(run, rects[1]))
                self.assertEqual((mode.step, mode.thrown), ("shake", PAPER), "a click throws its tile's hand")

    def test_tiles_rest_while_the_round_plays_then_go_on(self):
        from training import jokenpo_training as jt
        for res in RESOLUTIONS:
            with self.subTest(res=res), mock.patch("training.jokenpo_rules.pet_pick", return_value=ROCK):
                run = self.start(res, "jokenpo", ["DINOKUN"])
                mode = run.mode
                rects = self.tiles(run)
                self.click(run, self.centre(run, rects[2]))          # scissors
                # The shake: the other tiles out of play, a click does nothing
                self.assert_drawn_at(run, rects[0], {jt.TILE_DIM[1]})
                self.click(run, self.centre(run, rects[0]))
                self.assertEqual((mode.step, mode.thrown), ("shake", SCISSORS))
                run.until(lambda: mode.step == "reveal", what="the reveal")
                self.assertEqual(len(mode.match.rounds), 1)
                self.click(run, self.centre(run, rects[0]))
                self.assertEqual(mode.step, "reveal", "no skip before the verdict has shown")
                run.until(lambda: mode.elapsed() >= jt.SKIP_MS, what="the verdict shown")
                self.assertEqual(mode.duel()[2], "pet", "the verdict: the pet's rock beat scissors")
                self.assert_drawn_at(run, rects[0], {jt.PLATE[1]})
                # A click on a tile now: the next round, its hand thrown at once
                self.click(run, self.centre(run, rects[1]))
                self.assertEqual((mode.step, mode.thrown), ("shake", PAPER))
                self.assertEqual(len(mode.match.rounds), 1, "the second round is under way")

    def test_a_whole_match_by_mouse(self):
        for res in RESOLUTIONS:
            with self.subTest(res=res), mock.patch("training.jokenpo_rules.pet_pick", return_value=ROCK):
                run = self.start(res, "jokenpo", ["DINOKUN", "DMC"])
                mode = run.mode
                rects = self.tiles(run)

                def step():
                    if run.phase == "charge" and mode.tiles_live():
                        self.click(run, self.centre(run, rects[2]))
                run.finish(step=step)
                self.assertEqual([r[0] for r in mode.match.rounds], [SCISSORS] * 5)
                self.assertEqual(run.result.grade, 3)


class StudyPointerTests(PointerCase):
    def test_hover_moves_the_highlight_and_a_click_answers(self):
        from training import study
        for res in RESOLUTIONS:
            with self.subTest(res=res):
                run = self.start(res, "study", ["DINOKUN", "DMC"])
                mode = run.mode
                run.until(lambda: mode.step == "answer", what="the first page")
                rects = mode.tile_rects
                for k in (0, 2, 1):
                    self.move(run, self.centre(run, rects[k]))
                    self.assertEqual(mode.choice, k, "the highlight under the pointer")
                    self.assert_drawn_at(run, rects[k], {study.HIGHLIGHT})
                count, _spots, choices = mode.question()
                right = choices.index(count)
                self.click(run, self.centre(run, rects[right]))
                self.assertEqual((mode.step, mode.answers), ("show", [True]), "a click answers its tile")
                # The page shown: a click turns it once it has shown a moment
                self.click(run, self.centre(run, rects[0]))
                self.assertEqual(mode.step, "show")
                run.until(lambda: mode.elapsed() >= study.SHOW_SKIP_MS, what="the page shown")
                self.click(run, self.centre(run, rects[0]))
                self.assertEqual((mode.step, mode.page), ("open", 1), "the page turned")
                # The next page opening: its tiles out of play
                self.assert_drawn_at(run, rects[0], {study.TILE_DIM[1]})


if __name__ == "__main__":
    unittest.main()
