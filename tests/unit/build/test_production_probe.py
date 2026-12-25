# -*- coding: utf-8 -*-
"""MOD-17 (tests/release/production_probe.py): a module's folder against the
zip its version was published as (the release folder's copy), the server
answered by a stand-in."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "release"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "support"))

import production_probe as probe  # noqa: E402


def sprite_set(**frames):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in frames.items():
            z.writestr(f"{name}.png", data)
    return out.getvalue()


class Published(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="probe_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.modules = os.path.join(self.dir, "modules")
        self.folder = os.path.join(self.dir, "release")
        files = {"module.json": b'{"version": "1.0.0", "name": "TEST"}', "logo.png": b"logo",
                 "monsters/A_dmc.zip": sprite_set(a=b"0", b=b"1"), "documentation/index.html": b"old"}
        for rel, data in files.items():
            self.write(rel, data)
        self.zip = self.publish("1.0", files)
        for target, value in (("MODULES", self.modules), ("RELEASE_FOLDER", self.folder)):
            p = patch.object(probe, target, value)
            p.start()
            self.addCleanup(p.stop)

    def write(self, rel, data):
        path = os.path.join(self.modules, "TEST", *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)

    def publish(self, release, files, prefix=""):
        path = os.path.join(self.folder, release, "TEST_1.0.0.zip")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with zipfile.ZipFile(path, "w") as z:
            for rel, data in files.items():
                z.writestr(prefix + rel, data)
        return path

    def finding(self, size=None):
        got = probe.Probe("http://nowhere", False)
        answer = {"file_size": os.path.getsize(self.zip) if size is None else size}
        with patch.object(probe, "get", lambda *a, **k: (200, answer)):
            got.compare("TEST", {"id": "1", "version": "1.0.0"})
        (only,) = got.findings
        return only["severity"], only["detail"]

    def test_the_same_content_written_again(self):
        """Newer file times, another JSON layout and a set zipped again are no change."""
        self.write("module.json", json.dumps({"name": "TEST", "version": "1.0.0"}, indent=4).encode())
        self.write("monsters/A_dmc.zip", sprite_set(b=b"1", a=b"0"))
        self.assertEqual(self.finding()[0], "info")

    def test_an_older_file_that_differs(self):
        """What `updated_at` missed: an edit before the server's last download."""
        self.write("module.json", b'{"version": "1.0.0", "name": "TEST", "x": 1}')
        os.utime(os.path.join(self.modules, "TEST", "module.json"), (1000, 1000))
        self.write("monsters/A_dmc.zip", sprite_set(a=b"0", b=b"2"))
        self.write("item.json", b"{}")
        os.remove(os.path.join(self.modules, "TEST", "logo.png"))
        self.assertEqual(probe.module_differences(os.path.join(self.modules, "TEST"), self.zip),
                         ["item.json (new)", "module.json", "logo.png (removed)", "monsters/A_dmc.zip"])
        self.assertEqual(self.finding()[0], "error")

    def test_only_the_documentation(self):
        self.write("documentation/index.html", b"new")
        severity, detail = self.finding()
        self.assertEqual(severity, "warn")
        self.assertIn("documentation/", detail)

    def test_another_upload(self):
        severity, detail = self.finding(size=1)
        self.assertEqual(severity, "error")
        self.assertIn("another upload", detail)

    def test_the_newest_release_and_no_beta(self):
        self.publish("1.0 Beta 3", {})
        self.assertEqual(probe.release_copy("TEST", "1.0.0"), self.zip)
        newer = self.publish("1.10", {}, )
        self.publish("1.9", {})
        self.assertEqual(probe.release_copy("TEST", "1.0.0"), newer)
        self.assertIsNone(probe.release_copy("TEST", "9.9.9"))

    def test_no_copy_is_said(self):
        shutil.rmtree(self.folder)
        severity, detail = self.finding(size=1)
        self.assertEqual(severity, "warn")
        self.assertIn("not compared", detail)

    def test_a_zip_with_the_modules_folder_in_it(self):
        path = self.publish("2.0", {"module.json": b'{"version": "1.0.0", "name": "TEST"}'}, prefix="TEST/")
        self.assertNotIn("module.json", probe.module_differences(os.path.join(self.modules, "TEST"), path))


if __name__ == "__main__":
    unittest.main()
