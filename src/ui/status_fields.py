"""
The Status scene's fields (UI rework 3.0): what a Digimon shows, read the way
the game's components read it, by
its module's visible_stats, and sorted into the approved layout's columns.

    sheet(pet)    who it is and its rows: care, battle, record
    columns(s)    the body's three columns: the main stats, the battle, the rest

A row is a dict: ``key``, ``label``, ``kind`` (hearts, cond, gauge, gcells,
dp, exp, family, num, time, shadow), ``desc`` (the description bar's line),
``more`` (the longer one A gives) and what its kind draws. Neither gives a
value (owner, 2026-11-24: "The description texts shouldn't show any number,
but short descriptions of the visible stats"): the values are on screen.
No pygame drawing here, except the coming form's silhouette
(``evolution_silhouette``).
"""

import pygame

from core import runtime_globals  # noqa: F401 (first: it and asset_utils import each other)
from core import constants, pet_stats
from ui import pixel_art
from ui.components.digisoul_icon import normalize_digisoul
from ui.components.experience_bar import experience_progress
from utils import connect_points
from utils.module_utils import get_module
from utils.power_display import power_display

#: Evolution Stages as this scene writes them (owner's terms; the constants
#: keep the old names for the scenes not reworked yet)
STAGE_WORDS = ("Egg", "Baby I", "Baby II", "Child", "Adult", "Perfect", "Ultimate", "Super Ultimate",
               "Super Ultimate+")
ATTRIBUTES = {"Va": "Vaccine", "Da": "Data", "Vi": "Virus", "": "Free"}
#: A flag's attribute on the pet, its sprite (Status_<name>) and its line
FLAGS = (("edited", "Edited", "Edited: changed by hand"), ("special", "Special", "Special Digimon"),
         ("shiny", "Shiny", "Shiny: its colours are rare"), ("shook", "Shook", "Shook: it was shaken"),
         ("traited", "Traited", "Traited: it hatched with traits"),
         ("gcell_fragment", "GCellFragment", "Hatched from a G-Cell fragment"))
#: The column order of the main stats and the battle (the rest: record order)
MAIN = ("hunger", "strength", "rel", "effort", "gcells", "cond", "level", "exp", "soul")
FIGHT = ("power", "battles", "winrate", "total", "dp", "cp")

HUNGER_TOOLTIP = "Hunger - basic need stat, keep your pet well fed to avoid penalties"


def hunger_tooltip(visible_stats, hunger, stomach):
    """The hunger meter's tooltip. With "Stomach" in visible_stats it gives
    the fill as current/max: four hearts stop at 4 while a stomach holds up
    to 15 (the iC, whose battles spend hearts from all of it)."""
    if "Stomach" in visible_stats and stomach > 0:
        return f"Hunger {int(hunger)}/{int(stomach)} - how full the stomach is; keep your pet well fed"
    return HUNGER_TOOLTIP


def connect_points_slot(visible_stats):
    """Where the Connect Points meter goes: "left", the row below
    Reliability (Effort's, which the iC leaves free), or "right", the top of
    the right column when Effort or G-Cells take that row and no DP bar
    takes this one (DW1). None when both are taken."""
    if "Effort" not in visible_stats and "G-Cells" not in visible_stats:
        return "left"
    if "DP" not in visible_stats:
        return "right"
    return None


def connect_points_tooltip(points, cap, battles=("connection",)):
    where = ("every adventure battle and every battle with another device or pet"
             if "adventure" in battles else "every battle with another device or pet")
    return (f"Connect Points {int(points)}/{int(cap)} - earned in {where}; "
            "a full meter gives an item")


def digisoul_below_flags_available(visible_stats, use_condition_hearts=False):
    """Whether the right-column row immediately below flags is unused."""
    if any(stat in visible_stats for stat in (
            "Level", "Experience", "Trophies", "Vital Values")):
        return False
    if (use_condition_hearts
            and "Mistakes/Condition Hearts" in visible_stats):
        return False
    return True


#: Silhouettes already made, by (module, form, sprite preferences), None for
#: a form without art: the Status scene asks on every pet it shows, and a
#: form's sprites come out of its zip, which is slow on the Pi Zero 2W.
_SILHOUETTES = {}


