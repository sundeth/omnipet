# -*- coding: utf-8 -*-
"""The VS screen before a versus or PvP battle (ui.components.versus_intro,
the owner's pick of 2026-11-25: utilities/claude/ui_rework/versus_mockups.py
option 4).

Each team on a plate in its own corner (the opponent's top left, the
player's bottom right) and a band across the middle that opens and stays:
the link's picture, its words, VS and the count. The PvP scene (an arena
replay, WiFi, Discord) and the LOCAL encounter fill it; the time is theirs
(show_at), and nothing on it changes faster than 0.2 s once it has arrived.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class VersusIntroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", fixture="replay")

    def setUp(self):
        self.env.reset()
        self.data = dict(self.env.rg.pvp_battle_data)

    def tearDown(self):
        self.env.rg.pvp_battle_data = self.data

    def pvp(self, **changes):
        data = dict(self.data, **changes)
        if "lan_battle" in changes:
            data["lan_battle"] = dict(data.pop("arena_replay"), **changes["lan_battle"])
        self.env.rg.pvp_battle_data = data
        game = self.env.game("battle_pvp")
        intro = game.scene.alert_intro
        self.assertEqual(game.scene.battle_encounter.phase, "alert")
        return game, intro

    def watch(self, game, seconds):
        """Frames for *seconds*: the times the intro's picture changed."""
        intro = game.scene.alert_intro
        changes = []
        last = None
        rate = self.env.gg.configuration.frame_rate
        for _ in range(int(seconds * rate)):
            self.env.frames(game, 1)
            if game.scene.battle_encounter.phase != "alert":
                break
            if intro._step != last:
                last = intro._step
                changes.append(intro.seconds)
        return changes

    # ------------------------------------------------------------ the PvP scene
    def test_an_arena_replay_shows_both_teams_and_the_arena(self):
        from ui.components import versus_intro as vi
        game, intro = self.pvp()
        player = game.scene.battle_encounter.battle_player
        self.assertEqual(intro.band[1], "ARENA REPLAY")
        self.assertIsNotNone(intro.band[0])
        self.assertEqual((intro.top_color, intro.bottom_color), (vi.RED, vi.BLUE))
        self.assertEqual(intro.top_pets, [p for p in player.team2 if hasattr(p, "get_sprite")])
        self.assertEqual(intro.bottom_pets, [p for p in player.team1 if hasattr(p, "get_sprite")])
        self.assertEqual(intro.top_name, self.data["enemy_player_name"])
        self.assertEqual(intro.bottom_name, self.data["my_player_name"])

    def test_wifi_and_discord_name_their_link(self):
        _game, intro = self.pvp(lan_battle={}, is_online_mode=False)
        self.assertEqual((intro.band[1], intro.top_name, intro.bottom_name), ("WIFI", "ENEMY", "YOU"))
        _game, intro = self.pvp(lan_battle={}, is_online_mode=True)
        self.assertEqual(intro.band[1], "DISCORD")
        self.assertEqual(intro.top_name, self.data["enemy_player_name"])

    def test_it_arrives_then_holds_still_until_the_ok(self):
        from ui.components import versus_intro as vi
        game, intro = self.pvp()
        changes = self.watch(game, 2.9)
        settled = [t for t in changes if t > vi.SETTLED + 0.05]
        # Arrived: everything drawn; after it, only the idle's 2 frames a second
        self.assertTrue(changes and changes[0] < 0.1)
        for a, b in zip(settled, settled[1:]):
            self.assertGreaterEqual(b - a, 0.2 - 1e-6, f"changed at {a:.2f} and {b:.2f} s")
        picture = intro.render()
        self.assertEqual(picture.get_size(), (240, 240))
        band_row = [picture.get_at((x, vi.BAND_Y + vi.BAND_H // 2)) for x in range(0, 240, 8)]
        self.assertTrue(any(tuple(c)[:3] != intro.background[:3] for c in band_row), "the band stayed")
        self.assertEqual(game.scene.battle_encounter.phase, "alert")

    def test_no_flashes(self):
        # Measured as test_flash_safety measures the banners: 4 x 4 regions,
        # opposing swings of brightness in any one second
        import pygame
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "unit", "training"))
        import test_flash_safety as fs
        _game, intro = self.pvp()
        intro.manager = None
        series = [[] for _ in range(fs.GRID * fs.GRID)]
        for i in range(3 * fs.RATE):
            intro.show_at(i / fs.RATE)
            small = pygame.transform.smoothscale(intro.render(), (fs.GRID, fs.GRID))
            for y in range(fs.GRID):
                for x in range(fs.GRID):
                    series[y * fs.GRID + x].append(fs.luminance(small.get_at((x, y))))
        for region, values in enumerate(series):
            worst = fs.worst_second(fs.changes(values))
            self.assertLessEqual(worst, fs.MOST, f"region {region}: {worst} opposing changes in one second")

    # ------------------------------------------------------------ LOCAL
    def test_a_local_versus_shows_the_line_and_its_digirom(self):
        from battle.battle_encounter_versus import BattleEncounterVersus
        from battle.sim import protocol_constants
        from ui.components import versus_intro as vi
        if bf.installed("PENC") is None:
            self.skipTest("PENC not installed")
        pet1, pet2 = bf.battle_pet("PENC"), bf.battle_pet("PENC", stage=4)
        encounter = BattleEncounterVersus(pet1, pet2, protocol_constants.versus_protocol("PENC"), "PENC")
        intro = encounter.alert_intro
        self.assertEqual(intro.band[1], "PENC DigiROM")
        self.assertIsNotNone(intro.band[0], "the PENC's device_icon.png")
        self.assertEqual((intro.top_name, intro.bottom_name), (pet2.name, pet1.name))
        self.assertEqual((intro.top_color, intro.bottom_color), (vi.GREEN, vi.BLUE))
        rate = self.env.gg.configuration.frame_rate
        for _ in range(rate * 2):
            encounter.frame_counter += 1
            encounter.update_alert()
        self.assertAlmostEqual(intro.seconds, 2.0, places=2)
        self.assertEqual(encounter.phase, "alert")

    def test_a_local_versus_result_is_the_vs_screen_with_its_winner(self):
        """The LOCAL result (2026-11-29): after the device's banner the VS
        screen stands settled; the winner's plate keeps its colour and its
        Digimon cheers, the loser's turns grey on its LOSE frame, and the band
        names the winner where VS was; a draw lights both."""
        import types
        from battle.battle_encounter_versus import BattleEncounterVersus
        from battle.sim import protocol_constants
        from models.animation import PetFrame
        from ui.components import versus_intro as vi
        if bf.installed("PENC") is None:
            self.skipTest("PENC not installed")
        pet1, pet2 = bf.battle_pet("PENC"), bf.battle_pet("PENC", stage=4)
        for winner, side in (("device1", "bottom"), ("device2", "top"), (None, None)):
            with self.subTest(winner=winner):
                encounter = BattleEncounterVersus(pet1, pet2, protocol_constants.versus_protocol("PENC"), "PENC")
                encounter.global_battle_log = types.SimpleNamespace(winner=winner, battle_log=[])
                self.assertEqual(encounter._winner_side(), side)
                intro = encounter.alert_intro
                intro.show_result(side)
                if side is None:
                    self.assertEqual(intro._mark(), "DRAW")
                    self.assertEqual((intro._outcome("top"), intro._outcome("bottom")), ("idle", "idle"))
                    continue
                name = pet1.name if side == "bottom" else pet2.name
                self.assertEqual(intro._mark(), f"{name} WINS!")
                loser = "top" if side == "bottom" else "bottom"
                self.assertEqual((intro._outcome(side), intro._outcome(loser)), ("win", "lose"))
                self.assertEqual(vi.RESULT_FRAMES["win"], (PetFrame.IDLE1.value, PetFrame.HAPPY.value))
                intro.manager = None
                intro.show_at(0.0)
                self.assertEqual(intro.render().get_size(), (240, 240))


if __name__ == "__main__":
    unittest.main()
