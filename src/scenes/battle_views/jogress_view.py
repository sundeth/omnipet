"""
JogressView - the jogress's logic (pairing, costs, the exchange with a real
device, the evolution), used by the Status scene's ``StatusJogress``
(scenes/scene_status.py), which shows it on the reworked Status screen.

Its own 1.0 screen (TitleScene, the pet selector, JogressDisplay, CONFIRM and
BACK) was never opened since the jogress moved to Status and was removed on
2026-11-24 (the UI audit); ``StatusJogress`` never built it.

The second slot can also be a **real device**. When one pet is chosen, that
pet can present itself to the hardware, and a DCom adapter is plugged in, the
partner is the device (``SerialPartner``) and confirming opens the exchange
instead of fusing two of our own pets. What comes out is the device's to say,
so the flow is exchange first, evolution second: the pet evolves only once the
device has answered and a route has resolved, the way the local jogress only
starts once the pair is known to be compatible. Either way the jogress plays
the evolution cutscene (utils.evolution_shows) on the way back to the game.

What the logic says goes to the slides (runtime_globals.game_message), which
StatusJogress turns into its description line; ``_set_serial_status`` is its
hook for the exchange's progress.
"""
from core import runtime_globals
from utils import evolution_shows
from utils.scene_utils import change_scene
from core import game_globals


class SerialPartner:
    """A real device standing in for the second pet.

    Duck-types the little of a pet the display reads -- a sprite and a state
    -- so the Serial slot draws through `draw_pet_sprite` exactly as a pet's
    is.
    """

    name = "Serial"
    module = None
    state = "idle"

    def __init__(self):
        self._sprite = None

    def get_sprite(self, frame=None):
        if self._sprite is None:
            from utils.pygame_utils import sprite_load_percent
            from core import constants
            try:
                self._sprite = sprite_load_percent(
                    constants.SERIAL_PATH, percent=100, keep_proportion=True,
                    base_on="height")
            except Exception as error:
                runtime_globals.game_console.log(
                    f"[JogressView] Could not load the Serial sprite: {error}")
                self._sprite = False
        return self._sprite or None


def is_serial(slot):
    """Whether a display slot is holding the device rather than a pet."""
    return isinstance(slot, SerialPartner)


