"""
EVENT (UI rework 3.0, 2026-11-17) - the Digimon Twin's Event Communication
from the LINK tab, as the owner approved it from the mockups (L11), in place
of the old Event view's choosing screen (its playback stays:
event_communication_view plays ACCESS, OK!, the outcome and the result, and
its BACK comes back here).

    stage   the two sides facing each other (utils.event_communication
            .sides: the first Digimon's device on the left, the other on the
            right), and between them an animated "?" (owner, 2026-11-24:
            what the Event gives is a surprise), the link running to it
            from both sides
    START   one Event for the group: every Digimon of the module that can
            link takes part (events.mode LOCAL)
    a Twin  with a serial adapter connected (events.mode SERIAL) the strip
            picks the one Digimon that links with a real Twin, shown on the
            right as its device; START opens the D-Com link (event_link)

EVENT LINK (``EventLinkView``, the Battle scene's ``event_link``; code_audit
Q2, 2026-11-24): the Event with a real Twin over the D-Com adapter, on the
frame as the D-COM link is (link_device_views.DComLinkView). The exchange
is still DComView's (``event_module``), its core (link_core): the stage shows
our Digimon and the Twin, the wait ("PICK EVENT ON THE TWIN"), the data
going across and the seconds left; the tiles are START (we start the Event)
and CANCEL, the adapters to pick from when several are plugged in, RETRY
when none answered, TRY AGAIN when the wait ran out.
"""
import pygame

from core import game_globals, runtime_globals
from scenes.battle_views.link_common import (BLUE, GRID, GRID_TALL, Card, FramedScreen, PickStrip, arrows,
                                             device_art, gold_plate, idle_frame, pet_art, wrap)
from scenes.battle_views.link_core import CoreScreen, enabled, shown, text_of
from ui.battle_kit import (GOLD, fonts as _fonts, mix as _mix, picture as _picture, plate_colors as _plate_colors,
                           text as _text, title as _title)
from ui import pixel_art
from utils import event_communication as events
from utils.module_utils import get_module

#: The mystery between the two sides (owner, 2026-11-24: "show just an
#: animated '?', the icons used are not correct"): a dot glyph as the
#: devices' screens draw, gold on a dark outline, 1x, shown at 2x. It bobs a
#: dot up and down, QUESTION_MS a state (test_flash_safety: 0.2 s or more).
QUESTION = (".#####.",
            "##...##",
            "##...##",
            ".....##",
            "....##.",
            "...##..",
            "..##...",
            "..##...",
            ".......",
            "..##...",
            "..##...")
QUESTION_MS = 500


