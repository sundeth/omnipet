"""Where a frame goes on an Android device, measured inside the app.

For the smoke-test app only (build_smoke_apk.sh runs a probe.py it finds in
its external files folder):

    adb push tests/platform/android/frame_probe.py \
        /sdcard/Android/data/org.omnipet.omnipetsmoketest/files/probe.py
    (start the app, then)  adb logcat -s python | grep "\\[probe\\]"

At start it times the drawing calls the game is made of, at the phone's canvas
and window sizes. Then, every 60 frames: the scene, the frames per second and
the milliseconds of update, draw and present; every 300, the costliest calls
of 30 profiled frames with their callers. Delete the pushed file to stop.
"""
import sys
import time


def _bench():
    import pygame
    window = pygame.display.get_window_size()
    canvas = ((window[0] // 2) & ~1, (window[1] // 2) & ~1)
    target = pygame.Surface(canvas)
    full = pygame.Surface(window)
    opaque = pygame.Surface(canvas).convert()
    clear = pygame.Surface(canvas, pygame.SRCALPHA)
    clear.fill((0, 0, 0, 0))
    mixed = clear.copy()
    mixed.fill((200, 30, 30, 120), (0, 0, canvas[0], canvas[1] // 3))
    solid = pygame.Surface(canvas, pygame.SRCALPHA)
    solid.fill((20, 90, 200, 255))
    rle = mixed.copy()
    rle.set_alpha(255, pygame.RLEACCEL)
    layer = clear.copy()

    def cost(name, call, times=15):
        call()
        start = time.perf_counter()
        for _ in range(times):
            call()
        print(f"[probe] {name:<34} {(time.perf_counter() - start) / times * 1000:7.2f} ms")
    print(f"[probe] window {window}, canvas {canvas}, display masks {pygame.display.get_surface().get_masks()}")
    cost("window fill", lambda: full.fill((0, 0, 0)))
    cost("canvas enlarged in software", lambda: pygame.transform.scale(target, window, full))
    cost("canvas: opaque blit", lambda: target.blit(opaque, (0, 0)))
    cost("canvas: alpha blit, all clear", lambda: target.blit(clear, (0, 0)))
    cost("canvas: alpha blit, third mixed", lambda: target.blit(mixed, (0, 0)))
    cost("canvas: alpha blit, all solid", lambda: target.blit(solid, (0, 0)))
    cost("canvas: the mixed one RLE", lambda: target.blit(rle, (0, 0)))
    cost("canvas: alpha onto alpha", lambda: layer.blit(mixed, (0, 0)))
    cost("flip", pygame.display.flip)


def _install():
    import cProfile
    import pstats
    import vpet
    from utils import android_display
    spent = {"update": 0.0, "draw": 0.0, "present": 0.0}
    state = {"frames": 0, "since": time.perf_counter(), "benched": False, "profile": None, "left": 0}

    def timed(name, call):
        def run(*args, **kwargs):
            start = time.perf_counter()
            try:
                return call(*args, **kwargs)
            finally:
                spent[name] += time.perf_counter() - start
        return run
    game_class = vpet.VirtualPetGame
    game_class.draw = timed("draw", game_class.draw)
    present = timed("present", android_display.present)
    update = timed("update", game_class.update)

    def framed_update(self, *args, **kwargs):
        if not state["benched"]:
            state["benched"] = True
            try:
                _bench()
            except Exception as error:
                print("[probe] bench failed:", error)
            state["since"] = time.perf_counter()
        state["scene"] = type(self.scene).__name__
        return update(self, *args, **kwargs)

    def framed_present(canvas):
        present(canvas)
        state["frames"] += 1
        if state["profile"] is not None:
            state["left"] -= 1
            if state["left"] <= 0:
                state["profile"].disable()
                _report(state["profile"], pstats)
                state["profile"] = None
                state["since"] = time.perf_counter()
                for key in spent:
                    spent[key] = 0.0
                state["frames"] = 1
            return
        if state["frames"] % 60 == 0:
            now = time.perf_counter()
            parts = "  ".join(f"{k} {v / 60 * 1000:.1f}" for k, v in spent.items())
            print(f"[probe] {state.get('scene')}: {60 / (now - state['since']):.1f} fps  {parts} ms")
            state["since"] = now
            for key in spent:
                spent[key] = 0.0
        if state["frames"] % 300 == 0:
            state["profile"], state["left"] = cProfile.Profile(), 30
            state["profile"].enable()
    game_class.update = framed_update
    android_display.present = framed_present
    print("[probe] installed")


def _report(profile, pstats):
    stats = pstats.Stats(profile).stats

    def label(key):
        return f"{key[0].replace(chr(92), '/').rsplit('/', 1)[-1]}:{key[1]} {key[2]}"
    rows = sorted(stats.items(), key=lambda kv: -kv[1][2])[:6]
    for key, (_cc, calls, own, _total, callers) in rows:
        print(f"[probe]   {own / 30 * 1000:6.2f} ms/frame {calls / 30:6.1f} calls  {label(key)}")
        for who, (_c, n, t, _t) in sorted(callers.items(), key=lambda kv: -kv[1][2])[:6]:
            print(f"[probe]          {t / 30 * 1000:6.2f} ms {n / 30:5.1f} from {label(who)}")


class _WhenLoaded:
    """Installs once main_android has imported vpet: the game's own modules
    are configured there first."""

    def find_spec(self, name, path=None, target=None):
        if name == "scenes.scene_boot":
            return None
        vpet = sys.modules.get("vpet")
        if vpet is not None and hasattr(vpet, "VirtualPetGame"):
            sys.meta_path.remove(self)
            _install()
        return None


sys.meta_path.insert(0, _WhenLoaded())
