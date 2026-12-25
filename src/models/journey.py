"""
Journeys: every enemy encounter of a module (utilities/claude/docs/journeys.md).

battle.json (format 2) lists journeys > areas > rounds > pets. A round pet
names a pet of the module's monster.json (name + version) and may override
its power, hp, handicap and attack pattern; everything else -- stage,
attribute, attack sprites, sprites -- is the pet's. A journey is an
adventure (listed in Battle > Adventure), an event (started by the module's
events) or a special one (events, items, cards, codes; a win sets the pet's
special encounter flag).

A 1.0 battle.json (a flat list of enemy rows) is converted when it is read
(`convert_legacy`): one adventure journey and one special journey, playing
as the rows did. The repository's modules were migrated by
utilities/claude/journeys_migration_20261027.py, which uses the same code.
"""
import random
from dataclasses import dataclass, field
from typing import List, Optional

FORMAT = 2
JOURNEY_TYPES = ("adventure", "event", "special")
STYLES = ("Area Selection", "Next and Reset", "Random")
#: Ids of the journeys a converted 1.0 battle.json gets.
LEGACY_ADVENTURE, LEGACY_SPECIAL = "adventure", "special"


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _opt_int(value):
    return None if value is None or value == "" else _int(value, None)


def _weight(value, default=1.0):
    """An area's draw weight: a number of 0 or more (absent or unreadable:
    *default*)."""
    if value is None or value == "" or isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, number) if number == number else default


@dataclass
class RoundPet:
    name: str
    version: int = 0
    #: The device whose pets meet it (devices.json `device_version`).
    device_version: Optional[int] = None
    power: Optional[int] = None
    hp: Optional[int] = None
    handicap: Optional[int] = None
    #: The experience beating it pays, the device's own; absent, the
    #: game's formula (BattleEncounter.process_battle_results).
    experience: Optional[int] = None
    attack_pattern: Optional[list] = None
    #: Beating it registers it as a Friend.
    friend: bool = False
    #: The chance in 100 a win makes Friends (None: always). 0: never, even
    #: for a monster of availability "Friend" (DMXW's chain MailBirdramon).
    friend_chance: Optional[int] = None
    #: The Friends a win makes instead of the pet itself (DMXW: beating
    #: MetalGreymon (2010) makes Greymon (2010) and MailBirdramon Friends).
    friends: Optional[list] = None
    #: A converted 1.0 row whose Digimon has no monster.json entry: its own
    #: stats (never written; utilities/claude/docs/journeys.md).
    legacy: Optional[dict] = None

    @classmethod
    def from_dict(cls, data):
        pattern = data.get("attack_pattern")
        return cls(name=str(data.get("name", "")), version=_int(data.get("version")),
                   device_version=_opt_int(data.get("device_version")),
                   power=_opt_int(data.get("power")), hp=_opt_int(data.get("hp")),
                   handicap=_opt_int(data.get("handicap")),
                   experience=_opt_int(data.get("experience")),
                   attack_pattern=[_int(a) for a in pattern] if isinstance(pattern, list) and pattern else None,
                   friend=bool(data.get("friend", False)),
                   friend_chance=_opt_int(data.get("friend_chance")),
                   friends=[str(n) for n in data.get("friends") or [] if n] or None)

    def to_dict(self):
        out = {"name": self.name, "version": self.version}
        for key in ("device_version", "power", "hp", "handicap", "experience"):
            if getattr(self, key) is not None:
                out[key] = getattr(self, key)
        if self.attack_pattern:
            out["attack_pattern"] = list(self.attack_pattern)
        if self.friend:
            out["friend"] = True
        if self.friend_chance is not None:
            out["friend_chance"] = self.friend_chance
        if self.friends:
            out["friends"] = list(self.friends)
        return out


