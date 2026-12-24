"""
The old Connect scene's views (the scene itself, scene_connect.py, and its
hub menu were removed 2026-11-21; backed up under utilities/backups/src/scenes/).

What is left is imported by its own module path: the Battle scene's LINK
screens drive dcom_view, wificom_view, wifi_hosting_view, discord_view and
battle_confirm_view as cores (battle_views.link_core) and show xros_view and
link_dialog_view as they were; its ARENA screens use the arena views'
helpers (battle_views.arena_data, arena_screens).

The cores draw nothing: since 2026-11-29 they hold what their screens read
(a status line, whether START is offered) in ``Line``s instead of the 1.0
labels, menus and buttons they built and never showed.
"""


class Line:
    """What a core tells its screen: a line of text, shown or not, enabled
    or not (link_core.text_of / shown / enabled read it). Nothing draws it."""

    def __init__(self, text="", visible=True, enabled=True):
        self.text = text
        self.visible = visible
        self.enabled = enabled

    def set_text(self, text):
        self.text = "" if text is None else str(text)

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
