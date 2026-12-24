"""
Scene Healing (UI rework 3.0) - choose which ailment to treat. TEAL theme.

The owner's pick of 2026-11-20, the CLINIC mockup
(utilities/claude/ui_rework/healing_mockups.py): the frame (HEALING, EXIT,
the description bar), SICK and INJURED as two plates
(ui.components.healing_plates.HealingPlates: the icon, the Digimon a dose
reaches with a pip a dose still needed, a syringe with that medicine), and
the party along the bottom in the strip's hexagons, lighting the Digimon the
chosen plate treats, an icon and a pip a dose under each ailing one, each
ailing one in its SICK frame.

Opened from the main screen's heal icon whenever a Digimon is sick (Dots) or
injured (Skull) (owner, 2026-11-20: always, the icon no longer heals by
itself; a kind nobody has is a dim plate). As before, a dose reaches every
Digimon of that kind: the strip shows the whole party and takes no
selection. A dose plays "fail", the plunger pushes
one mark, drops fall from the needle into the lit Digimon, which take the
dose (``ailments.heal_dose``), shake their heads with the Mad mark and turn
ANGRY; a Digimon made well hops. Then, as the old scene did, the main screen.
"""
import pygame

from scenes.base_scene import BaseScene
from scenes.party_strip import RECT as STRIP_RECT
from ui import pixel_art
from ui.components.healing_plates import HealingPlates, KINDS, ICONS, LIQUID, PUSH, pips
from ui.components.pet_selector import PetSelector
from core import runtime_globals, game_globals, constants
from models.animation import PetFrame
from utils import ailments, care_rules
from utils.pet_utils import distribute_pets_evenly


def give_dose(kind):
    """One dose of *kind*'s medicine to every Digimon that needs it: each
    takes it (ailments.heal_dose) and turns ANGRY. [(pet, doses left)]."""
    distribute_pets_evenly()
    given = []
    for pet in [p for p in game_globals.pet_list if ailments.doses(p, kind) > 0]:
        left = ailments.heal_dose(pet, kind)
        if left == 0:
            # Cured: a module whose medicine empties the needs (the DinoKun)
            care_rules.medicine_empties(pet, (runtime_globals.game_modules or {}).get(getattr(pet, "module", None)))
        pet.set_state("angry")
        runtime_globals.game_console.log(f"[SceneHealing] {pet.name} healed. Doses left: {left}")
        given.append((pet, left))
    return given


