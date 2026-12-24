"""
The Digimon Twin's item scenes: what its screen shows when its Digimon gets
the Bomb or the Banana. The same scene plays in an Event (a Random Feed:
scenes.battle_views.event_communication_view) and when the item is fed from
the inventory (ui.item_use_anim, on the main screen). Owner, 2026-12-04, of
the Banana: "it plays the same animation in the event itself and feeding it
too"; of the Bomb: "the animation that plays in the twin is the same as the
event communication bomb".

The module's art (``animations/``, 3 pixels a dot, frames ``_1`` to ``_5``
or one alone), by the item's sprite name, decides which scene an item has:

    event_hit_<sprite>    "hit", the Bomb: it chases the Digimon across the
                          screen and explodes in its place (this art), then
                          the Digimon stands in its LOSE frame (owner,
                          2026-12-06: "the character running with the bomb
                          following it, then the explosion then the lose
                          frame"; the flat shape once read off the video
                          was this LOSE frame).
    event_slip_<sprite>   "slip", the Banana: the Digimon comes in from the
                          right and the Banana from the left; the Digimon
                          slips on it: turned over, the Banana kicked up and
                          the fall marks under it (this art), then lying
                          down.

Measured on the owner's videos (TWIN_RESEARCH: "Event timings, measured"
for the Bomb; "The Banana, fed" and the owner's two dot captures of its
fall, utilities/TWIN/banana_fall_frame.png and _2, for the Banana).
"""
import math
import os

from models.animation import PetFrame

#: A Digimon's two frames alternate every half second, as the devices' do.
POSE_SECONDS = 0.5

# --------------------------------------------------------------------- Bomb
#: It chases its Digimon across its screen, explodes in the Digimon's place,
#: then the Digimon stands in its LOSE frame for AFTER_SECONDS. The chase
#: (2026-11-24 video, E9, 3:10.5): each leg (start, end, from, to) in
#: seconds and screen widths from the Digimon's place (+1 off the right
#: edge, -1 off the left): in from the right and out at the left, back from
#: the left and out at the right, in from the right to its place, where the
#: Bomb catches it. The Bomb follows BOMB_LAG behind on the same path,
#: BOMB_RISE above the ground; the Digimon steps a frame every
#: RUN_STEP_SECONDS.
FLIGHT_SECONDS = 2.05
HIT_SECONDS = 2.0
AFTER_SECONDS = 3.0
BOMB_RUN = ((0.0, 0.55, 1.0, -1.0), (0.75, 1.3, -1.0, 1.0), (1.5, 1.85, 1.0, 0.0))
BOMB_LAG = 0.2
BOMB_RUN_END = 0.25
#: Pixels at the Event's 3 a dot (a pet's 16 dots its 48 pixels)
BOMB_RISE = 22
#: The Event's chase reaches 79 pixels from the Digimon's place (half its
#: screen's half of the panel and half a Digimon): about 26 dots. The main
#: screen's is wider; there the Bomb stops as many dots from the Digimon
#: (BOMB_RUN_END of this) as in the Event.
BOMB_REACH_DOTS = 79 / 3
RUN_STEP_SECONDS = 0.25
#: The device's sound as the Bomb comes (game_sound label)
HIT_SOUND = "twin_event_bomb"

