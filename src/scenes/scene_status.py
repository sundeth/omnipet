"""
Scene Status (UI rework 3.0) - everything about a Digimon on one screen.
PURPLE theme.

The design the owner approved on 2026-11-21 ("this is a go", round 8 of
utilities/claude/ui_rework/status_mockups.py): the frame (STATUS, EXIT, the
description bar), JOGRESS as a button of its own in the BACK slot, the top
plate and the body's columns (ui.components.status_board.StatusBoard, its
values read by ui.status_fields as the old scene read them) and the party
along the bottom (a PetSelector: the Digimon shown is the filled cell).

JOGRESS moved here from the Battle scene (battle-scene-plan.md). The logic is
still ``battle_views.jogress_view.JogressView``'s: ``StatusJogress`` is that
view without its screen, so compatibility, cost, the fusion, the quests and
the exchange with a real device are the same code, and the Battle scene's
hidden view stays as it was. ``JogressFlow`` is what the board shows of it:
the Digimon shown is the first of the pair, the strip lights the partners its
routes accept, one that fits is chosen at once, LEFT/RIGHT step the partners
and then the real device (over a D-Com adapter). JOGRESS merges the pair and
hands over to the evolution cutscene, which goes back to the main screen.
"""
from core import constants, game_globals, runtime_globals
from scenes.base_scene import BaseScene
from scenes.battle_views.jogress_view import JogressView
from scenes.party_strip import RECT as STRIP_RECT
from ui import press
from ui.components.pet_selector import PetSelector
from ui.components.status_board import MERGE, PAIR_THEMES, JogressButton, StatusBoard
from utils.jogress_utils import is_jogress

#: Frames between two readings of the Digimon's values and of the party
REFRESH_EVERY = 15


def can_take_part(pet):
    """Alive and hatched: what a jogress can take (get_selected_pets' rule,
    over the whole party: a selection made on the main screen does not hide a
    partner here)."""
    return getattr(pet, "state", "") != "dead" and getattr(pet, "stage", 0) > 0


class StatusJogress(JogressView):
    """JogressView's logic without its screen. Its widgets stay None (every
    use of them is guarded), the selection is set by the scene, and what it
    says with a slide, which this scene does not draw, comes back as a line
    for the description bar."""

    def __init__(self):                     # no JogressView.__init__: it builds the old screen
        self.ui_manager = None
        self.change_view = None
        self.selected_pets = []
        self.selectable_pets = []
        self.selection_themes = list(PAIR_THEMES)
        self.pet_theme_assignments = {}
        self.serial_available = False
        self.serial_partner = None
        self.serial_session = None
        self.dcom_controller = None
        self.status_label = None
        self.background = None
        self.title_scene = None
        self.pet_selector = None
        self.jogress_display = None
        self.confirm_button = None
        self.back_button = None
        self.status_text = None

    def _set_serial_status(self, text):
        self.status_text = text

    def said(self, action):
        """Run *action*; returns what it said with a slide (the last one).
        When the scene is left by it the slide goes on to the main screen."""
        box = runtime_globals.game_message
        real = box.add_slide
        lines = []

        def keep(text, color=None, *args, **kwargs):
            lines.append((text, color, args, kwargs))
        box.add_slide = keep
        try:
            action()
        finally:
            del box.add_slide
        if lines and runtime_globals.game_state_update:
            for text, color, args, kwargs in lines:
                real(text, color, *args, **kwargs)
            return None
        return lines[-1][0] if lines else None

    def partners(self, pet, party):
        """[(partner, its evolution info)] in the party, by the view's own checks."""
        out = []
        for other in party:
            if other is pet or not can_take_part(other) or not self._check_pet_compatibility(pet, other):
                continue
            info = self.get_jogress_evolution_info(pet, other)
            if info:
                out.append((other, info))
        return out

    def confirm(self, pet, partner):
        """The view's CONFIRM with this pair (*partner* None: the real device)."""
        if partner is None:
            self.selectable_pets, self.selected_pets = [pet], [0]
            self._refresh_serial_slot()
        else:
            self.serial_partner = None
            self.selectable_pets, self.selected_pets = [pet, partner], [0, 1]
        return self.said(self._on_confirm)

    def poll(self):
        return self.said(self._poll_serial)

    def stop(self):
        """Leave an exchange that is open and give the port back."""
        self.serial_session = None
        self.status_text = None
        self._release_adapter()


