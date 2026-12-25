"""
The Library's two windows in its own look (UI rework 3.0, 2026-11-24: the
audit found the old RewardPopupUI and StatsPanel still drawn over the
reworked Library). Both are drawn at 1x with the Library's kit
(ui.library_kit) and scaled whole; the information is the old windows'.

    RewardBanner   what a quest or a card gave: REWARD! and each reward in
                   turn (+n Trophies, +n Vital Values, +n EXP, +n x an item),
                   sliding in from the top, held 4 s, sliding out. A, B or a
                   tap on it shows the next one sooner. The old popup's
                   interface: add_rewards, is_active, handle_event.
    PetStats       the freezer's SELECT: a Digimon's name, Evolution Stage,
                   Age, Weight, Level, Trophies, Vital Values, its hearts
                   (Hunger, Strength, Effort as Status draws them), G-Cells,
                   Power, Battles, Win Rate and DP, as far as its module shows
                   them. Shown with UIManager.set_active_stats_panel, which
                   closes it on the next press or tap.
"""
import pygame

from core import constants, pet_stats, runtime_globals
from ui import library_kit as kit
from ui import pixel_art
from ui.components.component import UIComponent
from utils import art_overrides
from utils.asset_utils import image_load

ICON_FOLDER = "assets/ui/status_icons"


def _icon(name):
    """A status icon (8x8) at 2x, or None."""
    key = ("lib_icon", name)
    if key not in _icons:
        try:
            art = image_load(f"{ICON_FOLDER}/{name}.png").convert_alpha()
            _icons[key] = pygame.transform.scale(art, (art.get_width() * 2, art.get_height() * 2))
        except (pygame.error, FileNotFoundError):
            _icons[key] = None
    return _icons[key]


_icons = {}


