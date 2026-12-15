import unittest
from types import SimpleNamespace
from unittest import mock

from src.config import AppConfig, StreamSettings
from src.server import WebcamServer


class _FakePipeline:
    def __init__(self) -> None:
        self.closed = False

    def get_status(self) -> dict:
        return {"connected": False, "settings": {}}

    def close(self) -> None:
        self.closed = True


class TestServer(unittest.TestCase):
    def test_remote_patch_updates_settings_and_notifies_listener(self):
        settings = StreamSettings()
        server = WebcamServer(AppConfig(), settings, _FakePipeline())
        received = []
        server.on_remote_settings = received.append

        server._on_native_patch({"rotation": 180, "streaming": True})

        self.assertEqual(settings.rotation, 180)
        self.assertTrue(settings.streaming)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["rotation"], 180)

    def test_peer_approval_and_status_assembly(self):
        server = WebcamServer(AppConfig(), StreamSettings(), _FakePipeline())
        self.assertTrue(server._is_peer_allowed("127.0.0.1"))
        self.assertFalse(server._is_peer_allowed("192.168.1.50"))

        server._discovery = SimpleNamespace(
            get_discovered_phones=lambda: [{"ip": "192.168.1.50"}],
            is_ip_approved=lambda ip: ip == "192.168.1.50",
        )
        self.assertTrue(server._is_peer_allowed("192.168.1.50"))

        with (
            mock.patch("src.server.get_lan_ips", return_value=["192.168.1.10"]),
            mock.patch("src.server.adb.find_adb", return_value=None),
            mock.patch("src.server.adb.find_scrcpy", return_value=None),
        ):
            status = server.get_full_status()
        self.assertEqual(status["h264_port"], 9000)
        self.assertEqual(status["native_wifi_addrs"], ["192.168.1.10:9000"])
        self.assertEqual(status["discovered_phones"], [{"ip": "192.168.1.50"}])
        self.assertFalse(status["adb_available"])


if __name__ == "__main__":
    unittest.main()
