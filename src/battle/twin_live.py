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

from battle.dcom.twin_battle import PAUSE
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
    """A ``twin_wire.Turn`` (our side's) as the screen's ``TurnLog``. A side
    in Panic that did not escape fires nothing (owner, 2026-12-07: "it
    aniamtes no attack and the opposite device also dont receive any
    attack"; the screen plays only the other's shot, which hits it), and is
    named in ``panicked`` for its mark. One that escaped fires its Hyper,
    which lands, and the other's shot misses: the turn's hit says so."""
    them = "device1" if us == "device2" else "device2"
    ours = AttackLog(turn.number, us, 0, 0, turn.hit == "them", shot_value(turn.our_shot), False,
                     hp_damage=twin_wire.SHOT_DAMAGE[turn.our_shot])
    theirs = AttackLog(turn.number, them, 0, 0, turn.hit == "us", shot_value(turn.their_shot), False,
                       hp_damage=twin_wire.SHOT_DAMAGE[turn.their_shot])
    our_panic = getattr(turn, "our_panic", False)
    their_panic = getattr(turn, "their_panic", False)
    panicked = ([us] if our_panic else []) + ([them] if their_panic else [])
    ours = None if our_panic and turn.hit == "us" else ours
    theirs = None if their_panic and turn.hit == "them" else theirs
    our_status = [DigimonStatus(our_name, turn.our_hp, turn.our_hp > 0)]
    their_status = [DigimonStatus(their_name, turn.their_hp, turn.their_hp > 0)]
    if us == "device2":
        return TurnLog(turn.number, their_status, our_status,
                       [a for a in (theirs, ours) if a is not None], panicked)
    return TurnLog(turn.number, our_status, their_status,
                   [a for a in (ours, theirs) if a is not None], panicked)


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
    def clocked(self):
        """Whether the device on the other side keeps its own time (a Twin
        over DCom sends turn 1 about 8 s after the header, whatever our
        screen does), so the screen must not hold turn 1's charge back with
        its whole intro (scenes.scene_battle_pvp)."""
        return bool(getattr(self.transport, "clocked", False))

    def answer_left(self):
        """Seconds left before the link answers the device's next turn with
        a Single; None when nothing is due (see TwinDComTransport)."""
        left = getattr(self.transport, "answer_left", None)
        return left() if left is not None else None

    @property
    def winner(self):
        """"us", "them", or None while it runs (or when it failed)."""
        return self.side.winner

    @property
    def panicked(self):
        """Our Digimon is in Panic for the next turn (twin_wire.panic_chance):
        its charge escapes only at 4 arrows (twin_charge.TwinCharge)."""
        return bool(getattr(self.side, "panicked", False))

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
        if getattr(self.transport, "took_over", False):
            # The link answered this turn with a Single (our charge was not
            # over in time): the charge is spent, and its ROM must not follow
            # (2026-12-05: one queued behind the Single answered the next
            # turn too, and held the pause back).
            self.transport.took_over = False
            if self.wants_shot:
                self.wants_shot = False
                self._shot_at = self.clock()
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
    adapter's lines in (battle.dcom.twin_battle.TwinBattleLink).

    Between turns, and from the header to turn 1, the adapter is paused
    until our charge's ROM goes out (``between_turns``; twin_battle has why).
    Answering, a charge not over ``ANSWER_DEADLINE`` seconds after the last
    turn came in (``FIRST_ANSWER_DEADLINE`` after the header) is answered
    with a Single then, so the Twin's next turn finds a ROM loaded; the
    charge is spent (``took_over``)."""

    #: The Twin keeps its own time: the screen cuts its intro so turn 1's
    #: charge is over before the Twin sends turn 1 (TwinLiveBattle.clocked).
    clocked = True
    #: The Twin's next turn comes 9.8 s or more after the last (the
    #: 2026-11-04 sessions; 10 s on the 11-02 video and in the owner's battle
    #: of 2026-12-04), and a paused adapter takes a ROM in about 1.1 s
    #: (wificom's initial delay). Our screen plays a turn in about 4.3 s at
    #: 60 frames a second, and the charge's shot is known 2.25 s into it (the
    #: window closing): about 6.5 s.
    ANSWER_DEADLINE = 8.5
    #: Turn 1 comes 8.1 s after the header (every capture on record; on the
    #: 11-02 video the Twin's OK!, READY and START, then its mash): the same
    #: 1.1 s for the adapter and 0.2 s to spare.
    FIRST_ANSWER_DEADLINE = 6.8

    def __init__(self, controller, link, clock=None, log=None):
        self.controller = controller
        self.link = link
        self.clock = clock or (lambda: time.monotonic())
        self.log = log
        #: When the adapter was paused waiting for our charge (answering).
        self._paused_at = None
        #: Set when a deadline Single answered for our charge (read and
        #: cleared by TwinLiveBattle.update: that charge is spent).
        self.took_over = False

    def answer_left(self):
        """Seconds left before a Single answers the Twin's next turn; None
        when nothing is due (we open, or our charge's ROM is out)."""
        if self._paused_at is None or not self.link.awaiting_answer:
            return None
        deadline = self.ANSWER_DEADLINE if self.link.side.turns else self.FIRST_ANSWER_DEADLINE
        return deadline - (self.clock() - self._paused_at)

    def _say(self, text):
        if self.log:
            self.log(text)

    def _send(self, command):
        self._say("[TwinLive] TX: %s" % command)
        self.controller._send_raw(command + "\r")

    def send(self):
        self._paused_at = None
        self._send(self.link.cable_command())

    def between_turns(self):
        """While the next turn is charged (turn 1's from the header): the
        adapter paused (twin_battle)."""
        command = self.link.between_turns_command()
        self._paused_at = (self.clock() if command == PAUSE and self.link.awaiting_answer
                           else None)
        self._send(command)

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
                    self.between_turns()
        left = self.answer_left()
        if left is not None and left < 0:
            self._say("[TwinLive] our charge is not over: a Single answers the Twin's turn")
            self.send()       # the link's shot is a Single until a charge sets it
            self.took_over = True
        return turns

    def close(self):
        try:
            # The adapter keeps running its last ROM once the port is shut:
            # an opening one would go on sending turns to the Twin.
            self._send(PAUSE)
        except Exception:  # pylint: disable=broad-except
            pass
        try:
            self.controller.disconnect()
        except Exception:  # pylint: disable=broad-except
            pass


class TwinWiFiComTransport:
    """A Twin battle over WiFi-Com: each round's ROM from the app is held
    until our charge is over, then answered by the toy (wificom.twin_toy)
    and the result published."""

    #: The round's ROM waits for our charge: no clock to beat.
    clocked = False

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
