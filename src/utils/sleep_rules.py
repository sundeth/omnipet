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

SLEEPS_ON_DEFAULT = "Sleeps On"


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
    """Whether the bedtime call waits now (see above). The lights off
    answer it; a Digimon the lights woke on a device where that is no
    mistake ("Wakes", the DM20) calls no more that night."""
    if getattr(pet, "lights_off", False) or getattr(pet, "frozen", False):
        return True
    if getattr(module, "sleep_rule", None) == "Auto":
        return True
    if (getattr(pet, "lights_on_tonight", False)
            and getattr(module, "lights_on_asleep", SLEEPS_ON_DEFAULT) == "Wakes"):
        return True
    if not getattr(module, "care_bedtime_lights", False):
        return False
    return bool(getattr(pet, "lights_on_tonight", False)) or (getattr(pet, "back_to_sleep", 0) or 0) > 0


def sleeps_in_the_dark(module):
    """Whether a woken pet whose back-to-sleep time runs out goes to sleep
    by itself (the default) rather than calling for the lights."""
    return not getattr(module, "care_bedtime_lights", False)


# --------------------------------------------------------------------------
# The lights (utilities/claude/docs/sleep-lights-plan.md; owner 2026-11-19/20)
# --------------------------------------------------------------------------
#
# Every device: the Digimon's bedtime comes from its form, it sleeps by
# itself, and at the wake time it wakes and its lights come on by themselves.
# The player switches the light, a light a Digimon (each is its own device's
# screen); the light never decides the bedtime. Three module fields say what
# the light does:
#
# `sleep_rule`: "Falls Asleep" (DMC family, the iC, the Mini: asleep at
#   bedtime, the call asks for the lights) or "Lights Off" (DM20, DMX, the
#   Pendulums from the Zero: tired at bedtime, lights off puts it to sleep).
#   Either way a call left unanswered is one care mistake and the Digimon
#   then sleeps in the light (owner, 2026-11-19). "Auto" (the Vital
#   Bracelets): asleep at its time, no call, no light to switch.
# `lights_off_awake`: lights off while the Digimon is awake outside its
#   bedtime: "Dark" (the screen dark, the Digimon awake: the iC, PEN), "Nap"
#   (asleep for `lights_nap_minutes`, longer if the nap runs into its bedtime:
#   the DM20's 3 hours) or "Freeze" (Cold Mode in place until the lights come
#   on: DMX, PENZ, PEN20, DMVR).
# `lights_on_asleep`: lights on while it sleeps: "Sleeps On" (the DMC family,
#   the iC, the Mini), "Wakes" (no mistake: DM20, DMX, the Pendulums from the
#   Zero) or "Disturbs" (a sleep disturbance: PENC, PENGZ, DMXW, D-3).

FALLS_ASLEEP, LIGHTS_OFF, AUTO = "Falls Asleep", "Lights Off", "Auto"
SLEEP_RULES = (FALLS_ASLEEP, LIGHTS_OFF, AUTO)
DARK, NAP, FREEZE = "Dark", "Nap", "Freeze"
OFF_AWAKE = (DARK, NAP, FREEZE)
SLEEPS_ON, WAKES, DISTURBS = "Sleeps On", "Wakes", "Disturbs"
ON_ASLEEP = (SLEEPS_ON, WAKES, DISTURBS)

# What a switch does to a Digimon (outcome()):
NONE = "none"          # nothing: no lights, already that way, an egg or dead
SLEEP = "sleep"        # asleep now, or asleep on in the dark
NAPS = "nap"           # a nap of lights_nap_minutes
FREEZES = "freeze"     # Cold Mode
STAYS_DARK = "dark"    # awake in the dark
THAWS = "thaw"         # out of the freezer
SLEEPS_LIT = "sleep_on"  # asleep on, the light on
WAKES_UP = "wake"      # wakes, no mistake
DISTURBED = "disturb"  # wakes: a sleep disturbance
LIT = "light"          # awake, the light on again


def _choice(value, allowed, default):
    return value if value in allowed else default


def rule(module):
    return _choice(getattr(module, "sleep_rule", FALLS_ASLEEP), SLEEP_RULES, FALLS_ASLEEP)


def off_awake(module):
    return _choice(getattr(module, "lights_off_awake", DARK), OFF_AWAKE, DARK)


def on_asleep(module):
    return _choice(getattr(module, "lights_on_asleep", SLEEPS_ON), ON_ASLEEP, SLEEPS_ON)


def nap_minutes(module):
    return max(1, int(getattr(module, "lights_nap_minutes", 180) or 180))


def has_lights(module):
    """Whether the device has a light to switch (the VB family has none)."""
    return rule(module) != AUTO


def lights_off(pet):
    return bool(getattr(pet, "lights_off", False))


def frozen(pet):
    return bool(getattr(pet, "frozen", False))


def bedtime_state(pet, module):
    """The state an awake Digimon takes when its bedtime is on: "nap"
    (the VB family; its lights already off: no call), "tired" (asleep in
    the light, calling: drawn with its nap frames) or None (woken a moment
    ago, `back_to_sleep`, it stays awake until that runs out)."""
    if (getattr(pet, "back_to_sleep", 0) or 0) > 0:
        return None
    if rule(module) == AUTO or lights_off(pet):
        return "nap"
    return "tired"


def outcome(pet, module, off, in_window):
    """What switching *pet*'s light off (*off*) or on would do, one of the
    constants above, without doing it (the Sleep scene shows it first)."""
    state = getattr(pet, "state", "idle")
    if (not has_lights(module) or state in ("dead", "dying")
            or int(getattr(pet, "stage", 0) or 0) <= 0):
        return NONE
    if off:
        if lights_off(pet) or frozen(pet):
            return NONE
        if state == "nap" or in_window:
            return SLEEP
        return {DARK: STAYS_DARK, NAP: NAPS, FREEZE: FREEZES}[off_awake(module)]
    if not lights_off(pet) and not frozen(pet):
        return NONE
    if frozen(pet):
        return THAWS
    if state == "nap":
        return {SLEEPS_ON: SLEEPS_LIT, WAKES: WAKES_UP, DISTURBS: DISTURBED}[on_asleep(module)]
    return LIT
