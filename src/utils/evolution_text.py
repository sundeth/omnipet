"""
Evolution routes in the player's words (the Library's evolution tree: A on a
Digimon opens what it takes to become it).

    routes_into(monsters, name)   the routes that lead to *name*: (source record, route)
    route_kind(evo)               "", "JOGRESS", "ITEM", "ON DEATH", "AT ONCE"
    route_lines(evo, source, module, target)   [(label, value), ...]

Only what a route asks for is written: a criterion a route does not carry is
not asked. Ranges are [min, max], 999999 meaning no upper end. The words follow
CLAUDE.md's terminology (Attribute, Evolution Stage, DigiSoul "given most").
"""
from utils import evolution_rules, jogress_utils

OPEN = 99999          # an upper end at or past this is no upper end

ATTRIBUTES = {"Va": "Vaccine", "Da": "Data", "Vi": "Virus", "Fr": "Free", "": "Free"}
STAGES = {0: "Digitama", 1: "Baby I", 2: "Baby II", 3: "Child", 4: "Adult", 5: "Perfect", 6: "Ultimate",
          7: "Super Ultimate"}

#: Range criteria, in the order they are written: key, label, unit
RANGES = (
    ("mistakes", "Care Mistakes", ""),
    ("life_mistakes", "Mistakes in life", ""),
    ("discipline_mistakes", "Scoldings missed", ""),
    ("condition_hearts", "Condition Hearts", ""),
    ("training", "Training", ""),
    ("overfeed", "Overfeed", ""),
    ("sleep_disturbances", "Sleep Disturbed", ""),
    ("weight", "Weight", ""),
    ("level", "Level", ""),
    ("battles", "Battles", ""),
    ("win_count", "Wins", ""),
    ("win_ratio", "Win Ratio", "%"),
    ("total_battles", "Battles in life", ""),
    ("total_win_ratio", "Win Ratio in life", "%"),
    ("pvp", "Versus battles", ""),
    ("trophies", "Trophies", ""),
    ("vital_values", "Vital Values", ""),
    ("reliability", "Reliability", ""),
    ("event_communication", "Event Comm.", ""),
    ("quests_completed", "Quests", ""),
    ("gcells", "G-Cells", ""),
    ("blue_gcells", "Blue G-Cells", ""),
    ("yellow_gcells", "Yellow G-Cells", ""),
    ("red_gcells", "Red G-Cells", ""),
    ("gcell_level", "G-Cell Level", ""),
    ("poops", "Poop on screen", ""),
    ("virus", "Virus", ""),
)


def span(bounds, unit=""):
    """[min, max] as "3", "0-3" or "16+"."""
    try:
        low, high = int(bounds[0]), int(bounds[1])
    except (TypeError, ValueError, IndexError):
        return str(bounds)
    if high >= OPEN:
        return f"{low}+{unit}"
    if low == high:
        return f"{low}{unit}"
    return f"{low}-{high}{unit}"


def minutes_text(minutes):
    """Minutes as "45m", "12h", "36h 30m" or "10d"."""
    minutes = int(minutes or 0)
    if minutes < 60:
        return f"{minutes}m"
    hours, rest = divmod(minutes, 60)
    if hours >= 96 and hours % 24 == 0 and not rest:
        return f"{hours // 24}d"
    return f"{hours}h {rest}m" if rest else f"{hours}h"


def minutes_span(bounds):
    try:
        low, high = int(bounds[0]), int(bounds[1])
    except (TypeError, ValueError, IndexError):
        return str(bounds)
    if high >= OPEN:
        return minutes_text(low) + "+"
    if low == high:
        return minutes_text(low)
    return f"{minutes_text(low)}-{minutes_text(high)}"


def stage_name(stage):
    return STAGES.get(stage, f"Stage {stage}")


def attribute_name(attribute):
    return ATTRIBUTES.get(attribute, str(attribute))


def routes_into(monsters, name):
    """The routes of *monsters* (one version's records) that lead to *name*,
    in their order: [(source record, route)]."""
    found = []
    for record in monsters:
        for evo in record.get("evolve") or ():
            if evo.get("to") == name:
                found.append((record, jogress_utils.normalize_item_route(jogress_utils.normalize_evolution(evo))))
    return found


def route_kind(evo):
    if jogress_utils.is_jogress(evo):
        return "JOGRESS"
    if "item" in evo:
        return "ITEM"
    if evolution_rules.is_death_route(evo):
        return "ON DEATH"
    if evolution_rules.is_immediate_route(evo):
        return "AT ONCE"
    return ""