class JogressFlow:
    """The jogress of the Digimon shown, as the board draws it."""

    def __init__(self, scene, logic, pet):
        self.scene = scene
        self.logic = logic
        self.pet = pet
        self.t = 0.0
        self.run_t = None
        self.done = False
        self.line = None
        self.options = logic.partners(pet, game_globals.pet_list)
        self.cost = logic._get_jogress_cost(pet)
        logic._detect_adapter()
        self.adapter = logic.serial_available
        try:
            from battle.sim.jogress_session import can_jogress_over_serial
            self.serial, self.serial_reason = can_jogress_over_serial(pet)
        except Exception as exc:
            runtime_globals.game_console.log(f"[SceneStatus] serial jogress: {exc}")
            self.serial, self.serial_reason = False, str(exc)
        self.choices = [other for other, _info in self.options]
        if self.serial:
            self.choices.append("device")
        # one that fits is chosen at once
        self.pick = next((n for n, other in enumerate(self.choices) if other != "device" and self._pair_paid(other)), 0)

    # ------------------------------------------------------------ what it shows
    def partner(self):
        return self.choices[self.pick] if self.choices else None

    def info(self):
        partner = self.partner()
        return next((info for other, info in self.options if other is partner), None)

    def _pair_paid(self, other):
        return self.logic._pets_meet_jogress_cost(self.pet, other)

    def paid(self, k):
        """Whether the first (0) or second (1) of the pair has paid the cost."""
        who = self.pet if k == 0 else self.partner()
        return who != "device" and who is not None and self.logic._pet_meets_jogress_cost(who)

    def device_ready(self):
        return bool(self.serial and self.adapter)

    def ready(self):
        partner = self.partner()
        if partner is None:
            return False
        if partner == "device":
            return self.device_ready() and self.logic._pet_meets_jogress_cost(self.pet)
        return self.info() is not None and self._pair_paid(partner)

    def exchanging(self):
        return self.logic.serial_session is not None

    def seconds_left(self):
        session = self.logic.serial_session
        return int(session.seconds_left) if session else 0

    def running(self):
        return self.run_t is not None or self.exchanging()

    def can_go(self):
        return not self.running()

    def merged(self):
        if self.run_t is None:
            return 0.0
        t = max(0.0, min(1.0, (self.t - self.run_t) / MERGE))
        return t * t * (3 - 2 * t)

    def moving(self):
        return self.run_t is not None

    def state(self):
        return (self.pick, self.run_t is not None, self.exchanging(), self.seconds_left(), self.line, self.adapter)

    def describe(self):
        if self.line:
            return self.line
        if self.run_t is not None:
            return "Jogress!"
        if self.exchanging():
            return self.logic.status_text or "Hold your device to the adapter"
        partner = self.partner()
        if partner is None:
            return "No partner for it in the party"
        if partner == "device":
            if not self.adapter:
                return "DEVICE: plug in a D-Com adapter"
            if not self.logic._pet_meets_jogress_cost(self.pet):
                return f"It needs {self.cost} full first"
            return "DEVICE: A starts the exchange"
        if not self._pair_paid(partner):
            return f"Both need {self.cost} full first"
        info = self.info() or {}
        return f"With {partner.name}: " + ("both evolve" if info.get("is_dual") else "one Digimon")

    # ------------------------------------------------------------ what it does
    def step(self, d):
        if self.running() or len(self.choices) < 2:
            return
        self.pick = (self.pick + d) % len(self.choices)
        self.line = None
        runtime_globals.game_sound.play("menu")
        self.scene.sync_strip()

    def choose(self, pet):
        """A tap on a partner in the strip."""
        if self.running():
            return False
        for n, other in enumerate(self.choices):
            if other is pet:
                self.pick, self.line = n, None
                runtime_globals.game_sound.play("menu")
                self.scene.sync_strip()
                return True
        return False

    def go(self, rect):
        """JOGRESS: the pair merges and the cutscene takes over; the real
        device: the exchange opens. Refused (the shake) when it cannot be."""
        if self.running():
            return
        board = self.scene.board
        rect = rect or board.go_rect
        if not self.ready():
            runtime_globals.game_sound.play("cancel")
            if rect is not None:
                scale = board.manager.ui_scale
                press.refuse(board.manager, (board.rect.x + rect.x * scale, board.rect.y + rect.y * scale,
                                             rect.w * scale, rect.h * scale))
            self.line = self.describe() if self.line is None else self.line
            return
        self.line = None
        if self.partner() == "device":
            press.then(board, rect, self._open_exchange)
        else:
            press.then(board, rect, self._merge)

    def _merge(self):
        runtime_globals.game_sound.play("menu")
        self.run_t = self.t

    def _open_exchange(self):
        self.line = self.logic.confirm(self.pet, None)
        self.scene.sync_strip()

    def update(self):
        self.t += 1.0 / max(1, constants.FRAME_RATE)
        if self.run_t is not None:
            if not self.done and self.t - self.run_t >= MERGE + 0.1:
                self.done = True                # the pair stays merged until the cutscene takes over
                said = self.logic.confirm(self.pet, self.partner())
                if not runtime_globals.game_state_update:
                    # it did not happen (the pair changed meanwhile): say why
                    self.run_t, self.done = None, False
                    self.line = said or "They cannot jogress now"
                    self.scene.after_failed_jogress()
        elif self.exchanging():
            said = self.logic.poll()
            if said:
                self.line = said
                self.scene.sync_strip()

    def stop(self):
        self.logic.stop()


