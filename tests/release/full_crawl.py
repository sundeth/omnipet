#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Every scene in every meaningful state: the before/after check of a cleanup.

Run once as a baseline, then again after each cleanup step; a regression shows
up as a difference between two reports. It also records every file under
assets/ the game really opens, for the unused-asset audit.

    python -B tests/release/full_crawl.py                     full (about 25 min)
    python -B tests/release/full_crawl.py --quick             one resolution, a few minutes
    python -B tests/release/full_crawl.py --section status --section shop
    python -B tests/release/full_crawl.py --res 240x240       only that resolution
    python -B tests/release/full_crawl.py --compare tmp/tests/full_crawl/baseline_report.json
    python -B tests/release/full_crawl.py --list              the sections

`--compare OLD` with a run prints only the failures that are new or fixed
against OLD; with `--report NEW` it compares two saved reports without running.

Each (section, resolution) is its own process, so one crash does not stop the
crawl; a process that hangs is stopped, and its finished visits are kept.

What a visit checks
    crash         an exception out of an input, update or draw
    logged        an exception or error the game caught and logged
    paint         canvas pixels nothing drew (the frame's sentinel colour)
    error_scene   the game fell into the error screen
    stuck         a scripted path did not reach the state it is there to show
    hang          a frame did not return (the watchdog stopped the process)
    asset_failed  a file under assets/ or modules/ that failed to load
    asset_case    a path spelled with another letter case than the file on disk
    write_refused the game tried to write inside the repository, start a
                  process or open a browser (the guards below refused it)

A failure's id is section/resolution/kind/state/signature; the signature holds
no line numbers or counts, so it survives edits to the code around it. A state
visited before and not now is listed by --compare too.

The `sprites` section opens every Digimon's sets and attack ids through the
game's resolvers, so assets_opened.json is what the rosters can reach as well
as what the walks met. A file missing from it is a candidate for removal, not
proof: art chosen by data no installed module holds is not seen.

Isolation: the harness's throw-away save and refused sockets, and here also
no DNS, no UDP or binding beyond loopback, no serial port, no child process,
no browser, and no writes anywhere in the repository except tmp/. Online
states talk to tests/support/fake_omninet.py on 127.0.0.1.

Output, in tmp/tests/full_crawl/:
    report.json          section -> visits and failures, each with a reproduction
    assets_opened.json   repo-relative paths under assets/ -> first section
    jobs/                one result and one log per (section, resolution)
"""
import argparse
import builtins
import collections
import datetime
import faulthandler
import hashlib
import io
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "support"))
sys.path.insert(0, HERE)
from paths import ASSETS, MODULES, ROOT, SRC  # noqa: E402

OUT_DIR = os.path.join(ROOT, "tmp", "tests", "full_crawl")
RESOLUTIONS = ("240x240", "480x480")
#: The representative pass.
EXTRA_RESOLUTION = "320x240"
#: Frames of a plain visit (about 0.4 s of game time).
VISIT_FRAMES = 12
#: Frames after one input of a scripted path (the game runs at 60 a second
#: here, and a press takes 0.2 s to act).
STEP_FRAMES = 14
#: A frame slower than this stops the process (seconds).
HANG_SECONDS = 45
KEYS = ("UP", "DOWN", "LEFT", "RIGHT", "A", "B")
EXTRA_KEYS = ("START", "SELECT", "X", "Y", "L", "R")
FAMILIES = ("keyboard", "mouse", "touch")
#: Families that press buttons (the six actions): the keyboard, the GamePi's
#: GPIO buttons (text fields show the on-screen keyboard) and a gamepad
#: (keyboard mode, no physical keyboard: the on-screen keyboard too)
BUTTON_FAMILIES = ("keyboard", "gpio", "gamepad")
#: A breadth-first walk (explore) that reaches fewer distinct screens than
#: this share of the last recorded run (same section, state, family,
#: resolution and length) is a failure ("shrunk"): it said nothing wrong
#: when its settle stopped before the presses acted (2026-11-24).
SHRINK_FAIL = 0.6
#: Files the game opens to learn whether they exist; a missing one is a
#: choice, not a failure: a minigame icon's variants (ui.minigame_icons:
#: no variants.json, no variants; the minigame rework, 2026-11-08).
OPTIONAL_ASSET = re.compile(r"^assets/ui/minigame_icons/[^/]+/variants\.json$")
#: Log lines the refused network or device explains: expected here, not bugs.
OFFLINE_LINE = re.compile(
    r"network disabled|refused|getaddrinfo|Max retries|ConnectionError|NewConnectionError|"
    r"Failed to establish|timed out|Connection aborted|RemoteDisconnected|"
    r"crawl guard|could not open port|No (D-?Com|adapter|device)|SerialException",
    re.I)


# ---------------------------------------------------------------- recording
class Recorder:
    """Hooks every way the game opens a file, and the guards around it."""

    def __init__(self):
        self.where = "startup"
        self.opened = {}          # real relative path -> first state
        self.failed = {}          # spelled path -> (where, error)
        self.case = {}            # spelled path -> real path
        self.refused = {}         # what -> where
        self.save_root = None     # set when the Env exists: relative save/ writes go there
        self.real_names = {}
        for folder, _, files in os.walk(ASSETS):
            for name in files:
                rel = os.path.relpath(os.path.join(folder, name), ROOT).replace(os.sep, "/")
                self.real_names[rel.casefold()] = rel
        self._assets = os.path.normcase(os.path.abspath(ASSETS)) + os.sep
        self._modules = os.path.normcase(os.path.abspath(MODULES)) + os.sep
        self._root = os.path.normcase(os.path.abspath(ROOT)) + os.sep
        self._allowed = (os.path.normcase(os.path.join(os.path.abspath(ROOT), "tmp")) + os.sep,
                         os.path.normcase(os.path.abspath(tempfile.gettempdir())) + os.sep)

    # .................................................. reading
    @staticmethod
    def _text_path(path):
        if isinstance(path, bytes):
            try:
                return path.decode("utf-8")
            except UnicodeDecodeError:
                return None
        if isinstance(path, (str, os.PathLike)):
            return os.fspath(path)
        name = getattr(path, "name", None)          # an open file object
        return name if isinstance(name, str) else None

    def note_read(self, path):
        text = self._text_path(path)
        if not text:
            return
        full = os.path.abspath(text)
        if not os.path.normcase(full).startswith(self._assets):
            return
        spelled = os.path.relpath(full, ROOT).replace(os.sep, "/")
        real = self.real_names.get(spelled.casefold())
        if real is None:
            return
        self.opened.setdefault(real, self.where)
        if spelled != real:
            self.case.setdefault(spelled, real)

    def note_failed(self, path, exc):
        text = self._text_path(path)
        if not text:
            return
        low = os.path.normcase(os.path.abspath(text))
        if low.startswith(self._assets) or low.startswith(self._modules):
            spelled = os.path.relpath(os.path.abspath(text), ROOT).replace(os.sep, "/")
            if isinstance(exc, FileNotFoundError) and OPTIONAL_ASSET.search(spelled):
                return
            self.failed.setdefault(spelled, (self.where, f"{type(exc).__name__}: {exc}"[:160]))

    # .................................................. writing
    def writable(self, path):
        low = os.path.normcase(os.path.abspath(os.fspath(path)))
        return any(low.startswith(a) or low + os.sep == a for a in self._allowed)

    def refuse(self, what, path):
        self.refused.setdefault(f"{what} {os.path.relpath(os.path.abspath(os.fspath(path)), ROOT)}", self.where)
        raise PermissionError(f"crawl guard: {what} refused: {path}")

    def relative_save(self, path):
        """The game's literal cwd-relative save/ paths land in the temp save."""
        if not self.save_root or not isinstance(path, (str, os.PathLike)):
            return None
        text = os.fspath(path)
        if isinstance(text, bytes) or os.path.isabs(text):
            return None
        parts = os.path.normpath(text).split(os.sep)
        return os.path.join(self.save_root, *parts[1:]) if parts[0] == "save" else None

    # .................................................. the hooks
    def install(self):
        import pygame
        rec = self
        real_open = builtins.open

        def guarded_open(file, mode="r", *a, **k):
            if isinstance(file, (str, bytes, os.PathLike)):
                if isinstance(mode, str) and any(c in mode for c in "wax+"):
                    moved = rec.relative_save(file)
                    if moved:
                        os.makedirs(os.path.dirname(moved) or ".", exist_ok=True)
                        file = moved
                    elif isinstance(file, (str, os.PathLike)) and not rec.writable(file):
                        rec.refuse("write", file)
                else:
                    moved = rec.relative_save(file)
                    if moved and os.path.exists(moved):
                        file = moved
                    rec.note_read(file)
            try:
                return real_open(file, mode, *a, **k)
            except OSError as exc:
                if not (isinstance(mode, str) and any(c in mode for c in "wax+")):
                    rec.note_failed(file, exc)
                raise
        builtins.open = guarded_open
        io.open = guarded_open

        def guard_path(name):
            real = getattr(os, name)

            def wrapper(path, *a, **k):
                moved = rec.relative_save(path)
                if moved:
                    path = moved
                if not rec.writable(path):
                    if name in ("mkdir",) and os.path.isdir(path):
                        return real(path, *a, **k)
                    rec.refuse(name, path)
                return real(path, *a, **k)
            setattr(os, name, wrapper)
        for name in ("remove", "unlink", "rmdir", "mkdir"):
            guard_path(name)

        def guard_move(name):
            real = getattr(os, name)

            def wrapper(src, dst, *a, **k):
                for p in (src, dst):
                    if not rec.writable(p):
                        rec.refuse(name, p)
                return real(src, dst, *a, **k)
            setattr(os, name, wrapper)
        for name in ("rename", "replace"):
            guard_move(name)

        real_image = pygame.image.load

        def image_load(source, *a, **k):
            rec.note_read(source)
            try:
                return real_image(source, *a, **k)
            except Exception as exc:
                rec.note_failed(source, exc)
                raise
        pygame.image.load = image_load
        real_save = pygame.image.save

        def image_save(surface, target, *a, **k):
            if isinstance(target, (str, os.PathLike)) and not rec.writable(target):
                rec.refuse("image save", target)
            return real_save(surface, target, *a, **k)
        pygame.image.save = image_save

        real_font = pygame.font.Font

        class RecordingFont(real_font):
            def __init__(self, path=None, *a, **k):
                rec.note_read(path)
                try:
                    super().__init__(path, *a, **k)
                except Exception as exc:
                    rec.note_failed(path, exc)
                    raise
        pygame.font.Font = RecordingFont

        real_sound = pygame.mixer.Sound

        class RecordingSound(real_sound):
            def __init__(self, *a, **k):
                source = a[0] if a else k.get("file")
                if isinstance(source, (str, os.PathLike)):
                    rec.note_read(source)
                try:
                    super().__init__(*a, **k)
                except Exception as exc:
                    if isinstance(source, (str, os.PathLike)):
                        rec.note_failed(source, exc)
                    raise
        pygame.mixer.Sound = RecordingSound

        real_music = pygame.mixer.music.load

        def music_load(source, *a, **k):
            rec.note_read(source)
            try:
                return real_music(source, *a, **k)
            except Exception as exc:
                rec.note_failed(source, exc)
                raise
        pygame.mixer.music.load = music_load
        pygame.quit = lambda: rec.refused.setdefault("pygame.quit", rec.where) and None

    def guard_devices(self):
        """Nothing beyond this machine: DNS, UDP, binds, serial, processes, browsers."""
        import socket
        rec = self
        loopback = ("127.0.0.1", "localhost", "::1")

        def is_local(address):
            host = address[0] if isinstance(address, tuple) else address
            if isinstance(host, bytes):
                host = host.decode("ascii", "ignore")
            return host in loopback

        real_getaddrinfo = socket.getaddrinfo

        def getaddrinfo(host, *a, **k):
            if host not in loopback and host not in (None, ""):
                raise socket.gaierror(f"crawl guard: no DNS ({host})")
            return real_getaddrinfo(host, *a, **k)
        socket.getaddrinfo = getaddrinfo
        real_byname = socket.gethostbyname

        def gethostbyname(host):
            if host not in loopback:
                raise socket.gaierror(f"crawl guard: no DNS ({host})")
            return real_byname(host)
        socket.gethostbyname = gethostbyname
        real_sendto, real_bind = socket.socket.sendto, socket.socket.bind

        def sendto(self, data, *a):
            if not is_local(a[-1]):
                raise OSError("crawl guard: datagram refused")
            return real_sendto(self, data, *a)

        def bind(self, address):
            if self.family in (socket.AF_INET, socket.AF_INET6) and not is_local(address):
                raise OSError("crawl guard: bind beyond loopback refused")
            return real_bind(self, address)
        socket.socket.sendto, socket.socket.bind = sendto, bind

        def no_process(*a, **k):
            rec.refused.setdefault("child process", rec.where)
            raise OSError("crawl guard: no child process")

        class NoPopen(subprocess.Popen):        # still a class: asyncio subclasses it
            def __init__(self, *a, **k):
                no_process()

            def __del__(self):
                pass
        subprocess.Popen = NoPopen
        try:
            import webbrowser
            webbrowser.open = lambda *a, **k: bool(rec.refused.setdefault("browser", rec.where)) and False
        except ImportError:
            pass
        if hasattr(os, "startfile"):
            os.startfile = no_process
        try:
            import serial
            import serial.tools.list_ports

            class NoPort:
                def __init__(self, *a, **k):
                    raise serial.SerialException("crawl guard: no serial port")
            serial.Serial = NoPort
            serial.tools.list_ports.comports = lambda *a, **k: []
        except ImportError:
            pass


# ---------------------------------------------------------------- the crawl
def signature_of(text):
    """Text without what changes from run to run: numbers, addresses, paths' roots."""
    text = re.sub(r"0x[0-9a-fA-F]+", "0x", str(text))
    text = text.replace(ROOT, "").replace(ROOT.replace("\\", "/"), "")
    text = re.sub(r"tmp[\\/]tests[\\/][^\s'\"]*", "<tmp>", text)
    text = re.sub(r"\d+", "#", text)
    return re.sub(r"\s+", " ", text).strip()[:140]


def where_raised(exc):
    """file:function of the innermost frame in the game's source, and its line."""
    tb = traceback.extract_tb(exc.__traceback__)
    for frame in reversed(tb):
        path = os.path.abspath(frame.filename)
        if path.startswith(SRC):
            return f"{os.path.relpath(path, SRC).replace(os.sep, '/')}:{frame.name}", frame.lineno
    frame = tb[-1] if tb else None
    return (f"{os.path.basename(frame.filename)}:{frame.name}", frame.lineno) if frame else ("?", 0)


class Crawl:
    def __init__(self, section, res, quick, rec, out_path, online=False):
        from harness import Env
        # The 320x240 pass is the representative one: the short lists and walks
        self.section, self.res, self.quick, self.rec, self.out_path = (section, res, quick or res == EXTRA_RESOLUTION,
                                                                       rec, out_path)
        self.online = online
        self.visits = collections.Counter()
        self.failures = {}
        self.not_covered = {}
        self.scenes = collections.Counter()
        self.views = collections.Counter()
        #: explore walks: "state~family" -> distinct screens reached
        self.explored = {}
        self.seed = 1
        self.fake = None
        #: Log lines and error screens a state provokes on purpose
        self.expected = None
        self.error_scene_ok = False
        self._armed_at = -1e9
        self._last_write = 0.0
        self.env = Env(res, press_wait=True, network="local" if online else False)
        # What the reworked scenes remember for the session (the Library's
        # tab, the battle's tab and tiles, the inventory's filter...) goes
        # back with the save on every reset: a state, and each replay of an
        # explore walk, meets the scene as a first visit does.
        from harness import session_memory
        self.env.after_reset.insert(0, session_memory())
        rec.save_root = self.env.save_root
        if online:
            import menu_crawl
            self.fake = menu_crawl.start_fake_omninet(self.env)
            # A module bought from the fake server installs in a temporary
            # folder, and the reload that follows would drop every real one.
            from utils import module_utils
            real_load = module_utils.load_modules

            def load_keeping_installed(*a, **k):
                installed = dict(self.env.rg.game_modules)
                real_load(*a, **k)
                for name, module in installed.items():
                    self.env.rg.game_modules.setdefault(name, module)
            module_utils.load_modules = load_keeping_installed
        self.rg, self.gg = self.env.rg, self.env.gg
        self._lasting_threads = set(threading.enumerate())
        rec.where = f"{section}:start"

    # .................................................. the watchdog
    def arm(self):
        """(Re)start the hang watchdog; it costs a thread, so at most every 5 s."""
        now = time.monotonic()
        if now - self._armed_at > 5:
            self._armed_at = now
            faulthandler.dump_traceback_later(HANG_SECONDS, exit=True)

    def disarm(self):
        self._armed_at = -1e9
        faulthandler.cancel_dump_traceback_later()

    # .................................................. results
    def fail(self, kind, state, detail, sig=None, repro=None, line=None):
        sig = signature_of(sig if sig is not None else detail)
        key = f"{self.section}/{self.res}/{kind}/{state}/{sig}"
        row = self.failures.get(key)
        if row:
            row["count"] += 1
            return
        self.failures[key] = {"id": key, "section": self.section, "res": self.res, "kind": kind, "state": state,
                              "detail": str(detail)[:600], "count": 1,
                              "where": line,
                              "repro": repro or f"python -B tests/release/full_crawl.py --section {self.section} "
                                                f"--res {self.res}  (state {state})"}

    def fail_exc(self, state, exc, context=""):
        where, line = where_raised(exc)
        self.fail("crash", state, f"{context}{type(exc).__name__}: {exc} at {where}:{line}",
                  sig=f"{type(exc).__name__} {where}", line=f"src/{where.split(':')[0]}:{line}")

    def reached(self, state, condition, what):
        """A scripted path must really get where it says, or the visit proves nothing."""
        if not condition:
            self.fail("stuck", state, f"did not reach: {what}", sig=what)
        return bool(condition)

    def skip(self, state, why):
        """Something asked for that this install or the harness cannot show."""
        self.not_covered[state] = why

    def save(self, force=False):
        now = time.time()
        if not force and now - self._last_write < 3:
            return
        self._last_write = now
        data = {"section": self.section, "res": self.res, "visits": sum(self.visits.values()),
                "states": len(self.visits), "state_names": sorted(self.visits), "scenes": dict(self.scenes), "views": dict(self.views),
                "explored": self.explored,
                "failures": list(self.failures.values()), "not_covered": self.not_covered,
                "opened": self.rec.opened}
        tmp = self.out_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, self.out_path)

    def finish(self):
        self.disarm()
        rec = self.rec
        for path, (where, error) in rec.failed.items():
            self.fail("asset_failed", "(load)", f"{path}: {error} (first at {where})", sig=path)
        for spelled, real in rec.case.items():
            self.fail("asset_case", "(load)", f"{spelled} is on disk as {real} (first at {rec.opened.get(real, '?')})",
                      sig=spelled)
        for what, where in rec.refused.items():
            self.fail("write_refused", where, what, sig=what)
        self.save(force=True)

    # .................................................. driving
    def reset(self, mode=None):
        rg = self.rg
        self.env.reset(seed=self.seed, input_mode=mode if mode is not None else rg.KEYBOARD_MODE)
        rg.game_input.mouse_position = (0, 0)

    def label(self, game):
        import menu_crawl
        return menu_crawl.Crawler.label(self, game)

    def note_screen(self, game):
        scene = game.scene
        self.scenes[type(scene).__name__] += 1
        view = getattr(scene, "current_view_name", None)
        if isinstance(view, str):
            self.views[view] += 1

    def _check_logs(self, state, since):
        for line in self.env.error_logs(since):
            if OFFLINE_LINE.search(line) or (self.expected and self.expected.search(line)):
                continue
            self.fail("logged", state, line[:300], sig=line)

    def visit(self, state, game, frames=VISIT_FRAMES, paint=True):
        """Run *frames* on the game and check them. False when it raised."""
        env = self.env
        self.rec.where = f"{self.section}:{state}"
        since = len(env.logs)
        self.visits[state] += 1
        self.arm()
        try:
            env.frames(game, frames)
        except (Exception, SystemExit) as exc:
            self.fail_exc(state, exc)
            return False
        self.note_screen(game)
        self._check_logs(state, since)
        if paint and frames:
            left = env.unpainted()
            if left:
                self.fail("paint", state, f"{left} px never painted in {type(game.scene).__name__}",
                          sig=type(game.scene).__name__)
        if type(game.scene).__name__ == "SceneError" and self.section != "error" and not self.error_scene_ok:
            self.fail("error_scene", state, f"reached the error screen: {getattr(game.scene, 'message', '')}",
                      sig=getattr(game.scene, "message", ""))
        self.save()
        return True

    def scene(self, state, name, prep=None, frames=VISIT_FRAMES, mode=None, scene_cls=None):
        """Fixture, *prep*, enter scene *name*, one visit. The game, or None."""
        self.rec.where = f"{self.section}:{state}"
        since = 0
        try:
            self.reset(mode)
            since = len(self.env.logs)
            if prep:
                with quiet():
                    prep()
            game = self.env.game(name, scene_cls)
        except (Exception, SystemExit) as exc:
            self.fail_exc(state, exc, "entering: ")
            self._check_logs(state, since)
            return None
        self._check_logs(state, since)
        return game if self.visit(state, game, frames) else None

    def send(self, game, state, *actions, frames=STEP_FRAMES):
        """Inputs by name ('A', 'DOWN') or position (a tap), each followed by a visit."""
        for action in actions:
            since = len(self.env.logs)
            try:
                if isinstance(action, tuple):
                    self.env.tap(game, action)
                else:
                    self.env.press(game, action)
            except (Exception, SystemExit) as exc:
                self.fail_exc(state, exc, f"on {action}: ")
                return False
            self._check_logs(state, since)
            if not self.visit(state, game, frames):
                return False
        return True

    def until(self, state, game, condition, frames=300, step=5, report=True):
        """Run frames until *condition()*; a 'stuck' failure if it never comes."""
        done = 0
        while done < frames:
            if condition():
                return True
            if not self.visit(state, game, step, paint=False):
                return False
            if self.online:
                time.sleep(0.01)        # what it waits for may be a request thread
            done += step
        if condition():
            return True
        if report:
            self.fail("stuck", state, f"not reached in {frames} frames on {self.label(game)}",
                      sig=type(game.scene).__name__)
        return False

    def await_threads(self, game, state, seconds=2.0):
        """Let request threads answer (online states), then give their result a frame."""
        end = time.time() + seconds
        for t in threading.enumerate():
            if t in self._lasting_threads or not t.is_alive():
                continue
            t.join(max(0.0, end - time.time()))
            if t.is_alive():
                self._lasting_threads.add(t)
        return self.visit(state, game, 4, paint=False)

    # .................................................. exploration
    def explore(self, state, make, modes=("keyboard", "touch"), depth=2, max_states=20, max_steps=60):
        """Breadth-first, as the menu crawl does, from the state *make()* builds."""
        if self.quick:
            max_steps, max_states = max_steps // 2, max_states // 2
        for mode in modes:
            crawler = PreparedCrawler(self, state, make, mode, depth, max_states, max_steps)
            try:
                crawler.run()
            except (Exception, SystemExit) as exc:
                self.fail_exc(f"{state}~{mode}", exc, "exploring: ")
            crawler.collect()
            self.explored[f"{state}~{mode}"] = len({v["label"] for v in crawler.screens.values()})

    def fuzz(self, state, make, steps=40, families=FAMILIES, frames=STEP_FRAMES):
        """A bounded random walk per input family, with a seed fixed by its name."""
        if self.quick:
            steps = steps // 2
        for family in families:
            self._walk(f"{state}~fuzz:{family}", make, family, steps, frames)

    def _walk(self, state, make, family, steps, frames):
        import menu_crawl
        rg = self.rg
        seed = int(hashlib.md5(f"{self.section}/{state}".encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)
        mode = menu_crawl.input_mode_of(rg, family)
        picker = menu_crawl.Crawler.__new__(menu_crawl.Crawler)
        picker.env, picker.mode = self.env, "keyboard" if family in BUTTON_FAMILIES else "touch"
        game = None
        start = None
        for _ in range(steps):
            if game is None or (start != "SceneMainGame" and type(game.scene).__name__ == "SceneMainGame"):
                try:
                    game = make(mode)
                except (Exception, SystemExit) as exc:
                    self.fail_exc(state, exc, "preparing: ")
                    return
                if game is None:
                    return
                start = type(game.scene).__name__
            where = self.label(game)
            since = len(self.env.logs)
            try:
                if family in BUTTON_FAMILIES:
                    keys = KEYS if rng.random() < 0.9 else EXTRA_KEYS
                    weights = (3, 3, 3, 3, 4, 1) if keys is KEYS else None
                    key = rng.choices(keys, weights)[0]
                    self.env.press(game, key)
                else:
                    options = [a for a in picker.actions(game) if a[0] == "tap"]
                    if not options:
                        options = [("tap", (self.env.w // 2, self.env.h // 2), "centre")]
                    pos = rng.choice(options)[1]
                    self.env.tap(game, pos, motion=family == "mouse")
            except (Exception, SystemExit) as exc:
                self.fail_exc(f"{state}@{where.split(' / ')[0]}", exc, "on input: ")
                game = None
                continue
            self._check_logs(f"{state}@{where.split(' / ')[0]}", since)
            if not self.visit(state, game, frames):
                game = None


class PreparedCrawler:
    """menu_crawl.Crawler, started from a prepared state instead of a fixture."""

    def __new__(cls, *a, **k):
        import menu_crawl

        class Prepared(menu_crawl.Crawler):
            def __init__(self, crawl, state, make, mode, depth, max_states, max_steps):
                self.crawl, self.state_name, self.make = crawl, state, make
                self.env, self.online = crawl.env, crawl.online
                self._lasting_threads = set(crawl._lasting_threads)
                self.fixture = crawl.section
                rg = crawl.rg
                self.mode = mode
                self.input_mode = menu_crawl.input_mode_of(rg, mode)
                self.start, self.depth, self.max_states = state, depth, max_states
                self.deadline = time.time() + 600
                self.max_steps, self.steps = max_steps, 0
                self.screens, self.findings = {}, []
                self.edges = collections.defaultdict(set)
                self._seen_findings = set()
                self.replays = 0

            def replay(self, path):
                self.replays += 1
                game = self.make(self.input_mode)
                if game is None:
                    raise RuntimeError("the prepared state did not open")
                self.env.frames(game, menu_crawl.SETTLE_FRAMES)
                if self.online:
                    self.settle(game)
                for action in path:
                    with quiet():
                        self.send(game, action)
                    self.settle(game)
                self.crawl.note_screen(game)
                return game

            def send(self, game, action):
                if action[0] == "tap" and self.mode == "mouse":
                    self.env.tap(game, action[1], motion=True)
                else:
                    super().send(game, action)

            def step(self, path, action):
                self.steps += 1
                if self.steps >= self.max_steps:
                    self.deadline = 0
                self.crawl.visits[self.state_name] += 1
                self.crawl.rec.where = f"{self.crawl.section}:{self.state_name}"
                self.crawl.arm()
                out = super().step(path, action)
                if out[1] is not None:
                    self.crawl.note_screen(out[1])
                self.crawl.save()
                return out

            def collect(self):
                c = self.crawl
                for f in self.findings:
                    kind = f["kind"]
                    if kind not in ("crash", "logged", "paint", "replay"):
                        continue          # the menu crawl's own report covers the rest
                    if kind == "logged" and OFFLINE_LINE.search(f["detail"]):
                        continue
                    screen = f["screen"].split(" / ")[0]
                    state = f"{self.state_name}~{self.mode}@{screen}"
                    trace = f.get("trace") or ""
                    last = re.findall(r'File "([^"]+)", line (\d+), in (\S+)', trace)
                    in_src = [t for t in last if os.path.abspath(t[0]).startswith(SRC)]
                    where = None
                    sig = f["detail"]
                    if in_src:
                        where = f"src/{os.path.relpath(os.path.abspath(in_src[-1][0]), SRC).replace(os.sep, '/')}:{in_src[-1][1]}"
                        sig = f"{f['detail'].split(':')[0]} {where.rsplit(':', 1)[0]}:{in_src[-1][2]}"
                    c.fail("crash" if kind == "replay" else kind, state, f["detail"], sig=sig, line=where,
                           repro=f"python -B tests/release/full_crawl.py --section {c.section} --res {c.res}  "
                                 f"(state {self.state_name}, {self.mode}: {' > '.join(map(str, f['path']))})")

        return Prepared(*a, **k)


def quiet():
    from harness import quiet as harness_quiet
    return harness_quiet()


# ---------------------------------------------------------------- sections
SECTIONS = {}
ONLINE_SECTIONS = set()


def section(name, online=False):
    def register(fn):
        SECTIONS[name] = fn
        if online:
            ONLINE_SECTIONS.add(name)
        return fn
    return register


# ................................................................ shared fixtures
def module_names(c):
    """Every installed module with a roster, in a fixed order."""
    return sorted(n for n, m in c.rg.game_modules.items() if m.get_all_monsters())


def roster(c, module, stage=None):
    from utils.module_utils import get_module
    rows = get_module(module).get_all_monsters()
    return [m for m in rows if stage is None or m.get("stage") == stage]


def make_pet(c, module, stage=3, pick=0, name=None):
    """A real Digimon of *module*, by stage (the nearest one it has) or name."""
    from models.game_pet import GamePet
    rows = roster(c, module)
    if name:
        chosen = next((m for m in rows if m.get("name") == name), None)
    else:
        stages = sorted({m.get("stage", 0) for m in rows})
        near = min(stages, key=lambda s: (abs(s - stage), s))
        same = [m for m in rows if m.get("stage") == near]
        chosen = same[pick % len(same)]
    if chosen is None:
        return None
    pet = GamePet(dict(chosen, module=module))
    pet.hunger = pet.strength = 4
    return pet


def set_party(c, pets):
    from utils.pet_utils import refresh_pet_sizes
    pets = [p for p in pets if p is not None]
    c.gg.pet_list = pets
    for pet in pets:
        pet.load_sprite()
    refresh_pet_sizes()
    c.rg.selected_pets = list(pets[:1])
    return pets


def set_bedtime(pet, asleep=True):
    """A bedtime around now (or twelve hours away), whatever the clock says."""
    now = datetime.datetime.now()
    if asleep:
        pet.sleeps = (now - datetime.timedelta(hours=1)).strftime("%H:%M")
        pet.wakes = (now + datetime.timedelta(hours=1)).strftime("%H:%M")
    else:
        pet.sleeps = (now + datetime.timedelta(hours=6)).strftime("%H:%M")
        pet.wakes = (now + datetime.timedelta(hours=8)).strftime("%H:%M")


def real_event(c, kind):
    """A GameEvent of EventType *kind* as the game resolves it from a module's
    events.json, with a Digimon of that module in the party; None if none fits."""
    from models.game_event import EventType
    from utils import event_utils
    from utils.module_utils import get_module
    wanted = getattr(EventType, kind).value
    for name in module_names(c):
        module = get_module(name)
        for data in module.load_events_json():
            if int(data.type or 0) != wanted:
                continue
            # A Child of each version the event is for (the iC's Special
            # Coliseums are the 20X's only: a 10X Child never fits, and the
            # crawl lost them on 2026-12-22)
            for version in (getattr(data, "versions", None) or [None]):
                pets = [version_pet(c, name, 3, version)]
                try:
                    event = event_utils.resolve(name, module, data, pets, rng=random.Random(1), friends={})
                except Exception:
                    event = None
                if event is not None:
                    set_party(c, pets)
                    return event
    return None


def version_pet(c, module, stage, version=None):
    """make_pet, of *version* when given and the module has one of it."""
    if version is None:
        return make_pet(c, module, stage)
    from models.game_pet import GamePet
    rows = [m for m in roster(c, module) if m.get("version") == version]
    if not rows:
        return make_pet(c, module, stage)
    near = min(sorted({m.get("stage", 0) for m in rows}), key=lambda s: (abs(s - stage), s))
    pet = GamePet(dict(next(m for m in rows if m.get("stage") == near), module=module))
    pet.hunger = pet.strength = 4
    return pet


def maker(c, scene_name, prep=None):
    """make(mode) for explore/fuzz: fixture, prep, scene; settled for a few frames."""
    def make(mode):
        c.reset(mode)
        if prep:
            with quiet():
                prep()
        game = c.env.game(scene_name)
        c.env.frames(game, 3)
        return game
    return make


# ................................................................ boot, setup, error, away
def boot_sync_done(game):
    """The boot's sprite check runs in a thread; the fake clock outruns it."""
    thread = getattr(game.scene, "_sync_thread", None)
    if thread is not None:
        thread.join(5)


@section("boot")
def s_boot(c):
    c.expected = re.compile(r"Server validation failed|\[SceneError\] Initialized")
    game = c.scene("plain", "boot")
    if game is None:
        return
    boot_sync_done(game)

    def band(state, **attrs):
        g = c.scene(state, "boot", frames=2)
        if g is None:
            return None
        s = g.scene
        s.boot_timer = 10 ** 6
        s._sync_thread = None
        for k, v in attrs.items():
            setattr(s, k, v)
        c.env.clock_ms = getattr(s, "_sync_started_ms", 0)
        c.visit(state, g, 6)
        return g

    for part in (0.0, 0.5, 1.0):
        band(f"sync band {part}", _sync_active=True, _sync_name="DMC", _sync_count=4, _sync_index=int(part * 4),
             _sync_part=part)
    band("sync band no module yet", _sync_active=True, _sync_name="", _sync_count=0)
    g = band("sync band skipped", _sync_active=True, _sync_name="DMC", _sync_count=2, _sync_index=1)
    if g:
        c.send(g, "sync band skipped", "A")
    for waited, state in ((0, "omninet band"), (4000, "omninet band 4 s"), (12000, "omninet band slow")):
        g = band(state, _progress_phase="validate", _progress_result=None)
        if g:
            g.scene._progress_started_ms = 0
            c.env.clock_ms = waited
            c.visit(state, g, 4)
    # The band's answers: account accepted, refused, no answer
    for state, result in (("omninet refused", (False, "This device is no longer linked", None)),
                          ("omninet no answer", None)):
        c.error_scene_ok = True
        g = band(state, _progress_phase="validate", _progress_result=(result,))
        if g:
            c.visit(state, g, 8)
        c.error_scene_ok = False

    # Routing from the boot's end
    def no_mode():
        c.gg.has_game_mode_preference = lambda: False

    real = c.gg.has_game_mode_preference
    try:
        g = c.scene("route: first run", "boot", no_mode, frames=2)
        if g:
            boot_sync_done(g)
            g.scene.boot_timer = 0
            c.until("route: first run", g, lambda: type(g.scene).__name__ == "SceneSetup", 30)
    finally:
        c.gg.has_game_mode_preference = real

    def flags():
        c.gg.setup_input = True

    g = c.scene("route: setup flags", "boot", flags, frames=2)
    if g:
        boot_sync_done(g)
        g.scene.boot_timer = 0
        c.until("route: setup flags", g, lambda: type(g.scene).__name__ == "SceneSetup", 30)
    g = c.scene("route: to the game", "boot", frames=2)
    if g:
        boot_sync_done(g)
        g.scene.boot_timer = 0
        c.until("route: to the game", g, lambda: type(g.scene).__name__ != "SceneBoot", 60)
    for key in ("A", "B", "START"):
        g = c.scene(f"skip with {key}", "boot", frames=2)
        if g:
            c.send(g, f"skip with {key}", key)
    g = c.scene("skip with a tap", "boot", frames=2, mode=c.rg.TOUCH_MODE)
    if g:
        c.send(g, "skip with a tap", (c.env.w // 2, c.env.h // 2))
    g = c.scene("F12 three times", "boot", frames=2)
    if g:
        c.send(g, "F12 three times", "F12", "F12", "F12")
    c.gg.configuration.debug_mode = False
    c.fuzz("fuzz", maker(c, "boot"), steps=8)


SETUP_PHASES = ("welcome", "input_intro", "input_detect", "input_mapping", "input_complete",
                "graphics_test", "graphics_confirm", "game_mode", "account_select")


def setup_to(c, game, phase):
    """Walk SceneSetup to *phase* through its own transitions."""
    s = game.scene
    if phase == "welcome":
        return True
    s._clear_phase_buttons()
    if phase == "input_intro":
        s.start_input_intro()
    elif phase == "input_detect":
        s.start_input_detect()
    elif phase in ("input_mapping", "input_complete"):
        s.start_input_detect()
        s.detected_input_type = "keyboard"
        s.start_input_mapping()
        if phase == "input_complete":
            s.complete_input_mapping()
    elif phase == "graphics_test":
        s.start_graphics_test()
    elif phase == "graphics_confirm":
        s.start_graphics_test()
        s.complete_graphics_test()
    elif phase == "game_mode":
        s.start_game_mode_selection()
    elif phase == "account_select":
        s.start_game_mode_selection()
        s._open_account_menu("Crawler")
    return s.phase == phase


@section("setup")
def s_setup(c):
    rg = c.rg

    def enter(phase, mode):
        def make(m=None):
            c.reset(m if m is not None else mode)
            game = c.env.game("setup")
            c.env.frames(game, 2)
            with quiet():
                setup_to(c, game, phase)
            return game
        return make

    for phase in SETUP_PHASES:
        for family, mode in (("keyboard", rg.KEYBOARD_MODE), ("mouse", rg.MOUSE_MODE), ("touch", rg.TOUCH_MODE)):
            state = f"{phase} ({family})"
            try:
                game = enter(phase, mode)()
            except (Exception, SystemExit) as exc:
                c.fail_exc(state, exc, "entering: ")
                continue
            if game.scene.phase != phase and not (phase == "input_intro" and mode != rg.KEYBOARD_MODE):
                # (a pointer has no buttons to map: its intro goes on to the graphics test)
                c.fail("stuck", state, f"setup went to {game.scene.phase} instead", sig=game.scene.phase)
            c.visit(state, game, 8)
        for key in ("A", "B", "START", "SELECT", "DOWN", "RIGHT"):
            state = f"{phase} press {key}"
            try:
                game = enter(phase, rg.KEYBOARD_MODE)()
            except (Exception, SystemExit) as exc:
                c.fail_exc(state, exc, "entering: ")
                continue
            c.visit(state, game, 3)
            c.send(game, state, key)
        c.fuzz(f"{phase}", enter(phase, rg.TOUCH_MODE), steps=6, families=("touch", "mouse"))

    # Raw key presses through the detection and the mapping
    import pygame
    try:
        game = enter("input_detect", rg.KEYBOARD_MODE)()
        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z, unicode="z", mod=0, scancode=0)
        with quiet():
            game.handle_event(event)
        c.visit("raw key: detected", game, 6)
        for key in (pygame.K_UP, pygame.K_DOWN, pygame.K_x):
            with quiet():
                game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode="", mod=0, scancode=0))
            c.visit("raw key: mapping", game, 6)
    except (Exception, SystemExit) as exc:
        c.fail_exc("raw key", exc)

    # Settings > Change Mode: the mode chooser alone
    def change_mode():
        c.gg.setup_game_mode = True

    for family, mode in (("keyboard", rg.KEYBOARD_MODE), ("touch", rg.TOUCH_MODE)):
        game = c.scene(f"change mode ({family})", "setup", change_mode, mode=mode)
        if game:
            c.send(game, f"change mode ({family})", "RIGHT", "LEFT")
    game = c.scene("change mode: free", "setup", change_mode)
    if game:
        c.send(game, "change mode: free", "RIGHT", "A")
    game = c.scene("change mode: progress, signed out", "setup", change_mode)
    if game:
        c.send(game, "change mode: progress, signed out", "A")


@section("error")
def s_error(c):
    from scenes.scene_error import SceneError
    shapes = {
        "simple": dict(message="Something went wrong.", return_scene="game"),
        "simple, a long message": dict(message="Something went wrong and the whole message runs on over a "
                                               "great many words so that it has to wrap on the plate.",
                                       return_scene="game", bottom_message="Try once more later on."),
        "no answers": dict(message="Nothing to do here."),
        "retry + free": dict(message="Omninet is down", bottom_message="Check your connection",
                             action_a=("boot", "Retry"), action_b=("switch_free", "Free Mode")),
        "a only": dict(message="Omninet is down", action_a=("boot", "Retry")),
        "b only": dict(message="Omninet is down", action_b=("setup", "Setup")),
        "free only": dict(message="Omninet is down", action_a=("switch_free", "Free Mode")),
    }
    for name, kwargs in shapes.items():
        def prep(kw=kwargs):
            SceneError.set_error(**kw)
        for family, mode in (("keyboard", c.rg.KEYBOARD_MODE), ("mouse", c.rg.MOUSE_MODE), ("touch", c.rg.TOUCH_MODE)):
            c.scene(f"{name} ({family})", "error", prep, mode=mode)
        for key in ("A", "B", "START", "LEFT", "RIGHT"):
            game = c.scene(f"{name} press {key}", "error", prep, frames=3)
            if game:
                c.send(game, f"{name} press {key}", key)
        c.fuzz(name, maker(c, "error", prep), steps=6, families=("mouse", "touch"))

    def free():
        SceneError.set_error("Omninet is down", action_a=("boot", "Retry"), action_b=("switch_free", "Free Mode"))

    game = c.scene("confirm: open", "error", free)
    if game:
        c.send(game, "confirm: open", "RIGHT", "A")
        if game.scene.state != "confirm":
            c.fail("stuck", "confirm: open", f"state {game.scene.state}", sig="confirm")
        c.send(game, "confirm: cancel", "B")
    game = c.scene("confirm: accept", "error", free)
    if game:
        game.scene._prompt_switch_to_free()
        c.visit("confirm: shown", game)
        c.send(game, "confirm: accept", "A")
        c.visit("confirm: accepted", game, 20)
    c.gg.game_mode = c.gg.GAME_MODE_FREE
    SceneError.set_error("An error has occurred.")


def away_records(n):
    pairs = [("DMC", "Botamon", "Koromon"), ("DMC", "Koromon", "Agumon"), ("PENC", "", ""), ("DMC", "Agumon", "Greymon"),
             ("DMC", "Greymon", "MetalGreymon"), ("DMC", "Agumon", "Numemon")]
    return [{"from": pairs[i % len(pairs)][1] or "Unknown", "to": pairs[i % len(pairs)][2] or "Unknown",
             "module": pairs[i % len(pairs)][0], "kind": "evolution", "from_stage": 2, "to_stage": 3,
             "name": pairs[i % len(pairs)][2]} for i in range(n)]


@section("away")
def s_away(c):
    from utils import evolution_shows
    real = []
    for pet_name, target in (("Botamon", "Koromon"), ("Koromon", "Agumon"), ("Agumon", "Greymon"),
                             ("Greymon", "MetalGreymon"), ("Agumon", "Numemon"), ("Koromon", "Agumon")):
        real.append(evolution_shows.record("evolution", "DMC", pet_name, target, 3))
    for n in (1, 2, 4, 5, 6):
        def prep(count=n):
            c.rg.away_evolutions = [dict(r) for r in real[:count]]
        state = f"{n} entries"
        for family, mode in (("keyboard", c.rg.KEYBOARD_MODE), ("mouse", c.rg.MOUSE_MODE), ("touch", c.rg.TOUCH_MODE)):
            game = c.scene(f"{state} ({family})", "game", prep, mode=mode)
            if game and type(game.scene).__name__ != "SceneAwayEvolutions":
                c.fail("stuck", state, "the main screen did not open the away list", sig="not opened")
        game = c.scene(f"{state} skip", "game", prep)
        if game:
            c.send(game, f"{state} skip", "B")
            c.until(f"{state} skip", game, lambda: type(game.scene).__name__ == "SceneMainGame", 30)
        game = c.scene(f"{state} watch", "game", prep)
        if game:
            c.send(game, f"{state} watch", "A")
            for _ in range(n):
                c.visit(f"{state} watch", game, 8)
                if type(game.scene).__name__ == "SceneEvolution":
                    c.send(game, f"{state} watch", "A", "A")
            c.until(f"{state} watch", game, lambda: type(game.scene).__name__ == "SceneMainGame", 900, step=15)
    c.fuzz("fuzz", maker(c, "game", lambda: setattr(c.rg, "away_evolutions", [dict(r) for r in real[:3]])), steps=8)


# ................................................................ main screen
def _poop(c, n):
    from models.game_poop import GamePoop
    w = c.rg.SCREEN_WIDTH
    c.gg.poop_list = [GamePoop(w // 2 + i * 8, c.rg.SCREEN_HEIGHT // 2) for i in range(n)]


@section("main")
def s_main(c):
    rg, gg = c.rg, c.gg
    c.scene("calm", "game", frames=30)
    # Focus on each icon, by arrows from none and by hover
    for icon in range(9):
        def focus(i=icon):
            rg.main_menu_index = i
        g = c.scene(f"focus icon {icon}", "game", focus)
        if g:
            c.send(g, f"press icon {icon}", "A")
            c.visit(f"press icon {icon}", g, 12)

    # Refused presses
    def blocked():
        rg.main_menu_index = 2
        for pet in gg.pet_list:
            pet.hunger = pet.strength = 0
            pet.dp = 0
            pet.energy = 0
    for icon, state in ((4, "no poop"), (6, "nobody sick")):
        g = c.scene(f"refused: {state}", "game", lambda i=icon: setattr(rg, "main_menu_index", i))
        if g:
            c.send(g, f"refused: {state}", "A")

    def dead_pet():
        for pet in gg.pet_list[:1]:
            pet._die()

    g = c.scene("refused: a pet is dead", "game", dead_pet)
    if g:
        rg.main_menu_index = 0
        c.send(g, "refused: a pet is dead", "A", "RIGHT", "A")
    states = {
        "call sign (hungry)": lambda: setattr(gg.pet_list[0], "hunger", 0),
        "call sign (no strength)": lambda: setattr(gg.pet_list[0], "strength", 0),
        "poop one": lambda: _poop(c, 1),
        "poop many": lambda: _poop(c, 8),
        "sick": lambda: (setattr(gg.pet_list[0], "sick", 2), setattr(gg.pet_list[0], "sick_total", 1)),
        "injured": lambda: (setattr(gg.pet_list[0], "injury", 2), setattr(gg.pet_list[0], "injury_total", 1)),
        "both sick and injured": lambda: [(setattr(p, "sick", 1), setattr(p, "injury", 1)) for p in gg.pet_list],
        "hearts shown": lambda: setattr(rg, "show_hearts", True),
        "hearts empty": lambda: (setattr(rg, "show_hearts", True),
                                 [(setattr(p, "hunger", 0), setattr(p, "strength", 0)) for p in gg.pet_list]),
        "all selected": lambda: setattr(rg, "selected_pets", list(gg.pet_list)),
        "none selected": lambda: setattr(rg, "selected_pets", []),
        "egg in the party": lambda: set_party(c, [make_pet(c, "DMC", 0), make_pet(c, "DMC", 3)]),
        "no pets": lambda: set_party(c, []),
        "clock off": lambda: setattr(gg, "showClock", False),
    }
    for name, prep in states.items():
        c.scene(name, "game", prep, frames=20)

    def dying():
        pet = gg.pet_list[0]
        pet.dying = True
        pet.death_save_b_counter = 5
        pet.death_save_shake_counter = 3
        pet.death_cause = "starvation"

    g = c.scene("dying", "game", dying, frames=20)
    if g:
        c.send(g, "dying: a save press", "B", "Y")
    g = c.scene("dead", "game", dead_pet, frames=20)
    if g:
        c.send(g, "dead: library still opens", "A")

    def all_dead():
        for pet in gg.pet_list:
            pet._die()

    c.scene("everyone dead", "game", all_dead, frames=20)

    def asleep(which=None):
        pets = gg.pet_list if which is None else gg.pet_list[:which]
        for pet in pets:
            set_bedtime(pet)
            pet.set_state("nap", force=True)

    c.scene("one asleep", "game", lambda: asleep(1), frames=20)
    c.scene("all asleep (shared bed)", "game", asleep, frames=20)

    def lights_off():
        asleep()
        for pet in gg.pet_list:
            pet.lights_off = True

    c.scene("lights off", "game", lights_off, frames=20)

    def bedtime_call():
        for pet in gg.pet_list:
            set_bedtime(pet)

    c.scene("bedtime call, lights on", "game", bedtime_call, frames=20)

    def cold():
        for pet in gg.pet_list:
            pet.frozen = True

    c.scene("cold mode (freezer sprites)", "game", cold, frames=20)

    # Events on the main screen: real ones, from the modules' events.json
    kinds = ("ITEM_PACKAGE", "ENEMY_BATTLE", "BATTLE_RUN", "SHOP_ACCESS", "CARD_BATTLE", "POOL_BATTLE", "FRIEND_BATTLE")

    def event(kind):
        def prep():
            found = real_event(c, kind)
            if found is None:
                raise LookupError(kind)
            gg.event = found
        return prep

    for kind in kinds:
        try:
            c.reset()
            with quiet():
                available = real_event(c, kind) is not None
        except Exception:
            available = False
        if not available:
            c.skip(f"event {kind}", "no installed module's events.json resolves to one for a fresh Digimon")
            continue
        g = c.scene(f"event alert: {kind}", "game", event(kind), frames=8)
        if g:
            c.send(g, f"event accepted: {kind}", "A")
            c.visit(f"event accepted: {kind}", g, 45)
        g = c.scene(f"event refused: {kind}", "game", event(kind), frames=8)
        if g:
            c.send(g, f"event refused: {kind}", "A", "B")
    if real_event(c, "ITEM_PACKAGE") is not None:
        g = c.scene("gift opened", "game", event("ITEM_PACKAGE"), frames=8)
        if g:
            c.send(g, "gift opened", "A")
            c.visit("gift opened", g, 300)

    def offer():
        from utils import evolution_rules
        pet = make_pet(c, "XWM", 3)
        pet = pet or make_pet(c, "DMC", 3)
        set_party(c, [pet])
        route = next((r for r in pet.evolve if evolution_rules.asks_first(r)), None)
        pet.evolution_offer = route or (pet.evolve[0] if pet.evolve else {"to": pet.name})

    g = c.scene("evolution offer", "game", offer, frames=10)
    if g:
        c.send(g, "evolution offer: declined", "B")
    g = c.scene("evolution offer: accepted", "game", offer, frames=10)
    if g:
        c.send(g, "evolution offer: accepted", "A")
        c.visit("evolution offer: accepted", g, 30)

    # Screensaver
    def saver():
        gg.configuration.screen_timeout = 1

    g = c.scene("screensaver", "game", saver, frames=90)
    if g:
        if not getattr(g.scene, "_ss_active", False):
            c.fail("stuck", "screensaver", "the screensaver did not start", sig="saver")
        c.send(g, "screensaver: woken", "A")

    def saver_alerts():
        saver()
        _poop(c, 2)
        gg.pet_list[0].hunger = 0
        gg.pet_list[1].sick = 2

    c.scene("screensaver with alerts", "game", saver_alerts, frames=180)
    gg.configuration.screen_timeout = 0

    # Party sizes 1 to the limit
    from core import constants
    mods = module_names(c)
    for size in range(1, constants.PARTY_LIMIT + 1):
        def prep(n=size):
            set_party(c, [make_pet(c, mods[i % len(mods)], 3, pick=i) for i in range(n)])
            rg.show_hearts = n % 2 == 0
        c.scene(f"party of {size}", "game", prep, frames=15)

    def over():
        set_party(c, [make_pet(c, "DMC", 3, pick=i) for i in range(constants.PARTY_LIMIT + 1)])

    c.scene("party over the limit", "game", over, frames=6)
    for key in ("SELECT", "X", "R", "L"):
        g = c.scene(f"key {key}", "game", frames=4)
        if g:
            c.send(g, f"key {key}", key)
    gg.configuration.rotated = False
    g = c.scene("pet selection mode", "game", frames=4)
    if g:
        c.send(g, "pet selection mode", "SELECT", "RIGHT", "A", "LEFT", "A", "SELECT")
    # Hover and tap each icon
    for family, mode in (("mouse", rg.MOUSE_MODE), ("touch", rg.TOUCH_MODE)):
        c.scene(f"icons by {family}", "game", mode=mode, frames=4)
        for icon in range(9):
            g = c.scene(f"tap icon {icon} ({family})", "game", mode=mode, frames=4)
            if not g:
                continue
            pos = icon_position(c, g, icon)
            if pos:
                c.send(g, f"tap icon {icon} ({family})", pos)
    c.explore("main", maker(c, "game"), modes=("keyboard", "touch"), depth=1, max_states=10, max_steps=40)
    c.fuzz("main", maker(c, "game"), steps=30)


def icon_position(c, game, index):
    """A point inside the main menu's icon *index*."""
    menu = game.scene.menu
    w, h = c.env.w, c.env.h
    for y in range(0, h, 3):
        for x in range(0, w, 3):
            if menu.get_menu_index_at((x, y)) == index:
                return (x + 2, y + 2)
    return None


# ................................................................ status
def stat_prep(c, pet, name):
    """Set the values the status board branches on."""
    if name == "full":
        pet.hunger = pet.strength = 4
        pet.effort = 16
        pet.reliability = 31
        pet.connect_points = 99
        pet.condition_hearts = 4
        pet.level, pet.experience = 10, 9999
        pet.trophies, pet.vital_values = 99, 9999
        pet.win, pet.battles = 7, 10
        pet.totalWin, pet.totalBattles = 70, 100
        pet.mistakes = 9
        pet.sleep_disturbances, pet.overfeed = 3, 2
        pet.injury_total, pet.sick_total = 3, 2
        pet.virus = 12
        pet.dna = ["Dragon", "Dragon", "Holy"]
    elif name == "zero":
        pet.hunger = pet.strength = 0
        pet.effort = 0
        pet.reliability = 0
        pet.connect_points = 0
        pet.condition_hearts = 0
        pet.level, pet.experience = 1, 0
        pet.win, pet.battles = 0, 0
        pet.totalWin, pet.totalBattles = 0, 0
        pet.mistakes = 0
    elif name == "sick":
        pet.sick, pet.sick_total = 2, 1
    elif name == "injured":
        pet.injury, pet.injury_total = 2, 1
    elif name == "flags":
        pet.edited, pet.special, pet.shiny, pet.shook, pet.traited = True, True, True, True, True
        pet.gcell_fragment = True
    elif name == "dead":
        pet._die()
    elif name == "asleep":
        set_bedtime(pet)
        pet.set_state("nap", force=True)


@section("status")
def s_status(c):
    from ui import status_fields
    mods = module_names(c)
    stages = (0, 1, 3, 5) if not c.quick else (3,)
    for module in mods:
        stage_list = sorted({m.get("stage", 0) for m in roster(c, module)})
        for stage in stages:
            if not any(abs(s - stage) == 0 for s in stage_list):
                continue
            def prep(m=module, st=stage):
                set_party(c, [make_pet(c, m, st)])
            state = f"{module} stage {stage}"
            c.scene(state, "status", prep, frames=8)
            # the sheet by itself, for what the board may not reach
            try:
                sheet = status_fields.sheet(c.gg.pet_list[0])
                status_fields.columns(sheet)
            except Exception as exc:
                c.fail_exc(state + " (fields)", exc)
        top = max(stage_list)

        def prep_top(m=module, st=top):
            set_party(c, [make_pet(c, m, st)])
        c.scene(f"{module} stage {top} (highest)", "status", prep_top, frames=6)

    variations = ("full", "zero", "sick", "injured", "flags", "dead", "asleep")
    for module in (mods if not c.quick else mods[:6]):
        for name in variations:
            def prep(m=module, n=name):
                pet = make_pet(c, m, 4)
                set_party(c, [pet])
                stat_prep(c, pet, n)
            c.scene(f"{module} {name}", "status", prep, frames=6)

    # Every Digimon form's name and stats fit, a sample of each module
    if not c.quick:
        for module in mods:
            rows = roster(c, module)
            for i in range(0, len(rows), max(1, len(rows) // 6)):
                def prep(m=module, r=rows[i]):
                    from models.game_pet import GamePet
                    pet = GamePet(dict(r, module=m))
                    pet.hunger = pet.strength = 4
                    set_party(c, [pet])
                c.scene(f"{module} roster sample", "status", prep, frames=3)

    # The party strip and stepping through it
    def party():
        set_party(c, [make_pet(c, m, 3) for m in mods[:8]])

    game = c.scene("party of 8", "status", party)
    if game:
        c.send(game, "party of 8: stepping", "RIGHT", "RIGHT", "LEFT", "DOWN", "UP", "A", "B")
    game = c.scene("every row read", "status", party)
    if game:
        c.send(game, "every row read", "DOWN", "DOWN", "DOWN", "RIGHT", "DOWN", "A", "A", "B")

    # Jogress
    pair = jogress_pair(c)
    if pair:
        def with_partner():
            from models.game_pet import GamePet
            module, a, b = pair
            pets = [GamePet(dict(a, module=module)), GamePet(dict(b, module=module))]
            for pet in pets:
                pet.effort = 16
                pet.hunger = pet.strength = 4
                pet.dp = pet.energy or 0
            set_party(c, pets)
        game = c.scene("jogress: with a partner", "status", with_partner)
        if game:
            c.visit("jogress: with a partner", game, 6)
            button = game.scene.jog_button
            if button is None:
                c.fail("stuck", "jogress: the view", "the Status scene has no JOGRESS button", sig="no button")
            else:
                try:
                    with quiet():
                        button.activate()
                    c.visit("jogress: the view", game, 16)
                    c.reached("jogress: the view", game.scene.flow is not None, "the jogress view")
                    c.send(game, "jogress: the view", "RIGHT", "LEFT")
                    c.send(game, "jogress: merged", "A")
                    c.visit("jogress: merged", game, 90)
                except (Exception, SystemExit) as exc:
                    c.fail_exc("jogress: the view", exc)
    else:
        c.skip("jogress with a partner", "no module has a jogress pair in its roster")

    def no_partner():
        set_party(c, [make_pet(c, "DMC", 4)])

    game = c.scene("jogress: no partner", "status", no_partner)
    if game:
        c.send(game, "jogress: no partner", "UP", "A", "B")
    c.explore("status", maker(c, "status", party), modes=("keyboard", "touch", "mouse"), depth=2,
              max_states=12, max_steps=30)
    c.fuzz("status", maker(c, "status", party), steps=20)


def jogress_pair(c):
    """(module, first record, second record): a jogress route between two
    Digimon of a module, as the routes name them."""
    from utils.jogress_utils import find_route, is_jogress
    from models.game_pet import GamePet
    for module in module_names(c):
        rows = roster(c, module)
        for row in rows:
            if row.get("stage", 0) < 3:
                continue
            for route in row.get("evolve") or []:
                if not (isinstance(route, dict) and is_jogress(route) and route.get("jogress_name")):
                    continue
                other = next((m for m in rows if m.get("name") == route["jogress_name"]
                              and m.get("version") == route.get("jogress_version", m.get("version"))), None)
                if other is None:
                    continue
                first, second = GamePet(dict(row, module=module)), GamePet(dict(other, module=module))
                if find_route(first, second) or find_route(second, first):
                    return module, row, other
    return None


# ................................................................ inventory, sleep, healing
@section("inventory")
def s_inventory(c):
    gg = c.gg
    c.scene("default", "feeding")
    from scenes.scene_inventory import SceneInventory
    filters = [f[0] for f in SceneInventory.FILTERS]

    def stocked():
        grant_all_items(c)

    def empty():
        clear_items(c)

    for prep_name, prep in (("default", None), ("stocked", stocked), ("empty", empty)):
        for key in filters:
            def p(pp=prep, k=key):
                if pp:
                    pp()
            game = c.scene(f"{prep_name} filter {key}", "feeding", p)
            if game and game.scene.item_list:
                try:
                    with quiet():
                        game.scene.item_list.set_filter(key) if hasattr(game.scene.item_list, "set_filter") \
                            else game.scene._on_filter(key)
                    c.visit(f"{prep_name} filter {key}", game)
                except (Exception, SystemExit) as exc:
                    c.fail_exc(f"{prep_name} filter {key}", exc)
    # Items of every module, used on a Digimon of that module
    from utils.module_utils import get_module
    mods = [m for m in module_names(c) if module_items(get_module(m))]
    for module in (mods if not c.quick else mods[:5]):
        def prep(m=module):
            set_party(c, [make_pet(c, m, 3), make_pet(c, "DMC", 3)])
            grant_all_items(c, m)
        state = f"{module} items"
        game = c.scene(state, "feeding", prep)
        if game:
            c.send(game, state, "DOWN", "A")
            c.visit(state, game, 15)
    # Pick mode: an item, two Digimon of its module that could take it
    def picking():
        set_party(c, [make_pet(c, "IC", 3, pick=0), make_pet(c, "IC", 3, pick=1)])
        grant_all_items(c, "IC")

    game = c.scene("pick mode", "feeding", picking)
    if game and game.scene.item_list:
        scene = game.scene
        items = [i for i in (getattr(scene.item_list, "all_items", None) or scene.item_list.items)
                 if getattr(i, "quantity", -1) > 0]
        c.reached("pick mode", items, "the module's items in the list")
        if items:
            try:
                with quiet():
                    scene._start_pick(items[0], list(gg.pet_list))
                c.reached("pick mode", scene.picking_item is not None, "pick mode open")
                c.visit("pick mode", game)
                c.send(game, "pick mode", "RIGHT", "LEFT", "B")
                c.reached("pick mode: left", scene.picking_item is None, "B left pick mode")
                with quiet():
                    scene._start_pick(items[0], list(gg.pet_list))
                c.send(game, "pick mode: chosen", "A")
            except (Exception, SystemExit) as exc:
                c.fail_exc("pick mode", exc)
    for state, prep in (("dead pet", lambda: gg.pet_list[0]._die()), ("no pets", lambda: set_party(c, [])),
                        ("egg", lambda: set_party(c, [make_pet(c, "DMC", 0)]))):
        c.scene(state, "feeding", prep)
    c.explore("inventory", maker(c, "feeding", stocked), modes=("keyboard", "touch", "mouse"), depth=2,
              max_states=14, max_steps=40)
    c.fuzz("inventory", maker(c, "feeding", stocked), steps=25)


def module_items(module):
    items = getattr(module, "items", None) or []
    return list(items.values()) if isinstance(items, dict) else list(items)


def grant_all_items(c, module=None):
    """Some of every item of *module* (or of the first few), as the inventory stores them."""
    from utils.module_utils import get_module
    names = [module] if module else [n for n in module_names(c) if module_items(get_module(n))][:6]
    for name in names:
        for item in module_items(get_module(name))[:60]:
            ident = getattr(item, "id", None)
            if ident is not None:
                c.gg.inventory[ident] = max(c.gg.inventory.get(ident, 0), 3)


def clear_items(c):
    c.gg.inventory.clear()


@section("sleep")
def s_sleep(c):
    from utils.module_utils import get_module
    gg = c.gg
    import scenes.scene_sleep as sleep_scene
    real_is_day = sleep_scene.is_day
    for day in (True, False):
        sleep_scene.is_day = lambda now=None, d=day: d
        word = "day" if day else "night"
        game = c.scene(f"{word}", "sleepmenu", frames=20)
        if game:
            c.send(game, f"{word}: switch", "A")
            c.send(game, f"{word}: switch back", "A")

        def bedtime():
            for pet in gg.pet_list:
                set_bedtime(pet)
        game = c.scene(f"{word} at bedtime", "sleepmenu", bedtime, frames=12)
        if game:
            c.send(game, f"{word} at bedtime: lights off", "A")

        def asleep():
            bedtime()
            for pet in gg.pet_list:
                pet.set_state("nap", force=True)
        game = c.scene(f"{word} asleep", "sleepmenu", asleep, frames=12)
        if game:
            c.send(game, f"{word} asleep: lights on", "A")
    sleep_scene.is_day = real_is_day
    # Each device sleep rule, with the lights both ways, in and out of the window
    rules = {}
    for name in module_names(c):
        rules.setdefault(getattr(get_module(name), "sleep_rule", None), name)
    for rule, module in rules.items():
        for window in (True, False):
            for off in (False, True):
                def prep(m=module, w=window, o=off):
                    pet = make_pet(c, m, 3)
                    set_party(c, [pet, make_pet(c, m, 3, pick=1)])
                    for p in gg.pet_list:
                        set_bedtime(p, w)
                        p.lights_off = o
                state = f"rule {rule} ({module}) {'bedtime' if window else 'awake'} {'off' if off else 'on'}"
                game = c.scene(state, "sleepmenu", prep)
                if game:
                    c.send(game, state + ": switch", "A")
    # Every module's lights: the outcome each would show
    for module in (module_names(c) if not c.quick else module_names(c)[:5]):
        def prep(m=module):
            set_party(c, [make_pet(c, m, 3)])
        game = c.scene(f"{module} lights", "sleepmenu", prep, frames=6)
        if game:
            c.send(game, f"{module} lights", "A")
    # Settings' fixed bedtime, an egg, the dead, nobody
    for state, prep in (("fixed bedtime", lambda: (setattr(gg.configuration, "global_sleep_time", "21:00"),
                                                   setattr(gg.configuration, "global_wake_time", "07:00"))),
                        ("egg", lambda: set_party(c, [make_pet(c, "DMC", 0)])),
                        ("dead", lambda: gg.pet_list[0]._die()),
                        ("no pets", lambda: set_party(c, []))):
        game = c.scene(state, "sleepmenu", prep)
        if game:
            c.send(game, state, "A", "SELECT", "SELECT")
    c.explore("sleep", maker(c, "sleepmenu"), modes=("keyboard", "touch", "mouse"), depth=2, max_states=8, max_steps=25)
    c.fuzz("sleep", maker(c, "sleepmenu"), steps=20)


@section("healing")
def s_healing(c):
    gg = c.gg

    def ail(kinds, doses=2):
        def prep():
            pets = gg.pet_list
            for i, kind in enumerate(kinds):
                if kind:
                    setattr(pets[i % len(pets)], kind, doses)
                    setattr(pets[i % len(pets)], kind + "_total", 1)
        return prep

    cases = {"none": ail(()), "sick": ail(("sick",)), "injured": ail(("injury",)), "both, two pets": ail(("sick", "injury")),
             "both, one pet": lambda: (setattr(gg.pet_list[0], "sick", 2), setattr(gg.pet_list[0], "injury", 2)),
             "one dose": ail(("sick",), doses=1), "many doses": ail(("sick", "injury"), doses=5),
             "all sick": lambda: [setattr(p, "sick", 2) for p in gg.pet_list]}
    for name, prep in cases.items():
        for family, mode in (("keyboard", c.rg.KEYBOARD_MODE), ("mouse", c.rg.MOUSE_MODE), ("touch", c.rg.TOUCH_MODE)):
            c.scene(f"{name} ({family})", "healing", prep, mode=mode)
        game = c.scene(f"{name} dose", "healing", prep, frames=6)
        if game:
            c.send(game, f"{name} dose", "A")
            c.visit(f"{name} dose", game, 45)
        game = c.scene(f"{name} sideways", "healing", prep, frames=6)
        if game:
            c.send(game, f"{name} sideways", "RIGHT", "A", "LEFT", "A")
            c.visit(f"{name} sideways", game, 45)
        game = c.scene(f"{name} leave", "healing", prep, frames=6)
        if game:
            c.send(game, f"{name} leave", "B")
    mods = module_names(c)
    for module in (mods if not c.quick else mods[:4]):
        def prep(m=module):
            pet = make_pet(c, m, 3)
            set_party(c, [pet])
            pet.sick, pet.injury = 1, 1
        game = c.scene(f"{module} both", "healing", prep, frames=6)
        if game:
            c.send(game, f"{module} both", "A")
            c.visit(f"{module} both", game, 30)
    c.scene("egg in the party", "healing", lambda: (set_party(c, [make_pet(c, "DMC", 0), make_pet(c, "DMC", 3)]),
                                                     setattr(gg.pet_list[1], "sick", 2)))
    c.explore("healing", maker(c, "healing", cases["both, two pets"]), modes=("keyboard", "touch", "mouse"),
              depth=2, max_states=8, max_steps=20)
    c.fuzz("healing", maker(c, "healing", cases["both, two pets"]), steps=15)


# ................................................................ training
@section("training")
def s_training(c):
    from training.training_modes import BONUS_MODES, TRAINING_MODES
    gg, rg = c.gg, c.rg
    keys = list(TRAINING_MODES) + list(BONUS_MODES)

    def owned():
        """Own the shop-sold minigames as well, so each tile opens."""
        for key in keys:
            spec = TRAINING_MODES.get(key) or BONUS_MODES.get(key)
            gameplay = spec.get("gameplay_id") or spec.get("shop_id")
            if gameplay and hasattr(gg, "unlocks") and isinstance(gg.unlocks, dict):
                gg.unlocks.setdefault("gameplay", [])
        for pet in gg.pet_list:
            pet.hunger = pet.strength = 4

    c.scene("menu", "training", owned)
    from training.training_modes import module_trains
    from utils.module_utils import get_module

    def module_for(key):
        """A module whose Digimon may play *key*: its own, else DMC; a bonus
        game's own (the iC's, Study's DinoKun: training_modes.bonus_home)."""
        if key in BONUS_MODES:
            from training.training_modes import bonus_home
            installed = {name: c.rg.game_modules[name] for name in module_names(c)}
            return bonus_home(BONUS_MODES[key], installed) or "IC"
        spec = TRAINING_MODES[key]
        for name in module_names(c):
            if module_trains(spec, name, get_module(name)) and make_pet(c, name, 3).can_train():
                return name
        return "DMC"

    for key in keys:
        module = module_for(key)

        def prep(m=module):
            owned()
            set_party(c, [make_pet(c, m, 3), make_pet(c, m, 3, pick=1)])
            for p in gg.pet_list:
                p.hunger = p.strength = 4
            rg.selected_pets = list(gg.pet_list)

        state = f"tile {key}"
        game = c.scene(state, "training", prep, frames=6)
        if game is None:
            continue
        scene = game.scene
        try:
            with quiet():
                index = next((i for i, card in enumerate(scene.grid.cards) if card.key == key), None)
                if index is None:
                    c.skip(state, f"not on the grid for a {module} party")
                    continue
                scene.grid.go_to(index)
            c.visit(state, game, 4)
            with quiet():
                started = scene.start_training(key)
            if not started:
                c.skip(state, f"refused for a {module} party: {scene.description_bar.text if scene.description_bar else ''}")
                continue
        except (Exception, SystemExit) as exc:
            c.fail_exc(state, exc)
            continue
        c.visit(f"{state} playing", game, 30)
        c.send(game, f"{state} playing", "A", "A", "A", "UP", "DOWN")
        c.visit(f"{state} playing", game, 60)
        # A run left to the end, with presses (bounded)
        for _ in range(24):
            if type(game.scene).__name__ != "SceneTraining" or game.scene.mode is None:
                break
            c.send(game, f"{state} playing", "A")
            if not c.visit(f"{state} playing", game, 20):
                break
        if type(game.scene).__name__ == "SceneTraining" and game.scene.mode is not None:
            c.send(game, f"{state} left", "B")
            c.visit(f"{state} left", game, 45)
        # Leave at once
        game = c.scene(f"{state} left at once", "training", prep, frames=4)
        if game and game.scene.grid:
            try:
                with quiet():
                    started = game.scene.select_training(key)
                if started:
                    c.visit(f"{state} left at once", game, 45)
                    c.send(game, f"{state} left at once", "B")
                    c.visit(f"{state} left at once", game, 30)
            except (Exception, SystemExit) as exc:
                c.fail_exc(f"{state} left at once", exc)

    # LOOP
    for key in ("dummy",):
        game = c.scene("loop", "training", owned)
        if game:
            scene = game.scene
            try:
                with quiet():
                    scene.toggle_loop()
                c.visit("loop on", game)
                with quiet():
                    scene.select_training(key)
                for _ in range(40):
                    if game.scene.mode is None:
                        break
                    c.send(game, "loop running", "A")
                with quiet():
                    type(scene)._loop = False
            except (Exception, SystemExit) as exc:
                c.fail_exc("loop", exc)
            type(scene)._loop = False
    # Pages and refusals
    game = c.scene("pages", "training", owned)
    if game:
        c.send(game, "pages", "R", "R", "L", "SELECT", "SELECT", "SELECT")

    def nobody():
        for pet in gg.pet_list:
            pet.hunger = 0
            pet.strength = 0
            pet.dp = 0
            pet.energy = 0
    game = c.scene("no one can train", "training", nobody)
    if game:
        c.send(game, "no one can train", "A")
    c.explore("training", maker(c, "training", owned), modes=("keyboard", "touch", "mouse"), depth=2, max_states=12,
              max_steps=30)
    c.fuzz("training", maker(c, "training", owned), steps=25)


# ................................................................ evolution cutscene
@section("evolution")
def s_evolution(c):
    from ui.evolution import demo as evolution_demo
    from ui.evolution import demo_show
    from ui.evolution.cutscene import TIERS
    from utils import evolution_shows
    rg = c.rg
    count = len(evolution_demo.PLAYLIST)
    for index in range(count):
        kind, module, first, second = evolution_demo.PLAYLIST[index][:4]
        style = evolution_demo.PLAYLIST[index][5]
        state = f"{index:02d} {kind} {module} {style or 'plain'}"

        def prep(i=index):
            rg.evolution_shows = [demo_show(i)]

        game = c.scene(state + " start", "evolution", prep, frames=30)
        if game is None:
            continue
        if not c.quick:
            c.visit(state + " middle", game, 90)
        if game.scene.cutscene is not None:
            c.send(game, state + " skipped to the card", "A")
            c.visit(state + " card", game, 45)
    # Each tier, real records through the queue (what timer evolutions play)
    for tier in sorted(TIERS):
        def prep(t=tier):
            record = evolution_shows.record("evolution", "DMC", "Koromon", "Agumon", t + 2)
            rg.evolution_shows = [record]

        state = f"tier {tier} record"
        game = c.scene(state, "evolution", prep, frames=30)
        if game:
            c.visit(state, game, 60)
            c.send(game, state, "A", "A")
            c.until(state, game, lambda: type(game.scene).__name__ == "SceneMainGame", 240, step=10)
    # Records with what a real show needs: item, jogress, DigiXros
    for state, record in (
            ("record: item", dict(evolution_shows.record("item", "DMC", "Agumon", "Greymon", 4, item="Protein"))),
            ("record: jogress", dict(evolution_shows.record("jogress", "DMC", "Agumon", "Greymon", 4,
                                                            partner=dict(name="Gabumon", module="DMC", stage=3)))),
            ("record: unknown Digimon", dict(evolution_shows.record("evolution", "DMC", "NotADigimon", "Neither", 4)))):
        def prep(r=record):
            rg.evolution_shows = [r]
        game = c.scene(state, "evolution", prep, frames=30)
        if game:
            c.send(game, state, "A", "A")
    # Several in a row; none; the demo's keys
    c.scene("two in a row", "evolution", lambda: setattr(rg, "evolution_shows", [demo_show(1), demo_show(2)]), frames=30)
    c.scene("none queued", "evolution", lambda: setattr(rg, "evolution_shows", []), frames=6)
    game = c.scene("demo keys", "evolution", lambda: setattr(rg, "evolution_shows", [demo_show(0)]), frames=6)
    if game:
        c.send(game, "demo keys", "RIGHT", "LEFT", "DOWN", "UP", "B")
    evolution_demo.song = None
    c.fuzz("evolution", maker(c, "evolution", lambda: setattr(rg, "evolution_shows", [demo_show(3)])), steps=10)


# ................................................................ egg selection
@section("egg")
def s_egg(c):
    from ui.components import egg_board
    rg = c.rg

    def no_pets():
        set_party(c, [])

    c.scene("first pet", "egg", no_pets)
    game = c.scene("with a party", "egg", lambda: set_party(c, [make_pet(c, "DMC", 3)]))
    if game is None:
        return
    board = game.scene.board
    cats = list(range(len(board.cats)))
    for cat in cats:
        names = list(board.cats[cat])
        if not names:
            c.skip(f"category {egg_board.CATS[cat][0]}", "no module in this category here")
            continue

        def open_cat(i=cat):
            set_party(c, [make_pet(c, "DMC", 3)])

        state = f"category {egg_board.CATS[cat][0]}"
        g = c.scene(state, "egg", open_cat)
        if g:
            with quiet():
                g.scene.board.set_cat(cat)
            c.visit(state, g)
            c.send(g, state, "DOWN", "RIGHT", "LEFT")
        for name in names:
            mstate = f"page {name}"
            g = c.scene(mstate, "egg", open_cat)
            if not g:
                continue
            try:
                with quiet():
                    g.scene.board.set_cat(cat, sound=False)
                    g.scene.board.open(name, sound=False)
                c.visit(mstate, g, 15)
                c.send(g, mstate, "DOWN", "DOWN", "RIGHT", "DOWN", "UP")
                c.send(g, mstate, "B")
                with quiet():
                    g.scene.board.open(name, sound=False)
                c.visit(mstate, g, 4)
                c.send(g, mstate + ": hatch", "DOWN", "A", "A")
                c.visit(mstate + ": hatch", g, 40)
            except (Exception, SystemExit) as exc:
                c.fail_exc(mstate, exc)
    for key in ("L", "R"):
        g = c.scene(f"turn {key}", "egg", lambda: set_party(c, [make_pet(c, "DMC", 3)]))
        if g:
            c.send(g, f"turn {key}", key, key)
    g = c.scene("random", "egg", lambda: set_party(c, [make_pet(c, "DMC", 3)]))
    if g:
        try:
            with quiet():
                g.scene.on_random()
            c.visit("random", g, 60)
        except (Exception, SystemExit) as exc:
            c.fail_exc("random", exc)
    g = c.scene("exit refused, no Digimon yet", "egg", no_pets)
    if g:
        c.send(g, "exit refused, no Digimon yet", "B", "B")
    # A notice: no module has an egg
    real_modules = dict(rg.game_modules)
    try:
        def none():
            set_party(c, [])
            rg.game_modules.clear()
        c.scene("no modules", "egg", none, frames=8)
    finally:
        rg.game_modules.clear()
        rg.game_modules.update(real_modules)
    for family, mode in (("mouse", rg.MOUSE_MODE), ("touch", rg.TOUCH_MODE)):
        c.scene(f"entered by {family}", "egg", lambda: set_party(c, [make_pet(c, "DMC", 3)]), mode=mode)
    prep = lambda: set_party(c, [make_pet(c, "DMC", 3)])
    c.explore("egg", maker(c, "egg", prep), modes=("keyboard", "touch", "mouse"), depth=2, max_states=12, max_steps=30)
    c.fuzz("egg", maker(c, "egg", prep), steps=25)


# ................................................................ debug scene, tutorial
@section("debug")
def s_debug(c):
    game = c.scene("first page", "debug")
    if game is None:
        return
    scene = game.scene
    pages = max(1, len(getattr(scene, "pages", []) or [])) if hasattr(scene, "pages") else 6
    for i in range(pages + 1):
        c.send(game, f"page {i}", "RIGHT")
    game = c.scene("every option", "debug")
    if game:
        c.send(game, "every option", "DOWN", "DOWN", "A", "DOWN", "A", "RIGHT", "A", "LEFT", "B")
    c.explore("debug", maker(c, "debug"), modes=("keyboard", "touch", "mouse"), depth=2, max_states=20, max_steps=60)
    c.fuzz("debug", maker(c, "debug"), steps=25)


@section("tutorial")
def s_tutorial(c):
    import tutorial_crawl
    from harness import Env
    families = ("keyboard", "mouse", "touch") if c.res == "240x240" and not c.quick else ("keyboard",)
    c.disarm()
    for family in families:
        state = f"replay ({family})"
        c.rec.where = f"{c.section}:{state}"
        faulthandler.dump_traceback_later(180, exit=True)
        try:
            player = tutorial_crawl.Player(c.env, family, "replay", "play")
            player.start()
            player.play()
            player.check_end()
        except (Exception, SystemExit) as exc:
            c.fail_exc(state, exc)
            continue
        finally:
            faulthandler.cancel_dump_traceback_later()
        c.visits[state] += getattr(player, "frame", 0)
        c.scenes["SceneTutorial"] += 1
        record_player(c, player, state)
    if c.res == "240x240" and not c.quick:
        # A first run, with no pets (a first-run tutorial ends in egg selection)
        real_env = c.env
        try:
            c.env = Env(c.res, fixture="empty", press_wait=True)
            for family in ("keyboard", "touch"):
                state = f"first run ({family})"
                faulthandler.dump_traceback_later(180, exit=True)
                try:
                    player = tutorial_crawl.Player(c.env, family, "first", "play")
                    player.start()
                    player.play()
                    player.check_end()
                except (Exception, SystemExit) as exc:
                    c.fail_exc(state, exc)
                    continue
                finally:
                    faulthandler.cancel_dump_traceback_later()
                c.visits[state] += getattr(player, "frame", 0)
                record_player(c, player, state)
        finally:
            c.env = real_env


def record_player(c, player, state):
    import tutorial_crawl
    for f in player.findings:
        if f["kind"] not in tutorial_crawl.FAIL_KINDS and f["kind"] != "logged":
            continue
        kind = "crash" if f["kind"] == "crash" else ("logged" if f["kind"] == "logged" else "stuck")
        c.fail(kind, state, f"{f.get('step')}: {f.get('detail')}", sig=f"{f.get('step')} {f.get('kind')}")


# ................................................................ the Battle scene
def battle_flow():
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "game", "battle"))
    import battle_flow as bf
    return bf


def battle_party(c, module, count=1, stage=3):
    bf = battle_flow()
    pets = []
    for i in range(count):
        try:
            pets.append(bf.ensure_battle_record(bf.battle_pet(module, stage=stage, skip=[p.name for p in pets])))
        except AssertionError:
            if pets:
                pets.append(bf.ensure_battle_record(bf.battle_pet(module, stage=stage)))
    for pet in pets:
        pet.load_sprite()
    bf.set_party(c.env, pets)
    return pets


def battle_game(c, state, prep=None, mode=None, frames=6):
    """The Battle scene on its menu, with the tabs' memory forgotten."""
    from scenes.battle_views.battle_tabs_view import BattleTabsView

    def full_prep():
        BattleTabsView._tab, BattleTabsView._focus = "adventure", {}
        if prep:
            prep()
    return c.scene(state, "battle", full_prep, frames=frames, mode=mode)


def open_view(c, state, name, prep=None, frames=VISIT_FRAMES, mode=None, **kwargs):
    """The Battle scene on view *name*; *kwargs* may be callables of no argument."""
    game = battle_game(c, state, prep, mode=mode)
    if game is None:
        return None
    try:
        with quiet():
            game.scene._change_view(name, **{k: v() if callable(v) else v for k, v in kwargs.items()})
    except (Exception, SystemExit) as exc:
        c.fail_exc(state, exc, f"opening {name}: ")
        return None
    return game if c.visit(state, game, frames) else None


@section("battle")
def s_battle(c):
    from scenes.scene_battle import SceneBattle
    from scenes.battle_views.battle_tabs_view import TABS
    gg = c.gg
    for key, _label in TABS:
        for family, mode in (("keyboard", c.rg.KEYBOARD_MODE), ("mouse", c.rg.MOUSE_MODE), ("touch", c.rg.TOUCH_MODE)):
            game = battle_game(c, f"tab {key} ({family})", mode=mode)
            if game:
                try:
                    with quiet():
                        game.scene.current_view.turn_to(key)
                    c.visit(f"tab {key} ({family})", game, 16)
                except (Exception, SystemExit) as exc:
                    c.fail_exc(f"tab {key} ({family})", exc)
    # Every tile of every tab, opened
    for key, _label in TABS:
        game = battle_game(c, f"tiles of {key}")
        if game is None:
            continue
        with quiet():
            game.scene.current_view.turn_to(key)
        cards = [card.key for card in game.scene.current_view.grid.cards]
        for card in cards:
            state = f"tile {card}"
            game = battle_game(c, state)
            if game is None:
                continue
            try:
                view = game.scene.current_view
                with quiet():
                    view.turn_to(key)
                c.visit(state, game, 4)
                if view.show_card(card):
                    rect = view.card_rect(card)
                    if rect is not None:
                        c.send(game, state, tuple(rect.center))
                        c.visit(state, game, 20)
            except (Exception, SystemExit) as exc:
                c.fail_exc(state, exc)

    # Every view by its own arguments (no server: the arena's are in `arena`)
    def two():
        battle_party(c, "DMC", 2)

    def pets():
        return list(gg.pet_list)

    views = {
        "local": {}, "dcom": {}, "wificom": {}, "wifi": {}, "discord": {},
        "event": {"module_name": "TWIN"}, "event_communication": {"module_name": "TWIN"},
        "link_dialog": {"is_online_mode": True, "return_view": "discord"},
        "dcom_link": {"selected_pets": pets, "battle_format": "DMC", "port": "COM9"},
        "wificom_online": {"selected_pets": pets, "battle_format": "DMC"},
        "battle_confirm": {"connection_mode": "wifi"},
        "jogress": {}, "armor": {},
        "xros": {"selected_pets": pets, "next_view": "main_menu"},
        "event_link": {"selected_pets": pets, "event_module": "TWIN"},
    }
    for name, kwargs in views.items():
        game = open_view(c, f"view {name}", name, two, **kwargs)
        if game:
            c.send(game, f"view {name}", "DOWN", "RIGHT", "UP", "B")
    # The REPLACED names land on their reworked views
    for name in SceneBattle.REPLACED:
        open_view(c, f"replaced {name}", name, two)
    # Versus: each DigiROM line, the battle started
    from battle.sim import protocol_constants

    def versus(line):
        return dict(pet1=lambda: gg.pet_list[1], pet2=lambda: gg.pet_list[0],
                    protocol=protocol_constants.versus_protocol(line), battle_format=line)

    lines = ("DMC", "PEN20", "DMX", "VB", "TWIN") if c.quick else (
        "DMC", "PENC", "PEN20", "DM20", "DMX", "DMOG", "DMH", "DMM", "VB", "TWIN", "IC", "OMNIPET")
    for line in lines:
        try:
            game = open_view(c, f"versus {line}", "versus_battle", two, frames=60, **versus(line))
        except (Exception, SystemExit) as exc:
            c.fail_exc(f"versus {line}", exc)
            continue
        if game:
            c.send(game, f"versus {line}", "A", "A", "A")
            c.visit(f"versus {line}", game, 90)
    c.explore("battle menu", lambda mode: battle_maker(c, mode), modes=("keyboard", "touch", "mouse"),
              depth=2, max_states=18, max_steps=50)
    c.fuzz("battle", lambda mode: battle_maker(c, mode), steps=30)


def battle_maker(c, mode):
    from scenes.battle_views.battle_tabs_view import BattleTabsView
    c.reset(mode)
    BattleTabsView._tab, BattleTabsView._focus = "adventure", {}
    game = c.env.game("battle")
    c.env.frames(game, 3)
    return game


# ................................................................ adventure
def adventure_open(c, module, mode=None, prepare=None, journey=None):
    """The module's adventure screen, a fighter of it in the party."""
    from scenes.battle_views.adventure_trail_view import AdventureTrailView
    from scenes.battle_views.battle_tabs_view import BattleTabsView
    from utils.module_utils import get_module

    def prep():
        battle_party(c, module)
        c.gg.battle_effects.clear()
        if prepare:
            prepare()
        AdventureTrailView._boards, AdventureTrailView._picked, AdventureTrailView._journeys = set(), {}, {}
        BattleTabsView._tab, BattleTabsView._focus = "adventure", {}

    game = c.scene(f"{module} menu", "battle", prep, frames=4, mode=mode)
    if game is None:
        return None
    with quiet():
        game.scene._change_view("adventure", module=get_module(module), **({"journey": journey} if journey else {}))
    return game


def play_fight(c, state, game, win, max_frames=9000):
    """Watch the battle to its result screen, charging, the outcome settled."""
    bf = battle_flow()
    encounter = None
    last = None
    seen = set()
    for frame in range(max_frames):
        scene = game.scene
        if type(scene).__name__ != "SceneBattle" or scene.current_view_name != "adventure_battle":
            return seen
        view = scene.current_view
        current = getattr(view, "battle_encounter", None)
        if current is not None and current is not encounter:
            encounter, last = current, None
        if encounter is not None:
            phase = encounter.phase
            if phase != last:
                seen.add(phase)
                if phase == "charge":
                    bf.force_outcome(encounter, win)
                last = phase
            if phase == "result":
                c.visit(state + " result", game, 20)
                return seen
            if phase == "charge" and frame % bf.PRESS_EVERY == 0:
                try:
                    c.env.press(game, bf.CHARGE_PRESS.get(getattr(encounter.module, "battle_minigame", ""), "A"))
                except (Exception, SystemExit) as exc:
                    c.fail_exc(state, exc, "charging: ")
                    return seen
            if getattr(view, "_prompt", None) is not None and frame % 20 == 0:
                try:
                    c.env.press(game, "A")
                except (Exception, SystemExit) as exc:
                    c.fail_exc(state, exc, "at a prompt: ")
                    return seen
        if not c.visit(state, game, 1, paint=frame % 40 == 0):
            return seen
    c.fail("stuck", state, f"the fight did not reach its result in {max_frames} frames "
                           f"(phases {sorted(map(str, seen))})", sig="no result")
    return seen


@section("adventure")
def s_adventure(c):
    from utils.module_utils import get_module
    mods = [m for m in module_names(c) if get_module(m).journeys_of("adventure")]
    for module in mods:
        try:
            battle_party(c, module)
        except Exception as exc:
            c.skip(f"{module}", f"no stage-3 fighter: {exc}")
            continue
        state = f"{module} screen"
        game = adventure_open(c, module)
        if game is None or game.scene.current_view_name != "adventure":
            c.skip(state, "no adventure view opened")
            continue
        c.visit(state, game, 20)
        view = game.scene.current_view
        if view.picking:
            state_list = f"{module} journey list"
            c.visit(state_list, game, 10)
            c.send(game, state_list, "RIGHT", "LEFT", "DOWN", "UP")
            c.send(game, state_list, "A")
            c.visit(state_list + ": in", game, 30)
            view = game.scene.current_view
        if game.scene.current_view_name != "adventure" or view.picking:
            continue
        for key, action in (("board", view.toggle_view), ("items", view.open_items)):
            try:
                with quiet():
                    action()
                c.visit(f"{module} {key}", game, 14)
                c.send(game, f"{module} {key}", "DOWN", "RIGHT", "LEFT", "UP")
                if key == "items":
                    with quiet():
                        view.close_items()
                    c.visit(f"{module} items closed", game, 8)
                else:
                    with quiet():
                        view.toggle_view()
            except (Exception, SystemExit) as exc:
                c.fail_exc(f"{module} {key}", exc)
        # A reached area, and the items in hand
        def stocked():
            grant_all_items(c, module)

        game = adventure_open(c, module, prepare=stocked)
        if game:
            view = game.scene.current_view
            if view.picking:
                c.send(game, f"{module} stocked", "A")
                view = game.scene.current_view
            if game.scene.current_view_name == "adventure" and not view.picking:
                try:
                    with quiet():
                        view.open_items()
                    c.visit(f"{module} items drawer", game, 12)
                    c.send(game, f"{module} items drawer", "DOWN", "A", "B")
                except (Exception, SystemExit) as exc:
                    c.fail_exc(f"{module} items drawer", exc)
        # A fight, won and lost (the 480 and 320 passes fight one of them)
        outcomes = (True, False) if c.res == "240x240" or c.quick else (sum(map(ord, module)) % 2 == 0,)
        for win in outcomes:
            word = "win" if win else "lose"
            state = f"{module} fight {word}"
            game = adventure_open(c, module)
            if game is None:
                continue
            view = game.scene.current_view
            if view.picking:
                c.send(game, state, "A")
                view = game.scene.current_view
            if game.scene.current_view_name != "adventure" or view.picking:
                c.skip(state, "the journey list would not open a journey")
                continue
            why = view._fight_refusal()
            if why:
                c.skip(state, f"fight refused: {why}")
                continue
            try:
                with quiet():
                    view.fight()
                c.visit(state, game, 4)
            except (Exception, SystemExit) as exc:
                c.fail_exc(state, exc)
                continue
            if game.scene.current_view_name != "adventure_battle":
                c.skip(state, f"the fight opened {game.scene.current_view_name}")
                continue
            seen = play_fight(c, state, game, win)
            c.reached(state, "result" in seen, "the fight's result screen")
            if "result" in seen and type(game.scene).__name__ == "SceneBattle":
                c.send(game, state + " result", "A")
                c.visit(state + " after", game, 60)
    c.fuzz("adventure", lambda mode: adventure_fuzz(c, mode), steps=25)


def adventure_fuzz(c, mode):
    game = adventure_open(c, "DMC", mode=mode)
    if game:
        c.env.frames(game, 3)
    return game


# ................................................................ arena
@section("arena", online=True)
def s_arena(c):
    from scenes.battle_views.arena_data import ArenaData
    from scenes.battle_views.battle_tabs_view import BattleTabsView
    bf = battle_flow()
    fake = c.fake
    env = c.env

    def tab(state):
        ArenaData.forget()
        BattleTabsView._tab, BattleTabsView._focus = "arena", {}
        game = c.scene(state, "battle", frames=3)
        if game is None:
            return None, None
        view = game.scene.current_view
        with quiet():
            view.turn_to("arena")
        c.until(state, game, lambda: view._arena_data is not None and view._arena_data.rendered
                and not view._arena_data._loading and view._arena_version == view._arena_data.version,
                frames=1500, step=5)
        return game, game.scene.current_view

    def open_tile(game, view, key, state):
        rect = view.card_rect(key)
        if rect is None:
            view.show_card(key)
            c.visit(state, game, 3)
            rect = view.card_rect(key)
        if rect is None:
            c.skip(state, f"no tile {key}")
            return False
        c.send(game, state, tuple(rect.center))
        c.await_threads(game, state)
        c.visit(state, game, 20)
        return True

    # No team yet
    for s in fake.seasons:
        s["status"] = "completed"
    fake.teams.clear()
    fake.start_season("Crawl Season 2", days=7)
    fake.add_opponent_team("Rival", seed=7, modules=["DMC"])
    game, view = tab("no team")
    if game:
        for key in ("arena:team", "arena:rules", "arena:ranks"):
            g, v = tab(f"no team: {key}")
            if g:
                open_tile(g, v, key, f"no team: {key}")
                c.send(g, f"no team: {key}", "DOWN", "RIGHT", "B")
    # Team creation through its screen. First with the service's own timeout,
    # which is a (connect, read) pair: the tests' isolate_client sets a number.
    from services.omninet_service import omninet_service as svc

    def register(state):
        game, view = tab(state)
        if not (game and open_tile(game, view, "arena:team", state)):
            return False
        if game.scene.current_view_name != "arena_team":
            return False
        team = game.scene.current_view
        c.until(state, game, lambda: team.server_modules is not None, frames=1500)
        try:
            selector = team.strip.selector
            for index in (0, 1, 2):
                if index not in selector.selected_pets:
                    c.send(game, state + ": choosing", tuple(bf.pet_cell_center(selector, index)))
            c.visit(state + ": three chosen", game, 6)
            for press_no in (1, 2):      # REGISTER, then SURE?
                with quiet():
                    team.act("go")
                c.visit(f"{state}: press {press_no}", game, 20)
            c.until(state, game, lambda: game.scene.current_view_name == "main_menu", frames=600, report=False)
        except (Exception, SystemExit) as exc:
            c.fail_exc(state, exc)
        return game.scene.current_view_name == "main_menu"

    before = len(fake.calls("/api/v1/teams", "POST"))
    registered = register("creating a team")
    if not registered and len(fake.calls("/api/v1/teams", "POST")) == before and isinstance(svc._timeout, tuple):
        try:
            max(svc._timeout, svc.ARENA_TIMEOUT)
        except TypeError as exc:
            c.fail("stuck", "creating a team",
                   f"REGISTER never reaches the server: create_team's max(self._timeout, ARENA_TIMEOUT) "
                   f"is max({svc._timeout!r}, {svc.ARENA_TIMEOUT}): TypeError: {exc}",
                   sig="create_team timeout TypeError", line="src/services/omninet_service.py:906")
        # The rest of the arena is reached the way the tests reach it.
        svc._timeout = 5.0
        registered = register("creating a team (numeric timeout)")
    if not registered:
        c.skip("arena with a team", "the team could not be registered")
        return
    # The team is in the server; every reset puts the save back, so the tiles
    # below are reached with the team as the server has it.
    saved_teams = [{k: dict(v) for k, v in fake.teams.items()}]

    def with_team(state):
        fake.teams.clear()
        fake.teams.update({k: dict(v) for k, v in saved_teams[0].items()})
        return tab(state)

    for key in ("arena:team", "arena:ranks", "arena:rules", "arena:history"):
        g, v = with_team(f"team: {key}")
        if g and open_tile(g, v, key, f"team: {key}"):
            c.send(g, f"team: {key}", "DOWN", "RIGHT", "A", "B")
    g, v = with_team("match")
    if g and open_tile(g, v, "arena:battle", "match"):
        c.until("match", g, lambda: env.rg.game_state == "battle_pvp" or type(g.scene).__name__ == "SceneBattlePvP",
                frames=600, step=5, report=False)
        c.visit("match: replay", g, 40)
        if type(g.scene).__name__ == "SceneBattlePvP":
            try:
                with quiet():
                    g.scene.battle_encounter.finish_replay()
                c.visit("match: replay finished", g, 20)
            except (Exception, SystemExit) as exc:
                c.fail_exc("match: replay", exc)
    # A finished season: the results and their coins
    fake.teams.clear()
    fake.teams.update({k: dict(v) for k, v in saved_teams[0].items()})
    fake.end_season()
    saved_teams[0] = {k: dict(v) for k, v in fake.teams.items()}
    g, v = with_team("season over")
    if g:
        for key in ("arena:battle", "arena:history"):
            g2, v2 = with_team(f"season over: {key}")
            if g2:
                open_tile(g2, v2, key, f"season over: {key}")
                c.send(g2, f"season over: {key}", "A", "B")
    # A fault on the server
    ArenaData.forget()
    game = c.scene("server error", "battle", lambda: fake.fault("/api/v1", "500", times=2), frames=3)
    if game:
        with quiet():
            game.scene.current_view.turn_to("arena")
        c.await_threads(game, "server error")
        c.visit("server error", game, 20)
    fake.clear_faults()
    fake.start_season("Crawl Season 3", days=7)
    c.explore("arena tab", lambda mode: arena_maker(c, mode), modes=("keyboard", "touch"), depth=2, max_states=10, max_steps=25)
    c.fuzz("arena", lambda mode: arena_maker(c, mode), steps=15, families=("keyboard", "touch"))


def arena_maker(c, mode):
    from scenes.battle_views.arena_data import ArenaData
    from scenes.battle_views.battle_tabs_view import BattleTabsView
    ArenaData.forget()
    c.reset(mode)
    BattleTabsView._tab, BattleTabsView._focus = "arena", {}
    game = c.env.game("battle")
    c.env.frames(game, 3)
    return game


# ................................................................ LINK flows
@section("link", online=True)
def s_link(c):
    from unittest.mock import patch
    bf = battle_flow()
    from battle import lan_link
    import scenes.connect_views.dcom_view as dcom_view
    env, gg = c.env, c.gg

    def two(module="DMC"):
        battle_party(c, module, 2)

    # LOCAL: each line, started
    game = open_view(c, "local", "local", two)
    if game:
        c.send(game, "local", "RIGHT", "LEFT", "DOWN", "A", "B")
    c.explore("local", lambda mode: view_maker(c, "local", two, mode), modes=("keyboard", "touch"), depth=2,
              max_states=8, max_steps=18)

    # D-Com: no adapter, an adapter, a device that answers
    class NoAdapter(bf.FakeAdapter):
        def find_dcom_devices(self):
            return []

        @staticmethod
        def list_all_ports():
            return []

    for label, adapter in (("no adapter", NoAdapter), ("adapter", bf.FakeAdapter)):
        patches = [patch.object(dcom_view, "time", bf.FakeClock(env)), patch.object(dcom_view, "DComController", adapter)]
        for p in patches:
            p.start()
        try:
            def prep():
                two()
                bf.FakeAdapter.device = None
            game = open_view(c, f"dcom {label}", "dcom", prep, frames=30)
            if game:
                c.send(game, f"dcom {label}", "RIGHT", "LEFT", "DOWN", "UP")
            if label == "adapter" and game:
                front = game.scene.current_view
                if c.until(f"dcom {label}: ready", game, lambda: front.state == "ready", 300, report=False):
                    from battle.sim.dcom_battle_simulator import pet_to_digimon
                    other = bf.battle_pet("DMC", skip=(gg.pet_list[0].name,))
                    bf.FakeAdapter.device = bf.FakeDevice("DMC", pet_to_digimon(other, "DMC", 2))
                    bf.choose_line(env, game, front, "DMC")
                    rect = front.card_rect("go")
                    c.send(game, "dcom link", (rect.centerx, rect.bottom - 6))
                    c.until("dcom link", game, lambda: getattr(game.scene, "current_view_name", None) == "dcom_link", 200, report=False)
                    if getattr(game.scene, "current_view_name", None) == "dcom_link":
                        link = game.scene.current_view
                        c.visit("dcom link", game, 30)
                        c.send(game, "dcom link: start", "A")
                        for _ in range(40):
                            if type(game.scene).__name__ != "SceneBattle" or game.scene.current_view is not link:
                                c.visit("dcom link: the battle", game, 60)
                                break
                            if not c.visit("dcom link: running", game, 15):
                                break
                            if getattr(link.core, "phase", "") == "charge":
                                c.send(game, "dcom link: running", "A")
                        c.visit("dcom link: after", game, 30)
                bf.FakeAdapter.device = None
        except (Exception, SystemExit) as exc:
            c.fail_exc(f"dcom {label}", exc)
        finally:
            for p in patches:
                p.stop()
            bf.FakeAdapter.device = None
    # WiFiCom against the fake wificom.dev
    try:
        link_wificom(c, bf)
    except (Exception, SystemExit) as exc:
        c.fail_exc("wificom", exc)
    # WiFi over loopback
    try:
        import socket
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        with patch.object(lan_link, "broadcast_targets", lambda: ["127.0.0.1"]), \
                patch.object(lan_link, "DISCOVERY_PORT", port):
            game = open_view(c, "wifi", "wifi", two, frames=20)
            if game:
                c.send(game, "wifi", "DOWN", "A")
                c.await_threads(game, "wifi: hosting", 1.0)
                c.visit("wifi: hosting", game, 20)
                c.send(game, "wifi: hosting", "B")
                with quiet():
                    game.scene._change_view("main_menu")
                c.visit("wifi: left", game, 4)
    except (Exception, SystemExit) as exc:
        c.fail_exc("wifi", exc)
    # DigiXros chooser: DMXW's forms, both teams, HD off and on
    link_xros(c)
    # Event Communication: every outcome the module has
    link_events(c)
    # Discord pairing
    try:
        link_discord(c)
    except (Exception, SystemExit) as exc:
        c.fail_exc("discord", exc)
    c.fuzz("link", lambda mode: view_maker(c, "local", two, mode), steps=15, families=("keyboard", "touch"))


def view_maker(c, name, prep, mode, **kwargs):
    from scenes.battle_views.battle_tabs_view import BattleTabsView
    c.reset(mode)
    BattleTabsView._tab, BattleTabsView._focus = "link", {}
    with quiet():
        prep()
    game = c.env.game("battle")
    c.env.frames(game, 3)
    with quiet():
        game.scene._change_view(name, **kwargs)
    c.env.frames(game, 3)
    return game


def link_wificom(c, bf):
    from unittest.mock import patch
    import fake_wificom as fw
    from wificom import transport
    import services.wificom_service as ws
    import scenes.connect_views.wificom_view as wv
    from scenes.battle_views.link_device_views import WiFiComFrontView
    broker = fw.FakeBroker()
    site = fw.FakeWiFiComDev(broker)
    patches = [patch.object(transport, "create_client", site.client_factory()),
               patch.object(ws, "transport_available", lambda: True),
               patch.object(wv, "time", bf.FakeClock(c.env))]
    for p in patches:
        p.start()
    try:
        for agreed in (False, True):
            WiFiComFrontView._agreed = agreed
            label = "agreed" if agreed else "warning"

            def prep():
                battle_party(c, "DMC", 2)
                fw.write_secrets(c.env.save_root)
            game = open_view(c, f"wificom {label}", "wificom", prep, frames=20)
            if game:
                c.send(game, f"wificom {label}", "RIGHT", "LEFT", "A")
                c.await_threads(game, f"wificom {label}")
                c.visit(f"wificom {label}", game, 20)
                c.send(game, f"wificom {label}", "B")
    finally:
        try:
            ws.wificom_service.stop()
        except Exception:
            pass
        for p in patches:
            p.stop()


def link_xros(c):
    from models.game_pet import GamePet
    from utils.xros_utils import get_available_temp_evolutions
    gg = c.gg
    rows = [m for m in roster(c, "DMXW") if m.get("temporary-evolution")] if "DMXW" in c.rg.game_modules else []
    if not rows:
        c.skip("digixros", "DMXW has no temporary evolutions here")
        return

    def ready_pet(row):
        pet = GamePet(dict(row, module="DMXW"))
        pet.hunger = pet.strength = 4
        pet.dp = pet.energy or 4
        pet.effort = 16
        for evo in pet.temp_evolve or []:
            known = gg.friends.setdefault("DMXW", []) if isinstance(getattr(gg, "friends", None), dict) else []
            for name in evo.get("friend") or []:
                if name not in known:
                    known.append(name)
            if evo.get("unlock"):
                gg.unlocks.setdefault("DMXW", [])
        return pet

    for hd, word in ((0, "default sprites"), (2, "HD on")):
        def prep(pref=hd):
            gg.configuration.sprite_resolution_preference = pref
            if not isinstance(getattr(gg, "friends", None), dict):
                gg.friends = {}
            pets = [ready_pet(r) for r in rows[:2]]
            set_party(c, pets)
            c.rg.selected_pets = list(pets)
        state = f"digixros chooser, {word}"
        game = battle_game(c, state, prep)
        if game is None:
            continue
        offered = [get_available_temp_evolutions(p, area=0) for p in gg.pet_list]
        if not any(offered):
            c.skip(state, "no temporary evolution is available for a fresh DMXW Digimon")
            continue
        try:
            with quiet():
                game.scene._change_view("xros", selected_pets=list(gg.pet_list), next_view="main_menu")
        except (Exception, SystemExit) as exc:
            c.fail_exc(state, exc)
            continue
        c.reached(state, getattr(game.scene.current_view, "selector", None) is not None, "the DigiXros chooser")
        c.visit(state, game, 20)
        c.send(game, state, "RIGHT", "LEFT", "DOWN", "RIGHT", "UP")
        c.send(game, state + ": confirmed", "A", "A")
        c.visit(state + ": animation", game, 120)
    gg.configuration.sprite_resolution_preference = 0


def link_events(c):
    from unittest.mock import patch
    from models.game_pet import GamePet
    from utils import event_communication as ec
    from utils.module_utils import get_module
    if "TWIN" not in c.rg.game_modules:
        c.skip("event", "TWIN is not installed")
        return
    module = get_module("TWIN")
    gg = c.gg

    def twins():
        rows = get_module("TWIN").get_monsters_by_stage(3)
        pets = []
        for version in (1, 2):
            row = next((m for m in rows if m.get("version") == version), rows[0])
            pet = GamePet(dict(row, module="TWIN"))
            pet.hunger = pet.strength = 4
            pet.sleeps = pet.wakes = None
            pets.append(pet)
        set_party(c, pets)
        c.rg.selected_pets = list(pets)

    with patch.object(ec, "serial_available", return_value=False), \
            patch.object(GamePet, "should_sleep", return_value=False):
        game = open_view(c, "event screen", "event", twins, module_name="TWIN")
        if game:
            c.send(game, "event screen", "RIGHT", "LEFT")
        real_rows = {o: [r for cross in (False, True) for r in ec.rows_for(module, cross) if r["outcome"] == o]
                     for o in ec.OUTCOMES}
        for outcome in ec.OUTCOMES:
            state = f"event outcome {outcome}"
            rows = real_rows.get(outcome)
            if outcome != "nothing" and not rows:
                c.skip(state, "the module's table has no such row")
                continue
            only = [dict(r, chance=100) for r in rows] if rows else []
            with patch.object(ec, "rows_for", lambda _m, _cross: only):
                game = open_view(c, state, "event_communication", twins, module_name="TWIN",
                                 start_with=lambda: list(gg.pet_list))
                if game is None:
                    continue
                view = game.scene.current_view
                try:
                    if view.phase == "select":
                        with quiet():
                            view._run()
                    c.visit(state, game, 60)
                    # up to 40 s of play at the game's frame rate: the egg's
                    # show alone (Azulongmon, the eggs' arrival and cheer)
                    # is about 17 s, longer than the 20 steps of 30 frames
                    # this waited at 60 frames a second
                    from core import constants
                    for _ in range(max(20, int(40 * constants.FRAME_RATE) // 30)):
                        if view.phase in ("result", "done") or game.scene.current_view is not view:
                            break
                        if not c.visit(state, game, 30):
                            break
                    c.reached(state, view.phase == "result", "the outcome's result")
                    c.visit(state + ": result", game, 45)
                    c.send(game, state + ": result", "A", "B")
                except (Exception, SystemExit) as exc:
                    c.fail_exc(state, exc)


def link_discord(c):
    from unittest.mock import patch
    from services.discord_service import DiscordModule
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "game", "battle"))
    import test_online_battle as tbd
    relay = tbd.FakeRelay()
    for linked in (True, False):
        word = "linked" if linked else "not linked"

        def load(module):
            if linked:
                module.linked_account, module.account_name, module.user_id = "AB12", "Tamer", "1"
        with patch.object(DiscordModule, "_request", lambda module, m, p, payload=None: relay.request(module, m, p, payload)), \
                patch.object(DiscordModule, "_load_data", load), \
                patch.object(DiscordModule, "check_connection", lambda module: True):
            game = open_view(c, f"discord {word}", "discord", lambda: battle_party(c, "DMC", 2), frames=16)
            if game:
                c.send(game, f"discord {word}", "DOWN", "UP", "A")
                c.await_threads(game, f"discord {word}")
                c.visit(f"discord {word}", game, 16)
                if not linked and game.scene.current_view_name == "link_dialog":
                    c.send(game, "discord pairing", "RIGHT", "UP", "DOWN", "A", "B")
                c.send(game, f"discord {word}", "B")
    # The pairing dialog by itself
    game = open_view(c, "discord pairing dialog", "link_dialog", is_online_mode=True, return_view="discord")
    if game:
        c.send(game, "discord pairing dialog", "UP", "RIGHT", "DOWN", "A")


# ................................................................ Library, codes
LIBRARY_TABS = ("quests", "cards", "dex", "secrets", "box", "set")


def library_game(c, state, tab, prep=None, mode=None):
    from ui.components.library_view import TAB_KEYS

    def full():
        if prep:
            prep()
    game = c.scene(state, "library", full, frames=4, mode=mode)
    if game is None:
        return None
    with quiet():
        game.scene.view.open_tab(TAB_KEYS.index(tab), sound=False)
    c.visit(state, game, 8)
    return game


@section("library")
def s_library(c):
    from models.game_quest import QuestStatus
    from utils import freezer_utils
    from utils.quest_event_utils import generate_daily_quests
    gg, rg = c.gg, c.rg
    for family, mode in (("keyboard", rg.KEYBOARD_MODE), ("mouse", rg.MOUSE_MODE), ("touch", rg.TOUCH_MODE)):
        for tab in LIBRARY_TABS:
            library_game(c, f"tab {tab} ({family})", tab, mode=mode)
    # The scene names that open a tab
    for name in ("settings", "digidex", "freezer", "collection", "secrets"):
        game = c.scene(f"scene {name}", name)
        if game:
            c.send(game, f"scene {name}", "DOWN", "RIGHT", "LEFT", "UP")

    # Quests: none, each status, all claimable
    def quests(status=None, progress=0):
        def prep():
            gg.quests = generate_daily_quests() or []
            for q in gg.quests:
                q.current_amount = progress
                if status is not None:
                    q.status = status
        return prep

    cases = {"none": lambda: setattr(gg, "quests", []), "new": quests(), "open": quests(progress=1),
             "claimable": quests(QuestStatus.SUCCESS), "claimed": quests(QuestStatus.FINISHED),
             "failed": quests(QuestStatus.FAILED)}
    for name, prep in cases.items():
        game = library_game(c, f"quests {name}", "quests", prep)
        if game:
            c.send(game, f"quests {name}", "DOWN", "A", "UP", "A")
            c.visit(f"quests {name}", game, 30)
    game = library_game(c, "quests: claim all", "quests", cases["claimable"])
    if game:
        try:
            with quiet():
                game.scene.claim_all_quests()
            c.visit("quests: claim all", game, 40)
        except (Exception, SystemExit) as exc:
            c.fail_exc("quests: claim all", exc)

    # Cards: each module's grid, a card's page, its buttons, the close-up
    game = library_game(c, "cards", "cards")
    card_mods = list(game.scene.view.pane.mods) if game else []
    c.reached("cards", card_mods, "a module with cards")
    for i, card_module in enumerate(card_mods[:(26 if not c.quick else 4)]):
        state = f"cards {card_module}"
        g = library_game(c, state, "cards")
        if not g:
            continue
        p = g.scene.view.pane
        try:
            p.m = p.mods.index(card_module)
            p.obtained_only = False
            p._rows.clear()
            c.visit(state + ": grid", g, 6)
            c.send(g, state + ": grid", "RIGHT", "DOWN", "LEFT", "UP")
            if not p.rows:
                c.skip(state, "the module lists no cards")
                continue
            p.sel = 0
            c.send(g, state + ": page", "A")
            c.reached(state + ": page", p.level == "view", "a card's page")
            for key, _label, _enabled in list(p.buttons(p.card())):
                if key != "x":
                    with quiet():
                        p.press_button(key)
                    c.visit(f"{state}: {key}", g, 8)
                    p.level = "view"
            p.level = "closeup"
            c.visit(state + ": close-up", g, 8)
            p.level = "view"
            c.send(g, state + ": back", "B")
            c.reached(state + ": back", p.level == "grid", "B back to the grid")
            c.send(g, state + ": pages", "R", "L", "SELECT", "SELECT")
        except (Exception, SystemExit) as exc:
            c.fail_exc(state, exc)
    # Digidex: the roster, a module, its grid, a tree, the requirements window
    game = library_game(c, "digidex", "dex")
    names = []
    if game:
        pane = game.scene.view.pane
        c.until("digidex", game, pane.ready, frames=1800, step=10)
        names = [m.get("name", "") for m in pane.mods or []]
    for i, name in enumerate(names[:(30 if not c.quick else 4)]):
        state = f"digidex {name}"
        g = library_game(c, state, "dex")
        if not g:
            continue
        p = g.scene.view.pane
        if not c.until(state, g, p.ready, frames=1800, step=10):
            continue
        try:
            p.m = i
            c.send(g, state + ": grid", "A")
            c.reached(state + ": grid", p.level == "grid", "the module's grid")
            c.send(g, state + ": grid", "RIGHT", "DOWN", "LEFT", "UP")
            p.level, p.sel = "grid", 0
            c.visit(state + ": grid", g, 4)
            entry = p.entries[p.sel] if p.entries else None
            if entry is None:
                c.skip(state, "no entries")
                continue
            with quiet():
                g.scene.open_tree(entry)
            c.reached(state + ": tree", g.scene._tree_open, "the evolution tree")
            c.visit(state + ": tree", g, 10)
            c.send(g, state + ": tree", "RIGHT", "DOWN", "LEFT", "UP")
            with quiet():
                g.scene.open_info(g.scene.tree.node_at_cursor())
            c.visit(state + ": requirements", g, 10)
            c.send(g, state + ": requirements", "DOWN", "UP", "B", "B")
        except (Exception, SystemExit) as exc:
            c.fail_exc(state, exc)
    # Secrets: with and without the codes' button, and the codes scene
    coded = _code_modules(c)

    def code_party():
        set_party(c, [make_pet(c, coded[0], 3)] if coded else [make_pet(c, "DMC", 3)])

    game = library_game(c, "secrets", "secrets", code_party)
    if game:
        pane = game.scene.view.pane
        names = [m.name for m in pane.mods]
        with_codes = [i for i, n in enumerate(names) if n in coded and _has_codes(pane, i)]
        without = [i for i, n in enumerate(names) if i not in with_codes]
        for label, pool in (("codes button", with_codes), ("no codes button", without)):
            if not pool:
                c.skip(f"secrets {label}", "no module of that kind")
                continue
            g = library_game(c, f"secrets {label}", "secrets", code_party)
            if g:
                p = g.scene.view.pane
                p.m = pool[0]
                p._fit()
                c.visit(f"secrets {label}", g, 6)
                c.send(g, f"secrets {label}", "DOWN", "DOWN", "UP", "RIGHT", "LEFT")
                if label == "codes button":
                    c.send(g, "secrets: the codes button", "DOWN", "DOWN", "DOWN", "DOWN", "DOWN", "A")
                    c.visit("secrets: the codes button", g, 20)
    for module in _code_modules(c)[:(26 if not c.quick else 3)]:
        codes_scene(c, module)
    # Freezer: a Digimon in the box, its menu, moving it
    def boxed():
        extra = [make_pet(c, m, 3) for m in module_names(c)[:6]]
        pages = freezer_utils.load_freezer()
        page = pages[0]
        for i, pet in enumerate(extra):
            freezer_utils.put(page.pets if hasattr(page, "pets") else page, i, pet)
        freezer_utils.save_freezer(pages)

    try:
        game = library_game(c, "freezer with pets", "box", boxed)
    except (Exception, SystemExit) as exc:
        c.fail_exc("freezer with pets", exc)
        game = None
    if game:
        p = game.scene.view.pane
        c.reached("freezer with pets", p.focused_pet() is not None, "a Digimon in the box")
        c.send(game, "freezer: walking", "RIGHT", "RIGHT", "LEFT", "LEFT")
        c.send(game, "freezer: menu", "A")
        c.reached("freezer: menu", p.menu is not None, "the menu on a Digimon")
        c.visit("freezer: menu", game, 6)
        c.send(game, "freezer: menu", "DOWN", "UP", "B")
        c.send(game, "freezer: menu again", "A")
        if p.menu is not None and "move" in p.menu["keys"]:
            with quiet():
                p.choose("move")
            c.reached("freezer: move", p.moving is not None, "a Digimon being moved")
            c.visit("freezer: move", game, 6)
            c.send(game, "freezer: move", "RIGHT", "A")
            c.visit("freezer: move", game, 12)

    # Party over the limit: the freezer opens by itself
    def excess():
        from core import constants
        set_party(c, [make_pet(c, "DMC", 3, pick=i) for i in range(constants.PARTY_LIMIT + 1)])

    c.scene("party over the limit", "library", excess)
    # Settings: each section, its rows, a change each way
    game = library_game(c, "settings", "set")
    if game:
        count = len(game.scene.view.pane.secs)
        for i in range(count):
            label = game.scene.view.pane.secs[i]["key"] if game else i
            state = f"settings section {label}"
            g = library_game(c, state, "set")
            if not g:
                continue
            p = g.scene.view.pane
            try:
                with quiet():
                    p.go_section(i)
                c.visit(state, g, 6)
                rows = len(p.secs[i]["rows"])
                for row in range(min(rows, 14)):
                    with quiet():
                        p.go_row(row)
                    c.visit(f"{state} row {row}", g, 3)
                    if p.secs[i]["key"] == "game_mode":
                        continue
                    with quiet():
                        p.change(1)
                    c.visit(f"{state} row {row}", g, 3)
                    with quiet():
                        p.change(-1)
                    c.visit(f"{state} row {row}", g, 3)
            except (Exception, SystemExit) as exc:
                c.fail_exc(state, exc)
    c.explore("library", maker(c, "library"), modes=("keyboard", "touch", "mouse"), depth=2, max_states=20, max_steps=60)
    c.fuzz("library", maker(c, "library"), steps=30)


def _has_codes(pane, index):
    from utils import password_utils
    return bool(password_utils.modules_with_passwords(pane.mods[index].name))


def _code_modules(c):
    from utils.module_utils import get_module
    return [name for name in module_names(c) if get_module(name).has_passwords()]


def roster_thread_wait(game):
    roster = getattr(game.scene, "roster", None)
    end = time.time() + 15
    while roster is not None and not getattr(roster, "done", True) and time.time() < end:
        time.sleep(0.02)


def codes_scene(c, module):
    from scenes.scene_codes import SceneCodes

    def prep(m=module):
        set_party(c, [make_pet(c, m, 3)])
        SceneCodes.module_name = m
    state = f"codes {module}"
    game = c.scene(state, "codes", prep)
    if game is None:
        return
    c.send(game, state, "UP", "RIGHT", "UP", "DOWN", "LEFT")
    c.send(game, state + ": wrong code", "A")
    c.visit(state + ": wrong code", game, 30)
    game = c.scene(state + " by touch", "codes", prep, mode=c.rg.TOUCH_MODE)
    if game:
        c.send(game, state + " by touch", (c.env.w // 2, c.env.h // 2))
    game = c.scene(state + " left", "codes", prep)
    if game:
        c.send(game, state + " left", "B")


# ................................................................ Shop
@section("shop")
def s_shop(c):
    """No server: Free Mode, signed out, the device shops, a one-visit DigiShop."""
    from utils import currency_utils
    gg, rg = c.gg, c.rg
    for family, mode in (("keyboard", rg.KEYBOARD_MODE), ("mouse", rg.MOUSE_MODE), ("touch", rg.TOUCH_MODE)):
        c.scene(f"front, Free Mode ({family})", "shop", mode=mode)

    def signed_out():
        gg.game_mode = gg.GAME_MODE_PROGRESS
        gg.player_id = None

    game = c.scene("front, signed out", "shop", signed_out)
    if game:
        c.send(game, "front, signed out", "A")
        c.visit("signed out: the account panel", game, 12)
        c.send(game, "signed out: the account panel", "DOWN", "UP", "B")
    game = c.scene("account panel, Free Mode", "shop")
    if game:
        try:
            with quiet():
                game.scene.open_account()
            c.visit("account panel, Free Mode", game, 10)
            c.send(game, "account panel, Free Mode", "DOWN", "UP", "B")
        except (Exception, SystemExit) as exc:
            c.fail_exc("account panel, Free Mode", exc)
    # Each device's shelves, each good pressed and refused or bought
    probe = c.scene("shelves", "shop")
    if probe is None:
        return
    bands = list(probe.scene.board.bands)
    doors = [(b_i + 1, d_i) for b_i, b in enumerate(bands) for d_i in range(len(b["doors"]))]
    limit = len(doors) if not c.quick else min(6, len(doors))
    panels = 0
    for fb, fc in doors[:limit]:
        name = bands[fb - 1]["module"].name
        state = f"device shop {name} {fc}"
        game = c.scene(state, "shop", frames=4)
        if game is None:
            continue
        board = game.scene.board
        try:
            with quiet():
                board.fb, board.fc = fb, fc
                board.enter(sound=False)
            c.reached(state, board.place == "shop", "inside the shop")
            # The price of everything on the shelf, in the device's own currency
            shelf = board.shelf
            for good in getattr(shelf, "goods", None) or []:
                if getattr(good, "currency", None) and getattr(shelf, "module", None) is not None:
                    currency_utils.add_currency(shelf.module.name, good.currency, shelf.price(good))
            c.visit(state, game, 10)
            c.send(game, state, "DOWN", "UP")
            c.send(game, state + ": buy panel", "A")
            c.visit(state + ": buy panel", game, 8)
            panels += board.panel is not None
            c.send(game, state + ": buy panel", "RIGHT", "LEFT", "A")
            c.visit(state + ": bought", game, 16)
            c.send(game, state + ": other shelves", "R", "L", "RIGHT", "LEFT")
            c.send(game, state + ": left", "B", "B")
        except (Exception, SystemExit) as exc:
            c.fail_exc(state, exc)
    if not panels:
        c.skip("device shop buy panel", "no good of the shelves walked asks for a confirmation")
    # A one-visit DigiShop, as an event opens it
    from utils.module_utils import get_module
    visits = [(m, s.get("name")) for m in module_names(c) for s in (getattr(get_module(m), "shops", None) or [])
              if s.get("event_only")]
    if not visits:
        c.skip("one-visit DigiShop", "no module has an event_only shop")
    for module, shop in visits[:(12 if not c.quick else 2)]:
        def prep(m=module, s=shop):
            set_party(c, [make_pet(c, m, 3)])
            rg.shop_visit = (m, s)
        state = f"one visit {module} {shop}"
        game = c.scene(state, "shop", prep, frames=10)
        if game:
            c.reached(state, game.scene.board.visiting, "the shop alone, as a visit")
            c.send(game, state, "DOWN", "A", "RIGHT", "A")
            c.visit(state, game, 12)
            c.send(game, state + ": left", "B", "B")
    c.explore("shop", maker(c, "shop"), modes=("keyboard", "touch", "mouse"), depth=2, max_states=14, max_steps=35)
    c.fuzz("shop", maker(c, "shop"), steps=25)


@section("shop_online", online=True)
def s_shop_online(c):
    rg = c.rg
    # What every shelf shows
    fake = c.fake
    fake.add_gameplay("Crawl Training", price=30, json_data={"key": "count"})
    fake.add_special("Crawl Special", price=40)
    game = c.scene("front", "shop", frames=6)
    if game is None:
        return
    c.await_threads(game, "front")
    c.visit("front", game, 10)
    keys = [shelf.key for shelf in game.scene.stock.online]
    for key in keys:
        def prep(k=key):
            rg.shop_start = k
        state = f"shelf {key}"
        game = c.scene(state, "shop", prep, frames=6)
        if game is None:
            continue
        c.await_threads(game, state, 3.0)
        c.visit(state, game, 20)
        c.send(game, state, "DOWN", "UP")
        c.send(game, state + ": buy panel", "A")
        c.visit(state + ": buy panel", game, 8)
        c.send(game, state + ": buy panel", "RIGHT", "LEFT")
        c.send(game, state + ": bought", "A")
        c.await_threads(game, state + ": bought", 3.0)
        c.visit(state + ": bought", game, 25)
        c.send(game, state + ": left", "B", "B")
    for family, mode in (("touch", rg.TOUCH_MODE), ("mouse", rg.MOUSE_MODE)):
        def prep():
            rg.shop_start = keys[0] if keys else None
        game = c.scene(f"shelf by {family}", "shop", prep, frames=6, mode=mode)
        if game:
            c.await_threads(game, f"shelf by {family}", 3.0)
            c.visit(f"shelf by {family}", game, 10)
    game = c.scene("account panel", "shop", frames=6)
    if game:
        try:
            with quiet():
                game.scene.open_account()
            c.await_threads(game, "account panel")
            c.visit("account panel", game, 12)
            c.send(game, "account panel", "DOWN", "UP", "B")
        except (Exception, SystemExit) as exc:
            c.fail_exc("account panel", exc)
    game = c.scene("server error", "shop", lambda: fake.fault("/api/v1", "500", times=3), frames=6)
    if game:
        c.await_threads(game, "server error", 3.0)
        c.visit("server error", game, 12)
    fake.clear_faults()
    c.explore("shop online", maker(c, "shop"), modes=("keyboard", "touch"), depth=2, max_states=10, max_steps=25)
    c.fuzz("shop online", maker(c, "shop"), steps=15, families=("keyboard", "touch"))


# ................................................................ Login
@section("login", online=True)
def s_login(c):
    import pygame
    from fake_omninet import reset_service
    from services.omninet_service import omninet_service as svc
    gg, rg = c.gg, c.rg
    fake = c.fake

    def signed_out():
        reset_service(svc)
        gg.player_id = None

    def progress():
        signed_out()
        gg.game_mode = gg.GAME_MODE_PROGRESS

    def type_in(game, text):
        with quiet():
            for ch in text:
                game.scene.handle_event(pygame.event.Event(pygame.TEXTINPUT, text=ch))

    from harness import GAMEPAD
    for label, prep in (("Free Mode", signed_out), ("Progress Mode", progress)):
        for family, mode in (("keyboard", rg.KEYBOARD_MODE), ("mouse", rg.MOUSE_MODE), ("touch", rg.TOUCH_MODE),
                             ("gpio", rg.GPIO_MODE), ("gamepad", GAMEPAD)):
            for tab in range(3):
                state = f"{label} tab {tab} ({family})"
                game = c.scene(state, "login", prep, mode=mode)
                if game is None:
                    continue
                try:
                    with quiet():
                        game.scene._open_tab(tab)
                    c.visit(state, game, 8)
                    c.send(game, state, "DOWN", "UP", "RIGHT", "LEFT")
                except (Exception, SystemExit) as exc:
                    c.fail_exc(state, exc)

    def form(tab, *values):
        game = c.scene(f"form {tab}", "login", signed_out)
        if game is None:
            return None
        with quiet():
            game.scene._open_tab(tab)
        c.visit(f"form {tab}", game, 4)
        comps = [x for x in (game.scene.inp_nickname, game.scene.inp_email, game.scene.inp_password) if x is not None]
        for comp, value in zip(comps, values):
            with quiet():
                game.scene.ui_manager.set_focused_component(comp)
            type_in(game, value)
        c.visit(f"form {tab}", game, 4)
        return game

    def submit(game, state):
        try:
            with quiet():
                game.scene._submit()
            c.await_threads(game, state, 3.0)
            c.visit(state, game, 30)
        except (Exception, SystemExit) as exc:
            c.fail_exc(state, exc)

    # No physical keyboard (the GamePi's buttons, a gamepad): the on-screen
    # keyboard types, driven by the arrows and A
    for family, mode in (("gpio", rg.GPIO_MODE), ("gamepad", GAMEPAD)):
        state = f"on-screen keyboard ({family})"
        game = c.scene(state, "login", signed_out, mode=mode)
        if game is None:
            continue
        try:
            with quiet():
                game.scene._open_tab(0)
            field = next(x for x in (game.scene.inp_nickname, game.scene.inp_email) if x is not None)
            with quiet():
                game.scene.ui_manager.set_focused_component(field)
            c.send(game, state, "A", "RIGHT", "A", "DOWN", "A")
            if not field.text:
                c.fail("stuck", state, f"A on the on-screen keyboard typed nothing ({family}: no physical keyboard)")
        except (Exception, SystemExit) as exc:
            c.fail_exc(state, exc)

    c.expected = re.compile(r"\[Login|\[SceneLogin|validate|login|Omninet|Failed|failed|invalid|Invalid")
    # Errors: empty fields, a wrong password, an unknown e-mail, a wrong link code
    for state, tab, values in (("sign in: empty", 0, ()), ("sign in: wrong password", 0, ("x@y.io", "wrongpw")),
                               ("sign in: unknown", 0, ("nobody@nowhere.io", "secret1")),
                               ("register: empty", 1, ()), ("register: short", 1, ("Ab", "a@b", "1")),
                               ("link: empty", 2, ()), ("link: wrong code", 2, ("000000",))):
        game = form(tab, *values)
        if game:
            submit(game, state)
    # A good sign-in, the code step, its wrong code and its resend
    account = fake.add_account("CrawlLogin", email="crawl@login.io", password="secret1", coins=10)
    game = form(0, "crawl@login.io", "secret1")
    if game:
        submit(game, "sign in: good")
    game = form(1, "CrawlNew", "new@crawl.io", "secret1")
    if game:
        submit(game, "register: good")
        if game.scene.phase == "verify":
            c.visit("code step", game, 10)
            c.send(game, "code step", "UP", "RIGHT", "UP")
            try:
                with quiet():
                    game.scene._on_verify_submit()
                c.await_threads(game, "code step: wrong", 3.0)
                c.visit("code step: wrong", game, 16)
                with quiet():
                    game.scene._on_resend_code()
                c.await_threads(game, "code step: resend", 3.0)
                c.visit("code step: resend", game, 16)
                with quiet():
                    game.scene._on_code_expired()
                c.visit("code step: expired", game, 10)
            except (Exception, SystemExit) as exc:
                c.fail_exc("code step", exc)
        else:
            c.skip("code step", f"registering went to {game.scene.phase}")
    code = fake.pairing_code(account)
    game = form(2, str(code))
    if game:
        submit(game, "link: good code")
    # No server at all
    game = form(0, "crawl@login.io", "secret1")
    if game:
        fake.fault("/api", "500", times=4)
        submit(game, "sign in: server error")
    fake.clear_faults()
    game = c.scene("leave", "login", signed_out)
    if game:
        c.send(game, "leave", "B")
    game = c.scene("free mode button", "login", progress)
    if game:
        try:
            with quiet():
                game.scene._switch_to_free()
            c.visit("free mode button", game, 20)
        except (Exception, SystemExit) as exc:
            c.fail_exc("free mode button", exc)
    gg.game_mode = gg.GAME_MODE_FREE
    c.expected = None
    c.fuzz("login", maker(c, "login", signed_out), steps=15, families=("keyboard", "touch", "gpio", "gamepad"))


# ................................................................ every roster's art
@section("sprites")
def s_sprites(c):
    """Each Digimon's sprite sets in every format and each attack id its data
    names, through the game's own resolvers: what a roster can open, not only
    what the walks above happened to meet (the unused-asset audit). The
    module's default set is decoded; the other formats are only opened (a
    stand-in picture for each frame), or this section alone takes many minutes."""
    import pygame
    from utils.module_utils import get_module
    from utils.pygame_utils import (load_attack_sprites, load_crit_attack_sprites, module_attack_sprites,
                                    module_crit_attack_sprites)
    from utils.sprite_utils import get_sprite_name, load_pet_sprites, try_load_sprite_type
    c.reset()
    real_load = pygame.image.load
    stand_in = pygame.Surface((1, 1), pygame.SRCALPHA)

    def opened_only(source, *a, **k):
        return stand_in if isinstance(source, io.BytesIO) else real_load(source, *a, **k)

    for name in module_names(c):
        module = get_module(name)
        c.rec.where = f"{c.section}:{name}"
        rows = module.get_all_monsters()
        name_format = getattr(module, "name_format", "$_dmc")
        ids = {str(row[f]) for row in rows for f in ("atk_main", "atk_alt", "atk_alt_2")
               if row.get(f) not in (None, "")}
        for pet_name in sorted({row.get("name") for row in rows if row.get("name")}):
            try:
                with quiet():
                    sprites = load_pet_sprites(pet_name, module.folder_path, name_format,
                                               primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
                                               secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"))
                    pygame.image.load = opened_only
                    try:
                        for fmt in ("Color", "Dot", "HD"):
                            found = try_load_sprite_type(fmt, module.folder_path,
                                                         get_sprite_name(pet_name, name_format), (1, 1), 1.0)
                            sprites = sprites or found
                    finally:
                        pygame.image.load = real_load
            except (Exception, SystemExit) as exc:
                c.fail_exc(f"{name} sprites", exc)
                continue
            c.visits[f"{name} sprites"] += 1
            if not sprites:
                c.fail("asset_failed", f"{name} sprites", f"{name}: no sprite set in any format for {pet_name}",
                       sig=f"{name} {pet_name}")
        for folder in (load_attack_sprites(), load_crit_attack_sprites(), module_attack_sprites(name),
                       module_crit_attack_sprites(name)):
            for ident in ids:
                for key in (ident, f"{ident}_dot"):
                    try:
                        with quiet():
                            folder.get(key)
                    except (Exception, SystemExit) as exc:
                        c.fail_exc(f"{name} attacks", exc)
                c.visits[f"{name} attacks"] += 1
        c.save(force=True)


# ---------------------------------------------------------------- the runner
def run_child(name, res, quick, out_path):
    import platform
    platform.uname()                # Windows asks `cmd /c ver`, once: before the guards
    rec = Recorder()
    rec.install()
    rec.guard_devices()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    faulthandler.enable()
    faulthandler.dump_traceback_later(180, exit=True)      # the boot itself
    crawl = Crawl(name, res, quick, rec, out_path, online=name in ONLINE_SECTIONS)
    faulthandler.cancel_dump_traceback_later()
    try:
        SECTIONS[name](crawl)
    except (Exception, SystemExit) as exc:
        crawl.fail_exc("(section)", exc)
    crawl.finish()
    sys.stdout.flush()
    # A game thread may still be waiting on something: nothing more to wait for
    # (the temporary saves are removed by the atexit hooks os._exit would skip).
    import atexit
    atexit._run_exitfuncs()
    os._exit(0)


#: Sections whose result does not depend on the resolution: run at one.
ONE_RESOLUTION = {"sprites"}


def job_budget(name, res, quick):
    base = 240 if res == EXTRA_RESOLUTION else 420
    return 420 if quick else base + (240 if name in ("adventure", "status") else 0)


def run_jobs(sections, resolutions, quick, jobs, out_dir):
    job_dir = os.path.join(out_dir, "jobs")
    os.makedirs(job_dir, exist_ok=True)
    queue = [(name, res) for res in resolutions for name in sections
             if name not in ONE_RESOLUTION or res == resolutions[0]]
    running, results = [], []
    started = time.time()
    while queue or running:
        while queue and len(running) < jobs:
            name, res = queue.pop(0)
            out = os.path.join(job_dir, f"{name}_{res}.json")
            log = os.path.join(job_dir, f"{name}_{res}.log")
            for old in (out, log):
                if os.path.exists(old):
                    os.remove(old)
            cmd = [sys.executable, "-B", os.path.abspath(__file__), "--child", name, res, out]
            if quick:
                cmd.append("--quick")
            fh = open(log, "w", encoding="utf-8")
            proc = subprocess.Popen(cmd, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT)
            running.append((name, res, out, log, fh, proc, time.time()))
        for item in list(running):
            name, res, out, log, fh, proc, t0 = item
            timed_out = time.time() - t0 > job_budget(name, res, quick)
            if proc.poll() is None and not timed_out:
                continue
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            fh.close()
            running.remove(item)
            results.append(read_job(name, res, out, log, proc.returncode, timed_out))
            row = results[-1]
            print(f"[{time.time() - started:6.0f}s] {name:12} {res:8} {row['visits']:5} visits, "
                  f"{len(row['failures']):3} failures{'  (stopped: over its time)' if timed_out else ''}", flush=True)
        time.sleep(0.1)
    return results


def read_job(name, res, out, log, code, timed_out):
    data = {"section": name, "res": res, "visits": 0, "states": 0, "state_names": [], "scenes": {}, "views": {},
            "failures": [], "not_covered": {}, "opened": {}}
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as fh:
            data = json.load(fh)
    tail = ""
    if os.path.isfile(log):
        with open(log, encoding="utf-8", errors="replace") as fh:
            tail = fh.read()[-2500:]
    if timed_out or code:
        kind = "hang"
        frames = re.findall(r'File "([^"]+)", line (\d+) in (\S+)', tail)
        in_src = [f for f in frames if os.path.abspath(f[0]).startswith(SRC)]
        where = None
        sig = "stopped" if timed_out else f"exit {code}"
        if in_src:
            first = in_src[0]
            where = f"src/{os.path.relpath(os.path.abspath(first[0]), SRC).replace(os.sep, '/')}:{first[1]}"
            sig += " " + where.rsplit(":", 1)[0] + ":" + first[2]
        detail = "over its time budget" if timed_out else f"process ended with exit code {code}"
        data["failures"].append({"id": f"{name}/{res}/{kind}/(process)/{signature_of(sig)}", "section": name,
                                 "res": res, "kind": kind, "state": "(process)", "detail": detail + ": " + tail[-500:],
                                 "count": 1, "where": where,
                                 "repro": f"python -B tests/release/full_crawl.py --section {name} --res {res}"})
    return data


def snapshot():
    """(size, mtime) of every file the crawl must not touch."""
    out = {}
    for top in (SRC, ASSETS, MODULES):
        for folder, dirs, files in os.walk(top):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                path = os.path.join(folder, name)
                try:
                    stat = os.stat(path)
                except OSError:
                    continue
                out[os.path.relpath(path, ROOT).replace(os.sep, "/")] = (stat.st_size, int(stat.st_mtime))
    return out


def merge(results, sections, resolutions, quick, elapsed, changed):
    report = {"meta": {"date": datetime.datetime.now().isoformat(timespec="seconds"), "quick": quick,
                       "resolutions": list(resolutions), "sections": list(sections),
                       "seconds": round(elapsed), "python": sys.version.split()[0],
                       "workspace_changed": changed[:50]},
              "sections": {}, "failures": {}, "not_covered": {}, "coverage": {}}
    opened = {}
    scenes, views = collections.Counter(), collections.Counter()
    order = {n: i for i, n in enumerate(sections)}
    for row in sorted(results, key=lambda r: (order.get(r["section"], 99), r["res"])):
        sec = report["sections"].setdefault(row["section"], {"visits": 0, "states": 0, "by_res": {}, "failures": 0,
                                                                "state_names": {}})
        sec["visits"] += row["visits"]
        sec["states"] = max(sec["states"], row["states"])
        sec["by_res"][row["res"]] = {"visits": row["visits"], "failures": len(row["failures"])}
        sec["failures"] += len(row["failures"])
        sec["state_names"][row["res"]] = row.get("state_names", [])
        sec.setdefault("explored", {})[row["res"]] = row.get("explored", {})
        for f in row["failures"]:
            report["failures"][f["id"]] = f
        for state, why in row.get("not_covered", {}).items():
            report["not_covered"][f"{row['section']}:{state}"] = why
        scenes.update(row.get("scenes", {}))
        views.update(row.get("views", {}))
        for path, where in row.get("opened", {}).items():
            entry = opened.setdefault(path, {"first": where, "sections": []})
            if row["section"] not in entry["sections"]:
                entry["sections"].append(row["section"])
    report["coverage"] = coverage(scenes, views)
    # The same problem met in several sections and resolutions, once
    digest = {}
    for f in report["failures"].values():
        sig = f["id"].split("/", 4)[4]
        row = digest.setdefault((f["kind"], sig), {"kind": f["kind"], "signature": sig, "where": f.get("where"),
                                                   "detail": f["detail"][:300], "sections": [], "res": [], "count": 0})
        row["count"] += f.get("count", 1)
        for key, value in (("sections", f["section"]), ("res", f["res"])):
            if value not in row[key]:
                row[key].append(value)
    report["digest"] = sorted(digest.values(), key=lambda r: (r["kind"], r["signature"]))
    return report, opened


def coverage(scenes, views):
    """Which of vpet's scenes and the Battle scene's views no section showed."""
    wanted_scenes, wanted_views = [], []
    with open(os.path.join(SRC, "vpet.py"), encoding="utf-8") as fh:
        text = fh.read()
    block = text[text.index("scene_mapping = {"):text.index("scene_class = scene_mapping")]
    wanted_scenes = sorted(set(re.findall(r'":\s*(Scene\w+)', block)))
    with open(os.path.join(SRC, "scenes", "scene_battle.py"), encoding="utf-8") as fh:
        text = fh.read()
    for head in ("FRAMED_VIEWS = {", "    VIEWS = {"):
        start = text.index(head)
        wanted_views += re.findall(r'"(\w+)":\s*\w+View|"(\w+)":\s*\w+Screen', text[start:text.index("}", start)])
    wanted_views = sorted({a or b for a, b in wanted_views})
    return {"scenes_seen": dict(sorted(scenes.items())), "views_seen": dict(sorted(views.items())),
            "scenes_never_seen": [s for s in wanted_scenes if s not in scenes],
            "views_never_seen": [v for v in wanted_views if v not in views]}


def compare(old_path, report):
    with open(old_path, encoding="utf-8") as fh:
        old = json.load(fh)
    new_ids, old_ids = set(report["failures"]), set(old["failures"])
    # A section or resolution this run did not cover says nothing about its failures.
    ran = {(f["section"], f["res"]) for f in report["failures"].values()}
    for name, sec in report["sections"].items():
        ran |= {(name, res) for res in sec["by_res"]}
    appeared = sorted(new_ids - old_ids)
    fixed = sorted(i for i in old_ids - new_ids if (old["failures"][i]["section"], old["failures"][i]["res"]) in ran)
    print(f"\nAgainst {old_path}: {len(appeared)} new, {len(fixed)} fixed")
    for i in appeared:
        f = report["failures"][i]
        print(f"  NEW   {i}\n        {f['detail'][:200]}\n        {f['repro']}")
    for i in fixed:
        print(f"  FIXED {i}")
    # A state that is no longer visited is a difference too (a section that ended early)
    lost = []
    for name, sec in report["sections"].items():
        for res, states in sec.get("state_names", {}).items():
            before = old.get("sections", {}).get(name, {}).get("state_names", {}).get(res, [])
            lost += [f"{name}/{res}/{st}" for st in sorted(set(before) - set(states))]
    if lost:
        print(f"  {len(lost)} states visited before and not now:")
        for item in lost[:40]:
            print(f"  LOST  {item}")
    return appeared, fixed


def shrink_check(report, out_dir, quick):
    """Each explore walk's distinct screens against the last recorded run
    (``explore_counts.json`` beside the report, by section, state, family,
    resolution and run length): fewer than SHRINK_FAIL of them is a failure
    in the report and the run. The record keeps the counts of walks that
    did not shrink: a short run never lowers the bar."""
    path = os.path.join(out_dir, "explore_counts.json")
    try:
        with open(path, encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, ValueError):
        record = {}
    length = "quick" if quick else "full"
    lines = []
    for name, sec in report["sections"].items():
        for res, walks in sec.get("explored", {}).items():
            for walk, count in walks.items():
                key = f"{name}/{walk}/{res}/{length}"
                before = record.get(key)
                if before and count < SHRINK_FAIL * before:
                    detail = (f"explore {walk} reached {count} distinct screens, against {before} in the last "
                              f"recorded run ({os.path.relpath(path, ROOT)})")
                    fid = f"{name}/{res}/shrunk/{walk}/explore"
                    report["failures"][fid] = {"id": fid, "kind": "shrunk", "section": name, "res": res,
                                               "state": walk, "detail": detail, "count": 1, "where": None,
                                               "repro": f"python -B tests/release/full_crawl.py --section {name} --res {res}"}
                    lines.append(f"{key}: {count} < {before}")
                elif count:
                    record[key] = count
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=1, sort_keys=True)
    except OSError:
        pass
    return lines


def summary(report, opened):
    print("\nSection          visits  failures")
    for name, sec in report["sections"].items():
        print(f"  {name:14} {sec['visits']:6}  {sec['failures']:6}")
    kinds = collections.Counter(f["kind"] for f in report["failures"].values())
    print("Failures by kind: " + (", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) or "none"))
    distinct = collections.Counter(r["kind"] for r in report["digest"])
    print("Distinct problems: " + (", ".join(f"{k} {v}" for k, v in sorted(distinct.items())) or "none"))
    cov = report["coverage"]
    print("Scenes never shown: " + (", ".join(cov["scenes_never_seen"]) or "none"))
    print("Battle views never shown: " + (", ".join(cov["views_never_seen"]) or "none"))
    tops = collections.Counter(p.split("/")[1] if p.count("/") > 1 else "(root)" for p in opened)
    print(f"Assets opened: {len(opened)} files: " + ", ".join(f"{k} {v}" for k, v in sorted(tops.items())))
    if report["meta"]["workspace_changed"]:
        print("WARNING: files changed during the crawl: " + ", ".join(report["meta"]["workspace_changed"][:5]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true", help="one resolution, shorter walks")
    ap.add_argument("--section", action="append", help="repeatable; default all")
    ap.add_argument("--res", action="append", help="repeatable; default 240, 480 and the 320x240 pass")
    ap.add_argument("--compare", metavar="OLD", help="an earlier report.json")
    ap.add_argument("--report", metavar="NEW", help="with --compare: a saved report instead of a run")
    ap.add_argument("--out", default=OUT_DIR)
    ap.add_argument("-j", type=int, default=max(1, min(4, (os.cpu_count() or 2) - 2)))
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--child", nargs=3, metavar=("SECTION", "RES", "OUT"), help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.child:
        run_child(args.child[0], args.child[1], args.quick, args.child[2])
        return 0
    if args.list:
        print("\n".join(SECTIONS))
        return 0
    if args.compare and args.report:
        with open(args.report, encoding="utf-8") as fh:
            compare(args.compare, json.load(fh))
        return 0
    sections = args.section or list(SECTIONS)
    unknown = [s for s in sections if s not in SECTIONS]
    if unknown:
        ap.error(f"unknown section(s): {', '.join(unknown)} (see --list)")
    resolutions = args.res or (["240x240"] if args.quick else [*RESOLUTIONS, EXTRA_RESOLUTION])
    os.makedirs(args.out, exist_ok=True)
    before = snapshot()
    t0 = time.time()
    results = run_jobs(sections, resolutions, args.quick, args.j, args.out)
    after = snapshot()
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    report, opened = merge(results, sections, resolutions, args.quick, time.time() - t0, changed)
    shrunk = shrink_check(report, args.out, args.quick)
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    with open(os.path.join(args.out, "assets_opened.json"), "w", encoding="utf-8") as fh:
        json.dump({"files": len(opened), "opened": dict(sorted(opened.items()))}, fh, indent=1)
    summary(report, opened)
    for line in shrunk:
        print("SHRUNK: " + line)
    if args.compare:
        compare(args.compare, report)
    return 1 if shrunk or any(f["kind"] in ("crash", "hang") for f in report["failures"].values()) else 0


if __name__ == "__main__":
    sys.exit(main())
