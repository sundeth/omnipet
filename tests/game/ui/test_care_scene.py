"""The Care scene, the DinoKun's spa (scenes.scene_care, 2026-12-18; the
owner's pick of the SPA mockup, utilities/claude/ui_rework/care_spa_mockups.py):

* the poop button opens it while a hatched, living `_kun` pet is in the
  party; without one it flushes on the main screen as before
* CLEAN hands back to the main screen's own flush (owner: "the poops are
  there not in the bath"), refused as the main screen refuses it
* BATH: a point of Happiness at the moment the guest comes out of the tub,
  for the strip's DinoKun only (a Digimon, an asleep DinoKun take none; a
  Digimon at BATH or PET is told so on the bar); a pet without the meter
  only enjoys it
* PET: a point of Happiness and an Education step when the hand has done
  its two beats, not past the top
* SCOLD (2026-12-20), where the party has a Digimon with Discipline: the
  misbehaving one stops and its Discipline goes up a step when the two
  shouts are over; one that behaves only sulks. A party of Tamagotchis has
  CLEAN and SCOLD alone, a DinoKun beside them all four tags
* ONLY: those below the top; leaving during a show still gives its effect
* flash safety (test_flash_safety.py's rule) over the bath and the petting;
  the room is baked once per lantern state and fog step, not a frame
"""
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "game", "evolution"))
MODULES = os.path.join(REPO_ROOT, "modules")

from test_xros_animation import MOST, changes, luminance, worst_second  # noqa: E402

KUN, KUN2, DIGIMON = ("DINOKUN", "Gaokun"), ("DINOKUN", "Shizukun"), ("DMC", "Agumon")
CHI, CHI2 = ("TAMA", "Kuchipatchi"), ("TAMA", "Mametchi")


def has(*names):
    return all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in names)