def unlock_label(module, name):
    for unlock in getattr(module, "unlocks", None) or ():
        if unlock.get("name") == name:
            return unlock.get("label") or name
    return name


def diet_foods(module, group):
    """The foods of diet *group* in the player's words: the module's items of
    that group, and the standard Food where the module counts it there."""
    names = [item.name for item in getattr(module, "items", None) or ()
             if int(getattr(item, "diet_group", 0) or 0) == group]
    if int(getattr(module, "diet_food_group", 0) or 0) == group:
        names.append("Food")
    return "/".join(names) if names else f"group {group}"


def _diet_lines(evo, module):
    for key, label in (("diet", "Diet"), ("total_diet", "Diet in life")):
        for pair in evo.get(key) or ():
            try:
                group, percent = int(pair[0]), int(pair[1])
            except (TypeError, ValueError, IndexError):
                continue
            yield label, f"{diet_foods(module, group)} {percent}%+"


def _jogress(evo, name_of=None):
    if evo.get("jogress_attribute") is not None:
        words = attribute_name(evo["jogress_attribute"])
        if evo.get("jogress_stage") is not None:
            words += " " + stage_name(evo["jogress_stage"])
        return words
    name = str(evo.get("jogress_name") or "?")
    if evo.get("jogress_prefix"):
        return name + "..."
    if name_of is not None:
        name = name_of(name)
    if evo.get("jogress_version") is not None:
        name += f" Ver.{evo['jogress_version']}"
    return name


def route_lines(evo, source=None, module=None, target=None, name_of=None):
    """What *evo* asks for: [(label, value)]. *source* is the record the
    route leaves (its evolution time), *target* the one it reaches (a special
    form's unlock), *name_of* what a partner's name is shown as (a Digimon not
    met yet)."""
    lines = []
    kind = route_kind(evo)
    if kind == "JOGRESS":
        lines.append(("With", _jogress(evo, name_of)))
        if evo.get("jogress") == jogress_utils.DUAL:
            lines.append(("Both evolve", ""))
    elif kind == "ITEM":
        amount = evo.get("item_amount")
        lines.append(("Item", str(evo["item"]) + (f" x{amount}" if amount and int(amount) > 1 else "")))
    elif kind == "ON DEATH":
        lines.append(("When it dies", f"{int(evo['at_death'])}%"))
    elif kind == "" and source is not None and source.get("time"):
        lines.append(("Time", minutes_text(source["time"])))

    if evo.get("defeat_tag"):
        amount = evo.get("defeat_tag_amount") or [1, evolution_rules.UNBOUNDED]
        lines.append((f"Defeat {evo['defeat_tag']}", span(amount)))
    for key, label, unit in RANGES:
        if key in evo:
            lines.append((label, span(evo[key], unit)))
    for stage in range(5, 10):
        if f"stage-{stage}" in evo:
            lines.append((f"{stage_name(stage)} beaten", span(evo[f"stage-{stage}"])))
    if "form_minutes" in evo:
        lines.append(("Time in form", minutes_span(evo["form_minutes"])))
    lines.extend(_diet_lines(evo, module))
    if evo.get("digisoul_dna"):
        label = "DigiSoul given last" if evo.get("digisoul_latest") else "DigiSoul given most"
        lines.append((label, ", ".join(str(t) for t in evo["digisoul_dna"])))
    if evo.get("gcell_hatch"):
        lines.append(("G-Cell fragment", ""))
    if evo.get("special_encounter") is not None:
        lines.append(("Special battle", "won" if evo["special_encounter"] else "not won"))
    if evo.get("area") is not None:
        lines.append(("Area cleared", str(evo["area"])))
    if "time_range" in evo:
        try:
            lines.append(("Hour", f"{evo['time_range'][0].strip()}-{evo['time_range'][1].strip()}"))
        except (AttributeError, IndexError, TypeError):
            pass
    if evo.get("unlock"):
        lines.append(("Unlock", unlock_label(module, evo["unlock"])))
    if target is not None and target.get("special") and target.get("special_key"):
        lines.append(("Unlock", unlock_label(module, target["special_key"])))
    try:
        chance = int(evo.get("chance", -1))
    except (TypeError, ValueError):
        chance = -1
    if 0 <= chance < 100:
        lines.append(("Chance", f"{chance}%"))
    if evo.get("confirm"):
        lines.append(("You are asked first", ""))
    return lines
