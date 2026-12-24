"""Finds and downloads updates of the game from Omninet.

The check runs once a day in the background (``start_daily``, from the boot)
or when the player asks (Settings > Updates). On a desktop build, the Pi and
Batocera the changed files are downloaded into ``update/staged/`` and
core/update_apply.py installs them at the next start. Android gets the notice
and a link: an app is updated by installing its new APK over it.

The game says which version and build it is (utils.game_version's headers) and
Omninet answers with the update for it, or with none. What it answers is
trusted as the server is, over https; the sha256 of the file list and of every
file catch a damaged download. Only a build with release_manifest.json updates
itself; a checkout never does. Guide: utilities/claude/docs/updates.md.
"""
import datetime
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import threading
import time
import uuid

from core import runtime_globals, update_apply
from core.version import VERSION
from utils import game_version

MODES = ("auto", "ask", "off")
MODE_LABELS = {"auto": "Automatic", "ask": "Ask", "off": "Off"}
API = "/api/v1/updates"

#: Seconds (to connect, for an answer): the check never makes anyone wait.
CHECK_TIMEOUT, DOWNLOAD_TIMEOUT = (5, 10), (10, 45)
#: The largest manifest or file list read into memory.
MAX_JSON = 8 << 20
CHUNK = 128 << 10
#: Rest between chunks: the game keeps its frame rate on a Pi Zero 2W.
CHUNK_REST = 0.004
#: Room left free on the disk beyond what the update needs.
SPARE_BYTES = 50 << 20

GREEN, YELLOW = (120, 255, 120), (255, 255, 0)

_lock = threading.RLock()
_worker = None

#: What Settings > Updates shows. status: idle, checking, current, available,
#: manual (install it by hand), downloading, ready, error.
state = {"status": "idle", "text": "", "progress": 0}
_offer = None                 # the update on offer, as Omninet describes it
_settings = {}                # updater.json by path: Settings asks every frame
_build = {}                   # release_manifest.json by folder: long, and fixed while the game runs


class UpdateProblem(Exception):
    """Its text is for the player: the description bar holds 37 letters."""


def _log(text):
    runtime_globals.game_console.log(f"[Update] {text}")


def _slide(text, color):
    try:
        runtime_globals.game_message.add_slide(text, color)
    except Exception:
        pass


def _set(status, text="", progress=0):
    with _lock:
        state.update(status=status, text=text, progress=progress)


# ------------------------------------------------------------ this device

def _settings_path():
    from core.game_globals import _get_base_save_dir
    return os.path.join(_get_base_save_dir(), "updater.json")


def settings():
    """The device's update settings: kept beside the saves, not in one (each
    save has settings of its own, a device has one game)."""
    path = _settings_path()
    if path in _settings:
        return dict(_settings[path])
    data = update_apply.read_json(path) or {}
    if data.get("mode") not in MODES:
        data["mode"] = "ask"
    if not isinstance(data.get("skip"), list):
        data["skip"] = []
    _settings[path] = data
    return dict(data)


def _save(**changes):
    with _lock:
        data = settings()
        data.update(changes)
        if not data.get("install_id"):
            data["install_id"] = uuid.uuid4().hex
        _settings[_settings_path()] = dict(data)
        try:
            update_apply.write_json(_settings_path(), data)
        except OSError as exc:
            _log(f"settings not saved: {exc!r}")
        return data


def cycle_mode(step):
    # Android installs nothing by itself: told, or not
    modes = MODES[1:] if runtime_globals.IS_ANDROID else MODES
    mode = settings()["mode"]
    at = modes.index(mode) if mode in modes else 0
    _save(mode=modes[(at + step) % len(modes)])


def installed():
    """The build's release_manifest.json, or None in a checkout."""
    if runtime_globals.IS_ANDROID:
        return None
    folder = os.getcwd()
    if folder not in _build:
        data = update_apply.read_json(update_apply.MANIFEST)
        _build[folder] = data if (data and data.get("platform") and data.get("version")
                                  and isinstance(data.get("files"), dict)) else None
    return _build[folder]


