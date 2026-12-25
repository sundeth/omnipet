#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Read-only probe of the production Omninet (checklist ARN-09, MOD-17).

Only public GET requests; nothing is written to the server.

    ARN-09  a season is active and runs on an arena runtime (`/seasons/current`
            carries `runtime_version`); `/arena/modules` serves that runtime and
            fields every published release module at its published version;
            the dev tools answer 404 (`/dev/arena/status`, ENVIRONMENT=prd).
    MOD-17  every release module is published at the checkout's version, and no
            file of the checkout changed after the published upload under that
            same version (the server would refuse such pets: arena.md, VBE).
            Asked as the checkout's game (X-Omnipet-Version), so a server that
            serves each game its own versions answers with this release's.
            The 1.0 view (no version sent, what 1.0 games get) still lists the
            1.0 launch modules at their launch versions, or later versions
            that need no newer game, and nothing a 1.0 game cannot run
            (plan-module-min-version.md); --deep also compares its downloads
            with the release folder's modules\1.0 copies byte for byte.

The change check compares the module's folder, file by file, with the zip that
was published: the release folder's copy, modules/<release>/<NAME>_<version>.zip
(checklist LCH-04; read only), which must be as many bytes as the server says
its own is. JSON is compared as data and a sprite set by its frames, so a file
only written again is not reported; the generated documentation/ alone is a
warning. (File times against `updated_at` say nothing: the server touches it
on every download.) --deep downloads each published zip instead (about 1.3 GB
in all). A version with no copy there, and no --deep, is a warning: not
compared.

    python -B tests/release/production_probe.py [--url URL] [--deep] [--json PATH]
"""
import argparse
import io
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "support"))
from paths import ROOT, MODULES  # noqa: E402
sys.path.insert(0, HERE)
from module_audit import RELEASE_MODULES  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
#: the server's proxy refuses urllib's default agent (403)
HEADERS = {"User-Agent": "Omnipet-release-probe/1.0", "Accept": "application/json"}

#: What 1.0 games were given at launch, under the names 1.0 published them
#: (archive/launch-1.0.md, step 5; the release folder's modules\1.0).
LAUNCH_1_0 = {"D-3": "1.0.4", "DM20": "1.0.7", "DMC": "1.0.4", "DMGZ": "1.0.5", "DMH": "1.0.4",
              "DMM": "1.0.0", "DMOG": "1.0.4", "DMRV": "1.0.7", "DMX": "1.0.7", "DMXW": "1.0.1",
              "DW1": "1.0.0", "IC": "1.0.0", "PEN20": "1.0.2", "PENC": "1.0.4", "PENGZ": "1.0.0",
              "PENOG": "1.0.3", "PENZ": "1.0.3", "VB": "1.0.2", "VBE": "1.0.2", "VH": "1.0.2"}
RELEASE_FOLDER_1_0 = r"D:\Mega\Omnimon\modules\1.0"
#: Its folders named as a release (1.0, 1.1; not "1.0 Beta 3") hold the zips
#: that release published.
RELEASE_FOLDER = os.path.dirname(RELEASE_FOLDER_1_0)
#: The newest game a 1.0 view may serve to (Omninet's LEGACY_CLIENT_VERSION).
LEGACY_CLIENT_VERSION = (1, 0, 1)


def game_version():
    """The checkout's game version (src/core/version.py), as sent to Omninet."""
    text = open(os.path.join(ROOT, "src", "core", "version.py"), encoding="utf-8").read()
    m = re.search(r'^VERSION\s*=\s*"([^"]+)"', text, re.M)
    return m.group(1) if m else ""


def version_tuple(text):
    m = re.fullmatch(r"([0-9]+)(?:\.([0-9]+))?(?:\.([0-9]+))?", (str(text or "").split() or [""])[0])
    return tuple(int(g or 0) for g in m.groups()) if m else None


def production_url():
    text = open(os.path.join(ROOT, "src", "core", "constants.py"), encoding="utf-8").read()
    m = re.search(r'^OMNINET_MAIN_URL\s*=\s*"([^"]+)"', text, re.M)
    return m.group(1).rstrip("/") if m else "https://omnipet.app.br"


def get(url, timeout=30, version=None):
    """(status, parsed JSON or None); status 0 when the server cannot be reached.
    *version*: asked as that game (X-Omnipet-Version); None asks as a 1.0 game."""
    headers = dict(HEADERS, **({"X-Omnipet-Version": version} if version else {}))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return 0, str(exc)


