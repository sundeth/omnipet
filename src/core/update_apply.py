"""Installs a downloaded game update at the start, and takes it back.

main.py, main_nuitka.py and omnipet.pygame call ``at_start()`` once the game's
own folder is the working folder and before anything else of src/ is imported:
no code is replaced while it runs. services/update_service.py checks for,
downloads and stages an update; this file only moves files. Standard library
only, and small on purpose: a bug here is one an update cannot repair.
Guide: utilities/claude/docs/updates.md.

Everything lives in ``update/`` inside the game folder (one file system, so a
move is a rename):

    ready.json       a complete, checked update waits in staged/
    staged/<path>    its new files, at their own paths
    journal.json     an install or an undo is under way: finish it first
    pending.json     installed, not yet seen running: the starts since
    rollback/        info.json (what was done), files/ (what was replaced),
                     save/ (the saves before it)
    restore.json     the player asked for the previous version
    failed.json      an update that was taken back, for the game to tell
    trash/           files Windows would not delete while they ran

Every step can be repeated: a power cut at any point is finished at the next
start. save/, modules/, update/ and logs/ are never written by an update.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

MANIFEST = "release_manifest.json"
WORK = "update"
#: Top folders that are the player's: no update names a path in them.
PROTECTED = ("save", "modules", WORK, "logs")
#: Starts an update has to show it runs (frame_ok) before it is taken back.
MAX_STARTS = 2
#: Seconds and frames of the game's loop that count as running.
GOOD_SECONDS, GOOD_FRAMES = 20.0, 60
#: Windows lets these be renamed, not replaced, while they run.
IN_USE = (".exe", ".dll", ".pyd")


class UpdateError(Exception):
    pass


def log(text):
    line = "[Update] " + text
    try:
        print(line)
    except Exception:
        pass
    try:
        os.makedirs(WORK, exist_ok=True)
        with open(work("update.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")
    except OSError:
        pass


# ----------------------------------------------------------------- files

def work(*parts):
    return os.path.join(WORK, *parts)


def staged(path):
    return work("staged", *path.split("/"))


def _kept(path):
    return work("rollback", "files", *path.split("/"))


def _target(path):
    return os.path.join(*path.split("/"))


def safe_path(path):
    """*path* when an update may write it, else UpdateError: relative, with
    forward slashes, inside the game folder and outside the player's folders."""
    parts = path.split("/") if isinstance(path, str) else [""]
    bad = any(not p or p in (".", "..") or p != p.rstrip(". ") or any(c in '\\:*?"<>|' or ord(c) < 32 for c in p)
              for p in parts)
    if bad or parts[0].casefold() in PROTECTED:
        raise UpdateError(f"path not allowed in an update: {path!r}")
    return path


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def write_json(path, data):
    """Written whole or not at all."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, path)


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 17), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sync():
    if hasattr(os, "sync"):
        os.sync()


def _discard(path):
    """Out of the way at once (a rename); deleted now or at a later start."""
    if not os.path.lexists(path):
        return
    os.makedirs(work("trash"), exist_ok=True)
    away = work("trash", f"{time.time_ns()}-{os.path.basename(path)}")
    os.replace(path, away)
    _delete(away)


def _delete(path):
    try:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.remove(path)
    except OSError:
        pass                                  # still running: the next start


def _empty_trash():
    if os.path.isdir(work("trash")):
        for name in os.listdir(work("trash")):
            _delete(work("trash", name))


def _prune(path):
    """Remove the folders a deleted file leaves empty."""
    folder = os.path.dirname(path)
    while folder:
        try:
            os.rmdir(folder)
        except OSError:
            return
        folder = os.path.dirname(folder)


def _keep(target, kept):
    """Keep the file about to be replaced. Where the system allows it the
    file also stays in its place, so main.py is never missing, whenever the
    power goes; a running Windows program can only be moved."""
    os.makedirs(os.path.dirname(kept), exist_ok=True)
    if os.name != "nt" or not target.lower().endswith(IN_USE):
        try:
            os.link(target, kept)
        except OSError:                       # exFAT has no links
            shutil.copy2(target, kept + ".tmp")
            os.replace(kept + ".tmp", kept)
        return
    os.replace(target, kept)


def _put_back(kept, target):
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    try:
        os.replace(kept, target)
    except PermissionError:                   # it is running: move it aside
        _discard(target)
        os.replace(kept, target)


# --------------------------------------------------------------- install

def _plan(ready):
    """The steps, deletions first: on Windows a name that only changes case
    is a deletion and a new file at one place."""
    deletes = [safe_path(p) for p in ready.get("delete", ()) if os.path.lexists(_target(p))]
    alias = {p.casefold(): p for p in deletes}
    steps = [{"path": p, "do": "delete"} for p in deletes]
    # the manifest last: the version changes once the files have
    for path in sorted(ready["files"], key=lambda p: (p == MANIFEST, p)):
        target = _target(safe_path(path))
        step = {"path": path, "do": "put", "had": os.path.lexists(target)}
        other = alias.get(path.casefold())
        if step["had"] and other and other != path and os.path.samefile(_target(other), target):
            step.update(had=False, was=other)
        steps.append(step)
    return steps


def _install_step(step):
    target, kept = _target(step["path"]), _kept(step["path"])
    if step["do"] == "delete":
        if os.path.lexists(target) and not os.path.lexists(kept):
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            os.replace(target, kept)
            _prune(target)
        return
    new = staged(step["path"])
    if not os.path.lexists(new):
        if os.path.lexists(target):
            return                            # done before the power went
        raise UpdateError(f"missing: {step['path']}")
    if step["had"] and os.path.lexists(target) and not os.path.lexists(kept):
        _keep(target, kept)
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    if os.name != "nt":
        with open(new, "rb") as f:
            script = f.read(2) == b"#!" or new.endswith(".sh")
        os.chmod(new, 0o755 if script else 0o644)
    os.replace(new, target)


def _install(journal):
    for step in journal["steps"]:
        _install_step(step)
    write_json(work("pending.json"), {"from": journal["from"], "to": journal["to"], "starts": 0})
    _discard(work("ready.json"))
    _discard(work("staged"))
    _sync()
    os.remove(work("journal.json"))
    log(f"installed {journal['to']} over {journal['from']}")


def _begin_install(ready):
    for path, (_size, sha) in ready["files"].items():
        safe_path(path)
        if not os.path.isfile(staged(path)) or file_sha256(staged(path)) != sha:
            raise UpdateError(f"damaged download: {path}")
    installed = read_json(MANIFEST) or {}
    if installed.get("version") != ready["from"]:
        raise UpdateError(f"made for {ready['from']}, this is {installed.get('version')}")
    _discard(work("rollback"))
    steps = _plan(ready)
    if os.path.isdir("save"):
        shutil.copytree("save", work("rollback", "save"))
    journal = {"phase": "install", "from": ready["from"], "to": ready["to"], "steps": steps}
    write_json(work("rollback", "info.json"), journal)
    _sync()
    write_json(work("journal.json"), journal)
    return journal


# ------------------------------------------------------------------ undo

def _undo_step(step):
    target, kept = _target(step["path"]), _kept(step["path"])
    if step["do"] == "delete" or step["had"]:
        if os.path.lexists(kept):
            _put_back(kept, target)
    elif step.get("was") and not os.path.lexists(_kept(step["was"])):
        return                                # the file there is the old one, already back
    elif os.path.lexists(target) and not os.path.lexists(staged(step["path"])):
        _discard(target)                      # new with the update
        _prune(target)


def _undo(journal):
    for step in reversed(journal["steps"]):
        _undo_step(step)
    if journal.get("saves") and os.path.isdir(work("rollback", "save")):
        if os.path.isdir("save"):             # what the failed version wrote: kept
            aside, n = work(journal["saves"]), 1
            while os.path.lexists(aside):
                n += 1
                aside = work(f"{journal['saves']}-{n}")
            os.replace("save", aside)
        os.replace(work("rollback", "save"), "save")
    if journal.get("reason"):
        write_json(work("failed.json"), {"version": journal["to"], "back": journal["from"],
                                         "reason": journal["reason"], "skip": True})
    for name in ("ready.json", "staged", "pending.json", "restore.json", "rollback"):
        _discard(work(name))
    _sync()
    os.remove(work("journal.json"))
    log(f"back on {journal['from']} from {journal['to']}: {journal.get('reason') or 'asked by the player'}")


def _begin_undo(reason="", saves=False):
    """The journal that takes the installed update back, or None without one."""
    info = read_json(work("rollback", "info.json"))
    if not info or (read_json(MANIFEST) or {}).get("version") != info["to"]:
        return None
    # an update waiting for the version being left goes with it
    _discard(work("ready.json"))
    _discard(work("staged"))
    journal = dict(info, phase="undo", reason=reason,
                   saves=f"save_from_{time.strftime('%Y%m%d-%H%M%S')}" if saves else "")
    write_json(work("journal.json"), journal)
    return journal


# -------------------------------------------------------------- the start

def _run(journal):
    """Finish *journal*; True when the files changed under this start."""
    if journal["phase"] == "undo":
        _undo(journal)
        return True
    try:
        _install(journal)
        return True
    except (OSError, UpdateError) as exc:
        log(f"install of {journal['to']} failed: {exc!r}")
        journal = dict(journal, phase="undo", reason=f"could not be installed ({exc})", saves="")
        write_json(work("journal.json"), journal)
        _undo(journal)
        return True


def _at_start():
    if not os.path.isdir(WORK):
        return False
    _empty_trash()
    journal = read_json(work("journal.json"))
    if journal:
        return _run(journal)
    if os.path.exists(work("restore.json")):
        journal = _begin_undo()
        if journal:
            return _run(journal)
        _discard(work("restore.json"))
    pending = read_json(work("pending.json"))
    if pending:
        if pending["starts"] >= MAX_STARTS:
            journal = _begin_undo("did not start", saves=True)
            if journal:
                return _run(journal)
            _discard(work("pending.json"))
        else:
            write_json(work("pending.json"), dict(pending, starts=pending["starts"] + 1))
        return False
    ready = read_json(work("ready.json"))
    if ready:
        try:
            journal = _begin_install(ready)
        except (OSError, UpdateError, KeyError, TypeError, ValueError) as exc:
            # nothing was touched yet: drop it, the game downloads it again
            log(f"update not installed: {exc!r}")
            write_json(work("failed.json"), {"version": str(ready.get("to")), "back": "",
                                             "reason": str(exc), "skip": False})
            _discard(work("ready.json"))
            _discard(work("staged"))
            return False
        return _run(journal)
    return False


def at_start():
    """Install or take back what waits, then start the game again on the new
    files. Returns when there is nothing to do; never raises."""
    if not os.path.isfile(MANIFEST):
        return                                # a checkout, not a release build
    try:
        changed = _at_start()
    except Exception as exc:
        log(f"start failed: {exc!r}")
        return
    if changed:
        restart()


# ------------------------------------------------------------ the restart

_restart_wanted = False


def request_restart():
    """The game restarts once its loop has ended (``restart_if_wanted``)."""
    global _restart_wanted
    _restart_wanted = True


def restart_if_wanted():
    if _restart_wanted:
        restart()


def _program():
    """(the command that starts this game, whether it is a compiled build)."""
    main = sys.modules.get("__main__")
    if hasattr(main, "__compiled__"):         # Nuitka: sys.executable is not the game
        first = os.path.abspath(sys.argv[0])
        return [first if os.path.isfile(first) else os.path.abspath(os.path.basename(first))], True
    if getattr(sys, "frozen", False):         # PyInstaller
        return [os.path.abspath(sys.executable)], True
    return [sys.executable, os.path.abspath(getattr(main, "__file__", None) or "main.py")], False


def restart():
    command, compiled = _program()
    command += sys.argv[1:]
    log("restarting")
    try:
        if os.name != "nt":
            os.execv(command[0], command)     # the same process: omnimon.service sees no exit
        env = dict(os.environ)
        if compiled:
            # a one-file exe must unpack itself anew, not reuse this one's folder
            for name in [n for n in env if n.startswith(("_PYI_", "_MEIPASS"))]:
                del env[name]
            env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
            subprocess.Popen(command, env=env, close_fds=True)
            code = 0
        else:
            # launch.bat's window waits for this process: so does this one
            code = subprocess.call(command, env=env)
    except OSError as exc:
        log(f"could not restart ({exc}): close and start Omnipet again")
        return
    sys.exit(code)


# ---------------------------------------------------- does the update run?

_first_ok = None
_frames_ok = 0
_settled = False


def frame_ok():
    """The game's loop finished a frame without an error. Enough of them and
    the update stays; called every frame, so it costs nothing after that."""
    global _first_ok, _frames_ok
    if _settled:
        return
    now = time.monotonic()
    if _first_ok is None:
        _first_ok = now
    _frames_ok += 1
    if _frames_ok >= GOOD_FRAMES and now - _first_ok >= GOOD_SECONDS:
        settle()


def closed():
    """The player closed the game: one that drew its frames runs."""
    if _frames_ok >= GOOD_FRAMES:
        settle()


def settle():
    global _settled
    _settled = True
    try:
        if os.path.exists(work("pending.json")):
            os.remove(work("pending.json"))
            log("the update runs")
    except OSError as exc:
        log(f"could not settle the update: {exc!r}")


def previous_version(installed):
    """The version ``ask_restore`` goes back to from *installed*, or ""."""
    info = read_json(work("rollback", "info.json"))
    if not info or info.get("to") != installed:
        return ""
    return str(info.get("from") or "")


def ask_restore():
    """Go back to the previous version at the next start (saves stay)."""
    write_json(work("restore.json"), {"asked": time.strftime("%Y-%m-%d %H:%M:%S")})
