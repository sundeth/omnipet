"""
Base List Component - what the Item List (ui.components.item_list, the only
list built on it) keeps of the old lists: the items, the selection, the
pointer's hover and a drag. The Item List does its own layout, input,
scrolling and drawing.
"""
from ui.components.component import UIComponent


class BaseList(UIComponent):
    def __init__(self, x, y, width, height):
        super().__init__(x, y, width, height)
        self.focusable = True

        # Item management
        self.items = []  # List of items to display
        self.selected_index = 0  # Currently focused item (for navigation)
        self.active_index = 0    # Currently selected item (for interaction)

        # Mouse/touch interaction
        self.mouse_over_index = -1
        self.dragging = False
        self.drag_start_pos = (0, 0)
        self.drag_start_scroll = 0

    # ArmorView (unreachable on purpose until armor evolution gets an entry)
    # hides its list's background and border; the Item List draws neither,
    # so these only ask for a redraw.
    def set_background_visible(self, visible):
        """Set whether the list background should be visible"""
        self.cached_surface = None
        self.needs_redraw = True

    def set_border_visible(self, visible):
        """Set whether the list border should be visible"""
        self.cached_surface = None
        self.needs_redraw = True

    def on_manager_set(self):
        """Called when UI manager is set: draw again at the manager's scale"""
        self.cached_surface = None
