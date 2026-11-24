"""
Header Button - BACK and EXIT at the top-right of the reworked scenes
(UI rework 3.0, scenes.base_scene): frame buttons with their icon and label.
"""
from ui.components.frame_button import FrameButton
from ui.scene_palette import ICON_HIGHLIGHT


class HeaderButton(FrameButton):
    WIDTH = 48
    #: kind -> (label, icon sprite)
    KINDS = {
        "back": ("BACK", "Header_Back"),
        "exit": ("EXIT", "Header_Exit"),
    }

    def __init__(self, x, y, kind, callback=None):
        label, icon = self.KINDS[kind]
        super().__init__(x, y, self.WIDTH, label, icon, callback)
        self.kind = kind
        self.press_sound = "cancel"
        self.icon_highlight = ICON_HIGHLIGHT.get(kind)
