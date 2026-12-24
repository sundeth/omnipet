#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Release audit of module data: the automated part of checklist section MOD.

Read-only. Every finding carries the checklist id it belongs to
(utilities/claude/docs/release-checklist.md), a severity and a subject:

    error  the release rule is broken (a missing sprite, an unreachable form)
    warn   probably wrong, needs a look (a route shadowed by an earlier one)
    info   recorded for the reviewer, not a defect (connection-only unlocks)

    python -B tests/release/module_audit.py [MODULE ...] [--json PATH] [--md PATH] [--quiet]

Sprite lookup is the one audit_module_sprites.py uses (module folder, module
zip, shared folder, shared zip; exact letter case), so both agree on what the
game draws.
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "support"))
from paths import ROOT  # noqa: E402
if os.path.join(ROOT, "src") not in sys.path:
    sys.path.insert(1, os.path.join(ROOT, "src"))  # utils.game_version (MOD-22)
MODULES = os.path.join(ROOT, "modules")
ASSETS = os.path.join(ROOT, "assets")

import sprites  # noqa: E402  (tests/support/sprites.py)

sys.stdout.reconfigure(encoding="utf-8")

#: Modules shipped with 1.0 (owner, 2026-10-13).
RELEASE_MODULES = ["D-3", "DM20", "DMC", "DMGZ", "DMH", "DMM", "DMOG", "DMVR", "DMX", "DMXW",
                   "DW1", "IC", "PEN20", "PENC", "PENGZ", "PENOG", "PENZ", "VB", "VBE", "VH"]
#: The release in the making, 1.1: 1.0's and DINOKUN, TAMA, TWIN and XWM (owner,
#: 2026-12-22: "ACCEL PENX, PENPROG are out of 1.1, all others are expected to
#: be in"). The checks of the game and its data read this; RELEASE_MODULES stays
#: what production lists (production_probe), until 1.1 is published.
NEXT_RELEASE_MODULES = ["D-3", "DINOKUN", "DM20", "DMC", "DMGZ", "DMH", "DMM", "DMOG", "DMVR", "DMX",
                        "DMXW", "DW1", "IC", "PEN20", "PENC", "PENGZ", "PENOG", "PENZ", "TAMA", "TWIN",
                        "VB", "VBE", "VH", "XWM"]

#: Stages whose records are the device's own and carry no care data: DMH's
#: Egg (Phase I/II) match the firmware (utilities/claude/validate_dmh.py,
#: 0 findings 2026-10-15; owner: "special cases, correct if they agree").
#: DMXW's Baby II (Pickmon, Gaossmon) evolve after 30 minutes and have no
#: sleep time on the device (utilities/claude/dmxw_sources.json).
FIRMWARE_STAGES = {"DMH": {1, 2}, "DMXW": {2}}

EGG_FRAMES = frozenset({0, 1, 2})
RAISABLE_FRAMES = frozenset(range(15))
#: IDLE1, IDLE2, ANGRY, ATK1, ATK2, LOSE (owner, 2026-10-13).
ENEMY_FRAMES = frozenset({0, 1, 3, 6, 7, 14})
#: Mode changes, DigiXros forms and records no battle fights: IDLE1.
TEMP_FRAMES = frozenset({0})
#: What a battle draws for a pet after its temporary evolution (charge,
#: attack motion, shot, defeat); missing ones fall back (FRAME_FALLBACKS).
BATTLE_FRAMES = frozenset({0, 1, 3, 4, 5, 6, 14})
#: A `$_kun` set (src/utils/kun_format.py, the DinoKun): idle and sleep; the
#: loader borrows every other pose (kun_format.complete). An egg idles only.
#: As the Module Editor's report (utils/KunFormat.cs).
KUN_FRAMES = frozenset({0, 1, 9, 10})
KUN_EGG_FRAMES = frozenset({0, 1})
#: A `$_chi` set (src/utils/chi_format.py, the Tamagotchis): the same, its
#: sleep in 10 and 11.
CHI_FRAMES = frozenset({0, 1, 10, 11})
#: The sets of a device's own: suffix -> (a form's frames, an egg's)
OWN_FRAMES = {"_kun": (KUN_FRAMES, KUN_EGG_FRAMES), "_chi": (CHI_FRAMES, KUN_EGG_FRAMES)}
UNRAISABLE = ("Unobtainable", "Friend")
#: The special key of the egg an Event Communication leaves, held for the next
#: hatch and no module unlock (src/utils/care_rules.EVENT_EGG_KEY; a test
#: keeps it in step). The G-Cell Fragment's is the other such key.
EVENT_EGG_KEY = "event_egg"
#: The youngest stage that can link for an Event (event_communication.MIN_STAGE)
EVENT_MIN_STAGE = 2
#: Event types (models.game_event.EventType) that fight one given round of
#: their journey; the other battle ones may meet any round of it.
ENEMY_BATTLE = 0
EVENT_BATTLES = (0, 2, 3, 4)
#: The module's own art, at the one size the game draws each (UI rework 3.0,
#: utilities/claude/docs/module-art.md). Flag.png is retired (2026-12-15).
MODULE_ART_SIZES = {"logo.png": (384, 192), "BattleIcon.png": (48, 48), "device_icon.png": (18, 18)}
#: Route keys that are not a requirement (they name, flavour or redirect the route,
#: or say how it is shown: its cutscene and that cutscene's song).
NON_CRITERIA = {"to", "version", "jogress", "jogress_name", "jogress_version", "jogress_stage",
                "jogress_attribute", "jogress_prefix", "cutscene", "music"}
TIMER_EXEMPT = {"jogress", "item", "at_death", "defeat_tag", "special_encounter"}
#: The cutscenes a route may choose, by the kind of route, and each kind's
#: default (left out when chosen): utils.evolution_shows.CUTSCENES and
#: DEFAULT_CUTSCENES, which a test keeps this in step with.
ROUTE_CUTSCENES = {
    "evolution": {"night", "day", "dark", "holy", "demon", "dud", "virus", "gcell", "x_antibody"},
    "item": {"item", "armor", "holy", "dark"},
    "jogress": set(),
}
DEFAULT_ROUTE_CUTSCENES = {"evolution": "", "item": "item", "jogress": ""}


DATABASE = os.environ.get("DIGIMON_DB_JSON", r"E:/Digimon Database/output/digimon.json")
#: Database attribute ids: 1 Virus, 2 Data, 3 Vaccine, 4 Free, 5 NO DATA, 6 Unknown, 7 Variable.
DB_ATTR = {1: "Vi", 2: "Da", 3: "Va"}
_db_attrs = None


def database_attributes():
    """{lower-case name: set of module attribute codes}, empty for Free/unknown ones; {} without the DB."""
    global _db_attrs
    if _db_attrs is None:
        _db_attrs = {}
        try:
            with open(DATABASE, encoding="utf-8") as fh:
                rows = json.load(fh).get("digimon", [])
        except (OSError, ValueError):
            rows = []
        for r in rows:
            ids = set(r.get("attributes") or []) | set(r.get("attribute-alts") or [])
            codes = {DB_ATTR[i] for i in ids if i in DB_ATTR}
            if ids - set(DB_ATTR):        # Free, NO DATA, Unknown or Variable: blank is right
                codes = set()
            for n in [r.get("name-english"), r.get("name-dub")] + list(r.get("name-alternatives") or []):
                if n:
                    _db_attrs.setdefault(n.lower(), set()).update(codes) if codes else _db_attrs.setdefault(n.lower(), set())
    return _db_attrs


def load(path, root=None, default=None):
    if not os.path.isfile(path):
        return default
    with open(path, encoding="utf-8-sig") as fh:
        data = json.load(fh)
    if root is None:
        return data
    return data.get(root, default) if isinstance(data, dict) else data


class Module:
    def __init__(self, name):
        self.name = name
        self.dir = os.path.join(MODULES, name)
        self.meta = load(os.path.join(self.dir, "module.json"), default={}) or {}
        self.monsters = load(os.path.join(self.dir, "monster.json"), "monster", []) or []
        battle = load(os.path.join(self.dir, "battle.json"), default={}) or {}
        #: battle.json's journeys (format 2; utilities/claude/docs/journeys.md)
        self.journeys = battle.get("journeys", []) if isinstance(battle, dict) else []
        self.items = load(os.path.join(self.dir, "item.json"), "item", []) or []
        self.quests = load(os.path.join(self.dir, "quests.json"), "quests", []) or []
        events = load(os.path.join(self.dir, "events.json"), default={}) or {}
        self.events = events.get("events", []) if isinstance(events, dict) else []
        self.connect_points = events.get("connect_points") if isinstance(events, dict) else None
        self.devices = load(os.path.join(self.dir, "devices.json"), "devices", None)
        shop = load(os.path.join(self.dir, "shop.json"), default={}) or {}
        self.currencies = shop.get("currency", []) if isinstance(shop, dict) else []
        self.shops = shop.get("shop", []) if isinstance(shop, dict) else []
        self.codes = load(os.path.join(self.dir, "codes.json"), "passwords", []) or []
        self.cards = load(os.path.join(self.dir, "cards.json"), default={}) or {}
        self.unlocks = self.meta.get("unlocks") or []
        self.backgrounds = self.meta.get("backgrounds") or []
        self.by_key = {}
        self.by_name = collections.defaultdict(list)
        for m in self.monsters:
            self.by_key.setdefault((m.get("name"), m.get("version")), m)
            self.by_name[m.get("name")].append(m)
        #: Every round pet as a 1.0-style enemy row (its pet's stats with the
        #: round's overrides and prizes, its journey), for the checks written
        #: over rows; a 1.0 battle.json's own rows.
        self.enemies = (journey_rows(self) if self.journeys else
                        battle.get("enemies", []) if isinstance(battle, dict) else
                        battle if isinstance(battle, list) else [])
        self.item_names = {i.get("name") for i in self.items if i.get("name")}
        #: the diet groups a meal can count in: its items' and the standard Food's
        self.diet_groups = {int(i.get("diet_group") or 0) for i in self.items} | {int(self.meta.get("diet_food_group") or 0)}
        self.diet_groups.discard(0)
        self.unlock_names = {u.get("name") for u in self.unlocks if u.get("name")}
        self.visible = {s.strip().lower() for s in (self.meta.get("visible_stats") or "").split(",") if s.strip()}
        #: forms reached only for a battle (temporary-evolution): they fight, they are not raised
        self.temp_targets = collections.defaultdict(set)
        for m in self.monsters:
            for t in m.get("temporary-evolution") or []:
                if t.get("to"):
                    self.temp_targets[(t["to"], m.get("version"))].add(m.get("name"))
        self.temp_names = {k[0] for k in self.temp_targets}
        self.code_pets = {(c.get("pet"), c.get("version")) for c in self.codes if c.get("type") == "pet"}
        self.adventure_areas = sorted({e.get("area") for e in self.enemies
                                       if not e.get("special_encounter") and e.get("area") is not None})


