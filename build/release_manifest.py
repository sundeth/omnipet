#!/usr/bin/env python
"""Write release_manifest.json at the root of a build folder.

    python release_manifest.py <folder> <platform> <version>

It lists every file of the build with its size and sha256. The game reads
from it which build it is and what an update has to change
(src/services/update_service.py, src/core/update_apply.py); a copy without it,
a checkout, never updates itself. make_zip.py calls this when it is given a
platform and a version.
"""
import hashlib
import json
import os
import sys

NAME = "release_manifest.json"
PLATFORMS = ("windows", "windows-nuitka", "python-desktop", "gamepi", "gamepi-nuitka", "batocera")
#: The player's folders ship empty and are never part of an update.
PLAYER_FOLDERS = ("save", "modules", "update", "logs")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_list(folder):
    files = {}
    for root, dirs, names in os.walk(folder):
        dirs.sort()
        if root == folder:
            dirs[:] = [d for d in dirs if d.lower() not in PLAYER_FOLDERS]
        for name in sorted(names):
            path = os.path.join(root, name)
            rel = os.path.relpath(path, folder).replace(os.sep, "/")
            if rel != NAME:
                files[rel] = [os.path.getsize(path), sha256(path)]
    return files


def write(folder, platform, version):
    if platform not in PLATFORMS:
        raise SystemExit("unknown platform %r: %s" % (platform, ", ".join(PLATFORMS)))
    folder = os.path.abspath(folder)
    manifest = {"schema": 1, "version": version, "platform": platform, "files": file_list(folder)}
    with open(os.path.join(folder, NAME), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return manifest


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    manifest = write(*sys.argv[1:])
    print("release_manifest: %d files, %s %s" % (len(manifest["files"]), manifest["platform"], manifest["version"]))


if __name__ == "__main__":
    main()