# ------------------------------------------------------------------- Banana
#: The device's screen, in dots.
SCREEN_DOTS = (24, 16)
#: The owner's video (banana_event.mp4, 2026-12-04; seconds from 2.4 s in)
#: and captures: its Digimon comes in from the right edge, a column at a
#: time, over SLIP_WALK, to stand SLIP_PET_X dots into the screen (its right
#: edge on the screen's); the Banana comes in from the left edge, a column
#: at a time, over SLIP_BANANA; the fall's first picture from SLIP_FALL, its
#: second from SLIP_DOWN, held until SLIP_SECONDS (the device goes back to
#: its feeding screen).
SLIP_WALK = (0.0, 0.7)
SLIP_BANANA = (2.0, 2.65)
SLIP_FALL = 2.8
SLIP_DOWN = 3.55
SLIP_SECONDS = 6.6
SLIP_PET_X = 8
#: Where each part stands, (x, y) in dots from the standing Digimon's top
#: left: the Banana before the fall (the screen's bottom left corner); in
#: the first picture the Banana kicked up (the item's own picture at the
#: top, its two left columns past the screen's edge), the fall marks under
#: it (event_slip_<sprite>) and the Digimon turned over, 2 dots up; in the
#: second the Digimon lying in its NAP1 frame a dot down, its last row under
#: the screen's edge. All MEASURED (the owner's captures; for Agumon Expert
#: the lying Digimon is its NAP1 to the dot).
SLIP_BANANA_AT = (-8, 8)
SLIP_KICKED_AT = (-10, 0)
SLIP_MARKS_AT = (-7, 9)
SLIP_TURNED_AT = (0, -2)
SLIP_LYING_AT = (0, 1)
#: The turned-over Digimon: its EAT2 frame turned a quarter clockwise
#: (INFERENCE: the owner's capture of Agumon Expert is none of its 15
#: frames turned or mirrored; EAT2 clockwise is the nearest, 39 of its 112
#: dots apart, so the device may draw this picture for every Digimon).
SLIP_TURNED_FRAME = PetFrame.EAT2.value
#: The device's sound (game_sound label) and when it starts: the Sandbag's
#: punch phrase as it falls, then lose once as it lies down; MEASURED on the
#: owner's video, 0.1 s after the fall's first picture (made by
#: utilities/TWIN/clean_event_sounds_20261125.py; owner, 2026-12-05: the
#: animation "is great, but missing sound").
SLIP_SOUND = "twin_event_slip"
SLIP_SOUND_AT = 2.9

# ------------------------------------------------------------------ Burpmon
#: A Digimon becoming Burpmon, or a Burpmon its Digimon again: the same
#: scene both ways (owner, 2026-12-06: "it plays the same way into it or
#: out, same sound, same smoke sprites"; burpmon.mp4, out at 52.95 s, in at
#: 84.59 s, every picture change to the video's frame both ways). The form
#: it leaves shakes for BURPMON_SHAKE_SECONDS, a place every
#: BURPMON_STEP_SECONDS: where it stands, a dot left, where it stands, a dot
#: right (BURPMON_SHAKE); then the module's smoke (``animations/
#: burpmon_smoke_1`` to ``_3``, the device's whole screen, 24 x 16 dots,
#: the Digimon's place in its middle), a picture every
#: BURPMON_SMOKE_SECONDS; then the new form. The device's sound from the
#: start (BURPMON_SOUND: the shake's figure four times, then the smoke's two
#: rising runs). A dot's move is motion, not a flash (test_flash_safety).
BURPMON_SHAKE_SECONDS = 2.0
BURPMON_STEP_SECONDS = 0.125
BURPMON_SHAKE = (0, -1, 0, 1)
BURPMON_SMOKE_SECONDS = 0.5
#: The frame it shakes in. INFERENCE: the device draws its own pictures
#: (its Vegiemon's mouth open and vines out; its own screen-wide Burpmon,
#: eyes shut), which the game's sets lack; ANGRY is the nearest in kind.
BURPMON_FRAME = PetFrame.ANGRY.value
BURPMON_SOUND = "twin_burpmon"
BURPMON_SMOKE = "burpmon_smoke"


def scene_seconds(kind):
    """How long an item scene of *kind* ("hit" or "slip") lasts; 0 for
    none."""
    if kind == "hit":
        return FLIGHT_SECONDS + HIT_SECONDS + AFTER_SECONDS
    if kind == "slip":
        return SLIP_SECONDS
    return 0.0


def scene_sound(kind):
    """The device's sound in an item scene of *kind*: (game_sound label,
    seconds into the scene), or None."""
    if kind == "hit":
        return HIT_SOUND, 0.0
    if kind == "slip":
        return SLIP_SOUND, SLIP_SOUND_AT
    return None


def scene_kind(art):
    """The scene the item art *art* ({"hit", "slip": frames}) gives: "hit",
    "slip" or None."""
    if art.get("hit"):
        return "hit"
    if art.get("slip"):
        return "slip"
    return None


def named_frames(folder, name, load):
    """``<folder>/<name>_1..5.png`` in order, or ``<name>.png`` alone; []
    when there is neither. *load(path)* returns a picture or None."""
    frames = []
    for number in range(1, 6):
        picture = load(os.path.join(folder, f"{name}_{number}.png"))
        if picture is None:
            break
        frames.append(picture)
    if not frames:
        single = load(os.path.join(folder, f"{name}.png"))
        frames = [single] if single is not None else []
    return frames


