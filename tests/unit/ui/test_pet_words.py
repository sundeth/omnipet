"""What player text calls the pets (utils.pet_formats.words; owner,
2026-12-21: `_dmc` Digimon, `_chi` Tamagotchi, `_kun` DinoKun, a mixed party
"pets").

    words      one format: its word; several: pet/pets; an empty party: Digimon
    worded     {one} and {many} filled in; text without them untouched
    scenes     the bar lines that name the party are written with {one}/{many}
"""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from core import runtime_globals  # noqa: E402,F401 (first: it and asset_utils import each other)
from utils import pet_formats  # noqa: E402

MODULES = {"DMC": SimpleNamespace(name_format="$_dmc"), "TAMA": SimpleNamespace(name_format="$_chi"),
           "DINOKUN": SimpleNamespace(name_format="$_kun")}


def pet(module):
    return SimpleNamespace(module=module, name=module.title())


class Words(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("utils.module_utils.get_module", side_effect=lambda name: MODULES.get(name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_one_format_its_word(self):
        self.assertEqual(pet_formats.words([pet("DMC"), pet("DMC")]), ("Digimon", "Digimon"))
        self.assertEqual(pet_formats.words([pet("TAMA")]), ("Tamagotchi", "Tamagotchi"))
        self.assertEqual(pet_formats.words([pet("DINOKUN"), None]), ("DinoKun", "DinoKun"))

    def test_a_mixed_party_is_pets(self):
        self.assertEqual(pet_formats.words([pet("DMC"), pet("TAMA")]), ("pet", "pets"))
        self.assertEqual(pet_formats.noun([pet("TAMA"), pet("DINOKUN")], many=False), "pet")

    def test_an_empty_party_is_digimon(self):
        self.assertEqual(pet_formats.words([None, None]), ("Digimon", "Digimon"))

    def test_a_module_by_its_format(self):
        self.assertEqual(pet_formats.module_words("TAMA"), ("Tamagotchi", "Tamagotchi"))
        self.assertEqual(pet_formats.module_words("DMC"), ("Digimon", "Digimon"))

    def test_worded(self):
        party = [pet("TAMA")]
        self.assertEqual(pet_formats.worded("ALL: every {one} takes the item", party),
                         "ALL: every Tamagotchi takes the item")
        self.assertEqual(pet_formats.worded("SEL: the {many} you chose", [pet("DMC"), pet("TAMA")]),
                         "SEL: the pets you chose")
        self.assertEqual(pet_formats.worded("Play every evolution", party), "Play every evolution")
        self.assertEqual(pet_formats.worded("", party), "")


class Scenes(unittest.TestCase):
    def test_the_party_lines_are_templates(self):
        """No bar line about the party says Digimon outright any more."""
        from scenes.scene_inventory import SceneInventory
        from scenes.scene_training import SceneTraining, CARD_TEXT
        from scenes import scene_care, scene_sleep
        for notes in (SceneInventory.MODE_NOTES, SceneTraining.MODE_NOTES, scene_care.MODE_NOTES,
                      scene_sleep.MODE_NOTES):
            for line in notes.values():
                self.assertNotIn("Digimon", line)
        for key in ("head", "count", "count_z", "rpm"):
            self.assertNotIn("Digimon", CARD_TEXT[key])
            self.assertIn("{", CARD_TEXT[key])


if __name__ == "__main__":
    unittest.main()