@dataclass
class Prize:
    type: str
    name: str
    amount: int = 1
    chance: int = 100

    @classmethod
    def from_dict(cls, data):
        return cls(type=str(data.get("type", "item")), name=str(data.get("name", "")),
                   amount=max(1, _int(data.get("amount", 1), 1)),
                   chance=max(0, min(100, _int(data.get("chance", 100), 100))))

    def to_dict(self):
        out = {"type": self.type, "name": self.name}
        if self.amount != 1:
            out["amount"] = self.amount
        if self.chance != 100:
            out["chance"] = self.chance
        return out


@dataclass
class Round:
    round: int
    boss: bool = False
    #: A feeding stop between rounds: no battle, the feeding phase.
    feeding: bool = False
    music: str = ""
    #: This round's background, over the area's and the journey's.
    background: str = ""
    prizes: List[Prize] = field(default_factory=list)
    pets: List[RoundPet] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data):
        return cls(round=_int(data.get("round")), boss=bool(data.get("boss", False)),
                   feeding=bool(data.get("feeding", False)), music=str(data.get("music") or ""),
                   background=str(data.get("background") or ""),
                   prizes=[Prize.from_dict(p) for p in data.get("prizes") or [] if isinstance(p, dict)],
                   pets=[RoundPet.from_dict(p) for p in data.get("pets") or [] if isinstance(p, dict)])

    def to_dict(self):
        out = {"round": self.round}
        if self.boss:
            out["boss"] = True
        if self.feeding:
            out["feeding"] = True
        if self.music:
            out["music"] = self.music
        if self.background:
            out["background"] = self.background
        if self.prizes:
            out["prizes"] = [p.to_dict() for p in self.prizes]
        if self.pets:
            out["pets"] = [p.to_dict() for p in self.pets]
        return out


@dataclass
class Area:
    area: int
    name: str = ""
    icon: str = ""
    unlock: str = ""
    #: The background of its battles, over the journey's.
    background: str = ""
    currency: str = ""
    entry_cost: int = 0
    #: A Random journey's draw: each battle round of the area is drawn with
    #: this weight, relative to the other areas' (1: all equal, as before;
    #: 0: never drawn). Other styles ignore it.
    weight: float = 1.0
    rounds: List[Round] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data):
        return cls(area=_int(data.get("area")), name=str(data.get("name") or ""),
                   icon=str(data.get("icon") or ""), unlock=str(data.get("unlock") or ""),
                   background=str(data.get("background") or ""),
                   currency=str(data.get("currency") or ""), entry_cost=max(0, _int(data.get("entry_cost"))),
                   weight=_weight(data.get("weight")),
                   rounds=[Round.from_dict(r) for r in data.get("rounds") or [] if isinstance(r, dict)])

    def to_dict(self):
        out = {"area": self.area}
        for key in ("name", "icon", "unlock", "background"):
            if getattr(self, key):
                out[key] = getattr(self, key)
        if self.entry_cost:
            out["currency"] = self.currency
            out["entry_cost"] = self.entry_cost
        if self.weight != 1:
            out["weight"] = int(self.weight) if float(self.weight).is_integer() else self.weight
        out["rounds"] = [r.to_dict() for r in self.rounds]
        return out

    @property
    def label(self):
        """What the menu and the level screen call it: its name, or its number."""
        return self.name or str(self.area)

    def round_at(self, number) -> Optional[Round]:
        return next((r for r in self.rounds if r.round == number), None)

    def battle_number(self, number) -> int:
        """Round *number* counted in battles: feeding stops are not rounds
        to the player (DMX's 7 battles with a stop between are 1-7)."""
        return sum(1 for r in self.rounds if r.round <= number and not r.feeding)


