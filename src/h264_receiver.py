"""Low-latency TCP + Bluetooth RFCOMM server receiving Annex-B H.264 streams and control sync."""

from __future__ import annotations

import json
import socket
import threading
import time
from typing import Callable

try:
    import av  # type: ignore
except ImportError:  # pragma: no cover
    av = None

from .h264_stream import H264Stream
from .pipeline import FramePipeline

H264_IDLE_TIMEOUT = 5.0
MAX_CONTROL_LINE_BYTES = 64 * 1024


class H264Receiver:
    """Listens on TCP `port` and Bluetooth RFCOMM `bt_channel` for H.264 frames, plus `control_port`."""

    def __init__(
        self,
        host: str,
        port: int,
        pipeline: FramePipeline,
        on_preview_jpeg: Callable[[bytes], None] | None = None,
        control_port: int = 9001,
        on_remote_patch: Callable[[dict], None] | None = None,
        on_remote_capabilities: Callable[[dict], None] | None = None,
        initial_settings: dict | None = None,
        bt_channel: int = 4,
        enable_bluetooth: bool = True,
        is_client_allowed: Callable[[str], bool] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.control_port = control_port
        self.bt_channel = bt_channel
        self.enable_bluetooth = enable_bluetooth
        self.is_client_allowed = is_client_allowed
        self.pipeline = pipeline
        self.on_preview_jpeg = on_preview_jpeg
        self.on_remote_patch = on_remote_patch
        self.on_remote_capabilities = on_remote_capabilities
        self._latest_settings: dict = dict(initial_settings or {})
        self.active_clients: int = 0
        self.active_transport: str = ""
        self.active_peer: str = ""
        self.rx_kbps: float = 0.0
        self.total_bytes: int = 0
        self.decode_ms: float = 0.0
        self.bt_active: bool = False
        self.bt_error: str = ""

        self._stop_event = threading.Event()
        self._server_sock: socket.socket | None = None
        self._ctrl_sock: socket.socket | None = None
        self._bt_sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._ctrl_thread: threading.Thread | None = None
        self._bt_thread: threading.Thread | None = None
        self._ctrl_lock = threading.Lock()
        self._ctrl_clients: set[socket.socket] = set()
        self._state_lock = threading.Lock()
        self._active_connections: dict[socket.socket, tuple[str, str]] = {}
        self._client_socks: set[socket.socket] = set()
        self._client_threads: set[threading.Thread] = set()

    def start(self) -> None:
        if av is None:
            raise RuntimeError("PyAV (av) is required for native H.264 receiving")
        if self._thread is not None:
            return
        self._stop_event.clear()

        self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_sock.bind((self.host, self.port))
        self._server_sock.listen(2)
        self._server_sock.settimeout(0.5)
        self._thread = threading.Thread(
            target=self._accept_loop, name="H264Accept", daemon=True
        )
        self._thread.start()

        self._ctrl_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._ctrl_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._ctrl_sock.bind((self.host, self.control_port))
        self._ctrl_sock.listen(4)
        self._ctrl_sock.settimeout(0.5)
        self._ctrl_thread = threading.Thread(
            target=self._ctrl_accept_loop, name="CtrlAccept", daemon=True
        )
        self._ctrl_thread.start()

        self._start_bluetooth()

    def _start_bluetooth(self) -> None:
        if not self.enable_bluetooth:
            return
        if not hasattr(socket, "AF_BLUETOOTH") or not hasattr(socket, "BTPROTO_RFCOMM"):
            self.bt_error = "Bluetooth RFCOMM not supported by Python socket on this OS"
            return
        try:
            bt_sock = socket.socket(
                socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM
            )
            bt_sock.bind(("00:00:00:00:00:00", self.bt_channel))
            bt_sock.listen(1)
            bt_sock.settimeout(0.5)
            self._bt_sock = bt_sock
            self.bt_active = True
            self.bt_error = ""
            self._bt_thread = threading.Thread(
                target=self._bt_accept_loop, name="BTAccept", daemon=True
            )
            self._bt_thread.start()
        except OSError as exc:
            self.bt_active = False
            self.bt_error = str(exc)

    def stop(self) -> None:
        self._stop_event.set()
        for sock in (self._server_sock, self._ctrl_sock, self._bt_sock):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
        self._server_sock = None
        self._ctrl_sock = None
        self._bt_sock = None
        self.bt_active = False

        with self._state_lock:
            client_socks = list(self._client_socks)
            client_threads = list(self._client_threads)
        for c in client_socks:
            try:
                c.close()
            except OSError:
                pass
        with self._ctrl_lock:
            for c in list(self._ctrl_clients):
                try:
                    c.close()
                except OSError:
                    pass
            self._ctrl_clients.clear()

        for t in (self._thread, self._ctrl_thread, self._bt_thread):
            if t is not None:
                t.join(timeout=2.0)
        for t in client_threads:
            if t is not threading.current_thread():
                t.join(timeout=2.0)
        self._thread = None
        self._ctrl_thread = None
        self._bt_thread = None
        with self._state_lock:
            self._client_socks.clear()
            self._client_threads.clear()
            self._active_connections.clear()
            self._sync_active_stats_locked()

    def _peer_allowed(self, ip: str) -> bool:
        if self.is_client_allowed is None:
            return True
        return bool(self.is_client_allowed(ip))

    def _spawn_client(
        self, conn: socket.socket, target: Callable[..., None], args: tuple, name: str
    ) -> None:
        def run() -> None:
            try:
                target(*args)
            finally:
                with self._state_lock:
                    self._client_threads.discard(threading.current_thread())

        thread = threading.Thread(target=run, name=name, daemon=True)
        with self._state_lock:
            if self._stop_event.is_set():
                try:
                    conn.close()
                except OSError:
                    pass
                return
            self._client_socks.add(conn)
            self._client_threads.add(thread)
        thread.start()

    @property
    def control_clients(self) -> int:
        with self._ctrl_lock:
            return len(self._ctrl_clients)

    def _sync_active_stats_locked(self) -> None:
        self.active_clients = len(self._active_connections)
        if not self._active_connections:
            self.active_transport = ""
            self.active_peer = ""
            self.rx_kbps = 0.0
            self.decode_ms = 0.0
            return
        transport, peer = next(reversed(self._active_connections.values()))
        self.active_transport = transport
        self.active_peer = peer

    def _add_bytes(self, nbytes: int) -> None:
        with self._state_lock:
            self.total_bytes += nbytes

    def _set_kbps(self, kbps: float) -> None:
        with self._state_lock:
            self.rx_kbps = kbps

    def _set_decode_ms(self, ms: float) -> None:
        with self._state_lock:
            self.decode_ms = ms

    def _broadcast_control_line(self, line: bytes) -> None:
        with self._ctrl_lock:
            dead: list[socket.socket] = []
            for conn in self._ctrl_clients:
                try:
                    conn.sendall(line)
                except OSError:
                    dead.append(conn)
            for conn in dead:
                self._ctrl_clients.discard(conn)
                try:
                    conn.close()
                except OSError:
                    pass

    def send_settings(self, settings_dict: dict) -> None:
        """Broadcast updated settings as a JSON line to connected native Android clients."""
        self._latest_settings = dict(settings_dict)
        line = (json.dumps(settings_dict) + "\n").encode("utf-8")
        self._broadcast_control_line(line)

    def send_focus_command(self, position: float) -> None:
        line = (
            json.dumps({"type": "focus_command", "position": round(float(position), 3)})
            + "\n"
        ).encode("utf-8")
        self._broadcast_control_line(line)

    def _ctrl_accept_loop(self) -> None:
        while not self._stop_event.is_set() and self._ctrl_sock is not None:
            try:
                conn, addr = self._ctrl_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            peer_ip = str(addr[0]) if isinstance(addr, tuple) and addr else str(addr)
            if not self._peer_allowed(peer_ip):
                try:
                    conn.close()
                except OSError:
                    pass
                continue
            self._spawn_client(conn, self._handle_ctrl_client, (conn,), "CtrlClient")

    def _handle_ctrl_client(self, conn: socket.socket) -> None:
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.settimeout(2.0)
        with self._ctrl_lock:
            self._ctrl_clients.add(conn)
            if self._latest_settings:
                try:
                    conn.sendall(
                        (json.dumps(self._latest_settings) + "\n").encode("utf-8")
                    )
                except OSError:
                    pass

        buf = b""
        try:
            while not self._stop_event.is_set():
                try:
                    chunk = conn.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    raw_line, buf = buf.split(b"\n", 1)
                    if len(raw_line) > MAX_CONTROL_LINE_BYTES:
                        return
                    raw_line = raw_line.strip()
                    if not raw_line:
                        continue
                    try:
                        patch = json.loads(raw_line.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    if isinstance(patch, dict):
                        if patch.get("type") == "capabilities":
                            if self.on_remote_capabilities is not None:
                                self.on_remote_capabilities(patch)
                        elif self.on_remote_patch is not None:
                            self.on_remote_patch(patch)
                if len(buf) > MAX_CONTROL_LINE_BYTES:
                    break
        except OSError:
            pass
        finally:
            with self._ctrl_lock:
                self._ctrl_clients.discard(conn)
            with self._state_lock:
                self._client_socks.discard(conn)
            try:
                conn.close()
            except OSError:
                pass

    def _accept_loop(self) -> None:
        while not self._stop_event.is_set() and self._server_sock is not None:
            try:
                conn, addr = self._server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            peer_ip = str(addr[0]) if isinstance(addr, tuple) and addr else str(addr)
            if not self._peer_allowed(peer_ip):
                try:
                    conn.close()
                except OSError:
                    pass
                continue
            self._spawn_client(
                conn, self._handle_h264_socket, (conn, True), "H264Client"
            )

    def _bt_accept_loop(self) -> None:
        while not self._stop_event.is_set() and self._bt_sock is not None:
            try:
                conn, _addr = self._bt_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self._spawn_client(
                conn, self._handle_h264_socket, (conn, False), "BTH264Client"
            )

    def _handle_h264_socket(self, conn: socket.socket, is_tcp: bool) -> None:
        """Decode one H.264 connection via :class:`H264Stream`.

        The receiver owns all shared state; the stream only reports back through
        callbacks, so there are no circular imports.
        """

        def on_register(c: socket.socket, transport: str, peer: str) -> None:
            with self._state_lock:
                self._active_connections[c] = (transport, peer)
                self._sync_active_stats_locked()

        def on_unregister(c: socket.socket) -> None:
            with self._state_lock:
                self._active_connections.pop(c, None)
                self._client_socks.discard(c)
                self._sync_active_stats_locked()

        stream = H264Stream(
            conn,
            is_tcp,
            self.pipeline,
            self._stop_event,
            idle_timeout=H264_IDLE_TIMEOUT,
            av_module=av,
            on_preview_jpeg=self.on_preview_jpeg,
            on_register=on_register,
            on_unregister=on_unregister,
            on_add_bytes=self._add_bytes,
            on_set_kbps=self._set_kbps,
            on_set_decode_ms=self._set_decode_ms,
        )
        try:
            stream.run()
        except OSError:
            pass