def local_version(name):
    try:
        with open(os.path.join(MODULES, name, "module.json"), encoding="utf-8-sig") as fh:
            return json.load(fh).get("version")
    except (OSError, ValueError):
        return None


def release_copy(name, version, folder=None):
    """The release folder's zip of *name* at *version*, the newest release's
    first; None when no release published it."""
    folder = folder or RELEASE_FOLDER
    try:
        releases = [d for d in os.listdir(folder) if re.fullmatch(r"[0-9]+(\.[0-9]+)*", d)]
    except OSError:
        return None
    for release in sorted(releases, key=version_tuple, reverse=True):
        path = os.path.join(folder, release, f"{name}_{version}.zip")
        if os.path.isfile(path):
            return path
    return None


def crc_of(path):
    crc = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            crc = zlib.crc32(chunk, crc)
    return crc


def same_file(path, zf, info):
    """Whether the file at *path* says what *info*, a member of the zip *zf*,
    does: a JSON file the same data, a sprite set the same frames, any other
    the same bytes."""
    if os.path.getsize(path) == info.file_size and crc_of(path) == info.CRC:
        return True
    low = path.lower()
    try:
        if low.endswith(".json"):
            with open(path, encoding="utf-8-sig") as fh:
                return json.load(fh) == json.loads(zf.read(info).decode("utf-8-sig"))
        if low.endswith(".zip"):
            def frames(source):
                with zipfile.ZipFile(source) as z:
                    return {i.filename: (i.file_size, i.CRC) for i in z.infolist() if not i.is_dir()}
            return frames(path) == frames(io.BytesIO(zf.read(info)))
    except (ValueError, OSError, zipfile.BadZipFile):
        pass
    return False


def module_differences(root, zip_path):
    """[path] of the files that differ between the module folder *root* and
    the module zip at *zip_path*, one only in either among them;
    the data files first."""
    name = os.path.basename(os.path.normpath(root))
    with zipfile.ZipFile(zip_path) as zf:
        members = {i.filename.replace("\\", "/"): i for i in zf.infolist() if not i.is_dir()}
        members = {n: i for n, i in members.items() if not n.endswith("/")}
        if members and all(n.startswith(name + "/") for n in members):
            members = {n[len(name) + 1:]: i for n, i in members.items()}
        out = []
        for folder, _, files in os.walk(root):
            for f in files:
                path = os.path.join(folder, f)
                rel = os.path.relpath(path, root).replace(os.sep, "/")
                info = members.pop(rel, None)
                if info is None:
                    out.append(f"{rel} (new)")
                elif not same_file(path, zf, info):
                    out.append(rel)
        return sorted(out + [f"{rel} (removed)" for rel in members], key=lambda p: (".json" not in p, "/" in p, p))


