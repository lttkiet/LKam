"""Configuration and shared stream state for LKam."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

RotationAngle = Literal[0, 90, 180, 270]
FacingMode = Literal["environment", "user"]

VALID_ROTATIONS: tuple[int, ...] = (0, 90, 180, 270)
VALID_FACINGS: tuple[str, ...] = ("environment", "user")
VALID_FEATURE_MODES: tuple[str, ...] = ("hardware_auto", "software_auto", "manual")
VALID_FOCUS_TARGETS: tuple[str, ...] = ("face", "center")
VALID_FRAMINGS: tuple[str, ...] = (
    "fit",
    "fill",
    "fill-top",
    "fill-bottom",
    "fill-left",
    "fill-right",
    "stretch",
)
VALID_OVERLAY_POSITIONS: tuple[str, ...] = (
    "top-left",
    "top-center",
    "top-right",
    "middle-left",
    "center",
    "middle-right",
    "bottom-left",
    "bottom-center",
    "bottom-right",
)
RESOLUTION_PRESETS: dict[str, tuple[int, int]] = {
    "360p": (640, 360),
    "480p": (854, 480),
    "720p": (1280, 720),
    "1080p": (1920, 1080),
}


@dataclass
class AppConfig:
    """Server and output configuration."""

    host: str = "0.0.0.0"
    h264_port: int = 9000
    control_port: int = 9001
    discovery_port: int = 9002
    bt_channel: int = 4
    enable_bluetooth: bool = True
    width: int = 854
    height: int = 480
    fps: int = 30
    enable_vcam: bool = True
    vcam_device: str | None = None
    output_dir: Path = field(default_factory=lambda: Path.home() / "Videos" / "LKam")


@dataclass
class StreamSettings:
    """Mutable runtime camera & transform settings."""

    width: int = 854
    height: int = 480
    fps: int = 30
    quality: int = 65
    facing: FacingMode = "environment"
    flip_h: bool = False
    flip_v: bool = False
    rotation: int = 0
    torch: bool = False
    brightness: int = 0
    contrast: float = 1.0
    saturation: float = 1.0
    zoom: float = 1.0
    zoom_x: float = 0.5
    zoom_y: float = 0.5
    sharpness: float = 0.0
    grayscale: bool = False
    framing: str = "fit"
    overlay_text: str = ""
    overlay_position: str = "bottom-left"
    overlay_opacity: int = 80
    overlay_timestamp: bool = False
    overlay_logo: bool = False
    overlay_frame_border: bool = False
    overlay_lower_third: bool = False
    privacy_blur: bool = False
    denoise: bool = False
    exposure_mode: str = "hardware_auto"
    exposure_value: int = 50
    balance_mode: str = "hardware_auto"
    balance_temperature: int = 5000
    focus_mode: str = "hardware_auto"
    focus_value: int = 50
    focus_target: str = "face"
    streaming: bool = False

    def __post_init__(self) -> None:
        self._lock = threading.RLock()

    def update(self, patch: dict) -> dict:
        """Apply validated partial updates and return the updated dict."""
        with self._lock:
            self._apply_patch(patch)
            return self.to_dict()

    def _apply_patch(self, patch: dict) -> None:
        if (
            "width" in patch
            and isinstance(patch["width"], int)
            and 160 <= patch["width"] <= 3840
        ):
            self.width = patch["width"]
        if (
            "height" in patch
            and isinstance(patch["height"], int)
            and 120 <= patch["height"] <= 2160
        ):
            self.height = patch["height"]
        if "fps" in patch and isinstance(patch["fps"], int) and 1 <= patch["fps"] <= 60:
            self.fps = patch["fps"]
        if (
            "quality" in patch
            and isinstance(patch["quality"], int)
            and 10 <= patch["quality"] <= 100
        ):
            self.quality = patch["quality"]
        if "facing" in patch and patch["facing"] in VALID_FACINGS:
            self.facing = patch["facing"]
        if "flip_h" in patch and isinstance(patch["flip_h"], bool):
            self.flip_h = patch["flip_h"]
        if "flip_v" in patch and isinstance(patch["flip_v"], bool):
            self.flip_v = patch["flip_v"]
        if "rotation" in patch and patch["rotation"] in VALID_ROTATIONS:
            self.rotation = int(patch["rotation"])
        if "torch" in patch and isinstance(patch["torch"], bool):
            self.torch = patch["torch"]
        if "brightness" in patch and isinstance(patch["brightness"], (int, float)):
            self.brightness = max(-100, min(100, int(patch["brightness"])))
        if "contrast" in patch and isinstance(patch["contrast"], (int, float)):
            self.contrast = round(max(0.5, min(2.0, float(patch["contrast"]))), 2)
        if "saturation" in patch and isinstance(patch["saturation"], (int, float)):
            self.saturation = round(max(0.0, min(2.0, float(patch["saturation"]))), 2)
        if "zoom" in patch and isinstance(patch["zoom"], (int, float)):
            self.zoom = round(max(1.0, min(3.0, float(patch["zoom"]))), 2)
        if "zoom_x" in patch and isinstance(patch["zoom_x"], (int, float)):
            self.zoom_x = round(max(0.0, min(1.0, float(patch["zoom_x"]))), 2)
        if "zoom_y" in patch and isinstance(patch["zoom_y"], (int, float)):
            self.zoom_y = round(max(0.0, min(1.0, float(patch["zoom_y"]))), 2)
        if "sharpness" in patch and isinstance(patch["sharpness"], (int, float)):
            self.sharpness = round(max(0.0, min(2.0, float(patch["sharpness"]))), 2)
        if "grayscale" in patch and isinstance(patch["grayscale"], bool):
            self.grayscale = patch["grayscale"]
        if "framing" in patch and patch["framing"] in VALID_FRAMINGS:
            self.framing = patch["framing"]
        if "overlay_text" in patch and isinstance(patch["overlay_text"], str):
            self.overlay_text = patch["overlay_text"][:120]
        if (
            "overlay_position" in patch
            and patch["overlay_position"] in VALID_OVERLAY_POSITIONS
        ):
            self.overlay_position = patch["overlay_position"]
        if "overlay_opacity" in patch and isinstance(patch["overlay_opacity"], int):
            self.overlay_opacity = max(0, min(100, patch["overlay_opacity"]))
        for key in (
            "overlay_timestamp",
            "overlay_logo",
            "overlay_frame_border",
            "overlay_lower_third",
            "privacy_blur",
            "denoise",
        ):
            if key in patch and isinstance(patch[key], bool):
                setattr(self, key, patch[key])
        if "exposure_mode" in patch and patch["exposure_mode"] in VALID_FEATURE_MODES:
            self.exposure_mode = patch["exposure_mode"]
        if "exposure_value" in patch and isinstance(patch["exposure_value"], int):
            self.exposure_value = max(0, min(100, patch["exposure_value"]))
        if "balance_mode" in patch and patch["balance_mode"] in VALID_FEATURE_MODES:
            self.balance_mode = patch["balance_mode"]
        if "balance_temperature" in patch and isinstance(
            patch["balance_temperature"], int
        ):
            self.balance_temperature = max(
                2000, min(10000, patch["balance_temperature"])
            )
        if "focus_mode" in patch and patch["focus_mode"] in VALID_FEATURE_MODES:
            self.focus_mode = patch["focus_mode"]
        if "focus_value" in patch and isinstance(patch["focus_value"], int):
            self.focus_value = max(0, min(100, patch["focus_value"]))
        if "focus_target" in patch and patch["focus_target"] in VALID_FOCUS_TARGETS:
            self.focus_target = patch["focus_target"]
        if "streaming" in patch and isinstance(patch["streaming"], bool):
            self.streaming = patch["streaming"]

    def to_dict(self) -> dict:
        with self._lock:
            return asdict(self)
