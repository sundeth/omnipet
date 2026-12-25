"""
LOCAL (UI rework 3.0, 2026-11-17) - two of the party battle each other, one
screen in place of the old three (VersusView's pets, its confirm, the
ProtocolView grid), as the owner approved it from the mockups (L1):

    stage   the two chosen Digimon facing each other in their hexagons, VS
            between them, sparks running from each side and meeting in the
            middle (owner: a versus, they "go against" each other)
    FIGHT   the gold button with the device line inside it: left/right
            (L/R, a swipe, a tap on a device) choose whose DigiROM, A
            fights (owner: "make the device selector the fight button,
            remove 'rules', instead <module> DigiROM")
    strip   the party picking the two, numbered in the order chosen
    colours the battle's sides (owner 2026-11-18): the first chosen is
            green, on the left, the second blue, on the right, in the strip,
            the stage's hexagons and the battle (VersusBattleView draws its
            pet2 on the left: the first chosen is passed as pet2)

The battle is VersusBattleView's, as before (the line's versus protocol and
format: protocol_constants.versus_protocol).
"""
import pygame

from core import runtime_globals
from scenes.battle_views.link_common import (BLUE, FramedScreen, LinePick, PickStrip, battle_reason, idle_frame,
                                             own_line, pet_art, swords)
from ui.battle_kit import GOLD, WHITE, mix as _mix, plate_colors as _plate_colors, title as _title
from ui import pixel_art
from ui.scene_palette import scene_palette, theme_colors

#: The sides' themes, in the order chosen (the versus HP bar's: left GREEN)
SIDES = ("GREEN", "BLUE")

STAGE = (0, 0, 232, 80)
GO = (0, 84, 232, 70)


class LocalView(FramedScreen):
    TITLE = "LOCAL"
    LINE_KEY = "fight"
    #: The line chosen last (this session)
    _line = None

    def setup(self, **_ignored):
        self.strip = PickStrip(2, reason=battle_reason, on_change=self._picked,
                               note=lambda pet: f"{pet.name}: A to make it fight")
        # The line chosen last; else the first Digimon's own device
        first = own_line(self.strip.chosen[0]) if self.strip.chosen else None
        self.pick = LinePick(type(self)._line or first)
        self._colour_sides()

    def layout(self):
        return [("fight", pygame.Rect(GO))]

    def start_focus(self):
        return "fight"

    def screen_text(self):
        return "Pick two Digimon below, then FIGHT"

    def _ready(self):
        return len(self.strip.chosen) == 2

    def card(self, key, size):
        off = None if self._ready() else "Pick two Digimon below"
        return self.line_card(key, size, "FIGHT", off=off, icon=swords(),
                              description="Left/right: whose DigiROM; A: the two battle")

    def _picked(self):
        self._colour_sides()
        self.refresh("fight")

    def _colour_sides(self):
        """The chosen in their side's colour in the strip."""
        selector = self.strip.selector
        selector.clear_custom_themes()
        for theme, index in zip(SIDES, selector.selected_pets):
            selector.set_pet_custom_theme(index, theme)
        self._version += 1

    def line_changed(self):
        type(self)._line = self.pick.line

    def act(self, key):
        if key != "fight":
            return
        pets = self.strip.chosen
        if len(pets) != 2:
            runtime_globals.game_sound.play("cancel")
            self.note("Pick two Digimon below")
            return
        from battle.sim import protocol_constants
        line = self.pick.line
        type(self)._line = line
        protocol = protocol_constants.versus_protocol(line)
        runtime_globals.game_console.log(f"[LocalView] {pets[0].name} vs {pets[1].name}, {line} DigiROM")
        # The battle draws pet2 on the left (green): the first chosen
        self.change_view("versus_battle", pet1=pets[1], pet2=pets[0], protocol=protocol, battle_format=line)

    # ------------------------------------------------------------ the stage
    def moving(self, ms):
        return self._ready()

    def decor(self, canvas, x, ms):
        palette = self.palette
        stage = pygame.Rect(STAGE).move(x, 0)
        key = ("stage", stage.size)
        if key not in self._cache:
            colors = _plate_colors(palette, fill=_mix(palette["panel_shadow"], (0, 0, 0), 0.2))
            self._cache[key] = pixel_art.bevel_shape(stage.w, stage.h, colors, left="point", right="point", cut=6)
            self._cache["hex"] = pixel_art.hexagon_shape(*pixel_art.hexagon_size(26), _plate_colors(palette))
            for theme in SIDES:
                tinted = scene_palette(theme, theme_colors(theme))
                self._cache[theme] = pixel_art.hexagon_shape(*pixel_art.hexagon_size(26), (
                    tinted["highlight"], tinted["panel_light"], tinted["panel"], tinted["panel_shadow"]))
        canvas.blit(self._cache[key], stage)
        chosen = self.strip.chosen
        for side, cx in ((0, stage.x + 50), (1, stage.right - 50)):
            # A side's colour once a Digimon stands on it
            hexagon = self._cache[SIDES[side]] if side < len(chosen) else self._cache["hex"]
            canvas.blit(hexagon, (cx - hexagon.get_width() // 2, stage.centery - hexagon.get_height() // 2))
            if side < len(chosen):
                hop = -(((ms // 500) + side) % 2)
                art = pet_art(chosen[side], idle_frame(ms, side * 250), 32, flip=side == 0)
                if art is not None:
                    canvas.blit(art, (cx - art.get_width() // 2, stage.centery - 18 + hop))
            else:
                _title(canvas, str(side + 1), (cx - 4, stage.centery - 8), palette["line"])
        both = len(chosen) == 2
        _title(canvas, "VS", (stage.centerx - 10, stage.centery - 16), GOLD if both else palette["line"])
        if both:
            clash(canvas, ms, stage.x + 80, stage.right - 80, stage.centery + 10)


def clash(s, ms, left_x, right_x, y, period=1200):
    """Two sparks' trails running at each other from the two sides, meeting
    in the middle in a small burst held 0.3 s (single pixels: no flash)."""
    k = (ms % period) / period
    mid = (left_x + right_x) // 2
    travel = 0.55
    for x0, color in ((left_x, GOLD), (right_x, BLUE)):
        for n in range(3):
            age = k - n * 0.08
            if 0 <= age <= travel:
                t = age / travel
                t = 1 - (1 - t) ** 3
                s.fill(color, (int(x0 + (mid - x0) * t), y + (n - 1) * 2, 2, 1))
    if travel <= k < travel + 0.3:
        reach = 3 if k < travel + 0.15 else 2
        for dx, dy in ((0, -reach), (0, reach), (-reach, 0), (reach, 0), (-1, -1), (1, 1), (1, -1), (-1, 1)):
            s.fill(WHITE if abs(dx) + abs(dy) > 2 else GOLD, (mid + dx, y + dy, 1, 1))
