"""
D-COM and WIFICOM (UI rework 3.0, 2026-11-17): a real device over the D-Com
adapter or over wificom.dev, as the owner approved from the mockups (L2-L5),
in place of the Connect scene's pet selection, protocol grid and status
screens. The exchange itself is still DComView's and WiFiComView's (their
cores, link_core).

    dcom            L2: the adapter's state (READY on its port, LOOKING, NO
                    ADAPTER with RETRY), BATTLE with the device line inside
                    it (the Digimon's own first), the strip picking the one
                    that fights; then the DigiXros chooser (xros) when it
                    has a form, then the link
    dcom_link       L3: the battle items (the iC's weapons), the charge
                    minigame, then the exchange: "press the button on the
                    device", the data going across, the seconds left, START
                    when we are the one to open it, CANCEL
    wificom         L4: the first time this session the warning over the
                    screen (NO first: owner's rule from the old view), then
                    GO ONLINE with the line inside it and the strip
    wificom_online  L5: the items and the charge, then online: the
                    service's state, the DigiROMs answered, BATTLE! when one
                    waits for the device to start, LEAVE (owner: not "Go
                    Offline")

A real device is a device, never a toy (owner, 2026-11-17).
"""
import math
import threading
import time

import pygame

from core import runtime_globals
from scenes.battle_views.link_common import (BLUE, GREEN, GRID_TALL, RED, Card, FramedScreen, LinePick, PickStrip,
                                             arrows, battle_reason, device_art, gold_plate, idle_frame, lamp,
                                             own_line, pet_art, plain_plate, wrap)
from scenes.battle_views.link_core import CoreScreen, enabled, shown, text_of
from ui.battle_kit import (GOLD, WHITE, clip as _clip, fonts as _fonts, mix as _mix, picture as _picture,
                           plate_colors as _plate_colors, sprite_crop as _sprite_crop, text as _text,
                           title as _title)
from ui import pixel_art

HEAD = pygame.Rect(0, 0, 232, 56)
GO = pygame.Rect(0, 62, 232, 70)


def link_art(key):
    """The LINK tab's picture of a link (its Connect sprite, cropped)."""
    if key == "wificom":
        return _sprite_crop("Connect_WifiCom", (21, 28, 50, 22))
    return _sprite_crop({"dcom": "Connect_DCom", "wifi": "Connect_LocalWifi"}[key], (14, 0, 64, 52))


def loop_icon():
    art = pixel_art.base_sprite("Icon_Loop") if hasattr(pixel_art, "base_sprite") else None
    return art


