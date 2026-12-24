"""The Digivice Burst's Air Signal in a real Burst Coliseum fight (2026-12-02).

Owner, 2026-12-02: "in battle ... a ui is shown first and the player either
presses A or does nothing to skip or do a block to enter the burst air signal
minigame, otherwise it does the standard rpm minigame". The captures show the
battle throwing the Air Signal result's own row (utils.burst_utils). Owner,
2026-12-03: an Aura costs 10 BP, a Burst Evolution and the Full Burst 20; a
Burst does not carry to the next battle; the Aura is for battle (ours: +1 to
each landing hit).

    wait    the prompt runs out: READY and the RPM, no BP spent
    A       the same, at once
    block   Y at the prompt, then the hand to 12 blocks: the Burst animation,
            the fight as Boltmon with no READY or RPM, 20 BP spent, and the
            simulator handed MegaSeadramon's row for 12 (34412, from a round
            of its own)
    15      the F-Burst: Boltmon in an Aura, 20 BP
    6       an Aura: 10 BP, MegaSeadramon fights with +1 to each hit
    next    the Burst ends with its battle: the next round offers it again
"""
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, HERE)

import battle_flow as bf  # noqa: E402
from harness import Env, quiet  # noqa: E402

MODULES = os.path.join(REPO_ROOT, "modules")
JOURNEY = "coliseum_burst"


def rotations(row):
    row = [int(c) for c in row]
    return [row[k:] + row[:k] for k in range(len(row))]


@unittest.skipUnless(os.path.isdir(os.path.join(MODULES, "IC")), "modules folder not present")
class BurstBattle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = Env("240x240", party=[("IC", 1)])

    def setUp(self):
        from battle import battle_encounter
        from battle.sim.global_battle_simulator import GlobalBattleSimulator
        self.teams = []
        self.buffs = []
        teams, buffs = self.teams, self.buffs

        class Recording(GlobalBattleSimulator):
            def simulate(self, team1, team2):
                teams.append([list(getattr(d, "preset_pattern", None) or []) for d in team1])
                buffs.append([d.buff for d in team1])
                return super().simulate(team1, team2)

        p = patch.object(battle_encounter, "GlobalBattleSimulator", Recording)
        p.start()
        self.addCleanup(p.stop)

    def fight(self, act, blocks=0):
        """A Burst MegaSeadramon (200 BP) in the Burst Coliseum's first fight;
        *act* at the prompt: "wait", "A" or "block" (then the hand to
        *blocks*). Returns (encounter, pet, phases)."""
        env = self.env
        pet = bf.battle_pet("IC", stage=5, version=3, name="MegaSeadramon")
        self.assertEqual((pet.name, pet.burst_points), ("MegaSeadramon", 200))
        pet.bp = 200
        bf.ensure_battle_record(pet)
        bf.fresh(env, seed=5, pets=[pet])
        from battle.battle_encounter import BattleEncounter
        encounter = BattleEncounter("IC", 1, 1, 1, journey=JOURNEY)
        phases = [encounter.phase]
        acted = False
        surface = env.rg.render_surface
        with quiet():
            for _frame in range(4000):
                signal = encounter.air_signal
                if encounter.phase == "air_signal" and signal is not None:
                    if signal.prompting and not acted and act != "wait":
                        encounter.handle_event(("A" if act == "A" else "Y", None))
                        acted = True
                    elif not signal.prompting and signal.would_score() and signal.result < blocks:
                        encounter.handle_event(("A", None))
                encounter.update()
                surface.fill((0, 0, 0))
                encounter.draw(surface)
                env.clock_ms += 33
                if encounter.phase != phases[-1]:
                    phases.append(encounter.phase)
                if encounter.phase in ("charge", "battle"):
                    break
        self.assertEqual(bf.battle_errors(env), [], "errors logged")
        return encounter, pet, phases

    def test_nothing_done_the_rpm_charges(self):
        encounter, pet, phases = self.fight("wait")
        self.assertIn("air_signal", phases)
        self.assertEqual(phases[-2:], ["alert", "charge"])
        self.assertIsNotNone(encounter.rpm_meter)
        self.assertEqual(pet.bp, 200, "nothing spent")

    def test_a_skips_to_the_rpm(self):
        encounter, pet, phases = self.fight("A")
        self.assertEqual(phases[-2:], ["alert", "charge"])
        self.assertEqual(pet.bp, 200)

    def test_a_block_plays_it_in_the_rpms_place(self):
        encounter, pet, phases = self.fight("block", blocks=12)
        self.assertEqual(phases[-1], "battle")
        self.assertNotIn("charge", phases)
        self.assertNotIn("alert", phases, "no READY")
        self.assertIn("xros_anim", phases, "the Burst animation")
        self.assertEqual(pet.bp, 180, "a Burst Evolution spends 20 BP")
        self.assertEqual(encounter.battle_player.team1[0].name, "Boltmon")
        self.assertEqual(len(self.teams), 1)
        self.assertIn(self.teams[0][0], rotations("34412"), "the row for 12")
        self.assertEqual(encounter.air_signal_rows, {}, "taken: the next round charges as usual")

    def test_fifteen_is_the_f_burst(self):
        encounter, pet, phases = self.fight("block", blocks=15)
        self.assertEqual(encounter.battle_player.team1[0].name, "Boltmon")
        self.assertTrue(encounter._has_aura(encounter.battle_player.team1[0]), "in an Aura")
        self.assertIn(self.teams[0][0], rotations("24444"))
        self.assertEqual(pet.bp, 180, "the Full Burst spends a Burst's 20")
        self.assertEqual(self.buffs[0][0], 1, "its Aura: +1 a hit")

    def test_an_aura_costs_10_and_adds_to_each_hit(self):
        encounter, pet, phases = self.fight("block", blocks=6)
        self.assertNotIn("xros_anim", phases, "no form")
        self.assertEqual(encounter.battle_player.team1[0].name, "MegaSeadramon")
        self.assertTrue(encounter._has_aura(pet))
        self.assertEqual(pet.bp, 190, "capture 2937: an Aura cost 10 BP")
        self.assertEqual(self.buffs[0][0], 1)

    def test_a_burst_ends_with_its_battle(self):
        """A won round of the run: the form and the Aura end, and the next
        round's intimidation leads to the Air Signal again."""
        encounter, pet, phases = self.fight("block", blocks=15)
        with quiet():
            self.assertEqual(encounter._end_burst(), [pet])
            self.assertEqual(encounter.battle_player.team1[0].name, "MegaSeadramon")
            self.assertFalse(encounter._has_aura(pet))
            encounter._after_intimidate()
        self.assertEqual(encounter.phase, "air_signal", "offered again")

    def test_a_block_and_no_wave_is_still_the_charge(self):
        encounter, pet, phases = self.fight("block", blocks=0)
        self.assertNotIn("charge", phases)
        self.assertEqual(self.teams[0][0], [1, 1, 1, 1, 1], "0 blocks: 11111")
        self.assertEqual(pet.bp, 200, "0 blocks cost nothing")


if __name__ == "__main__":
    unittest.main()