def evolution_silhouette(pet):
    """The form *pet* would evolve into now (`GamePet.preview_evolution`,
    a route's % chance counted as certain), as its IDLE1 frame blacked out,
    at the art's own size. None when no route matches or it has no sprite.
    Each form's silhouette is made once (`_SILHOUETTES`)."""
    try:
        target = pet.preview_evolution()
    except Exception as exc:
        runtime_globals.game_console.log(f"[Status] evolution preview failed: {exc}")
        return None
    if not target:
        return None
    from core import game_globals
    cfg = getattr(game_globals, "configuration", None)
    key = (pet.module, target.get("name"),
           getattr(cfg, "sprite_resolution_preference", 0),
           getattr(cfg, "enable_old_sprites", False))
    if key in _SILHOUETTES:
        return _SILHOUETTES[key]
    from utils.module_utils import get_module
    from utils.sprite_utils import load_pet_sprites
    from models.animation import PetFrame
    module = get_module(pet.module)
    frames = load_pet_sprites(
        target["name"], module.folder_path, getattr(module, "name_format", "$_dmc"),
        primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
        secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"))
    frame = frames.get(PetFrame.IDLE1.value)
    shadow = None
    if frame is not None:
        shadow = frame.copy()
        # Every pixel black, its transparency kept.
        shadow.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MIN)
    _SILHOUETTES[key] = shadow
    return shadow


def evolution_time_left(pet):
    """The time before *pet* can evolve as HH:MM, "00:00" when it is due, ""
    with no timed route. Read from its evolution clock, ``_evol_minutes``:
    the one evolution reads, which also catches up offline."""
    minutes = getattr(pet, "time", None)
    if not isinstance(minutes, (int, float)) or minutes < 0 or not getattr(pet, "evolve", False):
        return ""
    remaining = int((minutes - getattr(pet, "_evol_minutes", 0)) * 60)
    if remaining <= 0:
        return "00:00"
    return f"{remaining // 3600:02d}:{(remaining % 3600) // 60:02d}"


def row(key, label, kind, desc, more=None, **data):
    return dict(key=key, label=label, kind=kind, desc=desc, more=more or desc, **data)


def stage_word(stage):
    try:
        stage = int(stage)
    except (TypeError, ValueError):
        return str(stage)
    return STAGE_WORDS[stage] if 0 <= stage < len(STAGE_WORDS) else str(stage)


