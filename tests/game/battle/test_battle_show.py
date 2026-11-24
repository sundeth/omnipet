"""The battle's show (battle.battle_show) in a battle played headless.

Owner, 2026-11-11: "we want to keep the current look if flashy animations
is off"; with it on, hits by the attack's sprite, the attacker's recoil, a
knock-out's display, the columns a little off their line, the device's
READY and sounds.

    off   the show records and draws nothing: the old hit animation plays,
          the columns stand straight, READY is the shared one
    on    every hit goes through the show (the old hit animation never
          plays), each knock-out is recorded once, each row stands a few
          pixels off the column's line, a hit shows its damage, a miss its
          streaks and MISS, the rows stagger toward
          the middle, READY is the device's banner
    both  the battle itself is the same: the same winner, the same HP
    none  a module without a battle minigame (DMC) has no READY at all
          (owner, 2026-11-18): READY is checked on DM20's Dummy Bar
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, HERE)

import battle_flow as bf  # noqa: E402
from harness import Env, quiet  # noqa: E402

MODULES = os.path.join(REPO_ROOT, "modules")
PARTY = [("DMC", 1)] * 4


@unittest.skipUnless(os.path.isdir(os.path.join(MODULES, "DMC")), "modules folder not present")
class BattleShowCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = Env("240x240", party=PARTY)

    def play(self, flashy, win=True, seed=3, module="DMC"):
        """An adventure round of four against four, every frame drawn."""
        env = self.env
        bf.fresh(env, seed=seed)
        env.rg.selected_pets = []
        env.gg.configuration.flashy_animations = flashy
        from battle.battle_encounter import BattleEncounter
        encounter = BattleEncounter(module, 1, 1, 1)
        seen = {"old_hits": 0, "struck": set(), "banner": None, "lean": set(), "busy": 0}
        surface = env.rg.render_surface
        with quiet():
            for frame in range(1, 6000):
                phase = encounter.phase
                encounter.update()
                if encounter.phase == "charge" and phase != "charge":
                    bf.force_outcome(encounter, win)
                surface.fill((0, 0, 0))
                encounter.draw(surface)
                env.clock_ms += 33
                if encounter.phase == "alert":
                    # READY: the device's training set's own banner, or
                    # the game's sprite (ui.battle_banners.BattleBanners
                    # plays both)
                    seen["banner"] = ("set" if getattr(encounter.animated_sprite, "_banner", None) is not None
                                      else "sprite")
                if encounter.phase == "battle":
                    seen["old_hits"] = max(seen["old_hits"], len(encounter.hit_animations))
                    seen["struck"].update(encounter.show.struck)
                    seen["lean"].add(tuple(encounter.get_team1_x(i) for i in range(4)))
                    seen["busy"] += encounter.show.fx.busy()
                if encounter.victory_status and encounter.phase not in ("battle", "clear"):
                    break
        return encounter, seen

    def test_off_is_the_battle_as_it_was(self):
        encounter, seen = self.play(flashy=False)
        self.assertEqual(encounter.victory_status, "Victory")
        self.assertGreater(seen["old_hits"], 0)                    # the old hit animation
        self.assertEqual(seen["struck"], set())
        self.assertEqual(encounter.show.fallen, {})
        self.assertEqual(seen["busy"], 0)
        self.assertIsNone(seen["banner"], "DMC has no minigame: no READY")
        # The column stands straight
        self.assertEqual(len(seen["lean"]), 1)
        self.assertEqual(len(set(next(iter(seen["lean"])))), 1)
        self.assertEqual(bf.battle_errors(self.env), [])

    def test_on_the_show_draws_the_hits_and_the_knock_outs(self):
        encounter, seen = self.play(flashy=True)
        self.assertEqual(encounter.victory_status, "Victory")
        self.assertEqual(seen["old_hits"], 0)                      # never the old one
        self.assertTrue(seen["struck"])
        self.assertGreater(seen["busy"], 0)
        # Every enemy that fell was knocked out once, and none of ours
        fallen = encounter.show.fallen
        down = [i for i, hp in enumerate(encounter.battle_player.team2_hp) if hp <= 0]
        self.assertEqual(sorted(i for side, i in fallen if side == "team2"), down)
        self.assertEqual([key for key in fallen if key[0] == "team1"], [])
        self.assertIsNone(seen["banner"], "DMC has no minigame: no READY")
        self.assertEqual(encounter.theme.name, "DMC")
        self.assertEqual(bf.battle_errors(self.env), [])

    def test_ready_is_the_shared_one_off_and_the_devices_on(self):
        """READY where the module has a minigame (DM20's Dummy Bar)."""
        if bf.installed("DM20") is None:
            self.skipTest("DM20 not installed")
        _encounter, seen = self.play(flashy=False, module="DM20")
        self.assertEqual(seen["banner"], "sprite")
        encounter, seen = self.play(flashy=True, module="DM20")
        self.assertEqual(seen["banner"], "set")
        self.assertEqual(encounter.theme.name, "DM20")
        self.assertEqual(bf.battle_errors(self.env), [])

    def test_on_the_rows_are_a_little_off_the_columns_line(self):
        """Owner, 2026-11-11, of the diagonal line-up: "lets go back to
        have then one below the others, we can do some slight x variations
        so they are not perfectly aligned"."""
        from battle.battle_show import STAGGER
        encounter, seen = self.play(flashy=True)
        xs = next(iter(seen["lean"]))
        self.assertEqual(len(seen["lean"]), 1)                     # they do not move
        line = 240 - 48 - 4
        self.assertEqual([line - x for x in xs], list(STAGGER[:4]))
        enemy = [encounter.get_team2_x(i) for i in range(4)]
        self.assertEqual([x - 3 for x in enemy], list(STAGGER[:4]))
        # A column still: a few pixels, toward the middle only, not all alike
        self.assertLessEqual(max(STAGGER), 6)
        self.assertEqual(min(STAGGER), 0)
        self.assertGreater(len(set(STAGGER)), 3)

    def test_a_hit_shows_its_damage_and_a_miss_its_word(self):
        encounter, _seen = self.play(flashy=True)
        show = encounter.show
        show.reset()
        self.assertTrue(show.landed(("team1", 0), "team2", 1, 3))
        self.assertEqual([p[0] for p in show.pops], ["hit"])
        self.assertTrue(show.landed(("team2", 0), "team1", 1, 2))
        self.assertEqual(show.pops[-1][0], "ours")
        show.shots[("team1", 2)] = (None, 3, True)
        show.landed(("team1", 2), "team2", 1, 10)
        self.assertEqual(show.pops[-1][0], "crit")
        # A critical's number is the larger; two on one Digimon stand apart
        self.assertGreater(show.pops[-1][1].get_height(), show.pops[0][1].get_height())
        self.assertNotEqual(show.pops[-1][2], show.pops[0][2])
        # No damage, no number
        count = len(show.pops)
        show.landed(("team1", 0), "team2", 0, 0)
        self.assertEqual(len(show.pops), count)
        # A miss: the streaks the way the shot flew, and MISS
        self.assertTrue(show.missed("team2", 0))
        self.assertEqual([p[0] for p in show.pops[-2:]], ["whoosh", "miss"])
        self.assertEqual(show.pops[-1][5], -1)                      # ours fire leftward
        show.missed("team1", 0)
        self.assertEqual(show.pops[-1][5], 1)
        # They are drawn and then gone
        surface = self.env.rg.render_surface
        for _ in range(40):
            show.fx._step()
            show.draw_over(surface)
        self.assertEqual(show.pops, [])
        # With the show off, the encounter draws its own
        self.env.gg.configuration.flashy_animations = False
        show.reset()
        self.assertFalse(show.missed("team2", 0))
        self.assertFalse(show.landed(("team1", 0), "team2", 1, 3))
        self.assertEqual(show.pops, [])

    def test_the_battle_is_the_same_either_way(self):
        results = []
        for flashy in (False, True):
            encounter, _seen = self.play(flashy=flashy, win=False, seed=5)
            results.append((encounter.victory_status,
                            list(encounter.battle_player.team1_hp),
                            list(encounter.battle_player.team2_hp)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0][0], "Defeat")

    def test_a_lost_battle_knocks_ours_out(self):
        encounter, _seen = self.play(flashy=True, win=False, seed=5)
        ours = [i for side, i in encounter.show.fallen if side == "team1"]
        down = [i for i, hp in enumerate(encounter.battle_player.team1_hp) if hp <= 0]
        self.assertEqual(sorted(ours), down)
        self.assertTrue(down)

    def test_a_team_of_four_is_heard_once_a_volley(self):
        """Owner, 2026-11-11: "player attacks are not playing sounds, but
        the enemy ones do": a team of three or more fired in silence. Every
        volley sounds now, once for the row, ours and theirs."""
        env = self.env
        heard = []
        sound = env.rg.game_sound
        real = sound.play
        sound.play = lambda name, *args, **kwargs: heard.append(name)
        try:
            encounter, _seen = self.play(flashy=False)
            shot = type(encounter)._play_shot_sound
            player = encounter.battle_player
            before = len([n for n in heard if n == "attack"])
            self.assertGreaterEqual(before, 2)                      # both teams were heard
            # Four of ours firing in one frame: one sound; theirs has its own
            encounter.__dict__.pop("_shot_heard", None)
            del heard[:]
            for _ in range(4):
                shot(encounter, player.team1_hp)
            shot(encounter, player.team2_hp)
            self.assertEqual(heard, ["attack", "attack"])
            env.clock_ms += encounter.SHOT_SOUND_GAP
            shot(encounter, player.team1_hp, critical=True)
            self.assertEqual(len(heard), 3)
        finally:
            sound.play = real

    def test_a_knock_out_has_stars_and_no_ko_word(self):
        import pygame
        encounter, _seen = self.play(flashy=True)
        show = encounter.show
        side, index = next(iter(show.fallen))
        surface = self.env.rg.render_surface
        word = pygame.Surface((30, 12))
        drawn = []

        class Spy:
            def blit(self, picture, *args, **kwargs):
                drawn.append(picture)

        self.assertTrue(show.draw_ko(Spy(), side, index, word, 10, 10, 48, 48))
        self.assertEqual(len(drawn), 3)                             # the stars
        self.assertNotIn(word, drawn)
        # It stays where it landed, dimmed, its picture not turned
        frame = pygame.Surface((48, 48), pygame.SRCALPHA)
        frame.fill((200, 200, 200, 255))
        down = show.pose(side, index, frame)
        self.assertIsNot(down, frame)
        self.assertEqual(down.get_size(), frame.get_size())
        self.assertLess(down.get_at((5, 5))[0], 200)
        # One that was down before the round began gets the stars too
        del drawn[:]
        self.assertTrue(show.draw_ko(Spy(), "team1", 3, word, 10, 10, 48, 48))
        self.assertEqual(len(drawn), 3)
        # With the show off the encounter draws its own word
        self.env.gg.configuration.flashy_animations = False
        show.reset()
        self.assertFalse(show.draw_ko(surface, side, index, word, 10, 10, 48, 48))

    def test_a_lone_digimon_and_a_boss_do_not_lean(self):
        env = self.env
        bf.fresh(env)
        env.gg.configuration.flashy_animations = True
        del env.gg.pet_list[1:]
        env.rg.selected_pets = []
        from battle.battle_encounter import BattleEncounter
        encounter = BattleEncounter("DMC", 1, 1, 1)
        self.assertEqual(encounter.show.lean("team1", 0), 0)
        self.assertEqual(encounter.show.lean("team2", 0), 0)


if __name__ == "__main__":
    unittest.main()
