"""
EVENT (UI rework 3.0, 2026-11-17) - the Digimon Twin's Event Communication
from the LINK tab, as the owner approved it from the mockups (L11), in place
of the old Event view's choosing screen (its playback stays:
event_communication_view plays ACCESS, OK!, the outcome and the result, and
its BACK comes back here).

    stage   the two sides facing each other (utils.event_communication
            .sides: the first Digimon's device on the left, the other on the
            right), and between them what the Event can give, turning
            slowly (owner: "add something in the space between the pets"):
            the module's own outcomes (Giant Meat, Sandbag, Random Feed,
            the special Digitama, nothing), the link running to it from
            both sides
    START   one Event for the group: every Digimon of the module that can
            link takes part (events.mode LOCAL)
    a Twin  with a serial adapter connected (events.mode SERIAL) the strip
            picks the one Digimon that links with a real Twin, shown on the
            right as its device; START opens the D-Com link (event_link)
"""
import os

import pygame

from core import game_globals, runtime_globals
from scenes.battle_views.link_common import (BLUE, GOLD, GRID, GRID_TALL, Card, FramedScreen, PickStrip, _mix,
                                             _picture, _plate_colors, _text, _title, arrows, device_art,
                                             gold_plate, idle_frame, pet_art)
from ui import pixel_art
from utils import event_communication as events
from utils.module_utils import get_module

#: What each outcome is called on the screen
NAMES = {"fill_hunger": "GIANT MEAT", "fill_strength": "SANDBAG", "item": "RANDOM FEED",
         "egg": "SPECIAL EGG", "nothing": "NOTHING"}


def prize_art(outcome):
    """An outcome's picture (16x16 at 1x, outlined), shown at 2x: the Giant
    Meat is the game's own Food."""
    key = ("prize", outcome)
    if key in _prizes:
        return _prizes[key]
    c = pygame.Surface((16, 16), pygame.SRCALPHA)
    if outcome == "fill_hunger":
        food = pixel_art.base_sprite("Protein") if hasattr(pixel_art, "base_sprite") else None
        meat = None
        try:
            from utils.asset_utils import image_load
            meat = pixel_art.native_pixels(image_load(os.path.join("assets", "items", "protein.png")).convert_alpha())
            box = meat.get_bounding_rect()
            meat = meat.subsurface(box).copy() if box.w else meat
        except Exception:
            meat = food
        if meat is not None:
            c.blit(meat, (8 - meat.get_width() // 2, 8 - meat.get_height() // 2))
        else:
            pygame.draw.ellipse(c, (176, 84, 52), (2, 3, 11, 9))
    elif outcome == "fill_strength":
        pygame.draw.ellipse(c, (206, 176, 120), (3, 3, 10, 12))
        c.fill((150, 110, 70), (7, 0, 2, 4))
        c.fill((150, 110, 70), (4, 7, 8, 1))
    elif outcome == "item":
        c.fill((220, 50, 60), (2, 6, 12, 9))
        c.fill(GOLD, (7, 6, 2, 9))
        c.fill(GOLD, (2, 9, 12, 2))
        pygame.draw.polygon(c, GOLD, [(8, 6), (4, 2), (5, 6)])
        pygame.draw.polygon(c, GOLD, [(8, 6), (12, 2), (11, 6)])
    elif outcome == "egg":
        pygame.draw.ellipse(c, (244, 236, 206), (3, 1, 10, 14))
        for x, y in ((6, 5), (9, 8), (6, 11), (10, 4)):
            c.fill((120, 90, 200), (x, y, 2, 2))
    else:
        c.blit(_text("?", (255, 255, 255), True), (5, 0))
    out = c.copy()
    for y in range(16):
        for x in range(16):
            if c.get_at((x, y)).a:
                continue
            if any(0 <= x + dx < 16 and 0 <= y + dy < 16 and c.get_at((x + dx, y + dy)).a > 0
                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                out.set_at((x, y), (24, 10, 18))
    _prizes[key] = pygame.transform.scale(out, (32, 32))
    return _prizes[key]


_prizes = {}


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
        kinds = []
        for row in getattr(self.module, "event_communication_outcomes", None) or []:
            kind = row.get("outcome") if isinstance(row, dict) else None
            if kind in events.OUTCOMES and kind not in kinds:
                kinds.append(kind)
        self.kinds = kinds or list(events.OUTCOMES)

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
            twin = device_art("TWIN", 3)
            canvas.blit(twin, (stage.right - 16 - twin.get_width(), top + 2))
            label = _text("A REAL TWIN", palette["line"])
            canvas.blit(label, (stage.right - 12 - label.get_width(), top + twin.get_height() + 6))
        # between them: what the Event can give, turning (0.8 s a prize)
        slot = pygame.Rect(stage.centerx - 24, stage.y + (18 if stage.h > 120 else 8), 48, 46)
        canvas.blit(self._cache["slot"], slot)
        kind = self.kinds[(ms // 800) % len(self.kinds)]
        prize = prize_art(kind)
        canvas.blit(prize, (slot.centerx - prize.get_width() // 2, slot.centery - prize.get_height() // 2))
        for side in (-1, 1):                     # the link, each side to it
            for n in range(3):
                phase = ((ms / 1000 * 0.9) + n / 3) % 1.0
                lx = int(slot.centerx + side * (64 - 36 * phase))
                canvas.fill(GOLD if side < 0 else BLUE, (lx, slot.centery + 2, 2, 1))
        name = _text(NAMES.get(kind, kind.upper()), palette["text"])
        canvas.blit(name, (slot.centerx - name.get_width() // 2, slot.bottom + 4))
        foot = (f"{self.module_name}  Event Communication" if self.mode != events.SERIAL
                else "Through the D-Com adapter")
        text = _text(foot, palette["line"])
        canvas.blit(text, (stage.centerx - text.get_width() // 2, stage.bottom - 14))


def _star():
    """The EVENT tile's gold star (the LINK tab's)."""
    from scenes.battle_views.battle_tabs_view import BattleTabsView
    return BattleTabsView._star()