def platform():
    if runtime_globals.IS_ANDROID:
        return "android"
    build = installed()
    return str(build["platform"]) if build else ""


def supported():
    """Whether this copy of the game gets updates at all."""
    return bool(platform())


def order(version):
    """Versions in the order they were made: "1.1.0 Beta 2" is before "1.1.0
    Beta 10", which is before "1.1.0". None when it cannot be read."""
    numbers = game_version.parse(version)
    if numbers is None:
        return None
    words = re.findall(r"[0-9]+|[a-z]+", " ".join(str(version).split()[1:]).lower())
    return numbers, not words, [(1, int(w), "") if w.isdigit() else (0, 0, w) for w in words]


# -------------------------------------------------------------- the check

def _base_url():
    from services.omninet_service import OmninetService
    return OmninetService()._get_base_url()


def _session():
    from services.omninet_service import _http_session
    return _http_session()


def _get(session, path, limit=MAX_JSON):
    with session.get(_base_url() + API + path, timeout=CHECK_TIMEOUT, stream=True) as answer:
        if answer.status_code != 200:
            raise UpdateProblem("No answer from Omninet, try later")
        body = b""
        for chunk in answer.iter_content(CHUNK):
            body += chunk
            if len(body) > limit:
                raise UpdateProblem("The update's data cannot be read")
        return body


def _ask_omninet(session):
    """The update for this version and build, or None. The session's headers
    say which they are."""
    try:
        manifest = json.loads(_get(session, "/check"))["update"]
    except (ValueError, KeyError, TypeError):
        raise UpdateProblem("The update's data cannot be read") from None
    if manifest is None:
        return None
    if (not isinstance(manifest, dict) or manifest.get("platform") != platform()
            or order(manifest.get("version")) is None):
        raise UpdateProblem("The update's data cannot be read")
    return manifest


def _in_rollout(manifest, asked):
    """An update reaches a share of the devices first; 0 stops it for all.
    A player who asks does not wait for their turn."""
    share = manifest.get("rollout", 100)
    if asked:
        return share > 0
    seed = _save()["install_id"] + manifest["version"]
    return int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16) % 100 < share


def _by_hand(manifest):
    """Why this copy cannot install *manifest* itself, or ""."""
    if platform() == "android":
        return "Get It, then install"
    oldest = order(manifest.get("min_from") or "0")
    if oldest is None or order(VERSION) < oldest:
        return "Install it by hand"
    if not getattr(sys, "frozen", False) and not hasattr(sys.modules.get("__main__"), "__compiled__"):
        needs = manifest.get("requires") or {}
        import pygame
        for name, have in (("python", ".".join(map(str, sys.version_info[:3]))), ("pygame", pygame.version.ver)):
            if needs.get(name) and not game_version.satisfies(needs[name], have):
                return f"It needs {name} {needs[name]}"
        for name in needs.get("imports", ()):
            if importlib.util.find_spec(name) is None:
                return f"It needs {name}"
    if not os.access(".", os.W_OK):
        return "Folder is read-only"
    return ""


def _check(asked):
    global _offer
    _set("checking", "Asking Omninet...")
    manifest = _ask_omninet(_session())
    _save(last_check=datetime.date.today().isoformat())
    version = manifest and manifest["version"]
    if (not manifest or order(version) <= order(VERSION) or not _in_rollout(manifest, asked)
            or (version in settings()["skip"] and not asked)):
        _offer = None
        _set("current", "This is the newest version")
        return None
    _offer = manifest
    waiting = update_apply.read_json(update_apply.work("ready.json"))
    if waiting and waiting.get("to") == version:
        _set("ready", f"{version} installs at the next start")
        return manifest
    reason = _by_hand(manifest)
    if reason:
        _set("manual", f"{version} is out. {reason}")
    else:
        _set("available", f"{version} is out")
    return manifest


# ----------------------------------------------------------- the download

