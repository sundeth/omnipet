"""
Base Scene - the frame every reworked scene shares (UI rework 3.0: the
owner's mockup utilities/UIRework3.0/BaseScene.png, the rules in
utilities/claude/docs/ui-rework.md).

On the 240 canvas:

    y 0-20     TitleBar flush with the top-left corner; EXIT in the top-right
               corner and, for a scene with levels, BACK left of it
    y 24-223   the scene's own content (content_rect())
    y 227-239  the description bar (DescriptionBar: the Connect menu's
               TooltipBar in the frame's look): the description of the focused
               control (its ``description``) while focus shows, otherwise the
               scene's own (set_description); a scene may go without
               (HAS_DESCRIPTION)

A scene sets THEME, TITLE, HAS_BACK and HAS_DESCRIPTION, builds its content in
setup_content(), and overrides on_back() where BACK steps back inside it and
on_leave() for what it keeps when it is left. header_buttons() adds the
scene's own header actions (FrameButtons, each HeaderButton.WIDTH wide), left
of BACK/EXIT in the order given right to left (training's LOOP). EXIT always leaves for
EXIT_SCENE (the main screen); B is BACK where there is one, otherwise EXIT.
"""
import pygame

from core import runtime_globals
from ui.ui_manager import UIManager
from ui.ui_constants import BASE_RESOLUTION
from ui.components.background import Background
from ui.components.title_bar import TitleBar
from ui.components.header_button import HeaderButton
from ui.components.description_bar import DescriptionBar
from ui.windows.window_background import WindowBackground
from utils.scene_utils import change_scene


class SceneBackdrop(Background):
    """The frame's background: the scene's faint motif (ui.scene_backdrop),
    drawn once into the static UI layer."""

    def render(self):
        from ui import scene_backdrop
        picture = scene_backdrop.backdrop(self.manager, getattr(self.manager, "scene_motif", None))
        if picture.get_size() != self.rect.size:
            return super().render()
        return picture.copy()


class BaseScene:
    #: UIManager theme; the frame takes its colours from it (ui.scene_palette).
    THEME = "BLUE"
    TITLE = ""
    #: The faint motif behind the content (ui.scene_backdrop.MOTIFS: "dots",
    #: "grid", "hatch"; None for a plain background): a scene's own, in its
    #: theme's tones (owner, 2026-11-10)
    MOTIF = "dots"
    #: A BACK button left of EXIT (a scene with levels to step back through).
    HAS_BACK = False
    #: The description bar along the bottom.
    HAS_DESCRIPTION = True
    #: Where EXIT goes.
    EXIT_SCENE = "game"

    #: Frame layout at 1x: EXIT's gap to the right edge, and the gap between
    #: the title bar and the buttons and between the buttons.
    EDGE_MARGIN = 4
    HEADER_GAP = 10
    CONTENT_TOP = 24
    CONTENT_BOTTOM = 224          # exclusive; the description bar's line is at 227

    def __init__(self) -> None:
        self.ui_manager = UIManager(self.THEME)
        # The game's background, seen where the screen is larger than the UI.
        self.window_background = WindowBackground(False)
        self.title = self.TITLE
        self.title_bar = None
        self.back_button = None
        self.exit_button = None
        self.description_bar = None
        #: The scene's own description, shown when no focused control has one.
        self.description = ""

        self.ui_manager.scene_motif = self.MOTIF
        self.background = SceneBackdrop(BASE_RESOLUTION, BASE_RESOLUTION)
        self.background.set_regions([(0, BASE_RESOLUTION, "black")])
        self.ui_manager.add_component(self.background)
        # Content first: the first focusable component added takes the focus,
        # and that should be the scene's own, not BACK.
        self.setup_content()
        self._build_frame()

    # ------------------------------------------------------------ layout
    def content_rect(self) -> pygame.Rect:
        """The area the scene's content may use, in 1x coordinates."""
        bottom = self.CONTENT_BOTTOM if self.HAS_DESCRIPTION else BASE_RESOLUTION
        return pygame.Rect(0, self.CONTENT_TOP, BASE_RESOLUTION, bottom - self.CONTENT_TOP)

    def setup_content(self) -> None:
        """Add the scene's own components (override)."""

    def _build_frame(self) -> None:
        x = BASE_RESOLUTION - self.EDGE_MARGIN - HeaderButton.WIDTH
        self.exit_button = HeaderButton(x, 0, "exit", self.on_exit)
        if self.HAS_BACK:
            x -= self.HEADER_GAP + HeaderButton.WIDTH
            self.back_button = HeaderButton(x, 0, "back", self.on_back)
        extras = list(self.header_buttons())
        for button in extras:
            x -= self.HEADER_GAP + HeaderButton.WIDTH
            button.set_position(x, 0)
        self.title_bar = TitleBar(self.title, x - self.HEADER_GAP)
        self.ui_manager.add_component(self.title_bar)
        for button in reversed(extras):
            self.ui_manager.add_component(button)
        if self.back_button:
            self.ui_manager.add_component(self.back_button)
        self.ui_manager.add_component(self.exit_button)
        if self.HAS_DESCRIPTION:
            self.description_bar = DescriptionBar()
            self.ui_manager.add_component(self.description_bar)

    def header_buttons(self):
        """The scene's own header buttons, right to left from BACK/EXIT
        (override; their x is set here)."""
        return ()

    def set_title(self, text) -> None:
        self.title = text
        if self.title_bar:
            self.title_bar.set_text(text)

    def set_description(self, text) -> None:
        """The scene's own description (long text scrolls), shown when no
        focused control has one."""
        self.description = text or ""
        self._show_description()

    def _show_description(self) -> None:
        if not self.description_bar:
            return
        text = ""
        manager = self.ui_manager
        if 0 <= manager.focused_index < len(manager.focusable_components):
            focused = manager.focusable_components[manager.focused_index]
            if focused.visible and focused.focus_visible():
                text = getattr(focused, "description", "") or ""
        self.description_bar.set_text(text or self.description)

    # ------------------------------------------------------------ leaving
    def on_back(self) -> None:
        """BACK and B: one step back. At a scene's first level that is
        leaving it, as EXIT does; a scene with levels overrides this."""
        self.on_exit()

    def on_exit(self) -> None:
        """EXIT: leave for EXIT_SCENE."""
        runtime_globals.game_sound.play("cancel")
        self.leave()

    def leave(self, scene=None) -> None:
        """Change to *scene* (EXIT_SCENE by default), after on_leave()."""
        self.on_leave()
        change_scene(scene or self.EXIT_SCENE)

    def on_leave(self) -> None:
        """Called before the scene is left (override)."""

    # ------------------------------------------------------------ loop
    def update(self) -> None:
        self.window_background.update()
        self.ui_manager.update()
        self._show_description()

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((0, 0, 0))
        self.window_background.draw(surface)
        self.ui_manager.draw(surface)

    def handle_event(self, event) -> bool:
        """The UI first; then B, which is BACK where the scene has one,
        otherwise EXIT."""
        if self.ui_manager.handle_event(event):
            return True
        event_type, _ = event
        if event_type == "B":
            # B presses the button it stands for (ui.press: what it does
            # comes when the press is over); a hidden BACK is asked directly
            button = self.back_button if self.back_button is not None else self.exit_button
            if button is not None and button.visible and button.enabled:
                button.activate()
            elif self.back_button is not None:
                self.on_back()
            else:
                self.on_exit()
            return True
        return False
