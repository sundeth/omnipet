"""The iC's rhythm charge: the reading and the bars, press by press.

Revised 2026-11-10 from the owner's recordings read frame by frame, with the
device's own sounds giving the press times (utilities/claude/docs/design/ic_rpm.md
has the evidence, what is measured and what is inferred):

* the screen changes **only on a press**: nothing decays while the player waits;
* the first press shows nothing, it is the reference the second is timed from;
* each later press shows the reading for the time since the one before, and
  moves the bars **one step** towards the level that reading is worth;
* that level is how close the reading is to the Digimon's own RPM, one bar
  lost per 5 away from it, never under the reading's own ramp (a bar per 5,
  up to five).

The interval-to-reading line is fitted to the measured pairs, not recovered
firmware. Times are milliseconds since the charge screen opened.
"""

#: The longest the device's charge runs. It ends on its clock's next second,
#: five to six seconds after START (measured 4.95-5.79 s over seven charges);
#: the manuals say "about six seconds". Omnipet keeps the full six.
CHARGE_MS = 6000
MAX_BARS = 10
MAX_RPM = 99

# The reading for an interval, fitted to 62 measured (interval, reading)
# pairs: 120 - interval / 6.25 ms, in fives (190 ms -> 90, 310 -> 70,
# 410 -> 55, 600 -> 25, 750 and slower -> 0). Five a 1/32 s, if the device
# counts ticks (an inference). Not literal revolutions a minute.
ZERO_RPM_INTERVAL_MS = 750
MS_PER_RPM = 6.25
RPM_STEP = 5

#: A bar is lost for every 5 the reading is from the Digimon's own RPM
RPM_PER_BAR = 5
#: Whatever the target, a reading is worth a bar per 5 up to this many
#: (measured: 5 -> 1, 20 -> 4, and 5 bars at 25-55 and at 90-99 against
#: targets far from them)
RAMP_BARS = 5
#: Two events closer than this are one press (an input guard, not measured)
MIN_PRESS_INTERVAL_MS = 60


def rpm_for_interval(interval_ms):
    """The reading for the time between two presses: 0, 5, ... 95, 99."""
    if interval_ms is None:
        return 0
    value = (ZERO_RPM_INTERVAL_MS - interval_ms) / MS_PER_RPM
    stepped = int(max(0, value) / RPM_STEP + 0.5) * RPM_STEP
    return min(MAX_RPM, stepped)


def level_for(rpm, target):
    """The bars a reading is worth to a Digimon whose own RPM is *target*:
    ten on it, one fewer per 5 away, and never under the reading's ramp."""
    rpm = max(0, min(MAX_RPM, int(rpm)))
    near = MAX_BARS - abs(rpm - int(target)) // RPM_PER_BAR
    ramp = min(rpm // RPM_PER_BAR, RAMP_BARS)
    return max(0, min(MAX_BARS, max(near, ramp)))


class RPMRhythm:
    """Charge history, independent of rendering, frame rate and input device."""

    def __init__(self, target=55):
        self.target = max(1, min(MAX_RPM, int(target or 55)))
        #: The spacing that reads the target (what the player is after)
        self.target_interval = ZERO_RPM_INTERVAL_MS - self.target * MS_PER_RPM
        self.press_times = []
        self.elapsed_ms = 0
        self.bars = 0
        self.rpm = 0
        self.last_interval = None
        #: The bars the current reading is worth (where the meter is heading)
        self.level = 0
        #: What the last press did to the meter: +1, 0 or -1
        self.step = 0

    @property
    def measured(self):
        """Whether a reading has been taken (two presses in)."""
        return self.last_interval is not None

    def advance(self, elapsed_ms):
        """Move the clock, never past the deadline. Nothing decays: the
        device's reading and bars stand until the next press."""
        self.elapsed_ms = max(self.elapsed_ms, min(CHARGE_MS, int(elapsed_ms)))

    def press(self, elapsed_ms):
        """Register a distinct press; return whether it was accepted."""
        at = int(elapsed_ms)
        if at < self.elapsed_ms or at < 0 or at >= CHARGE_MS:
            self.advance(at)
            return False
        self.advance(at)
        if self.press_times and at - self.press_times[-1] < MIN_PRESS_INTERVAL_MS:
            return False
        previous = self.press_times[-1] if self.press_times else None
        self.press_times.append(at)
        self.step = 0
        if previous is None:
            # One press is a time to measure from, not a speed.
            return True
        self.last_interval = at - previous
        self.rpm = rpm_for_interval(self.last_interval)
        self.level = level_for(self.rpm, self.target)
        if self.bars < self.level:
            self.step = 1
        elif self.bars > self.level:
            self.step = -1
        self.bars += self.step
        return True

    def bars_for_target(self, target):
        """Replay the same input for another training pet's own RPM."""
        if int(target or 55) == self.target:
            return self.bars
        other = type(self)(target)
        for at in self.press_times:
            other.press(at)
        other.advance(self.elapsed_ms)
        return other.bars
