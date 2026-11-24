"""
Scene Codes (UI rework 3.0, 2026-11-21: battle_rest_mockups.py, CODES).

A device's codes (codes.json: PEN20's Copymon, the D-3's), opened from the
button on its page of the Library's SECRETS tab. The old PasswordView lived in
the Battle scene's Specials, which no menu opens any more. Redeeming is
utils.password_utils', as before: a code counts only with a Digimon of its
device in the party, and a good one goes on to where its reward is.
"""
import pygame

from core import runtime_globals
from scenes.base_scene import BaseScene
from ui import library_kit as kit
from ui.components.code_form import CodeForm, FormPicture
from utils import password_utils
from utils.module_utils import get_module
from utils.specials_utils import password_title


class SceneCodes(BaseScene):
    THEME = "YELLOW_BRIGHT"
    TITLE = "LIBRARY"
    MOTIF = "rules"
    HAS_BACK = True
    #: Where BACK returns: the Library, on the SECRETS tab
    BACK_SCENE = "secrets"
    #: The device whose codes these are (set before the scene opens)
    module_name = None

    HINT = "UP/DOWN change it, A goes on"

    def __init__(self) -> None:
        self.module = get_module(SceneCodes.module_name) if SceneCodes.module_name else None
        self.codes_title = password_title(self.module) if self.module else "Password"
        self.icon = None
        self.form = None
        super().__init__()

    def setup_content(self):
        self.icon = self._load_icon()
        self.ui_manager.add_component(FormPicture(self._paint))
        length = max(4, min(10, password_utils.max_code_length(module_name=SceneCodes.module_name)))
        self.form = CodeForm(self.ui_manager, 88, length, self._on_confirm, self.HINT, 154, char_h=38)

    def _load_icon(self):
        if self.module is None:
            return None
        from scenes.scene_library import load_module_battle_icon
        return load_module_battle_icon(self.module, 48)

    def _paint(self, canvas, P):
        head = pygame.Rect(6, 3, 228, 54)
        kit.plate(canvas, head, P)
        x = head.x + 8
        if self.icon is not None:
            canvas.blit(self.icon, (head.x + 3, head.y + 3))
            x = head.x + 60
        kit.T(canvas, self.codes_title.upper(), x, head.centery - 10, P["yellow"], maxw=head.right - x - 6)
        kit.T(canvas, getattr(self.module, "name", ""), x, head.centery + 3, P["dim"])
        kit.T(canvas, "ENTER CODE", 120, 110, P["dim"], "c")

    # ------------------------------------------------------------ the code
    def _say(self, words):
        self.form.say(words, bar=self.description_bar)

    def _on_confirm(self):
        entered = self.form.text()
        module, password = password_utils.find_password(entered, module_name=SceneCodes.module_name)
        if password is None:
            runtime_globals.game_sound.play("fail")
            self._say("Invalid password")
            return
        if not password_utils.can_redeem(module, password):
            runtime_globals.game_sound.play("cancel")
            self._say("Cannot be redeemed")
            return
        if not password_utils.redeem(module, password):
            # A good code whose reward cannot be given now (an encounter with
            # no Digimon ready to fight)
            runtime_globals.game_sound.play("cancel")
            self._say("Cannot be redeemed now")
        # On success redeem() plays the happy sound and changes the scene.

    # ------------------------------------------------------------ leaving
    def on_back(self):
        runtime_globals.game_sound.play("cancel")
        self.leave(self.BACK_SCENE)

    # ------------------------------------------------------------ loop
    def draw(self, surface):
        super().draw(surface)
        self.form.draw(surface)

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            # A real keyboard's keys
            return bool(hasattr(event, "type") and self.form.handle_raw(event))
        if self.form.handle_event(event):
            return True
        return super().handle_event(event)