def journey_rows(mod):
    """*mod*'s round pets as enemy rows: name, version (the device it is for,
    else its pet's), area, round, journey, special_encounter (any journey but
    an adventure), the pet's stage/attribute/attacks, power/hp/handicap with
    the round's overrides, the round's first item, pack, unlock and currency
    prizes, the area's fee on its first round."""
    rows = []
    for j in mod.journeys:
        special = j.get("type") != "adventure"
        for a in j.get("areas") or []:
            first = (a.get("rounds") or [{}])[0].get("round")
            for r in a.get("rounds") or []:
                prizes = r.get("prizes") or []
                prize = {kind: next((p for p in prizes if p.get("type") == kind), None)
                         for kind in ("item", "card_pack", "unlock", "currency")}
                for p in r.get("pets") or []:
                    pet = mod.by_key.get((p.get("name"), p.get("version"))) or \
                        (mod.by_name.get(p.get("name")) or [{}])[0]
                    rows.append(dict(
                        name=p.get("name"),
                        version=p["device_version"] if p.get("device_version") is not None else p.get("version"),
                        pet_version=p.get("version"), area=a.get("area"), round=r.get("round"),
                        journey=j.get("id"), special_encounter=special, boss=bool(r.get("boss")),
                        friend=bool(p.get("friend")), friends=[n for n in p.get("friends") or [] if n],
                        friend_chance=100 if p.get("friend_chance") is None else p["friend_chance"], stage=pet.get("stage"), attribute=pet.get("attribute"),
                        power=p.get("power", pet.get("power")), hp=p.get("hp", pet.get("hp")),
                        atk_main=pet.get("atk_main"), atk_alt=pet.get("atk_alt"), atk_alt_2=pet.get("atk_alt_2"),
                        handicap=p.get("handicap", 0), attack_pattern=p.get("attack_pattern"),
                        prize=(prize["item"] or {}).get("name"),
                        prize_chance=(prize["item"] or prize["card_pack"] or {}).get("chance", 100),
                        prize_card_pack=(prize["card_pack"] or {}).get("name"),
                        unlock=(prize["unlock"] or {}).get("name"),
                        currency=(prize["currency"] or {}).get("name") or (a.get("currency") if r.get("round") == first else None),
                        currency_reward=(prize["currency"] or {}).get("amount", 1) if prize["currency"] else 0,
                        currency_cost=a.get("entry_cost", 0) if r.get("round") == first else 0))
    return rows


def sname(mod, name):
    return sprites.sprite_name(name, mod.meta.get("name_format"))


def formats(mod):
    primary = mod.meta.get("primary_sprite_format") or "Color"
    return [primary] + (["Color"] if primary == "Dot" else [])


def frames(mod, name, fmt):
    origin, got, case = sprites.resolve(fmt, mod.dir, sname(mod, name))
    return origin, got, case


#: Route criteria the pet itself can only meet by fighting (game_pet's
#: evolution check: `area` is the furthest area *this* pet has won in).
BATTLE_ROUTE_KEYS = ("battles", "win_count", "total_battles", "pvp",
                     "stage-5", "stage-6", "stage-7", "stage-8", "stage-9")
#: ... and by training (effort, trophies).
TRAINING_ROUTE_KEYS = ("training", "trophies")


def _lower(value):
    if isinstance(value, list) and value:
        return value[0] or 0
    return value if isinstance(value, (int, float)) else 0


def route_needs(monster):
    """(battle criteria, training criteria) the monster's evolution routes
    ask of the pet itself. `win_ratio` alone is not one: it is skipped until
    the pet has fought. A target's special_key that another Digimon can earn
    is not one either (owner, 2026-10-14)."""
    battle, training = set(), set()
    for evo in monster.get("evolve") or []:
        for k in BATTLE_ROUTE_KEYS:
            if k in evo and _lower(evo[k]) > 0:
                battle.add(k)
        if evo.get("defeat_tag"):
            battle.add("defeat_tag")
        if evo.get("area"):
            battle.add("area")
        for k in TRAINING_ROUTE_KEYS:
            if k in evo and _lower(evo[k]) > 0:
                training.add(k)
    return sorted(battle), sorted(training)


def diet_problems(pairs, groups):
    """What is wrong with a route's ``diet`` / ``total_diet`` pairs
    ([[group, percent], ...]; utils.evolution_rules.diet_met): a group out
    of 1-8 or that no meal counts in (*groups*), a percent out of 0-100,
    shares that cannot all hold."""
    if pairs is None:
        return []
    if not isinstance(pairs, list):
        return ["is not a list of [group, percent] pairs"]
    out, total = [], 0
    for pair in pairs:
        try:
            group, percent = int(pair[0]), int(pair[1])
        except (TypeError, ValueError, IndexError, KeyError):
            out.append(f"pair {pair!r} is not [group, percent]")
            continue
        total += percent
        if not 1 <= group <= 8:
            out.append(f"group {group} is not 1-8")
        elif group not in groups:
            out.append(f"group {group}: no item.json diet_group nor the module's diet_food_group counts in it")
        if not 0 <= percent <= 100:
            out.append(f"group {group}: {percent}% is not 0-100")
    if total > 100:
        out.append(f"shares add up to {total}%: they cannot all hold")
    return out


def is_jogress(evo):
    return bool(evo.get("jogress")) or any(k.startswith("jogress_") for k in evo)


def attack_sprite_exists(mod, atk):
    if not atk:
        return False
    for base in (os.path.join(mod.dir, "atk"), os.path.join(ASSETS, "atk")):
        if os.path.isfile(os.path.join(base, f"{atk}.png")):
            return True
    return False


def bg_files(mod, bg):
    name = bg.get("name")
    folder = os.path.join(mod.dir, "backgrounds")
    slices = ["_day", "_dusk", "_night"] if bg.get("day_night", True) else [""]
    return [(s, os.path.join(folder, f"bg_{name}{s}.png"), os.path.join(folder, f"bg_{name}{s}_high.png"))
            for s in slices]