@dataclass
class Journey:
    id: str
    name: str
    type: str = "adventure"
    icon: str = ""
    unlock: str = ""
    music: str = ""
    boss_music: str = ""
    #: The background of its battles and of its boss rounds: a name of the
    #: module's backgrounds/ folder; "" is the player's own background.
    background: str = ""
    boss_background: str = ""
    style: str = "Area Selection"
    #: The battle minigame; "" is the module's `battle_minigame`.
    minigame: str = ""
    sequential_rounds: bool = False
    areas: List[Area] = field(default_factory=list)
    #: The module it belongs to (set when it is loaded).
    module: str = ""

    @classmethod
    def from_dict(cls, data, module=""):
        kind = str(data.get("type") or "adventure").lower()
        style = str(data.get("style") or "Area Selection")
        return cls(id=str(data.get("id") or ""), name=str(data.get("name") or data.get("id") or ""),
                   type=kind if kind in JOURNEY_TYPES else "adventure",
                   icon=str(data.get("icon") or ""), unlock=str(data.get("unlock") or ""),
                   music=str(data.get("music") or ""), boss_music=str(data.get("boss_music") or ""),
                   background=str(data.get("background") or ""),
                   boss_background=str(data.get("boss_background") or ""),
                   style=style if style in STYLES else "Area Selection",
                   minigame=str(data.get("minigame") or ""),
                   sequential_rounds=bool(data.get("sequential_rounds", False)),
                   areas=[Area.from_dict(a) for a in data.get("areas") or [] if isinstance(a, dict)],
                   module=module)

    def to_dict(self):
        out = {"id": self.id, "name": self.name, "type": self.type}
        for key in ("icon", "unlock", "music", "boss_music", "background", "boss_background"):
            if getattr(self, key):
                out[key] = getattr(self, key)
        if self.type == "adventure" and self.style != "Area Selection":
            out["style"] = self.style
        if self.minigame:
            out["minigame"] = self.minigame
        if self.sequential_rounds:
            out["sequential_rounds"] = True
        out["areas"] = [a.to_dict() for a in self.areas]
        return out

    # -- areas and rounds -------------------------------------------------
    @property
    def key(self):
        """Its saved-progress key: "<module>/<id>"."""
        return f"{self.module}/{self.id}"

    def area_at(self, number) -> Optional[Area]:
        return next((a for a in self.areas if a.area == _int(number, -1)), None)

    def has_area(self, number) -> bool:
        return self.area_at(number) is not None

    def area_numbers(self) -> list:
        return [a.area for a in self.areas]

    def first_area(self):
        return self.areas[0].area if self.areas else None

    def next_area(self, number):
        """The area after *number*, in the journey's order, or None."""
        numbers = self.area_numbers()
        if number in numbers:
            i = numbers.index(number) + 1
            return numbers[i] if i < len(numbers) else None
        later = [n for n in numbers if n > _int(number, 0)]
        return later[0] if later else None

    def round_at(self, area, number) -> Optional[Round]:
        a = self.area_at(area)
        return a.round_at(_int(number, -1)) if a else None

    def next_round(self, area, number):
        """The round after *number* in *area*, or None (the area is done)."""
        a = self.area_at(area)
        if a is None:
            return None
        numbers = [r.round for r in a.rounds]
        later = [n for n in numbers if n > _int(number, 0)]
        return later[0] if later else None

    def background_for(self, area, number) -> str:
        """The background of the battle in round *number* of *area*: the
        round's own, else a boss round's `boss_background`, else the
        area's, else the journey's; "" is the player's own background."""
        a = self.area_at(area)
        r = a.round_at(_int(number, -1)) if a else None
        if r is not None and r.background:
            return r.background
        if r is not None and r.boss and self.boss_background:
            return self.boss_background
        if a is not None and a.background:
            return a.background
        return self.background

    def is_boss(self, area, number) -> bool:
        r = self.round_at(area, number)
        return bool(r and r.boss)

    def round_counts(self) -> dict:
        """{area: how many rounds} (feeding stops included)."""
        return {a.area: len(a.rounds) for a in self.areas}

    def boss_round(self, area):
        """The area's boss round number, or None."""
        a = self.area_at(area)
        return next((r.round for r in (a.rounds if a else []) if r.boss), None)

    def round_with_pet(self, name):
        """(area, round) of the first round holding a pet called *name*."""
        for a in self.areas:
            for r in a.rounds:
                if any(p.name == name for p in r.pets):
                    return a.area, r.round
        return None

    def friend_rounds(self):
        """[(area, round, RoundPet)] of its friend-marked pets."""
        return [(a.area, r.round, p) for a in self.areas for r in a.rounds for p in r.pets if p.friend]

    def random_spot(self, rng=random):
        """(area, round) a Random journey starts on: one of its battle rounds
        (feeding stops left out), each drawn with its area's `weight`
        (all 1: equal odds); None when there is none to draw."""
        spots, weights = [], []
        for a in self.areas:
            for r in a.rounds:
                if not r.feeding and a.weight > 0:
                    spots.append((a.area, r.round))
                    weights.append(a.weight)
        if not spots:
            return None
        return rng.choices(spots, weights=weights)[0]


