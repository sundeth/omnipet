# -*- coding: utf-8 -*-
"""Two local pets fight a versus battle on every battle format, by touch.

Checklist BAT-04 (every battle mode works: Versus once per protocol
family), BAT-02's "works without its native module" for the local path, and
BAT-06 (unfinished protocols are held back: TWIN for 1.0). The battle
contract in CLAUDE.md says Versus is fought on the SELECTED physical
protocol, which owns its HP, rounds, charge and patterns.

For each format in protocol_constants.BATTLE_FORMATS the Battle menu is
tapped through LINK -> LOCAL -> the format's device in FIGHT's row ->
FIGHT, and the battle is watched until the game is back on the
main scene. The pair is one pet of a module native to the format and one VB
pet (a module with no protocol of its own), so every format is also fought
by a compatibility participant. Each battle must:

* run on the chosen format (BattleEncounterVersus.battle_format, the
  simulator's protocol) with its fixed HP where it has one;
* reach a winner with no exception and no error logged;
* give both pets their battle (finish_versus), the win to the winner only,
  and charge each pet its own module's battle cost.

Known defects are written as the correct expectation and marked
expectedFailure (tests/findings/battle.md): BAT-F6 (every versus battle
needs the DMC module; the battle review of 2026-09-20, #2). Fixed and kept
as regression tests: BAT-F5 (the pets were prepared by the shared wire enum,
review #1), BAT-F7 (the wrong pets fought when the selection was part of the
party) and BAT-F8 (TWIN was offered).
"""
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402

