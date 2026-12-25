"""The `_kun` sprite format: the RakuRaku DinoKun's 32 frames a character.

Owner, 2026-12-17 (utilities/DINOKUN/DINOKUN_PLAN.md §1c): a format of its
own for the DinoKun (Tamagotchis will get a `_chi` one), 31 frames
`0.png`-`30.png`, Dot and Color, up to 19 x 16 dots (57 x 48 at 3x), every
frame shown 0.5 s, the game's standard. A module uses it with
`"name_format": "$_kun"`. Frame 31 (2026-12-19, owner: "since its a custom
sprite format, use what needs to look closer to the real device") is the
idle's optional third drawing: the egg's wobble is four drawings on the
device, normal and narrow twice, then normal and wide twice, and the idle
plays them so; a set without 31 shows frame 1 there, so its idle is the
two frames it always was.

Each character's set holds its own frames: where the device shows one
form with another's drawing, or a pose repeats a drawing, the set has a
copy ("better to duplicate frames than try to code all the rules", owner).
What the format itself fixes is the order each pose plays its frames in,
the same for every character (POSES), and what a missing pose shows
(FALLBACK): the train, attack and wobble frames are optional.

The scenes written for Digimon ask for the `_dmc` frames 0-15; the loader
gives a `_kun` set to them through DMC_FROM_KUN (`dmc_view`), and the whole
set to the scenes that ask for the DinoKun's own poses (`complete`). What a
format does with its tables is utils.pet_formats.PetFormat.
"""
from utils.pet_formats import PetFormat

SUFFIX = "_kun"
FRAMES = 32

#: pose -> its own frames (the plan's §1c table)
SLOTS = {
    "idle": (0, 1),             # required
    "eat": (2, 3),              # mouth open, mouth closed (the neutral face)
    "happy": (4,),              # smiling
    "sad": (5, 6),              # crying (6 a second crying frame, else a copy)
    "refuse": (7, 8),           # head turned, and its mirror or its own
    "sleep": (9, 10),           # required
    "sick": (11, 12),
    "drink": (13, 14),
    "train": (15, 16),          # optional: the device has no training pose
    "cold": (17, 18),           # shivering
    "angry": (19,),             # the hot face; the selfish state
    "petted": (20, 21),         # under the hand
    "injection": (22, 23, 24, 25),
    "bath": (26, 27, 28),       # dark under the shower twice, then clean
    "attack": (29, 30),         # optional: only with combat on
    "wobble": (31,),            # optional: the idle's third drawing (the egg's wide one)
}

#: pose -> the frames it plays, in order, a frame every 0.5 s. The idle is
#: the egg's wobble as the device plays it (the app's hatching frames 10-26:
#: normal, narrow, normal, narrow, normal, wide, normal, wide); a set without
#: the wobble frame alternates 0 and 1. Happy, sad and angry alternate with
#: the neutral face of eating (3), as the device shows them; the bath shows
#: the dark frames, then the clean one. The wobble plays inside the idle.
POSES = {
    "idle": (0, 1, 0, 1, 0, 31, 0, 31),
    "eat": (3, 2),
    "happy": (3, 4),
    "sad": (3, 5, 3, 6),
    "refuse": (7, 8),
    "sleep": (9, 10),
    "sick": (11, 12),
    "drink": (13, 14),
    "train": (15, 16),
    "cold": (17, 18),
    "angry": (19, 3),
    "petted": (20, 21),
    "injection": (22, 23, 24, 25),
    "bath": (26, 27, 26, 28),
    "attack": (29, 30),
}

#: pose -> what its frames show when a set has none of them: another pose,
#: or the frames themselves (train: the idle and the smile; wobble: idle
#: frame 1, so a set without it plays the idle it always did)
FALLBACK = {
    "eat": "idle",
    "happy": "idle",
    "sad": "idle",
    "refuse": "idle",
    "sleep": "idle",
    "sick": "sad",
    "drink": "eat",
    "train": (0, 4),
    "cold": "sick",
    "angry": "sad",
    "petted": "happy",
    "injection": "refuse",
    "bath": "idle",
    "attack": "eat",
    "wobble": (1,),
}

#: `_dmc` frame -> the `_kun` frame it is (PetFrame: 0 IDLE1 1 IDLE2 2 HAPPY
#: 3 ANGRY 4 TRAIN1 5 TRAIN2 6 ATK1 7 ATK2 8 EAT1 9 EAT2 10 NOPE 11 NAP1
#: 12 NAP2 13 SICK 14 LOSE). 15 SPECIAL is the first attack frame, only when
#: the set has its own (a critical hit looks for SPECIAL; `dmc_view`).
DMC_FROM_KUN = {
    0: 0, 1: 1, 2: 4, 3: 19, 4: 15, 5: 16, 6: 29, 7: 30,
    8: 2, 9: 3, 10: 7, 11: 9, 12: 10, 13: 11, 14: 5,
}


FORMAT = PetFormat(SUFFIX, FRAMES, SLOTS, POSES, FALLBACK, DMC_FROM_KUN)

is_kun = FORMAT.named              # whether a module's `name_format` names `_kun` sets
is_kun_pet = FORMAT.is_pet         # whether a pet's module draws it so (a DinoKun)
complete = FORMAT.complete
dmc_view = FORMAT.dmc_view
dmc_right = FORMAT.dmc_right
play = FORMAT.play


def idle_frame(step):
    """The kun frame the idle shows at its *step* (counted from 0, a step
    every 0.5 s): 0 on even steps, 1 or the wobble (31) on odd ones."""
    order = POSES["idle"]
    return order[step % len(order)]
