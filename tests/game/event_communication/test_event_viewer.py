# -*- coding: utf-8 -*-
"""The Twin's Event viewer (utilities/TWIN/event_viewer.py) plays every
Event outcome through the game's own EventCommunicationView, headless,
without an error: each reaches its result with the outcome asked for, at
the frame the view's phase lengths give. Its live window's keys work.

The viewer lives in utilities/ (gitignored, never built): skipped without it.
"""
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
TWIN_TOOLS = os.path.join(REPO_ROOT, "utilities", "TWIN")
VIEWER = os.path.join(TWIN_TOOLS, "event_viewer.py")
MODULES = os.path.join(REPO_ROOT, "modules")


@unittest.skipUnless(os.path.isdir(os.path.join(MODULES, "TWIN")) and os.path.isfile(VIEWER),
                     "modules/ and utilities/ are gitignored")
class TwinEventViewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, TWIN_TOOLS)
        import event_viewer
        cls.ev = event_viewer
        cls.env = event_viewer.boot("240x240")
        from utils.module_utils import get_module
        cls.module = get_module("TWIN")

    def play(self, pair, outcome):
        ev = self.ev
        recording = ev.Recording(self.env, pair, ev.names_for(self.env, pair), outcome).finish()
        phases = [state[0] for state in recording.states]
        self.assertEqual(phases[-1], "result")
        # A random outcome (``random``, ``feed_random``) plays what it drew
        played = recording.outcome
        self.assertEqual(recording.view.result.outcome, played.outcome)
        if played.outcome == "item":
            self.assertEqual(recording.view.result.items, played.items)
        if outcome.key == "feed_random":
            self.assertEqual(played.outcome, "item")
        for phase in ("access", "ok", "show"):
            self.assertIn(phase, phases)
        fps = recording.fps
        self.assertEqual(phases.index("result") + 1, round(recording.timing.result_at * fps),
                         "the result comes when the view's phase lengths say")
        self.assertEqual(recording.errors(), [])
        return recording

    def test_every_outcome_renders(self):
        for outcome in self.ev.outcomes(self.module):
            with self.subTest(outcome=outcome.key):
                self.play("LR", outcome)

    def test_random_draws_each_side_its_own(self):
        """Owner, 2026-11-24: a random option shows Events that differ
        between the devices: each side draws its own Feed item."""
        import random
        ev = self.ev
        outcome = ev.find_outcome(self.module, "feed_random")
        drawn = set()
        rng = random.Random(7)
        for _ in range(12):
            result = outcome.result(self.module, True, 2, rng)
            self.assertEqual(result.outcome, "item")
            drawn.add(result.items)
        self.assertTrue(any(len(set(items)) > 1 for items in drawn), "the two sides never differed")

    def test_each_pair(self):
        ev = self.ev
        feed = ev.find_outcome(self.module, "feed_Bomb", ["Bomb", "Timer"])
        for pair, outcome in (("LL", ev.find_outcome(self.module, "feed_Banana")),
                              ("LL", ev.find_outcome(self.module, "egg")),
                              ("RR", ev.find_outcome(self.module, "meat")),
                              ("RR", feed)):
            with self.subTest(pair=pair, outcome=outcome.key):
                recording = self.play(pair, outcome)
                self.assertFalse(recording.cross, "one device")
                self.assertEqual(ev.on_device(self.module, outcome, recording.cross),
                                 outcome.key == "feed_Banana", "the same device draws only the Banana")

    def test_the_window_keys(self):
        ev, pygame = self.ev, self.env.pygame
        viewer = ev.Viewer(self.env, "LR", "feed_Bomb", (None, None), [], None)
        viewer.fonts()
        viewer.load()
        surface = pygame.Surface(viewer.size)
        viewer.playing = False
        viewer.press("RIGHT")
        viewer.press("RIGHT", 1)
        self.assertEqual(viewer.index, 11)
        viewer.press("LEFT")
        self.assertEqual(viewer.index, 10)
        viewer.press("END")
        self.assertTrue(viewer.recording.done)
        viewer.press("HOME")
        self.assertEqual(viewer.index, 0)
        viewer.press("PAGEDOWN")
        self.assertEqual(viewer.recording.states[viewer.index][0], "ok")
        for key in ev.SMOKE_KEYS:
            viewer.press(*key)
            viewer.draw(surface)
        self.assertEqual(viewer.recording.errors(), [])
        # N draws a random outcome again
        viewer.outcome_index = [o.key for o in viewer.outcomes].index("feed_random")
        viewer.reload()
        first = viewer.recording
        viewer.press("n")
        self.assertIsNot(viewer.recording, first)
        viewer.draw(surface)
        self.assertEqual(viewer.recording.errors(), [])


if __name__ == "__main__":
    unittest.main()
