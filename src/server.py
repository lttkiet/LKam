"""Native receiver & discovery coordinator for LKam."""

from __future__ import annotations

import secrets
from collections.abc import Callable

from . import adb
from .config import AppConfig, StreamSettings
from .discovery import DiscoveryService
from .h264_receiver import H264Receiver
from .local_camera import CameraSource, LocalCameraSource
from .network import get_lan_ips
from .pipeline import FramePipeline


class WebcamServer:
    """Coordinates H.264 TCP/Bluetooth receiving, control sync, and UDP Wi-Fi discovery."""

    def __init__(
        self, config: AppConfig, settings: StreamSettings, pipeline: FramePipeline
    ) -> None:
        self.config = config
        self.settings = settings
        self.pipeline = pipeline
        self._h264_receiver: H264Receiver | None = None
        self._discovery: DiscoveryService | None = None
        self._local_camera = LocalCameraSource(pipeline)
        self._phone_capabilities: dict = {"resolutions": [], "fps": []}
        self._fallback_pairing_code = f"{secrets.randbelow(1000000):06d}"
        self.on_remote_settings: Callable[[dict], None] | None = None
        pipeline.on_focus_command = self._on_focus_command

    def _on_focus_command(self, position: float) -> None:
        if self._local_camera.active:
            self._local_camera.apply_focus_command(position)
            return
        if self._h264_receiver is not None and self._h264_receiver.control_clients > 0:
            self._h264_receiver.send_focus_command(position)

    def notify_settings_changed(self) -> None:
        """Broadcast current settings to connected native Android clients."""
        data = self.settings.to_dict()
        if self._h264_receiver is not None:
            self._h264_receiver.send_settings(data)
        self._local_camera.apply_controls(data)

    def _on_native_patch(self, patch: dict) -> None:
        if patch.get("streaming") is True:
            self.stop_local_camera()
        updated = self.settings.update(patch)
        self.notify_settings_changed()
        if self.on_remote_settings is not None:
            self.on_remote_settings(updated)

    def start_local_camera(self, source: CameraSource) -> None:
        if self.settings.streaming:
            updated = self.settings.update({"streaming": False})
            self.notify_settings_changed()
            if self.on_remote_settings is not None:
                self.on_remote_settings(updated)
        self.pipeline.reset_software_focus()
        self._local_camera.start(
            source,
            self.settings.width,
            self.settings.height,
            self.settings.fps,
            self.settings.to_dict(),
        )

    def set_manual_controls(self, support: dict, ranges: dict | None = None) -> None:
        self.pipeline.set_manual_hardware_support(support)
        if ranges is not None:
            self._local_camera.set_manual_ranges(ranges)

    def stop_local_camera(self) -> None:
        self._local_camera.stop()

    def local_camera_active(self) -> bool:
        return self._local_camera.active

    def phone_control_clients(self) -> int:
        if self._h264_receiver is None:
            return 0
        return self._h264_receiver.control_clients

    def phone_capabilities(self) -> dict:
        return self._phone_capabilities

    def _on_phone_capabilities(self, payload: dict) -> None:
        resolutions: list[list[int]] = []
        for item in payload.get("resolutions") or []:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            try:
                width = int(item[0])
                height = int(item[1])
            except (TypeError, ValueError):
                continue
            if width > 0 and height > 0:
                pair = [width, height]
                if pair not in resolutions:
                    resolutions.append(pair)
        fps_values: list[int] = []
        for value in payload.get("fps") or []:
            try:
                fps = int(value)
            except (TypeError, ValueError):
                continue
            if fps > 0 and fps not in fps_values:
                fps_values.append(fps)
        fps_values.sort()
        auto_controls = payload.get("auto_controls")
        manual_controls = payload.get("manual_controls")
        if resolutions and fps_values:
            self._phone_capabilities = {
                "resolutions": resolutions,
                "fps": fps_values,
                "auto_controls": auto_controls
                if isinstance(auto_controls, dict)
                else {},
                "manual_controls": manual_controls
                if isinstance(manual_controls, dict)
                else {},
            }

    def local_camera_status(self) -> dict:
        return self._local_camera.status()

    def _is_peer_allowed(self, ip: str) -> bool:
        if ip in ("127.0.0.1", "::1"):
            return True
        if self._discovery is None:
            return False
        return self._discovery.is_ip_approved(ip)

    def confirm_wifi_phone(self, ip: str) -> bool:
        """Approve a discovered Wi-Fi phone and send a connect invitation."""
        if self._discovery is None:
            return False
        return self._discovery.approve_phone(ip)

    def new_pairing_code(self) -> str:
        if self._discovery is None:
            self._fallback_pairing_code = f"{secrets.randbelow(1000000):06d}"
            return self._fallback_pairing_code
        return self._discovery.new_pairing_code()

    def pairing_code(self) -> str:
        if self._discovery is None:
            return self._fallback_pairing_code
        return self._discovery.pairing_code()

    def get_full_status(self) -> dict:
        """Return full status dict including transport, ports, and discovered Wi-Fi phones."""
        lan_ips = get_lan_ips()
        status = self.pipeline.get_status()
        native_clients = (
            self._h264_receiver.active_clients if self._h264_receiver else 0
        )
        active_transport = (
            self._h264_receiver.active_transport
            if (native_clients > 0 and self._h264_receiver)
            else ""
        )
        active_peer = (
            self._h264_receiver.active_peer
            if (native_clients > 0 and self._h264_receiver)
            else ""
        )
        local_status = self._local_camera.status()
        local_active = bool(local_status["active"])
        if local_active:
            active_transport = "Local Camera"
            active_peer = str(local_status["source"] or "")

        status.update(
            {
                "phone_clients": native_clients,
                "control_clients": self._h264_receiver.control_clients
                if self._h264_receiver
                else 0,
                "phone_capabilities": self._phone_capabilities,
                "native_clients": native_clients,
                "active_transport": active_transport,
                "active_peer": active_peer,
                "local_camera_active": local_active,
                "local_camera_source": local_status["source"],
                "local_camera_error": local_status["error"],
                "codec": (
                    "Local Camera (OpenCV)"
                    if local_active
                    else "H.264 (PyAV)"
                    if native_clients > 0
                    else "Idle"
                ),
                "rx_kbps": self._h264_receiver.rx_kbps if self._h264_receiver else 0.0,
                "total_bytes": self._h264_receiver.total_bytes
                if self._h264_receiver
                else 0,
                "decode_ms": self._h264_receiver.decode_ms
                if self._h264_receiver
                else 0.0,
                "h264_port": self.config.h264_port,
                "control_port": self.config.control_port,
                "native_usb_addr": f"127.0.0.1:{self.config.h264_port}",
                "native_wifi_addrs": [
                    f"{ip}:{self.config.h264_port}" for ip in lan_ips
                ],
                "bt_active": self._h264_receiver.bt_active
                if self._h264_receiver
                else False,
                "bt_channel": self.config.bt_channel,
                "bt_error": self._h264_receiver.bt_error if self._h264_receiver else "",
                "discovered_phones": self._discovery.get_discovered_phones()
                if self._discovery
                else [],
                "lan_ips": lan_ips,
                "adb_available": adb.find_adb() is not None,
                "scrcpy_available": adb.find_scrcpy() is not None,
            }
        )
        return status

    def start_sync(self) -> None:
        discovery = DiscoveryService(
            discovery_port=self.config.discovery_port,
            h264_port=self.config.h264_port,
            control_port=self.config.control_port,
        )
        self._discovery = discovery
        discovery.start()
        receiver = H264Receiver(
            self.config.host,
            self.config.h264_port,
            self.pipeline,
            control_port=self.config.control_port,
            on_remote_patch=self._on_native_patch,
            on_remote_capabilities=self._on_phone_capabilities,
            initial_settings=self.settings.to_dict(),
            bt_channel=self.config.bt_channel,
            enable_bluetooth=self.config.enable_bluetooth,
            is_client_allowed=self._is_peer_allowed,
        )
        self._h264_receiver = receiver
        try:
            receiver.start()
        except Exception:
            self._h264_receiver = None
            discovery.stop()
            self._discovery = None
            raise

    def stop_sync(self) -> None:
        if self._discovery is not None:
            self._discovery.stop()
            self._discovery = None
        if self._h264_receiver is not None:
            self._h264_receiver.stop()
            self._h264_receiver = None
        self._local_camera.stop()
        self.pipeline.close()
