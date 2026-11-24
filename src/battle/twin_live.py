"""
A Digimon Twin battle fought a turn at a time (2026-11-24): the battle
screen's turn source.

Every other line settles a battle in one exchange and the screen replays
it. The Twin swaps a header, then one packet a side a turn, and each turn is
charged first on both devices (battle.sim.twin_wire). So the screen cannot
know turn *n* before it is played: ``TwinLiveBattle`` holds the log as it
grows, and the screen (``BattleEncounter.turn_source``) waits on it, plays
the Command charge before each turn and hands the shot over
(``set_shot``); the link (a transport) sends it and brings the turn back.

    transport   ``TwinDComTransport``   a DCom adapter (battle.dcom.twin_battle)
                ``TwinWiFiComTransport`` WiFi-Com's ROMs, a round each
                                        (wificom.twin_toy)

A Versus between two Omnipet pets needs no transport: ``versus_result``
plays it whole (one random shot a turn for both, the owner's rule) and the
screen replays it as any versus battle.

The log is a ``BattleResult`` the screen already reads. In a DCom or
WiFi-Com battle the device is ``device1`` and we are ``device2``, as every
DCom exchange is laid out (BattleEncounterDCom.adopt_battle_result); each
turn holds both shots, the one that hit carrying ``hit`` and its damage.
"""
import time

from battle.sim import twin_wire
from battle.sim.models import AttackLog, BattleResult, DigimonStatus, TurnLog

#: A turn not back this long after our shot went out ends the battle: the
#: Twin was taken away, or the link is gone (ours; real turns came 8-14 s
#: apart, the charge included).
TURN_TIMEOUT = 60.0


def shot_value(shot):
    """A shot (0-3) as the attack ladder numbers it (1-4), which is also its
    damage: TWIN.HIT_DAMAGE and TWIN.ATTACK_ANIMATION "ladder"."""
    return max(0, min(3, int(shot))) + 1


def turn_log(turn, our_name, their_name, us="device2"):
    """A ``twin_wire.Turn`` (our side's) as the screen's ``TurnLog``."""
    them = "device1" if us == "device2" else "device2"
    ours = AttackLog(turn.number, us, 0, 0, turn.hit == "them", shot_value(turn.our_shot), False,
                     hp_damage=twin_wire.SHOT_DAMAGE[turn.our_shot])
    theirs = AttackLog(turn.number, them, 0, 0, turn.hit == "us", shot_value(turn.their_shot), False,
                       hp_damage=twin_wire.SHOT_DAMAGE[turn.their_shot])
    our_status = [DigimonStatus(our_name, turn.our_hp, turn.our_hp > 0)]
    their_status = [DigimonStatus(their_name, turn.their_hp, turn.their_hp > 0)]
    if us == "device2":
        return TurnLog(turn.number, their_status, our_status, [theirs, ours])
    return TurnLog(turn.number, our_status, their_status, [ours, theirs])


def empty_result(our_name, their_name, us="device2"):
    """A log with no turns yet, both sides on full HP."""
    ours = [DigimonStatus(our_name, twin_wire.HP, True)]
    theirs = [DigimonStatus(their_name, twin_wire.HP, True)]
    device1, device2 = (theirs, ours) if us == "device2" else (ours, theirs)
    return BattleResult("draw", device1, device2, [], [], [])