# ----------------------------------------------------------------------
# battle.json
# ----------------------------------------------------------------------

def parse(data, module=""):
    """The journeys of a format-2 battle.json, or None for another format."""
    if not isinstance(data, dict) or _int(data.get("format")) != FORMAT:
        return None
    seen, out = set(), []
    for entry in data.get("journeys") or []:
        if not isinstance(entry, dict):
            continue
        journey = Journey.from_dict(entry, module)
        if journey.id and journey.id not in seen:
            seen.add(journey.id)
            out.append(journey)
    return out


def to_json(journeys):
    """A format-2 battle.json for *journeys*."""
    return {"format": FORMAT, "journeys": [j.to_dict() for j in journeys]}


# ----------------------------------------------------------------------
# Who fights whom, and with what
# ----------------------------------------------------------------------

def device_journeys(devices, device_version):
    """The journey ids of the device with *device_version*: None when the
    device lists none (it belongs to every journey) or is unknown."""
    for device in devices or []:
        if _int(device.get("device_version"), None) == device_version:
            listed = device.get("journeys")
            return list(listed) if isinstance(listed, list) else None
    return None


def is_oem(journey, pet, devices) -> bool:
    """Whether *pet* is one of *journey*'s own: of its module, and of a
    device that lists the journey (or lists none)."""
    if getattr(pet, "module", None) != journey.module:
        return False
    listed = device_journeys(devices, _int(getattr(pet, "device_version", None), None))
    return listed is None or journey.id in listed


def pick(journey, rnd, pet, devices, rng=random):
    """The round pet *pet* meets in *rnd*: an OEM pet its device's match,
    anyone else (or one with no match) a random one; None for a round with
    no pets."""
    if not rnd or not rnd.pets:
        return None
    if len(rnd.pets) == 1:
        return rnd.pets[0]
    if is_oem(journey, pet, devices):
        device = _int(getattr(pet, "device_version", None), None)
        matches = [p for p in rnd.pets if p.device_version is not None and p.device_version == device]
        if matches:
            # A special round may hold several and meets one at random (the
            # iC 20X's Coliseum). An adventure round keeps the match of the
            # pet's own version, as the 1.0 rows per version did (PENOG's
            # 1.0 and 1.5, TWIN's pairs: two versions, one device), else its
            # first.
            if journey.type != "adventure":
                return rng.choice(matches)
            version = _int(getattr(pet, "version", None), None)
            return next((p for p in matches if p.version == version), matches[0])
    return rng.choice(rnd.pets)


def default_hp(protocol_fixed_hp, record, stage):
    """A round pet's HP without an override: the protocol's fixed HP, else
    the pet's own, else the DMX per-stage table."""
    if protocol_fixed_hp:
        return int(protocol_fixed_hp)
    hp = _int((record or {}).get("hp"))
    if hp > 0:
        return hp
    from core.pet_stats import HP_LEVEL
    stage = max(0, min(len(HP_LEVEL) - 1, _int(stage)))
    return HP_LEVEL[stage]


