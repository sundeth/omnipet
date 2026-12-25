# -*- coding: utf-8 -*-
"""Adventure played through SceneBattle like a player, by touch alone.

Checklist BAT-04 (every battle mode works, adventure through its real
screens) and BAT-03 (the module's adventure style and charge are the ones
played). Each case taps from the Battle menu: ADVENTURE -> the module's
button -> GO -> FIGHT (Area Selection) or NEXT / RESET (Next and Reset),
taps through the module's charge minigame, and watches the battle until the
game returns to the main scene. Nothing is driven behind the views' backs
except, in the feeding case, the HP that settles each round
(battle_flow.force_outcome) so the run reaches the feeding menu.

* DMC: an Area Selection, sequential module plays area 1 to its end -- every
  round in turn, until the boss falls or a round is lost;
* DM20: a Next and Reset module fights with NEXT, and RESET puts its
  progress back to area 1 first;
* IC: an area's entry fee is paid when FIGHT is pressed, and with too little
  Fight Money the fight is refused ("No Money") and nothing is charged;
* DMX: the feeding menu between rounds of a long area (Food, then Next)
  feeds the team and the next round starts.

Runs on the harness's fake clock in touch mode; every loop is bounded.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402

#: The longest any case may take: a whole sequential area, three rounds.
MAX_FRAMES = 30000


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class AdventureSceneFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    # ------------------------------------------------------------ helpers
    def start(self, module_name, seed=1, prepare=None):
        """A battle-ready pet of *module_name* alone in the party, the
        Battle scene open on its menu. *prepare* runs before the scene opens."""
        if bf.installed(module_name) is None:
            self.skipTest(f"{module_name} not installed")
        env = self.env
        bf.fresh(env, seed=seed, input_mode=env.rg.TOUCH_MODE)
        pet = bf.ensure_battle_record(bf.battle_pet(module_name))
        bf.set_party(env, [pet])
        if prepare:
            prepare(pet)
        game = env.game("battle")
        env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "main_menu")
        return game, pet

    def tap(self, game, component):
        self.assertTrue(component.visible, f"{component} is not on screen")
        self.env.tap(game, component.rect.center)
        self.env.frames(game, 3)

    def open_card(self, game, tab, key):
        """The Battle scene's *tab*, its tile *key* (battle_views.
        battle_tabs_view, UI rework 3.0): scrolled into sight, tapped, then
        its start played until its view opens."""
        view = game.scene.current_view
        view.turn_to(tab)
        self.assertTrue(view.show_card(key), f"the {tab} tab has no {key} tile")
        self.env.frames(game, 3)
        rect = view.card_rect(key)
        self.assertIsNotNone(rect, f"{key} is not on screen")
        self.env.tap(game, rect.center)
        self.env.frames(game, 30)

    def open_module(self, game, module_name, journey=None):
        """The ADVENTURE tab's card of *module_name*: the module's adventure
        screen (battle_views.adventure_trail_view, 2026-11-17); a module with
        several journeys opens on their list: a tap on *journey*'s row (the
        one under the cursor when None) goes in."""
        scene = game.scene
        self.open_card(game, "adventure", f"adv:{module_name}")
        self.assertEqual(scene.current_view_name, "adventure")
        view = scene.current_view
        if view.picking:
            self.tap_tile(game, view, f"pick:{journey}" if journey else view.grid.current().key)
            self.assertFalse(view.picking)
        if journey is not None:
            self.assertEqual(view.journey.id, journey)
        return view

    def tap_tile(self, game, view, key):
        """A tap on the adventure screen's tile *key*, its start played."""
        rect = view.card_rect(key)
        self.assertIsNotNone(rect, f"{key} is not on screen")
        self.env.tap(game, rect.center)
        self.env.frames(game, 30)

    def play(self, game, win=None, on_phase=None):
        """Watch the adventure until the game leaves the Battle scene, tapping
        the screen through every charge. Returns the rounds' verdicts."""
        from scenes.scene_battle import SceneBattle
        env = self.env
        verdicts, last = [], None
        encounter = None
        for frame in range(MAX_FRAMES):
            scene = game.scene
            if not isinstance(scene, SceneBattle):
                return verdicts
            view = scene.current_view
            current = getattr(view, "battle_encounter", None)
            if current is not None and current is not encounter:
                encounter, last = current, None
            if encounter is not None:
                phase = encounter.phase
                if phase != last:
                    if phase == "charge" and win is not None:
                        bf.force_outcome(encounter, win)
                    if phase == "battle":
                        verdicts.append(encounter.victory_status)
                    if on_phase:
                        on_phase(view, encounter, phase)
                    last = phase
                if phase == "charge" and frame % bf.PRESS_EVERY == 0:
                    env.tap(game, (env.w // 2, env.h // 2))
            env.frames(game, 1)
        self.fail(f"still in the Battle scene after {MAX_FRAMES} frames: {verdicts}")

    def assert_back_in_the_game(self, game):
        from scenes.scene_maingame import SceneMainGame
        self.assertIsInstance(game.scene, SceneMainGame)
        self.assertEqual(bf.battle_errors(self.env), [])

    # ------------------------------------------------------------ cases
    def test_an_area_selection_module_plays_its_first_area(self):
        """DMC: FIGHT on area 1 plays its rounds in turn until the area ends."""
        game, pet = self.start("DMC")
        dp = pet.dp
        area_view = self.open_module(game, "DMC")
        self.assertEqual(area_view._fight_spot(), (1, 1))
        self.tap_tile(game, area_view, "fight")
        self.assertEqual(game.scene.current_view_name, "adventure_battle")
        encounter = game.scene.current_view.battle_encounter
        self.assertEqual((encounter.module.name, encounter.area, encounter.round), ("DMC", 1, 1))

        verdicts = self.play(game)

        self.assert_back_in_the_game(game)
        self.assertTrue(verdicts, "no round was fought")
        self.assertTrue(all(v in ("Victory", "Defeat") for v in verdicts), verdicts)
        # A sequential area goes on while it is won: every round but the last
        # one fought was a win, and the run ends on a loss or the boss.
        self.assertTrue(all(v == "Victory" for v in verdicts[:-1]), verdicts)
        area_rounds = encounter.module.get_area_round_counts()[1]
        self.assertTrue(verdicts[-1] == "Defeat" or len(verdicts) == area_rounds, verdicts)
        self.assertEqual(pet.battles, len(verdicts))
        self.assertEqual(pet.win, verdicts.count("Victory"))
        self.assertEqual(pet.dp, max(0, dp - len(verdicts) * encounter.module.battle_cost_amount))
        cleared = verdicts == ["Victory"] * area_rounds
        self.assertEqual(self.env.gg.battle_area.get("DMC/adventure"), 2 if cleared else 1)
        self.assertEqual(self.env.gg.battle_round.get("DMC/adventure"), 1)

    def test_a_next_and_reset_module_fights_with_next(self):
        """DM20: RESET (pressed twice) puts the progress back to area 1, NEXT
        fights it."""
        def far_along(pet):
            self.env.gg.battle_area["DM20/adventure"] = 7
            self.env.gg.battle_round["DM20/adventure"] = 1
        game, pet = self.start("DM20", prepare=far_along)
        area_view = self.open_module(game, "DM20")
        self.assertTrue(area_view.next_and_reset())
        self.assertIsNone(area_view.card_rect("trail"), "a Next and Reset journey has no area to choose")
        self.tap_tile(game, area_view, "reset")
        self.assertEqual(self.env.gg.battle_area["DM20/adventure"], 7, "one press only asks")
        self.tap_tile(game, area_view, "reset")
        self.assertEqual((self.env.gg.battle_area["DM20/adventure"], self.env.gg.battle_round["DM20/adventure"]), (1, 1))
        self.tap_tile(game, area_view, "fight")
        self.assertEqual(game.scene.current_view_name, "adventure_battle")
        encounter = game.scene.current_view.battle_encounter
        self.assertEqual((encounter.area, encounter.round), (1, 1))
        self.assertIsNotNone(encounter.module.battle_minigame)

        verdicts = self.play(game)

        self.assert_back_in_the_game(game)
        self.assertEqual(len(verdicts), 1, "a Next and Reset battle is one round")
        self.assertEqual(pet.battles, 1)
        self.assertEqual(self.env.gg.battle_area["DM20/adventure"], 2 if verdicts == ["Victory"] else 1)

    def test_an_entry_fee_is_paid_on_fight_or_refused(self):
        """IC: area 2 costs its Fight Money on FIGHT; short of it, FIGHT is
        dimmed and says what is missing.

        The 10X's Coliseum (`adventure`), named: battle_pet builds the pet
        from its record, so it carries device_version 1 (its version), the
        20X's, where a hatched 10X has 0 and would be offered `adventure`."""
        from utils import currency_utils
        module = bf.installed("IC")
        if module is None:
            self.skipTest("IC not installed")
        currency, fee = currency_utils.entry_cost(module, 2, [])
        if fee <= 0:
            self.skipTest("IC area 2 charges no entry fee")

        def at_area_2(pet):
            self.env.gg.battle_area["IC/adventure"] = 2
            self.env.gg.battle_round["IC/adventure"] = 1

        # Short of the fee: refused, nothing charged, no battle.
        game, pet = self.start("IC", prepare=at_area_2)
        currency_utils.add_currency("IC", currency, fee - 1 - currency_utils.get_balance("IC", currency))
        area_view = self.open_module(game, "IC", journey="adventure")
        self.assertEqual(area_view._fight_spot(), (2, 1))
        fight = next(c for c in area_view.grid.cards if c.key == "fight")
        self.assertIn("Entry", fight.disabled or "")
        self.tap_tile(game, area_view, "fight")
        self.assertEqual(game.scene.current_view_name, "adventure")
        self.assertEqual(currency_utils.get_balance("IC", currency), fee - 1)
        self.assertIn("cancel", self.env.sounds)
        self.assertEqual(pet.battles, 0)

        # With the fee: paid once, on FIGHT, and the battle is area 2's.
        game, pet = self.start("IC", prepare=at_area_2)
        currency_utils.add_currency("IC", currency, fee - currency_utils.get_balance("IC", currency))
        area_view = self.open_module(game, "IC", journey="adventure")
        self.tap_tile(game, area_view, "fight")
        self.assertEqual(game.scene.current_view_name, "adventure_battle")
        self.assertEqual(currency_utils.get_balance("IC", currency), 0)
        encounter = game.scene.current_view.battle_encounter
        self.assertEqual((encounter.area, encounter.round), (2, 1))

        verdicts = self.play(game)

        self.assert_back_in_the_game(game)
        self.assertTrue(verdicts)
        self.assertEqual(pet.battles, len(verdicts))
        # Every round won paid its purse on top of the fee already spent.
        journey = module.default_journey()
        rewards = []
        for round_num, verdict in enumerate(verdicts, 1):
            if verdict == "Victory":
                rnd = journey.round_at(2, round_num)
                rewards.append(sum(p.amount for p in rnd.prizes
                                   if p.type == "currency" and p.name == currency and p.chance >= 100))
        self.assertEqual(currency_utils.get_balance("IC", currency), sum(rewards))

    def test_several_journeys_a_list_then_the_header_turns(self):
        """DMX's three adventures: the card opens their list; in a journey,
        L/R turn it in the header and a tap on the header is the list again;
        the journey left is the one under the cursor next time. DMC, with
        one, has neither."""
        from scenes.battle_views.adventure_trail_view import AdventureTrailView
        if bf.installed("DMX") is None or bf.installed("DMC") is None:
            self.skipTest("DMX or DMC not installed")
        AdventureTrailView._journeys = {}
        game, pet = self.start("DMX")
        scene = game.scene
        view = self.open_module(game, "DMX", journey="xa_xb")
        self.assertEqual([j.id for j in view.journeys], ["xa_xb", "xc_xd", "xe_xf"])
        self.env.press(game, "R")
        self.env.frames(game, 10)
        self.assertEqual(view.journey.id, "xc_xd")
        self.env.press(game, "R")
        self.env.frames(game, 10)
        self.assertEqual(view.journey.id, "xe_xf")
        self.env.press(game, "L")
        self.env.frames(game, 10)
        self.assertEqual(view.journey.id, "xc_xd")
        self.tap_tile(game, view, "journey")
        self.assertTrue(view.picking, "the header did not open the list")
        self.assertEqual(view.grid.current().key, "pick:xc_xd")
        # Back: the ADVENTURE tab, on DMX's card; DMX's list is on xc_xd again
        self.tap(game, scene.back_button)
        self.assertEqual(scene.current_view_name, "main_menu")
        self.assertEqual(scene.current_view.tab, "adventure")
        self.assertEqual(scene.current_view.grid.current().key, "adv:DMX")
        self.open_card(game, "adventure", "adv:DMX")
        view = scene.current_view
        self.assertTrue(view.picking)
        self.assertEqual(view.grid.current().key, "pick:xc_xd", "the journey left is not the one it opens on")

        game, pet = self.start("DMC")
        area_view = self.open_module(game, "DMC")
        self.assertEqual(area_view.journey.id, "adventure")
        self.assertIsNone(area_view.card_rect("journey"))

    def test_the_rest_area_between_rounds(self):
        """DMX: after round 3 of a five-round area the REST AREA opens on
        NEXT; FOOD feeds the team, B only brings the cursor back to NEXT,
        NEXT starts round 4."""
        module = bf.installed("DMX")
        if module is None or module.journey("xa_xb") is None:
            self.skipTest("DMX not installed or without its XA/XB journey")
        journey = module.journey("xa_xb")
        # A five-battle area: a feeding stop after its third battle
        area = next((a.area for a in journey.areas
                     if sum(not r.feeding for r in a.rounds) == 5 and any(r.feeding for r in a.rounds)), None)
        if area is None:
            self.skipTest("DMX has no five-round area")

        def at_area(pet):
            from utils import journey_progress
            journey_progress.set_position(journey, area, 1)
            pet.hunger = 1          # room for the Food to show
        game, pet = self.start("DMX", prepare=at_area)
        area_view = self.open_module(game, "DMX", journey="xa_xb")
        self.assertEqual(area_view._fight_spot(), (area, 1))
        self.tap_tile(game, area_view, "fight")
        seen = {}

        def on_phase(view, encounter, phase):
            if phase == "feeding" and "fed" not in seen:
                seen["round"] = encounter.round
                seen["hunger"] = pet.hunger
                prompt = view._prompt
                seen["opened_on"] = prompt.key() if prompt else None
                game.scene.handle_event(("LEFT", None))     # FOOD
                game.scene.handle_event(("A", None))
                seen["fed"] = pet.hunger
                game.scene.handle_event(("B", None))        # the cursor back on NEXT
                seen["after_b"] = (encounter.phase, view._prompt.key() if view._prompt else None)
                game.scene.handle_event(("A", None))        # NEXT
            if phase == "level" and "fed" in seen and "next" not in seen:
                seen["next"] = encounter.round

        from harness import quiet
        with quiet():
            verdicts = self.play(game, win=True, on_phase=on_phase)

        self.assert_back_in_the_game(game)
        self.assertEqual(verdicts, ["Victory"] * 5)
        self.assertIn("fed", seen, "the rest area never opened")
        self.assertEqual(seen["opened_on"], "next")
        self.assertEqual(seen["after_b"], ("feeding", "next"), "B acted instead of moving the cursor")
        # The feeding stop is round 4 of the area's six; the battle after it
        # is round 5 (the fourth of five battles).
        self.assertEqual(seen["round"], 4, "feeding opens after the third battle")
        self.assertGreater(seen["fed"], seen["hunger"], "Food did not feed the team")
        self.assertEqual(seen.get("next"), 5)
        self.assertEqual(self.env.gg.battle_area["DMX/xa_xb"], journey.next_area(area))


if __name__ == "__main__":
    unittest.main()
