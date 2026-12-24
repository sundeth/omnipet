"""The battery the clock shows (input.i2c_utils, input.battery_range; owner,
2026-12-01): "when we detect a battery, but can't read the % from the
interface, keep check on the maximum and minimum voltages to show a % based
on it", and no battery shown when there is none to read.

    the range     a voltage's level between the lowest and highest the battery
                  has shown (a median of five readings); the first run starts
                  inside a lithium cell's range and widens; another battery
                  starts it again; kept in a file, written only when it moves
    the sources   the Pi's gauge before psutil; an INA219 HAT and a Linux
                  supply with only a voltage read through the range; none
                  (a desktop, a Pi with no gauge, Android unreadable) is None
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))

from input import battery_range, i2c_utils  # noqa: E402
from input.battery_range import VoltageRange  # noqa: E402


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="omnipet_battery_")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.file = os.path.join(self.dir, "battery_range.json")


def feed(gauge, volts, times=battery_range.SMOOTH):
    level = None
    for _ in range(times):
        level = gauge.level(volts)
    return level


class Range(Folder):
    def test_nothing_connected_is_no_level(self):
        gauge = VoltageRange(self.file)
        self.assertIsNone(gauge.level(None))
        self.assertIsNone(gauge.level(0.2))

    def test_the_first_run_starts_inside_a_lithium_cell_and_widens(self):
        gauge = VoltageRange(self.file)
        self.assertAlmostEqual(feed(gauge, 3.75), 50.0)
        self.assertEqual((gauge.low, gauge.high), (3.5, 4.0))
        self.assertEqual(feed(gauge, 4.18), 100.0, "a full battery raises the top")
        self.assertAlmostEqual(gauge.high, 4.18)
        self.assertEqual(feed(gauge, 3.42), 0.0, "the first run down lowers the bottom")
        self.assertAlmostEqual(gauge.low, 3.42)
        self.assertAlmostEqual(feed(gauge, 3.80), (3.80 - 3.42) / (4.18 - 3.42) * 100)

    def test_two_cells_are_guessed_from_the_voltage(self):
        gauge = VoltageRange(self.file)
        feed(gauge, 7.6)
        self.assertEqual((gauge.low, gauge.high), (7.0, 8.0))

    def test_a_spike_or_a_sag_does_not_set_a_bound(self):
        gauge = VoltageRange(self.file)
        feed(gauge, 3.8)
        for volts in (3.8, 3.8, 2.9, 3.8, 3.8, 4.9, 3.8):
            gauge.level(volts)
        self.assertEqual((gauge.low, gauge.high), (3.5, 4.0))

    def test_no_bound_moves_before_five_readings(self):
        gauge = VoltageRange(self.file)
        for _ in range(battery_range.SMOOTH - 1):
            self.assertEqual(gauge.level(4.15), 100.0)
        self.assertIsNone(gauge.high)
        self.assertFalse(os.path.exists(self.file))
        gauge.level(4.15)
        self.assertAlmostEqual(gauge.high, 4.15)

    def test_the_range_is_kept_between_runs(self):
        gauge = VoltageRange(self.file)
        feed(gauge, 4.2)
        feed(gauge, 3.4)
        with open(self.file, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"low": 3.4, "high": 4.2})
        again = VoltageRange(self.file)
        self.assertAlmostEqual(again.level(3.8), 50.0, msg="the kept range, from the first reading")

    def test_it_is_written_only_when_a_bound_moves(self):
        gauge = VoltageRange(self.file)
        feed(gauge, 4.2)
        with mock.patch.object(battery_range.os, "replace", wraps=os.replace) as writes:
            feed(gauge, 3.9, 20)
            self.assertEqual(writes.call_count, 0)
            feed(gauge, 3.45)
            self.assertEqual(writes.call_count, 1)

    def test_another_battery_starts_the_range_again(self):
        gauge = VoltageRange(self.file)
        feed(gauge, 4.2)
        feed(gauge, 3.4)
        feed(gauge, 7.9, 10)
        self.assertEqual((gauge.low, gauge.high), (7.0, 8.0))

    def test_a_damaged_file_is_a_first_run(self):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write("{not json")
        gauge = VoltageRange(self.file)
        feed(gauge, 3.75)
        self.assertEqual((gauge.low, gauge.high), (3.5, 4.0))


class FakeBus:
    """smbus words as the chip sends them (byte-swapped), by address and register."""

    def __init__(self, words):
        self.words = words

    def read_word_data(self, address, register):
        try:
            value = self.words[address][register]
        except KeyError:
            raise OSError(121, "Remote I/O error") from None
        return ((value & 0xFF) << 8) | (value >> 8)

    def write_word_data(self, address, register, value):
        if address not in self.words:
            raise OSError(121, "Remote I/O error")


def ina219(volts, shunt=0):
    return {0x00: 0x399F, 0x01: shunt & 0xFFFF, 0x02: (round(volts / 0.004) << 3) | 0x2}


def reader(folder, bus=None, chip=None):
    """An I2CUtils with no hardware probed, its range in *folder*."""
    with mock.patch.object(i2c_utils, "IS_RPI", False):
        utils = i2c_utils.I2CUtils()
    utils.voltage_range = VoltageRange(os.path.join(folder, "battery_range.json"))
    utils.bus = bus
    return utils


class Sources(Folder):
    def patches(self, rpi=False, linux=False, android=False, psutil_battery=None, has_psutil=True):
        fake = SimpleNamespace(sensors_battery=lambda: psutil_battery)
        for p in (mock.patch.object(i2c_utils, "IS_RPI", rpi),
                  mock.patch.object(i2c_utils, "IS_LINUX", linux),
                  mock.patch.object(i2c_utils, "IS_ANDROID", android),
                  mock.patch.object(i2c_utils, "HAS_PSUTIL", has_psutil),
                  mock.patch.object(i2c_utils, "psutil", fake, create=True),
                  mock.patch.object(i2c_utils, "POWER_SUPPLY_DIR", os.path.join(self.dir, "power_supply"))):
            p.start()
            self.addCleanup(p.stop)

    def supply(self, name, **files):
        folder = os.path.join(self.dir, "power_supply", name)
        os.makedirs(folder, exist_ok=True)
        for key, value in files.items():
            with open(os.path.join(folder, key), "w") as f:
                f.write(f"{value}\n")

    def test_a_desktop_with_no_battery_shows_none(self):
        self.patches(psutil_battery=None)
        self.assertIsNone(reader(self.dir).get_battery_info())

    def test_a_laptop_gives_its_level_and_plug(self):
        self.patches(psutil_battery=SimpleNamespace(percent=42, power_plugged=False))
        self.assertEqual(reader(self.dir).get_battery_info(), (42.0, False))
        self.patches(psutil_battery=SimpleNamespace(percent=88, power_plugged=True))
        self.assertEqual(reader(self.dir).get_battery_info(), (88.0, True))

    def test_android_unreadable_shows_none(self):
        self.patches(android=True)
        utils = reader(self.dir)
        with mock.patch.object(utils, "_read_android_battery", return_value=None):
            self.assertIsNone(utils.get_battery_info())

    def test_the_pis_gauge_comes_before_psutil(self):
        """1.0 asked psutil first: on a Pi with psutil installed the gauge was
        never read and the clock showed charging."""
        self.patches(rpi=True, linux=True, psutil_battery=None)
        utils = reader(self.dir, FakeBus({0x36: {0x04: 77 << 8, 0x02: round(3.9 / 0.00125) << 4}}), )
        utils.battery_chip, utils.battery_addr = "max17040", 0x36
        self.assertEqual(utils.get_battery_info(), (77.0, False))

    def test_a_gauge_whose_level_fails_reads_its_voltage(self):
        self.patches(rpi=True, linux=True)
        utils = reader(self.dir, FakeBus({0x36: {0x02: round(3.75 / 0.00125) << 4}}))
        utils.battery_chip, utils.battery_addr = "max17040", 0x36
        for _ in range(battery_range.SMOOTH):
            percent, charging = utils.get_battery_info()
        self.assertAlmostEqual(percent, 50.0, delta=0.5)

    def test_an_ina219_hat_is_found_and_read_through_the_range(self):
        self.patches(rpi=True, linux=True)
        bus = FakeBus({0x43: ina219(4.0, shunt=-300)})
        utils = reader(self.dir, bus)
        with mock.patch.object(i2c_utils.time, "sleep"):
            utils._detect_battery_chip()
        self.assertEqual((utils.battery_chip, utils.battery_addr), ("ina219", 0x43))
        for _ in range(battery_range.SMOOTH):
            percent, charging = utils.get_battery_info()
        self.assertEqual((round(percent), charging), (100, False))
        bus.words[0x43] = ina219(3.75, shunt=400)
        for _ in range(battery_range.SMOOTH):
            percent, charging = utils.get_battery_info()
        self.assertTrue(charging, "current into the battery")
        self.assertAlmostEqual(percent, 50.0, delta=0.5)

    def test_a_chip_that_is_not_an_ina219_is_not_taken_for_one(self):
        self.patches(rpi=True, linux=True)
        not_one = {0x00: 0x4000 | 0x399F, 0x02: 0x7FF8}
        utils = reader(self.dir, FakeBus({0x40: not_one, 0x42: {0x00: 0x399F, 0x02: 0x0000}}))
        with mock.patch.object(i2c_utils.time, "sleep"):
            utils._detect_battery_chip()
        self.assertIsNone(utils.battery_chip)
        self.assertIsNone(utils.get_battery_info())

    def test_a_linux_supply_with_a_capacity(self):
        self.patches(linux=True, psutil_battery=None)
        self.supply("BAT0", type="Battery", present=1, status="Charging", capacity=63)
        self.assertEqual(reader(self.dir).get_battery_info(), (63.0, True))

    def test_a_linux_supply_with_only_a_voltage(self):
        self.patches(linux=True, psutil_battery=None)
        self.supply("ups", type="Battery", status="Discharging", voltage_now=3_750_000)
        self.supply("ac", type="Mains", online=0)
        utils = reader(self.dir)
        for _ in range(battery_range.SMOOTH):
            percent, charging = utils.get_battery_info()
        self.assertAlmostEqual(percent, 50.0, delta=0.5)
        self.assertFalse(charging)

    def test_a_gamepads_battery_is_not_the_systems(self):
        self.patches(linux=True, psutil_battery=None)
        self.supply("hid-pad-battery", type="Battery", scope="Device", capacity=90)
        self.assertIsNone(reader(self.dir).get_battery_info())

    def test_plugged_in_while_not_discharging_reads_as_charging(self):
        self.patches(linux=True, psutil_battery=None)
        self.supply("BAT0", type="Battery", status="Not charging", capacity=100)
        self.supply("usb", type="USB", online=1)
        self.assertEqual(reader(self.dir).get_battery_info(), (100.0, True))


if __name__ == "__main__":
    unittest.main()
