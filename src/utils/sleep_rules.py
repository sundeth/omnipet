"""
Late waking, shared by the game (GamePet) and the Android offline copy
(services.android_pet_rules.AndroidPetRules).

The Digimon Mini (nhoko; owner, 2026-10-31): every Digimon wakes at 8:00,
but each bedtime call left unanswered and each sleep disturbance moves its
wake time an hour later, to 14:00 at most, and each bedtime call answered in
time moves it an hour back. The module's ``care_wake_delay_max`` is that most
(6 on the Mini) and 0 switches it off. The delay is the pet's
(``wake_delay``, hours) and outlives an evolution, since the wake time is the
same for every form. A global wake time set by the player is kept as set.
"""

from datetime import datetime, timedelta


def delay_max(module):
    return max(0, int(getattr(module, "care_wake_delay_max", 0) or 0))


def wakes(pet):
    """The pet's wake time as "HH:MM": its form's ``wakes`` moved by its
    delay. Empty or unreadable times are returned as they are."""
    base = getattr(pet, "wakes", None)
    hours = int(getattr(pet, "wake_delay", 0) or 0)
    if not base or hours <= 0:
        return base
    try:
        moved = datetime.strptime(base.strip(), "%H:%M") + timedelta(hours=hours)
    except ValueError:
        return base
    return moved.strftime("%H:%M")


def later(pet, module):
    """A bedtime call ignored or a disturbance: an hour later, up to the most."""
    most = delay_max(module)
    if most:
        pet.wake_delay = min(most, int(getattr(pet, "wake_delay", 0) or 0) + 1)


def earlier(pet):
    """A bedtime call answered in time: an hour back."""
    pet.wake_delay = max(0, int(getattr(pet, "wake_delay", 0) or 0) - 1)


# --------------------------------------------------------------------------
# The bedtime call with the Digimon Mini's lights
# --------------------------------------------------------------------------
#
# `care_bedtime_lights` (File Island, owner 2026-10-31): a Digimon woken by
# training or battle is awake 9-10 minutes (`care_back_to_sleep_time`), makes
# no bedtime call meanwhile, then dozes off with the lights on and calls for
# them again (a care mistake if they stay on); one the player lights up again
# on purpose makes no call the rest of that night ("Turning the lights off and
# on again, then leaving them on" is not a care mistake). Without it, a woken
# pet calls at once and goes back to sleep in the dark when its time runs out.

def call_held(pet, module):
    """Whether the bedtime call waits now (see above)."""
    if not getattr(module, "care_bedtime_lights", False):
        return False
    return bool(getattr(pet, "lights_on_tonight", False)) or (getattr(pet, "back_to_sleep", 0) or 0) > 0


def sleeps_in_the_dark(module):
    """Whether a woken pet whose back-to-sleep time runs out goes to sleep
    by itself (the default) rather than calling for the lights."""
    return not getattr(module, "care_bedtime_lights", False)
