"""Per-connection H.264 decode loop for one TCP/Bluetooth client.

Owns the PyAV decoder for a single client socket: parses Annex-B NAL units,
decodes frames to BGR, feeds them to the pipeline, and reports transport
statistics back to the receiver through callbacks. It never references the
receiver or the window, so there are no circular imports -- the receiver
remains the owner of all shared state.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Callable
from typing import Any

try:
    import av  # type: ignore
except ImportError:  # pragma: no cover - handled gracefully at runtime
    av = None

from .pipeline import FramePipeline

H264_IDLE_TIMEOUT = 5.0


def _decode_error_types() -> tuple[type[BaseException], ...]:
    if av is None:
        return (Exception,)
    candidates = [getattr(av, "FFmpegError", None), getattr(av, "AVError", None)]
    error_module = getattr(av, "error", None)
    if error_module is not None:
        candidates.append(getattr(error_module, "FFmpegError", None))
    types = tuple(dict.fromkeys(c for c in candidates if isinstance(c, type)))
    return types or (Exception,)


_AV_DECODE_ERRORS = _decode_error_types()


class H264Stream:
    """Decode one incoming H.264 connection until it closes or idle times out."""

    def __init__(
        self,
        conn: socket.socket,
        is_tcp: bool,
        pipeline: FramePipeline,
        stop_event: threading.Event,
        *,
        on_preview_jpeg: Callable[[bytes], None] | None = None,
        on_register: Callable[[socket.socket, str, str], None],
        on_unregister: Callable[[socket.socket], None],
        on_add_bytes: Callable[[int], None],
        on_set_kbps: Callable[[float], None],
        on_set_decode_ms: Callable[[float], None],
        idle_timeout: float = H264_IDLE_TIMEOUT,
        av_module: Any = None,
    ) -> None:
        self.conn = conn
        self.is_tcp = is_tcp
        self.pipeline = pipeline
        self.stop_event = stop_event
        self.idle_timeout = idle_timeout
        self.av = av_module if av_module is not None else av
        self.on_preview_jpeg = on_preview_jpeg
        self.on_register = on_register
        self.on_unregister = on_unregister
        self.on_add_bytes = on_add_bytes
        self.on_set_kbps = on_set_kbps
        self.on_set_decode_ms = on_set_decode_ms

    def _peer_name(self) -> str:
        try:
            peer_raw = self.conn.getpeername()
        except OSError:
            return ""
        return (
            str(peer_raw[0])
            if isinstance(peer_raw, tuple) and peer_raw
            else str(peer_raw)
        )

    def run(self) -> None:
        transport = "TCP" if self.is_tcp else "Bluetooth"
        peer = self._peer_name()
        self.on_register(self.conn, transport, peer)
        try:
            if self.is_tcp:
                self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                try:
                    self.conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                except OSError:
                    pass
            self.conn.settimeout(min(2.0, self.idle_timeout))
            codec = self.av.CodecContext.create("h264", "r")
            codec.thread_type = "AUTO"
            win_bytes = 0
            win_start = time.monotonic()
            last_data = time.monotonic()

            while not self.stop_event.is_set():
                try:
                    data = self.conn.recv(65536)
                except TimeoutError:
                    if time.monotonic() - last_data > self.idle_timeout:
                        break
                    continue
                if not data:
                    break
                last_data = time.monotonic()
                nbytes = len(data)
                self.on_add_bytes(nbytes)
                win_bytes += nbytes
                now = time.monotonic()
                elapsed = now - win_start
                if elapsed >= 1.0:
                    self.on_set_kbps(round((win_bytes * 8.0) / (elapsed * 1000.0), 1))
                    win_bytes = 0
                    win_start = now

                for packet in codec.parse(data):
                    t0 = time.monotonic()
                    try:
                        frames = codec.decode(packet)
                    except _AV_DECODE_ERRORS:
                        continue
                    for frame in frames:
                        bgr = frame.to_ndarray(format="bgr24")
                        preview_jpeg = self.pipeline.process_bgr(bgr)
                        self.on_set_decode_ms(
                            round((time.monotonic() - t0) * 1000.0, 1)
                        )
                        if self.on_preview_jpeg is not None and preview_jpeg:
                            self.on_preview_jpeg(preview_jpeg)
        except OSError:
            pass
        finally:
            self.on_unregister(self.conn)
            try:
                self.conn.close()
            except OSError:
                pass
