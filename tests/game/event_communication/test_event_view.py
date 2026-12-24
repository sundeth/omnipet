# -*- coding: utf-8 -*-
"""Game-level run of the Digimon Twin's Event Communication.

The real game, headless (tests/support/harness.py), with a Twin L and a Twin
R Child in the party. Reached by tapping the screen's own buttons:

    battle menu  LINK -> EVENT (the screen choosing who links; the Specials
                 hub that used to open the Event left the Battle scene)
    Event        the Twins all taking part; START plays ACCESS, OK!, the
                 outcome and the result; AGAIN links them again

Each outcome is played once (the roll patched) so every picture is drawn:
both pets count each Event, the Giant Meat fills them, the Random Feed puts
each pet's item in the inventory, Azulongmon opens the Special Digitama.

How EVENT links follows the owner's rules (2026-11-06): three Twins link
together (two on one side, one on the other); one Twin and no adapter is a
disabled tile; with an adapter the strip picks the one Twin that links with
a real Twin, on the reworked D-Com link (link_event_view.EventLinkView). The adapter is faked: a
port that answers with the Twin's own Event packets (the owner's capture
E1, an R Agumon starting a Random Feed).
"""
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "game", "battle"))
MODULES = os.path.join(REPO_ROOT, "modules")

#: The owner's capture E1 (TWIN_RESEARCH, "The wire, listened"): R Agumon
#: started a Random Feed. Its P1-P4 and P5-P20, interleaved with ours.
E1_TWIN = ("C037 1C47 2C17 D00F F003 083C 3440 647E 643F 0F1F 0919 053E 2920 "
           "C23F 0C14 040C 1206 E219 5529 7F3F").split()
E1_LINE = " ".join(f"r:{theirs} s:0000" for theirs in E1_TWIN)
#: The same R answering an Event we start (its flags 00): ours is the
#: starter code the L pet's START sends (the list's Revolution Meat), as the
#: adapter logs it; who started is read off both P1s (2026-12-04).
ANSWER_LINE = " ".join(f"s:{ours} r:{theirs}" for ours, theirs in zip(
    ["C007", "0607", "0007", "A00F"] + ["0000"] * 16,
    ["0037", "0C47", "2C17", "E00F"] + E1_TWIN[4:]))


class FakePort:
    """What DComView reads and writes of a serial port."""

    def __init__(self):
        self.sent = []
        self.lines = []
        self.is_open = True

    def write(self, data):
        self.sent.append(data.decode() if isinstance(data, bytes) else data)

    def flush(self):
        pass

    def answer(self, line):
        self.lines.append((line + "\n").encode())

    @property
    def in_waiting(self):
        return sum(len(line) for line in self.lines)

    def readline(self):
        return self.lines.pop(0) if self.lines else b""

    def reset_input_buffer(self):
        pass

    def reset_output_buffer(self):
        pass

    def close(self):
        self.is_open = False