def _file_list(session, manifest):
    body = _get(session, f"/files/{manifest['version'].replace(' ', '-').lower()}/{platform()}.json")
    if hashlib.sha256(body).hexdigest() != manifest.get("files_sha256"):
        raise UpdateProblem("The update's file list is damaged")
    data = json.loads(body)
    if data.get("version") != manifest["version"] or data.get("platform") != platform():
        raise UpdateProblem("The update's data cannot be read")
    for path, (size, sha) in data["files"].items():
        update_apply.safe_path(path)
        if not isinstance(size, int) or size < 0 or not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise UpdateProblem("The update's data cannot be read")
    return body, data["files"]


def difference(old, new):
    """({path: [size, sha256]} to fetch, [paths to delete]) from the build
    installed to the new one. A file the player lost is fetched too; one the
    game changed since (a sprite sheet from the daily sync) stays unless the
    release itself changes it."""
    fetch = {path: entry for path, entry in new.items()
             if path not in old or old[path][1] != entry[1] or not os.path.isfile(path)}
    return fetch, [path for path in old if path not in new]


def _staged_ok(path, entry):
    target = update_apply.staged(path)
    return (os.path.isfile(target) and os.path.getsize(target) == entry[0]
            and update_apply.file_sha256(target) == entry[1])


def _fetch_file(session, sha, size, target, progress):
    """One file, written beside its place and checked before it is moved in."""
    os.makedirs(os.path.dirname(target), exist_ok=True)
    part = target + ".part"
    digest, got = hashlib.sha256(), 0
    with session.get(f"{_base_url()}{API}/blobs/{sha}", timeout=DOWNLOAD_TIMEOUT, stream=True) as answer:
        if answer.status_code != 200:
            raise UpdateProblem("The download stopped, try again")
        with open(part, "wb") as f:
            for chunk in answer.iter_content(CHUNK):
                got += len(chunk)
                if got > size:
                    break
                digest.update(chunk)
                f.write(chunk)
                progress(len(chunk))
                time.sleep(CHUNK_REST)
            f.flush()
            os.fsync(f.fileno())
    if got != size or digest.hexdigest() != sha:
        os.remove(part)
        raise UpdateProblem("The download is damaged, try again")
    os.replace(part, target)


def _download(manifest):
    session, version, build = _session(), manifest["version"], installed()
    _set("downloading", f"Downloading {version}")
    raw_list, files = _file_list(session, manifest)
    fetch, delete = difference(build["files"], files)
    folder = update_apply.work("staged")
    marker = update_apply.work("staging.json")
    if (update_apply.read_json(marker) or {}).get("version") != version:
        shutil.rmtree(folder, ignore_errors=True)       # another version's leftovers
        update_apply.write_json(marker, {"version": version})
    # what an interrupted download already brought stays
    todo = {path: entry for path, entry in fetch.items() if not _staged_ok(path, entry)}
    total = sum(entry[0] for entry in todo.values())
    # the replaced files stay on the disk too (update_apply's rollback)
    need = 2 * total + SPARE_BYTES
    free = shutil.disk_usage(".").free
    if free < need:
        raise UpdateProblem(f"Free {(need - free) // (1 << 20) + 1} MB for the update")
    done = [0]

    def progress(count):
        done[0] += count
        percent = done[0] * 100 // max(1, total)
        if percent != state["progress"]:
            _set("downloading", f"Downloading {version}", min(percent, 100))

    have = {}
    for path, (size, sha) in todo.items():
        target = update_apply.staged(path)
        if sha in have:                                 # one picture at two paths
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(have[sha], target)
            progress(size)
        else:
            _fetch_file(session, sha, size, target, progress)
            have[sha] = target
    # the new build's own manifest, installed last
    with open(update_apply.staged(update_apply.MANIFEST), "wb") as f:
        f.write(raw_list)
        f.flush()
        os.fsync(f.fileno())
    fetch[update_apply.MANIFEST] = [len(raw_list), hashlib.sha256(raw_list).hexdigest()]
    update_apply.write_json(update_apply.work("ready.json"), {
        "from": build["version"], "to": version, "files": fetch, "delete": delete})
    _log(f"{version} ready: {len(fetch)} files, {total} bytes, {len(delete)} to delete")
    _set("ready", f"{version} installs at the next start")


# ------------------------------------------------------------ the workers