class Probe:
    def __init__(self, base, deep):
        self.base = base
        self.deep = deep
        self.findings = []

    def add(self, check, severity, subject, detail):
        self.findings.append({"check": check, "severity": severity, "subject": subject, "detail": detail})

    def published_modules(self, version=""):
        """{name: item} from the public module list, or None when unreachable;
        asked as the checkout's game, or as a 1.0 game for *version* None."""
        version = game_version() if version == "" else version
        found, page = {}, 1
        while True:
            code, data = get(f"{self.base}/api/v1/modules?page_size=100&page={page}", version=version)
            if code != 200 or not isinstance(data, dict):
                self.add("MOD-17", "error", "/modules", f"HTTP {code}: {data if code == 0 else ''}".strip())
                return None
            for item in data.get("items", []):
                found[item["name"]] = item
            if page * 100 >= data.get("total", 0) or not data.get("items"):
                return found
            page += 1

    # ARN-09 -----------------------------------------------------------------
    def arena(self, published):
        code, season = get(f"{self.base}/api/v1/seasons/current")
        if code != 200 or not isinstance(season, dict):
            self.add("ARN-09", "error", "/seasons/current", f"HTTP {code}: no active season")
        else:
            self.add("ARN-09", "info", "/seasons/current", f"{season.get('name')} ({season.get('status')}, "
                     f"{season.get('starts_at') or season.get('start_date')} to {season.get('ends_at') or season.get('end_date')})")
            if season.get("status") != "active":
                self.add("ARN-09", "error", "/seasons/current", f"status {season.get('status')!r}")
            if "runtime_version" not in season:
                self.add("ARN-09", "error", "/seasons/current",
                         "no runtime_version: the server predates the arena seasons rework (deploy Omninet)")
            elif not season.get("runtime_version"):
                self.add("ARN-09", "error", "/seasons/current", "the season runs on no arena runtime")

        code, arena = get(f"{self.base}/api/v1/arena/modules")
        if code != 200 or not isinstance(arena, dict):
            self.add("ARN-09", "error", "/arena/modules", f"HTTP {code}: the arena runtime is not served")
        else:
            fielded = {m["name"]: m for m in arena.get("modules", [])}
            self.add("ARN-09", "info", "/arena/modules",
                     f"runtime {arena.get('runtime_version')}: {len(fielded)} modules")
            for name in RELEASE_MODULES:
                item = (published or {}).get(name)
                if not item:
                    continue                      # reported under MOD-17
                if name not in fielded:
                    self.add("ARN-09", "error", name, "published but not in the season's runtime (updates/sync-published)")
                elif fielded[name].get("version") != item.get("version"):
                    self.add("ARN-09", "error", name, f"runtime has {fielded[name].get('version')}, "
                             f"published is {item.get('version')} (updates/sync-published)")

        code, _ = get(f"{self.base}/api/v1/dev/arena/status")
        if code == 404:
            self.add("ARN-09", "info", "/dev/arena/status", "404 (dev tools off)")
        else:
            self.add("ARN-09", "error", "/dev/arena/status", f"HTTP {code}: the dev tools answer (ENVIRONMENT=dev?)")

    # MOD-17 -----------------------------------------------------------------
    def modules(self, published):
        if published is None:
            return
        for name in RELEASE_MODULES:
            mine = local_version(name)
            item = published.get(name)
            if not item:
                self.add("MOD-17", "error", name, f"not published (checkout {mine})")
                continue
            theirs = item.get("version")
            if theirs != mine:
                self.add("MOD-17", "error", name, f"published {theirs}, checkout {mine}")
                continue
            self.compare(name, item)
        extra = sorted(set(published) - set(RELEASE_MODULES))
        if extra:
            self.add("MOD-17", "warn", "/modules", "published, not in the release set: " + ", ".join(extra))

    def compare(self, name, item):
        """The module's folder against the zip published at its version."""
        version, root = item.get("version"), os.path.join(MODULES, name)
        if self.deep:
            source = "the published zip"
            tmp = tempfile.mkdtemp(prefix="omnipet_probe_")
            try:
                path = os.path.join(tmp, "module.zip")
                req = urllib.request.Request(f"{self.base}/api/v1/modules/{item['id']}/download",
                                             headers=dict(HEADERS, **{"X-Omnipet-Version": game_version()}))
                with urllib.request.urlopen(req, timeout=600) as resp, open(path, "wb") as fh:
                    shutil.copyfileobj(resp, fh)
                changed = module_differences(root, path)
            except (OSError, zipfile.BadZipFile) as exc:
                self.add("MOD-17", "error", name, f"{version}: the published zip could not be read: {exc}")
                return
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        else:
            path = release_copy(name, version)
            if path is None:
                self.add("MOD-17", "warn", name, f"{version}: no copy of the published zip under {RELEASE_FOLDER}; "
                                                 "not compared (--deep downloads it)")
                return
            source = os.path.relpath(path, RELEASE_FOLDER)
            code, data = get(f"{self.base}/api/v1/modules/{item['id']}", version=game_version())
            size = data.get("file_size") if code == 200 and isinstance(data, dict) else None
            if size is not None and size != os.path.getsize(path):
                self.add("MOD-17", "error", name, f"{version}: the published zip is {size} bytes, {source} "
                                                  f"{os.path.getsize(path)}: another upload (--deep compares it)")
                return
            changed = module_differences(root, path)
        docs = [p for p in changed if p.startswith("documentation/")]
        changed = [p for p in changed if not p.startswith("documentation/")]
        if changed:
            shown = ", ".join(changed[:5]) + (f" and {len(changed) - 5} more" if len(changed) > 5 else "")
            self.add("MOD-17", "error", name, f"{version} is published and the module changed under the same version "
                     f"(against {source}): {shown}")
        elif docs:
            self.add("MOD-17", "warn", name, f"{version}: only its documentation/ differs from {source} "
                                             f"({len(docs)} files): players keep the published pages")
        else:
            self.add("MOD-17", "info", name, f"{version}, the same as {source}")

    # MOD-17, the 1.0 view ---------------------------------------------------
    def minimum_of(self, item):
        """The min_game_version of *item*'s listed version from the public
        /versions history: "" for none, None when the server has no history."""
        code, data = get(f"{self.base}/api/v1/modules/{item['id']}/versions")
        if code != 200 or not isinstance(data, list):
            return None
        row = next((r for r in data if r.get("version") == item.get("version")), None)
        return (row or {}).get("min_game_version") or ""

    def legacy_view(self):
        legacy = self.published_modules(version=None)
        if legacy is None:
            return
        for name, version in LAUNCH_1_0.items():
            item = legacy.get(name)
            if not item:
                self.add("MOD-17", "error", f"1.0 view {name}", "a 1.0 game no longer sees it")
                continue
            if item.get("version") == version:
                self.add("MOD-17", "info", f"1.0 view {name}", f"{version}, as at launch")
                continue
            minimum = self.minimum_of(item)
            if minimum and (version_tuple(minimum) or (9,)) > LEGACY_CLIENT_VERSION:
                self.add("MOD-17", "error", f"1.0 view {name}",
                         f"offers {item.get('version')}, which needs Omnipet {minimum}: 1.0 games would download it")
            else:
                self.add("MOD-17", "warn", f"1.0 view {name}",
                         f"offers {item.get('version')} (launch {version})"
                         + ("" if minimum == "" else ": the server keeps no version history to check it"))
        for name in sorted(set(legacy) - set(LAUNCH_1_0)):
            minimum = self.minimum_of(legacy[name])
            if minimum and (version_tuple(minimum) or (9,)) > LEGACY_CLIENT_VERSION:
                self.add("MOD-17", "error", f"1.0 view {name}",
                         f"listed to 1.0 games at {legacy[name].get('version')}, which needs Omnipet {minimum}")
            else:
                self.add("MOD-17", "warn", f"1.0 view {name}", "listed to 1.0 games, not a 1.0 launch module")
        if self.deep:
            self.legacy_downloads(legacy)

    def legacy_downloads(self, legacy):
        """Each 1.0-view download, byte for byte the release folder's copy."""
        import hashlib
        if not os.path.isdir(RELEASE_FOLDER_1_0):
            self.add("MOD-17", "warn", "1.0 view", f"no {RELEASE_FOLDER_1_0} to compare the downloads with")
            return
        for name, item in sorted(legacy.items()):
            mine = os.path.join(RELEASE_FOLDER_1_0, f"{name}_{item.get('version')}.zip")
            if not os.path.isfile(mine):
                continue
            digest = hashlib.sha256()
            try:
                req = urllib.request.Request(f"{self.base}/api/v1/modules/{item['id']}/download", headers=HEADERS)
                with urllib.request.urlopen(req, timeout=600) as resp:
                    for chunk in iter(lambda: resp.read(1 << 20), b""):
                        digest.update(chunk)
            except (urllib.error.URLError, OSError) as exc:
                self.add("MOD-17", "error", f"1.0 view {name}", f"download failed: {exc}")
                continue
            with open(mine, "rb") as fh:
                same = hashlib.sha256(fh.read()).hexdigest() == digest.hexdigest()
            self.add("MOD-17", "info" if same else "error", f"1.0 view {name}",
                     "download identical to the release folder's" if same
                     else f"download differs from {os.path.basename(mine)}")

    def run(self):
        published = self.published_modules()
        self.arena(published)
        self.modules(published)
        self.legacy_view()
        return self.findings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", help="server (default: the game's OMNINET_MAIN_URL)")
    ap.add_argument("--deep", action="store_true", help="download the published zips and compare those")
    ap.add_argument("--json")
    args = ap.parse_args()
    base = (args.url or production_url()).rstrip("/")
    findings = Probe(base, args.deep).run()
    print(f"server: {base}")
    for f in findings:
        print(f"{f['severity']:5} {f['check']} {f['subject']}: {f['detail']}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"server": base, "findings": findings}, fh, indent=1)
    sys.exit(1 if any(f["severity"] == "error" for f in findings) else 0)


if __name__ == "__main__":
    main()
