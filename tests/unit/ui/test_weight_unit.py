"""The unit a module writes weight in (module.json `weight_unit`,
2026-12-18): g by default, G for the later devices' giga, kg for the
DinoKun. Status and the Library's popup write a pet's weight with it
(core.pet_stats.weight_text)."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from core import runtime_globals  # noqa: F401,E402  (first: the import order)
from core import pet_stats  # noqa: E402


class WeightUnit(unittest.TestCase):
    def test_the_units(self):
        self.assertEqual(pet_stats.weight_text(12, SimpleNamespace()), "12g")
        self.assertEqual(pet_stats.weight_text(12, SimpleNamespace(weight_unit="G")), "12G")
        self.assertEqual(pet_stats.weight_text(26, SimpleNamespace(weight_unit="kg")), "26kg")
        self.assertEqual(pet_stats.weight_text(5, None), "5g")
        self.assertEqual(pet_stats.weight_unit("grams"), "g")
        self.assertEqual(pet_stats.weight_unit(None), "g")

    def test_the_screens_write_it(self):
        for path in ("ui/status_fields.py", "ui/components/library_popups.py"):
            src = (ROOT / "src" / path).read_text(encoding="utf-8")
            self.assertIn("pet_stats.weight_text(pet.weight, module)", src, path)
            self.assertNotIn('f"{pet.weight}g"', src, path)

    def test_the_loader_reads_it(self):
        src = (ROOT / "src" / "models" / "game_module.py").read_text(encoding="utf-8")
        self.assertIn('self.weight_unit = pet_stats.weight_unit(data.get("weight_unit"))', src)


if __name__ == "__main__":
    unittest.main()
