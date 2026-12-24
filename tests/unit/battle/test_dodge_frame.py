"""The dodge in a battle (PetFrame.DODGE, a Vital Bracelet card's own
drawing: utils.vb_format): taken by the defender as a shot that misses comes
near, held a moment, and only where the set draws one."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from core import game_globals, runtime_globals  # noqa: F401  (runtime_globals first: the import order)
from battle import battle_encounter, combat_constants
from models.animation import PetFrame

IDLE, DODGE = PetFrame.IDLE1.value, PetFrame.DODGE.value


def fighter(*frames):
    return SimpleNamespace(get_sprite=lambda n: "drawing" if n in frames else None)


class DodgeFrame(unittest.TestCase):
    def setUp(self):
        self.battle = object.__new__(battle_encounter.BattleEncounter)
        self.battle._dodging = {}

    def frame(self, now, combatant, frame_id=IDLE, side="team1", index=0):
        with mock.patch.object(battle_encounter.pygame.time, "get_ticks", return_value=now):
            return self.battle._dodge_frame(side, index, combatant, frame_id)

    def shot(self, hit, left=1, now=1000):
        self.battle._shot_near("team1", SimpleNamespace(hit=hit, defender=0), left, now)

    def test_a_miss_is_dodged_for_a_moment(self):
        card = fighter(IDLE, DODGE)
        self.shot(hit=False)
        self.assertEqual(self.frame(1001, card), DODGE)
        self.assertEqual(self.frame(1000 + combat_constants.DODGE_HOLD_MS, card), IDLE)

    def test_only_the_defender_dodges(self):
        card = fighter(IDLE, DODGE)
        self.shot(hit=False)
        self.assertEqual(self.frame(1001, card, side="team2"), IDLE)
        self.assertEqual(self.frame(1001, card, index=1), IDLE)

    def test_a_hit_or_a_shot_still_far_is_not_dodged(self):
        self.shot(hit=True)
        self.shot(hit=False, left=1000)
        self.assertEqual(self.battle._dodging, {})

    def test_a_set_without_the_drawing_stays_as_it_was(self):
        self.shot(hit=False)
        self.assertEqual(self.frame(1001, fighter(IDLE)), IDLE)

    def test_an_attack_or_a_defeat_is_not_covered(self):
        self.shot(hit=False)
        for pose in (PetFrame.ATK1.value, PetFrame.ATK2.value, PetFrame.LOSE.value):
            self.assertEqual(self.frame(1001, fighter(pose, DODGE), pose), pose)

    def test_the_pose_is_no_flicker(self):
        """Flash safety: nothing changes faster than 0.2 s a state."""
        self.assertGreaterEqual(combat_constants.DODGE_HOLD_MS, 200)


if __name__ == "__main__":
    unittest.main()