def question_art():
    """The "?" (16x16 at 1x, outlined) at 2x. Cached."""
    if "question" in _art:
        return _art["question"]
    c = pygame.Surface((16, 16), pygame.SRCALPHA)
    left = (16 - len(QUESTION[0])) // 2
    top = (16 - len(QUESTION)) // 2
    for y, row in enumerate(QUESTION):
        for x, dot in enumerate(row):
            if dot == "#":
                c.set_at((left + x, top + y), GOLD if y < 8 else _mix(GOLD, (255, 255, 255), 0.25))
    out = c.copy()
    for y in range(16):
        for x in range(16):
            if c.get_at((x, y)).a:
                continue
            if any(0 <= x + dx < 16 and 0 <= y + dy < 16 and c.get_at((x + dx, y + dy)).a > 0
                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                out.set_at((x, y), (24, 10, 18))
    _art["question"] = pygame.transform.scale(out, (32, 32))
    return _art["question"]


_art = {}


class EventView(FramedScreen):
    TITLE = "EVENT"

    def setup(self, module_name=None, **_ignored):
        self.module_name = module_name
        self.module = get_module(module_name) if module_name else None
        self.pets = events.candidates(game_globals.pet_list, self.module)
        self.mode = events.mode(game_globals.pet_list, self.module)
        if self.mode == events.SERIAL:
            names = {id(p) for p in self.pets}

            def reason(pet):
                if id(pet) not in names:
                    return f"{pet.name} has no Event Communication"
                why = events.block_reason(pet)
                return f"{pet.name} cannot link: {why}" if why else None
            self.strip = PickStrip(1, reason=reason, chosen=[p for p in self.pets if events.block_reason(p) is None][:1],
                                   on_change=lambda: self.refresh("start"),
                                   note=lambda pet: f"{pet.name}: A to link it with a real Twin")
            self.GRID_RECT = GRID
            self.stage = pygame.Rect(0, 0, 232, 108)
            self.go = pygame.Rect(0, 112, 232, 40)
        else:
            self.GRID_RECT = GRID_TALL
            self.stage = pygame.Rect(0, 0, 232, 150)
            self.go = pygame.Rect(0, 154, 232, 40)

    def screen_text(self):
        if self.mode == events.SERIAL:
            return "Pick the Digimon that links with a real Twin"
        return f"{self.module_name} Event Communication"

    # ------------------------------------------------------------ who links
    def group(self):
        if self.mode == events.SERIAL:
            return self.strip.chosen[:1] if self.strip else []
        return [pet for pet in self.pets if events.block_reason(pet) is None]

    def refusal(self):
        group = self.group()
        if self.mode == events.SERIAL:
            pet = group[0] if group else None
            reason = events.link_reason(pet, self.module)
            return None if reason is None else ("Pick a Digimon below" if pet is None else reason)
        if self.mode == events.OFFLINE:
            return "Two of its Digimon, or a real Twin through the adapter"
        if len(group) < 2:
            return "Two Digimon that can link are needed"
        return events.group_reason(group, self.module)

    # ------------------------------------------------------------ tiles
    def layout(self):
        return [("start", self.go)]

    def card(self, key, size):
        refusal = self.refusal()
        star = _star()
        w, h = size

        def paint(lit, arrow=-1):
            def draw(s):
                art = pixel_art.tint(star, (110, 110, 110)) if refusal else star
                s.blit(art, (22 - art.get_width() // 2, h // 2 - art.get_height() // 2))
                ink = (130, 120, 125) if refusal else (GOLD if lit else self.palette["text"])
                _title(s, "START", (42, h // 2 - 9), ink)
                arrows(s, w - 26, h // 2, lit, self.palette, arrow, off=bool(refusal))
            return _picture(size, draw)
        frames = [] if refusal else [paint(True, k % 4 if k % 4 < 3 else -1) for k in range(4)]
        if self.mode == events.SERIAL:
            text = "Links with a real Twin through the adapter"
        else:
            text = f"{len(self.group())} Digimon link: one Event for the group"
        card = Card("start", "START", paint(False), paint(True), refusal or text,
                    plate=gold_plate(self.palette, disabled=bool(refusal)), frames=frames, frame_ms=110, art_box=True)
        card.refusal = refusal
        return card

    def act(self, key):
        if key != "start":
            return
        group = self.group()
        if self.mode == events.SERIAL:
            runtime_globals.game_sound.play("menu")
            self.change_view("event_link", selected_pets=group[:1], event_module=self.module_name)
            return
        self.change_view("event_communication", module_name=self.module_name, start_with=group)

    # ------------------------------------------------------------ the stage
    def moving(self, ms):
        return True

    def decor(self, canvas, x, ms):
        palette = self.palette
        stage = self.stage.move(x, 0)
        key = ("stage", stage.size)
        if key not in self._cache:
            colors = _plate_colors(palette, fill=_mix(palette["panel_shadow"], (0, 0, 0), 0.2))
            self._cache[key] = pixel_art.bevel_shape(stage.w, stage.h, colors, left="point", right="point", cut=6)
            slot_colors = _plate_colors(palette, fill=_mix(palette["panel_shadow"], GOLD, 0.12))
            self._cache["slot"] = pixel_art.bevel_shape(48, 46, slot_colors, left="point", right="point", cut=5)
        canvas.blit(self._cache[key], stage)
        group = self.group()
        if self.mode == events.SERIAL:
            left, right = group[:1], []
        else:
            left, right = events.sides(group, self.module)
        rows = max(1, len(left), len(right))
        room = stage.h - 30
        size = 32 if rows <= max(1, room // 36) else 16
        step = min(size + 6, room // rows)
        top = stage.y + 8 + max(0, (room - step * rows) // 2)
        for side, members in ((0, left), (1, right)):
            for row, pet in enumerate(members):
                art = pet_art(pet, idle_frame(ms, (row * 2 + side) * 200), size, flip=side == 0)
                if art is None:
                    continue
                px = stage.x + 14 if side == 0 else stage.right - 14 - art.get_width()
                canvas.blit(art, (px, top + row * step))
        if self.mode == events.SERIAL:
            # The real Twin at the top of its side (owner, 2026-11-24: "the
            # icon needs to be positioned higher"), named under it, clear of
            # the footer
            twin = device_art("TWIN", 3)
            tx = stage.right - 16 - twin.get_width()
            canvas.blit(twin, (tx, stage.y + 6))
            label = _text("A REAL TWIN", palette["line"])
            canvas.blit(label, (min(stage.right - 8 - label.get_width(),
                                    tx + twin.get_width() // 2 - label.get_width() // 2),
                                stage.y + 8 + twin.get_height()))
        # between them: the "?", bobbing a dot every QUESTION_MS
        slot = pygame.Rect(stage.centerx - 24, stage.y + (18 if stage.h > 120 else 8), 48, 46)
        canvas.blit(self._cache["slot"], slot)
        mark = question_art()
        bob = 0 if (ms // QUESTION_MS) % 2 == 0 else 2
        canvas.blit(mark, (slot.centerx - mark.get_width() // 2, slot.centery - mark.get_height() // 2 - 1 + bob))
        for side in (-1, 1):                     # the link, each side to it
            for n in range(3):
                phase = ((ms / 1000 * 0.9) + n / 3) % 1.0
                lx = int(slot.centerx + side * (64 - 36 * phase))
                canvas.fill(GOLD if side < 0 else BLUE, (lx, slot.centery + 2, 2, 1))
        foot = (f"{self.module_name}  Event Communication" if self.mode != events.SERIAL
                else "Through the D-Com adapter")
        text = _text(foot, palette["line"])
        canvas.blit(text, (stage.centerx - text.get_width() // 2, stage.bottom - 14))


def _star():
    """The EVENT tile's gold star (the LINK tab's)."""
    from scenes.battle_views.battle_tabs_view import BattleTabsView
    return BattleTabsView._star()


# ---------------------------------------------------------------- EVENT LINK
class EventLinkView(CoreScreen):
    """The Event with a real Twin through the adapter (see the module doc)."""

    TITLE = "EVENT"
    STAGE = pygame.Rect(0, 0, 232, 150)

    def setup(self, **kwargs):
        self.GRID_RECT = GRID_TALL
        super().setup(**kwargs)

    def make_core(self, proxy, change_view, selected_pets=None, event_module=None, **_ignored):
        from scenes.connect_views import dcom_view
        self.module_name = event_module
        return dcom_view.DComView(proxy, change_view, selected_pets=selected_pets, event_module=event_module)

    # what the old view's tests and the scene browser reach
    @property
    def selected_pets(self):
        return self.core.selected_pets

    def _on_start(self, card=None):
        """The grid's START (a tile pressed), or a direct call: we start the
        Event."""
        if card is not None:
            return super()._on_start(card)
        return self.core._on_start()

    # ------------------------------------------------------------ the core's state
    def _adapters(self):
        """The adapters to pick from (the core offers several), else []."""
        if self.core.device_menu is None:
            return []
        return [desc for _port, desc in self.core.discovered_devices][:4]

    def _state(self):
        core = self.core
        if core.communicating:
            return "waiting"
        if self._adapters():
            return "adapters"
        if core.phase == "device_list":
            return "no_adapter"
        return "over"

    def shape(self):
        core = self.core
        return (self._state(), enabled(core.start_button), shown(core.start_button), text_of(core.start_button),
                len(self._adapters()))

    def screen_text(self):
        return text_of(self.core.status_label) or "Event with a real Twin"

    # ------------------------------------------------------------ tiles
    def layout(self):
        state = self._state()
        if state == "adapters":
            rows = [(f"adapter:{i}", pygame.Rect(0, i * 34, 232, 32)) for i in range(len(self._adapters()))]
            return rows + [("cancel", pygame.Rect(0, 154, 232, 40))]
        if state == "waiting" and shown(self.core.start_button):
            return [("start", pygame.Rect(0, 154, 114, 40)), ("cancel", pygame.Rect(118, 154, 114, 40))]
        if state in ("no_adapter", "over"):
            return [("retry", pygame.Rect(0, 154, 114, 40)), ("cancel", pygame.Rect(118, 154, 114, 40))]
        return [("cancel", pygame.Rect(0, 154, 232, 40))]

    def start_focus(self):
        keys = [k for k, _r in self.layout()]
        return "start" if "start" in keys else keys[0]

    def _word_card(self, key, size, word, description, gold=False, off=None):
        palette = self.palette

        def paint(lit):
            def draw(s):
                if gold:
                    _title(s, word, (size[0] // 2 - _fonts()[0].size(word)[0] // 2, size[1] // 2 - 9),
                           (130, 120, 125) if off else (GOLD if lit else palette["text"]))
                else:
                    text = _text(word, palette["highlight"] if lit else palette["text"])
                    s.blit(text, (size[0] // 2 - text.get_width() // 2, size[1] // 2 - text.get_height() // 2))
            return _picture(size, draw)
        if gold:
            card = Card(key, word, paint(False), paint(True), off or description,
                        plate=gold_plate(palette, disabled=bool(off)), art_box=True)
        else:
            card = Card(key, word, paint(False), paint(True), off or description, art_box=True)
        card.refusal = off
        return card

    def card(self, key, size):
        core = self.core
        if key == "start":
            word = text_of(core.start_button) or "START"
            off = None if enabled(core.start_button) else "The Twin is answering..."
            return self._word_card(key, size, word, "We start the Event: then the Twin answers", gold=True,
                                   off=off)
        if key == "retry":
            word = "RETRY" if self._state() == "no_adapter" else "TRY AGAIN"
            return self._word_card(key, size, word, "Look for the adapter again" if word == "RETRY"
                                   else "Open the link once more", gold=True)
        if key.startswith("adapter:"):
            desc = self._adapters()[int(key.split(":")[1])]
            return self._word_card(key, size, desc[:28], f"{desc}: A links through it")
        word = "CANCEL" if core.communicating else "BACK"
        return self._word_card(key, size, word, "Stops the link (nothing happens)" if word == "CANCEL"
                               else "Back to EVENT")

    def act(self, key):
        core = self.core
        if key == "start":
            core._on_start()
        elif key == "cancel":
            core._on_cancel()
        elif key == "retry":
            runtime_globals.game_sound.play("menu")
            if self._state() == "no_adapter":
                core._start_dcom_scan()
            else:
                self.change_view("event_link", selected_pets=list(core.selected_pets),
                                 event_module=self.module_name)
        elif key.startswith("adapter:"):
            runtime_globals.game_sound.play("menu")
            core._on_device_select(int(key.split(":")[1]))

    def on_back(self):
        self.core._on_cancel()
        return True

    # ------------------------------------------------------------ the stage
    def decor(self, canvas, x, ms):
        core = self.core
        palette = self.palette
        state = self._state()
        if state == "adapters":
            return
        r = self.STAGE.move(x, 0)
        key = ("stage", r.size)
        if key not in self._cache:
            colors = _plate_colors(palette, fill=_mix(palette["panel_shadow"], (0, 0, 0), 0.25))
            self._cache[key] = pixel_art.bevel_shape(r.w, r.h, colors, left="point", right="point", cut=6)
        canvas.blit(self._cache[key], r)
        waiting = core.communicating
        if waiting:
            lines = ("PICK EVENT", "ON THE TWIN")
        else:
            lines = {"no_adapter": ("NO ADAPTER",), "over": ("NO ANSWER",)}.get(state, ())
        for i, line in enumerate(lines):
            width = _fonts()[0].size(line)[0]
            _title(canvas, line, (r.centerx - width // 2, r.y + 6 + i * 17), GOLD)
        pet = core.pet
        art = pet_art(pet, idle_frame(ms), 48, flip=True) if pet is not None else None
        if art is not None:
            canvas.blit(art, (r.x + 14, r.y + 46))
        # The real Twin, as high as our Digimon stands (owner, 2026-11-24)
        twin = device_art("TWIN", 3)
        tx, ty = r.right - 20 - twin.get_width(), r.y + 46
        canvas.blit(twin, (tx, ty))
        if waiting:
            # the data: a packet at a time, across and back (slow, single dots)
            period = 1200
            n = (ms // period) % 8
            k = (ms % period) / period
            going = n % 2 == 0
            x0, x1 = r.x + 70, tx - 10
            px = int(x0 + (x1 - x0) * (k if going else 1 - k))
            for i in range(4):
                canvas.fill(GOLD if going else BLUE, (px - i * 4 * (1 if going else -1), r.y + 70, 2, 2))
            from scenes.connect_views import dcom_view
            left = max(0, int(dcom_view.COMM_TIMEOUT_SECONDS - (dcom_view.time.time() - core.comm_start_time)))
            seconds = _text(f"{left}s", palette["highlight"])
            canvas.blit(seconds, (r.centerx - seconds.get_width() // 2, r.y + 100))
            bar = pygame.Rect(r.x + 30, r.y + 114, r.w - 60, 3)
            canvas.fill(palette["panel"], bar)
            canvas.fill(GOLD, (bar.x, bar.y, int(bar.w * left / dcom_view.COMM_TIMEOUT_SECONDS), 3))
        status = text_of(core.status_label)
        for i, line in enumerate(wrap(status, r.w - 16)[:2]):
            text = _text(line, palette["text"])
            canvas.blit(text, (r.centerx - text.get_width() // 2, r.bottom - 28 + i * 12))
