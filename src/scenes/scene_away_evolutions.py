"""
Scene Away Evolutions - Android: evolutions while the game was away.

When the game comes back (a cold start or a resume) and the party evolved
while it was closed (services.android_progress keeps those evolutions in
``runtime_globals.away_evolutions``), the main screen opens this before it
shows the evolved pets (owner, 2026-10-31). It says how many evolutions
happened and lists them; WATCH plays them one after another with the
evolution cutscene, then the main screen; SKIP (or B) goes to the main screen
at once. Either way the pets stay as they are: the cutscene only shows what
already happened.
"""
import pygame

from ui.ui_manager import UIManager
from ui.components.background import Background
from ui.components.title_scene import TitleScene
from ui.components.button import Button
from ui.components.label import Label
from ui.windows.window_background import WindowBackground
from core import runtime_globals
from utils.scene_utils import change_scene
from ui.ui_constants import BASE_RESOLUTION

#: Evolutions listed by name; more are counted on one more line.
LISTED = 4


class SceneAwayEvolutions:
    """The alert before the main screen."""

    def __init__(self) -> None:
        self.ui_manager = UIManager("PURPLE")
        self.ui_manager.set_input_manager(runtime_globals.game_input)
        self.window_background = WindowBackground(False)
        self.evolutions = list(runtime_globals.away_evolutions)
        self.watch_button = None
        self.skip_button = None
        self.setup_ui()
        self.ui_manager.set_focused_component(self.watch_button)
        runtime_globals.game_sound.play("happy")
        runtime_globals.game_console.log(
            f"[SceneAwayEvolutions] {len(self.evolutions)} evolution(s) while away")

    def setup_ui(self):
        ui_width = ui_height = BASE_RESOLUTION
        background = Background(ui_width, ui_height)
        background.set_regions([(0, ui_height, "black")])
        self.ui_manager.add_component(background)
        self.ui_manager.add_component(TitleScene(0, 9, "EVOLUTION"))

        text_colour = self.ui_manager.get_theme_colors().get("text", (255, 255, 255))
        count = len(self.evolutions)
        text = ("While you were away, a Digimon evolved." if count == 1
                else f"While you were away, Digimon evolved {count} times.")
        self.ui_manager.add_component(Label(
            ui_width // 2, 46, text, color_override=text_colour, word_wrap=True,
            max_width=ui_width - 24, center=True, center_lines=True))

        y = 92
        for entry in self.evolutions[:LISTED]:
            self.ui_manager.add_component(Label(
                12, y, f"{entry.get('from', '')} > {entry.get('to', '')}",
                color_override=(255, 255, 255), fixed_width=ui_width - 24, scroll_text=True))
            y += 20
        if count > LISTED:
            self.ui_manager.add_component(Label(
                12, y, f"and {count - LISTED} more", color_override=(170, 170, 170)))

        self.watch_button = Button(
            9, 198, 145, 25, "WATCH", self.on_watch,
            cut_corners={'tl': False, 'tr': False, 'bl': True, 'br': False})
        self.ui_manager.add_component(self.watch_button)
        self.skip_button = Button(
            164, 198, 66, 25, "SKIP", self.on_skip,
            cut_corners={'tl': False, 'tr': False, 'bl': False, 'br': True})
        self.ui_manager.add_component(self.skip_button)

    def on_watch(self):
        """Every evolution in turn (scenes.scene_evolution), then the game."""
        runtime_globals.game_sound.play("menu")
        runtime_globals.evolution_shows.extend(self.evolutions)
        runtime_globals.away_evolutions = []
        change_scene("evolution")

    def on_skip(self):
        runtime_globals.game_sound.play("cancel")
        runtime_globals.away_evolutions = []
        change_scene("game")

    def update(self) -> None:
        self.window_background.update()
        self.ui_manager.update()

    def draw(self, surface: pygame.Surface) -> None:
        self.window_background.draw(surface)
        self.ui_manager.draw(surface)

    def handle_event(self, event) -> None:
        if not isinstance(event, tuple) or len(event) != 2:
            return
        if self.ui_manager.handle_event(event):
            return
        if event[0] == "B":
            self.on_skip()