class TwinLiveBattle:
    """The battle as it is fought: the screen's turn source."""

    def __init__(self, side, our_name="", their_name="", transport=None, us="device2",
                 clock=None, turn_timeout=TURN_TIMEOUT):
        self.side = side
        self.transport = transport
        self.us = us
        self.clock = clock or (lambda: time.monotonic())
        self.turn_timeout = turn_timeout
        self.our_name, self.their_name = our_name, their_name
        self.result = empty_result(our_name, their_name, us)
        #: The next turn waits for our charge.
        self.wants_shot = True
        self._shot_at = None
        #: Why the battle ended without a winner (the link went quiet).
        self.failed = None

    # -- what the screen reads
    @property
    def battle_log(self):
        return self.result.battle_log

    def has_turn(self, number):
        return len(self.result.battle_log) >= int(number)

    @property
    def finished(self):
        return self.side.finished or self.failed is not None

    @property
    def winner(self):
        """"us", "them", or None while it runs (or when it failed)."""
        return self.side.winner

    # -- what the screen does
    def set_shot(self, shot):
        """This turn's charge is over: *shot* (0-3) goes out."""
        if self.finished or not self.wants_shot:
            return
        self.wants_shot = False
        self._shot_at = self.clock()
        if self.transport is not None:
            self.transport.send_shot(shot)

    def update(self):
        """Take whatever turns the link brought back. Returns the turns added.
        The transport is closed once the battle is over (``add``, ``fail``)."""
        if self.transport is None or self.failed is not None:
            return []
        added = []
        try:
            turns = self.transport.poll()
        except Exception as exc:  # pylint: disable=broad-except
            self.fail("the link failed: %s" % exc)
            return []
        for turn in turns:
            # Settled by the link already (its side took it), the last one too.
            if turn is not None:
                self.add(turn)
                added.append(turn)
        if (not added and not self.wants_shot and self._shot_at is not None
                and self.clock() - self._shot_at > self.turn_timeout):
            self.fail("no turn came back in %d seconds" % self.turn_timeout)
        return added

    def add(self, turn):
        """One settled ``twin_wire.Turn``."""
        self.result.battle_log.append(turn_log(turn, self.our_name, self.their_name, self.us))
        ours = DigimonStatus(self.our_name, turn.our_hp, turn.our_hp > 0)
        theirs = DigimonStatus(self.their_name, turn.their_hp, turn.their_hp > 0)
        if self.us == "device2":
            self.result.device1_final, self.result.device2_final = [theirs], [ours]
        else:
            self.result.device1_final, self.result.device2_final = [ours], [theirs]
        if self.side.finished:
            them = "device1" if self.us == "device2" else "device2"
            self.result.winner = self.us if self.side.winner == "us" else them
            self.wants_shot = False
            self.close()
        else:
            # The turn in, the next one is charged: our charge may still be
            # running when the Twin's packet came (we answered a Single).
            self.wants_shot = True
            self._shot_at = None

    def fail(self, why):
        self.failed = why
        self.wants_shot = False
        self.close()

    def close(self):
        transport, self.transport = self.transport, None
        if transport is not None:
            try:
                transport.close()
            except Exception:  # pylint: disable=broad-except
                pass


class TwinDComTransport:
    """A Twin battle over a DCom adapter: the link's turn ROMs out, the
    adapter's lines in (battle.dcom.twin_battle.TwinBattleLink)."""

    def __init__(self, controller, link, clock=None, log=None):
        self.controller = controller
        self.link = link
        self.clock = clock or (lambda: time.monotonic())
        self.log = log

    def _say(self, text):
        if self.log:
            self.log(text)

    def send(self):
        command = self.link.cable_command()
        self._say("[TwinLive] TX: %s" % command)
        self.controller._send_raw(command + "\r")

    def send_shot(self, shot):
        self.link.set_shot(shot)
        self.send()

    def lines(self):
        port = getattr(self.controller, "serial_port", None)
        while port is not None and port.in_waiting > 0:
            line = port.readline().decode("utf-8", errors="ignore").strip()
            if line:
                yield line

    def poll(self):
        turns = []
        for line in self.lines():
            self._say("[TwinLive] RX: %s" % line)
            read = self.link.take(line, now=self.clock())
            if isinstance(read, twin_wire.Turn):
                turns.append(read)
                if not self.link.finished:
                    # Ready for the next turn with no presses (a Single)
                    # until its charge re-arms it.
                    self.send()
        return turns

    def close(self):
        try:
            self.controller.disconnect()
        except Exception:  # pylint: disable=broad-except
            pass


class TwinWiFiComTransport:
    """A Twin battle over WiFi-Com: each round's ROM from the app is held
    until our charge is over, then answered by the toy (wificom.twin_toy)
    and the result published."""

    def __init__(self, service, toy, log=None):
        self.service = service
        self.toy = toy
        self.log = log
        self.held = None
        self.shot = None

    def send_shot(self, shot):
        self.shot = shot
        self.toy.set_shot(shot)

    def poll(self):
        rom = self.service.take_incoming()
        if rom is not None:
            self.held = rom
        if self.held is None or self.shot is None:
            return []
        rom, self.held = self.held, None
        played = self.toy.play(rom)
        self.service.publish(played.result)
        if self.log:
            self.log("[TwinLive] WiFi-Com %s -> %s%s" % (
                rom, played.result, " (refused: %s)" % played.refused if played.refused else ""))
        if played.turn is None:
            return []
        self.shot = None
        return [played.turn]

    def close(self):
        try:
            self.service.stop(wait=False)
        except Exception:  # pylint: disable=broad-except
            pass