class SceneStatus(BaseScene):
    THEME = "PURPLE"
    TITLE = "STATUS"
    #: BACK shows only inside the jogress, in the slot JOGRESS leaves
    HAS_BACK = True

    def __init__(self) -> None:
        self.board = None
        self.selector = None
        self.jog_button = None
        self.flow = None
        self.logic = StatusJogress()
        self._tick = 0
        self._party_key = None
        self._strip_key = None
        super().__init__()
        self.back_button.visible = False
        self.jog_button = JogressButton(self.open_jogress)
        self.ui_manager.add_component(self.jog_button)
        self.ui_manager.set_input_manager(runtime_globals.game_input)
        self.ui_manager.set_focused_component(self.board)
        self.on_shown()
        self.selector.settle()
        self._party_key = self._key_of_party()
        runtime_globals.game_console.log("[SceneStatus] Status (UI rework) initialized.")

    # ------------------------------------------------------------ building
    def setup_content(self):
        self.board = StatusBoard(self)
        self.ui_manager.add_component(self.board)
        selector = PetSelector(*STRIP_RECT)
        selector.pet_scale = 2
        selector.animate = True
        selector.is_dynamic = True
        selector.focusable = False              # LEFT/RIGHT change the Digimon from anywhere
        selector.set_pets(game_globals.pet_list)
        selector.set_interactive(True)
        selector.activation_callback = self._strip_pressed
        selector.disabled_callback = self._strip_refused
        self.selector = selector
        self.ui_manager.add_component(selector)
        self.board.set_party(game_globals.pet_list)     # the first Digimon, as the old scene

    # ------------------------------------------------------------ the strip
    def _strip_pressed(self):
        cell = self.selector.get_activation_cell()
        if not 0 <= cell < len(self.board.pets):
            return False
        if self.flow:
            if self.board.pets[cell] is self.flow.pet:
                return True
            if not self.flow.choose(self.board.pets[cell]):
                self._strip_refused(cell)
            return True
        if self.board.show(cell):
            runtime_globals.game_sound.play("menu")
        return True

    def _strip_refused(self, cell):
        runtime_globals.game_sound.play("cancel")
        if self.flow and 0 <= cell < len(self.board.pets) and not self.flow.running():
            self.flow.line = f"{self.board.pets[cell].name} cannot jogress with it"

    def sync_strip(self):
        """The Digimon shown is the filled cell; in the jogress the pair in
        its two colours and only the partners that fit lit."""
        selector, board = self.selector, self.board
        pets = board.pets
        if self.flow:
            flow = self.flow
            shown = pets.index(flow.pet) if flow.pet in pets else 0
            selected, themes = [shown], {shown: PAIR_THEMES[0]}
            partner = flow.partner()
            if partner not in (None, "device") and partner in pets:
                selected.append(pets.index(partner))
                themes[selected[-1]] = PAIR_THEMES[1]
            enabled = [shown] + [pets.index(other) for other, _info in flow.options if other in pets]
        else:
            selected, themes, enabled = [board.index] if pets else [], {}, list(range(len(pets)))
        key = (tuple(selected), tuple(sorted(themes.items())), tuple(enabled), len(pets))
        if key != self._strip_key:
            self._strip_key = key
            selector.clear_custom_themes()
            for index, theme in themes.items():
                selector.set_pet_custom_theme(index, theme)
            selector.set_enabled_pets(enabled)
            selector.selected_pets = selected
            selector.needs_redraw = True
        if pets:
            selector.focused_cell = board.index
            if selector.cell_positions:
                selector._ensure_visible(board.index)

    def on_shown(self):
        """Another Digimon is shown (StatusBoard.show)."""
        self.sync_strip()
        self._sync_button()

    # ------------------------------------------------------------ the JOGRESS button
    def _jogress_state(self):
        """(None, no jogress for it; "dim", none ready; "ready") and the bar's line."""
        pet = self.board.pet
        if pet is None or not can_take_part(pet) or not any(is_jogress(e) for e in getattr(pet, "evolve", None) or ()):
            return None, ""
        partners = self.logic.partners(pet, game_globals.pet_list)
        ready = [other for other, _info in partners if self.logic._pets_meet_jogress_cost(pet, other)]
        if ready:
            return "ready", f"JOGRESS with {ready[0].name}"
        if partners:
            return "dim", f"JOGRESS: both need {self.logic._get_jogress_cost(pet)} full"
        return "dim", "JOGRESS: no partner in the party"

    def _sync_button(self):
        button = self.jog_button
        if button is None:
            return
        state, line = self._jogress_state()
        visible = state is not None and self.flow is None
        if state is not None:
            button.set_state(state, line)
        if button.visible != visible:
            button.visible = visible
            button.needs_redraw = True
            if not visible and button.focused:
                self.ui_manager.set_focused_component(self.board)

    def open_jogress(self):
        if self.flow or self.board.pet is None or not self.jog_button.visible:
            return
        runtime_globals.game_sound.play("menu")
        self.flow = JogressFlow(self, self.logic, self.board.pet)
        self.board.open_jogress(self.flow)
        self.set_title("JOGRESS")
        self.back_button.visible = True
        self.ui_manager.master_ui_dirty = True
        self._sync_button()
        self.sync_strip()
        self.ui_manager.set_focused_component(self.board)

    def close_jogress(self):
        if not self.flow:
            return
        self.flow.stop()
        self.flow = None
        self.board.close_jogress()
        self.set_title("STATUS")
        self.back_button.visible = False
        self.ui_manager.master_ui_dirty = True
        self.ui_manager.set_focused_component(self.board)
        self._sync_button()
        self.sync_strip()

    def after_failed_jogress(self):
        """The pair could not jogress after all: what the party is now."""
        self._sync_button()
        self.sync_strip()

    # ------------------------------------------------------------ leaving
    def on_back(self):
        """B and BACK: out of the exchange, of the jogress, off the group
        being read; then the main screen, as the old scene's B."""
        if self.flow:
            if self.flow.run_t is not None:
                return
            runtime_globals.game_sound.play("cancel")
            if self.flow.exchanging():
                self.flow.stop()
                self.flow.line = "Exchange cancelled"
                self.sync_strip()
            else:
                self.close_jogress()
            return
        if self.board.focus is not None:
            runtime_globals.game_sound.play("cancel")
            self.board.focus, self.board.line = None, None
            self.board.needs_redraw = True
            return
        self.on_exit()

    def on_exit(self):
        if self.flow and self.flow.run_t is not None:
            return                              # the pair is merging: the cutscene comes next
        super().on_exit()

    def on_leave(self):
        self.logic.stop()

    # ------------------------------------------------------------ each frame
    def _key_of_party(self):
        return tuple((id(p), p.name, p.stage, getattr(p, "state", "") == "dead") for p in game_globals.pet_list)

    def _refresh(self):
        """Values change while the scene is open (the evolution timer), and
        the party can (a Digimon evolving or dying by itself)."""
        key = self._key_of_party()
        if key != self._party_key:
            self._party_key = key
            shown = self.board.pet
            if self.flow and not self.flow.running():
                self.close_jogress()
            if not self.flow:
                party = list(game_globals.pet_list)
                index = next((i for i, p in enumerate(party) if p is shown), 0)
                self.selector.set_pets(party)
                self._strip_key = None
                self.board.set_party(party, index)
                self.selector.settle()
                self.on_shown()
                return
        self.board.refresh()
        self._sync_button()

    def update(self):
        self._tick += 1
        if self._tick % REFRESH_EVERY == 0 and not runtime_globals.game_state_update:
            self._refresh()
        self.description = self.board.describe()
        super().update()

    def handle_event(self, event):
        event_type, _data = event
        manager = self.ui_manager
        if event_type in ("UP", "DOWN", "LEFT", "RIGHT", "A", "L", "R") and manager.focused_index < 0:
            manager.set_focused_component(self.board)    # the pointer left the focus nowhere
        if event_type in ("L", "R"):
            d = 1 if event_type == "R" else -1
            if self.flow:
                self.flow.step(d)
                self.board.busy()
            else:
                self.board.step_pet(d)
            return True
        return super().handle_event(event)
