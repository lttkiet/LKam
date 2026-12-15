import unittest

from src.adb import parse_adb_devices


class TestAdb(unittest.TestCase):
    def test_parse_adb_devices(self):
        sample = (
            "List of devices attached\n"
            "* daemon started successfully\n"
            "R5CR1234567\tdevice usb:1-2 product:panther model:Pixel_7 device:panther transport_id:1\n"
            "emulator-5554\toffline\n"
        )
        devices = parse_adb_devices(sample)
        self.assertEqual(len(devices), 2)
        self.assertEqual(devices[0].serial, "R5CR1234567")
        self.assertEqual(devices[0].state, "device")
        self.assertEqual(devices[0].model, "Pixel_7")
        self.assertEqual(devices[0].product, "panther")
        self.assertEqual(devices[1].state, "offline")


if __name__ == "__main__":
    unittest.main()
