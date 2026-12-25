"""
The settings' sections and their rows (the Library's SETTINGS tab,
scenes.library_views.settings): main lists the sections; each other section
lists its rows. A row has a key, a label and a type: "cycle" and "toggle"
rows have ``get`` (the value shown) and ``set`` (``set(increase)``: what
LEFT/RIGHT do); "action" rows are opened by the tab (Change Mode, Replay
Tutorial, Remap Input, Test Graphics, Window Size, Backgrounds...). A row may
name itself as things stand with ``label_now`` (Updates' button) and do its
own work with ``run`` (False: it could not).
"""
import datetime

from core import game_globals, runtime_globals


def get_sections():
    """The sections by key, each with its title and ordered options (built
    when the Settings tab opens)."""
    cfg = game_globals.configuration

    _SCREEN_TIMEOUT_CHOICES = [0, 10, 20, 30, 60, 120]
    _SPRITE_LABELS = {0: "Default", 1: "Color", 2: "HD"}

    def _cycle_timeout(increase):
        cur = cfg.screen_timeout
        try:
            idx = _SCREEN_TIMEOUT_CHOICES.index(cur)
        except ValueError:
            idx = 0
        idx = (idx + (1 if increase else -1)) % len(_SCREEN_TIMEOUT_CHOICES)
        cfg.screen_timeout = _SCREEN_TIMEOUT_CHOICES[idx]

    def _cycle_volume(increase):
        v = cfg.sound_volume + (1 if increase else -1)
        cfg.sound_volume = v % 11

    def _cycle_max_pets(increase):
        v = cfg.max_pets + (1 if increase else -1)
        from core import constants
        new_value = max(1, min(constants.PARTY_LIMIT, v))
        if new_value == cfg.max_pets:
            return
        cfg.max_pets = new_value
        # PET_WIDTH/HEIGHT derive from max_pets — recompute immediately and
        # reload the cached pet sprites so the change doesn't need a reboot.
        # The resolution in force is passed explicitly: on Android it is half
        # the device's and is NOT what the configuration holds, so a
        # no-argument call would resize the whole render surface here.
        from core import runtime_globals as rg
        from core import game_globals
        rg.update_resolution_constants(rg.SCREEN_WIDTH, rg.SCREEN_HEIGHT)
        rg.pet_sprites = {}
        for pet in game_globals.pet_list:
            try:
                pet.load_sprite()
            except Exception as exc:
                rg.game_console.log(f"[Settings] pet sprite reload failed: {exc}")
        try:
            from utils.pet_utils import distribute_pets_evenly
            distribute_pets_evenly()
        except Exception as exc:
            rg.game_console.log(f"[Settings] pet reposition failed: {exc}")

    def _cycle_render_res(increase):
        # Render Res = the 1x-4x internal-resolution multiplier.  Clamp (no
        # wrap) between 1x and 4x.  apply_render_multiplier recomputes the
        # internal resolution proportional to the window and rescales the
        # canvas live; the scene rebuilds its UI when the scale changes
        # (see scene_library.SceneLibrary.update).
        from utils import display_utils
        cur = max(1, min(4, int(round(cfg.resolution_multiplyer or 1))))
        new = max(1, min(4, cur + (1 if increase else -1)))
        if new == cur:
            return
        display_utils.apply_render_multiplier(new)

    def _cycle_sprite_pref(increase):
        v = cfg.sprite_resolution_preference + (1 if increase else -1)
        cfg.sprite_resolution_preference = v % 3
        # Clear sprite cache when preference changes so new sprites will reload
        runtime_globals.pet_sprites = {}
        runtime_globals.game_console.log("[Settings] Sprite preference changed, cache cleared")
    
    def _toggle_old_sprites(increase):
        """Toggle between old sprite loading (with fallback) and new priority-based loading."""
        cfg.enable_old_sprites = not cfg.enable_old_sprites
        # Clear sprite cache when setting changes so new sprites will reload
        runtime_globals.pet_sprites = {}
        runtime_globals.game_console.log(f"[Settings] Old sprites set to {cfg.enable_old_sprites}, cache cleared")

    def _fmt_time(t):
        if t is None:
            return "Off"
        return t.strftime("%H:%M")

    def _change_time(current, increase, end_hour, is_sleep=False):
        time_slots = []
        if is_sleep:
            time_slots.append(datetime.time(12, 30))
            for hour in range(13, 24):
                time_slots.append(datetime.time(hour, 0))
                time_slots.append(datetime.time(hour, 30))
            time_slots.append(datetime.time(0, 0))
        else:
            time_slots.append(datetime.time(0, 30))
            for hour in range(1, end_hour + 1):
                time_slots.append(datetime.time(hour, 0))
                if hour < end_hour:
                    time_slots.append(datetime.time(hour, 30))
        if not time_slots:
            return None
        if current is None:
            return time_slots[0] if increase else None
        try:
            current_idx = time_slots.index(current)
        except ValueError:
            cur_dt = datetime.datetime(2000, 1, 1, current.hour, current.minute)
            current_idx = min(range(len(time_slots)),
                              key=lambda i: abs((datetime.datetime(2000, 1, 1, time_slots[i].hour, time_slots[i].minute) - cur_dt).total_seconds()))
        new_idx = current_idx + (1 if increase else -1)
        if new_idx < 0 or new_idx >= len(time_slots):
            return None
        return time_slots[new_idx]

    def _cycle_wake(increase):
        cfg.wake_time = _change_time(cfg.wake_time, increase, 12, is_sleep=False)

    def _cycle_sleep(increase):
        cfg.sleep_time = _change_time(cfg.sleep_time, increase, 0, is_sleep=True)

    main_options = [
        {"key": "gameplay",     "label": "Gameplay",     "type": "action"},
        {"key": "display",      "label": "Display",      "type": "action"},
        {"key": "audio",        "label": "Audio",        "type": "action"},
        {"key": "input",        "label": "Input",        "type": "action"},
        {"key": "background",   "label": "Backgrounds",  "type": "action"},
        {"key": "unlockables",  "label": "Secrets",      "type": "action"},
    ]
    if runtime_globals.IS_ANDROID:
        main_options.append({"key": "system", "label": "System", "type": "action"})
    from services import update_service
    if update_service.supported():
        main_options.append({"key": "updates", "label": "Updates", "type": "action"})

    sections = [
        {
            "key": "main",
            "title": "SETTINGS",
            "options": main_options,
        },
        {
            "key": "gameplay",
            "title": "GAMEPLAY",
            "options": [
                {"key": "max_pets",      "label": "Max Pets",      "type": "cycle",
                 "get": lambda: str(cfg.max_pets),
                 "set": _cycle_max_pets},
                {"key": "global_wake",   "label": "Wake",          "type": "cycle",
                 "get": lambda: _fmt_time(cfg.wake_time),
                 "set": _cycle_wake},
                {"key": "global_sleep",  "label": "Sleep",         "type": "cycle",
                 "get": lambda: _fmt_time(cfg.sleep_time),
                 "set": _cycle_sleep},
                {"key": "game_mode",     "label": "Change Mode",   "type": "action"},
                {"key": "replay_tutorial", "label": "Replay Tutorial", "type": "action"},
                # The minigames' backgrounds moving a little, and their flashy
                # effects (off: still screens, no particles, as before 1.1).
                # Here, not in Display: nine rows there run under BACK
                {"key": "animated_backgrounds", "label": "Animated BGs", "type": "toggle",
                 "get": lambda: "ON" if cfg.animated_backgrounds else "OFF",
                 "set": lambda inc: setattr(cfg, 'animated_backgrounds', not cfg.animated_backgrounds)},
                {"key": "flashy_animations", "label": "Flashy Effects", "type": "toggle",
                 "get": lambda: "ON" if cfg.flashy_animations else "OFF",
                 "set": lambda inc: setattr(cfg, 'flashy_animations', not cfg.flashy_animations)},
                # Pets of modules that are not fighters (module.json
                # `non_combat`: the DinoKun) battle too; never a Baby I.
                {"key": "non_combat_battles", "label": "All Pets Fight", "type": "toggle",
                 "get": lambda: "ON" if cfg.non_combat_battles else "OFF",
                 "set": lambda inc: setattr(cfg, 'non_combat_battles', not cfg.non_combat_battles)},
            ],
        },
        {
            "key": "display",
            "title": "DISPLAY",
            "options": [
                {"key": "render_res",   "label": "Render Res",    "type": "cycle",
                 "get": lambda: f"{max(1, min(4, int(round(cfg.resolution_multiplyer or 1))))}x",
                 "set": _cycle_render_res},
                {"key": "window_size",  "label": "Window Size",   "type": "action",
                 "enabled": not cfg.fullscreen},
                {"key": "show_clock",    "label": "Show Clock",    "type": "toggle",
                 "get": lambda: "ON" if game_globals.showClock else "OFF",
                 "set": lambda inc: setattr(game_globals, 'showClock', not game_globals.showClock)},
                {"key": "show_fps",      "label": "Show FPS",      "type": "toggle",
                 "get": lambda: "ON" if cfg.show_fps else "OFF",
                 "set": lambda inc: setattr(cfg, 'show_fps', not cfg.show_fps)},
                {"key": "screen_timeout","label": "Timeout",       "type": "cycle",
                 "get": lambda: "OFF" if cfg.screen_timeout == 0 else f"{cfg.screen_timeout}s",
                 "set": _cycle_timeout},
                {"key": "sprite_pref",   "label": "Sprites",       "type": "cycle",
                 "get": lambda: _SPRITE_LABELS.get(cfg.sprite_resolution_preference, "Default"),
                 "set": _cycle_sprite_pref},
                {"key": "old_sprites",   "label": "Old Sprites",    "type": "toggle",
                 "get": lambda: "ON" if cfg.enable_old_sprites else "OFF",
                 "set": _toggle_old_sprites},
            ],
        },
        {
            "key": "audio",
            "title": "AUDIO",
            "options": [
                {"key": "volume",  "label": "Volume",  "type": "cycle",
                 "get": lambda: f"{cfg.sound_volume * 10}%",
                 "set": _cycle_volume},
                # Off: the device's own evolution and xros sounds instead.
                {"key": "evolution_music", "label": "Evolution Music", "type": "toggle",
                 "get": lambda: "OFF" if cfg.disable_evolution_music else "ON",
                 "set": lambda inc: setattr(cfg, 'disable_evolution_music', not cfg.disable_evolution_music)},
                {"key": "battle_music", "label": "Battle Music", "type": "toggle",
                 "get": lambda: "OFF" if cfg.disable_battle_music else "ON",
                 "set": lambda inc: setattr(cfg, 'disable_battle_music', not cfg.disable_battle_music)},
            ],
        },
        {
            "key": "input",
            "title": "INPUT",
            "options": [
                {"key": "remap_input",    "label": "Remap Input",    "type": "action"},
                {"key": "test_graphics",  "label": "Test Graphics",  "type": "action"},
            ],
        },
    ]
    if runtime_globals.IS_ANDROID:
        from services import android_progress
        sections.append({
            "key": "system", "title": "SYSTEM", "options": [
                {"key": "notification_status", "label": "Notifications", "type": "cycle",
                 "get": android_progress.notification_status, "set": lambda inc: None},
                {"key": "notification_settings", "label": "Notification Settings", "type": "action"},
            ],
        })
    if update_service.supported():
        def _run_update():
            _label, run = update_service.action()
            return bool(run) and run()

        rows = [
            {"key": "update_mode", "label": "New Versions", "type": "cycle",
             "get": lambda: update_service.MODE_LABELS[update_service.settings()["mode"]],
             "set": lambda inc: update_service.cycle_mode(1 if inc else -1)},
            {"key": "update_action", "label": "Check Now", "type": "action",
             "label_now": lambda: update_service.action()[0], "run": _run_update},
        ]
        previous = update_service.previous_version()
        if previous:
            rows.append({"key": "update_restore", "label": "Undo Update", "type": "action",
                         "confirm": f"Again: back to {previous}",
                         "run": update_service.restore_previous})
        sections.append({"key": "updates", "title": "UPDATES", "options": rows})
    return {s["key"]: s for s in sections}