def _care(pet, module, stats):
    fixed = getattr(module, "care_fixed_4_hearts", True) if module else True
    stomach = getattr(pet, "stomach", 4)
    care = []
    if "Age" in stats:
        care.append(row("age", "Age", "num", "Age: days alive", text=f"{pet.age}d",
                        more="Age: the days it has been alive"))
    if "Weight" in stats:
        care.append(row("weight", "Weight", "num", "Weight: its data", text=f"{pet.weight}g",
                        more="Weight: the data in its program; food raises it, training lowers it"))
    meter = pet_stats.heart_meter("hunger", pet.hunger, stomach, stats, fixed_four=fixed)
    if meter:
        layered = "Stomach" in stats and stomach > 0
        full = f"{int(pet.hunger)}/{int(stomach)}" if layered else None
        more = ("Hunger: how full its stomach is; past the last heart they fill again, yellow, then blue"
                if layered else "Hunger: keep it fed; empty hearts mean it is hungry")
        care.append(row("hunger", "Hunger", "hearts", "Hunger: how full it is", more, meter=meter, text=full,
                        layered=layered))
    meter = pet_stats.heart_meter("strength", pet.strength, stomach, stats, fixed_four=fixed,
                                  strength_max=getattr(module, "strength_max", 0) if module else 0)
    if meter:
        care.append(row("strength", "Strength", "hearts", "Strength: keep it full",
                        "Strength: filled by training and items; full hearts help it in battle", meter=meter))
    elif "Reliability" in stats:
        value = int(getattr(pet, "reliability", constants.RELIABILITY_MIN) or 0)
        care.append(row("rel", "Reliability", "gauge", "Reliability: its trust in you",
                        "Reliability: the trust between you; training raises it", value=value,
                        lo=constants.RELIABILITY_MIN,
                        hi=constants.RELIABILITY_MAX))
    if "G-Cells" in stats and "Effort" not in stats:
        care.append(row("gcells", "G-Cells", "gcells", "G-Cells: what its evolution asks",
                        "G-Cells: an evolution requirement"))
    elif "Effort" in stats:
        meter = pet_stats.heart_meter("effort", pet.effort, stomach, stats)
        care.append(row("effort", "Effort", "hearts", "Effort: from training",
                        "Effort: earned by training; it can raise Power", meter=meter))
    if "DP" in stats:
        care.append(row("dp", "DP", "dp", "DP: energy for battles", "DP: from sleep and items; battles use it"))
    block = connect_points.settings(module) if module else {}
    if connect_points.shows_meter(block):
        cap = int(block["cap"])
        points = max(0, min(cap, int(getattr(pet, "connect_points", 0) or 0)))
        where = ("every adventure battle and every battle with another device or pet"
                 if "adventure" in connect_points.battles(block) else "every battle with another device or pet")
        care.append(row("cp", "Connect Points", "gauge", "Connect Points: from battles",
                        f"Connect Points: earned in {where}; a full meter gives an item",
                        value=points, lo=0, hi=cap))
    if getattr(module, "use_condition_hearts", False) and "Mistakes/Condition Hearts" in stats:
        value = int(getattr(pet, "condition_hearts", 0) or 0)
        top = max(1, min(4, int(getattr(pet, "condition_hearts_max", 4) or 4)))
        care.append(row("cond", "Condition", "cond", "Condition: how well it is cared for",
                        "Condition hearts: how well it is cared for", value=value, hi=top))
    return care


def _battle(pet, stats):
    battle = []
    if "Power" in stats:
        power, color = power_display(pet)
        star = int(getattr(pet, "star", 0) or 0)
        battle.append(row("power", "Power", "num", "Power: its battle strength",
                          "Power: the higher, the more often its attacks hit", text=power, color=tuple(color[:3]),
                          star=star))
    if "Level" in stats:
        battle.append(row("level", "Level", "num", "Level: rises with experience", text=str(pet.level)))
    if "Experience" in stats:
        battle.append(row("exp", "Experience", "exp", "Experience: toward the next level",
                          progress=experience_progress(pet.experience, pet.level, pet.stage)))
    for key, label, attr, line in (("trophies", "Trophies", "trophies", "Trophies: earned by this Digimon"),
                                   ("vital", "Vital Values", "vital_values", "Vital Values: gathered by this Digimon")):
        if label in stats:
            value = int(getattr(pet, attr, 0) or 0)
            battle.append(row(key, label, "num", line, line, text=str(value)))
    if "Battles" in stats:
        battle.append(row("battles", "Battles", "num", "Battles: fought in this form",
                          "Battles: fought in this form", text=str(pet.battles)))
    if "Win Rate" in stats:
        rate = (pet.win * 100) // pet.battles if pet.battles > 0 else 0
        battle.append(row("winrate", "Win Rate", "num", "Win Rate: battles won in this form",
                          "Win Rate: battles won in this form", text=f"{rate}%"))
    if "Total Win Rate" in stats:
        rate = (pet.totalWin * 100) // pet.totalBattles if pet.totalBattles > 0 else 0
        battle.append(row("total", "Total Win Rate", "num", "Total Win Rate: in its whole life",
                          "Total Win Rate: battles won in its whole life", text=f"{rate}%"))
    return battle