class _Front(FramedScreen):
    """A front screen: the head panel, the gold button with the line inside
    it, the strip picking one."""

    LINE_KEY = "go"
    _line = None

    def panel(self, size, fill=None, line=None, cut=6):
        key = ("panel", size, fill, line, cut)
        if key not in self._cache:
            colors = _plate_colors(self.palette, line=line,
                                   fill=fill or _mix(self.palette["panel_shadow"], (0, 0, 0), 0.2))
            self._cache[key] = pixel_art.bevel_shape(size[0], size[1], colors, left="point", right="point", cut=cut)
        return self._cache[key]

    #: Lines D-Com can record without a battle count as ready
    CAPTURE = False

    def setup_pick(self):
        self.strip = PickStrip(1, reason=battle_reason, on_change=lambda: self.refresh(self.LINE_KEY),
                               note=lambda pet: f"{pet.name}: A to make it fight")
        first = own_line(self.strip.chosen[0]) if self.strip.chosen else None
        self.pick = LinePick(type(self)._line or first, capture=self.CAPTURE)

    def line_changed(self):
        type(self)._line = self.pick.line

    def chosen(self):
        return self.strip.chosen[:1] if self.strip else []

    def head(self, canvas, x, art, lines, color, live, ms):
        r = HEAD.move(x, 0)
        canvas.blit(self.panel(r.size), r)
        right = r.x + 8
        if art is not None:
            canvas.blit(art, (r.x + 6, r.centery - art.get_height() // 2))
            right = r.x + 12 + art.get_width()
        lamp(canvas, (right + 4, r.y + 12), color, on=live or (ms // 500) % 2 == 0, palette=self.palette)
        for i, (line, ink) in enumerate(lines):
            if i == 0:
                _title(canvas, line, (right + 12, r.y + 4), ink)
            else:
                canvas.blit(_text(line, ink), (right + 12, r.y + 8 + i * 15))


# ---------------------------------------------------------------- L2 D-COM
class DComFrontView(_Front):
    TITLE = "D-COM"
    CAPTURE = True

    def setup(self, **_ignored):
        self.setup_pick()
        self.state = "searching"
        self.port = None
        self.found = None
        self._scan()

    def _scan(self):
        """Look for the adapter (the old view's scan, on a worker)."""
        self.state = "searching"
        self.found = None

        def worker():
            try:
                import serial.tools.list_ports  # noqa: F401
            except ImportError:
                self.found = ("error", "pyserial is not installed")
                return
            try:
                from scenes.connect_views import dcom_view
                devices = dcom_view.DComController().find_dcom_devices()
            except Exception as exc:  # pylint: disable=broad-except
                self.found = ("error", str(exc))
                return
            self.found = ("ok", devices)
        threading.Thread(target=worker, daemon=True).start()

    def screen_text(self):
        return "A real device on the D-Com adapter"

    def tick(self, ms):
        if self.found is not None:
            kind, value = self.found
            self.found = None
            if kind == "ok" and value:
                self.state, self.port = "ready", value[0]
            else:
                self.state, self.port = "none", None
                self.problem = value if kind == "error" else None
            self.refresh()

    def layout(self):
        if self.state == "none":
            return [("go", pygame.Rect(GO.x, GO.y, GO.w, 46))]
        return [("go", GO)]

    def card(self, key, size):
        if self.state == "none":
            loop = loop_icon()
            w, h = size

            def paint(lit, arrow=-1):
                def draw(s):
                    if loop is not None:
                        s.blit(loop, (22 - loop.get_width() // 2, h // 2 - loop.get_height() // 2))
                    _title(s, "RETRY", (42, 6), GOLD if lit else self.palette["text"])
                    s.blit(_text("Look for it again", self.palette["text"]), (42, 25))
                    arrows(s, w - 26, h // 2, lit, self.palette, arrow)
                return _picture(size, draw)
            card = Card("go", "RETRY", paint(False), paint(True), "Plug the D-Com in, then RETRY",
                        plate=gold_plate(self.palette), frames=[paint(True, k % 4 if k % 4 < 3 else -1)
                                                                for k in range(4)], frame_ms=110, art_box=True)
            card.refusal = None
            return card
        off = "Looking for the adapter..." if self.state == "searching" else (
            None if self.chosen() else "Pick the Digimon below")
        return self.line_card("go", size, "BATTLE", off=off, icon=_swords(),
                              description="Left/right: whose DigiROM; A: the charge, then the device")

    def act(self, key):
        if self.state == "none":
            runtime_globals.game_sound.play("menu")
            self._scan()
            self.refresh()
            return
        pets = self.chosen()
        line = self.pick.line
        type(self)._line = line
        port = self.port[0] if self.port else None
        runtime_globals.game_sound.play("menu")
        # Through the temporary-evolution chooser (it skips itself when the
        # Digimon has no form), as the old flow went
        self.change_view("xros", selected_pets=list(pets), next_view="dcom_link",
                         next_view_kwargs={"battle_format": line, "port": port})

    def decor(self, canvas, x, ms):
        if self.state == "ready":
            lines = [("READY", GREEN), (f"D-Com on {self.port[0]}", self.palette["text"])]
            color, live = GREEN, True
        elif self.state == "searching":
            lines = [("LOOKING" + "." * ((ms // 400) % 4), GOLD), ("for the adapter", self.palette["text"])]
            color, live = GOLD, False
        else:
            problem = getattr(self, "problem", None)
            lines = [("NO ADAPTER", RED), (problem[:28] if problem else "Plug in the D-Com", self.palette["text"])]
            color, live = RED, False
        self.head(canvas, x, link_art("dcom"), lines, color, live, ms)

    def moving(self, ms):
        return self.state == "searching"


def _swords():
    from scenes.battle_views.link_common import swords
    return swords()


# ---------------------------------------------------------------- the cores' items
class _CoreItems:
    """The battle items (the iC's weapons) a core offers before the charge,
    as tiles: one a row, FIGHT under them."""

    def item_layout(self):
        rows = self.core._wire_items()
        out = [(f"item:{i}", pygame.Rect(0, i * 34, 232, 32)) for i in range(min(4, len(rows)))]
        return out + [("fight", pygame.Rect(0, 154, 232, 40))]

    def item_card(self, key, size):
        rows = self.core._wire_items()
        if key == "fight":
            card = Card("fight", "FIGHT", _fight_art(self.palette, size, False), _fight_art(self.palette, size, True),
                        "On to the charge", plate=gold_plate(self.palette), art_box=True)
            card.refusal = None
            return card
        item, quantity = rows[int(key.split(":")[1])]
        art = None
        try:
            from utils.asset_utils import image_load
            module = runtime_globals.game_modules.get(getattr(item, "module", None))
            if module is not None and getattr(item, "sprite_name", None):
                import os
                art = pixel_art.fit_icon(image_load(os.path.join(module.folder_path, "items", item.sprite_name))
                                         .convert_alpha(), 24)
        except Exception:  # pylint: disable=broad-except
            art = None

        def paint(lit):
            def draw(s):
                if art is not None:
                    s.blit(art, (6, size[1] // 2 - art.get_height() // 2))
                s.blit(_text(item.name, self.palette["highlight"] if lit else self.palette["text"]), (36, 4))
                s.blit(_text(f"x{quantity}", self.palette["line"]), (size[0] - 28, size[1] // 2 - 6))
            return _picture(size, draw)
        card = Card(key, item.name, paint(False), paint(True), f"{item.name}: A uses it for this battle",
                    art_box=True)
        card.refusal = None
        return card

    def item_act(self, key):
        if key == "fight":
            self.core._end_battle_items()
        elif key.startswith("item:"):
            self.core._on_battle_item(int(key.split(":")[1]) + 1)


def _fight_art(palette, size, lit):
    w, h = size

    def draw(s):
        art = _swords()
        if art is not None:
            s.blit(art, (22 - art.get_width() // 2, h // 2 - art.get_height() // 2))
        _title(s, "FIGHT", (42, h // 2 - 9), GOLD if lit else palette["text"])
        arrows(s, w - 26, h // 2, lit, palette)
    return _picture(size, draw)


# ---------------------------------------------------------------- L3 D-COM LINK
class DComLinkView(_CoreItems, CoreScreen):
    TITLE = "D-COM"
    STAGE = pygame.Rect(0, 0, 232, 150)

    def setup(self, **kwargs):
        self.GRID_RECT = GRID_TALL
        super().setup(**kwargs)

    def make_core(self, proxy, change_view, selected_pets=None, battle_format=None, port=None, **_ignored):
        from scenes.connect_views import dcom_view
        return dcom_view.DComView(proxy, change_view, selected_pets=selected_pets, battle_format=battle_format,
                                  port=port)

    def shape(self):
        core = self.core
        items = len(core._wire_items()) if core.phase == "battle_items" else 0
        return (core.phase, bool(core.communicating), enabled(core.start_button), shown(core.start_button),
                text_of(core.start_button), items)

    def screen_text(self):
        return text_of(self.core.status_label) or "D-Com"

    def layout(self):
        core = self.core
        if core.phase == "battle_items":
            return self.item_layout()
        if shown(core.start_button) and core.communicating:
            return [("start", pygame.Rect(0, 154, 114, 40)), ("cancel", pygame.Rect(118, 154, 114, 40))]
        return [("cancel", pygame.Rect(0, 154, 232, 40))]

    def start_focus(self):
        keys = [k for k, _r in self.layout()]
        return "start" if "start" in keys else keys[0]

    def card(self, key, size):
        if key in ("fight",) or key.startswith("item:"):
            return self.item_card(key, size)
        palette = self.palette
        if key == "start":
            word = text_of(self.core.start_button) or "START"
            off = None if enabled(self.core.start_button) else "The device is answering..."

            def paint(lit):
                def draw(s):
                    _title(s, word, (size[0] // 2 - _fonts()[0].size(word)[0] // 2, size[1] // 2 - 9),
                           (130, 120, 125) if off else (GOLD if lit else palette["text"]))
                return _picture(size, draw)
            card = Card("start", word, paint(False), paint(True), off or "We open the exchange: then the device answers",
                        plate=gold_plate(palette, disabled=bool(off)), art_box=True)
            card.refusal = off
            return card
        word = "CANCEL" if self.core.communicating or self.core.phase == "minigame" else "BACK"

        def paint(lit):
            def draw(s):
                text = _text(word, palette["highlight"] if lit else palette["text"])
                s.blit(text, (size[0] // 2 - text.get_width() // 2, size[1] // 2 - text.get_height() // 2))
            return _picture(size, draw)
        card = Card("cancel", word, paint(False), paint(True),
                    "Stops the battle (the device keeps nothing)" if word == "CANCEL" else "Back to D-COM",
                    art_box=True)
        card.refusal = None
        return card

    def act(self, key):
        core = self.core
        if key == "start":
            core._on_start()
        elif key == "cancel":
            core._on_cancel()
        else:
            self.item_act(key)

    def on_back(self):
        core = self.core
        if core.phase == "minigame" and core.minigame:
            core._on_minigame_cancel()
        else:
            core._on_cancel()
        return True

    def decor(self, canvas, x, ms):
        if self.state == "ready":
            lines = [("READY", GREEN), (f"D-Com on {self.port[0]}", self.palette["text"])]
            color, live = GREEN, True
        elif self.state == "searching":
            lines = [("LOOKING" + "." * ((ms // 400) % 4), GOLD), ("for the adapter", self.palette["text"])]
            color, live = GOLD, False
        else:
            problem = getattr(self, "problem", None)
            lines = [("NO ADAPTER", RED), (problem[:28] if problem else "Plug in the D-Com", self.palette["text"])]
            color, live = RED, False
        self.head(canvas, x, link_art("dcom"), lines, color, live, ms)

    def moving(self, ms):
        return self.state == "searching"


def _swords():
    from scenes.battle_views.link_common import swords
    return swords()


# ---------------------------------------------------------------- the cores' items
class _CoreItems:
    """The battle items (the iC's weapons) a core offers before the charge,
    as tiles: one a row, FIGHT under them."""

    def item_layout(self):
        rows = self.core._wire_items()
        out = [(f"item:{i}", pygame.Rect(0, i * 34, 232, 32)) for i in range(min(4, len(rows)))]
        return out + [("fight", pygame.Rect(0, 154, 232, 40))]

    def item_card(self, key, size):
        rows = self.core._wire_items()
        if key == "fight":
            card = Card("fight", "FIGHT", _fight_art(self.palette, size, False), _fight_art(self.palette, size, True),
                        "On to the charge", plate=gold_plate(self.palette), art_box=True)
            card.refusal = None
            return card
        item, quantity = rows[int(key.split(":")[1])]
        art = None
        try:
            from utils.asset_utils import image_load
            module = runtime_globals.game_modules.get(getattr(item, "module", None))
            if module is not None and getattr(item, "sprite_name", None):
                import os
                art = pixel_art.fit_icon(image_load(os.path.join(module.folder_path, "items", item.sprite_name))
                                         .convert_alpha(), 24)
        except Exception:  # pylint: disable=broad-except
            art = None

        def paint(lit):
            def draw(s):
                if art is not None:
                    s.blit(art, (6, size[1] // 2 - art.get_height() // 2))
                s.blit(_text(item.name, self.palette["highlight"] if lit else self.palette["text"]), (36, 4))
                s.blit(_text(f"x{quantity}", self.palette["line"]), (size[0] - 28, size[1] // 2 - 6))
            return _picture(size, draw)
        card = Card(key, item.name, paint(False), paint(True), f"{item.name}: A uses it for this battle",
                    art_box=True)
        card.refusal = None
        return card

    def item_act(self, key):
        if key == "fight":
            self.core._end_battle_items()
        elif key.startswith("item:"):
            self.core._on_battle_item(int(key.split(":")[1]) + 1)


def _fight_art(palette, size, lit):
    w, h = size

    def draw(s):
        art = _swords()
        if art is not None:
            s.blit(art, (22 - art.get_width() // 2, h // 2 - art.get_height() // 2))
        _title(s, "FIGHT", (42, h // 2 - 9), GOLD if lit else palette["text"])
        arrows(s, w - 26, h // 2, lit, palette)
    return _picture(size, draw)


# ---------------------------------------------------------------- L3 D-COM LINK
class DComLinkView(_CoreItems, CoreScreen):
    TITLE = "D-COM"
    STAGE = pygame.Rect(0, 0, 232, 150)

    def setup(self, **kwargs):
        self.GRID_RECT = GRID_TALL
        super().setup(**kwargs)

    def make_core(self, proxy, change_view, selected_pets=None, battle_format=None, port=None, **_ignored):
        from scenes.connect_views import dcom_view
        return dcom_view.DComView(proxy, change_view, selected_pets=selected_pets, battle_format=battle_format,
                                  port=port)

    def shape(self):
        core = self.core
        items = len(core._wire_items()) if core.phase == "battle_items" else 0
        return (core.phase, bool(core.communicating), enabled(core.start_button), shown(core.start_button),
                text_of(core.start_button), items)

    def screen_text(self):
        return text_of(self.core.status_label) or "D-Com"

    def layout(self):
        core = self.core
        if core.phase == "battle_items":
            return self.item_layout()
        if shown(core.start_button) and core.communicating:
            return [("start", pygame.Rect(0, 154, 114, 40)), ("cancel", pygame.Rect(118, 154, 114, 40))]
        return [("cancel", pygame.Rect(0, 154, 232, 40))]

    def start_focus(self):
        keys = [k for k, _r in self.layout()]
        return "start" if "start" in keys else keys[0]

    def card(self, key, size):
        if key in ("fight",) or key.startswith("item:"):
            return self.item_card(key, size)
        palette = self.palette
        if key == "start":
            word = text_of(self.core.start_button) or "START"
            off = None if enabled(self.core.start_button) else "The device is answering..."

            def paint(lit):
                def draw(s):
                    _title(s, word, (size[0] // 2 - _fonts()[0].size(word)[0] // 2, size[1] // 2 - 9),
                           (130, 120, 125) if off else (GOLD if lit else palette["text"]))
                return _picture(size, draw)
            card = Card("start", word, paint(False), paint(True), off or "We open the exchange: then the device answers",
                        plate=gold_plate(palette, disabled=bool(off)), art_box=True)
            card.refusal = off
            return card
        word = "CANCEL" if self.core.communicating or self.core.phase == "minigame" else "BACK"

        def paint(lit):
            def draw(s):
                text = _text(word, palette["highlight"] if lit else palette["text"])
                s.blit(text, (size[0] // 2 - text.get_width() // 2, size[1] // 2 - text.get_height() // 2))
            return _picture(size, draw)
        card = Card("cancel", word, paint(False), paint(True),
                    "Stops the battle (the device keeps nothing)" if word == "CANCEL" else "Back to D-COM",
                    art_box=True)
        card.refusal = None
        return card

    def act(self, key):
        core = self.core
        if key == "start":
            core._on_start()
        elif key == "cancel":
            core._on_cancel()
        else:
            self.item_act(key)

    def on_back(self):
        core = self.core
        if core.phase == "minigame" and core.minigame:
            core._on_minigame_cancel()
        else:
            core._on_cancel()
        return True

    def _gift_art(self, core):
        """The item a Twin's D-VICE link gave (its module's art, 48 px), or
        None."""
        name = getattr(core, "dvice_gift", None)
        if not name:
            return None
        module = getattr(core.pet, "module", "")
        key = ("gift", module, name)
        if key not in self._cache:
            art = None
            try:
                from utils.inventory_utils import get_item_by_name
                item = get_item_by_name(module, name)
                sprite = (getattr(item, "sprite_name", "") or name) if item else name
                if not sprite.lower().endswith(".png"):
                    sprite += ".png"
                art = pixel_art.fit_icon(pygame.image.load(f"modules/{module}/items/{sprite}").convert_alpha(),
                                         48)
            except Exception:
                art = None
            self._cache[key] = art
        return self._cache[key]

    def decor(self, canvas, x, ms):
        core = self.core
        if core.phase in ("battle_items", "minigame"):
            if core.phase == "battle_items":
                return
            return
        palette = self.palette
        r = self.STAGE.move(x, 0)
        key = ("stage", r.size)
        if key not in self._cache:
            colors = _plate_colors(palette, fill=_mix(palette["panel_shadow"], (0, 0, 0), 0.25))
            self._cache[key] = pixel_art.bevel_shape(r.w, r.h, colors, left="point", right="point", cut=6)
        canvas.blit(self._cache[key], r)
        waiting = core.communicating
        if waiting:
            for i, line in enumerate(("PRESS THE BUTTON", "ON THE DEVICE")):
                width = _fonts()[0].size(line)[0]
                _title(canvas, line, (r.centerx - width // 2, r.y + 6 + i * 17), GOLD)
        pet = core.pet
        art = pet_art(pet, idle_frame(ms), 48, flip=True) if pet is not None else None
        if art is not None:
            canvas.blit(art, (r.x + 14, r.y + 46))
        device = device_art(core.battle_format or "DMC", 3)
        canvas.blit(device, (r.right - 20 - device.get_width(), r.y + 70 - device.get_height() // 2))
        if waiting:
            # the data: a packet at a time, across and back (slow, single dots)
            period = 1200
            n = (ms // period) % 8
            k = (ms % period) / period
            going = n % 2 == 0
            x0, x1 = r.x + 70, r.right - 30 - device.get_width()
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


# ---------------------------------------------------------------- L4 WIFICOM
WARNING = ("Omnipet joins wificom.dev as if it were a real device. Some communities do not allow simulated "
           "pets. Check that Omnipet is welcome before you connect.")


class WiFiComFrontView(_Front):
    TITLE = "WIFICOM"
    #: The warning was agreed to this session
    _agreed = False

    def setup(self, **_ignored):
        self.setup_pick()
        self.warning = not type(self)._agreed

    def screen_text(self):
        return "Read this before you connect" if self.warning else "A real device over WiFiCom"

    def layout(self):
        if self.warning:
            return [("no", pygame.Rect(24, 112, 84, 26)), ("yes", pygame.Rect(124, 112, 84, 26))]
        return [("go", GO)]

    def start_focus(self):
        return "no" if self.warning else "go"

    def card(self, key, size):
        palette = self.palette
        if key in ("no", "yes"):
            word = key.upper()

            def paint(lit):
                def draw(s):
                    text = _text(word, palette["highlight"] if lit else palette["text"])
                    s.blit(text, (size[0] // 2 - text.get_width() // 2, size[1] // 2 - text.get_height() // 2))
                return _picture(size, draw)
            card = Card(key, word, paint(False), paint(True),
                        "Not now: back to LINK" if key == "no" else "Connect anyway (asked once a session)",
                        art_box=True, plate=plain_plate(palette, line=GOLD) if key == "yes" else None)
            card.refusal = None
            return card
        off = None if self.chosen() else "Pick the Digimon below"
        return self.line_card("go", size, "GO ONLINE", off=off,
                              description="Left/right: whose DigiROM; A: the charge, then online")

    def act(self, key):
        if key == "no":
            runtime_globals.game_sound.play("cancel")
            self.change_view("main_menu", tab="link")
            return
        if key == "yes":
            runtime_globals.game_sound.play("menu")
            type(self)._agreed = True
            self.warning = False
            if self.strip is not None:
                self.strip.selector.visible = True
            self.build("go")
            self.scene.set_description(self.screen_text())
            return
        line = self.pick.line
        type(self)._line = line
        runtime_globals.game_sound.play("menu")
        self.change_view("xros", selected_pets=list(self.chosen()), next_view="wificom_online",
                         next_view_kwargs={"battle_format": line})

    def tick(self, ms):
        if self.strip is not None and self.strip.selector.visible == self.warning:
            self.strip.selector.visible = not self.warning
            self.strip.selector.focusable = not self.warning

    def decor(self, canvas, x, ms):
        palette = self.palette
        art = link_art("wificom")
        r = HEAD.move(x, 0)
        canvas.blit(self.panel(r.size), r)
        if art is not None:
            canvas.blit(art, (r.x + 6, r.centery - art.get_height() // 2))
        right = r.x + 14 + (art.get_width() if art is not None else 0)
        _title(canvas, "WIFICOM.DEV", (right, r.y + 8), palette["highlight"])
        canvas.blit(_text("Battle players online", palette["text"]), (right, r.y + 30))
        if not self.warning:
            return
        veil = pygame.Surface((232, 196), pygame.SRCALPHA)
        veil.fill((10, 4, 8, 170))
        canvas.blit(veil, (x, 0))
        sheet = pygame.Rect(x + 8, 8, 216, 140)
        canvas.blit(self.panel(sheet.size, fill=_mix(palette["panel_shadow"], (0, 0, 0), 0.3), line=GOLD, cut=8),
                    sheet)
        title = "BEFORE YOU GO"
        _title(canvas, title, (sheet.centerx - _fonts()[0].size(title)[0] // 2, sheet.y + 6), GOLD)
        for i, line in enumerate(wrap(WARNING, sheet.w - 20)[:6]):
            canvas.blit(_text(line, palette["text"]), (sheet.x + 10, sheet.y + 26 + i * 12))


# ---------------------------------------------------------------- L5 ONLINE
class WiFiComOnlineView(_CoreItems, CoreScreen):
    TITLE = "WIFICOM"
    HEAD = pygame.Rect(0, 0, 232, 64)
    LOG = pygame.Rect(0, 66, 232, 84)

    def setup(self, **kwargs):
        self.GRID_RECT = GRID_TALL
        self.log = []
        self._seen = None
        super().setup(**kwargs)

    def make_core(self, proxy, change_view, selected_pets=None, battle_format=None, **_ignored):
        from scenes.connect_views import wificom_view
        return wificom_view.WiFiComView(proxy, change_view, selected_pets=selected_pets, battle_format=battle_format)

    def shape(self):
        core = self.core
        items = len(core._wire_items()) if core.phase == "battle_items" else 0
        return (core.phase, core.pending is not None, items)

    def screen_text(self):
        return text_of(self.core.status_label) or "WiFiCom"

    def tick(self, ms):
        super().tick(ms)
        status = text_of(self.core.status_label)
        if status and status != self._seen:
            self._seen = status
            stamp = time.strftime("%H:%M")
            self.log.insert(0, (stamp, status))
            del self.log[4:]

    def layout(self):
        core = self.core
        if core.phase == "battle_items":
            return self.item_layout()
        return [("go", pygame.Rect(0, 154, 232, 40))]

    def card(self, key, size):
        if key == "fight" or key.startswith("item:"):
            return self.item_card(key, size)
        palette = self.palette
        if self.core.pending is not None:
            w, h = size

            def paint(lit, arrow=-1):
                def draw(s):
                    art = _swords()
                    if art is not None:
                        s.blit(art, (22 - art.get_width() // 2, h // 2 - art.get_height() // 2))
                    _title(s, "BATTLE!", (42, h // 2 - 9), GOLD if lit else palette["text"])
                    arrows(s, w - 26, h // 2, lit, palette, arrow)
                return _picture(size, draw)
            card = Card("go", "BATTLE!", paint(False), paint(True), "The device is waiting: BATTLE! starts it",
                        plate=gold_plate(palette), frames=[paint(True, k % 4 if k % 4 < 3 else -1) for k in range(4)],
                        frame_ms=110, art_box=True)
        else:
            def paint(lit):
                def draw(s):
                    text = _text("LEAVE", palette["highlight"] if lit else palette["text"])
                    s.blit(text, (size[0] // 2 - text.get_width() // 2, size[1] // 2 - text.get_height() // 2))
                return _picture(size, draw)
            card = Card("go", "LEAVE", paint(False), paint(True), "Leaves WiFiCom: back to the LINK tab",
                        art_box=True)
        card.refusal = None
        return card

    def act(self, key):
        core = self.core
        if key == "go":
            if core.pending is not None:
                core._on_battle()
            else:
                core._on_back()
        else:
            self.item_act(key)

    def on_back(self):
        core = self.core
        if core.phase == "minigame" and core.minigame:
            core._on_minigame_cancel()
        else:
            core._on_back()
        return True

    def decor(self, canvas, x, ms):
        core = self.core
        if core.phase != "online":
            return
        palette = self.palette
        head = self.HEAD.move(x, 0)
        canvas.blit(_panel(self, head.size), head)
        art = link_art("wificom")
        right = head.x + 8
        if art is not None:
            canvas.blit(art, (head.x + 6, head.y + 8))
            right = head.x + 12 + art.get_width()
        from services.wificom_service import STATE_ONLINE, wificom_service
        online = wificom_service.state == STATE_ONLINE
        lamp(canvas, (right + 4, head.y + 12), GREEN if online else GOLD, on=online or (ms // 500) % 2 == 0,
             palette=palette)
        _title(canvas, "ONLINE" if online else "CONNECTING", (right + 12, head.y + 4), GREEN if online else GOLD)
        line = "A DigiROM is waiting!" if core.pending is not None else (
            "Waiting for a DigiROM" + "." * ((ms // 400) % 4) if online else text_of(core.status_label))
        canvas.blit(_text(_clip(line, head.w - 16), GOLD if core.pending is not None else palette["text"]),
                    (head.x + 8, head.y + 26))
        pet = core.pet
        if pet is not None:
            small = pet_art(pet, idle_frame(ms), 16)
            if small is not None:
                canvas.blit(small, (head.x + 8, head.y + 42))
            device = device_art(core.battle_format or "DMC", 1)
            canvas.blit(device, (head.x + 28, head.y + 44))
            canvas.blit(_text(f"{pet.name} on {core.battle_format}", palette["line"]), (head.x + 48, head.y + 44))
        log = self.LOG.move(x, 0)
        canvas.blit(_panel(self, log.size, dark=False), log)
        canvas.blit(_text("WHAT HAPPENED", palette["highlight"]), (log.x + 8, log.y + 4))
        # Newest first, each line wrapped by the room it has (it was cut at
        # 28 letters, mid-word); what does not fit the panel is left out,
        # its last line ending in ".."
        room, bottom, y = log.right - 6 - (log.x + 50), log.bottom - 3, log.y + 20
        for stamp, text in self.log[:4]:
            if y + 11 > bottom:
                break
            canvas.blit(_text(stamp, palette["line"]), (log.x + 8, y))
            lines = wrap(text, room) or [""]
            for j, line in enumerate(lines):
                last = y + 12 + 11 > bottom
                if last and j < len(lines) - 1:
                    line = _clip(line + " ..", room)
                canvas.blit(_text(line, palette["text"]), (log.x + 50, y))
                y += 12
                if last:
                    break
            y += 3


def _panel(view, size, dark=True):
    key = ("panel", size, dark)
    if key not in view._cache:
        fill = _mix(view.palette["panel_shadow"], (0, 0, 0), 0.2) if dark else None
        view._cache[key] = pixel_art.bevel_shape(size[0], size[1], _plate_colors(view.palette, fill=fill),
                                                 left="point", right="point", cut=6)
    return view._cache[key]


__all__ = ["DComFrontView", "DComLinkView", "WiFiComFrontView", "WiFiComOnlineView", "math", "WHITE", "RED",
           "shown"]
