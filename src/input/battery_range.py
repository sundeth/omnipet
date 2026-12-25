"""
A battery's level from its voltage alone (owner, 2026-12-01: "when we detect a
battery, but can't read the % from the interface, keep check on the maximum
and minimum voltages to show a % based on it").

Some interfaces report a battery's voltage and no level: a UPS HAT on an
INA219 (Waveshare's), a Linux power supply that reports only voltage_now, or
a fuel gauge whose level register fails to read. For those the game keeps the
lowest and highest voltage this device's battery has shown and places each
reading between them. The lowest is where the battery has run down to under
this device's load, and the highest is where it has charged to. Both are kept
between runs in save/battery_range.json, which belongs to the device, not to
a player, and are written only when they move.

    smoothing    each reading is the median of the last five (25 s at the
                 clock's 5 s), so a spike or a moment's sag under load does
                 not set a bound; no bound moves until five are in
    first run    the range starts at 3.5-4.0 V a lithium cell (inside a
                 cell's 3.3-4.2 V; the cell count is guessed from the
                 voltage) and the readings widen it: a full battery raises
                 the top on its first run, the first run down lowers the
                 bottom. It never shows empty before the battery has been
                 that low
    new battery  a reading half the range's span or more outside it starts
                 the range again: another battery (another cell count)
    level        linear between the bounds (0-100). The clock shows it as
                 three segments
"""
import json
import os

#: The first run's range for one lithium cell, in volts (a cell runs from
#: about 3.3 V empty to 4.2 V full, so this is inside it), and the voltage
#: used to guess the cell count
CELL_LOW = 3.5
CELL_HIGH = 4.0
CELL_NOMINAL = 3.7
#: Readings in the median, and before any bound moves
SMOOTH = 5
#: Below this nothing is connected (or the chip read nothing)
MIN_VOLTS = 1.0
#: Volts a bound moves before it is written again
SAVE_STEP = 0.01
#: A reading this many spans outside the range: another battery
RESET_SPANS = 0.5
FILE_NAME = "battery_range.json"


def _default_path():
    from core import game_globals
    return os.path.join(game_globals._get_base_save_dir(), FILE_NAME)


class VoltageRange:
    """``level(volts)`` gives the battery's level from its voltage, learning
    the range as it goes. *path* is where the range is kept (None: the save
    folder's battery_range.json, resolved on first use)."""

    def __init__(self, path=None):
        self._path = path
        self.low = None
        self.high = None
        self._saved = (None, None)
        self._recent = []
        self._loaded = False

    # ------------------------------------------------------------ the file
    def path(self):
        if self._path is None:
            self._path = _default_path()
        return self._path

    def _load(self):
        self._loaded = True
        try:
            with open(self.path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            low, high = float(data["low"]), float(data["high"])
        except (OSError, ValueError, KeyError, TypeError):
            return
        if MIN_VOLTS <= low < high:
            self.low, self.high = low, high
            self._saved = (low, high)

    def _save(self):
        saved_low, saved_high = self._saved
        if (saved_low is not None and abs(self.low - saved_low) < SAVE_STEP
                and abs(self.high - saved_high) < SAVE_STEP):
            return
        path = self.path()
        try:
            folder = os.path.dirname(path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            temp = path + ".tmp"
            with open(temp, "w", encoding="utf-8") as f:
                json.dump({"low": round(self.low, 3), "high": round(self.high, 3)}, f)
            os.replace(temp, path)
            self._saved = (self.low, self.high)
        except OSError as e:
            print(f"[Battery] Could not keep the voltage range: {e}")

    # ------------------------------------------------------------ the level
    @staticmethod
    def _start(volts):
        """The first run's range for a battery reading *volts*."""
        cells = max(1, round(volts / CELL_NOMINAL))
        return CELL_LOW * cells, CELL_HIGH * cells

    def _elsewhere(self, volts):
        span = self.high - self.low
        return volts < self.low - span * RESET_SPANS or volts > self.high + span * RESET_SPANS

    def level(self, volts):
        """The level (0-100) of a battery reading *volts*, or None when
        *volts* is not a battery's."""
        if volts is None or volts < MIN_VOLTS:
            return None
        if not self._loaded:
            self._load()
        self._recent = (self._recent + [float(volts)])[-SMOOTH:]
        ordered = sorted(self._recent)
        smooth = ordered[(len(ordered) - 1) // 2]
        if len(self._recent) >= SMOOTH:
            if self.low is None or self._elsewhere(smooth):
                self.low, self.high = self._start(smooth)
            self.low = min(self.low, smooth)
            self.high = max(self.high, smooth)
            self._save()
        low, high = (self.low, self.high) if self.low is not None else self._start(smooth)
        return max(0.0, min(100.0, (smooth - low) / (high - low) * 100.0))