@unittest.skipUnless(has("DINOKUN", "DMC"), "modules/ is gitignored")
class CareScene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        self.rg.care_flush = False

    # ------------------------------------------------------------ helpers
    def party(self, *members, happiness=1, education=0):
        from models.game_pet import GamePet
        from utils.pet_utils import refresh_pet_sizes
        pets = []
        for module, name in members:
            row = self.rg.game_modules[module].find_monster(name)
            pet = GamePet(dict(row, module=module))
            pet.happiness, pet.thirst, pet.education = happiness, 4, education
            pets.append(pet)
        self.gg.pet_list = pets
        self.gg.poop_list = []
        self.rg.selected_pets = []
        refresh_pet_sizes()
        for pet in pets:
            pet.load_sprite()
        return pets

    def poop(self, pet, n=1):
        from models.game_poop import GamePoop
        for k in range(n):
            self.gg.poop_list.append(GamePoop(60 + 20 * k, 150, module=pet.module))
        pet.unflushed_poops = n

    def care(self, action=None):
        """The main screen, then the poop button: the Care scene, on *action*."""
        game = self.env.game("game")
        game.scene._press_menu(4, False)
        self.env.frames(game, 2)
        self.assertEqual(type(game.scene).__name__, "SceneCare")
        if action:
            game.scene.choose(game.scene.actions.index(action))
        self.env.frames(game, 1)
        return game

    def seconds(self, game, s):
        from core import constants
        self.env.frames(game, int(round(s * constants.FRAME_RATE)))

    # ------------------------------------------------------------ routing
    def test_without_a_dinokun_the_poop_button_flushes_here(self):
        pets = self.party(DIGIMON)
        game = self.env.game("game")
        scene = game.scene
        self.assertFalse(scene._care_party())
        self.assertFalse(scene._menu_can_open(4))           # no poop: refused, as before
        self.poop(pets[0])
        self.assertTrue(scene._menu_can_open(4))
        scene._press_menu(4, False)
        self.env.frames(game, 2)
        self.assertIs(game.scene, scene)
        self.assertTrue(scene.cleaning)

    def test_a_dinokun_opens_the_spa_even_without_poop(self):
        self.party(KUN, DIGIMON)
        game = self.env.game("game")
        self.assertTrue(game.scene._care_party())
        self.assertTrue(game.scene._menu_can_open(4))
        game.scene._press_menu(4, False)
        self.env.frames(game, 2)
        self.assertEqual(type(game.scene).__name__, "SceneCare")

    def test_an_egg_or_a_dead_dinokun_does_not(self):
        from scenes.scene_maingame import SceneMainGame
        pets = self.party(KUN, DIGIMON)
        pets[0].state = "dead"
        self.assertFalse(SceneMainGame._care_party())
        pets[0].state, pets[0].stage = "idle", 0
        self.assertFalse(SceneMainGame._care_party())

    # ------------------------------------------------------------ CLEAN
    def test_clean_without_poop_is_refused(self):
        self.party(KUN)
        game = self.care("clean")
        del self.env.sounds[:]
        self.env.press(game, "A")
        self.env.frames(game, 2)
        self.assertEqual(type(game.scene).__name__, "SceneCare")
        self.assertIn("cancel", self.env.sounds)
        self.assertEqual(game.scene.line[0], "No poop to clean")

    def test_clean_refused_when_the_main_screen_would_not_flush(self):
        pets = self.party(KUN)
        self.poop(pets[0])
        game = self.care("clean")
        with patch("scenes.scene_maingame.SceneMainGame._can_flush", staticmethod(lambda: False)):
            self.env.press(game, "A")
            self.env.frames(game, 2)
        self.assertEqual(type(game.scene).__name__, "SceneCare")
        self.assertEqual(len(self.gg.poop_list), 1)

    def test_clean_hands_back_to_the_main_screens_flush(self):
        pets = self.party(KUN, DIGIMON)
        self.poop(pets[0], 2)
        self.poop(pets[1], 1)
        self.gg.poop_list = self.gg.poop_list[:3]
        game = self.care("clean")
        self.assertEqual(game.scene.describe(), "Clean 3 poops: Gaokun and Agumon")
        self.env.press(game, "A")
        self.env.frames(game, 2)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        self.assertTrue(game.scene.cleaning)
        self.assertFalse(self.rg.care_flush)
        self.seconds(game, 4)
        self.assertFalse(game.scene.cleaning)
        self.assertEqual(self.gg.poop_list, [])
        self.assertEqual([p.unflushed_poops for p in pets], [0, 0])

    # ------------------------------------------------------------ BATH
    def test_the_bath_gives_happiness_when_the_guest_comes_out(self):
        from scenes import scene_care
        pets = self.party(KUN, DIGIMON, KUN2)
        game = self.care("bath")
        scene = game.scene
        self.assertEqual(scene.describe(), "A bath for Gaokun and Shizukun")
        self.env.press(game, "A")
        self.assertTrue(scene.busy())
        self.seconds(game, scene_care.BATH_OUT - 0.2)
        self.assertEqual([p.happiness for p in pets], [1, 1, 1])
        self.assertIsNotNone(scene.motion)
        self.seconds(game, 0.4)
        self.assertEqual([p.happiness for p in pets], [2, 1, 2])
        self.assertIs(scene.towel_on, pets[0])
        self.seconds(game, scene_care.BATH_END - scene_care.BATH_OUT)
        self.assertFalse(scene.busy())
        self.assertEqual([p.happiness for p in pets], [2, 1, 2])     # once

    def test_a_pet_without_the_meter_only_enjoys_the_bath(self):
        from scenes import scene_care
        from utils import need_meters
        pets = self.party(KUN)
        game = self.care("bath")
        with patch.object(need_meters, "shown", lambda module, meter: False):
            self.env.press(game, "A")
            self.seconds(game, scene_care.BATH_OUT + 0.2)
        self.assertEqual(pets[0].happiness, 1)
        self.assertEqual(game.scene.line[0], "Gaokun enjoyed the bath")

    def test_only_dinokun_take_baths_or_petting(self):
        pets = self.party(KUN, DIGIMON)
        self.rg.selected_pets = [pets[1]]
        for action in ("bath", "pet"):
            game = self.care(action)
            self.assertEqual(game.scene.describe(), game.scene.why_not(action))
            self.assertIn("Only DinoKun", game.scene.describe())
            self.env.press(game, "A")
            self.env.frames(game, 1)
            self.assertFalse(game.scene.busy())
            self.assertEqual(game.scene._note(pets[1]), game.scene.why_not(action))
        self.assertEqual(pets[0].happiness, 1)

    def test_an_asleep_dinokun_is_left_alone(self):
        pets = self.party(KUN, KUN2)
        pets[1].state = "nap"
        game = self.care("bath")
        self.assertEqual(game.scene.takers(), [pets[0]])
        self.assertEqual(game.scene._note(pets[1]), "Shizukun is asleep")

    def test_leaving_during_the_bath_still_gives_it(self):
        pets = self.party(KUN)
        game = self.care("bath")
        self.env.press(game, "A")
        self.seconds(game, 1.0)
        self.env.press(game, "B")
        self.env.frames(game, 2)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        self.assertEqual(pets[0].happiness, 2)

    # ------------------------------------------------------------ PET
    def test_petting_raises_happiness_and_education_once(self):
        from scenes import scene_care
        pets = self.party(KUN, happiness=4, education=3)
        game = self.care("pet")
        self.assertEqual(game.scene.describe(), "Pet Gaokun: Education B+ up")
        self.env.press(game, "A")
        self.seconds(game, scene_care.PET_LAND - 0.2)
        self.assertEqual((pets[0].happiness, pets[0].education), (4, 3))
        self.seconds(game, 0.4)
        self.assertEqual((pets[0].happiness, pets[0].education), (4, 4))
        self.assertEqual(game.scene.line[0], "Gaokun is happy: Education A+")
        self.assertTrue(game.scene.hearts or game.scene.grade_steps)
        self.seconds(game, scene_care.PET_END)
        self.assertEqual(game.scene.describe(), "Pet Gaokun: Education A+, the top")
        self.env.press(game, "A")
        self.seconds(game, scene_care.PET_END + 0.2)
        self.assertEqual((pets[0].happiness, pets[0].education), (4, 4))

    def test_only_mode_takes_those_below_the_top(self):
        from utils.pet_utils import set_scene_strategy
        pets = self.party(KUN, KUN2, happiness=4)
        pets[1].happiness = 2
        set_scene_strategy("care", 1)
        try:
            game = self.care("bath")
            self.assertEqual(game.scene.takers(), [pets[1]])
            pets[1].happiness = 4
            self.assertEqual(game.scene.takers(), [])
            self.assertEqual(game.scene.describe(), "Nobody needs a bath")
            pets[0].education = 0
            self.assertEqual(game.scene.takers("pet"), [pets[0], pets[1]])
        finally:
            set_scene_strategy("care", 0)

    # ------------------------------------------------------------ SCOLD
    def test_the_tags_are_the_partys(self):
        from scenes.scene_care import party_actions
        self.assertEqual(party_actions(self.party(KUN, DIGIMON)), ("clean", "bath", "pet"))
        if has("TAMA"):
            self.assertEqual(party_actions(self.party(CHI, DIGIMON)), ("clean", "scold"))
            self.assertEqual(party_actions(self.party(CHI, KUN)), ("clean", "bath", "pet", "scold"))
            self.assertEqual(self.care().scene.actions, ("clean", "bath", "pet", "scold"))

    @unittest.skipUnless(has("TAMA"), "modules/ is gitignored")
    def test_a_scolding_stops_the_one_that_misbehaves(self):
        from scenes import scene_care
        pets = self.party(CHI, CHI2)
        for pet in pets:
            pet.discipline = 25
        pets[0].misbehaving = 9
        game = self.care("scold")
        scene = game.scene
        self.assertFalse(scene_care.lit(pets[0]))
        self.assertEqual(scene.takers(), [pets[0]])
        self.assertEqual(scene.describe(), "Scold Kuchipatchi: misbehaving")
        del self.env.sounds[:]
        self.env.press(game, "A")
        self.seconds(game, 0.2)
        self.assertEqual(scene.pose_of(pets[0])[0], "angry")
        self.assertIsNotNone(scene.cloud())
        # the original Tamagotchi's scolding (owner, 2026-12-21), sound 73
        self.assertIn("chi_scold", self.env.sounds)
        from models.game_sound import GameSound
        labels = {label: number for number, label in GameSound("assets/dmc_sounds").sound_labels.items()}
        self.assertEqual(labels["chi_scold"], 73)
        self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, "assets", "dmc_sounds", "73.wav")))
        self.seconds(game, scene_care.SCOLD_LAND - 0.4)
        self.assertEqual((pets[0].discipline, pets[0].misbehaving), (25, 9))
        self.seconds(game, 0.4)
        self.assertEqual((pets[0].discipline, pets[0].misbehaving), (50, 0))
        self.assertEqual(pets[1].discipline, 25)
        self.assertEqual(scene.line[0], "Kuchipatchi: Discipline 50%")
        self.assertIsNone(scene.cloud())

    @unittest.skipUnless(has("TAMA"), "modules/ is gitignored")
    def test_a_scolding_for_nothing_changes_nothing(self):
        from scenes import scene_care
        pets = self.party(CHI)
        pets[0].discipline = 50
        game = self.care("scold")
        self.assertEqual(game.scene.describe(), "Kuchipatchi behaves: no need to scold")
        self.env.press(game, "A")
        self.seconds(game, scene_care.SCOLD_LAND + 0.2)
        self.assertEqual((pets[0].discipline, pets[0].discipline_mistakes), (50, 0))
        self.assertEqual(game.scene.line[0], "Kuchipatchi had done nothing wrong")

    @unittest.skipUnless(has("TAMA"), "modules/ is gitignored")
    def test_an_asleep_tamagotchi_is_not_scolded(self):
        pets = self.party(CHI)
        pets[0].state = "nap"
        game = self.care("scold")
        self.assertEqual(game.scene.takers(), [])
        self.assertEqual(game.scene.describe(), "Kuchipatchi is asleep")

    # ------------------------------------------------------------ the room
    def test_the_lanterns(self):
        from scenes.scene_care import lit
        pets = self.party(KUN, DIGIMON, happiness=4)
        self.assertEqual([lit(p) for p in pets], [True, True])
        pets[0].happiness = 3
        self.poop(pets[1])
        self.assertEqual([lit(p) for p in pets], [False, False])
        pets[1].state = "dead"
        self.assertFalse(lit(pets[1]))

    def test_the_room_is_baked_once_a_state_not_a_frame(self):
        from ui import spa_art
        self.party(KUN, DIGIMON)
        game = self.care("bath")
        calls = [0]
        real = spa_art.backdrop

        def counting(lights, fog):
            calls[0] += 1
            return real(lights, fog)
        with patch.object(spa_art, "backdrop", counting):
            self.seconds(game, 2)
            self.assertEqual(calls[0], 0)
            self.env.press(game, "A")
            self.seconds(game, 8)
        # the fog's steps up and down and a lantern lit, each baked once
        self.assertLessEqual(calls[0], 8)

    def test_wide_forms_draw_at_the_strips_scale(self):
        """A 19 x 16 `_kun` form in the strip at its pet_scale (2x), as the
        16 x 16 art; it was fitted at 1x (PetSelector._sprite)."""
        import pygame
        from ui.components.pet_selector import PetSelector
        selector = PetSelector(4, 182, 232, 42)
        selector.pet_scale = 2
        wide = pygame.transform.scale(pygame.Surface((19, 16), pygame.SRCALPHA), (57, 48))
        wide.fill((200, 120, 40, 255), (3, 3, 51, 42))
        square = pygame.transform.scale(pygame.Surface((16, 16), pygame.SRCALPHA), (48, 48))
        square.fill((200, 120, 40, 255), (3, 3, 42, 42))
        self.assertEqual(selector._sprite(wide, 32, 255).get_size(), (38, 32))
        self.assertEqual(selector._sprite(square, 32, 255).get_size(), (32, 32))

    def worst_flash(self, game, shows):
        """*shows* ((action, seconds), ...) played one after the other: the
        most changes in a second of any part of the screen."""
        import pygame
        from core import constants
        rate = constants.FRAME_RATE
        series = [[] for _ in range(16)]
        for action, seconds in shows:
            game.scene.choose(game.scene.actions.index(action))
            self.env.press(game, "A")
            for _ in range(int(seconds * rate)):
                self.env.frames(game, 1)
                small = pygame.transform.smoothscale(self.rg.render_surface, (4, 4))
                for y in range(4):
                    for x in range(4):
                        series[y * 4 + x].append(luminance(small.get_at((x, y))))
        return max(worst_second(changes(s), rate) for s in series)

    def test_flash_safety(self):
        self.party(KUN, DIGIMON, KUN2)
        self.assertLessEqual(self.worst_flash(self.care("bath"), (("bath", 7.6), ("pet", 3.6))), MOST)

    @unittest.skipUnless(has("TAMA"), "modules/ is gitignored")
    def test_flash_safety_of_a_scolding(self):
        self.party(CHI, CHI2)
        self.assertLessEqual(self.worst_flash(self.care("scold"), (("scold", 3.6),)), MOST)


if __name__ == "__main__":
    unittest.main()