def enemy_fields(journey, area, number, rp, record, protocol_fixed_hp, enemy_id=1):
    """The GameEnemy fields of round pet *rp* (its monster.json *record*, or
    its legacy stats), or None when neither is there."""
    stats = record if record is not None else rp.legacy
    if stats is None:
        return None
    stage = _int(stats.get("stage"))
    power = rp.power if rp.power is not None else _int(stats.get("power"))
    hp = rp.hp if rp.hp is not None else (
        _int(stats.get("hp")) if record is None and _int(stats.get("hp")) else
        default_hp(protocol_fixed_hp, record, stage))
    return dict(
        name=rp.name, power=power, attribute=stats.get("attribute", "") or "",
        area=_int(area), round=_int(number), version=rp.version if record is not None else _int(stats.get("version")),
        atk_main=_int(stats.get("atk_main")), atk_alt=_int(stats.get("atk_alt")),
        atk_alt_2=_int(stats.get("atk_alt_2")),
        handicap=rp.handicap if rp.handicap is not None else _int(stats.get("handicap") if record is None else 0),
        id=enemy_id, stage=stage, hp=hp, unlock=None, prize=None,
        special_encounter=journey.type != "adventure", friend=bool(rp.friend),
        friend_chance=100 if rp.friend_chance is None else max(0, min(100, rp.friend_chance)),
        friends=list(rp.friends) if rp.friends else None,
        attack_pattern=list(rp.attack_pattern) if rp.attack_pattern else None,
        experience=rp.experience)


# ----------------------------------------------------------------------
# 1.0 battle.json (enemy rows)
# ----------------------------------------------------------------------

def device_for_version(devices, version):
    """The device_version of the one device whose eggs hatch *version*, or
    None (no device, or several)."""
    found = {_int(d.get("device_version"), None) for d in devices or []
             if any(_int(e.get("version"), None) == version for e in d.get("eggs") or [])}
    found.discard(None)
    return found.pop() if len(found) == 1 else None


def feeding_after(round_count):
    """After which round of an area of *round_count* battles the 1.0 game
    fed the party (battle_encounter._should_trigger_feeding), or None."""
    if round_count == 5:
        return 3
    if round_count >= 6:
        return 4
    return None


def _same(rp):
    """What makes two round pets the same enemy, but their device."""
    return (rp.name, rp.version, rp.power, rp.hp, rp.handicap, rp.experience, tuple(rp.attack_pattern or ()),
            rp.friend, tuple(sorted((rp.legacy or {}).items())))


