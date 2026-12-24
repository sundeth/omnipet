import time
import struct
import os

try:
    import smbus  # type: ignore
    HAS_SMBUS = True
except ImportError:
    HAS_SMBUS = False

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

import platform

from input.battery_range import VoltageRange

IS_LINUX = platform.system() == "Linux"
IS_RPI = IS_LINUX and HAS_SMBUS  # Only True if running on Linux with smbus available
# python-for-android always sets ANDROID_ARGUMENT in the environment.
IS_ANDROID = "ANDROID_ARGUMENT" in os.environ

CW2015_ADDRESS = 0x62
CW2015_REG_VCELL = 0x02
CW2015_REG_SOC = 0x04
CW2015_REG_MODE = 0x0A
BMI160_ADDRESS = 0x69

# UPS-Lite V1.3 hat: MAX17040 fuel gauge. VCELL is a 12-bit reading at
# 1.25mV/LSB (byte-swapped, top 12 bits); SOC is byte-swapped word / 256.
# External-power presence is signalled on GPIO4 (high = powered/charging).
MAX17040_ADDRESS = 0x36
MAX17040_REG_VCELL = 0x02
MAX17040_REG_SOC = 0x04
MAX17040_REG_MODE = 0x06
UPS_LITE_POWER_GPIO = 4

# INA219 current/voltage monitor, used by UPS HATs that report no level
# (Waveshare's UPS HATs: 0x42 on the (A)/(B), 0x43 on the Pi Zero (C)/(D)).
# Big-endian registers (smbus words are byte-swapped). Bus voltage: bits 15-3
# at 4 mV a step. Shunt voltage: signed, 10 uV a step. Only read, never
# configured: the chip's power-on setting converts continuously.
INA219_ADDRESSES = (0x43, 0x42, 0x41, 0x40)
INA219_REG_CONFIG = 0x00
INA219_REG_SHUNT = 0x01
INA219_REG_BUS = 0x02
# Shunt steps (10 uV) of current into the battery that count as charging.
# Waveshare's sample code shows the current positive while charging and
# negative on battery (inferred from their samples, not measured here).
INA219_CHARGING_SHUNT = 50

# Linux power supplies (/sys/class/power_supply): a battery may give its
# capacity, or only its voltage (voltage_now / voltage_avg, in microvolts).
POWER_SUPPLY_DIR = "/sys/class/power_supply"


def _swap16(word):
    return ((word & 0xFF) << 8) | (word >> 8)


def _read_text(path):
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except OSError:
        return None


