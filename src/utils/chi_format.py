"""The `_chi` sprite format: a Tamagotchi's 22 frames.

Owner, 2026-12-17: Tamagotchis get a format of their own, not the DinoKun's.
The poses are the nine animations the Tamagotchi GEN1 (1996) plays, read
from its running program (utilities/TAMAGOTCHI/TAMA_PLAN.md §2), two drawings
each: `0.png`-`21.png`, Dot and Color, 16 x 16 dots (48 x 48 at 3x). A module
uses it with `"name_format": "$_chi"`. Where the device mirrors a head or a
body the set has the mirrored copy; every pose that stays in place faces left.

An egg has its wobble in 0 and 1 and its burst in 5, the frame it hatches on.
"""
from utils.pet_formats import PetFormat

SUFFIX = "_chi"
FRAMES = 22

#: pose -> its own frames
SLOTS = {
    "idle": (0, 1),             # required
    "eat": (2, 3),              # mouth open, mouth closed
    "happy": (4, 5),            # its face, then the joy (the device's sun beside it)
    "angry": (6, 7),            # its face, then the shout (the cloud): scolded, medicine, a lost game
    "refuse": (8, 9),           # the head shake
    "sleep": (10, 11),          # required; in its bed from the teens on
    "sick": (12, 13),
    "wait": (14, 15),           # the guessing game: which way will it look?
    "look": (16, 17),           # ... left, right
    "poop": (18, 19),           # straining, relieved
    "attack": (20, 21),         # optional: the device never fights (Settings > All Pets Fight)
}

#: pose -> the frames it plays, in order, a frame every 0.5 s. Poses other
#: devices have by name show the one that stands for them.
POSES = {**SLOTS, "look left": (16,), "look right": (17,), "petted": (5, 4), "sad": (6, 12)}

#: pose -> what its frames show when a set has none of them
FALLBACK = {
    "eat": "idle",
    "happy": "idle",
    "angry": "idle",
    "refuse": "idle",
    "sleep": "idle",
    "sick": "angry",
    "wait": "idle",
    "look": "refuse",
    "poop": "idle",
    "attack": (2, 7),
}

#: `_dmc` frame -> the `_chi` frame it is (models.animation.PetFrame); LOSE
#: is the sulking face
DMC_FROM_CHI = {
    0: 0, 1: 1, 2: 5, 3: 7, 4: 14, 5: 5, 6: 20, 7: 21,
    8: 2, 9: 3, 10: 8, 11: 10, 12: 11, 13: 12, 14: 6,
}

#: a pet's state -> its frames on the main screen (the `_dmc` animation would
#: follow the joy or the shout with the idle face)
STATES = {
    "happy": (5, 4), "happy2": (5, 4), "happy3": (5, 4),
    "angry": (7, 6), "lose": (6, 7),
    "sick": (12, 13), "dying": (12, 13), "pooping": (18, 19),
}

FORMAT = PetFormat(SUFFIX, FRAMES, SLOTS, POSES, FALLBACK, DMC_FROM_CHI, STATES)

is_chi = FORMAT.named
is_chi_pet = FORMAT.is_pet
complete = FORMAT.complete
dmc_view = FORMAT.dmc_view
play = FORMAT.play