def png_size(path):
    """(width, height) from a PNG's header, or None (missing, not a PNG)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


class Audit:
    def __init__(self, mod):
        self.mod = mod
        self.findings = []

    def add(self, check, severity, subject, detail):
        self.findings.append({"module": self.mod.name, "check": check, "severity": severity,
                              "subject": subject, "detail": detail})

    # ------------------------------------------------------------------ MOD-01
    def module_art(self):
        mod = self.mod
        for f in ("logo.png", "device_icon.png"):
            if not os.path.isfile(os.path.join(mod.dir, f)):
                self.add("MOD-01", "error", f, "module art missing")
        for f, size in MODULE_ART_SIZES.items():
            got = png_size(os.path.join(mod.dir, f))
            if got is not None and got != size:
                self.add("MOD-01", "warn", f, "%dx%d; the game draws it at %dx%d (utilities/claude/docs/module-art.md)"
                         % (got + size))
        if mod.meta.get("adventure_mode") and not os.path.isfile(os.path.join(mod.dir, "BattleIcon.png")):
            self.add("MOD-01", "error", "BattleIcon.png", "adventure_mode is on but the battle icon is missing")
        for d in mod.devices or []:
            sprite = (d.get("sprite") or "").strip()
            if not sprite:
                self.add("MOD-01", "error", f"device {d.get('name')}", "no device sprite named")
                continue
            path = os.path.join(mod.dir, "devices", sprite if sprite.lower().endswith(".png") else sprite + ".png")
            if not os.path.isfile(path):
                self.add("MOD-01", "error", f"device {d.get('name')}", f"device icon devices/{os.path.basename(path)} missing")

    # ------------------------------------------------------------------ MOD-14
    def egg_available(self, m, got):
        """utils.egg_rules.EggRules._get_available_eggs: plain, or special
        with its key held (the Event's: one that an Event can leave)."""
        if not m.get("special"):
            return True
        key = m.get("special_key") or ""
        if key == EVENT_EGG_KEY:
            return (m.get("name"), m.get("version")) in getattr(self, "event_eggs", ())
        return key == "gcell_fragment" or not key or key in got

    # ------------------------------------------------------- the Event's egg
    def device_for_version(self, version):
        """event_communication.device_for_version: the device whose eggs
        hatch *version*, else the version itself."""
        for d in self.mod.devices or []:
            if any(r.get("version") == version for r in d.get("eggs") or []) and d.get("device_version") is not None:
                return d["device_version"]
        return version

    def event_egg_block(self, egg, reach):
        """Why no Event Communication can leave *egg* (special_key
        EVENT_EGG_KEY) to a player who has reached *reach*, or "": the module
        links, an outcome row with a chance is this egg, and pets that can
        link hatch on the egg's device (it is left on the device of a pet in
        the Event), with one of another device where the row is for a mixed
        group."""
        mod = self.mod
        if not mod.meta.get("event_communication"):
            return "the module has no event_communication"
        keys = [m.get("special_key") for m in mod.monsters if m.get("stage") == 0 and m.get("special_key")]
        rows = [r for r in mod.meta.get("event_communication_outcomes") or []
                if isinstance(r, dict) and r.get("outcome") == "egg" and (r.get("chance") or 0) > 0
                and (str(r.get("item") or "").strip() or (keys or [""])[0]) == EVENT_EGG_KEY]
        if not rows:
            return "no event_communication_outcomes row with a chance leaves it"
        linking = {self.device_for_version(v) for n, v in reach
                   if (mod.by_key.get((n, v)) or {}).get("stage", 0) >= EVENT_MIN_STAGE}
        device = self.device_for_version(egg.get("version"))
        if device not in linking:
            return f"no Digimon of its device ({device}) reaches the stage that can link"
        if all(r.get("cross_version", True) for r in rows) and len(linking) < 2:
            return "its Event needs Digimon of two devices; only one device's can be raised"
        return ""

    def event_eggs_left(self, reach):
        """The eggs an Event can leave to a player who has reached *reach*;
        why not for the others in event_egg_why."""
        blocks = {(m.get("name"), m.get("version")): self.event_egg_block(m, reach) for m in self.mod.monsters
                  if m.get("special") and m.get("special_key") == EVENT_EGG_KEY}
        self.event_egg_why = {k: why for k, why in blocks.items() if why}
        return {k for k, why in blocks.items() if not why}

    # ----------------------------------------------------- Friends that join
    def friends_of(self, row):
        """The Friends beating the round pet *row* can make
        (xros_utils.friends_won): those it names, else itself when it is a
        Friend, or friend-marked and in the roster; none at a 0% chance."""
        if row.get("friend_chance", 100) == 0:
            return []
        if row.get("friends"):
            return list(row["friends"])
        records = self.mod.by_name.get(row.get("name")) or []
        if any(m.get("availability") == "Friend" for m in records) or (records and row.get("friend")):
            return [row["name"]]
        return []

    def round_is_fought(self, row, versions):
        """Whether something starts the round of *row*: an adventure, an item,
        card or code of its journey, or an event whose own conditions can be
        met (its chance, its trigger areas, a version that can be raised, the
        event it follows)."""
        mod = self.mod
        first_special = next((j.get("id") for j in mod.journeys if j.get("type") == "special"), None)
        if next((j.get("type") for j in mod.journeys if j.get("id") == row.get("journey")), "") == "adventure":
            return True
        by_id = {e.get("id"): e for e in mod.events if e.get("id")}

        def happens(e, seen=()):
            if e is None or e.get("id") in seen or not e.get("chance_percent", 100):
                return False
            if e.get("versions") and not set(e["versions"]) & versions:
                return False
            if e.get("trigger_areas") and not set(e["trigger_areas"]) & set(mod.adventure_areas):
                return False
            return not e.get("after_event") or happens(by_id.get(e["after_event"]), (*seen, e.get("id")))

        for e in mod.events:
            if (e.get("type") or 0) in EVENT_BATTLES and (e.get("journey") or first_special) == row.get("journey") \
                    and ((e.get("type") or 0) != ENEMY_BATTLE
                         or (e.get("area"), e.get("round")) == (row.get("area"), row.get("round"))) and happens(e):
                return True
        starts = [i for i in mod.items if i.get("journey") or i.get("effect") == "encounter"]
        starts += [c for c in mod.codes if c.get("type") == "encounter"]
        starts += [eff for group in (mod.cards or {}).get("effects") or [] for eff in group.get("effects") or []
                   if str(eff.get("type") or eff.get("effect")) == "Encounter"] if isinstance(mod.cards, dict) else []
        return any((x.get("journey") or first_special) == row.get("journey") for x in starts)

    def friends_joining(self, versions):
        """(the Friends a battle that is fought can make, those only battles
        nothing starts can: `every_friend` waits for both)."""
        joining, waiting = set(), set()
        for row in self.mod.enemies:
            names = self.friends_of(row)
            if names:
                (joining if self.round_is_fought(row, versions) else waiting).update(names)
        return joining, waiting - joining

    def device_has_art(self, d):
        """utils.egg_rules.EggRules._device_has_art: a screen background, or a sprite
        that stands alone (VB, VBE and VH devices are the DIM card itself; owner,
        2026-10-14)."""
        if (d.get("background") or "").strip():
            return True
        sprite = (d.get("sprite") or "").strip()
        if sprite and not sprite.lower().endswith(".png"):
            sprite += ".png"
        return bool(sprite) and os.path.exists(os.path.join(self.mod.dir, "devices", sprite))

    def starts(self):
        """What a pet may start as (utils.egg_rules.starting_forms): the eggs
        (stage 0), then the hatched forms a device names among its `eggs` (a
        device with no egg gives that form at once: the Mini Xros Wars)."""
        mod = self.mod
        out = [m for m in mod.monsters if m.get("stage") == 0]
        seen = {(m.get("name"), m.get("version")) for m in out}
        for d in mod.devices or []:
            for r in d.get("eggs") or []:
                key = (r.get("name"), r.get("version"))
                if key not in seen and key in mod.by_key:
                    seen.add(key)
                    out.append(mod.by_key[key])
        return out

    def choosable_eggs(self, got):
        """The eggs the egg screen offers, given the unlocks held.

        Mirrors utils.egg_rules: a device is selectable when it has its art
        (see device_has_art) and at least one available egg; when a module has
        any such device only their eggs are offered, otherwise every available
        egg is.
        """
        mod = self.mod
        avail = [m for m in self.starts() if self.egg_available(m, got)]
        avail_keys = {(m.get("name"), m.get("version")) for m in avail}
        selectable = [d for d in mod.devices or [] if self.device_has_art(d)
                      and any((r.get("name"), r.get("version")) in avail_keys for r in d.get("eggs") or [])]
        if not selectable:
            return avail_keys
        out = set()
        for d in selectable:
            out.update((r.get("name"), r.get("version")) for r in d.get("eggs") or []
                       if (r.get("name"), r.get("version")) in avail_keys)
        return out

    def devices(self):
        mod = self.mod
        if mod.devices is None:
            self.add("MOD-14", "error", "devices.json", "missing: the egg screen lists bare eggs, no device art")
            return
        if not mod.devices:
            self.add("MOD-14", "error", "devices.json", "no devices")
        eggs = {(m.get("name"), m.get("version")) for m in self.starts()}
        on_device = set()
        any_plain = False
        # Re-releases may announce the same version on the wire: PENOG's
        # NSp 1.5 is a 1.0 to a connected device (owner, 2026-10-14). Only a
        # versus unlock by device_version cannot tell them apart.
        versions = collections.Counter(d.get("device_version") for d in mod.devices)
        for v, n in versions.items():
            if n > 1:
                self.add("MOD-14", "info", f"device_version {v}", f"{n} devices share it: they identify alike over DCom")
        bg_names = {b.get("name") for b in mod.backgrounds}
        unfinished = [d.get("name") for d in mod.devices if not self.device_has_art(d)]
        finished = len(mod.devices) - len(unfinished)
        if unfinished and finished:
            self.add("MOD-14", "error", "devices", f"{len(unfinished)} of {len(mod.devices)} devices have no background "
                     f"or sprite and are hidden while the others show: {', '.join(unfinished[:6])}")
        elif unfinished:
            self.add("MOD-14", "warn", "devices", f"no device has a background or sprite ({len(unfinished)}): the egg "
                     "screen skips device selection and lists bare eggs")
        for d in mod.devices:
            label = f"device {d.get('name')}"
            if (d.get("background") or "").strip() and d.get("background") not in bg_names:
                self.add("MOD-14", "error", label, f"background '{d.get('background')}' is not a module background")
            refs = d.get("eggs") or []
            if not refs:
                self.add("MOD-14", "error", label, "no eggs")
            for r in refs:
                key = (r.get("name"), r.get("version"))
                if key not in eggs:
                    self.add("MOD-14", "error", label, f"egg {key[0]} v{key[1]} is not in monster.json")
                    continue
                on_device.add(key)
                if not mod.by_key[key].get("special"):
                    any_plain = True
        if mod.devices and not any_plain:
            self.add("MOD-14", "error", "devices", "no device offers a non-special egg")
        if finished:
            for key in sorted(eggs - on_device, key=str):
                if mod.by_key[key].get("availability") in UNRAISABLE:
                    continue        # kept on purpose: DMVR's Meicoo, a DM20 Ver.E leftover
                self.add("MOD-14", "error", f"egg {key[0]} v{key[1]}", "on no device: it can never be chosen")

    # ------------------------------------------------------------------ unlocks
    def obtainable_unlocks(self, reachable_names, reachable_stages, plain_egg_versions):
        """Names of unlocks a player can earn, to a fixpoint. Also records why not."""
        mod = self.mod
        areas = set(mod.adventure_areas)
        enemy_unlocks = {e.get("unlock") for e in mod.enemies if e.get("unlock")}
        code_unlocks = {c.get("unlock") or c.get("name") for c in mod.codes if c.get("type") == "unlock"}
        card_unlocks = set()
        for c in (mod.cards.get("cards", []) if isinstance(mod.cards, dict) else []):
            for k in ("unlock", "unlocks"):
                v = c.get(k)
                if isinstance(v, str) and v:
                    card_unlocks.add(v)
                elif isinstance(v, list):
                    card_unlocks.update(x.get("name") if isinstance(x, dict) else x for x in v)
        got, why = set(), {}
        for _ in range(10):
            before = len(got)
            for u in mod.unlocks:
                n, t = u.get("name"), u.get("type")
                if n in got:
                    continue
                ok, reason = False, ""
                if n in code_unlocks or n in card_unlocks:
                    ok = True
                elif t == "egg":
                    v = u.get("version")
                    ok = v is None or v in plain_egg_versions
                    reason = f"no obtainable egg of version {v}"
                elif t == "adventure":
                    ok = u.get("area") in areas
                    reason = f"area {u.get('area')} has no adventure enemies"
                elif t == "evolution":
                    to = u.get("to") or []
                    if to:
                        ok = any(x in reachable_names for x in to)
                        reason = f"none of {to} is reachable"
                    elif u.get("stage") is not None:
                        ok = any(s >= u["stage"] for s in reachable_stages)
                        reason = f"no reachable form at stage {u['stage']}+"
                    else:
                        reason = "names neither 'to' nor 'stage'"
                elif t == "group":
                    lst = u.get("list") or []
                    ok = bool(lst) and all(x in got for x in lst)
                    reason = "group members not all obtainable: " + ", ".join(x for x in lst if x not in got)
                elif t == "encounter":
                    # utils_unlocks.check_encounter_unlocks: granted by a won
                    # round, by that many Friends, or by every Friend the
                    # module's battles can make.
                    joining, waiting = self.friends_joining(plain_egg_versions)
                    if n in enemy_unlocks:
                        ok = True
                    elif u.get("every_friend"):
                        ok = bool(joining) and not waiting
                        reason = ("every_friend, and no battle can make a Friend" if not (joining or waiting) else
                                  "every_friend, and nothing starts the battles of " + ", ".join(sorted(waiting)))
                    elif u.get("amount") is not None:
                        ok = len(joining) >= u["amount"]
                        reason = f"{u['amount']} Friends; {len(joining)} can join"
                    else:
                        reason = "no enemy grants it, no Friend amount and not every_friend"
                elif t in ("digidex", "battle"):
                    ok = True
                elif t in ("versus", "pvp"):
                    ok = True   # connection-only; listed as info
                else:
                    reason = f"unknown unlock type '{t}'"
                if ok:
                    got.add(n)
                    why.pop(n, None)
                else:
                    why[n] = reason
            if len(got) == before:
                break
        return got, why

    # ------------------------------------------------------------------ MOD-03
    def reachability(self):
        """BFS from the eggs a player can choose; returns the reachable (name, version) keys."""
        mod = self.mod
        eggs = [m for m in mod.monsters if m.get("stage") == 0]
        got, why = set(), {}
        reach = set()
        self.event_eggs = set()
        for _ in range(6):           # special keys can open eggs that open more keys
            start = sorted(self.choosable_eggs(got) | {k for k in mod.code_pets if k in mod.by_key}, key=str)
            plain_versions = {k[1] for k in start}
            new = set(start)
            queue = list(start)
            while queue:
                key = queue.pop()
                m = mod.by_key.get(key)
                if not m:
                    continue
                # An `evolve` item turns a form within its stages into its
                # target on the same version (item_effects.evolve_target): the
                # iC's Ouryujin, Platinum, Leo Cap, Chaos-G, Marine Extract.
                stage = m.get("stage", 0) or 0
                item_routes = [{"to": it.get("target")} for it in mod.items
                               if it.get("effect") == "evolve" and it.get("target") and it.get("target") != key[0]
                               and not (it.get("min_stage") and stage < it["min_stage"])
                               and not (it.get("max_stage") and stage > it["max_stage"])]
                for evo in (m.get("evolve") or []) + (m.get("temporary-evolution") or []) + item_routes:
                    to = evo.get("to")
                    tkey = (to, key[1])
                    t = mod.by_key.get(tkey)
                    if t is None and evo.get("version") is not None and not is_jogress(evo):
                        tkey = (to, evo.get("version"))
                        t = mod.by_key.get(tkey)
                    if t is None:
                        continue
                    # A route needing a held unlock opens once the unlock can be earned.
                    if evo.get("unlock") and evo["unlock"] not in got:
                        continue
                    if m.get("stage", 0) > 0 and t.get("special") and t.get("special_key") \
                            and t.get("special_key") not in got:
                        continue
                    if tkey not in new:
                        new.add(tkey)
                        queue.append(tkey)
            names = {k[0] for k in new}
            stages = {mod.by_key[k].get("stage", 0) for k in new if k in mod.by_key}
            got2, why = self.obtainable_unlocks(names, stages, plain_versions)
            eggs2 = self.event_eggs_left(new)
            if new == reach and got2 == got and eggs2 == self.event_eggs:
                break
            reach, got, self.event_eggs = new, got2, eggs2
        self.reach, self.got_unlocks, self.unlock_why = reach, got, why
        for m in mod.monsters:
            key = (m.get("name"), m.get("version"))
            if m.get("stage", 0) == 0 or m.get("availability") in UNRAISABLE or key in reach:
                continue
            if key in mod.temp_targets:
                self.add("MOD-03", "error", f"{m.get('name')} v{m.get('version')}",
                         "temporary form whose source (" + ", ".join(sorted(mod.temp_targets[key])) + ") is unreachable")
                continue
            reason = ""
            if m.get("special") and m.get("special_key") and m.get("special_key") not in got:
                reason = f" (special_key '{m.get('special_key')}' not obtainable" + \
                         (f": {why.get(m.get('special_key'))}" if why.get(m.get("special_key")) else "") + ")"
            sources = [s.get("name") for s in mod.monsters if s.get("version") == m.get("version")
                       and any(e.get("to") == m.get("name") for e in s.get("evolve") or [])]
            if not sources and not reason:
                self.add("MOD-03", "error", f"{m.get('name')} v{m.get('version')}",
                         "orphan: raisable (no availability flag) but no route, egg or code leads to it; "
                         "add the route or mark it Unobtainable")
                continue
            elif not reason:
                reason = f" (only from unreachable {', '.join(sorted(set(sources))[:4])})"
            self.add("MOD-03", "error", f"{m.get('name')} v{m.get('version')}", "not reachable from any choosable egg" + reason)
        return reach

    # ------------------------------------------------------------------ MOD-03 routes
    def routes(self):
        mod = self.mod
        max_area = max(mod.adventure_areas) if mod.adventure_areas else 0
        for m in mod.monsters:
            label = f"{m.get('name')} v{m.get('version')}"
            evos = m.get("evolve") or []
            for evo in evos:
                to = evo.get("to")
                if not to:
                    self.add("MOD-03", "error", label, "route without a target")
                    continue
                target = mod.by_key.get((to, m.get("version")))
                if target is None and not (evo.get("version") is not None and mod.by_key.get((to, evo["version"]))):
                    where = sorted({x.get("version") for x in mod.by_name.get(to, [])})
                    self.add("MOD-03", "error", label,
                             f"route to '{to}' has no target on v{m.get('version')}" +
                             (f" (exists on {where})" if where else " (no such monster)"))
                if evo.get("area") and evo["area"] > max_area:
                    self.add("MOD-03", "error", label, f"route to {to} needs area {evo['area']}; the last adventure area is {max_area}")
                if evo.get("item") and evo["item"] not in mod.item_names:
                    self.add("MOD-15", "error", label, f"route to {to} needs item '{evo['item']}', not in item.json")
                for key in ("diet", "total_diet"):
                    for what in diet_problems(evo.get(key), mod.diet_groups):
                        self.add("MOD-03", "error", label, f"route to {to}: {key} {what}")
            # A temporary evolution is offered only in a battle its `battle_area`
            # admits (0: outside the adventure areas) and to a pet holding its
            # `xros_cost` in DP (xros_utils).
            for t in m.get("temporary-evolution") or []:
                rng = t.get("battle_area")
                if rng:
                    lo = rng[0] if len(rng) > 0 and rng[0] not in (-1, None) else 0
                    hi = rng[1] if len(rng) > 1 and rng[1] not in (-1, None) else 999999
                    if not any(lo <= a <= hi for a in [0] + list(mod.adventure_areas)):
                        self.add("MOD-03", "error", label,
                                 f"temporary evolution to {t.get('to')} needs battle area {lo}-{hi}; "
                                 f"no battle is fought there (areas {mod.adventure_areas or 'none'}, 0 outside them)")
                cost = t.get("xros_cost") or 0
                if cost and cost > (m.get("energy") or 0):
                    self.add("MOD-03", "error", label,
                             f"temporary evolution to {t.get('to')} costs {cost} DP; the form holds {m.get('energy') or 0}")
            # first match wins: an unconditional timer route hides every later timer route
            if m.get("stage", 0) == 0:
                continue
            timer = [e for e in evos if not (TIMER_EXEMPT & set(e)) and not is_jogress(e)]
            for i, e in enumerate(timer[:-1]):
                crit = set(e) - NON_CRITERIA
                if not crit:
                    dead = [x.get("to") for x in timer[i + 1:]]
                    self.add("MOD-03", "warn", label,
                             f"route to {e.get('to')} has no requirement, so later routes never run: {', '.join(dead)}")
                    break

    # ------------------------------------------------------------------ MOD-02/04/05/11
    def monster_sprites(self, reach):
        mod = self.mod
        fmts = formats(mod)
        enemy_names = {e.get("name") for e in mod.enemies if e.get("name")}
        own = next((s for s in OWN_FRAMES if str(mod.meta.get("name_format") or "").endswith(s)), None)
        seen = set()
        for m in mod.monsters:
            name = m.get("name")
            if not name or name in seen:
                continue
            seen.add(name)
            stage = m.get("stage", 0)
            versions = [x for x in mod.by_name[name]]
            raisable = any(x.get("availability") not in UNRAISABLE for x in versions) and stage > 0                 and name not in mod.temp_names
            obtainable = any((name, x.get("version")) in reach for x in versions)
            temporary = name in mod.temp_names
            if stage == 0:
                need, check = EGG_FRAMES, "MOD-05"
            elif raisable:
                need, check = RAISABLE_FRAMES, "MOD-04"
            elif temporary or name not in enemy_names:
                # Mode changes and DigiXros forms have only the frames their
                # device's battle shows, and a record no battle fights (DMXW's
                # Friend Evolutions) is only listed: IDLE1 is enough, the
                # battle draws a related frame for the rest
                # (models.animation.FRAME_FALLBACKS; owner, 2026-10-15).
                need, check = TEMP_FRAMES, "MOD-11"
            else:
                need, check = ENEMY_FRAMES, "MOD-11"
            if own:
                need = OWN_FRAMES[own][1 if stage == 0 else 0]
            for fmt in fmts:
                origin, got, case = frames(mod, name, fmt)
                if origin is None:
                    what = ("only a different letter case: " + ", ".join(case)) if case else "no sprite set"
                    self.add("MOD-02", "error", f"{name} [{fmt}]", what)
                    continue
                if own:
                    missing = sorted(need - got)
                    if missing:
                        self.add(check, "error", f"{name} [{fmt}]",
                                 f"{origin} missing `{own}` frames {', '.join(str(f) for f in missing)}")
                    continue
                if temporary and BATTLE_FRAMES - got:
                    self.add("MOD-11", "info", f"{name} [{fmt}]",
                             f"battle-only form drawn with fallbacks for {sprites.fmt_frames(sorted(BATTLE_FRAMES - got))}")
                missing = sorted(need - got)
                if missing and (obtainable or stage == 0 or not raisable or check == "MOD-11"):
                    self.add(check, "error", f"{name} [{fmt}]",
                             f"{origin} missing frames {sprites.fmt_frames(missing)}")
                elif missing:
                    self.add(check, "warn", f"{name} [{fmt}]",
                             f"unreachable form; {origin} missing frames {', '.join(str(f) for f in missing)}")
        for name in sorted(enemy_names - seen):
            for fmt in fmts:
                origin, got, case = frames(mod, name, fmt)
                if origin is None:
                    self.add("MOD-02", "error", f"enemy {name} [{fmt}]",
                             ("only a different letter case: " + ", ".join(case)) if case else "no sprite set")
                    continue
                missing = sorted(ENEMY_FRAMES - got)
                if missing:
                    self.add("MOD-11", "error", f"enemy {name} [{fmt}]",
                             f"{origin} missing frames {sprites.fmt_frames(missing)}")

    # ------------------------------------------------------------------ MOD-06/07/04 attack
    def metadata(self, reach):
        mod = self.mod
        tracks_strength = "strength" in mod.visible
        tracks_weight = "weight" in mod.visible and mod.name != "DMH"
        attrs = [m.get("attribute") for m in mod.monsters if m.get("stage", 0) >= 2]
        module_has_attributes = any(a for a in attrs)
        for m in mod.monsters:
            name, stage = m.get("name"), m.get("stage")
            label = f"{name} v{m.get('version')}"
            if m.get("availability") in UNRAISABLE:
                continue
            obtainable = (name, m.get("version")) in reach
            sev = "error" if obtainable else "warn"
            if not name:
                self.add("MOD-07", "error", "(unnamed)", "monster without a name")
                continue
            if stage is None:
                self.add("MOD-07", "error", label, "no stage")
                continue
            if stage == 0:
                if not m.get("evolve"):
                    self.add("MOD-07", "error", label, "egg with no hatch route")
                continue
            if name in mod.temp_names:          # battle-only form: power and attack only
                if not m.get("power"):
                    self.add("MOD-06", sev, label, "temporary form without power")
                elif not attack_sprite_exists(mod, m.get("atk_main")):
                    self.add("MOD-04", sev, label, f"temporary form: attack sprite {m.get('atk_main')} missing")
                continue
            missing = []
            # Power (owner, 2026-10-14): from Child up every form battles.
            # Baby I/II battle or train only on some devices: they need it
            # only when one of their own routes asks for it.
            needs_battle, needs_training = route_needs(m)
            can_battle = stage >= 2 and (m.get("power") or 0) > 0 and bool(m.get("atk_main"))
            if stage >= 3 and not m.get("power"):
                self.add("MOD-06", sev, label, "power not set")
            elif stage == 1 and needs_battle:
                self.add("MOD-06", sev, label, f"a route needs it to battle ({', '.join(needs_battle)}), "
                                               "but the game never lets a Baby I battle")
            elif stage == 2 and needs_battle and not can_battle:
                self.add("MOD-06", sev, label, f"a route needs it to battle ({', '.join(needs_battle)}), "
                                               f"but with power {m.get('power') or 0} and atk_main "
                                               f"{m.get('atk_main') or 0} it can never battle")
            if stage in (1, 2) and needs_training and not m.get("atk_main"):
                self.add("MOD-06", sev, label, f"a route needs training ({', '.join(needs_training)}), "
                                               "but with no atk_main it cannot train")
            evos = [e for e in m.get("evolve") or [] if not is_jogress(e)]
            # Only a route on the timer needs one: defeat and death routes
            # are tried at once (XWM's forms have nothing else).
            if any(not (TIMER_EXEMPT & set(e)) for e in evos) and not m.get("time"):
                missing.append("time")
            # A password copymon (codes.json pet) is a battle record on the
            # device: no evolutions and no care times are its data (PEN20
            # version 20, BeelStarmon v7; owner, 2026-10-15).
            copymon = (name, m.get("version")) in mod.code_pets
            if stage <= 3 and not m.get("evolve") and not copymon:
                missing.append("evolutions")
            if stage >= 2 and not copymon:
                for k in ("sleeps", "wakes"):
                    if not m.get(k):
                        missing.append(k)
            if stage >= 2 and module_has_attributes and not m.get("attribute"):
                known = database_attributes().get(name.lower())
                if known:
                    self.add("MOD-07", "warn", label, "no attribute; the Database lists " + "/".join(sorted(known)))
            if not m.get("stomach") and "hunger" in mod.visible:
                missing.append("stomach")
            if not m.get("hunger_loss") and "hunger" in mod.visible:
                missing.append("hunger_loss")
            if tracks_strength and not m.get("strength_loss"):
                missing.append("strength_loss")
            # Sickness (owner, 2026-10-14): a form that can battle can get
            # sick, so it needs heal doses; Baby I usually cannot (0 is fine).
            # heal_doses 0 makes a form immune (no sickness, no injury);
            # absent means 1 (GamePet's default).
            if (can_battle or (stage >= 3 and m.get("power"))) and m.get("heal_doses", 1) == 0:
                self.add("MOD-07", sev, label, "heal_doses 0 (immune to sickness) although it can battle")
            if tracks_weight and not m.get("min_weight"):
                missing.append("min_weight")
            if stage in FIRMWARE_STAGES.get(mod.name, ()):
                missing = []
            if missing:
                self.add("MOD-07", sev, label, "unset: " + ", ".join(missing))
            if stage >= 2 and m.get("power"):
                atk = m.get("atk_main")
                if not atk:
                    self.add("MOD-04", sev, label, "power > 0 but no atk_main")
                elif not attack_sprite_exists(mod, atk):
                    self.add("MOD-04", sev, label, f"attack sprite {atk} not in atk/ or assets/atk/")
        # Within one stage of one module, some forms immune to sickness (or
        # able to train) and others not is very likely an error (owner,
        # 2026-10-14): the odd ones out are reported.
        by_stage = collections.defaultdict(list)
        for m in mod.monsters:
            if (m.get("availability") not in UNRAISABLE and m.get("name") not in mod.temp_names
                    and m.get("stage") in (1, 2, 3, 4, 5, 6, 7, 8)):
                by_stage[m.get("stage")].append(m)
        for stage, forms in sorted(by_stage.items()):
            for field, odd, what in (("heal_doses", lambda m: m.get("heal_doses", 1) == 0,
                                      "immune to sickness (heal_doses 0)"),
                                     ("atk_main", lambda m: not m.get("atk_main"),
                                      "cannot train or battle (no atk_main)")):
                flagged = [m for m in forms if odd(m)]
                if flagged and len(flagged) < len(forms):
                    for m in flagged:
                        self.add("MOD-07", "error", f"{m.get('name')} v{m.get('version')}",
                                 f"{what} while {len(forms) - len(flagged)} of the {len(forms)} stage-{stage} "
                                 f"forms are not: very likely an error")
        if not module_has_attributes:
            self.add("MOD-07", "info", "attribute", "no Digimon past Baby I has an attribute; check this is the device's design")
        self.ailment_rules()

    def ailment_rules(self):
        """Sickness (Dots) and injury (Skull) are counted apart since
        2026-10-21 (src/utils/ailments.py): a module names both counts and
        both timers itself, and a kind it can cause has a way to kill."""
        meta = self.mod.meta
        for key in ("death_max_sicknesses", "death_injury_timer", "care_can_battle_while_injured",
                    "care_can_train_while_injured"):
            if key not in meta:
                self.add("MOD-07", "warn", "module.json", f"no {key}: the loader reads its pre-split counterpart")
        causes = {"sick": [], "injury": ["battles"]}
        for field, count_field, default in (("care_poop_sickness_effect", "care_poop_sickness_count", 4),
                                            ("care_99g_effect", None, 1),
                                            ("care_disturbance_sickness_effect", "care_disturbance_sickness_count", 0)):
            count = int(meta.get(count_field, default) or 0) if count_field else 1
            effect = meta.get(field, "Dots" if "disturbance" in field else "Skull")
            kind = {"Dots": "sick", "Skull": "injury"}.get(effect)
            if count > 0 and kind:
                causes[kind].append(field)
        injuries = int(meta.get("death_max_injuries", 0) or 0)
        for kind, count_key, timer_key in (("sick", "death_max_sicknesses", "death_sick_timer"),
                                           ("injury", "death_max_injuries", "death_injury_timer")):
            if not causes[kind] or (kind == "injury" and injuries == 0 and int(meta.get(timer_key, 0) or 0) == 0):
                continue
            if int(meta.get(count_key, 0) or 0) <= 0 and int(meta.get(timer_key, meta.get("death_sick_timer", 0)) or 0) <= 0:
                self.add("MOD-07", "warn", "module.json",
                         f"{', '.join(causes[kind])} cause a {'sickness' if kind == 'sick' else 'injury'}, "
                         f"but neither {count_key} nor {timer_key} can kill")

    # ------------------------------------------------------------------ MOD-09/10
    def journeys(self):
        """JRN-01..08: the journeys themselves (utilities/claude/docs/journeys.md)."""
        mod = self.mod
        ids = [j.get("id") for j in mod.journeys]
        for jid in ids:
            if not jid or not re.fullmatch(r"[a-z0-9_]+", str(jid)):
                self.add("JRN-01", "error", f"journey {jid!r}", "an id is lower case letters, digits and _")
            elif ids.count(jid) > 1:
                self.add("JRN-01", "error", f"journey {jid}", "id used twice")
        known = set(ids)

        def ref(label, jid):
            if jid and jid not in known:
                self.add("JRN-03", "error", label, f"journey '{jid}' does not exist")
        for e in mod.events:
            ref(f"event {e.get('name')}", e.get("journey"))
        for d in mod.devices or []:
            for jid in d.get("journeys") or []:
                ref(f"device {d.get('name')}", jid)
        for u in mod.unlocks:
            ref(f"unlock {u.get('name')}", u.get("journey"))
        for i in mod.items:
            ref(f"item {i.get('name')}", i.get("journey"))
        for c in mod.codes:
            ref(f"code {c.get('name')}", c.get("journey"))
        for group in (mod.cards or {}).get("effects") or [] if isinstance(mod.cards, dict) else []:
            for eff in group.get("effects") or []:
                ref(f"card effect {group.get('value')}", eff.get("journey"))

        currencies = {c.get("name") for c in mod.currencies}
        pack_ids = {p.get("id") for p in (mod.cards or {}).get("packs") or []} if isinstance(mod.cards, dict) else set()
        # A background is a picture of the module's backgrounds/ folder
        # (bg_<name>.png, or its day, dusk and night pictures); the module
        # need not list it for the player.
        folder = os.path.join(mod.dir, "backgrounds")
        pictures = set(os.listdir(folder)) if os.path.isdir(folder) else set()

        def background(label, name):
            if name and not any(f"bg_{name}{part}.png" in pictures for part in ("", "_day", "_dusk", "_night")):
                self.add("JRN-07", "error", label, f"background '{name}' is not in the module's backgrounds/")
        for j in mod.journeys:
            background(f"{j.get('id')} background", j.get("background"))
            background(f"{j.get('id')} boss background", j.get("boss_background"))
            # A Random journey draws its battle rounds by their area's weight
            # (1 when absent, 0 never).
            weights = []
            for a in j.get("areas") or []:
                weight = a.get("weight", 1)
                if isinstance(weight, bool) or not isinstance(weight, (int, float)) or weight < 0:
                    self.add("JRN-08", "error", f"{j.get('id')} area {a.get('area')}",
                             f"weight {weight!r} is not a number of 0 or more")
                else:
                    weights.append(weight)
            if j.get("style") == "Random" and weights and not any(weights):
                self.add("JRN-08", "error", f"journey {j.get('id')}", "every area weighs 0: nothing to draw")
            for a in j.get("areas") or []:
                label = f"{j.get('id')} area {a.get('area')}"
                background(f"{label} background", a.get("background"))
                rounds = a.get("rounds") or []
                if j.get("type") == "special" and len(rounds) > 1:
                    self.add("JRN-04", "warn", label, f"a special journey has one round per area ({len(rounds)})")
                if a.get("entry_cost") and a.get("currency") not in currencies:
                    self.add("JRN-06", "error", label, f"entry fee in unknown currency '{a.get('currency')}'")
                for r in rounds:
                    rlabel = f"{label} round {r.get('round')}"
                    background(f"{rlabel} background", r.get("background"))
                    pets = r.get("pets") or []
                    if r.get("feeding") and pets:
                        self.add("JRN-05", "error", rlabel, "a feeding stop has no pets")
                    if not r.get("feeding") and not pets:
                        self.add("JRN-05", "error", rlabel, "a round without pets")
                    for p in pets:
                        if (p.get("name"), p.get("version")) not in mod.by_key:
                            self.add("JRN-02", "error", rlabel,
                                     f"{p.get('name')} v{p.get('version')} is not in monster.json")
                    for prize in r.get("prizes") or []:
                        kind, name = prize.get("type"), prize.get("name")
                        unknown = ((kind == "item" and name not in mod.item_names)
                                   or (kind == "currency" and name not in currencies)
                                   or (kind == "card_pack" and name not in pack_ids)
                                   or kind not in ("item", "currency", "unlock", "card_pack"))
                        if unknown:
                            self.add("JRN-06", "error", rlabel, f"prize {kind} '{name}' does not exist")

    def enemies(self):
        mod = self.mod
        # Each adventure journey's areas and rounds (feeding stops count as
        # rounds); a 1.0 battle.json's from its rows.
        layouts = []
        for j in mod.journeys:
            if j.get("type") == "adventure":
                layouts.append((f"{j.get('id')} ", {a.get("area"): {r.get("round") for r in a.get("rounds") or []}
                                                    for a in j.get("areas") or []}))
        if not mod.journeys:
            rounds = collections.defaultdict(set)
            for e in mod.enemies:
                if not e.get("special_encounter"):
                    rounds[e.get("area")].add(e.get("round"))
            layouts.append(("", rounds))
        for prefix, rounds in layouts:
            areas = sorted(a for a in rounds if isinstance(a, int))
            if areas:
                gaps = sorted(set(range(areas[0], areas[-1] + 1)) - set(areas))
                if gaps:
                    self.add("MOD-09", "warn", f"{prefix}areas", f"area numbers skipped: {gaps}")
            for a in areas:
                r = sorted(x for x in rounds[a] if isinstance(x, int))
                gaps = sorted(set(range(1, r[-1] + 1)) - set(r)) if r else []
                if gaps:
                    self.add("MOD-09", "error", f"{prefix}area {a}", f"rounds missing: {gaps} (has 1..{r[-1]})")
        # per version: does every version reach the same rounds? (another version may stand in)
        seen = set()
        for e in mod.enemies:
            key = (e.get("name"), e.get("power"), e.get("stage"), e.get("atk_main"))
            if key in seen:
                continue
            seen.add(key)
            label = f"enemy {e.get('name')} a{e.get('area')} r{e.get('round')} v{e.get('version')}"
            bad = []
            if not e.get("name"):
                bad.append("name")
            if e.get("stage") is None:
                bad.append("stage")
            if not e.get("power"):
                bad.append("power")
            if not e.get("atk_main"):
                bad.append("atk_main")
            elif not attack_sprite_exists(mod, e.get("atk_main")):
                self.add("MOD-10", "error", label, f"attack sprite {e.get('atk_main')} not in atk/ or assets/atk/")
            if bad:
                self.add("MOD-10", "error", label, "unset: " + ", ".join(bad))
            if e.get("prize") and e["prize"] not in mod.item_names:
                self.add("MOD-15", "error", label, f"prize '{e['prize']}' is not in item.json")
            if e.get("unlock") and e["unlock"] not in mod.unlock_names:
                self.add("MOD-13", "error", label, f"unlock '{e['unlock']}' is not a module unlock")
            if e.get("currency") and e["currency"] not in {c.get("name") for c in mod.currencies}:
                self.add("MOD-15", "error", label, f"currency '{e['currency']}' is not in shop.json")

    # ------------------------------------------------------------------ MOD-12/16
    def backgrounds(self):
        mod = self.mod
        names = {b.get("name") for b in mod.backgrounds}
        for b in mod.backgrounds:
            files = bg_files(mod, b)
            missing = [os.path.basename(p) for _, p, _ in files if not os.path.isfile(p)]
            if missing:
                self.add("UI-08", "error", f"background {b.get('name')}", "missing " + ", ".join(missing))
            highs = [h for _, _, h in files if os.path.isfile(h)]
            if highs and len(highs) != len(files):
                self.add("UI-08", "error", f"background {b.get('name')}",
                         "HD set incomplete: missing " + ", ".join(os.path.basename(h) for _, _, h in files if not os.path.isfile(h)))
            if b.get("name") not in mod.unlock_names:
                self.add("MOD-15", "error", f"background {b.get('name')}", "no unlock of that name: it can never be obtained")
        folder = os.path.join(mod.dir, "backgrounds")
        if os.path.isdir(folder):
            for f in sorted(os.listdir(folder)):
                mm = re.fullmatch(r"bg_(.+?)(_day|_dusk|_night)?(_high)?\.png", f)
                if mm and mm.group(1) not in names:
                    self.add("UI-08", "info", f"backgrounds/{f}", "file not listed in module.json backgrounds")
        # MOD-12: a default background for every plain egg
        egg_bgs = collections.defaultdict(set)
        for u in mod.unlocks:
            if u.get("type") == "egg" and u.get("name") in names:
                egg_bgs[u.get("version")].add(u.get("name"))
        for m in self.starts():
            if m.get("special"):
                continue
            if not (egg_bgs.get(None) or egg_bgs.get(m.get("version"))):
                self.add("MOD-12", "error", f"egg {m.get('name')} v{m.get('version')}",
                         "hatching grants no background (no egg unlock for its version or null naming a background)")

    # ------------------------------------------------------------------ MOD-13/15
    def unlocks(self):
        mod = self.mod
        dup = [n for n, c in collections.Counter(u.get("name") for u in mod.unlocks).items() if c > 1]
        types = {}
        for u in mod.unlocks:
            types.setdefault(u.get("name"), set()).add(u.get("type"))
        for n in dup:
            if len(types[n]) > 1:
                self.add("MOD-13", "warn", f"unlock {n}", f"repeated with different types {sorted(types[n])}")
        egg_versions = {m.get("version") for m in self.starts()}
        all_names = set(mod.by_name)
        for u in mod.unlocks:
            n, t = u.get("name"), u.get("type")
            label = f"unlock {n} ({t})"
            if t not in ("egg", "adventure", "evolution", "digidex", "battle", "group", "pvp", "versus", "encounter"):
                self.add("MOD-13", "error", label, f"unknown type '{t}'")
            if t not in ("egg", "adventure", "evolution", "digidex", "battle", "group", "pvp", "versus", "encounter"):
                self.add("MOD-08", "error", label, f"type '{t}' is not in the editor's unlock combo")
            if t == "egg" and u.get("version") is not None and u["version"] not in egg_versions:
                self.add("MOD-13", "error", label, f"no egg of version {u['version']}")
            if t == "evolution":
                for x in u.get("to") or []:
                    if x not in all_names:
                        self.add("MOD-13", "error", label, f"'to' names missing monster '{x}'")
            if t == "group":
                for x in u.get("list") or []:
                    if x not in mod.unlock_names:
                        self.add("MOD-13", "error", label, f"group member '{x}' is not an unlock")
            if u.get("unlocks_area") is not None and u["unlocks_area"] not in mod.adventure_areas:
                self.add("MOD-13", "error", label, f"unlocks_area {u['unlocks_area']} has no adventure enemies")
            if t == "digidex" and u.get("amount") and u["amount"] > len({m.get('name') for m in mod.monsters if m.get('stage', 0) > 0}):
                self.add("MOD-13", "error", label, f"needs {u['amount']} Digimon; the module has fewer")
            if t in ("versus", "pvp"):
                self.add("MOD-13", "info", label, "obtainable only through a connection battle")
        for n, reason in sorted(getattr(self, "unlock_why", {}).items()):
            self.add("MOD-13", "error", f"unlock {n}", "not obtainable: " + reason)
        for m in mod.monsters:
            k = m.get("special_key")
            if m.get("special") and k == EVENT_EGG_KEY:
                why = "only a Digitama can be left by an Event" if m.get("stage", 0) != 0 else \
                    getattr(self, "event_egg_why", {}).get((m.get("name"), m.get("version")))
                if why:
                    self.add("MOD-13", "error", f"{m.get('name')} v{m.get('version')}",
                             f"special_key '{k}' (the egg an Event leaves): {why}")
            elif m.get("special") and k and k != "gcell_fragment" and k not in mod.unlock_names:
                self.add("MOD-13", "error", f"{m.get('name')} v{m.get('version')}", f"special_key '{k}' is not an unlock")
            if m.get("special") and not k:
                self.add("MOD-13", "warn", f"{m.get('name')} v{m.get('version')}", "special without a special_key")
            for evo in m.get("evolve") or []:
                if evo.get("unlock") and evo["unlock"] not in mod.unlock_names:
                    self.add("MOD-13", "error", f"{m.get('name')} v{m.get('version')} -> {evo.get('to')}",
                             f"route needs unlock '{evo['unlock']}', which is not a module unlock")

    def references(self):
        mod = self.mod
        items, cur = mod.item_names, {c.get("name") for c in mod.currencies}
        for q in mod.quests:
            if q.get("reward_type") == 0 and q.get("reward_value") and q["reward_value"] not in items:
                self.add("MOD-15", "error", f"quest {q.get('name')}", f"reward item '{q['reward_value']}' not in item.json")
        for e in mod.events:
            if e.get("item") and e["item"] not in items:
                self.add("MOD-15", "error", f"event {e.get('name')}", f"item '{e['item']}' not in item.json")
            for name in e.get("item_pool") or []:
                if name not in items:
                    self.add("MOD-15", "error", f"event {e.get('name')}", f"pool item '{name}' not in item.json")
            if e.get("shop") and e["shop"] not in {s.get("name") for s in mod.shops}:
                self.add("MOD-15", "error", f"event {e.get('name')}", f"shop '{e['shop']}' not in shop.json")
        for r in (mod.connect_points or {}).get("rewards", []) if isinstance(mod.connect_points, dict) else []:
            if r.get("item") and r["item"] not in items:
                self.add("MOD-15", "error", "connect_points", f"reward item '{r['item']}' not in item.json")
        for s in mod.shops:
            if s.get("currency") and s["currency"] not in cur:
                self.add("MOD-15", "error", f"shop {s.get('name')}", f"currency '{s['currency']}' not in shop.json")
            if s.get("unlock") and s["unlock"] not in mod.unlock_names:
                self.add("MOD-15", "error", f"shop {s.get('name')}", f"unlock '{s['unlock']}' is not a module unlock")
            for it in s.get("items") or []:
                if it.get("item") and it["item"] not in items:
                    self.add("MOD-15", "error", f"shop {s.get('name')}", f"item '{it['item']}' not in item.json")
                if it.get("unlock") and it["unlock"] not in mod.unlock_names:
                    self.add("MOD-15", "error", f"shop {s.get('name')}", f"item unlock '{it['unlock']}' is not a module unlock")
        for c in mod.codes:
            if c.get("type") == "pet" and (c.get("pet"), c.get("version")) not in mod.by_key:
                self.add("MOD-15", "error", f"code {c.get('name')}", f"pet {c.get('pet')} v{c.get('version')} does not exist")
            if c.get("type") == "item" and c.get("item") and c["item"] not in items:
                self.add("MOD-15", "error", f"code {c.get('name')}", f"item '{c['item']}' not in item.json")
        # card packs and cards (cards.json) named by enemies, unlocks and shops
        cards = mod.cards if isinstance(mod.cards, dict) else {}
        pack_ids = {p.get("id") for p in cards.get("packs") or []}
        card_ids = {c.get("id") for c in cards.get("cards") or []}
        for p in cards.get("packs") or []:
            for entry in p.get("cards") or []:
                cid = entry.get("id") if isinstance(entry, dict) else entry
                if cid and cid not in card_ids:
                    self.add("MOD-15", "error", f"card pack {p.get('name')}", f"lists card {cid}, not in cards.json")
        refs = [(f"enemy {e.get('name')} a{e.get('area')} r{e.get('round')}", e.get("prize_card_pack"), None)
                for e in mod.enemies]
        refs += [(f"unlock {u.get('name')}", u.get("card_pack"), u.get("card")) for u in mod.unlocks]
        refs += [(f"shop {s.get('name')}", it.get("card_pack"), None)
                 for s in mod.shops for it in s.get("items") or []]
        refs += [(f"shop {s.get('name')} card offer", it.get("card_offer"), None)
                 for s in mod.shops for it in s.get("items") or []]
        # A card offer is priced by its card's rarity (rarity_prices), else
        # at its price: a rarity of its pack with neither is a free card.
        rarity_of = {c.get("id"): c.get("rarity") or "Common" for c in cards.get("cards") or []}
        packs_by_id = {p.get("id"): p for p in cards.get("packs") or []}
        for s in mod.shops:
            for it in s.get("items") or []:
                pack = packs_by_id.get(it.get("card_offer"))
                if not pack:
                    continue
                prices = it.get("rarity_prices") or {}
                rarities = {rarity_of.get(e.get("id") if isinstance(e, dict) else e) for e in pack.get("cards") or []}
                free = sorted(r for r in rarities if r and not prices.get(r) and not it.get("price"))
                if free:
                    self.add("MOD-15", "warn", f"shop {s.get('name')} card offer",
                             f"no price for {', '.join(free)} cards of {pack.get('id')}")
        for label, pack, card in refs:
            if pack and pack not in pack_ids:
                self.add("MOD-15", "error", label, f"card pack {pack} is not in cards.json")
            if card and card not in card_ids:
                self.add("MOD-15", "error", label, f"card {card} is not in cards.json")
        # Songs (module.json's and each temporary evolution's) are names:
        # the module's own music/<name>, else the game's assets/music/<name>.
        def song_names(folder):
            if not os.path.isdir(folder):
                return set()
            return {os.path.splitext(f)[0] for f in os.listdir(folder)
                    if os.path.splitext(f)[1].lower() in (".ogg", ".wav", ".mp3")}
        songs = song_names(os.path.join(mod.dir, "music")) | song_names(os.path.join(ASSETS, "music"))
        where = "the module's music/ or assets/music/"
        for field in ("evolution_music", "evolution_music_jogress", "evolution_music_item"):
            key = mod.meta.get(field)
            if key and key not in songs:
                self.add("MOD-15", "error", f"module.json {field}", f"song '{key}' is not in {where}")
        if mod.meta.get("evolution_music_digimental"):
            self.add("MOD-15", "warn", "module.json evolution_music_digimental",
                     "not read: an armor evolution plays evolution_music_item")
        for m in mod.monsters:
            for t in m.get("temporary-evolution") or []:
                if t.get("music") and t["music"] not in songs:
                    self.add("MOD-15", "error", f"{m.get('name')} v{m.get('version')} > {t.get('to')}",
                             f"temporary evolution song '{t['music']}' is not in {where}")
            # A route's cutscene, and with one chosen its song (a death or
            # DigiSoul DNA route plays its own, whatever it names).
            for e in m.get("evolve") or []:
                label = f"{m.get('name')} v{m.get('version')} > {e.get('to')}"
                group = "jogress" if is_jogress(e) else "item" if e.get("item") else "evolution"
                choice = str(e.get("cutscene") or "")
                chosen = bool(choice) and choice in ROUTE_CUTSCENES[group] and choice != DEFAULT_ROUTE_CUTSCENES[group]
                if choice and choice not in ROUTE_CUTSCENES[group]:
                    offered = ", ".join(sorted(ROUTE_CUTSCENES[group])) or "none yet"
                    self.add("MOD-15", "warn", label,
                             f"cutscene '{choice}' is not one a {group} route offers ({offered}): it plays the default")
                elif choice and not chosen:
                    self.add("MOD-15", "info", label, f"cutscene '{choice}' is the default: leave it out")
                if e.get("music") and not chosen:
                    self.add("MOD-15", "warn", label, f"song '{e['music']}' is played only with a cutscene chosen")
                elif e.get("music") and e["music"] not in songs:
                    self.add("MOD-15", "error", label, f"route song '{e['music']}' is not in {where}")
        folder = os.path.join(mod.dir, "items")
        for i in mod.items:
            sp = (i.get("sprite_name") or "").strip()
            if not sp:
                self.add("MOD-15", "warn", f"item {i.get('name')}", "no sprite_name")
            elif not (os.path.isfile(os.path.join(folder, sp + ".png")) or os.path.isfile(os.path.join(folder, sp))
                      or os.path.isfile(os.path.join(ASSETS, "items", sp + ".png"))):
                self.add("MOD-15", "error", f"item {i.get('name')}", f"sprite items/{sp}.png missing")

    def run(self):
        self.module_art()
        self.devices()
        reach = self.reachability()
        self.routes()
        self.monster_sprites(reach)
        self.metadata(reach)
        self.journeys()
        self.enemies()
        self.backgrounds()
        self.unlocks()
        self.references()
        self.files()
        self.game_version()
        return self.findings

    def game_version(self):
        """MOD-22: module.json's min_game_version can be read, is at least
        the lowest game the content needs (utils.game_version.module_floor),
        and is a game this release is (or it could not load the module)."""
        from utils import game_version as gv
        declared = gv.declared_minimum(self.mod.dir)
        floor, reasons = gv.module_floor(self.mod.dir)
        if declared and gv.parse(declared) is None:
            self.add("MOD-22", "error", "min_game_version", f"{declared!r} cannot be read: write it as 1.1.0")
            return
        if floor and (not declared or gv.parse(declared) < gv.parse(floor)):
            self.add("MOD-22", "error", "min_game_version",
                     f"{declared or 'none'}, but the content needs Omnipet {floor} ({', '.join(reasons)}): "
                     f"an older game would load the module and fail")
        if declared and not gv.satisfies(declared):
            self.add("MOD-22", "error", "min_game_version",
                     f"{declared}, newer than this release ({gv.VERSION}): it would not load the module")
        self.add("MOD-22", "info", "min_game_version",
                 f"{declared or 'none'}; the content needs {floor or 'no minimum'}"
                 + (f" ({', '.join(reasons)})" if reasons else ""))

    def files(self):
        """MOD-18: the folder holds only what the game loads (module_files.py)."""
        from module_files import check_module
        for level, path, reason in check_module(self.mod.dir):
            self.add("MOD-18", level, path, reason)


def audit(name):
    if not os.path.isfile(os.path.join(MODULES, name, "module.json")):
        return [{"module": name, "check": "MOD-00", "severity": "error", "subject": "module.json",
                 "detail": "module folder or module.json missing"}]
    try:
        return Audit(Module(name)).run()
    except Exception as exc:  # a broken file must not hide the other modules
        import traceback
        return [{"module": name, "check": "MOD-00", "severity": "error", "subject": "audit",
                 "detail": f"audit crashed: {exc!r}\n{traceback.format_exc()}"}]


def markdown(findings, modules):
    lines = ["# Module audit", ""]
    checks = sorted({f["check"] for f in findings})
    lines += ["| Module | " + " | ".join(checks) + " |", "|---|" + "---|" * len(checks)]
    for m in modules:
        row = []
        for c in checks:
            e = sum(1 for f in findings if f["module"] == m and f["check"] == c and f["severity"] == "error")
            w = sum(1 for f in findings if f["module"] == m and f["check"] == c and f["severity"] == "warn")
            row.append((f"**{e}**" if e else "") + (f" ({w}w)" if w else "") or "·")
        lines.append(f"| {m} | " + " | ".join(row) + " |")
    lines += ["", "Bold: errors; (Nw): warnings; ·: clean.", ""]
    for m in modules:
        fs = [f for f in findings if f["module"] == m and f["severity"] != "info"]
        info = [f for f in findings if f["module"] == m and f["severity"] == "info"]
        lines += [f"## {m}", ""]
        if not fs:
            lines.append("No errors or warnings.")
        for c in sorted({f["check"] for f in fs}):
            group = [f for f in fs if f["check"] == c]
            lines.append(f"### {c} ({len(group)})")
            lines.append("")
            for f in sorted(group, key=lambda f: (f["severity"], f["subject"])):
                lines.append(f"- {'**E**' if f['severity'] == 'error' else 'W'} {f['subject']}: {f['detail']}")
            lines.append("")
        if info:
            lines.append(f"<details><summary>{len(info)} info</summary>")
            lines.append("")
            lines += [f"- {f['check']} {f['subject']}: {f['detail']}" for f in info]
            lines += ["", "</details>"]
        lines.append("")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modules", nargs="*")
    ap.add_argument("--json")
    ap.add_argument("--md")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    modules = args.modules or NEXT_RELEASE_MODULES
    findings = []
    for m in modules:
        findings += audit(m)
    for m in modules:
        fs = [f for f in findings if f["module"] == m]
        e = sum(f["severity"] == "error" for f in fs)
        w = sum(f["severity"] == "warn" for f in fs)
        by = collections.Counter(f["check"] for f in fs if f["severity"] == "error")
        print(f"{m:6} {e:5} errors {w:5} warnings   " + " ".join(f"{c}:{n}" for c, n in sorted(by.items())))
        if not args.quiet:
            for f in fs:
                if f["severity"] == "error":
                    print(f"         {f['check']} {f['subject']}: {f['detail']}"[:220])
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(findings, fh, indent=1, ensure_ascii=False)
    if args.md:
        with open(args.md, "w", encoding="utf-8") as fh:
            fh.write(markdown(findings, modules))
    sys.exit(1 if any(f["severity"] == "error" for f in findings) else 0)


if __name__ == "__main__":
    main()