def busy():
    return _worker is not None and _worker.is_alive()


def _start(work):
    """Run *work* in the background, one thing at a time."""
    global _worker

    def run():
        try:
            work()
        except UpdateProblem as exc:
            _log(str(exc))
            _set("error", str(exc))
        except Exception as exc:              # offline, a full disk: never the game's problem
            _log(f"failed: {exc!r}")
            _set("error", "No answer from Omninet")

    with _lock:
        if busy():
            return False
        _worker = threading.Thread(target=run, name="update", daemon=True)
        _worker.start()
        return True


def check(asked=True):
    """Look for an update now."""
    return _start(lambda: _check(asked))


def download():
    """Bring the update on offer."""
    offer = _offer
    return bool(offer) and state["status"] in ("available", "error") and _start(lambda: _download(offer))


def _daily():
    manifest = _check(False)
    if not manifest:
        return
    version = manifest["version"]
    if state["status"] == "available" and settings()["mode"] == "auto":
        _download(manifest)
    if state["status"] == "ready":
        _slide(f"Omnipet {version} is ready: it installs at the next start", GREEN)
    elif state["status"] in ("available", "manual"):
        _slide(f"Omnipet {version} is out: see Settings > Updates", YELLOW)


def tell_failure():
    """An update that was taken back: say so once, and leave it alone."""
    failed = update_apply.read_json(update_apply.work("failed.json"))
    if not failed:
        return
    try:
        os.remove(update_apply.work("failed.json"))
    except OSError:
        return
    version = str(failed.get("version"))
    if failed.get("skip"):
        _save(skip=[v for v in settings()["skip"] if v != version] + [version])
        _slide(f"Update {version} {failed.get('reason') or 'failed'}: back on {failed.get('back')}", YELLOW)


def start_daily():
    """From the boot: once a day, in the background; never waits, never raises."""
    try:
        if not supported():
            return
        if not runtime_globals.IS_ANDROID:
            tell_failure()
        data = settings()
        if data["mode"] != "off" and data.get("last_check") != datetime.date.today().isoformat():
            _start(_daily)
    except Exception as exc:
        _log(f"daily check: {exc!r}")


# ------------------------------------------------------ for the settings

def action():
    """(label, what it does) of the button Settings > Updates shows now."""
    status = state["status"]
    if busy():
        return ("Working", None)
    if status == "ready":
        return "Restart Now", restart_game
    if status == "available":
        return "Download", download
    if status == "manual" and link():
        return "Get It", open_link
    return "Check Now", check


def status_text():
    """One line on where things stand."""
    if state["status"] == "downloading":
        return f"{state['text']}: {state['progress']}%"
    return state["text"] or f"This is Omnipet {VERSION}"


def restart_game():
    """Save, close and start again: the update installs on the way."""
    import pygame
    update_apply.request_restart()
    pygame.event.post(pygame.event.Event(pygame.QUIT))
    return True


def previous_version():
    """The version ``restore_previous`` goes back to, or ""."""
    build = installed()
    return update_apply.previous_version(build["version"]) if build else ""


def restore_previous():
    """Back to the version before; the one left is not offered again."""
    if not previous_version() or busy():
        return False
    _save(skip=[v for v in settings()["skip"] if v != VERSION] + [VERSION])
    update_apply.ask_restore()
    return restart_game()


def link():
    """Where to get the build by hand (https only), or ""."""
    manifest = _offer or {}
    url = (manifest.get("apk") or {}).get("url") if platform() == "android" else manifest.get("manual_url")
    return url if isinstance(url, str) and url.startswith("https://") else ""


def open_link():
    url = link()
    if not url:
        return False
    try:
        if runtime_globals.IS_ANDROID:
            from jnius import autoclass, cast
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            intent = autoclass("android.content.Intent")
            view = intent(intent.ACTION_VIEW, autoclass("android.net.Uri").parse(url))
            cast("android.app.Activity", activity).startActivity(view)
            return True
        import webbrowser
        return webbrowser.open(url)
    except Exception as exc:
        _log(f"link not opened: {exc!r}")
        return False
