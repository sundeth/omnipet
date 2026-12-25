"""python-for-android's pygame recipe, with pygame's NEON blitters compiled in.

pygame ships vector code for its alpha blits (the desktop builds use the SSE2
form of it), but on ARM only when PG_ENABLE_ARM_NEON is defined, and p4a does
not define it. Without it every see-through blit goes through a per-pixel C
loop: 30-40 ms for one 640x360 picture inside the app, the game at 16 fps on a
mid-range phone (2026-12-25). The picture is the desktop's either way.

buildozer.spec's p4a.local_recipes points here; build_android.ps1 and
tests/platform/android/build_smoke_apk.sh copy the folder beside the spec and
rebuild pygame when its cached build was made without this
(p4a_recipes/refresh.sh).
"""
import importlib.util
import os

import pythonforandroid

_path = os.path.join(os.path.dirname(pythonforandroid.__file__), "recipes", "pygame", "__init__.py")
_spec = importlib.util.spec_from_file_location("omnipet_upstream_pygame_recipe", _path)
_upstream = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_upstream)


class PygameNeonRecipe(_upstream.Pygame2Recipe):
    name = "pygame"

    def get_recipe_env(self, arch):
        env = super().get_recipe_env(arch)
        if arch.arch == "arm64-v8a":        # NEON is part of every arm64 CPU
            env["CFLAGS"] = env.get("CFLAGS", "") + " -DPG_ENABLE_ARM_NEON=1"
        return env


recipe = PygameNeonRecipe()