class SceneHealing(BaseScene):
    THEME = "TEAL"
    TITLE = "HEALING"
    #: Where the plates stand (1x): above the strip
    PLATES_RECT = (4, 26, 232, 152)
    #: Seconds after a dose before the main screen: the Digimon's reaction
    LEAVE_AFTER = 1.0
    #: The Mad mark over a treated Digimon (seconds)
    MAD = 0.9

    def __init__(self) -> None:
        self.plates = None
        self.pet_selector = None
        self._tick = 0
        self._dose = None               # (kind, [strip indices], tick): the drops falling
        self._treated = {}              # strip index -> tick it took the dose
        self._hops = {}                 # strip index -> tick it hops, made well
        self._leave_at = None
        self._shown_kind = None
        self._art = {}
        super().__init__()
        runtime_globals.game_console.log("[SceneHealing] Healing (UI rework) initialized.")

    # ------------------------------------------------------------ building
    def setup_content(self):
        self.plates = HealingPlates(*self.PLATES_RECT, needs=self._needs, full=self._full())
        self.plates.on_dose = self._on_dose
        self.plates.on_land = self._on_land
        self.ui_manager.add_component(self.plates)

        # The party, shown only: a dose reaches every Digimon of its kind
        selector = PetSelector(*STRIP_RECT)
        selector.pet_scale = 2
        selector.show_hearts_row = True
        selector.animate = True
        selector.is_dynamic = True
        selector.focusable = False
        selector.set_interactive(False)
        selector.set_pets(self._party())
        self.pet_selector = selector
        self.ui_manager.add_component(selector)
        self._refresh_strip()
        selector.settle()
        self.set_description(self.plates.description)

    @staticmethod
    def _party():
        """The Digimon a dose can reach: the party (eggs left out)."""
        return [pet for pet in game_globals.pet_list if getattr(pet, "stage", 0) > 0]

    @staticmethod
    def _needs(kind):
        """The Digimon that still need *kind*'s medicine."""
        return [pet for pet in game_globals.pet_list if ailments.doses(pet, kind) > 0]

    def _full(self):
        """Doses each kind's syringe holds: the most any of its Digimon needs
        in its form (heal_doses), at least what one still needs."""
        full = {}
        for kind in KINDS:
            counts = [max(int(getattr(p, "heal_doses", 1) or 1), ailments.doses(p, kind)) for p in self._needs(kind)]
            full[kind] = max(counts or [1])
        return full

    # ------------------------------------------------------------ the strip
    def _badge(self, pet):
        """Under an ailing Digimon: its ailment's icon and a pip a dose."""
        kind = ailments.kind_of(pet)
        key = ("badge", kind, ailments.doses(pet, kind))
        if key not in self._art:
            art = pixel_art.base_sprite(ICONS[kind])
            icon = pixel_art.native_pixels(art) if art is not None else pygame.Surface((8, 8), pygame.SRCALPHA)
            row = pips(ailments.doses(pet, kind), LIQUID[kind])
            badge = pygame.Surface((icon.get_width() + 2 + row.get_width(), icon.get_height()), pygame.SRCALPHA)
            badge.blit(icon, (0, 0))
            badge.blit(row, (icon.get_width() + 2, (icon.get_height() - row.get_height()) // 2))
            self._art[key] = badge
        return self._art[key]

    def _refresh_strip(self, stagger=0):
        """Light the Digimon the chosen plate treats; badges and SICK poses
        on the ailing."""
        selector = self.pet_selector
        kind = self.plates.kind()
        self._shown_kind = kind
        party = selector.pets
        selector.set_enabled_pets([i for i, p in enumerate(party) if ailments.doses(p, kind) > 0], stagger=stagger)
        ailing = {i: p for i, p in enumerate(party) if ailments.ailing(p)}
        selector.set_badges({i: self._badge(p) for i, p in ailing.items()})
        selector.set_poses({i: [PetFrame.SICK] for i in ailing})

    # ------------------------------------------------------------ the dose
    def _on_dose(self, kind):
        if self._leave_at is not None:
            return False
        runtime_globals.game_sound.play("fail")
        targets = [i for i, p in enumerate(self.pet_selector.pets) if ailments.doses(p, kind) > 0]
        self._dose = (kind, targets, self._tick)
        return True

    def _on_land(self, kind):
        """The plunger has pushed the dose: every Digimon of *kind* takes it."""
        party = self.pet_selector.pets
        given = give_dose(kind)
        treated = [pet for pet, _left in given]
        for pet, left in given:
            if pet in party:
                i = party.index(pet)
                self._treated[i] = self._tick
                self.pet_selector.react(i, "nope")
                if left <= 0:
                    self._hops[i] = self._tick + self._frames(0.6)
        self._dose = None
        self._refresh_strip()
        self.plates.refresh()
        self.plates.description = self._after_line(treated, kind)
        self.set_description(self.plates.description)
        self._leave_at = self._tick + self._frames(self.LEAVE_AFTER)

    @staticmethod
    def _after_line(treated, kind):
        """The bar after a dose: who is well again, or who needs more."""
        def names(pets):
            n = [p.name for p in pets]
            return n[0] if len(n) == 1 else ", ".join(n[:-1]) + " and " + n[-1]
        cured = [p for p in treated if ailments.doses(p, kind) <= 0]
        left = [p for p in treated if ailments.doses(p, kind) > 0]
        if cured:
            return f"{names(cured)} {'is' if len(cured) == 1 else 'are'} well again"
        if not left:
            return ""
        more = max(ailments.doses(p, kind) for p in left)
        return f"{names(left)} need{'s' if len(left) == 1 else ''} {more} more dose{'s' if more > 1 else ''}"

    def _frames(self, seconds):
        return max(1, int(constants.FRAME_RATE * seconds))

    def _seconds(self, since):
        return (self._tick - since) / max(1, constants.FRAME_RATE)

    # ------------------------------------------------------------ loop
    def update(self):
        self._tick += 1
        super().update()
        if self.plates.kind() != self._shown_kind and self._dose is None:
            self._refresh_strip(stagger=2)
            self.set_description(self.plates.description)
        for i, tick in list(self._hops.items()):
            if self._tick >= tick:
                del self._hops[i]
                self.pet_selector.react(i, "happy")
        if self._leave_at is not None and self._tick >= self._leave_at:
            self._leave_at = None
            self.leave("game")

    def draw(self, surface: pygame.Surface):
        super().draw(surface)
        self._draw_drops(surface)
        self._draw_marks(surface)

    def _to_screen(self, x, y):
        m = self.ui_manager
        return int(m.ui_offset_x + x * m.ui_scale), int(m.ui_offset_y + y * m.ui_scale)

    def _cell(self, index):
        """A strip cell's centre (1x, scene coordinates), or None off screen."""
        selector = self.pet_selector
        if not 0 <= index < len(selector.cell_positions) or selector.cell_positions[index] is None:
            return None
        cx, cy = selector.cell_positions[index]
        base = selector.base_rect or selector.rect
        return base.x + cx, base.y + cy

    def _blit_1x(self, surface, picture, x, y):
        scale = self.ui_manager.ui_scale
        if scale != 1:
            picture = pixel_art.upscale(picture, scale)
        surface.blit(picture, self._to_screen(x, y))

    def _drop_art(self, kind):
        key = ("drop", kind)
        if key not in self._art:
            drop = pygame.Surface((2, 3), pygame.SRCALPHA)
            drop.fill(LIQUID[kind])
            drop.set_at((0, 0), tuple(min(255, c + (255 - c) // 2) for c in LIQUID[kind]))
            self._art[key] = drop
        return self._art[key]

    def _draw_drops(self, surface):
        """Drops from the needle into each lit Digimon while the dose is pushed."""
        if self._dose is None:
            return
        kind, targets, start = self._dose
        p = self._seconds(start) / PUSH
        if not 0 <= p < 1:
            return
        sx, sy = self.plates.tip(kind)
        for n, i in enumerate(targets):
            cell = self._cell(i)
            if cell is None:
                continue
            tx, ty = cell[0] - 1, cell[1] - 7
            q = max(0.0, min(1.0, p * 1.15 - n * 0.08))
            q = q * q * (3 - 2 * q)
            x = sx + (tx - sx) * q
            y = sy + (ty - sy) * q - 10 * (4 * q * (1 - q))
            self._blit_1x(surface, self._drop_art(kind), int(x), int(y))

    def _mad(self, phase, pet=None):
        """The Mad mark, frame *phase*: *pet*'s module's (utils.art_overrides),
        at one pixel a dot."""
        from utils import art_overrides
        art = (art_overrides.pet_frame("mad", pet, phase) if pet is not None
               else (art_overrides.load_frames(art_overrides.set_for("mad"), 2) + [None, None])[phase])
        key = ("mad", id(art))
        if key not in self._art:
            self._art[key] = pixel_art.native_pixels(art) if art is not None else None
        return self._art[key]

    def _draw_marks(self, surface):
        """The Mad mark over each Digimon that just took a dose (the game's
        ANGRY overlay)."""
        for i, tick in list(self._treated.items()):
            seconds = self._seconds(tick)
            if seconds >= self.MAD:
                del self._treated[i]
                continue
            cell = self._cell(i)
            pets = getattr(self.pet_selector, "pets", None) or []
            pet = pets[i] if isinstance(i, int) and 0 <= i < len(pets) else None
            mark = self._mad(int(seconds / 0.25) % 2, pet)
            if cell is None or mark is None:
                continue
            base = self.pet_selector.base_rect or self.pet_selector.rect
            self._blit_1x(surface, mark, cell[0] + 6, base.y - 2)

    def handle_event(self, event) -> bool:
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        if self._leave_at is not None:
            return True                 # the dose is given: the scene is leaving
        return super().handle_event(event)
