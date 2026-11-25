"""Experience toward the next level, as a fraction 0.0-1.0 (the Status
board's EXP bar, ui.status_fields).

The 1.0 ExperienceBar component that drew it (and loaded
assets/ui/status/experience_bar.png) was never built after the Status rework
and was removed on 2026-11-24; only its arithmetic remains.
"""
from core import constants


def experience_progress(current_exp, pet_level, pet_stage):
    """How far *current_exp* is toward the next level: 0.0 for an egg, 1.0
    at level 10 or past the last level in constants.EXPERIENCE_LEVEL."""
    if pet_stage == 0:
        return 0.0
    if pet_level >= 10:
        return 1.0
    next_level_exp = constants.EXPERIENCE_LEVEL.get(pet_level + 1)
    if not next_level_exp:
        return 1.0
    return max(0.0, min(1.0, current_exp / next_level_exp))
