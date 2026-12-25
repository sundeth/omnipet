"""
A reworked LINK screen driving an old view's logic (UI rework 3.0,
2026-11-17): the serial exchange of D-Com, the WiFiCom service, the local
network, the Discord rooms and the battle handshake stay in their views
(connect_views: DComView, WiFiComView, WifiHostingView, DiscordView,
BattleConfirmView), which have been tested against fakes and hardware. The
Battle scene shows them as the owner approved from the mockups: a
CoreScreen builds the old view (its *core*) on a ProxyUI, reads its state
and draws its own screen on the frame, and turns its own tiles into the
core's actions.

The cores draw nothing: what a screen reads of them (a status line,
whether START is offered) they hold in ``connect_views.Line``s, read with
text_of / shown / enabled; their 1.0 labels, menus and buttons, built and
never shown, went on 2026-11-29.

ProxyUI is the UI manager the core is given: while the charge minigame runs
(``forwarding()``) what is added goes to the real UI manager, so the
minigame's own touch buttons work; anything added otherwise is kept on the
proxy and never drawn. Its ``change_view`` calls are routed by the Battle
scene (scene_battle: the old names land on the reworked screens).
"""

from core import runtime_globals
from scenes.battle_views.link_common import FramedScreen


class ProxyUI:
    """The UI manager an old view's logic is given inside a reworked
    screen (see the module doc)."""

    def __init__(self, real, forwarding):
        self._real = real
        self._forwarding = forwarding
        self.components = []

    def add_component(self, component):
        if self._forwarding():
            return self._real.add_component(component)
        if component not in self.components:
            self.components.append(component)
        return component

    def remove_component(self, component):
        if component in self.components:
            self.components.remove(component)
        elif component in getattr(self._real, "components", []):
            self._real.remove_component(component)

    def set_focused_component(self, component):
        if self._forwarding() and component in getattr(self._real, "components", []):
            return self._real.set_focused_component(component)
        return True

    def __getattr__(self, name):
        return getattr(self._real, name)


def text_of(component):
    """A core's line's text ("" when there is none)."""
    if component is None:
        return ""
    for attr in ("text", "_text", "label"):
        value = getattr(component, attr, None)
        if isinstance(value, str):
            return value
    return ""


def shown(component):
    return component is not None and getattr(component, "visible", True)


def enabled(component):
    return shown(component) and getattr(component, "enabled", True)


class CoreScreen(FramedScreen):
    """A framed screen over an old view (``self.core``). Subclasses give
    ``make_core(proxy, change_view)``, ``shape()`` (a key of the core's
    state: the tiles are rebuilt when it changes) and the usual layout(),
    card(), act() and decor()."""

    def setup(self, **kwargs):
        self.proxy = ProxyUI(self.scene.ui_manager, self._minigame_running)
        self._goto = None
        self.core = self.make_core(self.proxy, self._core_change_view, **kwargs)
        self._shape = None
        self._hidden = False

    def make_core(self, proxy, change_view, **kwargs):
        raise NotImplementedError

    def shape(self):
        return None

    def minigame(self):
        """The core's charge minigame while it runs, or None."""
        core = getattr(self, "core", None)
        if core is not None and getattr(core, "phase", None) == "minigame":
            return getattr(core, "minigame", None)
        return None

    def _minigame_running(self):
        core = getattr(self, "core", None)
        return core is not None and getattr(core, "phase", None) == "minigame"

    def _core_change_view(self, view, **kwargs):
        """The core leaves: on the next frame (it may be inside its update)."""
        self._goto = (view, kwargs)

    # ------------------------------------------------------------ loop
    def tick(self, ms):
        if self._goto is not None:
            view, kwargs = self._goto
            self._goto = None
            self.change_view(view, **kwargs)
            return
        try:
            self.core.update()
        except Exception as exc:  # pylint: disable=broad-except
            import traceback
            runtime_globals.game_console.log(f"[{type(self).__name__}] core update: {exc}\n{traceback.format_exc()}")
        if self._goto is not None:
            return
        running = self._minigame_running()
        if running != self._hidden:
            self._hidden = running
            for component in (self.grid, self.strip.selector if self.strip else None):
                if component is not None:
                    component.visible = not running
                    component.focusable = not running
            self.ui_manager.master_ui_dirty = True
        shape = self.shape()
        if shape != self._shape:
            self._shape = shape
            self.refresh()
            self.scene.set_description(self.screen_text())

    def draw(self, surface):
        game = self.minigame()
        if game is not None:
            self.core.draw(surface)

    def handle_event(self, event):
        if self._minigame_running():
            if not isinstance(event, tuple) or len(event) != 2:
                return False
            # B and the frame's BACK / EXIT cancel the link mid-charge, as
            # everywhere in the scene: the scene presses BACK, whose on_back
            # stops the charge (the cores listened for an "ESC" no input
            # sends, and the charge took every key and tap; 2026-11-24).
            # X still commits the charge at what it has reached.
            if event[0] == "B" or self._on_frame_button(event):
                return False
            handled = self.core.handle_event(event)
            # The minigame's own touch buttons are on the real UI manager
            if event[0] in ("LCLICK", "MOUSE_MOTION", "LCLICK_UP", "DRAG_START", "DRAG_MOTION", "DRAG_END"):
                return bool(handled)
            return True
        return super().handle_event(event)

    def _on_frame_button(self, event):
        """Whether a click or tap lands on the title bar's BACK or EXIT."""
        event_type, data = event
        if event_type not in ("LCLICK", "LCLICK_UP"):
            return False
        pos = data.get("pos") if isinstance(data, dict) else None
        if pos is None:
            return False
        for button in (getattr(self.scene, "back_button", None), getattr(self.scene, "exit_button", None)):
            if button is not None and button.visible and button.rect.collidepoint(pos):
                return True
        return False

    def cleanup(self):
        try:
            self.core.cleanup()
        except Exception as exc:  # pylint: disable=broad-except
            runtime_globals.game_console.log(f"[{type(self).__name__}] core cleanup: {exc}")
        if self._hidden:
            for component in (self.grid, self.strip.selector if self.strip else None):
                if component is not None:
                    component.visible = True
        super().cleanup()

    def moving(self, ms):
        return True