class I2CUtils:
    def __init__(self):
        i2c_device_exists = os.path.exists("/dev/i2c-1")
        self.bus = smbus.SMBus(1) if IS_RPI and i2c_device_exists else None
        self.battery_addr = CW2015_ADDRESS
        # "max17040" (UPS-Lite), "cw2015" or "ina219" (a UPS HAT with no level)
        self.battery_chip = None
        self.bmi160_addr = BMI160_ADDRESS
        self.valid = IS_RPI and i2c_device_exists
        self.charging = False
        self.battery_percent = 0.0
        # The level from the voltage alone, where the interface gives no level
        self.voltage_range = VoltageRange()

        self._last_voltage = None
        self._charging_counter = 0  # For debounce
        self._warned = set()  # read errors already printed (the clock reads every 5 s)
        self._gpio_ready = False

        if IS_RPI and self.bus is not None:
            self._detect_battery_chip()
            self._init_power_gpio()
            self.init_bmi160()

    def _detect_battery_chip(self):
        """Probe for a fuel gauge: UPS-Lite (MAX17040 @0x36) first, then CW2015,
        then an INA219 UPS HAT (a voltage and no level)."""
        try:
            self.bus.read_word_data(MAX17040_ADDRESS, MAX17040_REG_SOC)
            self.battery_chip = "max17040"
            self.battery_addr = MAX17040_ADDRESS
            print("[I2C] Battery gauge: MAX17040 (UPS-Lite)")
            return
        except Exception:
            pass
        try:
            self.bus.write_word_data(CW2015_ADDRESS, CW2015_REG_MODE, 0x30)
            time.sleep(1)  # Allow chip to calibrate
            self.battery_chip = "cw2015"
            self.battery_addr = CW2015_ADDRESS
            print("[I2C] Battery gauge: CW2015")
            return
        except Exception:
            pass
        for address in INA219_ADDRESSES:
            if self._looks_like_ina219(address):
                self.battery_chip = "ina219"
                self.battery_addr = address
                print(f"[I2C] Battery monitor: INA219 at 0x{address:02X} (level from the voltage)")
                return
        print("[I2C] No battery gauge detected")

    def _looks_like_ina219(self, address):
        """An INA219 at *address*: its configuration's unused bit 14 reads 0,
        the bus voltage's reserved bit 2 reads 0 and the voltage is a
        battery's, twice."""
        try:
            for _ in range(2):
                config = _swap16(self.bus.read_word_data(address, INA219_REG_CONFIG))
                bus = _swap16(self.bus.read_word_data(address, INA219_REG_BUS))
                volts = (bus >> 3) * 0.004
                if config & 0x4000 or bus & 0x0004 or not 2.5 <= volts <= 26.0:
                    return False
            return True
        except Exception:
            return False

    def _init_power_gpio(self):
        """UPS-Lite external-power sense pin (GPIO4 high = on external power)."""
        if self.battery_chip != "max17040":
            return
        try:
            import RPi.GPIO as GPIO  # type: ignore
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(UPS_LITE_POWER_GPIO, GPIO.IN)
            self._gpio = GPIO
            self._gpio_ready = True
        except Exception as e:
            print(f"[I2C] UPS-Lite power GPIO unavailable: {e}")

    def _warn_once(self, kind, message):
        if kind not in self._warned:
            self._warned.add(kind)
            print(f"[I2C] {message} (not repeated)")

    def quick_start(self):
        """Kept for compatibility: fuel-gauge init now runs in _detect_battery_chip."""
        return

    def read_voltage(self):
        """ Read battery voltage and update charging status """
        if not IS_RPI or self.battery_chip is None:
            return None
        try:
            if self.battery_chip == "ina219":
                bus = _swap16(self.bus.read_word_data(self.battery_addr, INA219_REG_BUS))
                return (bus >> 3) * 0.004
            vcell = self.bus.read_word_data(self.battery_addr, MAX17040_REG_VCELL)
            swapped = _swap16(vcell)
            if self.battery_chip == "max17040":
                # 12-bit reading, 1.25mV per LSB
                voltage = (swapped >> 4) * 1.25 / 1000
            else:  # cw2015
                voltage = swapped * 0.305 / 1000

            # Voltage-trend charging detection (fallback when no power GPIO)
            if self._last_voltage is not None:
                if voltage > self._last_voltage + 0.002:  # Small threshold to avoid noise
                    self._charging_counter += 1
                else:
                    self._charging_counter = max(0, self._charging_counter - 1)
                # Require several consecutive increases to confirm charging
                if not self._gpio_ready:
                    self.charging = self._charging_counter >= 3
            self._last_voltage = voltage

            return voltage
        except Exception as e:
            self._warn_once("voltage", f"Voltage read error: {e}")
            return None

    def _read_ina219_charging(self):
        """An INA219 UPS HAT: charging while current flows into the battery
        (the shunt voltage's sign). None if unreadable."""
        try:
            shunt = _swap16(self.bus.read_word_data(self.battery_addr, INA219_REG_SHUNT))
        except Exception:
            return None
        if shunt & 0x8000:
            shunt -= 0x10000
        return shunt > INA219_CHARGING_SHUNT

    def read_capacity(self):
        """ Read battery capacity (%) on RPI """
        if not IS_RPI or self.battery_chip in (None, "ina219"):
            return None
        try:
            soc = self.bus.read_word_data(self.battery_addr, MAX17040_REG_SOC)
            swapped = ((soc & 0xFF) << 8) | (soc >> 8)
            capacity = swapped / 256
            return max(0.0, min(100.0, capacity))
        except Exception as e:
            self._warn_once("capacity", f"Capacity read error: {e}")
            return None

    def _read_ups_lite_charging(self):
        """UPS-Lite: GPIO4 high while on external power. None if unavailable."""
        if not self._gpio_ready:
            return None
        try:
            return bool(self._gpio.input(UPS_LITE_POWER_GPIO))
        except Exception:
            return None

    def _read_android_battery(self):
        """Battery level on Android. Returns (percent, charging) or None.

        Prefers plyer; falls back to reading the sticky ACTION_BATTERY_CHANGED
        intent directly through pyjnius when plyer is missing or broken.
        """
        try:
            from plyer import battery  # type: ignore
            status = battery.status
            percent = status.get("percentage")
            if percent is not None:
                return float(percent), bool(status.get("isCharging"))
        except Exception:
            pass

        try:
            from jnius import autoclass  # type: ignore
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")
            IntentFilter = autoclass("android.content.IntentFilter")
            BatteryManager = autoclass("android.os.BatteryManager")
            activity = PythonActivity.mActivity
            intent_filter = IntentFilter(Intent.ACTION_BATTERY_CHANGED)
            # Sticky broadcast: registerReceiver(None, filter) returns it
            battery_status = activity.registerReceiver(None, intent_filter)
            if battery_status is None:
                return None
            level = battery_status.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
            scale = battery_status.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
            status = battery_status.getIntExtra(BatteryManager.EXTRA_STATUS, -1)
            if level < 0 or scale <= 0:
                return None
            charging = status in (BatteryManager.BATTERY_STATUS_CHARGING,
                                  BatteryManager.BATTERY_STATUS_FULL)
            return level * 100.0 / scale, charging
        except Exception:
            return None

    def _read_gauge(self):
        """The Pi's battery chip: its level, or, where the chip gives none (an
        INA219) or its level fails to read, the level from its voltage
        (battery_range). Returns (percent, charging) or None."""
        voltage = self.read_voltage()  # also feeds the voltage-trend charging fallback
        if self.battery_chip == "ina219":
            charging = self._read_ina219_charging()
            if charging is not None:
                self.charging = charging
        else:
            gpio_charging = self._read_ups_lite_charging()
            if gpio_charging is not None:
                self.charging = gpio_charging
        capacity = self.read_capacity()
        if capacity is None:
            capacity = self.voltage_range.level(voltage)
        if capacity is None:
            return None
        return capacity, self.charging

    def _read_power_supply(self):
        """Linux (/sys/class/power_supply): a battery's capacity, or the level
        from its voltage when it reports only that. Returns (percent,
        charging) or None when there is no battery."""
        try:
            names = sorted(os.listdir(POWER_SUPPLY_DIR))
        except OSError:
            return None
        battery = None
        plugged = False
        for name in names:
            folder = os.path.join(POWER_SUPPLY_DIR, name)
            kind = _read_text(os.path.join(folder, "type"))
            if kind == "Battery":
                # scope "Device": a gamepad's or a mouse's battery, not the system's
                if (battery is None and _read_text(os.path.join(folder, "present")) != "0"
                        and _read_text(os.path.join(folder, "scope")) != "Device"):
                    battery = folder
            elif kind in ("Mains", "USB", "USB_C", "USB_PD"):
                plugged = plugged or _read_text(os.path.join(folder, "online")) == "1"
        if battery is None:
            return None
        status = _read_text(os.path.join(battery, "status"))
        charging = status in ("Charging", "Full") or (status != "Discharging" and plugged)
        capacity = _read_text(os.path.join(battery, "capacity"))
        try:
            return max(0.0, min(100.0, float(capacity))), charging
        except (TypeError, ValueError):
            pass
        for field in ("voltage_now", "voltage_avg"):
            microvolts = _read_text(os.path.join(battery, field))
            try:
                level = self.voltage_range.level(int(microvolts) / 1_000_000)
            except (TypeError, ValueError):
                continue
            if level is not None:
                return level, charging
        return None

    @staticmethod
    def _read_psutil():
        """Windows, macOS (and Linux's fallback): (percent, plugged in) or
        None when there is no battery."""
        if not HAS_PSUTIL:
            return None
        try:
            stats = psutil.sensors_battery()
        except Exception:
            return None
        if stats is None or stats.percent is None:
            return None
        return float(stats.percent), stats.power_plugged is True

    def get_battery_info(self):
        """(percent, charging), or None when there is no battery to read:
        the clock then shows no battery."""
        if IS_ANDROID:
            info = self._read_android_battery()
        elif self.battery_chip is not None:
            info = self._read_gauge()
        else:
            info = self._read_power_supply() if IS_LINUX else None
            if info is None:
                info = self._read_psutil()
        if info is None:
            return None
        self.battery_percent, self.charging = info
        return info

    def test_battery(self):
        """ Run continuous battery monitoring """
        if IS_RPI:
            self.quick_start()  # Initialize fuel gauge

        while True:
            voltage = self.read_voltage()
            capacity = self.read_capacity()

            print("++++++++++++++++++++")
            print(f"?? Voltage: {voltage:.2f}V" if voltage else "Voltage Read Error")
            print(f"?? Battery: {capacity:.1f}%" if capacity else "Capacity Read Error")
            print("++++++++++++++++++++")

            time.sleep(2)

    def init_bmi160(self):
        if not IS_RPI:
            return
        try:
            self.bus.write_byte_data(self.bmi160_addr, 0x7E, 0xB6)  # Reset sensor
            time.sleep(0.1)
            self.bus.write_byte_data(self.bmi160_addr, 0x40, 0x28)  # Set range
            self.bus.write_byte_data(self.bmi160_addr, 0x41, 0x03)  # Set bandwidth
            self.bus.write_byte_data(self.bmi160_addr, 0x7E, 0x11)  # Enable accelerometer
            time.sleep(0.1)
        except Exception:
            self.valid = False

    def read_accel(self):
        if not self.valid or not IS_RPI:
            return 0.0, 0.0, 1.0  # Default Z-axis down
        try:
            data = self.bus.read_i2c_block_data(self.bmi160_addr, 0x12, 6)
            x = struct.unpack('<h', bytes(data[0:2]))[0]
            y = struct.unpack('<h', bytes(data[2:4]))[0]
            z = struct.unpack('<h', bytes(data[4:6]))[0]
            factor = 16384.0
            return x / factor, y / factor, z / factor
        except Exception:
            return None, None, None