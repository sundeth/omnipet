"""
The old Connect scene's views (the scene itself, scene_connect.py, and its
hub menu were removed 2026-11-21; backed up under utilities/backups/src/scenes/).

What is left is imported by its own module path: the Battle scene's LINK
screens drive dcom_view, wificom_view, wifi_hosting_view, discord_view and
battle_confirm_view as cores (battle_views.link_core) and show xros_view and
link_dialog_view as they were; its ARENA screens use the arena views'
helpers (battle_views.arena_data, arena_screens).
"""