class JogressView:
    """The jogress's logic (see the module doc). A subclass sets the state:
    ``selectable_pets`` and ``selected_pets`` (positions in it, at most 2),
    ``serial_available``, ``serial_partner``, ``serial_session``,
    ``dcom_controller``."""

    #: The pair's colours (GREEN on the left, BLUE on the right)
    selection_themes = ["GREEN", "BLUE"]

    def _detect_adapter(self):
        """Note whether a DCom adapter is plugged in, without opening it.

        Only a port enumeration -- opening the port resets the Arduino and
        costs the game a couple of frozen seconds, which is not something to
        spend on every visit to this screen.
        """
        try:
            from battle.dcom.dcom_controller import DComController
            self.serial_available = bool(DComController().find_dcom_devices())
        except Exception as error:
            runtime_globals.game_console.log(
                f"[JogressView] No adapter detected: {error}")
            self.serial_available = False
        if self.serial_available:
            runtime_globals.game_console.log(
                "[JogressView] Adapter present - serial jogress is available")
    
    def _serial_candidate(self):
        """The chosen pet, if it alone could jogress with a real device.

        Only ever offered for a single selection: picking a second pet is the
        player saying they want that pairing instead.
        """
        if not self.serial_available or len(self.selected_pets) != 1:
            return None
        index = self.selected_pets[0]
        if index >= len(self.selectable_pets):
            return None
        pet = self.selectable_pets[index]
        from battle.sim.jogress_session import can_jogress_over_serial
        possible, reason = can_jogress_over_serial(pet)
        if not possible:
            runtime_globals.game_console.log(
                f"[JogressView] No serial jogress for {pet.name}: {reason}")
            return None
        return pet

    def _refresh_serial_slot(self):
        """The device as the partner while the one pet chosen can jogress
        with it, else no device."""
        pet = self._serial_candidate()
        if pet is None:
            self.serial_partner = None
        elif self.serial_partner is None:
            self.serial_partner = SerialPartner()

    # Jogress cost stats: attribute name + per-pet "full" value. Both pets
    # must be at (or above — effort can exceed 16) that value to jogress;
    # the stat is zeroed on the evolved pets afterwards.
    JOGRESS_COST_STATS = {
        "DP": ("dp", lambda pet: getattr(pet, "energy", 0)),
        "Effort": ("effort", lambda pet: 16),
        "Strength": ("strength", lambda pet: JogressView._care_stat_max(pet)),
        "Hunger": ("hunger", lambda pet: JogressView._care_stat_max(pet)),
    }

    @staticmethod
    def _care_stat_max(pet):
        """Full-hearts value for hunger/strength, mirroring SceneStatus.

        Fixed-4-hearts modules: 4 (1 unit per heart). Otherwise the heart
        count comes from the stomach (stomach // 2, clamped 1-4) with 2
        units per heart. A pet with no stomach has no hearts to fill, so
        the requirement is trivially met.
        """
        from utils.module_utils import get_module
        module = get_module(getattr(pet, "module", None))
        stomach = getattr(pet, "stomach", 4)
        if stomach <= 0:
            return 0
        if getattr(module, "care_fixed_4_hearts", True):
            return 4
        return max(1, min(4, stomach // 2)) * 2

    def _get_jogress_cost(self, pet):
        """The module's jogress cost stat name ('Nothing' disables the cost)."""
        from utils.module_utils import get_module
        module = get_module(pet.module)
        return getattr(module, "jogress_cost", "DP") if module else "DP"

    def _pet_meets_jogress_cost(self, pet):
        """True when this pet has the module's cost stat at its maximum."""
        entry = self.JOGRESS_COST_STATS.get(self._get_jogress_cost(pet))
        if entry is None:  # "Nothing" (or unknown value): no requirement
            return True
        attr, max_fn = entry
        return getattr(pet, attr, 0) >= max_fn(pet)

    def _pets_meet_jogress_cost(self, pet1, pet2):
        """True when both pets have the cost stat at its maximum."""
        return all(self._pet_meets_jogress_cost(p) for p in (pet1, pet2))

    def _pet_can_jogress(self, pet):
        """Whether this pet can be picked for a jogress at all.

        Two ways a pet is simply not a candidate, and both are worth showing
        before the player selects it: it has no jogress route on its own
        evolution list, or it has not paid the module's jogress cost. Note
        this deliberately does not judge compatibility — that depends on the
        partner and is what the display reports once two are chosen.
        """
        from utils.jogress_utils import is_jogress
        if not any(is_jogress(evo) for evo in getattr(pet, "evolve", []) or []):
            return False
        return self._pet_meets_jogress_cost(pet)

    def _apply_jogress_cost(self, pets):
        """Consume the cost: zero the stat on the evolved (surviving) pets."""
        # Each pet pays its own module's cost: a PENGZ partner of a
        # Pendulum Color pet pays nothing where the Color pays DP.
        for pet in pets or []:
            entry = self.JOGRESS_COST_STATS.get(self._get_jogress_cost(pet))
            if entry is None:
                continue
            attr, _ = entry
            setattr(pet, attr, 0)
            runtime_globals.game_console.log(f"[Jogress] {pet.name}: consumed {attr}")

    def _check_pet_compatibility(self, pet1, pet2):
        """Check if two pets are compatible for Jogress."""
        if not pet1 or not pet2:
            return False

        # A device in the second slot is always "compatible": what comes out
        # is the device's to say, and we do not know it until it answers.
        if is_serial(pet1) or is_serial(pet2):
            return True

        from utils.jogress_utils import can_pair
        if not can_pair(pet1, pet2):
            return False

        # Checked in BOTH directions: a pairing declared only on the
        # partner's side is still a real pairing, and testing just the
        # first-selected pet made such a pair read as incompatible depending
        # on which one the player tapped first.
        from utils.jogress_utils import compatible
        return compatible(pet1, pet2)

    def get_jogress_evolution_info(self, pet1, pet2):
        """Get evolution info for compatible pets (the Status scene shows it)."""
        if not pet1 or not pet2:
            return None

        # Nothing is known about a serial jogress until the device answers,
        # so the result hexagon shows the single "?" it draws for an unknown
        # outcome. One "?", because only our pet evolves over the wire.
        if is_serial(pet1) or is_serial(pet2):
            return {"evolution": None, "is_dual": False}

        from utils.jogress_utils import find_route, is_dual

        evo = find_route(pet1, pet2)
        if evo is None:
            # Declared on the partner's side only - report it from there so the
            # display still shows what the pair produces.
            evo = find_route(pet2, pet1)
            if evo is None:
                return None
            pet1, pet2 = pet2, pet1

        if not is_dual(evo):
            return {"evolution": evo, "is_dual": False}
        return {
            "evolution": evo,
            "evolution2": find_route(pet2, pet1),   # partner's own route
            "is_dual": True,
        }

    def _on_confirm(self):
        """Handle confirm button."""
        if self.serial_partner is not None and len(self.selected_pets) == 1:
            self._start_serial_jogress()
            return

        if len(self.selected_pets) != 2:
            runtime_globals.game_sound.play("cancel")
            return
        
        # Check compatibility
        pet1 = self.selectable_pets[self.selected_pets[0]]
        pet2 = self.selectable_pets[self.selected_pets[1]]
        
        if not self._check_pet_compatibility(pet1, pet2):
            runtime_globals.game_console.log("[JogressView] Pets are not compatible")
            runtime_globals.game_sound.play("cancel")
            return

        # Module jogress cost: both pets must have the stat at max
        if not self._pets_meet_jogress_cost(pet1, pet2):
            cost = self._get_jogress_cost(pet1)
            runtime_globals.game_console.log(
                f"[JogressView] Jogress requires both pets at full {cost}")
            runtime_globals.game_message.add_slide(
                f"Both pets need full {cost}!", (255, 80, 80))
            runtime_globals.game_sound.play("cancel")
            return

        self._perform_jogress()

    # ------------------------------------------------------------------
    # Jogress with a real device
    # ------------------------------------------------------------------

    def _start_serial_jogress(self):
        """Open the port, send our code, and start listening for the reply."""
        pet = self._serial_candidate()
        if not pet:
            runtime_globals.game_sound.play("cancel")
            return

        # Same cost as a jogress between two of our own: this is the same
        # evolution, and only one pet is paying it.
        if not self._pet_meets_jogress_cost(pet):
            cost = self._get_jogress_cost(pet)
            runtime_globals.game_message.add_slide(
                f"{pet.name} needs full {cost}!", (255, 80, 80))
            runtime_globals.game_sound.play("cancel")
            return

        if not self._connect_adapter():
            runtime_globals.game_message.add_slide("No adapter found!", (255, 80, 80))
            runtime_globals.game_sound.play("cancel")
            return

        from battle.sim.jogress_session import SerialJogressSession
        session = SerialJogressSession(pet, self.dcom_controller)
        if not session.start():
            runtime_globals.game_message.add_slide(
                session.failure or "Could not send the code.", (255, 80, 80))
            runtime_globals.game_sound.play("cancel")
            self._release_adapter()
            return

        self.serial_session = session
        self._set_serial_status("Hold your device to the adapter and start "
                                "the jogress on it.")
        runtime_globals.game_sound.play("menu")

    def _connect_adapter(self):
        """Open the adapter's port. True once it is talking to us."""
        try:
            from battle.dcom.dcom_controller import DComController
            if self.dcom_controller and self.dcom_controller.connected:
                return True
            self.dcom_controller = DComController()
            devices = self.dcom_controller.find_dcom_devices()
            if not devices:
                self.serial_available = False
                self._refresh_serial_slot()
                return False
            port, description = devices[0]
            runtime_globals.game_console.log(
                f"[JogressView] Connecting to {description} on {port}")
            return bool(self.dcom_controller.connect(port))
        except Exception as error:
            runtime_globals.game_console.log(
                f"[JogressView] Adapter connection failed: {error}")
            return False

    def _release_adapter(self):
        """Give the port back, so the next screen can have it."""
        if self.dcom_controller:
            try:
                self.dcom_controller.disconnect()
            except Exception as error:
                runtime_globals.game_console.log(
                    f"[JogressView] Error closing the port: {error}")
        self.dcom_controller = None

    def _set_serial_status(self, text):
        """The exchange's progress, for the screen that shows the logic
        (StatusJogress keeps it for its description line)."""

    def _poll_serial(self):
        """Drain the adapter a frame at a time while the exchange is open.

        Polled rather than blocking: the player has to walk to the toy and
        press its button, and the game must not freeze for the minute that
        takes.
        """
        session = self.serial_session
        if not session or session.partner:
            return

        port = getattr(self.dcom_controller, "serial_port", None)
        try:
            while port is not None and port.in_waiting > 0:
                line = port.readline().decode("utf-8", errors="ignore").strip()
                if line and session.consume_line(line):
                    self._finish_serial_exchange()
                    return
        except Exception as error:
            runtime_globals.game_console.log(f"[JogressView] Read failed: {error}")
            self._abort_serial("Lost the adapter.")
            return

        if session.timed_out:
            self._abort_serial(session.diagnosis() or "The device did not answer.")

    def _finish_serial_exchange(self):
        """The device answered. Work out what it means, then evolve."""
        session = self.serial_session
        route = session.resolve()
        partner = session.partner_name()

        if not route:
            # The device presented something this pet has no route for. That
            # is a real answer, not a fault -- say who it was and stop.
            self._abort_serial(f"{session.pet.name} has no jogress with {partner}.")
            return

        runtime_globals.game_console.log(
            f"[JogressView] {session.pet.name} + {partner} -> {route.get('to')}")
        self._release_adapter()
        # Only now does the pet evolve: the exchange decides the outcome,
        # exactly as compatibility does for a jogress between two of our own.
        self._perform_serial_jogress()

    def _abort_serial(self, message):
        """Give up on the exchange and hand the screen back to the player."""
        runtime_globals.game_console.log(
            f"[JogressView] Serial jogress ended: {message}")
        self.serial_session = None
        self._release_adapter()
        runtime_globals.game_message.add_slide(message, (255, 80, 80))
        runtime_globals.game_sound.play("cancel")

    def _perform_serial_jogress(self):
        """Evolve our pet along the route the device's answer resolved to.

        Single and Dual are not consulted. They decide how many pets come out
        of a jogress between two of ours; over the wire the device keeps its
        own pet and evolves it itself, so ours simply takes its route.
        """
        session = self.serial_session
        self.serial_session = None
        if not session or not session.route:
            return

        pet, route = session.pet, session.route
        partner = session.partner_name()
        if not hasattr(pet, "evolution_history"):
            pet.evolution_history = []
        if partner:
            pet.evolution_history.append(partner)

        # The device's Digimon, drawn from our module when it has one.
        if not evolution_shows.evolve(pet, route["to"], pet.version, kind="jogress",
                                      partner={"name": partner, "module": pet.module}):
            # evolve_to refuses a target missing on this version rather than
            # half-evolving, so the pet is exactly as it was.
            runtime_globals.game_message.add_slide(
                "{0} is missing from this module!".format(route["to"]),
                (255, 80, 80))
            runtime_globals.game_sound.play("fail")
            change_scene("game")
            return

        self._apply_jogress_cost([pet])
        runtime_globals.game_console.log(
            f"[Jogress] {pet.name} jogressed with {partner} over serial!")
        from utils.quest_event_utils import update_evolution_quest_progress
        update_evolution_quest_progress("jogress", pet.module)
        evolution_shows.leave()

    def _perform_jogress(self):
        """Carry out the fusion the two selected pets are eligible for.

        Two outcomes, decided by the route's own type rather than by how the
        partner happened to be matched:

          Single  the partner is absorbed - it evolves too (so the form is
                  recorded in the digidex) and then leaves the party;
          Dual    both pets stay, each evolving along ITS OWN route, so a
                  cross-version pair can produce two different Digimon
                  (Tengumon + SeitenGokuumon -> Enmamon + Shakamon).
        """
        pet1 = self.selectable_pets[self.selected_pets[0]]
        pet2 = self.selectable_pets[self.selected_pets[1]]

        from utils.jogress_utils import can_pair
        if not can_pair(pet1, pet2):
            runtime_globals.game_console.log("[JogressView] Module mismatch")
            return

        from utils.jogress_utils import find_route, is_dual

        evo = find_route(pet1, pet2)
        if evo is None:
            # Only the partner declares the pairing: run it from that side so
            # the result does not depend on selection order.
            evo = find_route(pet2, pet1)
            if evo is not None:
                pet1, pet2 = pet2, pet1
        if evo is None:
            runtime_globals.game_console.log("[Jogress] Invalid combination.")
            runtime_globals.game_sound.play("fail")
            return

        if is_dual(evo):
            self._jogress_dual(pet1, pet2, evo)
        else:
            self._jogress_single(pet1, pet2, evo)

        from utils.quest_event_utils import update_evolution_quest_progress
        update_evolution_quest_progress("jogress", pet1.module)
        if is_dual(evo) and pet2.module != pet1.module:
            update_evolution_quest_progress("jogress", pet2.module)
        # Back to the game through the jogress's cutscene
        evolution_shows.leave()

    def _jogress_single(self, pet1, pet2, evo):
        """2 in, 1 out - pet2 is absorbed into pet1."""
        if not hasattr(pet1, 'evolution_history'):
            pet1.evolution_history = []
        pet1.evolution_history.append(pet2.name)
        # 2->1 fusion: only score the evolution once (pet2 is absorbed), but
        # still evolve pet2 first so the form lands in the digidex. One
        # cutscene: pet1 and pet2 become the new form.
        evolution_shows.evolve(pet1, evo["to"], pet1.version, kind="jogress",
                               partner=evolution_shows.form(pet2))
        # A partner of another module (utils.jogress_utils.can_pair) has no
        # such form to record.
        if pet2.module == pet1.module:
            pet2.evolve_to(evo["to"], pet2.version, reward=False, jingle=False)
        # Carry the partner's special traits over to the survivor.
        if pet2.traited:
            pet1.traited = True
        if pet2.shiny:
            pet1.shiny = True
        if pet2.shook:
            pet1.shook = True
        if pet2 in game_globals.pet_list:
            game_globals.pet_list.remove(pet2)
        # The absorbed partner leaves the party, so the survivors get a
        # bigger slot.
        from utils.pet_utils import refresh_pet_sizes
        refresh_pet_sizes()
        self._apply_jogress_cost([pet1])
        runtime_globals.game_console.log(
            f"[Jogress] {pet1.name} jogressed to {evo['to']}!")

    def _jogress_dual(self, pet1, pet2, evo):
        """2 in, 2 out - each pet evolves along its own route, both stay."""
        from utils.jogress_utils import find_route

        evo2 = find_route(pet2, pet1)
        # A cutscene each, with the other pet as it was before the jogress.
        first, second = evolution_shows.form(pet1), evolution_shows.form(pet2)
        evolution_shows.evolve(pet1, evo["to"], pet1.version, kind="jogress", partner=second)
        if evo2:
            evolution_shows.evolve(pet2, evo2["to"], pet2.version, kind="jogress", partner=first)
            self._apply_jogress_cost([pet1, pet2])
            runtime_globals.game_console.log(
                f"[Jogress] dual: {evo['to']} + {evo2['to']}")
        else:
            # The partner declares no route back, so only pet1 evolves - but
            # it is NOT absorbed either, this is still a dual jogress.
            self._apply_jogress_cost([pet1])
            runtime_globals.game_console.log(
                f"[Jogress] dual: {evo['to']} (partner had no route back)")