@unittest.skipUnless(os.path.isdir(os.path.join(MODULES, "TWIN")), "modules/ is gitignored")
class TwinEventView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", party=[("TWIN", 1), ("TWIN", 2), ("DMC", 1)])

    def setUp(self):
        from models.game_pet import GamePet
        from utils import event_communication as ec
        env = self.env
        env.reset(input_mode=env.rg.TOUCH_MODE)
        self.gg, self.rg = env.gg, env.rg
        self.twins = [p for p in self.gg.pet_list if p.module == "TWIN"]
        self.assertEqual(len(self.twins), 2, "the harness made a Twin L and a Twin R Child")
        sleep = patch.object(GamePet, "should_sleep", return_value=False)
        sleep.start()
        self.addCleanup(sleep.stop)
        # No adapter unless a test plugs one in (this machine may have one).
        self.serial = patch.object(ec, "serial_available", return_value=False)
        self.serial.start()
        self.addCleanup(self.serial.stop)

    def plug_adapter(self):
        """A fake DCom adapter: found and connected at once."""
        from battle.dcom.dcom_controller import DComController
        from utils import event_communication as ec
        self.serial.stop()
        plugged = patch.object(ec, "serial_available", return_value=True)
        plugged.start()
        self.addCleanup(plugged.stop)
        port = FakePort()
        self.port = port

        def connect(controller, name, baud=9600):
            controller.serial_port = port
            controller.connected = True
            controller.device_info = "fake"
            return True
        for target, value in (("find_dcom_devices", lambda controller: [("COM9", "fake adapter")]),
                              ("connect", connect)):
            p = patch.object(DComController, target, value)
            p.start()
            self.addCleanup(p.stop)

    def remove_pets(self, *pets):
        for pet in pets:
            self.gg.pet_list.remove(pet)

    def add_twin(self, version):
        from models.game_pet import GamePet
        from utils.module_utils import get_module
        child = next(m for m in get_module("TWIN").get_monsters_by_stage(3)
                     if m.get("version") == version)
        pet = GamePet(dict(child, module="TWIN"))
        pet.hunger = pet.strength = 4
        self.gg.pet_list.append(pet)
        return pet

    def tap(self, game, component, frames=3):
        self.assertTrue(component.visible, f"{component} is not on screen")
        self.env.tap(game, component.rect.center)
        self.env.frames(game, frames)

    def open_event(self, roll=None):
        """LINK -> EVENT -> START: the Event playing (the roll patched to
        *roll*, an EventResult or a list of them, for every Event of the
        test when given)."""
        from utils import event_communication as ec
        if roll is not None:
            kwargs = {"side_effect": roll} if isinstance(roll, list) else {"return_value": roll}
            patcher = patch.object(ec, "roll", **kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)
        game, screen = self.open_link_event()
        self.env.tap(game, screen.card_rect("start").center)
        self.env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "event_communication")
        return game, game.scene.current_view

    def play(self, game, view):
        """Frames until the result shows (ACCESS, OK! and the outcome take
        under 20 s at any frame rate: Azulongmon's 14 s is the longest, at
        the devices' pace)."""
        from core import constants
        for _ in range(int(20 * constants.FRAME_RATE) // 30 + 1):
            if view.phase == "result":
                break
            self.env.frames(game, 30)
        self.assertEqual(view.phase, "result")

    def errors(self):
        return [line for line in self.env.logs if "Traceback" in line or "ERROR" in line]

    def test_an_event_plays_and_again(self):
        game, view = self.open_event()
        self.assertNotEqual(view.phase, "select", "the Event did not start at once")
        self.play(game, view)
        self.assertEqual([p.event_communications for p in self.twins], [1, 1])
        self.assertTrue(view.result_labels, "the result is written out")
        self.assertTrue(view.again_button.enabled)
        self.tap(game, view.again_button)
        self.play(game, view)
        self.assertEqual([p.event_communications for p in self.twins], [2, 2])
        self.tap(game, view.back_button)
        self.assertEqual(game.scene.current_view_name, "event", "BACK: the LINK tab's EVENT screen")
        self.assertEqual(self.errors(), [])

    def test_no_old_widgets(self):
        """code_audit Q2: the Event view and the link with a real Twin are on
        the reworked frame, none of the 1.0 screen's widgets left."""
        # (Its Labels and VersusDisplay are gone from the game: 2026-11-29)
        from ui.components.button import Button
        from ui.components.pet_selector import PetSelector
        game, view = self.open_event()
        self.assertTrue(game.scene.framed())
        old = (Button, PetSelector)
        self.assertEqual([c for c in game.scene.ui_manager.components if type(c) in old], [])
        self.play(game, view)
        self.assertEqual([c for c in game.scene.ui_manager.components if type(c) in old], [])

    def test_every_outcome_is_drawn(self):
        from utils import event_communication as ec
        from utils.inventory_utils import get_inventory_value, get_item_by_name
        from utils.utils_unlocks import is_unlocked
        results = [
            ec.EventResult("fill_hunger", True),
            ec.EventResult("fill_strength", True),
            ec.EventResult("item", True, items=("Bomb", "Timer")),
            ec.EventResult("egg", True, unlock="event_egg"),
            ec.EventResult("nothing", True),
        ]
        for twin in self.twins:
            twin.hunger = 0
        bomb, timer = (get_item_by_name("TWIN", n).id for n in ("Bomb", "Timer"))
        before = get_inventory_value(bomb), get_inventory_value(timer)
        game, view = self.open_event(roll=results)
        self.play(game, view)
        self.assertEqual([p.hunger for p in self.twins], [p.stomach for p in self.twins])
        for expected in results[1:]:
            with self.subTest(outcome=expected.outcome):
                self.tap(game, view.again_button)
                self.play(game, view)
                self.assertEqual(view.result.outcome, expected.outcome)
        self.assertEqual((get_inventory_value(bomb), get_inventory_value(timer)),
                         (before[0] + 1, before[1] + 1))
        from core import game_globals
        self.assertTrue([key for key in game_globals.gcell_fragments if key.startswith("TWIN@")],
                        "the Event leaves its egg for the next hatch")
        self.assertFalse(is_unlocked("TWIN", None, "event_egg"))
        self.assertEqual([p.event_communications for p in self.twins], [5, 5])
        self.assertEqual(self.errors(), [])

    def test_the_twins_own_art(self):
        """modules/TWIN/animations and items (utilities/TWIN/make_event_art.py):
        the stage is the LCD, every picture is the module's."""
        game, view = self.open_event()
        self.assertTrue(view.lcd)
        art = view._art
        self.assertEqual([len(art[n]) for n in ("event_access", "event_ok", "event_food",
                                                "event_train", "event_special_egg")],
                         [1, 1, 3, 3, 2])
        bomb, timer = view._feed("Bomb"), view._feed("Timer")
        self.assertEqual(len(bomb["hit"]), 1, "the Bomb explodes")
        self.assertNotIn("after", bomb, "no flat shape: then its LOSE frame (owner, 2026-12-06)")
        self.assertEqual(len(timer["drop"]), 3, "Clockmon brings the Timer")
        banana = view._feed("Banana")
        self.assertEqual((banana["kind"], len(banana["slip"])), ("slip", 1), "the Digimon slips on the Banana")
        for name in ("Apple", "Medicine", "Cake"):
            self.assertEqual(len(view._feed(name)["eat"]), 4, f"the {name} is eaten down")
        gift = view._props["gift"]
        for name in ("Apple", "Medicine", "Cake", "Banana", "Bomb", "Timer"):
            icon = view._feed(name)["icon"]
            self.assertIsNot(icon, gift, f"{name} has its own picture")
            self.assertEqual(icon.get_size(), (24, 24), f"{name}: 8 dots at the Event's 3 pixels")
        self.play(game, view)
        self.assertEqual(self.errors(), [])

    def test_both_digimon_stay_on_screen(self):
        """Owner, 2026-11-24: through the Meat and the Sandbag both Digimon
        are drawn on every frame (the second used to go at the last step)."""
        from utils import event_communication as ec
        for outcome in ("fill_hunger", "fill_strength"):
            with self.subTest(outcome=outcome):
                game, view = self.open_event(roll=ec.EventResult(outcome, True))
                drawn = []
                real = view._draw_pet

                def spy(surface, pet, side, row, frame, shift=0):
                    drawn[-1].add(id(pet))
                    self.assertIsNotNone(view._pet_frame(pet, frame, side == 0), "a blank frame")
                    return real(surface, pet, side, row, frame, shift)
                view._draw_pet = spy
                while view.phase != "result":
                    drawn.append(set())
                    self.env.frames(game, 1)
                shown = [d for d in drawn[:-1] if d]
                self.assertTrue(shown)
                self.assertTrue(all(len(d) == 2 for d in shown), "a Digimon left the stage")

    def test_the_devices_sounds_play(self):
        from utils import event_communication as ec
        del self.env.sounds[:]
        game, view = self.open_event(roll=ec.EventResult("item", True, items=("Bomb", "Timer")))
        self.play(game, view)
        for name in ("twin_event_access", "twin_event_bomb", "twin_event_clockmon", "twin_happy"):
            self.assertIn(name, self.env.sounds)

    def test_no_cheer_after_the_bomb(self):
        """The devices show no happy frame after the Bomb; the other cheers."""
        from models.animation import PetFrame
        from utils import event_communication as ec
        game, view = self.open_event(roll=ec.EventResult("item", True, items=("Bomb", "Apple")))
        self.play(game, view)
        frames = {}
        real = view._draw_pet

        def spy(surface, pet, side, row, frame, shift=0):
            frames[id(pet)] = frame
            return real(surface, pet, side, row, frame, shift)
        view._draw_pet = spy
        self.env.frames(game, 1)
        bombed, fed = view.group
        self.assertEqual(frames[id(bombed)], PetFrame.LOSE.value, "after the explosion: its LOSE frame")
        self.assertEqual(frames[id(fed)], PetFrame.HAPPY.value)

    def test_a_feed_applies_its_stat_at_once_not_weight(self):
        """Owner, 2026-12-06, on the devices: the Event "does apply the food
        effect for the main stat", never the weight: the Apple's Hunger +2
        and the Medicine's Strength -5 now, their weight when fed."""
        from utils import event_communication as ec
        a, b = self.twins
        a.hunger, a.weight = 0, 30
        b.strength, b.weight = 10, 30
        game, view = self.open_event(roll=ec.EventResult("item", True, items=("Apple", "Medicine")))
        self.play(game, view)
        self.assertEqual((a.hunger, a.weight), (2, 30), "the Apple: Hunger +2, no weight")
        self.assertEqual((b.strength, b.weight), (5, 30), "the Medicine: Strength -5, no weight")

    def test_a_pet_the_event_makes_burpmon_slips_as_it_was(self):
        """Owner, 2026-12-06 (video): the Digimon slips on the Banana in its
        own form; the change to Burpmon (shake and smoke) plays afterwards on
        the main screen, so the Event draws the form the pet left."""
        from utils import event_communication as ec
        burpmon, other = self.twins
        burpmon.weight = other.weight = 30
        burpmon.become_burpmon()
        self.rg.burpmon_changes.clear()                  # its own change is not this test's
        self.addCleanup(self.rg.burpmon_changes.clear)
        before = list(self.rg.pet_sprites[other])
        game, view = self.open_event(roll=ec.EventResult("item", True, items=("Banana", "Banana")))
        self.assertTrue(other.burpmon_active, "the Event made it Burpmon")
        self.assertIn(other, self.rg.burpmon_changes, "its change waits for the main screen")
        self.assertIsNot(self.rg.pet_sprites[other][0], before[0], "its sprites are Burpmon's now")
        self.assertIs(view._pet_frame(other, 0, False), before[0], "drawn as it was")
        right = view._pet_frame(other, 0, True)
        self.assertIsNotNone(right)
        self.assertEqual(right.get_size(), before[0].get_size())
        self.assertIsNot(right, before[0], "facing right: mirrored")
        self.play(game, view)
        self.assertEqual(self.errors(), [])

    def test_the_banana_slips(self):
        """Owner, 2026-12-04 (video and dot captures): the Digimon comes in,
        the Banana comes in, the Digimon slips on it (its EAT2 turned over)
        and lies in NAP1; the same scene as when it is fed (ui.item_scenes)."""
        from core import constants
        from models.animation import PetFrame
        from utils import event_communication as ec
        # With the Bomb, whose scene is longer: the Banana's Digimon is back
        # on its feet before the result
        game, view = self.open_event(roll=ec.EventResult("item", True, items=("Banana", "Bomb")))
        slipping = view.group[0]
        asked = []
        real = view._pet_frame

        def spy(pet, frame, facing_right):
            if pet is slipping:
                asked.append(frame)
            return real(pet, frame, facing_right)
        view._pet_frame = spy
        seen = {}
        for seconds in (0.3, 1.5, 3.0, 5.0, 6.9):
            del asked[:]
            view.phase, view.timer = "show", int(seconds * constants.FRAME_RATE)
            self.env.frames(game, 1)
            seen[seconds] = set(asked)
        self.assertTrue(seen[1.5] & {PetFrame.IDLE1.value, PetFrame.IDLE2.value})
        self.assertEqual(seen[3.0], {PetFrame.EAT2.value}, "turned over")
        self.assertEqual(seen[5.0], {PetFrame.NAP1.value}, "lying down")
        idle = {PetFrame.IDLE1.value, PetFrame.IDLE2.value}
        self.assertEqual(view.phase, "show")
        self.assertTrue(seen[6.9] and seen[6.9] <= idle, "back on its feet once it is over")
        self.assertEqual(self.errors(), [])

    def test_the_banana_sounds_as_it_falls(self):
        """Owner, 2026-12-05: the Banana's animation "is great, but missing
        sound": its slip sounds 0.1 s after the fall's first picture (his
        video), not as the outcome starts."""
        from core import constants
        from utils import event_communication as ec
        game, view = self.open_event(roll=ec.EventResult("item", True, items=("Banana", "Banana")))
        view.phase, view.timer = "show", 0
        del self.env.sounds[:]
        self.env.frames(game, int(2.7 * constants.FRAME_RATE))
        self.assertNotIn("twin_event_slip", self.env.sounds, "before the fall")
        self.env.frames(game, int(0.4 * constants.FRAME_RATE))
        self.assertEqual(self.env.sounds.count("twin_event_slip"), 1, "once, both slipping")

    def test_three_twins_link_together(self):
        """Owner, 2026-11-06: every Twin in the party takes part; the extra
        repeats its side's part (two L on the left, the R on the right)."""
        from utils import event_communication as ec
        third = self.add_twin(1)
        game, view = self.open_event(roll=ec.EventResult("item", True, items=("Apple", "Cake", "Bomb")))
        self.assertEqual(view.mode, ec.LOCAL)
        self.assertEqual(len(view.group), 3, "all three take part")
        self.assertEqual([len(view.left), len(view.right)], [2, 1])
        self.assertEqual(view._rows(), 2)
        self.play(game, view)
        self.assertEqual([p.event_communications for p in self.twins + [third]], [1, 1, 1])
        self.assertEqual(len(view.result_labels), 4, "Random Feed! and an item each")
        self.assertEqual(self.errors(), [])

    def open_real_link(self):
        """One Twin and the adapter: LINK -> EVENT -> START, the link."""
        self.remove_pets(self.twins[1])
        self.plug_adapter()
        game, screen = self.open_link_event()
        self.env.tap(game, screen.card_rect("start").center)
        self.env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "event_link")
        self.env.frames(game, 30)           # the tiles come in
        return game, game.scene.current_view

    def test_one_twin_with_an_adapter_links_with_a_real_twin(self):
        """The Twin starts a Random Feed (its R against our L: the cross
        table) and our pet draws its own item."""
        from scenes.battle_views.link_event_view import EventLinkView
        from utils.inventory_utils import get_item_by_name
        pet = self.twins[0]
        game, link_view = self.open_real_link()
        self.assertIsInstance(link_view, EventLinkView)
        self.assertTrue(game.scene.framed(), "the link is on the reworked frame")
        self.assertEqual(link_view.selected_pets, [pet])
        self.assertEqual([c.key for c in link_view.grid.cards], ["start", "cancel"])
        self.assertTrue(self.port.sent, "the answering code went out")
        self.assertTrue(self.port.sent[0].startswith("IC2-0007-^0607-0007-@400F"),
                        "an L answers claiming the L")
        self.port.answer(E1_LINE)
        self.env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "event_communication")
        view = game.scene.current_view
        self.assertEqual(view.result.outcome, "item")
        self.assertTrue(view.result.cross)
        self.assertEqual(len(view.result.items), 1)
        self.assertIsNotNone(get_item_by_name("TWIN", view.result.items[0]))
        self.play(game, view)
        self.assertEqual(pet.event_communications, 1)
        self.assertTrue(view.again_button.enabled)
        self.tap(game, view.back_button)
        self.assertEqual(game.scene.current_view_name, "event", "BACK: the LINK tab's EVENT screen")
        self.assertEqual(self.errors(), [])

    def test_start_on_the_link_starts_the_event(self):
        """START sends the outcome rolled for our pet, the DigiROM list's
        starter code; the Twin's answer settles it."""
        from utils import event_communication as ec
        game, link_view = self.open_real_link()
        with patch.object(ec, "roll", return_value=ec.EventResult("fill_hunger", True)):
            self.env.tap(game, link_view.card_rect("start").center)
            self.env.frames(game, 30)       # the tile's launch, then START
        self.assertEqual(self.port.sent[-1][:23], "IC1-C007-0607-0007-A00F",
                         "Meat from an L: the list's Revolution Meat")
        self.port.answer(ANSWER_LINE)
        self.env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "event_communication")
        view = game.scene.current_view
        self.assertEqual(view.result.outcome, "fill_hunger")
        self.assertEqual(self.twins[0].hunger, self.twins[0].stomach)

    def test_cancel_on_the_link_goes_back_to_event(self):
        game, link_view = self.open_real_link()
        self.env.tap(game, link_view.card_rect("cancel").center)
        self.env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "event")
        self.assertEqual(self.errors(), [])

    # ------------------------------------------------------------ from LINK
    def open_link_event(self):
        """Battle scene -> LINK -> EVENT (link_event_view, UI rework 3.0)."""
        env = self.env
        game = env.game("battle")
        env.frames(game, 3)
        tabs = game.scene.current_view
        tabs.turn_to("link")
        env.frames(game, 3)
        rect = tabs.card_rect("link:event")
        self.assertIsNotNone(rect, "no EVENT tile")
        env.tap(game, rect.center)
        env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "event")
        return game, game.scene.current_view

    def test_the_link_tab_opens_the_event_screen(self):
        """EVENT: the Twins on two sides, START plays the Event (the old
        view's playback), its BACK comes back to EVENT, BACK there to LINK."""
        from utils import event_communication as ec
        game, view = self.open_link_event()
        self.assertEqual(view.mode, ec.LOCAL)
        self.assertEqual(view.group(), self.twins)
        rect = view.card_rect("start")
        self.env.tap(game, rect.center)
        self.env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "event_communication")
        played = game.scene.current_view
        self.assertNotEqual(played.phase, "select", "the Event did not start at once")
        self.play(game, played)
        self.assertEqual([p.event_communications for p in self.twins], [1, 1])
        self.tap(game, played.back_button)
        self.assertEqual(game.scene.current_view_name, "event")
        game.scene.on_back()
        self.env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "main_menu")
        self.assertEqual(game.scene.current_view.tab, "link")
        self.assertEqual(self.errors(), [])

    def test_one_twin_alone_cannot_start(self):
        """One Twin and no adapter: the LINK tab's EVENT tile is dimmed with
        the reason, and a tap opens nothing."""
        self.remove_pets(self.twins[1])
        env = self.env
        game = env.game("battle")
        env.frames(game, 3)
        tabs = game.scene.current_view
        tabs.turn_to("link")
        env.frames(game, 3)
        card = next(c for c in tabs.grid.cards if c.key == "link:event")
        self.assertTrue(card.disabled, "the tile is not dimmed")
        env.tap(game, tabs.card_rect("link:event").center)
        env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "main_menu")

    def test_with_an_adapter_the_strip_picks_the_one_that_links(self):
        from utils import event_communication as ec
        import battle_flow as bf
        self.plug_adapter()
        game, view = self.open_link_event()
        self.assertEqual(view.mode, ec.SERIAL)
        self.assertEqual(view.group(), [self.twins[0]])
        index = view.strip.selector.pets.index(self.twins[1])
        bf.pick_pets(self.env, game, view.strip, (index,))
        self.assertEqual(view.group(), [self.twins[1]])
        self.env.tap(game, view.card_rect("start").center)
        self.env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "event_link")
        self.assertEqual(game.scene.current_view.selected_pets, [self.twins[1]])

    def test_a_b_press_skips_to_the_result(self):
        game, view = self.open_event()
        view.handle_event(("A", None))
        self.assertEqual(view.phase, "result")
        self.assertEqual([p.event_communications for p in self.twins], [1, 1])


if __name__ == "__main__":
    unittest.main()