def _record(pet, module, stats, shadow):
    """The old carousel's boxes, in its order."""
    record = []

    def count(key, label, attr, desc, more=None):
        value = int(getattr(pet, attr, 0) or 0)
        record.append(row(key, label, "num", f"{label}: {desc}", more, text=str(value)))

    if "Mistakes/Condition Hearts" in stats and not getattr(module, "use_condition_hearts", False):
        count("mistakes", "Mistakes", "mistakes", "care mistakes in this form")
    if "Sleep Disturbances" in stats:
        count("disturb", "Sleep Disturbances", "sleep_disturbances", "woken while asleep",
              "Sleep Disturbances: the times it was woken while asleep")
    if "Overfeed" in stats:
        count("overfeed", "Overfeed", "overfeed", "fed past full", "Overfeed: the times it was fed past full")
    if "Injuries" in stats:
        count("injuries", "Injuries", "injury_total", "in this form", "Injuries: the times it was hurt in this form")
    if "Sicknesses" in stats:
        count("sick", "Sicknesses", "sick_total", "in this form", "Sicknesses: the times it fell sick in this form")
    if "Virus" in stats:
        count("virus", "Virus", "virus", "too much turns it bad")
    if "Evolution Timer" in stats:
        left = evolution_time_left(pet)
        record.append(row("evo", "Evolution Timer", "time",
                          "Evolution Timer: time left to evolve" if left else "Evolution Timer: no evolution due",
                          "Time left before it can evolve", text=left or "--:--"))
    if "Next Evolution" in stats:
        record.append(row("next", "Next Evolution", "shadow",
                          "Next Evolution: its shape" if shadow is not None else "Next Evolution: no route met",
                          "The shape of the form it is heading for", shadow=shadow))
    for key, label, attr, desc in (("sleeps", "Sleeps", "sleeps", "its bedtime"),
                                   ("wakes", "Wakes", "wakes", "its wake-up time"),
                                   ("poop", "Poop Time", "poop_timer", "time to its next poop"),
                                   ("feed", "Feed Time", "hunger_loss", "time until it gets hungry")):
        if label in stats:
            value = getattr(pet, attr, "00:00")
            value = "" if value is None else str(value)
            record.append(row(key, label, "time", f"{label}: {desc}", text=value))
    return record


def silhouette(pet):
    """The coming form's shape at its own pixels, or None (Next Evolution:
    it runs the evolution check, so the scene asks only when it must)."""
    module = get_module(pet.module)
    if not module or "Next Evolution" not in (module.visible_stats or ()):
        return None
    shadow = evolution_silhouette(pet)
    return pixel_art.native_pixels(shadow) if shadow is not None else None


def sheet(pet, shadow=None):
    """Everything the old scene shows for *pet* (*shadow*: its `silhouette`)."""
    module = get_module(pet.module)
    stats = list(module.visible_stats) if module else []
    attr = getattr(pet, "attribute", "") or ""
    flags = [(sprite, line) for key, sprite, line in FLAGS if getattr(pet, key, False)]
    family = ""
    if any(str(stat).casefold() == "digisoul" for stat in stats):
        family = normalize_digisoul(getattr(pet, "digisoul", ""))
    care, battle = _care(pet, module, stats), _battle(pet, stats)
    if family:
        care.append(row("soul", "Field", "family", "Field: the family it belongs to",
                        f"It belongs to the {family} Field",
                        family=family, text=family))
    return dict(name=pet.name, stage=stage_word(pet.stage), attr=attr, attr_word=ATTRIBUTES.get(attr, attr),
                attr_color=tuple(constants.ATTR_COLORS.get(attr, (171, 71, 188))[:3]), module=pet.module,
                version=pet.version, flags=flags, family=family, care=care, battle=battle,
                record=_record(pet, module, stats, shadow))


def columns(s):
    """The body's columns: main stats, battle, everything else."""
    by_key = {r["key"]: r for r in s["care"] + s["battle"]}
    main = [by_key[k] for k in MAIN if k in by_key]
    fight = [by_key[k] for k in FIGHT if k in by_key]
    rest = [by_key[k] for k in ("trophies", "vital") if k in by_key] + s["record"]
    return main, fight, rest


def signature(s):
    """What the picture of a sheet depends on, to see when it changed."""
    rows = s["care"] + s["battle"] + s["record"]
    return (s["name"], s["stage"], s["attr"], tuple(s["flags"]), tuple((r["key"], r["desc"]) for r in rows),
            tuple(r.get("progress") for r in rows if r["kind"] == "exp"))
