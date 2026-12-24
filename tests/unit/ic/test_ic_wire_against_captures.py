# -*- coding: utf-8 -*-
"""An Omnipet iC pet sends what the real device sends for its slot.

Packets 1-3 of every native capture on record (the Digimon Database's IC
ledger, one per slot, and three slots only `utilities/DIGIROM/battles2.txt`
has), against the packets `pet_to_digimon` + `ICDevice` build for the
module's record at that slot with its devices.json number (2026-11-06):

    packet 1   the device version (its two low bits) and the index
    packet 2   the Field and strength byte (the top nibble is the charge's Kind)
    packet 3   the Mini-mode Power (the top nibble is the weapon)

Packet 4 is the charge's pattern and packet 5 the check: neither is the
slot's. Every capture here carried no weapon.

10X Garbagemon (index 19) sends Field 4, Dark (capture 2408), where the
Master Book's profile says Machine/Mutant: the module took the capture on
2026-12-17 (utilities/IC/ic_db_captures_20261217.py; the owner's readings
outrank the books), so its packet 2 is held here like any other.

The Burst's index names no slot: it sent index 6 for Candlemon, ShellNumemon
and Agumon (2026-11-26), so its packet 1 is held to the version only, and its
rows give the module's slot. Burst Agumon's packet 3 (28 against the 10X/20X
Agumon's 25) is not in `IC.MINI_POWER_BY_SLOT` yet.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ic_fixtures import ICCase  # noqa: E402

#: (module version, index, name, where read, packets 1-3 the device sent)
CAPTURES = [
    (1, 4, "Agumon", 753, "0047-4047-0197"),
    (1, 5, "ToyAgumon", 1704, "0057-4C47-0177"),
    (1, 6, "Gaomon", 2439, "0067-4257-0197"),
    (1, 7, "Lalamon", 752, "0077-4E57-0197"),
    (1, 9, "GeoGreymon", 2144, "0097-4087-0387"),
    (1, 11, "Gaogamon", 1701, "00B7-4297-0387"),
    (1, 12, "Sunflowmon", 793, "00C7-4E97-0387"),
    (1, 13, "Numemon", 1448, "00D7-4CA7-0357"),
    (1, 15, "Whamon", 1503, "00F7-44C7-0707"),
    (1, 16, "MachGaogamon", 2189, "0107-42D7-0727"),
    (1, 18, "Lilamon", 1447, "0127-4ED7-0727"),
    (1, 19, "Garbagemon", 2408, "0137-48E7-0687"),
    (1, 20, "ShineGreymon", "battles2.txt 2026-09-30 10:14", "C147-5107-0B37"),
    (1, 21, "Seraphimon", 2440, "0157-4707-0B27"),
    (1, 22, "MirageGaogamon", "battles2.txt 2026-09-30 10:16", "C167-5317-0B37"),
    (1, 23, "Creepymon", 1504, "0177-4927-0B47"),
    (1, 24, "Rosemon", 1608, "0187-4F17-0B37"),
    (1, 25, "Ouryumon", 1661, "0197-5147-0F07"),
    (1, 26, "BanchoLeomon", 2441, "01A7-4347-0E07"),
    (1, 27, "PlatinumNumemon", 1534, "01B7-5D67-0D07"),
    (2, 2, "Chapmon", 2407, "1027-4437-0057"),
    (2, 3, "Kyaromon", 2216, "1037-4637-0057"),
    (2, 4, "Falcomon", 2143, "1047-4A47-0197"),
    (2, 5, "Elecmon", 2226, "1057-4257-0177"),
    (2, 6, "Kamemon", 1703, "1067-4457-0197"),
    (2, 7, "Kudamon", 754, "1077-4647-0197"),
    (2, 9, "Peckmon", 2126, "1097-4A87-0387"),
    (2, 11, "Gawappamon", 792, "10B7-4497-0387"),
    (2, 12, "Reppamon", 1702, "10C7-4687-0387"),
    (2, 13, "Bakemon", 2071, "10D7-4CA7-0357"),
    (2, 14, "Crowmon", 1536, "10E7-4AC7-0727"),
    (2, 15, "WarGrowlmon", 1582, "10F7-50E7-0707"),
    (2, 16, "Shaujinmon", 1595, "1107-54E7-0727"),
    (2, 17, "Chirinmon", 1449, "1117-46C7-0727"),
    (2, 19, "Ravemon", "battles2.txt 2026-09-30 21:31", "D137-4B07-0B37"),
    (2, 20, "MetalGarurumon", 1627, "1147-5317-0B37"),
    (2, 21, "JumboGamemon", 1679, "1157-5517-0B27"),
    (2, 22, "Barbamon", 1505, "1167-4927-0B37"),
    (2, 23, "Kentaurosmon", 1537, "1177-4707-0B47"),
    (2, 24, "Chaosmon", 2168, "1187-5747-0F07"),
    (2, 25, "Darkdramon", 2098, "1197-5167-0E07"),
    (2, 26, "MarineAngemon", 1638, "11A7-5547-0D07"),
    (2, 27, "Agumon Expert", 2080, "11B7-4047-0A87"),
    (2, 28, "TonosamaMamemon", 2227, "11C7-5D57-0E07"),
    (3, 4, "Agumon", 2695, "2067-4047-01C7"),
    (3, 9, "Candlemon", 2672, "2067-4C57-0157"),
    (3, 15, "ShellNumemon", 2686, "2067-4CA7-0327"),
    (3, 21, "MegaSeadramon", 2732, "2067-44D7-0707"),
    (3, 24, "MirageGaogamon", 2932, "2067-4317-0B37"),
    # Burst forms, after the Air Signal (2026-12-02/03): no Aura on these
    (3, 50, "Leviamon", 2930, "2067-5967-0DF7"),
    (3, 51, "Boltmon", 2931, "2067-5917-0E77"),
    (3, 53, "MirageGaogamon: Burst Mode", 2934, "2067-5357-0FF7"),
]

#: The Power the same slots sent on the Mini/Accel wire (the iC in its
#: compatibility mode; Database contributions, battles 31-50).
MINI_WIRE_POWER = {
    (0, 4): 25, (0, 7): 25, (0, 8): 22, (0, 9): 56, (0, 10): 55,
    (0, 15): 112, (0, 16): 114, (0, 17): 114, (0, 19): 104,
    (1, 3): 5, (1, 7): 25, (1, 8): 22, (1, 10): 55, (1, 12): 56, (1, 18): 104,
}

#: Fields the module and the capture disagree on, left to the owner.
KNOWN = {(3, 4): {"packet 3"}}
#: Module versions whose packet 1 index is not the slot (the Burst).
INDEX_NOT_SLOT = {3}


def words(text):
    return [int(p, 16) for p in text.split("-")]


class ICWireAgainstCaptures(ICCase):
    def ours(self, version, name):
        from battle.sim.battle_simulator import ICDevice
        from battle.sim.dcom_battle_simulator import pet_to_digimon
        pet = self.pet(name=name, version=version, device_version=version - 1, party=False)
        packets = ICDevice(pet_to_digimon(pet, "IC", 0)).generate_all_packets()
        return [int.from_bytes(p[:2], "big") for p in packets[:3]]

    def test_the_slot_is_the_one_on_record(self):
        for version, index, name, _where, _sent in CAPTURES:
            with self.subTest(name=name):
                self.assertEqual(self.ic.get_monster(name, version)["index"], index)

    def test_packets_1_to_3_are_the_devices(self):
        for version, index, name, where, sent in CAPTURES:
            with self.subTest(name=name, read=where):
                p1, p2, p3 = self.ours(version, name)
                d1, d2, d3 = words(sent)
                # The version's two low bits and the index; the device's own
                # flag bits are not ours to copy.
                self.assertEqual((p1 >> 12) & 0b11, (d1 >> 12) & 0b11, "packet 1 version")
                if version not in INDEX_NOT_SLOT:
                    self.assertEqual((p1 >> 4) & 0xFF, (d1 >> 4) & 0xFF, "packet 1 index")
                known = KNOWN.get((version, index), set())
                if "packet 2" not in known:
                    self.assertEqual((p2 >> 4) & 0xFF, (d2 >> 4) & 0xFF, "packet 2")
                if "packet 3" not in known:
                    self.assertEqual((p3 >> 4) & 0xFF, (d3 >> 4) & 0xFF, "packet 3")

    def test_packet_3_is_the_mini_wire_power(self):
        from battle.sim import protocol_constants
        table = protocol_constants.IC.MINI_POWER_BY_SLOT
        for (wire, index), power in MINI_WIRE_POWER.items():
            with self.subTest(wire=wire, index=index):
                self.assertEqual(table[wire][index], power)

    def test_every_raisable_slot_has_a_reading(self):
        """The 10X's 0-27 but 14 (no Digimon) and the 20X's 0-28."""
        from battle.sim import protocol_constants
        table = protocol_constants.IC.MINI_POWER_BY_SLOT
        self.assertEqual(sorted(table[0]), [i for i in range(28) if i != 14])
        self.assertEqual(sorted(table[1]), list(range(29)))

    def test_an_unread_slot_takes_its_stage(self):
        from battle.sim import protocol_constants
        ic = protocol_constants.IC
        self.assertEqual(ic.mini_power(2, 5, 4), ic.MINI_POWER_BY_STAGE[4])
        self.assertEqual(ic.mini_power(0, 14, 5), ic.MINI_POWER_BY_STAGE[5])
        self.assertEqual(ic.mini_power(1, 27, 3), 168)


if __name__ == "__main__":
    unittest.main()