def side_for(pet, opens=False, rng=None, claims_l=None):
    """Our ``TwinSide`` for *pet*: its species number, its battle power and
    attribute, and the device it claims (an L pet claims L)."""
    if claims_l is None:
        claims_l = int(getattr(pet, "device_version", 2) or 2) == 1
    return twin_wire.TwinSide(twin_wire.species_number(getattr(pet, "name", "")), claims_l,
                              twin_wire.battle_power(pet), getattr(pet, "attribute", "") or "",
                              opens=opens, rng=rng)


def versus_result(pet1, pet2, rng=None):
    """A local Versus, whole (``twin_wire.versus``: *pet1* opens; one random
    shot a turn, the same for both). device1 is *pet1*, device2 *pet2*."""
    first, second = side_for(pet1), side_for(pet2)
    turns = twin_wire.versus(first, second, rng=rng)
    name1, name2 = getattr(pet1, "name", ""), getattr(pet2, "name", "")
    result = empty_result(name1, name2, us="device1")
    for turn in turns:
        result.battle_log.append(turn_log(turn, name1, name2, us="device1"))
    result.device1_final = [DigimonStatus(name1, first.our_hp, first.our_hp > 0)]
    result.device2_final = [DigimonStatus(name2, first.their_hp, first.their_hp > 0)]
    result.winner = "device1" if first.winner == "us" else "device2"
    return result


def _twin_monster(name):
    """The TWIN module's record for *name* (its shots and stage), or None."""
    try:
        from core import runtime_globals
        module = runtime_globals.game_modules.get("TWIN")
        for monster in (module.get_all_monsters() if module is not None else []):
            if monster.get("name") == name:
                return monster
    except Exception:  # pylint: disable=broad-except
        pass
    return None


def build_payload(my_pet, live, opponent_name=None, enemy_first=True):
    """Hand a live Twin battle to the battle scene (``pvp_battle_data``,
    the keys ``pvp_payload.build`` fills for a finished exchange), with
    *live* as ``twin_live``: the scene attaches it as the turn source."""
    from core import runtime_globals
    from utils import ailments

    theirs = live.side.theirs or {}
    name = theirs.get("name") or "Twin"
    monster = _twin_monster(name) or {}
    my_pet_data = {
        "name": getattr(my_pet, "name", "Pet"), "stage": getattr(my_pet, "stage", 1),
        "level": getattr(my_pet, "level", 1), "hp": twin_wire.HP, "power": live.side.power,
        "attribute": getattr(my_pet, "attribute", ""), "atk_main": getattr(my_pet, "atk_main", None),
        "atk_alt": getattr(my_pet, "atk_alt", None), "module": getattr(my_pet, "module", "base"),
        "sick": ailments.ailing(my_pet), "traited": getattr(my_pet, "traited", False),
        "shook": getattr(my_pet, "shook", False), "mini_game": 0,
    }
    opponent_pet_data = {
        "name": name, "stage": monster.get("stage", 3), "level": 1, "hp": twin_wire.HP,
        "power": theirs.get("power", 0), "attribute": theirs.get("attribute", ""),
        "atk_main": monster.get("atk_main", 1), "atk_alt": monster.get("atk_alt", 0),
        "atk_alt_2": 0, "module": "TWIN", "attack_sprite_module": "TWIN",
        "sick": False, "traited": False, "shook": False, "mini_game": 0,
    }
    runtime_globals.pvp_battle_data = {
        "simulation_data": {"battle_log": {}, "team1": [my_pet_data], "team2": [opponent_pet_data],
                            "module": getattr(my_pet, "module", "base"), "victory_status": "Defeat"},
        "original_battle_log": live.result,
        "twin_live": live,
        "is_host": True,
        "my_pets": [my_pet],
        "my_team_data": [my_pet_data],
        "enemy_team_data": [opponent_pet_data],
        "module": getattr(my_pet, "module", "base"),
        "my_player_name": "YOU",
        "enemy_player_name": opponent_name or "TWIN",
        "is_online_mode": False,
        "is_dcom_mode": True,
        "is_oem_mode": getattr(my_pet, "module", None) == "TWIN",
        "battle_format": "TWIN",
        "opponent_device_version": 1 if theirs.get("device_l") else 2,
        "enemy_first": enemy_first,
    }
    return runtime_globals.pvp_battle_data
