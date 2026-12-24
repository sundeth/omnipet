"""
Pet Selector Component - Displays pets in hexagonal cells arranged horizontally

Drawn at 1x and scaled whole (UI rework 3.0, ui.pixel_art): each cell is a
bevelled hexagon in the theme's panel colours (ui.scene_palette), light on its
upper-left edges and dark on its lower-right like the frame buttons. Pet art is
reduced to its own pixel grid (16x16 dots for Dot and Color) and drawn at the
largest whole multiple that fits the cell (owner, 2026-11-07: pet sprites
always at whole scales, 1x being 16x16).

Opt-in, for scenes that want them (the inventory):
    pet_scale         a fixed whole scale of the 16x16 art (2: 32x32 pets in
                      hexagons of radius 20). Pets that do not fit scroll: the
                      first and last slots become arrows, and moving the focus
                      past the edge scrolls too, as do the wheel over the strip
                      and a drag or swipe sideways along it (a cell a step;
                      owner, 2026-11-24)
    mode_cell         a last hexagon showing the selection mode (set_mode:
                      ALL, ONLY, SEL, or "pick": n of a number), each with its
                      icon; activating it calls mode_callback. Hidden with a
                      single pet. Its focus index is len(pets)
    show_hearts_row   hearts (set_hearts) right under each pet, inside its
                      hexagon; the pet moves up to make room. A heart
                      "full+N" is a round past the last heart (the iC's
                      stomach: ui.hearts colours it)
    animate           idle/nap frames, a HAPPY hop or a NOPE shake when a cell
                      is enabled or left out, brightness fading between states
                      (staggered with set_enabled_pets(..., stagger=frames)),
                      hearts appearing one by one, arrows and mode pressed in
    excluded_pets     cells the player left out (set_excluded_pets): sunken,
                      their pet darkened
"""
import pygame
import math
from ui.components.component import UIComponent
from core import runtime_globals
import core.constants as constants
from models.animation import PetFrame, FRAME_FALLBACKS
from ui import hearts as heart_layers
from ui import pixel_art
from ui import press as ui_press
from ui.scene_palette import scene_palette, dim, theme_colors
from ui.ui_constants import TEXT_FONT
from utils.asset_utils import image_load, base_font

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)

#: Pet brightness (multiply) at level 0 (left out) and 1 (enabled); a
#: disabled pet is at level 0.5.
_DARK, _BRIGHT = 70, 255
#: The fill of a gauge under a pet (training's Reliability): the hearts' pink
GAUGE_COLOR = (255, 80, 139)

#: Selection modes of the mode cell: label and icon sprite. "pick" shows how
#: many of the number it needs are picked instead of a label.
MODES = {
    "all": ("ALL", "Icon_All"),
    "only": ("ONLY", "Icon_Need_Off"),
    "sel": ("SEL", "Icon_Sel"),
    "pick": (None, "Icon_Pick"),
}

_heart_sprites = {}


def _hearts(size):
    """The main screen's hearts (assets/Heart *.png) at *size* x *size*."""
    if size not in _heart_sprites:
        sprites = {}
        for kind, path in (("full", constants.HEART_FULL_ICON_PATH),
                           ("half", constants.HEART_HALF_ICON_PATH),
                           ("empty", constants.HEART_EMPTY_ICON_PATH)):
            try:
                sprites[kind] = pygame.transform.scale(image_load(path).convert_alpha(), (size, size))
            except (pygame.error, FileNotFoundError):
                sprites[kind] = None
        _heart_sprites[size] = sprites
    return _heart_sprites[size]


