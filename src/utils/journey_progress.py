"""
Adventure progress per journey (utilities/claude/docs/journeys.md).

`game_globals.battle_area` / `battle_round` keep, under "<module>/<journey
id>", the furthest area reached in that journey and the round reached in it.
The 1.0 per-module keys are left unread: progress started over with the
journeys (owner, 2026-10-27).
"""
from core import game_globals


def position(journey):
    """(area, round) the journey's progress stands at: its first area and
    round when there is none yet or the saved one no longer exists."""
    key = journey.key
    area = game_globals.battle_area.get(key)
    rnd = game_globals.battle_round.get(key, 1)
    if area is None or journey.round_at(area, rnd) is None:
        area = journey.first_area()
        first = journey.area_at(area) if area is not None else None
        rnd = first.rounds[0].round if first and first.rounds else 1
    # A feeding stop is passed on the way, never fought: the round after it.
    while journey.round_at(area, rnd) is not None and journey.round_at(area, rnd).feeding:
        later = journey.next_round(area, rnd)
        if later is None:
            break
        rnd = later
    return area, rnd


def area(journey):
    return position(journey)[0]


def round_(journey):
    return position(journey)[1]


def set_position(journey, area_, round_number):
    game_globals.battle_area[journey.key] = area_
    game_globals.battle_round[journey.key] = round_number


def set_round(journey, round_number):
    game_globals.battle_area.setdefault(journey.key, position(journey)[0])
    game_globals.battle_round[journey.key] = round_number


def _order(journey, area_):
    """*area_*'s place in the journey (areas are in the journey's order)."""
    numbers = journey.area_numbers()
    return numbers.index(area_) if area_ in numbers else -1


def reach_area(journey, area_):
    """Progress moves into *area_* when it is further than the saved area
    (the round starts over there)."""
    current = position(journey)[0]
    if current is None or _order(journey, area_) > _order(journey, current):
        first = journey.area_at(area_)
        set_position(journey, area_, first.rounds[0].round if first and first.rounds else 1)


def is_furthest(journey, area_):
    """Whether *area_* is the furthest area reached (or further)."""
    return _order(journey, area_) >= _order(journey, position(journey)[0])


def preferred(module, pets):
    """The adventure journey a party would enter first: the one the first
    party pet of *module* belongs to (its device's), else the first."""
    from models.journey import device_journeys
    journeys = module.available_adventure_journeys()
    for pet in pets or []:
        if getattr(pet, "module", None) != module.name:
            continue
        listed = device_journeys(module.devices, getattr(pet, "device_version", None))
        for journey in journeys:
            if listed and journey.id in listed:
                return journey
    return journeys[0] if journeys else None