def convert_legacy(rows, meta, monsters, devices, protocol_fixed_hp=None,
                   adventure_id=LEGACY_ADVENTURE, special_id=LEGACY_SPECIAL,
                   versions=None, adventure_name="Adventure", module=""):
    """Journeys for 1.0 enemy *rows*, playing as they did.

    meta: module.json (the old adventure_mode, adventure_style,
    battle_sequential_rounds, battle_global_hit_points,
    battle_enable_feeding); monsters: monster.json's records; devices:
    devices.json's. *versions*, when given, keeps only adventure rows of
    those versions (a migration splitting one adventure per device pair).
    Returns [adventure journey, special journey], each only when it has
    rows."""
    by_key, by_name = {}, {}
    for record in monsters or []:
        if isinstance(record, dict):
            by_key.setdefault((record.get("name"), _int(record.get("version"))), record)
            by_name.setdefault(record.get("name"), record)
    global_hp = _int((meta or {}).get("battle_global_hit_points"))

    def round_pet(row):
        name, version = row.get("name", ""), _int(row.get("version"))
        record = by_key.get((name, version)) or by_name.get(name)
        # A module without devices.json: pets are their gameplay version's.
        device = device_for_version(devices, version) if devices else version
        rp = RoundPet(name=name, version=_int(record.get("version")) if record else version,
                      device_version=device,
                      friend=bool(row.get("friend", False)))
        pattern = row.get("attack_pattern")
        if isinstance(pattern, list) and pattern:
            rp.attack_pattern = [_int(a) for a in pattern]
        if record is None:
            rp.legacy = {k: row.get(k) for k in ("stage", "attribute", "power", "hp", "atk_main",
                                                 "atk_alt", "atk_alt_2", "handicap", "version")}
            if global_hp:
                rp.legacy["hp"] = global_hp
            return rp
        if _int(row.get("power")) != _int(record.get("power")):
            rp.power = _int(row.get("power"))
        # Each Digimon's own HP on both sides (no global HP, no fixed
        # protocol HP): an enemy whose HP differs from its pet's keeps it.
        # Where both sides shared one number, the protocol's now stands.
        if not global_hp and not protocol_fixed_hp and _int(row.get("hp"))                 and _int(row.get("hp")) != default_hp(0, record, record.get("stage")):
            rp.hp = _int(row.get("hp"))
        if _int(row.get("handicap")):
            rp.handicap = _int(row.get("handicap"))
        return rp

    def prizes(rows_of_round):
        out, seen = [], set()
        for row in rows_of_round:
            chance = _int(row.get("prize_chance", 100), 100)
            for kind, name in (("item", row.get("prize")), ("card_pack", row.get("prize_card_pack"))):
                if name and (kind, name, chance) not in seen:
                    seen.add((kind, name, chance))
                    out.append(Prize(kind, str(name), 1, chance))
            if row.get("unlock") and ("unlock", row["unlock"]) not in seen:
                seen.add(("unlock", row["unlock"]))
                out.append(Prize("unlock", str(row["unlock"])))
        best = {}
        for row in rows_of_round:
            if _int(row.get("currency_reward")) > 0 and row.get("currency"):
                best[row["currency"]] = max(best.get(row["currency"], 0), _int(row["currency_reward"]))
        out += [Prize("currency", c, amount) for c, amount in best.items()]
        return out

    def build_areas(rows_by_area, adventure):
        areas = []
        style = str((meta or {}).get("adventure_style") or "Area Selection")
        sequential = bool((meta or {}).get("battle_sequential_rounds", False))
        feeding = adventure and bool((meta or {}).get("battle_enable_feeding")) and sequential
        numbers = sorted(rows_by_area)
        for a in numbers:
            by_round = {}
            for row in rows_by_area[a]:
                by_round.setdefault(_int(row.get("round")), []).append(row)
            area = Area(area=a)
            fee = [r for r in by_round.get(min(by_round), []) if _int(r.get("currency_cost")) > 0] if by_round else []
            if fee:
                top = max(fee, key=lambda r: _int(r.get("currency_cost")))
                area.currency, area.entry_cost = str(top.get("currency") or ""), _int(top.get("currency_cost"))
            rounds = sorted(by_round)
            feed_after = feeding_after(len(rounds)) if feeding else None
            number = 0
            for i, r in enumerate(rounds):
                number += 1
                pets = [round_pet(row) for row in by_round[r]]
                # One Digimon met by every device is one pet: the device
                # versions only told the copies apart.
                if len(pets) > 1 and len({_same(p) for p in pets}) == 1:
                    pets = [pets[0]]
                    pets[0].device_version = None
                area.rounds.append(Round(round=number, prizes=prizes(by_round[r]), pets=pets))
                if feed_after is not None and i + 1 == feed_after:
                    number += 1
                    area.rounds.append(Round(round=number, feeding=True))
            if adventure and area.rounds:
                last_battle = [rd for rd in area.rounds if not rd.feeding][-1]
                last_battle.boss = style != "Next and Reset" or a == numbers[-1]
            areas.append(area)
        return areas

    adventure_rows, special_rows = {}, {}
    for row in rows or []:
        if not isinstance(row, dict) or _int(row.get("area"), -1) < 0 or _int(row.get("round"), -1) < 0:
            continue
        if row.get("special_encounter"):
            special_rows.setdefault(_int(row.get("area")), []).append(row)
        elif versions is None or _int(row.get("version")) in versions:
            adventure_rows.setdefault(_int(row.get("area")), []).append(row)

    out = []
    if adventure_rows and (meta or {}).get("adventure_mode", True) is not False:
        style = str((meta or {}).get("adventure_style") or "Area Selection")
        out.append(Journey(id=adventure_id, name=adventure_name, type="adventure",
                           style=style if style in STYLES else "Area Selection",
                           sequential_rounds=bool((meta or {}).get("battle_sequential_rounds", False)),
                           areas=build_areas(adventure_rows, True), module=module))
    if special_rows and special_id:
        out.append(Journey(id=special_id, name="Special Encounters", type="special",
                           areas=build_areas(special_rows, False), module=module))
    return out
