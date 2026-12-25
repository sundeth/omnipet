"""The sprite sync's `_vb` sheets (services.sprite_sync_service): a module that
draws HD also gets the Database's "vb" sheets, under their own names; a server
that does not know the format changes nothing.
"""
import hashlib
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tests", "support"))
from paths import temp_dir, use_src  # noqa: E402

use_src()
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core import runtime_globals  # noqa: E402,F401
from services import sprite_sync_service as sync  # noqa: E402

SHEETS = {"hd": b"dmc sheet", "vb": b"the card's sheet"}


class Server:
    """The Database's checksum and sheet answers for one Digimon, Agumon."""
    def __init__(self, formats):
        self.formats, self.asked = formats, []

    def get(self, url, params=None, timeout=None):
        if url.endswith("/api/sprites/checksum"):
            asked = [v for k, v in params if k == "fmt"]
            known = [f for f in asked if f in self.formats]
            return SimpleNamespace(status_code=200, json=lambda: {
                f: {"hash": hashlib.md5(f"Agumon:{len(SHEETS[f])}".encode()).hexdigest()[:8], "count": 1}
                for f in known if f in SHEETS} | {f: None for f in known if f not in SHEETS})
        self.asked.append(url.rsplit("/", 1)[-1])
        return SimpleNamespace(status_code=200, content=SHEETS[self.asked[-1]])


class Sync(unittest.TestCase):
    def run_sync(self, formats, primary="HD", secondary="Color"):
        root = temp_dir("vb_sync_")
        service = sync.SpriteSyncService()
        service._index = {"agumon": {"id": "agumon", "name_english": "Agumon"}}
        service._module_names = lambda module: ["Agumon"]
        service._cache_path = lambda: os.path.join(root, "cache.json")
        server = Server(formats)
        module = SimpleNamespace(name="VB", name_format="$_dmc", primary_sprite_format=primary,
                                 secondary_sprite_format=secondary)
        with mock.patch.object(sync, "requests", server), mock.patch("core.runtime_globals.game_console"), \
                mock.patch.object(sync, "resolve_path", side_effect=lambda p: os.path.join(root, p)):
            counts = [service.update_module(module)]
            os.remove(os.path.join(root, "cache.json"))     # look again, name by name
            counts.append(service.update_module(module))
        folder = os.path.join(root, "assets", "monsters_hidef")
        return counts, server.asked, sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def test_both_hd_sheets_once(self):
        counts, asked, files = self.run_sync({"color", "hd", "vb"})
        self.assertEqual((counts, sorted(asked), files), ([2, 0], ["hd", "vb"], ["Agumon_dmc.zip", "Agumon_vb.zip"]))

    def test_a_server_without_the_format(self):
        counts, asked, files = self.run_sync({"color", "hd"})
        self.assertEqual((counts, asked, files), ([1, 0], ["hd"], ["Agumon_dmc.zip"]))

    def test_a_module_with_its_own_card_sets(self):
        folder = temp_dir("vb_module_")
        service, module = sync.SpriteSyncService(), SimpleNamespace(
            name_format="$_dmc", primary_sprite_format="HD", secondary_sprite_format="Color", folder_path=folder)
        self.assertIn("vb", dict(service._module_formats(module)))
        os.makedirs(os.path.join(folder, "monsters_hidef"))
        open(os.path.join(folder, "monsters_hidef", "Agumon_vb.zip"), "wb").close()
        self.assertEqual(dict(service._module_formats(module)), {"hd": "monsters_hidef", "color": "monsters"})

    def test_a_module_that_draws_no_hd(self):
        self.assertEqual(self.run_sync({"color", "dot", "hd", "vb"}, "Dot", "Color"), ([0, 0], [], []))


if __name__ == "__main__":
    unittest.main()
