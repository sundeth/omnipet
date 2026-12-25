"""Game update trees for the tests: builds with a release manifest, and the
files Omninet would serve for them (utilities/claude's publish script writes
the same tree)."""
import hashlib
import json
import os
import sys

from paths import ROOT

sys.path.insert(0, os.path.join(ROOT, "build"))
import release_manifest  # noqa: E402


def write_tree(folder, files):
    for name, data in files.items():
        path = os.path.join(folder, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)


def read_tree(folder, skip=()):
    """{path: bytes} of every file, the top folders *skip* left out."""
    out = {}
    for root, dirs, names in os.walk(folder):
        if root == folder:
            dirs[:] = [d for d in dirs if d not in skip]
        for name in names:
            path = os.path.join(root, name)
            with open(path, "rb") as f:
                out[os.path.relpath(path, folder).replace(os.sep, "/")] = f.read()
    return out


def make_build(folder, version, files, platform="python-desktop"):
    write_tree(folder, files)
    release_manifest.write(folder, platform, version)
    return folder


def publish(target, build, **changes):
    """Write *build*'s update files into *target*."""
    with open(os.path.join(build, release_manifest.NAME), "rb") as f:
        raw = f.read()
    listed = json.loads(raw)
    for name, (_size, sha) in listed["files"].items():
        with open(os.path.join(build, *name.split("/")), "rb") as f:
            write_tree(target, {f"blobs/{sha[:2]}/{sha}": f.read()})
    manifest = {"schema": 1, "platform": listed["platform"], "version": listed["version"],
                "rollout": 100, "files_sha256": hashlib.sha256(raw).hexdigest(), **changes}
    slug = listed["version"].replace(" ", "-").lower()
    write_tree(target, {f"files/{slug}/{listed['platform']}.json": raw,
                        f"stable/{listed['platform']}.json": json.dumps(manifest).encode()})
    return manifest
