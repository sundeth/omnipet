"""
Scene Away Evolutions - Android: evolutions while the game was away.

When the game comes back (a cold start or a resume) and the party evolved
while it was closed (services.android_progress keeps those evolutions in
``runtime_globals.away_evolutions``), the main screen opens this before it
shows the evolved pets (owner, 2026-10-31). It lists them; WATCH plays them
one after another with the evolution cutscene, then the main screen; SKIP (or
B) goes to the main screen at once. Either way the pets stay as they are: the
cutscene only shows what already happened.

UI rework 3.0 (2026-11-21, system_mockups.py, AWAY): the frame without EXIT
(SKIP is the way out), each evolution a plate with its two Digimon.
"""
import pygame

from core import constants, runtime_globals
from models.animation import PetFrame
from scenes.base_scene import BaseScene
from ui import library_kit as kit
from ui import pixel_art
from ui.components.component import UIComponent
from ui.components.frame_button import FrameButton
from utils import pet_formats
from utils.module_utils import get_module
from utils.scene_utils import change_scene

#: Evolutions listed; more are counted on one more line.
LISTED = 4


def _frames(module_name, name):
    """A Digimon's two idle frames at its own pixels (None without art)."""
    module = get_module(module_name) if module_name else None
    if module is None or not name:
        return None
    try:
        from utils.sprite_utils import load_pet_sprites
        sprites = load_pet_sprites(name, module.folder_path, getattr(module, "name_format", "$_dmc"),
                                   primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
                                   secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"))
    except Exception as exc:
        runtime_globals.game_console.log(f"[SceneAwayEvolutions] {name}: {exc}")
        return None
    first = sprites.get(PetFrame.IDLE1.value) if sprites else None
    if first is None:
        return None
    second = sprites.get(PetFrame.IDLE2.value) or first
    return [pixel_art.fit_whole(pixel_art.native_pixels(f.convert_alpha()), 32) for f in (first, second)]


class AwayList(UIComponent):
    """A plate an evolution: from, to, and their Digimon on their idle frames."""

    RECT = (0, 24, 240, 170)
    ROW, STEP = 37, 39

    def __init__(self, evolutions):
        super().__init__(*self.RECT)
        self.is_dynamic = True
        self.rows = [(e.get("from", ""), e.get("to", ""), _frames(e.get("module"), e.get("from")),
                      _frames(e.get("module"), e.get("to"))) for e in evolutions[:LISTED]]
        self.more = max(0, len(evolutions) - LISTED)
        self.t = 0.0
        self._key = None

    def update(self):
        self.t += 1.0 / max(1, constants.FRAME_RATE)
        arriving = self.t < 0.3 + len(self.rows) * 0.09
        key = int(self.t * 2)
        if arriving or key != self._key:
            self._key = key
            self.needs_redraw = True

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        canvas = pygame.Surface(self.RECT[2:], pygame.SRCALPHA)
        if self.manager:
            P = kit.palette(self.manager)
            beat = int(self.t * 2) % 2
            for i, (before, after, old, new) in enumerate(self.rows):
                grow = kit.ease((self.t - i * 0.09) / 0.22)
                r = pygame.Rect(6 + int((1 - grow) * 10), 3 + i * self.STEP, 228, self.ROW)
                kit.plate(canvas, r, P)
                for frames, x in ((old, r.x + 4), (new, r.right - 36)):
                    if frames:
                        picture = frames[beat]
                        canvas.blit(picture, (x + (32 - picture.get_width()) // 2,
                                              r.bottom - 3 - picture.get_height()))
                # between the two Digimon, the longest names whole
                room = r.w - 74
                kit.T(canvas, before, r.centerx, r.y + 8, P["dim"], "c", maxw=room)
                width = min(room - 6, kit.twidth(after))
                kit.arrow(canvas, r.centerx - width // 2 - 1, r.y + 25, 1, P["title"], 3)
                kit.T(canvas, after, r.centerx + 3, r.y + 22, P["text"], "c", maxw=room - 6)
            if self.more:
                kit.T(canvas, f"AND {self.more} MORE", 120, 3 + LISTED * self.STEP + 1, P["dim"], "c")
        return pixel_art.upscale(canvas, scale)


class SceneAwayEvolutions(BaseScene):
    """The alert before the main screen."""

    THEME = "GRAY"
    TITLE = "WHILE AWAY"

    def __init__(self) -> None:
        self.evolutions = list(runtime_globals.away_evolutions)
        self.list = None
        self.watch_button = None
        self.skip_button = None
        super().__init__()
        self.ui_manager.set_input_manager(runtime_globals.game_input)
        self.exit_button.visible = self.exit_button.focusable = False
        self.ui_manager.set_focused_component(self.watch_button)
        runtime_globals.game_sound.play("happy")
        runtime_globals.game_console.log(
            f"[SceneAwayEvolutions] {len(self.evolutions)} evolution(s) while away")

    def setup_content(self):
        self.list = AwayList(self.evolutions)
        self.ui_manager.add_component(self.list)
        self.watch_button = FrameButton(6, 200, 140, "WATCH", callback=self.on_watch)
        self.watch_button.centered = True
        self.watch_button.label_role = "icon"
        self.watch_button.description = "Play every evolution"
        self.ui_manager.add_component(self.watch_button)
        self.skip_button = FrameButton(154, 200, 80, "SKIP", callback=self.on_skip)
        self.skip_button.centered = True
        self.skip_button.label_role = "icon"
        self.skip_button.description = f"Go to your {pet_formats.noun()}"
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

    def handle_event(self, event) -> bool:
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        if event[0] == "B":
            self.skip_button.activate()
            return True
        return bool(self.ui_manager.handle_event(event))
