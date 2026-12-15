import json
import socket
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from src import h264_receiver as receiver_module
from src.h264_receiver import H264Receiver


class _FakeCodec:
    def __init__(self) -> None:
        self.thread_type = ""

    def parse(self, data: bytes):
        return []


def _fake_av():
    codec = _FakeCodec()
    return SimpleNamespace(
        CodecContext=SimpleNamespace(create=lambda *args: codec),
        AVError=Exception,
        FFmpegError=Exception,
        error=SimpleNamespace(FFmpegError=Exception),
    )


class TestH264Receiver(unittest.TestCase):
    def test_control_patch_and_rejected_clients(self):
        patches = []
        receiver = H264Receiver(
            "127.0.0.1",
            0,
            pipeline=SimpleNamespace(),
            control_port=0,
            on_remote_patch=patches.append,
            initial_settings={"width": 854, "height": 480},
            enable_bluetooth=False,
            is_client_allowed=lambda ip: ip == "127.0.0.1",
        )
        with mock.patch.object(receiver_module, "av", _fake_av()):
            receiver.start()
            try:
                ctrl_port = receiver._ctrl_sock.getsockname()[1]
                with socket.create_connection(
                    ("127.0.0.1", ctrl_port), timeout=2.0
                ) as client:
                    client.settimeout(2.0)
                    initial = b""
                    while b"\n" not in initial:
                        initial += client.recv(4096)
                    self.assertEqual(
                        json.loads(initial.split(b"\n", 1)[0].decode("utf-8"))["width"],
                        854,
                    )
                    client.sendall(b'{"rotation": 90}\nnot-json\n')
                    deadline = time.monotonic() + 2.0
                    while not patches and time.monotonic() < deadline:
                        time.sleep(0.02)
                self.assertEqual(patches, [{"rotation": 90}])

                receiver.is_client_allowed = lambda ip: False
                data_port = receiver._server_sock.getsockname()[1]
                with socket.create_connection(
                    ("127.0.0.1", data_port), timeout=2.0
                ) as client:
                    client.settimeout(2.0)
                    self.assertEqual(client.recv(1), b"")
                self.assertEqual(receiver.active_clients, 0)
            finally:
                receiver.stop()

    def test_focus_command_is_broadcast(self):
        receiver = H264Receiver(
            "127.0.0.1",
            0,
            pipeline=SimpleNamespace(),
            control_port=0,
            initial_settings={"width": 854},
            enable_bluetooth=False,
            is_client_allowed=lambda ip: ip == "127.0.0.1",
        )
        with mock.patch.object(receiver_module, "av", _fake_av()):
            receiver.start()
            try:
                ctrl_port = receiver._ctrl_sock.getsockname()[1]
                with socket.create_connection(
                    ("127.0.0.1", ctrl_port), timeout=2.0
                ) as client:
                    client.settimeout(2.0)
                    buf = b""
                    while buf.count(b"\n") < 1:
                        buf += client.recv(4096)
                    receiver.send_focus_command(42.5)
                    while buf.count(b"\n") < 2:
                        buf += client.recv(4096)
                    lines = buf.split(b"\n")
                    payload = json.loads(lines[1].decode("utf-8"))
                    self.assertEqual(payload["type"], "focus_command")
                    self.assertEqual(payload["position"], 42.5)
            finally:
                receiver.stop()

    def test_oversized_control_line_disconnects(self):
        receiver = H264Receiver(
            "127.0.0.1",
            0,
            pipeline=SimpleNamespace(),
            control_port=0,
            initial_settings={"width": 854},
            enable_bluetooth=False,
            is_client_allowed=lambda ip: ip == "127.0.0.1",
        )
        with mock.patch.object(receiver_module, "av", _fake_av()):
            receiver.start()
            try:
                ctrl_port = receiver._ctrl_sock.getsockname()[1]
                with socket.create_connection(
                    ("127.0.0.1", ctrl_port), timeout=2.0
                ) as client:
                    client.settimeout(2.0)
                    initial = b""
                    while b"\n" not in initial:
                        initial += client.recv(4096)
                    client.sendall(b"x" * (receiver_module.MAX_CONTROL_LINE_BYTES + 1))
                    deadline = time.monotonic() + 3.0
                    closed = False
                    while time.monotonic() < deadline:
                        try:
                            if client.recv(1) == b"":
                                closed = True
                                break
                        except socket.timeout:
                            continue
                        except OSError:
                            closed = True
                            break
                    self.assertTrue(closed)
            finally:
                receiver.stop()

    def test_idle_h264_client_is_disconnected(self):
        receiver = H264Receiver(
            "127.0.0.1",
            0,
            pipeline=SimpleNamespace(),
            control_port=0,
            enable_bluetooth=False,
        )
        with (
            mock.patch.object(receiver_module, "av", _fake_av()),
            mock.patch.object(receiver_module, "H264_IDLE_TIMEOUT", 0.2),
        ):
            receiver.start()
            try:
                data_port = receiver._server_sock.getsockname()[1]
                with socket.create_connection(
                    ("127.0.0.1", data_port), timeout=2.0
                ) as client:
                    client.settimeout(2.0)
                    connect_deadline = time.monotonic() + 2.0
                    while (
                        receiver.active_clients == 0
                        and time.monotonic() < connect_deadline
                    ):
                        time.sleep(0.02)
                    self.assertEqual(receiver.active_clients, 1)
                    deadline = time.monotonic() + 3.0
                    while receiver.active_clients != 0 and time.monotonic() < deadline:
                        time.sleep(0.05)
                    self.assertEqual(receiver.active_clients, 0)
            finally:
                receiver.stop()


if __name__ == "__main__":
    unittest.main()