def item_art(module_folder, sprite, load):
    """The scene art of the item drawn *sprite* in its module's
    ``animations/``: {"hit", "slip": frames, "kind"}."""
    folder = os.path.join(module_folder, "animations")
    art = {key: named_frames(folder, f"event_{key}_{sprite}", load) for key in ("hit", "slip")}
    art["kind"] = scene_kind(art)
    return art


def burpmon_art(module_folder, load):
    """The module's smoke for the Burpmon change (``animations/
    burpmon_smoke_1`` ...), [] when it has none."""
    return named_frames(os.path.join(module_folder, "animations"), BURPMON_SMOKE, load)


def burpmon_seconds(smokes):
    """How long the Burpmon change lasts with *smokes* smoke pictures."""
    return BURPMON_SHAKE_SECONDS + BURPMON_SMOKE_SECONDS * smokes


def burpmon_at(seconds, smokes):
    """What the Burpmon change shows at *seconds*: ("shake", dots to the
    right of its place), ("smoke", picture index), or None once over."""
    if seconds < 0:
        return None
    if seconds < BURPMON_SHAKE_SECONDS:
        step = int(seconds / BURPMON_STEP_SECONDS) % len(BURPMON_SHAKE)
        return "shake", BURPMON_SHAKE[step]
    k = int((seconds - BURPMON_SHAKE_SECONDS) / BURPMON_SMOKE_SECONDS)
    return ("smoke", k) if k < smokes else None


def run_at(legs, seconds, end=None):
    """Where a runner of *legs* (BOMB_RUN) is at *seconds*, in screen widths
    from its place, and which way it runs (+1 right, -1 left, 0 still);
    None off its screen (between legs). *end* moves the last leg's end."""
    for number, (a, b, start, stop) in enumerate(legs):
        if number == len(legs) - 1 and end is not None:
            stop = end
        if a <= seconds < b:
            return start + (stop - start) * (seconds - a) / (b - a), (1 if stop > start else -1)
        if number == len(legs) - 1 and seconds >= b:
            return stop, 0
    return None


def run_frame(seconds, way):
    """The runner's frame: IDLE1 and IDLE2 a step each while it runs."""
    beat = int(seconds / RUN_STEP_SECONDS) % 2
    return PetFrame.IDLE2.value if beat and way else PetFrame.IDLE1.value


def slip_at(seconds):
    """What the Banana's scene shows at *seconds*, back to front: a list of
    (part, frame, (x, y), entering). *part* is "pet" (its *frame*, a
    PetFrame value, facing left as on the device), "turned" (that frame
    turned a quarter clockwise), "banana" (the item's picture) or "marks"
    (event_slip_<sprite>); (x, y) in dots from the standing Digimon's top
    left; *entering* None, or (edge, progress) while the part comes in from
    the screen's "right" or "left" edge (progress 0 to 1: see entering_shift).
    [] once the scene is over."""
    if seconds >= SLIP_SECONDS or seconds < 0:
        return []
    if seconds >= SLIP_DOWN:
        return [("pet", PetFrame.NAP1.value, SLIP_LYING_AT, None)]
    if seconds >= SLIP_FALL:
        return [("banana", None, SLIP_KICKED_AT, None), ("marks", None, SLIP_MARKS_AT, None),
                ("turned", SLIP_TURNED_FRAME, SLIP_TURNED_AT, None)]
    parts = []
    a, b = SLIP_BANANA
    if seconds >= a:
        parts.append(("banana", None, SLIP_BANANA_AT, ("left", (seconds - a) / (b - a)) if seconds < b else None))
    a, b = SLIP_WALK
    if seconds < b:
        parts.append(("pet", run_frame(seconds, -1), (0, 0), ("right", (seconds - a) / (b - a))))
    else:
        beat = int(seconds / POSE_SECONDS) % 2
        parts.append(("pet", PetFrame.IDLE2.value if beat else PetFrame.IDLE1.value, (0, 0), None))
    return parts


def entering_shift(entering, left, width, left_edge, right_edge, dot):
    """Pixels to add to the x of a part standing at *left* (*width* wide)
    while it comes in, whole dots: from just past the edge (*left_edge* or
    *right_edge*, wholly out of sight) to where it stands."""
    if not entering:
        return 0
    edge, progress = entering
    progress = max(0.0, min(1.0, progress))
    if edge == "right":
        distance = right_edge - left
    else:
        distance = (left_edge - width) - left
    columns = math.ceil(abs(distance) * (1.0 - progress) / max(1, dot))
    return int(math.copysign(columns * dot, distance)) if columns else 0