class RewardBanner(UIComponent):
    """REWARD! and what was got, one at a time (see the module's note)."""
    RECT = (20, 60, 200, 64)
    #: Seconds: sliding in, held, sliding out
    IN, HOLD, OUT = 0.25, 4.0, 0.25
    #: What a reward reads as and its icon
    KINDS = {"TROPHY": ("Trophies", "trophies"), "VITAL_VALUES": ("Vital Values", "vital_values"),
             "EXPERIENCE": ("EXP", None)}

    def __init__(self, x=None, y=None, width=None, height=None):
        rect = self.RECT if x is None else (x, y, width, height)
        super().__init__(*rect)
        self.reward_queue = []
        self.current_reward = None
        self.state = "hidden"           # hidden, in, showing, out
        self.t = 0.0
        self.visible = True
        self.focusable = False
        self.is_dynamic = True

    # ------------------------------------------------------------ the queue
    def add_rewards(self, rewards):
        self.reward_queue.extend(rewards or [])
        if self.state == "hidden" and self.reward_queue:
            self._next()

    def _next(self):
        if not self.reward_queue:
            self.state, self.current_reward = "hidden", None
            self.needs_redraw = True
            return
        self.current_reward = self.reward_queue.pop(0)
        self.state, self.t = "in", 0.0
        self.needs_redraw = True
        runtime_globals.game_sound.play("happy")

    def is_active(self):
        return self.state != "hidden" or bool(self.reward_queue)

    def skip(self):
        if self.state in ("in", "showing"):
            self.state, self.t = "out", 0.0
            self.needs_redraw = True

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        """A or B (or a tap on it) moves on; the other presses are kept from
        the Library while it shows."""
        if not self.is_active() or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type in ("A", "B"):
            self.skip()
            return True
        if event_type == "LCLICK":
            pos = (data or {}).get("pos")
            if pos and self.rect.collidepoint(pos):
                self.skip()
                return True
        return False

    # ------------------------------------------------------------ each frame
    def update(self):
        if self.state == "hidden":
            return
        self.t += 1.0 / max(1, constants.FRAME_RATE)
        if self.state == "in":
            self.needs_redraw = True
            if self.t >= self.IN:
                self.state, self.t = "showing", 0.0
        elif self.state == "showing":
            if self.t >= self.HOLD:
                self.state, self.t = "out", 0.0
        elif self.state == "out":
            self.needs_redraw = True
            if self.t >= self.OUT:
                self._next()

    def _drop(self):
        """How far the banner is lowered into place, 0..1."""
        if self.state == "in":
            return kit.ease(self.t / self.IN)
        if self.state == "out":
            return 1 - kit.ease(self.t / self.OUT)
        return 1.0 if self.state == "showing" else 0.0

    def _line(self, reward):
        kind = reward.get("reward_type")
        amount = reward.get("reward_quantity", 1)
        if kind == "ITEM":
            return f"+{amount}x {reward.get('reward_value', '')}", None
        word, icon = self.KINDS.get(kind, (str(reward.get("reward_value", "")), None))
        return f"+{amount} {word}", icon

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager or self.state == "hidden" or not self.current_reward:
            return pixel_art.upscale(canvas, scale)
        P = kit.palette(self.manager)
        h = base.height
        y = int(-(h + 2) * (1 - self._drop()))
        box = pygame.Rect(2, y + 2, base.width - 4, h - 4)
        canvas.fill(P["background"], box.inflate(4, 4))
        kit.plate(canvas, box, P, focused=True)
        kit.T(canvas, "REWARD!", box.centerx, box.y + 8, P["title"], "c")
        text, icon_name = self._line(self.current_reward)
        icon = _icon(icon_name) if icon_name else None
        lead = icon.get_width() + 5 if icon is not None else 0
        width = lead + kit.twidth(text)
        x = box.centerx - min(width, box.w - 12) // 2
        ty = box.y + 26
        if icon is not None:
            canvas.blit(icon, (x, ty + 4 - icon.get_height() // 2 + 1))
        else:
            kit.put_icon(canvas, "plus", x - 6, ty + 4, P["title"])
        kit.T(canvas, text, x + lead, ty, P["text"], maxw=box.w - 12 - lead)
        return pixel_art.upscale(canvas, scale)


class PetStats(UIComponent):
    """A Digimon's numbers over the freezer (see the module's note)."""
    RECT = (20, 28, 200, 172)
    PAIR_H = 13
    HEART_H = 18

    def __init__(self, pet):
        super().__init__(*self.RECT)
        self.pet = pet
        self.visible = True
        self.focusable = False
        self.is_dynamic = True          # drawn over the Library's own layer
        self.needs_redraw = True
        from utils.module_utils import get_module
        self.module = get_module(pet.module)
        self.stats = pet_stats.parse_visible_stats(getattr(self.module, "visible_stats", []) if self.module else [])
        self.star = 0
        self.pairs, self.meters = self._read()

    def _shows(self, name):
        return pet_stats.shows_stat(self.stats, name)

    def _read(self):
        """[(label, value, colour or None)] and [(icon, (value, hearts, factor), layered,
        the meter's own pictures or None)]."""
        pet, module = self.pet, self.module
        pairs = []
        if self._shows("Age"):
            pairs.append(("AGE", f"{pet.age}d", None))
        if self._shows("Weight"):
            pairs.append(("WEIGHT", pet_stats.weight_text(pet.weight, module), None))
        if self._shows("Education") and module is not None:
            from utils import education
            pairs.append(("EDUCATION", education.label(pet, module), None))
        if self._shows("Discipline") and module is not None:
            from utils import discipline
            pairs.append(("DISCIPLINE", discipline.label(pet), None))
        if self._shows("Level"):
            pairs.append(("LEVEL", str(pet.level), None))
        if self._shows("Trophies"):
            pairs.append(("TROPHIES", str(getattr(pet, "trophies", 0)), None))
        if self._shows("Vital Values"):
            pairs.append(("VITAL", str(getattr(pet, "vital_values", 0)), None))
        if hasattr(pet, "gcells"):
            pairs.append(("G-CELLS", str(pet.gcells), None))
        if self._shows("Power"):
            from utils.power_display import power_display
            power, color = power_display(pet, items=False)
            star = int(getattr(pet, "star", 0) or 0)
            pairs.append(("POWER", str(power), tuple(color[:3])))
            self.star = star
        if self._shows("Battles"):
            pairs.append(("BATTLES", str(pet.battles), None))
        if self._shows("Win Rate") and pet.battles > 0:
            pairs.append(("WIN RATE", f"{(pet.win * 100) // pet.battles}%", None))
        if self._shows("DP"):
            pairs.append(("DP", str(pet.dp), None))
        meters = []
        stomach = getattr(pet, "stomach", 4)
        fixed = getattr(module, "care_fixed_4_hearts", True) if module else True
        for stat, icon, value in (("hunger", "hunger", pet.hunger), ("strength", "vitamin", pet.strength),
                                  ("thirst", "thirst", getattr(pet, "thirst", 0)),
                                  ("happiness", "happiness", getattr(pet, "happiness", 0)),
                                  ("effort", "effort", pet.effort)):
            meter = pet_stats.heart_meter(stat, value, stomach, self.stats, fixed_four=fixed,
                                          strength_max=getattr(module, "strength_max", 0) if module else 0,
                                          meter_max=getattr(module, f"care_{stat}_max", 0) if module else 0)
            if meter and meter[1]:
                meters.append((icon, meter, stat == "hunger" and pet_stats.shows_stomach(self.stats),
                               art_overrides.meter_art(stat, pet)))
        return pairs, meters

    def handle_event(self, event):
        """Any press or tap closes it (UIManager does, for its stats panel)."""
        if self.visible and isinstance(event, tuple) and len(event) == 2:
            self.visible = False
        return True

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager or not self.visible:
            return pixel_art.upscale(canvas, scale)
        from ui.components.status_board import STAR, draw_hearts, star_icon
        from ui.status_fields import stage_word
        P = kit.palette(self.manager)
        h = 32 + ((len(self.pairs) + 1) // 2) * self.PAIR_H + len(self.meters) * self.HEART_H + 8
        box = pygame.Rect(2, 2, base.width - 4, min(base.height - 4, h))
        canvas.fill(P["background"], box.inflate(4, 4))
        kit.plate(canvas, box, P, focused=True)
        kit.T(canvas, self.pet.name.upper(), box.x + 8, box.y + 7, P["title"], maxw=box.w - 16)
        kit.T(canvas, stage_word(self.pet.stage), box.x + 8, box.y + 19, P["text"], maxw=box.w - 16)
        y = box.y + 33
        col = (box.w - 16) // 2
        for n, (label, value, color) in enumerate(self.pairs):
            x = box.x + 8 + (n % 2) * (col + 4)
            yy = y + (n // 2) * self.PAIR_H
            vw = kit.twidth(value)
            kit.T(canvas, label, x, yy, P["dim"], maxw=col - vw - 6)
            kit.T(canvas, value, x + col - 4, yy, color or P["title"], "r")
            if label == "POWER" and self.star:
                star_icon(canvas, x + col - 4 - vw - 7, yy + 1, STAR)    # its star, as on Status
        y += ((len(self.pairs) + 1) // 2) * self.PAIR_H + 2
        for icon_name, meter, layered, art in self.meters:
            icon = _icon(icon_name)
            if icon is not None:
                canvas.blit(icon, (box.x + 8, y))
            draw_hearts(canvas, box.x + 30, y, meter, 16, layered, art)
            y += self.HEART_H
        return pixel_art.upscale(canvas, scale)