class PetSelector(UIComponent):
    #: Hearts under a pet (1x): four of them span the 32x32 pet
    HEART_SIZE = 8
    #: The art grid every pet sprite is a whole multiple of
    ART_SIZE = 16

    def __init__(self, x, y, width, height):
        super().__init__(x, y, width, height)

        # Pet data
        self.pets = []
        self.enabled_pets = []  # List of pet indices that are enabled
        self._selected_pets = []  # List of pet indices that are selected (internal)
        #: How many may be held at once, or None for no limit.
        #:
        #: **The cap belongs here and not only in the label.** The view that
        #: owns this knew its own `max_pets` and said so in its instructions
        #: -- "Select 1 pet for DCom battle" -- while the selector happily
        #: took as many as were clicked, and the confirm sent all of them. A
        #: DCom or WiFiCom battle is one pet against one toy, and the packets
        #: only ever describe the first.
        self.max_selection = None
        #: Pet indices the player left out (drawn sunken and dark).
        self.excluded_pets = []
        #: index -> the hearts under that pet ("full"/"half"/"empty"), or None
        self.hearts = {}
        #: index -> that pet's own pictures of the hearts' meter ({"full",
        #: "half", "empty"}: utils.art_overrides.meter_art), drawn for hearts
        self.heart_art = {}
        #: index -> a gauge under that pet instead of hearts: its fill 0..1
        #: (training's Reliability)
        self.gauges = {}
        #: index -> a picture under that pet instead of hearts, blinking: what
        #: it lacks (training's cost: the Food for Hunger, the Vitamin for DP)
        self.badges = {}
        #: index -> frames the pet plays instead of its idle ones, half a
        #: second each (training's LOSE and ANGRY for a pet that cannot pay)
        self.poses = {}
        #: Pet indices whose cell is dark, their screen's light off (the
        #: Sleep scene); the pet is drawn darker too
        self.dark_cells = set()
        #: index -> a picture drawn in place of the pet (the Sleep scene's
        #: fridge for a frozen Digimon)
        self.pictures = {}
        #: Called after a pet is drawn, (canvas, index, center_x, top, box,
        #: phase): the scene draws over it (the Sleep scene's Zz) and, with
        #: show_hearts_row, under it instead of the meter. phase is 0 or 1,
        #: in time with the idle and nap frames.
        self.decorate = None
        #: Draw set_hearts' hearts under the pets.
        self.show_hearts_row = False
        #: Animate the pets and the changes of state (see the module doc).
        self.animate = False
        #: A fixed whole scale of the 16x16 art, or None to fit the cells to
        #: the component (see the module doc).
        self.pet_scale = None
        #: The selection-mode cell (see the module doc).
        self.mode_cell = False
        self.mode = "all"
        self.pick_count = 0
        self.mode_callback = None
        #: The first pet shown when they scroll
        self.scroll_offset = 0
        #: Shown in the scene's description bar while focused (BaseScene).
        self.description = ""

        # Custom theme overrides for specific pets {pet_index: theme_name}
        self.pet_custom_themes = {}

        # Callback for custom activation behavior
        self.activation_callback = None
        # Called with the cell when a disabled pet is tapped or activated, so
        # the view can say why it cannot be picked (None: ignored silently).
        self.disabled_callback = None

        # Mouse interaction state
        self._clicked_cell = None  # Stores the cell that was clicked (for mouse activation)

        # Base visual settings (will be scaled by manager)
        self.base_cell_size = 48  # Base hexagon size
        self.base_cell_padding = 4  # Base space between hexagons
        self.base_border_width = 2  # Base border width

        # Scaled visual settings (set in on_manager_set)
        self.border_width = self.base_border_width

        # State
        self.hovered_cell = -1
        self.hovered_special = None   # "left", "right" or "mode" under the pointer
        self.focused_cell = 0  # Start with first pet focused
        self.is_interactive = False  # Can be toggled for different scenes
        self.focusable = True  # Make component focusable for keyboard navigation
        self.focused = False  # Track focus state for highlighting
        self.armor_mode = False  # Special mode for armor evolution visual feedback

        # Layout (positions in base coordinates): a pet's centre, or None
        # while it is scrolled out of view; the arrows' and the mode cell's.
        self.cell_positions = []
        self._special = {}
        self._visible = []
        self._visible_count = 0

        # Cache
        self.cached_surface = None
        self.needs_layout_update = True
        # (frame surface, box, brightness) -> the frame at the cell's scale
        self._sprite_cache = {}
        # (radius, colours) -> a drawn hexagon cell (_draw_cell)
        self._cell_cache = {}
        #: index -> a theme name ("YELLOW", "RED"...) the pet's cell is drawn
        #: in instead of the scene's (set_cell_themes)
        self.cell_themes = {}

        # Animation state (animate)
        self._tick = 0
        self._lit = {}          # index -> brightness level 0..1 now
        self._delay = {}        # index -> frames before its fade starts
        self._reaction = {}     # index -> [PetFrame, delay, frames left, length]
        self._pressed = {}      # "left"/"right"/"mode" -> frames left pressed in
        self._hearts_reveal = 99
        #: A drag along the strip: the screen x a step was last taken at
        self._drag_x = None

        # Setup initial layout
        self.update_layout()

    @property
    def selected_pets(self):
        """Get the list of selected pet indices"""
        return self._selected_pets

    @selected_pets.setter
    def selected_pets(self, value):
        """Set the list of selected pet indices and invalidate cache"""
        if self._selected_pets != value:
            self._selected_pets = value[:]  # Make a copy to avoid reference issues
            self.needs_redraw = True

    @property
    def mode_index(self):
        """The focus index of the mode cell."""
        return len(self.pets)

    def has_mode_cell(self):
        """Whether the mode cell shows: wanted, and more than one pet."""
        return self.mode_cell and len(self.pets) > 1

    def get_activation_cell(self):
        """Get the cell that should be activated (clicked cell for mouse, focused cell for keyboard)"""
        return self._clicked_cell if self._clicked_cell is not None else self.focused_cell

    def _focused_position(self):
        """The base centre of the focused cell (a pet or the mode cell)."""
        if self.focused_cell == self.mode_index:
            return self._special.get("mode")
        if 0 <= self.focused_cell < len(self.cell_positions):
            return self.cell_positions[self.focused_cell]
        return None

    def set_pets(self, pets):
        """Set the list of pets to display"""
        self.pets = pets[:]
        self.enabled_pets = list(range(len(pets)))  # All enabled by default
        self._selected_pets = []
        self.excluded_pets = []
        self.hearts = {}
        self.scroll_offset = 0
        self._sprite_cache = {}
        self._lit = {}
        self._delay = {}
        self._reaction = {}
        self.needs_layout_update = True
        self.needs_redraw = True

    def set_enabled_pets(self, enabled_pet_indices, stagger=0, from_right=False):
        """Set which pets are enabled (others will be shown as disabled).
        Animated, a newly enabled pet hops and one disabled shakes its head,
        each *stagger* frames after the one before (from the right end with
        *from_right*: a change the mode cell made)."""
        old = set(self.enabled_pets)
        self.enabled_pets = enabled_pet_indices[:]
        self._changed(old, set(self.enabled_pets), stagger, "happy", from_right)
        self.needs_redraw = True

    def set_excluded_pets(self, indices, stagger=0, from_right=False):
        """Set the pets the player left out (sunken and dark). Animated, a pet
        left out shakes its head and one taken back hops."""
        old = set(self.excluded_pets)
        self.excluded_pets = list(indices)
        self._changed(old, set(self.excluded_pets), stagger, "nope", from_right)
        self.needs_redraw = True

    def set_mode(self, mode, pick_count=None):
        """Show the selection *mode* ("all", "only", "sel", "pick") in the
        mode cell; for "pick", how many pets it needs. Animated, the cell is
        pressed in when the mode changes."""
        if pick_count is not None:
            self.pick_count = pick_count
        if mode != self.mode:
            self.mode = mode
            self.press("mode")
        self.needs_redraw = True

    def set_hearts(self, hearts, art=None):
        """Hearts to draw under the pets: {index: ["full", "half", "empty",
        ...]} (None or missing for none; "full+1"...: a round past the last
        heart, ui.hearts). *art*: {index: the meter's own pictures} for the
        pets whose module has them (the DinoKun's bowls and glasses).
        Animated, new hearts appear one by one."""
        hearts = {i: list(h) for i, h in (hearts or {}).items() if h}
        art = {i: a for i, a in (art or {}).items() if a}
        if hearts != self.hearts or art != self.heart_art:
            self.hearts = hearts
            self.heart_art = art
            if self.animate:
                self._hearts_reveal = 0
            self.needs_redraw = True

    def set_gauges(self, gauges):
        """Gauges under the pets instead of hearts: {index: fill 0..1}."""
        gauges = {i: max(0.0, min(1.0, float(g))) for i, g in (gauges or {}).items() if g is not None}
        if gauges != self.gauges:
            self.gauges = gauges
            self.needs_redraw = True

    def set_badges(self, badges):
        """Pictures under the pets instead of hearts, blinking: {index:
        surface at 1x}."""
        badges = {i: b for i, b in (badges or {}).items() if b is not None}
        if badges != self.badges:
            self.badges = badges
            self.needs_redraw = True

    def set_poses(self, poses):
        """Frames some pets play instead of their idle ones: {index:
        [PetFrame, ...]}."""
        poses = {i: list(p) for i, p in (poses or {}).items() if p}
        if poses != self.poses:
            self.poses = poses
            self.needs_redraw = True

    def set_dark_cells(self, indices):
        indices = set(indices)
        if indices != self.dark_cells:
            self.dark_cells = indices
            self.needs_redraw = True

    def set_pictures(self, pictures):
        if pictures != self.pictures:
            self.pictures = dict(pictures)
            self.needs_redraw = True

    def react(self, index, kind, delay=0):
        """Play a pet's reaction after *delay* frames: "happy" (HAPPY, with a
        hop) or "nope" (NOPE, with a shake). Animated only."""
        if not self.animate or not 0 <= index < len(self.pets):
            return
        length = self._frames(0.6)
        frame = PetFrame.HAPPY if kind == "happy" else PetFrame.NOPE
        self._reaction[index] = [frame, delay, length, length]
        self.needs_redraw = True

    def press(self, key):
        """Show the arrow or the mode cell (*key*) pressed (ui.press)."""
        if self.animate and self.manager:
            ui_press.play(self.manager, self._cell_screen_rect(self._special.get(key)))

    def _cell_screen_rect(self, position):
        """The square round a cell's base centre, on screen (None without one)."""
        if position is None or not self.manager:
            return None
        scale = self.manager.ui_scale
        radius = self._radius()
        return pygame.Rect(self.rect.x + (position[0] - radius) * scale, self.rect.y + (position[1] - radius) * scale,
                           2 * radius * scale, 2 * radius * scale)

    def press_rect(self, pos=None):
        """ui.press: the cell under the pointer, or the focused one."""
        if pos is None:
            return self._cell_screen_rect(self._focused_position())
        hit = self._hit(pos)
        if hit is None:
            return None
        if hit[0] == "pet":
            return self._cell_screen_rect(self.cell_positions[hit[1]])
        return self._cell_screen_rect(self._special.get(hit[0]))

    def settle(self):
        """End every animation where it is going: no fade, reaction or
        hearts still to show (a scene's first state is not a change)."""
        self._delay = {}
        self._reaction = {}
        self._pressed = {}
        self._lit = {i: self._target_level(i) for i in range(len(self.pets))}
        self._hearts_reveal = 99
        self.needs_redraw = True

    def _changed(self, old, new, stagger, gained, from_right=False):
        """Animate the cells that moved in or out of a set: fade, and react
        (*gained* for one that joined, the other for one that left)."""
        if not self.animate:
            return
        changed = sorted(old ^ new, reverse=from_right)
        for order, index in enumerate(changed):
            if not 0 <= index < len(self.pets):
                continue
            self._delay[index] = order * stagger
            joined = index in new
            kind = gained if joined else ("nope" if gained == "happy" else "happy")
            pet = self.pets[index]
            if getattr(pet, "stage", 1) > 0 and getattr(pet, "state", "") != "dead":
                self.react(index, kind, order * stagger)

    def set_interactive(self, interactive):
        """Enable/disable interactivity (mouse hover, selection, etc.)"""
        self.is_interactive = interactive
        if not interactive:
            self.hovered_cell = -1
            self.hovered_special = None
            # Don't reset focused_cell - preserve it for when interactivity is re-enabled
        else:
            # When re-enabling, ensure we have a valid focused cell
            if self.focused_cell < 0 and self.pets:
                self.focused_cell = 0
        self.needs_redraw = True

    # ------------------------------------------------------------ layout
    def _fixed_radius(self):
        """The radius whose cell holds the art at pet_scale (the sprite box
        is the hexagon less a padding of 4)."""
        return self.ART_SIZE * self.pet_scale // 2 + 4

    def update_layout(self):
        """Calculate positions and sizes for all hexagonal cells in base coordinates"""
        if not self.pets or self.base_rect is None:
            self.cell_positions = []
            self._special = {}
            self._visible = []
            self.needs_layout_update = False
            return

        # Work in base coordinates - the UI manager will handle scaling
        available_width = self.base_rect.width
        available_height = self.base_rect.height
        num_pets = len(self.pets)
        extra = 1 if self.has_mode_cell() else 0
        sqrt3 = math.sqrt(3)  # ≈ 1.732

        if self.pet_scale:
            radius = self._fixed_radius()
        else:
            # Fit the hexagons to the component: as large as its height
            # allows, small enough for all of them (and the mode cell) to fit
            # side by side; touching pointy-top hexagons are √3 x radius apart.
            cells = num_pets + extra
            max_radius_from_height = (available_height - 4) // 2  # 2px padding top/bottom
            if cells == 1:
                max_radius_from_width = available_width // 2
            else:
                max_radius_from_width = int(available_width / ((cells - 1) * sqrt3 + 2))
            radius = min(max_radius_from_height, max_radius_from_width)
            radius = max(min(radius, 32), 12)  # 24x24 to 64x64 hexagons

        center_spacing = round(sqrt3 * radius)
        capacity = 1 + max(0, available_width - 2 * radius) // max(1, center_spacing)
        pet_slots = max(1, capacity - extra)
        if num_pets <= pet_slots or not self.pet_scale:
            arrows = False
            self._visible_count = num_pets
        else:
            arrows = True
            self._visible_count = max(1, pet_slots - 2)
        self.scroll_offset = max(0, min(self.scroll_offset, num_pets - self._visible_count))
        self._visible = list(range(self.scroll_offset, self.scroll_offset + self._visible_count))

        cells = ([("left", None)] if arrows else []) + [("pet", i) for i in self._visible] \
            + ([("right", None)] if arrows else []) + ([("mode", None)] if extra else [])
        total_width = (len(cells) - 1) * center_spacing + 2 * radius
        if total_width <= available_width:
            start_x = (available_width - total_width) // 2 + radius
        else:
            start_x = radius
        center_y = available_height // 2

        self.cell_positions = [None] * num_pets
        self._special = {}
        for slot, (kind, index) in enumerate(cells):
            position = (start_x + slot * center_spacing, center_y)
            if kind == "pet":
                self.cell_positions[index] = position
            else:
                self._special[kind] = position

        # Store the calculated radius for this layout (convert to diameter for compatibility)
        self.calculated_cell_size = radius * 2
        self._center_spacing = center_spacing

        self.needs_layout_update = False
        self.needs_redraw = True

    def can_scroll(self, step):
        """Whether the pets scroll *step* (-1 left, 1 right) from here."""
        target = self.scroll_offset + step
        return 0 <= target <= len(self.pets) - self._visible_count and target != self.scroll_offset

    def scroll(self, step):
        """Scroll the pets by *step*; a sound either way."""
        if self.can_scroll(step):
            self.scroll_offset += step
            self.press("left" if step < 0 else "right")
            self.update_layout()
            runtime_globals.game_sound.play("menu")
            return True
        runtime_globals.game_sound.play("cancel")
        return False

    def overflows(self):
        """Whether the pets scroll (more than the strip shows)."""
        return bool(self.pet_scale) and 0 < self._visible_count < len(self.pets)

    def _glide(self, step):
        """Scroll by *step* for the wheel or a drag: quietly, no arrow pressed;
        a focused pet scrolled out of view hands the focus to the nearest
        one shown."""
        if not self.can_scroll(step):
            return False
        self.scroll_offset += step
        self.update_layout()
        if self._visible and 0 <= self.focused_cell < len(self.pets) and self.focused_cell not in self._visible:
            self.focused_cell = self._visible[0] if self.focused_cell < self._visible[0] else self._visible[-1]
        runtime_globals.game_sound.play("menu")
        return True

    def handle_scroll(self, event):
        """The wheel over the strip scrolls the pets, a cell a notch."""
        if not self.is_interactive or not self.visible or not self.overflows():
            return False
        if not isinstance(event, tuple) or len(event) != 2 or not event[1]:
            return False
        try:
            pos = runtime_globals.game_input.get_mouse_position()
        except AttributeError:
            return False
        if not pos or not self.rect.collidepoint(pos):
            return False
        step = {"UP": -1, "LEFT": -1, "DOWN": 1, "RIGHT": 1}.get(event[1].get("direction"))
        if step is None:
            return False
        if not self._glide(step):
            runtime_globals.game_sound.play("cancel")
        return True

    def handle_drag(self, event):
        """A drag or swipe sideways along the strip scrolls the pets with the
        pointer, a cell every cell's width."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        pos = (data or {}).get("pos")
        if event_type == "DRAG_START":
            self._drag_x = None
            if (not self.is_interactive or not self.visible or not self.overflows() or not pos
                    or not self.rect.collidepoint(pos)):
                return False
            self._drag_x = pos[0]
            return True
        if self._drag_x is None:
            return False
        if event_type == "DRAG_MOTION" and pos:
            scale = self.manager.ui_scale if self.manager else 1
            width = max(1, getattr(self, "_center_spacing", self._radius() * 2) * scale)
            steps = int((pos[0] - self._drag_x) / width)
            if steps:
                self._drag_x += steps * width
                for _ in range(abs(steps)):
                    self._glide(-1 if steps > 0 else 1)      # the pets follow the pointer
        elif event_type == "DRAG_END":
            self._drag_x = None
        return True

    def _ensure_visible(self, index):
        """Scroll so the pet *index* shows."""
        if not self._visible_count or not 0 <= index < len(self.pets) or index in self._visible:
            return
        if index < self.scroll_offset:
            self.scroll_offset = index
        else:
            self.scroll_offset = index - self._visible_count + 1
        self.update_layout()

    def set_pet_custom_theme(self, pet_index, theme_name):
        """Set a custom theme for a specific pet"""
        if theme_name:
            self.pet_custom_themes[pet_index] = theme_name
        elif pet_index in self.pet_custom_themes:
            del self.pet_custom_themes[pet_index]
        self.needs_redraw = True

    def set_cell_themes(self, themes):
        """Draw some pets' cells in another theme's colours: {index: theme
        name}, the rest in the scene's (the inventory: YELLOW for another
        module's Digimon that can eat the item, RED for one that cannot)."""
        themes = {i: t for i, t in (themes or {}).items() if t}
        if themes != self.cell_themes:
            self.cell_themes = themes
            self.needs_redraw = True

    def clear_custom_themes(self):
        """Clear all custom pet themes"""
        self.pet_custom_themes.clear()
        self.needs_redraw = True

    def set_armor_mode(self, enabled):
        """Enable/disable armor mode for special visual feedback"""
        if self.armor_mode != enabled:
            self.armor_mode = enabled
            self.needs_redraw = True

    def get_pet_theme_colors(self, pet_index, theme_name=None):
        """Get theme colors for a specific pet"""
        if not self.manager:
            return None

        # Use custom theme if specified, otherwise fall back to manager's theme
        if theme_name:
            # Import theme colors from ui_constants
            from ui.ui_constants import (
                GREEN_DARK, GREEN, GREEN_LIGHT,
                BLUE_DARK, BLUE, BLUE_LIGHT,
                BLACK, GREY
            )

            if theme_name == "GREEN":
                return {"bg": GREEN_DARK, "fg": GREEN, "highlight": GREEN_LIGHT, "black": BLACK, "grey": GREY}
            elif theme_name == "BLUE":
                return {"bg": BLUE_DARK, "fg": BLUE, "highlight": BLUE_LIGHT, "black": BLACK, "grey": GREY}
            # Add more themes as needed

        return self.manager.get_theme_colors()

    def update_colors_from_theme(self):
        """Update colors based on current UI theme"""
        if self.manager:
            theme_colors = self.manager.get_theme_colors()
            # Use theme colors directly
            new_hexagon_color = theme_colors.get("bg", (40, 40, 80))  # Background for non-selected hexagons
            new_enabled_color = theme_colors.get("fg", (255, 255, 255))  # Border for enabled (non-focused) hexagons
            new_disabled_color = theme_colors.get("grey", (128, 128, 128))  # For disabled hexagons
            new_border_color = theme_colors.get("fg", (255, 255, 255))  # Default border color
            new_selected_color = theme_colors.get("bg", (40, 40, 80))  # Background for selected hexagons
            new_highlight_color = theme_colors.get("highlight", (255, 255, 0))  # Border for focused hexagon

            # Only mark for redraw if colors actually changed
            if (new_hexagon_color != getattr(self, 'hexagon_color', None) or
                new_enabled_color != getattr(self, 'enabled_color', None) or
                new_disabled_color != getattr(self, 'disabled_color', None) or
                new_border_color != getattr(self, 'border_color', None) or
                new_selected_color != getattr(self, 'selected_color', None) or
                new_highlight_color != getattr(self, 'highlight_color', None)):

                self.hexagon_color = new_hexagon_color
                self.enabled_color = new_enabled_color
                self.disabled_color = new_disabled_color
                self.border_color = new_border_color
                self.selected_color = new_selected_color
                self.highlight_color = new_highlight_color
                self.needs_redraw = True

    def on_manager_set(self):
        """Called when component is added to UI manager"""
        # Scale visual settings based on UI scale
        if self.manager:
            self.border_width = self.manager.scale_value(self.base_border_width)

        self.update_colors_from_theme()
        self.needs_layout_update = True

    def update(self):
        """Update component state"""
        if self.needs_layout_update:
            self.update_layout()

        # Update colors if theme changed
        if self.manager:
            self.update_colors_from_theme()

        if self.animate and self.pets:
            self._animate()

    # ------------------------------------------------------------ animation
    def _frames(self, seconds):
        return max(1, int(constants.FRAME_RATE * seconds))

    def _target_level(self, index):
        if index in self.excluded_pets:
            return 0.0
        return 1.0 if index in self.enabled_pets else 0.5

    def _animate(self):
        """One frame of the animations; redraws only when something moved."""
        self._tick += 1
        changed = False
        # Idle and nap frames alternate every half second, each pet a little
        # out of step with the one before.
        period = self._frames(0.5)
        offset = max(1, period // 3)
        for i in self._visible:
            if (self._tick + i * offset) % period == 0:
                changed = True
        # Brightness fades over a fifth of a second.
        step = 1.0 / self._frames(0.2)
        for i in range(len(self.pets)):
            target = self._target_level(i)
            level = self._lit.get(i, target)
            if self._delay.get(i, 0) > 0:
                self._delay[i] -= 1
                continue
            if level != target:
                level = min(target, level + step) if level < target else max(target, level - step)
                changed = True
            self._lit[i] = level
        for i in list(self._reaction):
            reaction = self._reaction[i]
            if reaction[1] > 0:
                reaction[1] -= 1
                continue
            reaction[2] -= 1
            if reaction[2] <= 0:
                del self._reaction[i]
            changed = True
        for key in list(self._pressed):
            self._pressed[key] -= 1
            if self._pressed[key] <= 0:
                del self._pressed[key]
            changed = True
        if self._hearts_reveal < 8:
            self._hearts_reveal += 1
            changed = True
        if changed:
            self.needs_redraw = True

    def _pet_frame(self, index, pet):
        """The frame the pet shows now."""
        reaction = self._reaction.get(index)
        if reaction and reaction[1] == 0:
            return reaction[0]
        alternate = False
        if self.animate:
            period = self._frames(0.5)
            offset = max(1, period // 3)
            alternate = ((self._tick + index * offset) // period) % 2 == 1
        pose = self.poses.get(index)
        if pose:
            return pose[1 % len(pose)] if alternate else pose[0]
        if getattr(pet, "state", "") == "nap":
            return PetFrame.NAP1 if alternate else PetFrame.NAP2
        return PetFrame.IDLE2 if alternate else PetFrame.IDLE1

    def _motion(self, index):
        """(dx, dy) of a reacting pet: a hop for HAPPY, a shake for NOPE."""
        reaction = self._reaction.get(index)
        if not reaction or reaction[1] > 0:
            return 0, 0
        elapsed, length = reaction[3] - reaction[2], reaction[3]
        if reaction[0] == PetFrame.HAPPY:
            # Up two pixels and down again over the first third.
            hop = (0, 1, 2, 2, 1, 0)
            return 0, -hop[min(5, elapsed * 6 // max(1, length // 3))]
        if elapsed < length // 2:
            return (1, 0, -1, 0)[(elapsed // max(1, self._frames(0.05))) % 4], 0
        return 0, 0

    # ------------------------------------------------------------ pointer
    def _radius(self):
        return (self.calculated_cell_size // 2) if hasattr(self, 'calculated_cell_size') else (self.base_cell_size // 2)

    def _hit(self, pos):
        """("pet", index), ("left",), ("right",) or ("mode",) under the
        screen position *pos*, or None."""
        if not self.is_interactive:
            return None
        relative_x = pos[0] - self.rect.x
        relative_y = pos[1] - self.rect.y
        if not (0 <= relative_x < self.rect.width and 0 <= relative_y < self.rect.height):
            return None
        scale = self.manager.ui_scale if self.manager else 1
        reach = self._radius() * scale * 0.9   # a slightly smaller radius for better click detection
        targets = [(("pet", i), p) for i, p in enumerate(self.cell_positions) if p is not None]
        targets += [((key,), p) for key, p in self._special.items()]
        for target, (x, y) in targets:
            dx = relative_x - x * scale
            dy = relative_y - y * scale
            if (dx * dx + dy * dy) ** 0.5 <= reach:
                return target
        return None

    def handle_mouse_motion(self, pos):
        """Handle mouse motion for hover effects"""
        if not self.is_interactive:
            return False

        # Disable mouse hover during drag to prevent focus changes
        if hasattr(runtime_globals.game_input, 'is_dragging') and runtime_globals.game_input.is_dragging():
            return False

        hit = self._hit(pos)
        old = (self.hovered_cell, self.hovered_special)
        self.hovered_cell = hit[1] if hit and hit[0] == "pet" else -1
        self.hovered_special = hit[0] if hit and hit[0] != "pet" else None

        # Update focused_cell to match mouse position when component has focus
        if self.focused and self.hovered_cell != -1:
            self.focused_cell = self.hovered_cell
        elif self.focused and self.hovered_special == "mode":
            self.focused_cell = self.mode_index

        if old != (self.hovered_cell, self.hovered_special):
            self.needs_redraw = True

        return hit is not None

    def handle_mouse_click(self, pos, button):
        """Handle mouse clicks for selection"""
        if not self.is_interactive:
            return False

        hit = self._hit(pos)
        if hit and hit[0] in ("left", "right"):
            self.scroll(-1 if hit[0] == "left" else 1)
            return True
        if hit and hit[0] == "mode":
            self.focused_cell = self.mode_index
            return self._activate_mode()

        cell = hit[1] if hit else -1
        if cell != -1 and cell in self.enabled_pets:
            # Set focus to the clicked cell for visual feedback
            self.focused_cell = cell

            # Use the same logic as keyboard activation for consistency
            if self.activation_callback:
                # Store the clicked cell and call the callback
                self._clicked_cell = cell
                result = self.activation_callback()
                self._clicked_cell = None  # Clear after use
                # Force cache invalidation to ensure visual update
                self.cached_surface = None
                self.needs_redraw = True
                return result
            else:
                # Default behavior: toggle selection (same as keyboard)
                return self._pick(cell)
        if cell != -1 and self.disabled_callback:
            self.focused_cell = cell
            self.needs_redraw = True
            self.disabled_callback(cell)
            return True

        return False

    # ------------------------------------------------------------ drawing
    def _lit_up(self, index=None, key=None):
        """Whether the cell shows focus or the pointer (never in touch mode)."""
        if not self.is_interactive or runtime_globals.INPUT_MODE == runtime_globals.TOUCH_MODE:
            return False
        if key is not None:
            return (self.hovered_special == key
                    or (key == "mode" and self.focused and self.focused_cell == self.mode_index))
        return (index == self.hovered_cell
                or (self.focused and index == self.focused_cell))

    def _cell_colors(self, index, palette):
        """(line, light, fill, shadow) of a pet's hexagon: in the scene's
        colours, or those of the cell's own theme (``set_cell_themes``)."""
        theme = self.cell_themes.get(index)
        if theme:
            colors = theme_colors(theme)
            if colors:
                tinted = scene_palette(theme, colors)
                palette = dict(palette, line=tinted["line"], panel_light=tinted["panel_light"],
                               panel=tinted["panel"], panel_shadow=tinted["panel_shadow"])
        line = palette["line"]
        light, fill, shadow = palette["panel_light"], palette["panel"], palette["panel_shadow"]
        highlight = palette["highlight"]
        enabled = index in self.enabled_pets
        highlighted = self._lit_up(index)

        if index in self._selected_pets and enabled:
            fill = self.manager.get_theme_colors().get("fg", fill)
            line = highlight
            if self.armor_mode:
                line = highlight if highlighted else palette["line"]
            elif index in self.pet_custom_themes:
                custom = self.get_pet_theme_colors(index, self.pet_custom_themes[index])
                if custom:
                    fill = custom.get("fg", fill)
                    line = custom.get("highlight", line)
            light, shadow = dim(fill, 0.3, WHITE), dim(fill, 0.45, BLACK)
        elif index in self.excluded_pets:
            # Sunken: the bevel turned over, the panel darker.
            light, fill, shadow = palette["panel_shadow"], dim(fill, 0.45, BLACK), palette["panel"]
            line = dim(line, 0.55, palette["panel"])
        elif not enabled:
            line = dim(line, 0.5, palette["panel"])
        if highlighted:
            line = highlight
        return line, light, fill, shadow

    def _special_colors(self, key, palette):
        """(line, light, fill, shadow) of an arrow or the mode cell: darker
        than the pets, the mode cell edged in the title colour; pressed in
        for a moment when used."""
        light, fill, shadow = palette["panel"], palette["panel_shadow"], dim(palette["panel_shadow"], 0.4, BLACK)
        line = palette["title"] if key == "mode" else palette["line"]
        if key in ("left", "right") and not self.can_scroll(-1 if key == "left" else 1):
            line = dim(line, 0.5, palette["panel"])
        if key in self._pressed:
            light, shadow = shadow, light
        if self._lit_up(key=key):
            line = palette["highlight"]
        return line, light, fill, shadow

    def _draw_cell(self, canvas, center, radius, colors):
        """A bevelled hexagon (pixel_art.hexagon_shape: mirrored exactly,
        its slanted edges in 2:1 pixel steps): the border, light on the upper
        edges and the left side, shadow on the right side and the lower
        edges, then the fill. Cached per size and colours."""
        key = (radius, tuple(tuple(c[:3]) for c in colors))
        cell = self._cell_cache.get(key)
        if cell is None:
            if len(self._cell_cache) > 64:
                self._cell_cache.clear()
            width, height = pixel_art.hexagon_size(radius)
            cell = pixel_art.hexagon_shape(width, height, colors)
            self._cell_cache[key] = cell
        canvas.blit(cell, (int(center[0]) - cell.get_width() // 2, int(center[1]) - cell.get_height() // 2))

    def _frame_surface(self, pet, frame):
        """The pet's frame, or the frame it falls back on, or IDLE1."""
        for index in (frame.value,) + tuple(FRAME_FALLBACKS.get(frame.value, ())) + (PetFrame.IDLE1.value,):
            try:
                surface = pet.get_sprite(index)
            except (IndexError, TypeError, AttributeError, KeyError):
                surface = None
            if surface is not None:
                return surface
        return None

    def _sprite(self, surface, box, brightness):
        """*surface* at the largest whole scale of its pixel grid that fits
        *box* (1x), darkened to *brightness* (cached)."""
        key = (id(surface), box, brightness)
        cached = self._sprite_cache.get(key)
        if cached is not None and cached[0] is surface:
            return cached[1]
        base_key = (id(surface), box, 255)
        base = self._sprite_cache.get(base_key)
        if base is None or base[0] is not surface:
            native = pixel_art.native_pixels(surface)
            w, h = native.get_size()
            if (self.pet_scale and box == self.ART_SIZE * self.pet_scale
                    and h <= self.ART_SIZE < w <= self.ART_SIZE + 4):
                # A form a few dots wider than the 16 x 16 art (the
                # DinoKun's 19 x 16 `_kun` sets) at pet_scale like the rest,
                # not at 1x (2026-12-18, the Care scene)
                fitted = pixel_art.upscale(native, self.pet_scale)
            else:
                fitted = pixel_art.fit_whole(native, box)
            base = (surface, fitted)
            self._sprite_cache[base_key] = base
        sprite = base[1]
        if brightness < 255:
            sprite = pixel_art.tint(sprite, (brightness, brightness, brightness))
        if len(self._sprite_cache) > 256:
            self._sprite_cache = {base_key: base}
        self._sprite_cache[key] = (surface, sprite)
        return sprite

    def _sprite_box(self, radius):
        """The square a pet is fitted into (1x)."""
        if self.pet_scale:
            return self.ART_SIZE * self.pet_scale
        return max(8, 2 * (radius - max(4, radius // 8)))

    def _phase(self, index):
        """0 or 1, in time with the pet's own frames."""
        if not self.animate:
            return 0
        period = self._frames(0.5)
        offset = max(1, period // 3)
        return ((self._tick + index * offset) // period) % 2

    def _blink_on(self, index):
        """A badge shows half the time, in step with the pet's own frames."""
        if not self.animate:
            return True
        period = self._frames(0.5)
        offset = max(1, period // 3)
        return ((self._tick + index * offset) // period) % 2 == 0

    def _draw_meter(self, canvas, index, center_x, top, palette):
        """What goes under the pet: its badge, else its gauge, else its
        hearts."""
        badge = self.badges.get(index)
        if badge is not None:
            if self._blink_on(index):
                canvas.blit(badge, (center_x - badge.get_width() // 2, top))
            return
        fill = self.gauges.get(index)
        if fill is not None:
            width, height = 4 * self.HEART_SIZE - 4, self.HEART_SIZE - 3
            x, y = center_x - width // 2, top + 1
            canvas.fill(palette["panel_shadow"], (x, y, width, height))
            pygame.draw.rect(canvas, palette["line"], (x, y, width, height), 1)
            inner = int(round((width - 2) * fill))
            if inner:
                canvas.fill(GAUGE_COLOR, (x + 1, y + 1, inner, height - 2))
            return
        self._draw_hearts(canvas, index, center_x, top)

    def _draw_hearts(self, canvas, index, center_x, top):
        """The pet's hearts, all of one size whatever their number."""
        fill = self.hearts.get(index)
        if not fill:
            return
        size = self.HEART_SIZE
        art = self.heart_art.get(index)
        sprites = {k: pixel_art.native_pixels(p) for k, p in art.items()} if art else _hearts(size)
        shown = len(fill) if self._hearts_reveal >= 8 else min(len(fill), self._hearts_reveal // 2)
        x = center_x - (size * len(fill)) // 2
        for j, kind in enumerate(fill[:shown]):
            sprite = heart_layers.sprite_for(kind, sprites)
            if sprite is not None:
                canvas.blit(sprite, (x + j * size, top))

    def _draw_icon_label(self, canvas, center, icon_name, label, color):
        """An icon just above the cell's middle and its label just below,
        where the hexagon is widest (a four-letter label needs all of it);
        either alone is centred."""
        icon = pixel_art.base_sprite(icon_name) if icon_name else None
        text = base_font(TEXT_FONT, 16).render(label, False, color) if label else None
        ink = pixel_art.ink_rect(text) if text else None
        cx, cy = center
        if icon and ink:
            canvas.blit(icon, (cx - icon.get_width() // 2, cy - icon.get_height()))
            canvas.blit(text, (cx - ink.width // 2 - ink.x, cy + 1 - ink.y))
        elif icon:
            canvas.blit(icon, icon.get_rect(center=center).topleft)
        elif ink:
            canvas.blit(text, (cx - ink.width // 2 - ink.x, cy - ink.height // 2 - ink.y))

    def _draw_special(self, canvas, key, center, radius, palette):
        colors = self._special_colors(key, palette)
        self._draw_cell(canvas, center, radius, colors)
        sink = 1 if key in self._pressed else 0
        center = (center[0], center[1] + sink)
        if key == "mode":
            label, icon = MODES.get(self.mode, MODES["all"])
            if self.mode == "pick":
                label = f"{len(self._selected_pets)}/{self.pick_count}"
            color = palette["highlight"] if self._lit_up(key="mode") else palette["title"]
            self._draw_icon_label(canvas, center, icon, label, color)
        else:
            icon = "Icon_Arrow_Left" if key == "left" else "Icon_Arrow_Right"
            sprite = pixel_art.base_sprite(icon)
            if sprite is not None:
                if not self.can_scroll(-1 if key == "left" else 1):
                    sprite = pixel_art.tint(sprite, (110, 110, 110))
                canvas.blit(sprite, sprite.get_rect(center=center).topleft)

    def render(self):
        """Compose the cells at 1x and scale the picture whole."""
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect if self.base_rect else self.rect
        canvas = pygame.Surface((base.width, base.height), pygame.SRCALPHA)
        if not self.pets or not self.manager:
            return pixel_art.upscale(canvas, scale)

        palette = scene_palette(self.manager.theme, self.manager.get_theme_colors())
        radius = self._radius()
        box = self._sprite_box(radius)
        # With hearts, the pet moves up to the top of its cell to leave room
        # for them right under it (they may reach past the hexagon).
        lift = max(0, radius - box // 2) if self.show_hearts_row else 0

        for pet_index, pet in enumerate(self.pets):
            center = self.cell_positions[pet_index] if pet_index < len(self.cell_positions) else None
            if center is None:
                continue
            colors = self._cell_colors(pet_index, palette)
            dark = pet_index in self.dark_cells
            if dark:
                colors = tuple(dim(c, 0.72, (10, 12, 18)) for c in colors)
            self._draw_cell(canvas, center, radius, colors)

            if hasattr(pet, 'get_sprite'):
                try:
                    surface = self.pictures.get(pet_index)
                    if surface is None:
                        surface = self._frame_surface(pet, self._pet_frame(pet_index, pet))
                    if surface is not None:
                        level = self._lit.get(pet_index, self._target_level(pet_index))
                        brightness = int(round((_DARK + (_BRIGHT - _DARK) * level) / 5.0) * 5)
                        if dark:
                            brightness = int(round(brightness * 0.55 / 5.0) * 5)
                        sprite = self._sprite(surface, box, min(255, brightness))
                        dx, dy = self._motion(pet_index)
                        rect = sprite.get_rect(center=(center[0] + dx, center[1] - lift + dy))
                        canvas.blit(sprite, rect.topleft)
                except Exception as e:
                    # Fallback if sprite loading fails
                    runtime_globals.game_console.log(f"[PetSelector] Failed to draw pet {pet_index}: {e}")

            if self.decorate is not None:
                self.decorate(canvas, pet_index, center[0], center[1] - lift, box, self._phase(pet_index))
            elif self.show_hearts_row:
                self._draw_meter(canvas, pet_index, center[0], center[1] - lift + box // 2, palette)

        for key, center in self._special.items():
            self._draw_special(canvas, key, center, radius, palette)

        self.needs_redraw = False
        return pixel_art.upscale(canvas, scale)

    def handle_event(self, event):
        """Handle input events"""
        if not isinstance(event, tuple) or len(event) != 2:
            return False

        if not self.is_interactive:
            return False

        event_type, event_data = event

        # Handle mouse motion for hover
        if event_type == "MOUSE_MOTION":
            if event_data and "pos" in event_data:
                return self.handle_mouse_motion(event_data["pos"])

        # Handle directional input
        action = event_type
        if not self.is_interactive or not self.focused:
            return False

        if action == "LEFT":
            return self.navigate_left()
        elif action == "RIGHT":
            return self.navigate_right()
        elif action == "A":
            return self.activate_focused_pet()
        elif action in ["UP", "DOWN"]:
            # Allow UP/DOWN to move focus to other components (don't handle it here)
            return False
        return False

    def navigate_left(self):
        """Navigate to previous pet (from the mode cell, the last one
        shown); moving past the first one shown scrolls."""
        if self.focused_cell == self.mode_index and self.has_mode_cell() and self._visible:
            self.focused_cell = self._visible[-1]
        elif 0 < self.focused_cell < len(self.pets):
            self.focused_cell -= 1
            self._ensure_visible(self.focused_cell)
        else:
            return False
        self.needs_redraw = True
        runtime_globals.game_sound.play("menu")
        return True

    def navigate_right(self):
        """Navigate to next pet, then to the mode cell; moving past the last
        one shown scrolls."""
        if 0 <= self.focused_cell < len(self.pets) - 1:
            self.focused_cell += 1
            self._ensure_visible(self.focused_cell)
        elif self.focused_cell == len(self.pets) - 1 and self.has_mode_cell():
            self.focused_cell = self.mode_index
        else:
            return False
        self.needs_redraw = True
        runtime_globals.game_sound.play("menu")
        return True

    def _activate_mode(self):
        """The mode cell was activated."""
        if self.mode_callback:
            self.mode_callback()
            self.needs_redraw = True
            return True
        return False

    def activate_focused_pet(self):
        """Activate (select/deselect) the currently focused pet"""
        if self.focused_cell == self.mode_index and self.has_mode_cell():
            return self._activate_mode()
        if self.focused_cell >= 0 and self.focused_cell < len(self.pets):
            if self.focused_cell in self.enabled_pets:
                # Use custom callback if available
                if self.activation_callback:
                    result = self.activation_callback()
                    self.needs_redraw = True
                    return result
                else:
                    # Default behavior: toggle selection
                    return self._pick(self.focused_cell)
            if self.disabled_callback:
                self.disabled_callback(self.focused_cell)
                return True
        return False

    def _pick(self, cell):
        """Select or deselect *cell*, honouring `max_selection`.

        At a limit of one a new pick **replaces** the old, which is how a
        single choice behaves everywhere else; above one a pick that would
        overflow is refused, so nothing the player already chose disappears
        without them asking.
        """
        if cell in self._selected_pets:
            self._selected_pets.remove(cell)
            runtime_globals.game_sound.play("cancel")
            self.needs_redraw = True
            return True

        limit = self.max_selection
        if limit is not None and len(self._selected_pets) >= limit:
            if limit == 1:
                self._selected_pets = [cell]
                runtime_globals.game_sound.play("menu")
                self.needs_redraw = True
                return True
            runtime_globals.game_sound.play("cancel")
            return True

        self._selected_pets.append(cell)
        runtime_globals.game_sound.play("menu")
        self.needs_redraw = True
        return True

    def get_selected_pets(self):
        """Get list of currently selected pets"""
        return [self.pets[i] for i in self._selected_pets if i < len(self.pets)]

    def on_focus_gained(self):
        """Called when component gains focus"""
        self.focused = True
        self.needs_redraw = True
        # Ensure we have a valid focused cell
        if not (0 <= self.focused_cell < len(self.pets)
                or (self.focused_cell == self.mode_index and self.has_mode_cell())):
            self.focused_cell = 0
        # A focused pet scrolled out of view gives the focus to the first one
        # shown (scrolling back to it would undo the arrow just clicked).
        if self._visible and 0 <= self.focused_cell < len(self.pets) \
                and self.focused_cell not in self._visible:
            self.focused_cell = self._visible[0]
        # Clear hover state when gaining keyboard focus
        self.hovered_cell = -1

    def on_focus_lost(self):
        """Called when component loses focus"""
        self.focused = False
        self.needs_redraw = True
