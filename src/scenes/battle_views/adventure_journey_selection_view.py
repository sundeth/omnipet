"""
AdventureJourneySelectionView - Journey selection for adventure battles
Between the module and its areas when the module has more than one
adventure journey the player can enter (DMX: XA/XB, XC/XD, XE/XF; models.
journey). Shows the journeys' icons, the selected one's progress, GO and BACK.
"""
import random

import pygame
from ui.ui_manager import UIManager
from ui.components.title_scene import TitleScene
from ui.components.button import Button
from ui.components.background import Background
from ui.components.image import Image
from ui.components.adventure_panel import AdventurePanel
from ui.components.toggle_button import ToggleButton
from ui.components.button_group import ButtonGroup
from ui.ui_constants import BASE_RESOLUTION
from core import runtime_globals, game_globals
from utils import journey_progress
from utils.asset_utils import image_load
from utils.pet_utils import get_battle_targets


class AdventureJourneySelectionView:
    """Adventure journey selection view."""

    PER_PAGE = 4

    def __init__(self, ui_manager: UIManager, change_view_callback, module, journey=None):
        self.ui_manager = ui_manager
        self.change_view = change_view_callback
        self.module = module
        self.journeys = module.available_adventure_journeys()
        # *journey*: the one the player comes back from (its areas' BACK)
        came_from = next((j for j in self.journeys if journey is not None and j.id == journey), None)
        self.selected = came_from or journey_progress.preferred(module, get_battle_targets()) or (
            self.journeys[0] if self.journeys else None)
        self.page = self.journeys.index(self.selected) // self.PER_PAGE if self.selected in self.journeys else 0

        self.background = None
        self.title_scene = None
        self.adventure_panel = None
        self.go_button = None
        self.selection_image = None
        self.buttons = []
        self.button_group = ButtonGroup()
        self.more_button = None
        self.back_button = None
        self._setup_ui()

    def _setup_ui(self):
        ui_width = ui_height = BASE_RESOLUTION
        self.background = Background(ui_width, ui_height)
        self.background.set_regions([(0, ui_height, "black")])
        self.ui_manager.add_component(self.background)

        self.title_scene = TitleScene(0, 9, "JOURNEY")
        self.ui_manager.add_component(self.title_scene)

        self.adventure_panel = AdventurePanel(8, 43, 165, 55)
        self.ui_manager.add_component(self.adventure_panel)

        self.go_button = Button(179, 43, 52, 55, "", self._on_go, cut_corners={},
                                decorators=["Battle_BattleGo"])
        self._make_navigable(self.go_button)
        self.ui_manager.add_component(self.go_button)

        self.selection_image = Image(0, 99, 240, 89)
        art = self.ui_manager.load_sprite_integer_scaling("Battle", "ModuleSelection", "")
        if art:
            self.selection_image.set_image(image_surface=art)
        self.ui_manager.add_component(self.selection_image)

        # One toggle button per journey, four to a page, as the modules are
        button_size, spacing, start_x, start_y = 56, 1, 6, 120
        for i, journey in enumerate(self.journeys):
            x = start_x + (i % self.PER_PAGE) * (button_size + spacing)
            button = ToggleButton(x, start_y, button_size, button_size, "",
                                  on_toggle=lambda btn, tog, j=journey: self._on_toggled(j, tog))
            button.journey = journey
            try:
                icon = image_load(self.module.journey_icon_path(journey)).convert_alpha()
                size = (button_size - 4) * self.ui_manager.ui_scale
                button.icon_sprite = pygame.transform.scale(icon, (size, size))
            except Exception as e:
                runtime_globals.game_console.log(f"[AdventureJourneySelectionView] icon of {journey.id}: {e}")
                button.icon_sprite = None
            self._make_navigable(button)
            button.visible = False
            self.buttons.append(button)
            self.button_group.add_button(button)
            self.ui_manager.add_component(button)

        if len(self.journeys) > self.PER_PAGE:
            self.more_button = Button(85, 198, 56, 25, "MORE", self._on_more,
                                      cut_corners={'tl': False, 'tr': False, 'bl': True, 'br': False})
            self.ui_manager.add_component(self.more_button)
        self.back_button = Button(151, 198, 80, 25, "BACK", self._on_back,
                                  cut_corners={'tl': False, 'tr': False, 'bl': False, 'br': True})
        self.ui_manager.add_component(self.back_button)

        self._show_page()
        if self.selected is not None:
            button = next(b for b in self.buttons if b.journey is self.selected)
            button.set_toggled(True, silent=True)
            self._show(self.selected)
        if self.go_button:
            self.ui_manager.set_focused_component(self.go_button)

    def _show_page(self):
        first = self.page * self.PER_PAGE
        for i, button in enumerate(self.buttons):
            button.visible = first <= i < first + self.PER_PAGE
            button.needs_redraw = True

    def _show(self, journey):
        area, round_num = journey_progress.position(journey)
        self.adventure_panel.set_module(self.module, area, round_num, journey.round_counts(), journey=journey)

    def _on_toggled(self, journey, toggled):
        if toggled:
            runtime_globals.game_sound.play("menu")
            self.selected = journey
            self._show(journey)

    def _make_navigable(self, button):
        """LEFT/RIGHT go through the journeys instead of moving focus."""
        original = button.handle_event

        def _handle(event):
            event_type, _ = event
            if event_type in ("LEFT", "RIGHT"):
                self._navigate(-1 if event_type == "LEFT" else 1)
                return True
            return original(event)
        button.handle_event = _handle

    def _navigate(self, direction):
        if not self.buttons:
            return
        index = self.journeys.index(self.selected) if self.selected in self.journeys else 0
        index = (index + direction) % len(self.buttons)
        if index // self.PER_PAGE != self.page:
            self.page = index // self.PER_PAGE
            self._show_page()
        self.buttons[index].set_toggled(True)
        self.ui_manager.set_focused_component(self.buttons[index])

    def _on_more(self):
        pages = (len(self.journeys) + self.PER_PAGE - 1) // self.PER_PAGE
        self.page = (self.page + 1) % max(1, pages)
        self._show_page()
        runtime_globals.game_sound.play("menu")

    def _on_go(self):
        journey = self.selected
        if journey is None:
            runtime_globals.game_sound.play("cancel")
            return
        runtime_globals.game_sound.play("menu")
        start_journey(self.module, journey, self.change_view)

    def _on_back(self):
        runtime_globals.game_sound.play("cancel")
        self.change_view("adventure_module_selection")

    def cleanup(self):
        for component in [self.background, self.title_scene, self.adventure_panel, self.go_button,
                          self.selection_image, self.more_button, self.back_button] + self.buttons:
            if component:
                self.ui_manager.remove_component(component)

    def update(self):
        pass

    def draw(self, surface: pygame.Surface):
        pass

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return
        if event[0] == "B":
            self._on_back()


def start_journey(module, journey, change_view):
    """Go into *journey*: a "Random" one fights a random round at once (its
    entry fee paid), any other opens its areas."""
    if journey.style == "Random":
        spots = [(a.area, r.round) for a in journey.areas for r in a.rounds if not r.feeding]
        if not spots:
            runtime_globals.game_sound.play("cancel")
            return
        area, round_num = random.choice(spots)
        from scenes.battle_views.adventure_area_selection_view import pay_entry_or_refuse
        if not pay_entry_or_refuse(module, area, round_num, journey):
            return
        game_globals.last_adventure_module = module.name
        game_globals.save()
        change_view("adventure_battle", module=module, area=area, round_num=round_num, journey=journey.id)
        return
    change_view("adventure_area_selection", module=module, journey=journey.id)
