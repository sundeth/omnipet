# -*- coding: utf-8 -*-
"""The steps an encounter plays (ui.battle_banners; owner, 2026-11-18):

    a round          BATTLE, then WIN or LOSE
    a boss           WARNING, then WIN (the clear phase), then CLEAR
    the last boss    of the journey: CHAMPION in place of CLEAR
    PvP              OK in place of BATTLE when it is not local (a local
                     versus battle opens on its own VS screen)
    the device       the battle's line where it has one, else the module's
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402

NEEDED = ("DMC",)
STEPS = ("ok", "battle", "warning", "win", "lose", "clear", "champion", "error", "draw")


@unittest.skipUnless(all(os.path.isfile(os.path.join(bf.MODULES, m, "module.json")) for m in NEEDED),
                     "modules folder not present")
class BannerSteps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def encounter(self, module, area, round_num, **kwargs):
        from battle.battle_encounter import BattleEncounter
        from harness import quiet
        bf.fresh(self.env, seed=3)
        bf.set_party(self.env, [bf.ensure_battle_record(bf.battle_pet(module))])
        with quiet():
            enc = BattleEncounter(module, area, round_num, 1, **kwargs)
        enc.banners = []
        for name in STEPS:
            real = getattr(enc.animated_sprite, "play_" + name)

            def record(duration=1.0, _name=name, _real=real):
                enc.banners.append(_name)
                return _real(duration)
            setattr(enc.animated_sprite, "play_" + name, record)
        return enc

    def test_a_round_won_and_lost(self):
        for win, last in ((True, "win"), (False, "lose")):
            with self.subTest(win=win):
                enc = self.encounter("DMC", 1, 1)
                bf.run_round(self.env, enc, win=win)
                self.assertEqual(enc.banners[0], "battle")
                self.assertEqual(enc.banners[-1], last)

    def test_a_boss_clears_its_area(self):
        enc = self.encounter("DMC", 1, 1)
        area = enc.journey.area_numbers()[0]
        enc = self.encounter("DMC", area, enc.journey.boss_round(area))
        self.assertTrue(enc.boss)
        bf.run_round(self.env, enc, win=True)
        self.assertEqual(enc.banners, ["warning", "win", "clear"])

    def test_the_journeys_last_boss_is_champion(self):
        enc = self.encounter("DMC", 1, 1)
        area = enc.journey.area_numbers()[-1]
        enc = self.encounter("DMC", area, enc.journey.boss_round(area))
        self.assertTrue(enc.boss)
        bf.run_round(self.env, enc, win=True)
        self.assertEqual(enc.banners, ["warning", "win", "champion"])

    def test_pvp_opens_on_ok(self):
        enc = self.encounter("DMC", 0, 0, pvp_mode=True)
        enc.boss = False
        self.assertEqual(enc._intimidate_step(), "OK")
        enc.battle_format = "PENC"
        enc._play_banner("OK", 1.0)
        self.assertEqual(enc.animated_sprite.device, "PENC")
        self.assertEqual(enc.animated_sprite.step, "OK")

    def test_the_adventure_shows_its_modules_screens(self):
        enc = self.encounter("DMC", 1, 1)
        enc._play_banner("BATTLE", 1.0)
        self.assertEqual(enc.animated_sprite.device, "DMC")


if __name__ == "__main__":
    unittest.main()
