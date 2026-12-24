# -*- coding: utf-8 -*-
"""The screen before an adventure battle (ui.components.adventure_intro, the
owner's pick of 2026-11-25: utilities/claude/ui_rework/
adventure_intro_mockups.py option 3 STAGE).

The enemies on a plate in the top left corner, the party's in the bottom
right, the area's plate level with the enemies' one (its top and height:
"the area icon box is in a different height of the enemy box"), the band
with the journey, ROUND n/m and a square a battle; a boss round says BOSS.
ROUND appears at its own size (no big-to-small stamp). The level phase owns
it: made once a round, gone when the enemies walk in (by its time or a skip).
"""
import os
import sys
import unittest

import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class AdventureIntroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def encounter(self, module_name, boss=False):
        from battle.battle_encounter import BattleEncounter
        from harness import quiet
        from utils.module_utils import get_module
        if bf.installed(module_name) is None:
            self.skipTest(f"{module_name} not installed")
        bf.fresh(self.env)
        bf.set_party(self.env, [bf.ensure_battle_record(bf.battle_pet(module_name, stage=4 if boss else 3))])
        journey = get_module(module_name).adventure_journeys()[0]
        area = journey.areas[0]
        number = journey.boss_round(area.area) if boss else area.rounds[0].round
        with quiet():
            encounter = BattleEncounter(module_name, area.area, number, 1, journey=journey.id)
        self.assertEqual(encounter.phase, "level")
        return encounter, journey, area

    def draw(self, encounter):
        surface = pygame.Surface((self.env.rg.SCREEN_WIDTH, self.env.rg.SCREEN_HEIGHT))
        encounter.draw(surface)
        return encounter.level_intro

    def test_a_round_names_its_journey_area_and_round(self):
        encounter, journey, area = self.encounter("IC")
        intro = self.draw(encounter)
        battles = [r for r in area.rounds if not r.feeding]
        info = intro.info
        self.assertEqual(info.title, journey.name)
        self.assertEqual(info.area_words, f"AREA {area.label}")
        self.assertEqual(info.big, f"ROUND 1/{len(battles)}")
        self.assertEqual(info.squares[0], "now")
        self.assertEqual(set(info.squares[1:]), {"ahead"})
        self.assertFalse(info.boss)
        self.assertIn(intro, encounter.ui_manager.components)
        self.assertEqual([e.name for e in intro.enemies], [e.name for e in encounter.enemies if e])

    def test_a_boss_round(self):
        encounter, _journey, area = self.encounter("DMX", boss=True)
        intro = self.draw(encounter)
        battles = [r for r in area.rounds if not r.feeding]
        self.assertTrue(intro.info.boss)
        self.assertEqual(intro.info.boss_index, len(battles) - 1)
        self.assertEqual(intro.info.squares[-1], "now")
        self.assertEqual(len(intro.enemies), 1)

    def test_the_area_plate_is_level_with_the_enemies_plate(self):
        from ui.components import adventure_intro as ai
        for boss in (False, True):
            (top, _), _ = ai.plates(1, 1, boss, 99)
            area = ai.area_rect(1, 1, boss)
            self.assertEqual((area.y, area.h), (top.y, top.h))
            self.assertGreater(area.x, top.right)
            self.assertLessEqual(area.right, 240)

    def test_round_appears_at_its_own_size(self):
        from ui.components import adventure_intro as ai
        from ui.battle_kit import text
        encounter, _journey, _area = self.encounter("DMC")
        intro = self.draw(encounter)
        intro.manager = None
        height = text("ROUND", (0, 0, 0), True).get_height()
        rows = []
        for t in (ai.ROUND_AT, ai.ROUND_AT + 0.1, ai.ROUND_AT + 0.5):
            intro.show_at(t)
            canvas = intro.render()
            # inside the band, above its gold bottom line
            gold = [y for y in range(ai.MID - 4, ai.MID + ai.BAND_H // 2 - 2)
                    if any(tuple(canvas.get_at((x, y)))[:3] == ai.GOLD for x in range(10, 90))]
            rows.append((min(gold), max(gold)) if gold else None)
        self.assertTrue(all(rows), rows)
        self.assertEqual(len(set(rows)), 1, f"ROUND changed size: {rows}")
        self.assertLessEqual(rows[0][1] - rows[0][0] + 1, height)

    def test_it_ends_when_the_enemies_walk_in(self):
        from battle import combat_constants
        encounter, _journey, _area = self.encounter("DMC")
        intro = self.draw(encounter)
        for _ in range(combat_constants.LEVEL_DURATION_FRAMES + 1):
            encounter.update()
        self.assertEqual(encounter.phase, "entry")
        self.assertNotIn(intro, encounter.ui_manager.components)
        self.assertIsNone(encounter.level_intro)

    def test_b_skips_it(self):
        encounter, _journey, _area = self.encounter("DMC")
        intro = self.draw(encounter)
        encounter.handle_event(("B", None))
        self.assertEqual(encounter.phase, "entry")
        self.assertNotIn(intro, encounter.ui_manager.components)

    def test_no_flashes(self):
        import pygame as pg
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "unit", "training"))
        import test_flash_safety as fs
        encounter, _journey, _area = self.encounter("DMX", boss=True)
        intro = self.draw(encounter)
        intro.manager = None
        series = [[] for _ in range(fs.GRID * fs.GRID)]
        for i in range(3 * fs.RATE):
            intro.show_at(i / fs.RATE)
            small = pg.transform.smoothscale(intro.render(), (fs.GRID, fs.GRID))
            for y in range(fs.GRID):
                for x in range(fs.GRID):
                    series[y * fs.GRID + x].append(fs.luminance(small.get_at((x, y))))
        for region, values in enumerate(series):
            worst = fs.worst_second(fs.changes(values))
            self.assertLessEqual(worst, fs.MOST, f"region {region}: {worst} opposing changes in one second")


if __name__ == "__main__":
    unittest.main()