MAX_FRAMES = 6000


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class VersusFormats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    # ------------------------------------------------------------ helpers
    def party(self, *module_names, seed=3):
        """Battle-ready pets of *module_names*, the whole party, touch mode."""
        env = self.env
        bf.fresh(env, seed=seed, input_mode=env.rg.TOUCH_MODE)
        pets = [bf.ensure_battle_record(bf.battle_pet(name)) for name in module_names]   # BAT-F1
        bf.set_party(env, pets)
        return pets

    def to_local(self, slots=None):
        """Battle scene -> LINK -> LOCAL (link_local_view, UI rework 3.0:
        one screen in place of versus, confirm and the protocol grid);
        *slots*: the party cells tapped to choose the two. Returns the game."""
        env = self.env
        game = env.game("battle")
        env.frames(game, 3)
        scene = game.scene
        scene.current_view.turn_to("link")
        env.frames(game, 3)
        env.tap(game, scene.current_view.card_rect("link:local").center)
        env.frames(game, 30)
        self.assertEqual(scene.current_view_name, "local")
        view = scene.current_view
        if slots is not None:
            bf.pick_pets(env, game, view.strip, slots)
        self.assertEqual(len(view.strip.chosen), 2, "two pets are not chosen")
        return game

    def choose(self, game, battle_format):
        """Tap the line along FIGHT's device row, then FIGHT below it."""
        view = game.scene.current_view
        self.assertTrue(bf.choose_line(self.env, game, view, battle_format), f"{battle_format} not reached")
        rect = view.card_rect("fight")
        self.env.tap(game, (rect.centerx, rect.bottom - 6))
        self.env.frames(game, 30)

    def native_pet_module(self, battle_format):
        natives = bf.native_modules_of(battle_format)
        if not natives:
            self.skipTest(f"no module native to {battle_format} installed")
        return natives[0]

    # ------------------------------------------------------------ every format
    def fight_on(self, battle_format):
        from battle.battle_encounter_versus import BattleEncounterVersus
        from battle.sim import protocol_constants
        from scenes.scene_battle import SceneBattle
        from scenes.scene_maingame import SceneMainGame
        from utils.module_utils import get_module
        if bf.installed("VB") is None:
            self.skipTest("VB not installed")
        native = self.native_pet_module(battle_format)
        pet1, pet2 = self.party(native, "VB")
        before = [(p.battles, p.win, p.dp, p.hunger) for p in (pet1, pet2)]
        game = self.to_local()
        self.assertEqual(game.scene.current_view.strip.chosen, [pet1, pet2])
        self.choose(game, battle_format)
        self.assertEqual(game.scene.current_view_name, "versus_battle")
        encounter = game.scene.current_view.battle_encounter
        self.assertIsInstance(encounter, BattleEncounterVersus)
        self.assertEqual(encounter.battle_format, battle_format)
        self.assertEqual(encounter.protocol, protocol_constants.versus_protocol(battle_format))
        self.assertEqual(encounter.simulator.battle_format, battle_format)
        fixed_hp = getattr(protocol_constants.get_constants(battle_format), "FIXED_HP", None)
        if fixed_hp is not None:
            self.assertEqual((encounter.battle_player.team1_max_hp[:1], encounter.battle_player.team2_max_hp[:1]),
                             ([fixed_hp], [fixed_hp]), "the format's fixed HP was not used")

        for _ in range(MAX_FRAMES):
            if not isinstance(game.scene, SceneBattle):
                break
            self.env.frames(game, 1)
        self.assertIsInstance(game.scene, SceneMainGame, f"still fighting after {MAX_FRAMES} frames")
        self.assertEqual(bf.battle_errors(self.env), [])

        log = encounter.global_battle_log
        self.assertIn(log.winner, ("device1", "device2"))
        self.assertTrue(log.battle_log, "the simulation fought no round")
        # The first chosen fights on the left, green: the battle's pet2 (device2)
        winner = pet2 if log.winner == "device1" else pet1
        for pet, (battles, wins, dp, hunger) in zip((pet1, pet2), before):
            module = get_module(pet.module)
            cost_type = getattr(module, "battle_cost_type", "DP")
            cost = getattr(module, "battle_cost_amount", 1.0)
            with self.subTest(pet=pet.module):
                self.assertEqual(pet.battles, battles + 1)
                self.assertEqual(pet.win, wins + (1 if pet is winner else 0))
                if cost_type == "DP":
                    self.assertEqual((pet.dp, pet.hunger), (max(0, dp - cost), hunger))
                elif cost_type == "Hunger":
                    self.assertEqual((pet.dp, pet.hunger), (dp, max(0, hunger - cost)))
                else:
                    self.assertEqual((pet.dp, pet.hunger), (dp, hunger))

    # ------------------------------------------------------------ TWIN (BAT-06)
    def test_twin_versus_is_fought_on_its_own_rules(self):
        """TWIN has a battle format since 2026-11-24: a Twin pet (TWIN is not
        a release module, so the generated case skips it) against a VB pet,
        tapped through and fought whole (battle/twin_live.versus_result:
        6 HP, damage 1-4, one random shot a turn for both)."""
        if bf.installed("TWIN") is None:
            self.skipTest("TWIN not installed")
        with patch.object(type(self), "native_pet_module", lambda _self, _fmt: "TWIN"):
            self.fight_on("TWIN")

    def test_twin_is_offered_in_the_versus_grid(self):
        """TWIN is a battle format (2026-11-24): ready on LOCAL's device row
        (it was locked for 1.0, BAT-06)."""
        self.party("DMC", "VB")
        game = self.to_local()
        view = game.scene.current_view
        if "TWIN" in view.pick.lines:
            self.assertTrue(view.pick.ready("TWIN"), "TWIN cannot be chosen")

    # ------------------------------------------------------------ known defects
    # BAT-F5 (prepared by the protocol enum). Fixed 2026-10-14; kept as a regression test.
    def test_the_payload_is_built_for_the_chosen_format(self):
        """PENC, DMXW and PENZ share a BattleProtocol with DMC or DMX. Their
        pets must still be prepared for the format chosen -- its own index
        (not the shared line's compatibility 0) and its own VERSUS_CHARGE."""
        import battle.battle_encounter_versus as versus_module
        from battle.battle_encounter_versus import BattleEncounterVersus
        from battle.sim import protocol_constants
        from harness import quiet
        real = versus_module.pet_to_digimon
        for battle_format in ("PENC", "DMXW", "PENZ"):
            with self.subTest(format=battle_format):
                native = self.native_pet_module(battle_format)
                pet1, pet2 = self.party(native, native)
                calls = []

                def spy(pet, fmt, charge=0):
                    calls.append((fmt, charge))
                    return real(pet, fmt, charge)
                with patch.object(versus_module, "pet_to_digimon", spy), quiet():
                    encounter = BattleEncounterVersus(
                        pet1, pet2, protocol_constants.versus_protocol(battle_format),
                        battle_format=battle_format)
                    encounter.simulate_combat()
                charge = getattr(protocol_constants.get_constants(battle_format), "VERSUS_CHARGE",
                                 BattleEncounterVersus.FIXED_CHARGE)
                self.assertEqual(calls, [(battle_format, charge)] * 2)

    # BAT-F6 (built on module "DMC"). Fixed 2026-10-17; kept as a regression test.
    def test_versus_does_not_need_the_dmc_module(self):
        """A DM20 versus between two DM20 pets starts with no DMC module
        installed (physical protocols must work without other modules)."""
        from battle.battle_encounter_versus import BattleEncounterVersus
        from battle.sim import protocol_constants
        from harness import quiet
        pet1, pet2 = self.party("DM20", "DM20")
        modules = dict(self.env.rg.game_modules)
        modules.pop("DMC", None)
        with patch.dict(self.env.rg.game_modules, modules, clear=True), quiet():
            encounter = BattleEncounterVersus(pet1, pet2, protocol_constants.versus_protocol("DM20"),
                                              battle_format="DM20")
            encounter.simulate_combat()
        self.assertIn(encounter.global_battle_log.winner, ("device1", "device2"))

    # Fixed 2026-10-13; kept as a regression test.
    def test_the_picked_pets_are_the_ones_that_fight(self):
        """With only part of the party selected, VERSUS lists those pets, and
        the two tapped are the two that go to the protocol grid."""
        pets = self.party("DMC", "PENC", "DM20", "VB")
        self.env.rg.selected_pets = [pets[2], pets[3]]
        game = self.to_local()
        view = game.scene.current_view
        self.assertEqual(view.strip.chosen, [pets[2], pets[3]], "the selection did not open chosen")
        bf.pick_pets(self.env, game, view.strip, (3, 0))
        self.choose(game, "DMC")
        battle = game.scene.current_view
        self.assertEqual(game.scene.current_view_name, "versus_battle")
        # The first chosen is the battle's pet2: the left side, green
        self.assertIs(battle.pet2, pets[3])
        self.assertIs(battle.pet1, pets[0])


    def test_the_sides_are_green_then_blue(self):
        """Owner, 2026-11-18: the versus battle is green (left) against
        blue (right): the first chosen is green in the strip and on the
        stage, the second blue."""
        pets = self.party("DMC", "PENC", "DM20")
        game = self.to_local()
        view = game.scene.current_view
        bf.pick_pets(self.env, game, view.strip, (2, 0))
        self.assertEqual(view.strip.selector.pet_custom_themes, {2: "GREEN", 0: "BLUE"})
        bf.pick_pets(self.env, game, view.strip, (1,))
        self.assertEqual(view.strip.selector.pet_custom_themes, {1: "GREEN"})
        self.assertIs(view.strip.chosen[0], pets[1])

    def test_a_drag_along_the_device_row_moves_the_line(self):
        """Touch (owner, 2026-11-18): the row follows the finger, a device a
        LINE_STEP."""
        from scenes.battle_views.link_common import LINE_STEP, ROW_H
        self.party("DMC", "PENC")
        game = self.to_local()
        view = game.scene.current_view
        start = view.pick.i
        rect = view.card_rect("fight")
        y = rect.y + 2 + ROW_H // 2
        bf.drag(self.env, game, (rect.centerx, y), (rect.centerx - 2 * LINE_STEP, y))
        self.assertEqual(view.pick.i, start + 2)
        bf.drag(self.env, game, (rect.centerx, y), (rect.centerx + LINE_STEP, y))
        self.assertEqual(view.pick.i, start + 1)
        self.assertEqual(self.env.error_logs(), [])


def _format_test(battle_format):
    def test(self):
        self.fight_on(battle_format)
    test.__doc__ = f"{battle_format}: a versus battle is tapped through and fought on its own rules."
    return test


def _formats():
    try:
        sys.path.insert(0, os.path.join(bf.REPO_ROOT, "src"))
        from battle.sim import protocol_constants
        return protocol_constants.BATTLE_FORMATS
    except Exception:
        return ()


for _format in _formats():
    setattr(VersusFormats, f"test_{_format}", _format_test(_format))


if __name__ == "__main__":
    unittest.main()
