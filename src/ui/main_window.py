"""Main native desktop window for the LKam desktop app."""

from __future__ import annotations

import socket
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QImage,
    QKeyEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import adb
from ..config import AppConfig, StreamSettings
from ..face_detector import face_detection_available
from ..pipeline import FramePipeline
from ..server import WebcamServer
from .connect_card import ConnectCard
from .controls_card import ControlsCard, sync_from_settings
from .preview import PreviewLabel
from .settings_dialog import SettingsOverlay
from .source_card import SourceCard
from .styles import (
    ACCENT,
    BG,
    BORDER,
    DANGER,
    DANGER_TEXT,
    GREEN,
    TEXT,
    TEXT_MUTED,
)
from .tech_card import TechCard
from .widgets import (
    Icon,
    IconButton,
    LabeledSlider,
    PillLabel,
    section_label,
)


def _fmt_hms(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _fmt_mmss(seconds: float) -> str:
    total = max(0, int(seconds))
    minutes, secs = divmod(total, 60)
    return f"{minutes:02d}:{secs:02d}"


def _res_tag(width: int, height: int) -> str:
    known = {
        (1920, 1080): "1080p",
        (1280, 720): "720p",
        (1024, 768): "768p",
        (960, 720): "720p",
        (854, 480): "480p",
        (720, 480): "480p",
        (640, 360): "360p",
        (640, 480): "480p",
    }
    return known.get((width, height), f"{width}×{height}")


def _hud_res(width: int, height: int, fps: float) -> str:
    tag = _res_tag(width, height)
    sep = "" if tag.endswith("p") else "@"
    return f"{tag}{sep}{round(fps)}"


def _default_vcam_device() -> str:
    return "LKam Virtual Camera" if sys.platform.startswith("win") else "/dev/video2"


def _display_path(path: Any) -> str:
    try:
        raw = str(path)
        home = str(Path.home())
        if raw.lower().startswith(home.lower()):
            raw = "~" + raw[len(home) :]
        return raw.replace("\\", "/")
    except (AttributeError, TypeError, ValueError):
        return str(path)


class ToastBanner(QFrame):
    """Bottom-right notification toast for the recording screen."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setFixedSize(360, 56)
        self.setStyleSheet(
            "QWidget#Toast { background-color: #0f211d; border: 1px solid #1f6b5c; border-radius: 10px; }"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)
        self.icon = Icon("check", 18, ACCENT)
        lay.addWidget(self.icon)
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        self.title = QLabel("")
        self.title.setStyleSheet("color: #f4f7fb; font-size: 11px; font-weight: 600;")
        self.subtitle = QLabel("")
        self.subtitle.setStyleSheet("color: #aab4c4; font-size: 9px;")
        text_col.addWidget(self.title)
        text_col.addWidget(self.subtitle)
        lay.addLayout(text_col, stretch=1)
        self.hide()

    def show_message(
        self, title: str, subtitle: str = "", error: bool = False, warning: bool = False
    ) -> None:
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        self.subtitle.setVisible(bool(subtitle))
        if error:
            self.setStyleSheet(
                "QWidget#Toast { background-color: #2a1216; border: 1px solid #ff4d5e; border-radius: 10px; }"
            )
            self.icon.name = "warning"
            self.icon.color = DANGER
        elif warning:
            self.setStyleSheet(
                "QWidget#Toast { background-color: #2b2210; border: 1px solid #f5b942; border-radius: 10px; }"
            )
            self.icon.name = "warning"
            self.icon.color = QColor("#f5b942").name()
        else:
            self.setStyleSheet(
                "QWidget#Toast { background-color: #0f211d; border: 1px solid #1f6b5c; border-radius: 10px; }"
            )
            self.icon.name = "check"
            self.icon.color = ACCENT
        self.icon.update()
        self.adjustSize()
        self.setFixedSize(360, 56)
        self.show()
        self.raise_()
        if self.parentWidget() is not None:
            self.move(
                self.parentWidget().width() - self.width() - 24,
                self.parentWidget().height() - self.height() - 24,
            )


class ClickScrim(QFrame):
    """Dimmed backdrop that closes the narrow rail overlay on click."""

    clicked = Signal()

    def mousePressEvent(self, event: Any) -> None:
        self.clicked.emit()
        super().mousePressEvent(event)


class HaloIcon(QWidget):
    """Halo/ring with a centered line icon."""

    def __init__(
        self,
        icon_name: str,
        color: str = "#4fe3c1",
        error: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.color = QColor(color)
        self.error = error
        self._base_icon = icon_name
        self._icon = Icon(icon_name, 44, color, stroke=1.8, parent=self)
        self._icon_size = 44
        self.resize_to(280)

    def resize_to(self, size: int) -> None:
        self.setFixedSize(size, size)
        self._icon_size = max(24, round(size * 44 / 280))
        self._icon.setFixedSize(self._icon_size, self._icon_size)
        self._icon.move(
            (size - self._icon_size) // 2,
            (size - self._icon_size) // 2,
        )
        self.update()

    def paintEvent(self, _event: Any) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        size = float(self.width())
        halo = QColor(self.color)
        halo.setAlpha(18 if not self.error else 20)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(0, 0, size, size))
        ring = QColor(self.color)
        ring.setAlpha(80 if not self.error else 120)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ring, 1.2))
        inset = size * 50.0 / 280.0
        p.drawEllipse(QRectF(inset, inset, size - 2 * inset, size - 2 * inset))
        p.end()


class VcamErrorOverlay(QWidget):
    """'Virtual camera unavailable' modal overlay."""

    def __init__(
        self,
        parent: QWidget,
        device: str,
        width: int = 1280,
        height: int = 720,
        on_retry: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.on_retry = on_retry
        is_windows = sys.platform.startswith("win")
        self.setObjectName("VcamErrorOverlay")
        self.setStyleSheet(
            "QWidget#VcamErrorOverlay { background-color: transparent; }"
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        card = QFrame()
        card.setObjectName("VcamErrorCard")
        card.setFixedWidth(428)
        card.setStyleSheet(
            "QFrame#VcamErrorCard { background-color: #10131a;"
            " border: 1px solid #374052; border-radius: 12px; }"
        )
        row.addWidget(card)
        row.addStretch()
        outer.addLayout(row)
        outer.addStretch()

        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(8)
        head = QHBoxLayout()
        title = QLabel("Virtual camera unavailable")
        title.setStyleSheet("color: #f4f7fb; font-size: 15px; font-weight: 600;")
        head.addWidget(title)
        head.addStretch()
        close = IconButton("close", 24, 14, "#aab4c4", object_name="IconButton")
        close.clicked.connect(self.hide)
        head.addWidget(close)
        lay.addLayout(head)
        if is_windows:
            body_text = (
                f"LKam could not open {device}. The native virtual camera driver "
                "is not installed or failed to start, so other apps cannot see the feed."
            )
            code_text = (
                "native\\windows\\build_vcam.bat\nnative\\windows\\install_vcam.bat"
            )
            hint_text = (
                "Run these once from the project folder, then restart LKam. "
                "The installer requests elevation."
            )
            retry_text = "Retry after installing"
        else:
            body_text = (
                f"LKam could not open {device}. The v4l2loopback kernel module "
                "is not loaded, so other apps cannot see the feed."
            )
            code_text = (
                "sudo modprobe v4l2loopback devices=1\n"
                f"v4l2-ctl --set-fmt-video=width={width},height={height},pixelformat=YUYV"
            )
            hint_text = (
                "You only need to run this once per boot. "
                "Some kernels load it automatically."
            )
            retry_text = "Retry after loading"
        body = QLabel(body_text)
        body.setStyleSheet("color: #aab4c4; font-size: 10px;")
        body.setWordWrap(True)
        lay.addWidget(body)
        lay.addSpacing(4)
        code_frame = QFrame()
        code_frame.setObjectName("InnerCard")
        cf_lay = QHBoxLayout(code_frame)
        cf_lay.setContentsMargins(12, 10, 8, 10)
        self.code_text = code_text
        code = QLabel(self.code_text)
        code.setStyleSheet(
            "color: #f4f7fb; font-size: 9px; font-family: 'Cascadia Mono', Consolas, monospace;"
        )
        cf_lay.addWidget(code, stretch=1)
        copy_icon = IconButton("save", 24, 14, "#aab4c4", object_name="IconButton")
        copy_icon.clicked.connect(self._copy)
        cf_lay.addWidget(copy_icon)
        lay.addWidget(code_frame)
        hint = QLabel(hint_text)
        hint.setStyleSheet("color: #aab4c4; font-size: 9px;")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addSpacing(6)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background-color: #262c3a;")
        lay.addWidget(line)
        lay.addSpacing(8)
        actions = QHBoxLayout()
        retry = QPushButton(retry_text)
        retry.setObjectName("LinkButton")
        retry.setCursor(Qt.PointingHandCursor)
        retry.clicked.connect(self._retry)
        actions.addWidget(retry)
        actions.addStretch()
        dismiss = QPushButton("Dismiss")
        dismiss.setObjectName("TopAction")
        dismiss.setFixedHeight(36)
        dismiss.clicked.connect(self.hide)
        actions.addWidget(dismiss)
        copy_btn = QPushButton("Copy command")
        copy_btn.setObjectName("Primary")
        copy_btn.setFixedHeight(36)
        copy_btn.clicked.connect(self._copy)
        actions.addWidget(copy_btn)
        lay.addLayout(actions)

    def paintEvent(self, _event: Any) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(4, 6, 10, 130))
        p.end()

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.code_text)

    def _retry(self) -> None:
        if self.on_retry is not None:
            self.on_retry()
        self.hide()


class MainWindow(QMainWindow):
    """Native desktop window for the LKam desktop app."""

    frame_signal = Signal()
    toast_signal = Signal(str)
    remote_settings_signal = Signal(dict)
    adb_devices_signal = Signal(str)
    adb_device_list_signal = Signal(list)
    camera_sources_signal = Signal(list)
    capabilities_signal = Signal(dict)

    def __init__(
        self,
        config: AppConfig,
        settings: StreamSettings,
        pipeline: FramePipeline,
        server: WebcamServer,
        initial_camera: str | None = None,
    ) -> None:
        super().__init__()
        self.config = config
        self.settings = settings
        self.pipeline = pipeline
        self.server = server
        self._syncing_ui = False
        self._stream_button_state: bool | None = None
        self._adb_has_devices = False
        self._adb_device_list: list[Any] = []
        self._cameras_scanned = False
        self._scanning_cameras = False
        self._source_user_selected = False
        self._discovered_camera_labels: list[str] = []
        self._camera_labels_by_source: dict[object, str] = {}
        self._capabilities_key: tuple | None = None
        self._auto_support = {
            "auto_white_balance": True,
            "auto_exposure": True,
            "auto_focus": True,
        }
        self._manual_support = {
            "exposure": True,
            "balance": True,
            "focus": False,
        }
        self._frame_lock = threading.Lock()
        self._pending_frame: tuple[bytes, int, int] | None = None
        self._frame_signal_pending = False
        self._face_detection_available = face_detection_available()
        self._wifi_phone_ips: list[str] = []
        self._active_nav = "video"
        self._grid_on = False
        self._safe_area_on = False
        self._stream_started_at: float | None = None
        self._recording_started_at: float | None = None
        self._last_status: dict = {}
        self._toast_serial = 0
        self.settings_overlay: SettingsOverlay | None = None
        self._first_run_mode = True
        self._error_mode = False
        self._retry_failed_mode = False
        self._reconnecting_mode = False
        self._vcam_recovered = False
        self._vcam_error_active = False
        self._had_phone_stream = False
        self._event_log: list[tuple[str, str, str]] = []
        self._vcam_error_dismissed = False
        self._vcam_had_error = False
        self._vcam_overlay: VcamErrorOverlay | None = None
        self._vcam_card_active = False
        self._compact_mode: bool | None = None
        self._tier: str | None = None
        self._dense = False
        self._short = False
        self._narrow_mode = False
        self._narrow_rail_open = False
        self._narrow_scrim: ClickScrim | None = None
        self._compact_hide: list[QWidget] = []
        self._retry_failed_at = ""
        self._reconnect_attempt = 0
        self._nav_widgets: dict[str, tuple[QPushButton, Icon, QLabel, QLabel]] = {}
        self._nav_bars: dict[str, QFrame] = {}
        self._action_content: dict[QPushButton, tuple[Icon, QLabel]] = {}

        self.setWindowTitle("LKam")
        self._fit_to_screen()
        self.setMinimumSize(800, 600)
        self.setStyleSheet(self._stylesheet())

        self.frame_signal.connect(self._deliver_pending_frame)
        self.toast_signal.connect(self._set_toast)
        self.remote_settings_signal.connect(self._on_remote_settings)
        self.adb_devices_signal.connect(self._set_adb_devices)
        self.adb_device_list_signal.connect(self._set_adb_device_list)
        self.camera_sources_signal.connect(self._set_camera_sources)
        self.capabilities_signal.connect(self._on_capabilities_probed)
        self.pipeline.on_rgb_frame = self._enqueue_frame
        self.server.on_remote_settings = self.remote_settings_signal.emit

        self._build_ui()
        self._sync_controls_from_settings()
        self._sync_preview_flags()

        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._refresh_status)
        self._status_timer.start(750)
        self._adb_timer = QTimer(self)
        self._adb_timer.timeout.connect(self._refresh_adb_devices)
        self._adb_timer.start(5000)
        self._refresh_adb_devices()
        self._refresh_camera_sources()
        self._refresh_status()
        if initial_camera is not None:
            self._set_custom_source(initial_camera)
            self._toggle_stream()

    def _stylesheet(self) -> str:
        from .styles import DARK_STYLE

        return DARK_STYLE

    # -- window framing -----------------------------------------------------

    def _fit_to_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1440, 900)
            return
        avail = screen.availableGeometry()
        width = min(1440, max(1040, int(avail.width() * 0.95)))
        height = min(900, max(660, int(avail.height() * 0.9)))
        self.resize(width, height)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.move(
                self.width() - self.toast.width() - 24,
                self.height() - self.toast.height() - 24,
            )
        if self.settings_overlay is not None and self.settings_overlay.isVisible():
            self.settings_overlay.setGeometry(self.centralWidget().rect())
        if self._vcam_overlay is not None and self._vcam_overlay.isVisible():
            self._vcam_overlay.setGeometry(self.centralWidget().rect())
        self._update_compact_mode()
        if self._narrow_mode and self._narrow_rail_open:
            self._position_narrow_rail()

    def _update_compact_mode(self) -> None:
        if not hasattr(self, "sidebar") or not hasattr(self, "content_layout"):
            return
        width = self.width()
        height = self.height()
        tier = "wide" if width >= 1220 else ("compact" if width >= 1000 else "narrow")
        dense = height < 860
        short = height < 640
        if tier == self._tier and dense == self._dense and short == self._short:
            return
        old_tier = self._tier
        self._tier = tier
        self._dense = dense
        self._short = short
        compact = tier != "wide"
        narrow = tier == "narrow"
        self._compact_mode = compact
        self._narrow_mode = narrow

        if tier == "wide":
            self.sidebar.setFixedWidth(232)
            self.rail_stack.setFixedWidth(360)
            self.content_layout.setContentsMargins(24, 24, 24, 24)
            self.content_layout.setSpacing(24)
            self._ensure_rail_docked()
            for widget in self._compact_hide:
                widget.show()
            for _btn, _icon, lbl, _badge in self._nav_widgets.values():
                lbl.show()
            self.settings_lbl.show()
            self.settings_cmd.show()
        else:
            self.sidebar.setFixedWidth(72)
            self.rail_stack.setFixedWidth(320)
            self.content_layout.setContentsMargins(16, 16, 16, 16)
            self.content_layout.setSpacing(16)
            for widget in self._compact_hide:
                widget.hide()
            for _btn, _icon, lbl, badge in self._nav_widgets.values():
                lbl.hide()
                badge.hide()
            self.settings_lbl.hide()
            self.settings_cmd.hide()
            if narrow:
                self._move_rail_to_overlay()
            else:
                self._ensure_rail_docked()
        if hasattr(self, "controls_card"):
            self.controls_card.set_layout_metrics(compact, dense)
        if hasattr(self, "preview"):
            self.preview.setMinimumHeight(160 if short else 220)
        if hasattr(self, "_first_run_halo"):
            self._first_run_halo.resize_to(160 if dense else 280)
            self._error_halo.resize_to(160 if dense else 280)
        if hasattr(self, "_route_frame"):
            self._route_frame.setFixedSize(310 if compact else 356, 34)
        if hasattr(self, "btn_narrow_rail"):
            self.btn_narrow_rail.setVisible(narrow)
            if not narrow:
                self._narrow_rail_open = False
        if hasattr(self, "lbl_screen_subtitle"):
            self.lbl_screen_subtitle.setVisible(not narrow)
        if hasattr(self, "btn_help_top"):
            self.btn_help_top.setVisible(
                not narrow and not self._first_run_mode and not self._error_mode
            )
        self._update_nav_styles()
        if old_tier == "narrow" and not narrow:
            self._ensure_rail_docked()

    def _move_rail_to_overlay(self) -> None:
        if self.rail_stack.parentWidget() is self.centralWidget():
            self.rail_stack.hide()
            return
        self.content_layout.removeWidget(self.rail_stack)
        self.rail_stack.setParent(self.centralWidget())
        self.rail_stack.hide()
        self._narrow_rail_open = False

    def _ensure_rail_docked(self) -> None:
        if self.rail_stack.parentWidget() is not self.content_widget:
            if self.rail_stack.parentWidget() is not None:
                self.rail_stack.setParent(self.content_widget)
            self.content_layout.addWidget(self.rail_stack)
        if self._narrow_scrim is not None:
            self._narrow_scrim.hide()
        self.rail_stack.setFixedWidth(360 if self._tier == "wide" else 320)
        self.rail_stack.show()

    def _position_narrow_rail(self) -> None:
        central = self.centralWidget()
        if central is None:
            return
        margin = 12
        width = min(320, max(240, central.width() - margin * 2))
        top = 84
        height = max(240, central.height() - top - margin)
        self.rail_stack.setGeometry(
            central.width() - width - margin, top, width, height
        )
        if self._narrow_scrim is not None:
            self._narrow_scrim.setGeometry(
                0, 72, central.width(), max(0, central.height() - 72)
            )

    def _show_narrow_rail(self) -> None:
        if not self._narrow_mode:
            return
        self._narrow_rail_open = True
        central = self.centralWidget()
        if central is not None:
            if self._narrow_scrim is None:
                self._narrow_scrim = ClickScrim(central)
                self._narrow_scrim.setStyleSheet(
                    "background-color: rgba(4, 6, 10, 150); border: none;"
                )
                self._narrow_scrim.clicked.connect(self._hide_narrow_rail)
            self._narrow_scrim.show()
            self._narrow_scrim.raise_()
        self._position_narrow_rail()
        self.rail_stack.show()
        self.rail_stack.raise_()

    def _hide_narrow_rail(self) -> None:
        self._narrow_rail_open = False
        if self._narrow_scrim is not None:
            self._narrow_scrim.hide()
        if self._narrow_mode:
            self.rail_stack.hide()

    def _toggle_narrow_rail(self) -> None:
        if self._narrow_rail_open:
            self._hide_narrow_rail()
        else:
            self._show_narrow_rail()

    # -- generic UI helpers -------------------------------------------------

    def _make_action_button(
        self,
        icon_name: str,
        text: str,
        object_name: str,
        height: int = 36,
    ) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName(object_name)
        btn.setFixedHeight(height)
        btn.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(btn)
        lay.setContentsMargins(14, 0, 14, 0)
        lay.setSpacing(8)
        icon = Icon(icon_name, 16, self._button_fg(object_name))
        icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        label = QLabel(text)
        label.setStyleSheet(
            f"color: {self._button_fg(object_name)}; font-size: 12px; font-weight: 600;"
        )
        label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(icon)
        lay.addWidget(label)
        font = QFont("Inter")
        font.setPixelSize(12)
        font.setWeight(QFont.DemiBold)
        text_width = QFontMetrics(font).horizontalAdvance(text)
        extra = 52 if icon_name else 30
        btn.setFixedWidth(max(84, text_width + extra))
        self._action_content[btn] = (icon, label)
        return btn

    def _button_fg(self, object_name: str, icon_color: str | None = None) -> str:
        if icon_color:
            return icon_color
        if object_name in ("TopDanger", "TopPrimary"):
            return BG
        if object_name in ("DangerOutline", "TopRecordActive"):
            return DANGER_TEXT
        return TEXT

    def _set_button_content(
        self,
        btn: QPushButton,
        icon_name: str,
        text: str,
        object_name: str,
        icon_color: str | None = None,
    ) -> None:
        changed = btn.objectName() != object_name
        if changed:
            btn.setObjectName(object_name)
            btn.setStyle(btn.style())
        icon, label = self._action_content[btn]
        if icon.name != icon_name:
            icon.name = icon_name
        icon.setVisible(bool(icon_name))
        fg = self._button_fg(object_name, icon_color)
        icon.set_color(fg)
        icon.update()
        label.setText(text)
        label.setStyleSheet(f"color: {fg}; font-size: 12px; font-weight: 600;")
        if btn not in (
            getattr(self, "btn_rec_stop", None),
            getattr(self, "btn_rec_snapshot", None),
            getattr(self, "btn_open_folder", None),
        ):
            font = QFont("Inter")
            font.setPixelSize(12)
            font.setWeight(QFont.DemiBold)
            text_width = QFontMetrics(font).horizontalAdvance(text)
            extra = 52 if icon_name else 30
            btn.setFixedWidth(max(84, text_width + extra))

    def _make_nav_button(self, key: str, label: str, icon_name: str) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("NavButton")
        btn.setCheckable(True)
        btn.setFixedHeight(36)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip(label)
        lay = QHBoxLayout(btn)
        lay.setContentsMargins(14, 0, 12, 0)
        lay.setSpacing(10)
        icon = Icon(icon_name, 16, TEXT_MUTED)
        icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lbl = QLabel(label)
        lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        badge = QLabel("")
        badge.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        badge.setStyleSheet("color: #4fe3c1; font-size: 8px; font-weight: 600;")
        badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        badge.hide()
        lay.addWidget(icon)
        lay.addWidget(lbl, stretch=1)
        lay.addWidget(badge)
        bar = QFrame(btn)
        bar.setGeometry(0, 7, 3, 22)
        bar.setStyleSheet("background-color: #4fe3c1; border-radius: 1px;")
        bar.hide()
        btn.clicked.connect(lambda _=False, k=key: self._on_nav_clicked(k))
        self._nav_widgets[key] = (btn, icon, lbl, badge)
        self._nav_bars[key] = bar
        return btn

    def _make_divider(self) -> QFrame:
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background-color: {BORDER};")
        return line

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.sidebar = self._build_sidebar()
        outer.addWidget(self.sidebar)

        workspace = QWidget()
        workspace.setObjectName("Workspace")
        ws_lay = QVBoxLayout(workspace)
        ws_lay.setContentsMargins(0, 0, 0, 0)
        ws_lay.setSpacing(0)
        self.topbar = self._build_topbar()
        ws_lay.addWidget(self.topbar)

        content = QWidget()
        content.setObjectName("PageContent")
        content_lay = QHBoxLayout(content)
        content_lay.setContentsMargins(24, 24, 24, 24)
        content_lay.setSpacing(24)
        self.content_layout = content_lay

        self.left_column = QWidget()
        self.left_column.setObjectName("LeftColumn")
        left_lay = QVBoxLayout(self.left_column)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(20)

        self.normal_left = QWidget()
        self.normal_left.setObjectName("LeftColumn")
        normal_lay = QVBoxLayout(self.normal_left)
        normal_lay.setContentsMargins(0, 0, 0, 0)
        normal_lay.setSpacing(20)

        self.preview = PreviewLabel(self.settings)
        self.preview.pan_changed.connect(self._on_preview_pan)
        self.preview.zoom_changed.connect(self._on_preview_zoom)
        self.preview.start_requested.connect(self._toggle_stream)
        self.preview.snapshot_requested.connect(self._take_snapshot)
        self.preview.record_requested.connect(self._toggle_recording)
        self.preview.fullscreen_requested.connect(self._toggle_fullscreen)
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        normal_lay.addWidget(self.preview, stretch=1)

        self.kpi_strip = self._build_kpi_strip()
        normal_lay.addWidget(self.kpi_strip)

        self.left_stack = QStackedWidget()
        self.left_stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.quick_card = self._build_quick_controls()
        self.rec_card = self._build_recording_card()
        self.vcam_card = self._build_vcam_card()
        self.left_stack.addWidget(self.quick_card)
        self.left_stack.addWidget(self.rec_card)
        self.left_stack.addWidget(self.vcam_card)
        self.left_stack.setFixedHeight(204)
        normal_lay.addWidget(self.left_stack)
        left_lay.addWidget(self.normal_left, stretch=1)

        self.first_run_left = self._build_first_run_left()
        self.first_run_left.hide()
        left_lay.addWidget(self.first_run_left, stretch=1)
        self.error_left = self._build_error_left()
        self.error_left.hide()
        left_lay.addWidget(self.error_left, stretch=1)
        self.left_scroll = QScrollArea()
        self.left_scroll.setWidgetResizable(True)
        self.left_scroll.setFrameShape(QFrame.NoFrame)
        self.left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.left_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
        )
        self.left_scroll.setWidget(self.left_column)
        self.left_scroll.setMinimumWidth(0)
        content_lay.addWidget(self.left_scroll, stretch=1)
        self.content_widget = content

        self.controls_card = ControlsCard(
            get_settings=lambda: self.settings,
            on_apply_patch=self._apply_patch,
        )
        self.controls_card.tabChanged.connect(self._on_rail_tab_changed)

        self.source_card = SourceCard(
            on_source_changed=self._on_source_changed,
            on_refresh=self._refresh_camera_sources,
            on_custom_edited=self._on_custom_source_edited,
        )
        self.connect_card = ConnectCard(
            on_adb_connect=self._adb_connect,
            on_adb_refresh=self._refresh_adb_devices,
            on_confirm_wifi=self._confirm_wifi,
        )
        self.tech_card = TechCard()

        self.rail_stack = QStackedWidget()
        self.rail_stack.setFixedWidth(360)
        self.rail_stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.sources_rail = self._build_sources_rail()
        self.telemetry_rail = self._build_telemetry_rail()
        self.connect_rail = self._build_connect_rail()
        self.blank_rail = QWidget()
        self.blank_rail.setStyleSheet("background: transparent;")
        self.rail_stack.addWidget(self.controls_card)
        self.rail_stack.addWidget(self.sources_rail)
        self.rail_stack.addWidget(self.telemetry_rail)
        self.rail_stack.addWidget(self.connect_rail)
        self.rail_stack.addWidget(self.blank_rail)
        content_lay.addWidget(self.rail_stack)

        self.content_widget = content
        ws_lay.addWidget(content, stretch=1)
        outer.addWidget(workspace, stretch=1)

        self.toast = ToastBanner(root)
        self._update_nav_styles()
        for combo in self.findChildren(type(self.controls_card.cmb_res)):
            combo.setSizeAdjustPolicy(
                combo.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(4)
        self._update_compact_mode()

    # -- sidebar ------------------------------------------------------------

    def _build_sidebar(self) -> QFrame:
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(232)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(0, 0, 0, 12)
        lay.setSpacing(0)

        brand_row = QWidget()
        brand_row.setFixedHeight(64)
        brand_lay = QHBoxLayout(brand_row)
        brand_lay.setContentsMargins(24, 0, 16, 0)
        brand_lay.setSpacing(8)
        brand_lay.addWidget(Icon("logo", 20, ACCENT))
        brand_title = self._label("LKam", "Brand")
        brand_ver = self._label("v1.0", "Version")
        brand_lay.addWidget(brand_title)
        brand_lay.addStretch()
        brand_lay.addWidget(brand_ver)
        self._compact_hide.extend([brand_title, brand_ver])
        lay.addWidget(brand_row)
        lay.addWidget(self._make_divider())

        ws_wrap = QWidget()
        self._compact_hide.append(ws_wrap)
        ws_lay = QHBoxLayout(ws_wrap)
        ws_lay.setContentsMargins(16, 14, 16, 12)
        ws_lay.setSpacing(0)
        ws_card = QFrame()
        ws_card.setObjectName("SidebarCard")
        ws_card.setFixedHeight(46)
        card_lay = QHBoxLayout(ws_card)
        card_lay.setContentsMargins(12, 0, 10, 0)
        card_lay.setSpacing(10)
        dot = QLabel("●")
        dot.setStyleSheet("color: #4fe3c1; font-size: 8px;")
        card_lay.addWidget(dot)
        ws_text = QVBoxLayout()
        ws_text.setContentsMargins(0, 4, 0, 4)
        ws_text.setSpacing(0)
        ws_text.addWidget(self._label(socket.gethostname(), "Strong"))
        ws_text.addWidget(self._label("This computer", "Hint"))
        card_lay.addLayout(ws_text, stretch=1)
        card_lay.addWidget(Icon("info", 16, TEXT_MUTED))
        ws_lay.addWidget(ws_card)
        lay.addWidget(ws_wrap)

        sec_wrap = QWidget()
        self._compact_hide.append(sec_wrap)
        sec_lay = QHBoxLayout(sec_wrap)
        sec_lay.setContentsMargins(24, 4, 16, 6)
        sec_lay.addWidget(section_label("WORKSPACE"))
        sec_lay.addStretch()
        lay.addWidget(sec_wrap)

        nav_wrap = QWidget()
        nav_lay = QVBoxLayout(nav_wrap)
        nav_lay.setContentsMargins(16, 0, 16, 0)
        nav_lay.setSpacing(4)
        nav_items = (
            ("video", "Video", "video"),
            ("sources", "Sources", "folder"),
            ("controls", "Controls", "sliders"),
            ("overlays", "Overlays", "layers"),
            ("telemetry", "Telemetry", "cpu"),
        )
        for key, text, icon in nav_items:
            nav_lay.addWidget(self._make_nav_button(key, text, icon))
        lay.addWidget(nav_wrap)

        div_wrap = QWidget()
        div_lay = QHBoxLayout(div_wrap)
        div_lay.setContentsMargins(16, 18, 16, 0)
        div_lay.addWidget(self._make_divider())
        lay.addWidget(div_wrap)

        sec_wrap2 = QWidget()
        self._compact_hide.append(sec_wrap2)
        sec_lay2 = QHBoxLayout(sec_wrap2)
        sec_lay2.setContentsMargins(24, 14, 16, 6)
        sec_lay2.addWidget(section_label("DEVICES"))
        sec_lay2.addStretch()
        lay.addWidget(sec_wrap2)

        self.device_list_widget = QWidget()
        self._compact_hide.append(self.device_list_widget)
        self.device_list_layout = QVBoxLayout(self.device_list_widget)
        self.device_list_layout.setContentsMargins(16, 0, 16, 0)
        self.device_list_layout.setSpacing(6)
        lay.addWidget(self.device_list_widget)

        lay.addStretch()

        vcam_wrap = QWidget()
        self._compact_hide.append(vcam_wrap)
        vcam_wrap_lay = QHBoxLayout(vcam_wrap)
        vcam_wrap_lay.setContentsMargins(16, 0, 16, 10)
        vcam_card = QFrame()
        vcam_card.setObjectName("SidebarCard")
        vcam_card.setFixedHeight(72)
        vc_lay = QVBoxLayout(vcam_card)
        vc_lay.setContentsMargins(12, 8, 12, 8)
        vc_lay.setSpacing(4)
        vc_lay.addWidget(self._label("Virtual camera", "Hint"))
        vc_row = QHBoxLayout()
        vc_row.setContentsMargins(0, 0, 0, 0)
        vc_row.setSpacing(6)
        self.lbl_vcam_dot = QLabel("●")
        self.lbl_vcam_dot.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 7px;")
        vc_row.addWidget(self.lbl_vcam_dot)
        self.lbl_vcam_status = QLabel("Not active")
        self.lbl_vcam_status.setStyleSheet("color: #aab4c4; font-size: 9px;")
        vc_row.addWidget(self.lbl_vcam_status, stretch=1)
        self.lbl_vcam_badge = QLabel("OFF")
        self.lbl_vcam_badge.setStyleSheet(
            "color: #aab4c4; font-size: 8px; font-weight: 600;"
        )
        vc_row.addWidget(self.lbl_vcam_badge)
        vc_lay.addLayout(vc_row)
        vcam_wrap_lay.addWidget(vcam_card)
        lay.addWidget(vcam_wrap)

        settings_btn = QPushButton()
        settings_btn.setObjectName("SettingsButton")
        settings_btn.setFixedHeight(34)
        settings_btn.setCursor(Qt.PointingHandCursor)
        settings_btn.setToolTip("Settings")
        sb_lay = QHBoxLayout(settings_btn)
        sb_lay.setContentsMargins(10, 0, 10, 0)
        sb_lay.setSpacing(10)
        sb_lay.addWidget(Icon("settings", 15, TEXT_MUTED))
        sb_lbl = QLabel("Settings")
        sb_lbl.setStyleSheet("color: #aab4c4; font-size: 11px;")
        sb_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        sb_lay.addWidget(sb_lbl, stretch=1)
        cmd_lbl = QLabel("Cmd")
        cmd_lbl.setStyleSheet("color: #6b7688; font-size: 8px;")
        cmd_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        sb_lay.addWidget(cmd_lbl)
        self.settings_lbl = sb_lbl
        self.settings_cmd = cmd_lbl
        settings_btn.clicked.connect(self._show_settings_dialog)
        sb_wrap = QWidget()
        sb_wrap_lay = QHBoxLayout(sb_wrap)
        sb_wrap_lay.setContentsMargins(16, 0, 16, 0)
        sb_wrap_lay.addWidget(settings_btn)
        lay.addWidget(sb_wrap)
        return side

    def _label(self, text: str, object_name: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName(object_name)
        return label

    def _build_topbar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(72)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(24, 0, 16, 0)
        lay.setSpacing(8)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 14, 0, 12)
        title_col.setSpacing(2)
        self.lbl_screen_title = QLabel("Live preview")
        self.lbl_screen_title.setObjectName("ScreenTitle")
        self.lbl_screen_subtitle = QLabel("No source connected")
        self.lbl_screen_subtitle.setObjectName("ScreenSubtitle")
        title_col.addWidget(self.lbl_screen_title)
        title_col.addWidget(self.lbl_screen_subtitle)
        lay.addLayout(title_col)
        lay.addStretch()

        self.action_box = QWidget()
        self.action_layout = QHBoxLayout(self.action_box)
        self.action_layout.setContentsMargins(0, 0, 0, 0)
        self.action_layout.setSpacing(8)
        self.btn_snapshot = self._make_action_button("", "Snapshot", "TopAction")
        self.btn_snapshot.clicked.connect(self._take_snapshot)
        self.btn_record = self._make_action_button(
            "record",
            "Record",
            "TopAction",
        )
        self.btn_record.clicked.connect(self._toggle_recording)
        self.btn_stream = self._make_action_button(
            "stop", "Stop streaming", "TopDanger"
        )
        self.btn_stream.clicked.connect(self._toggle_stream)
        for btn in (self.btn_snapshot, self.btn_record, self.btn_stream):
            self.action_layout.addWidget(btn)
        lay.addWidget(self.action_box)
        lay.addSpacing(8)

        self.pill_status = PillLabel("OFF", "PillIdle")
        self.pill_latency = PillLabel("0 ms", "PillTeal")
        self.pill_latency.hide()
        self.pill_rec = PillLabel("REC", "PillLive")
        self.pill_rec.hide()
        lay.addWidget(self.pill_status)
        lay.addWidget(self.pill_latency)
        lay.addWidget(self.pill_rec)
        lay.addSpacing(4)

        self.btn_narrow_rail = IconButton(
            "sliders", 32, 16, TEXT, object_name="IconButton"
        )
        self.btn_narrow_rail.setToolTip("Show controls")
        self.btn_narrow_rail.clicked.connect(self._toggle_narrow_rail)
        self.btn_narrow_rail.hide()
        self.btn_settings_top = IconButton(
            "settings", 32, 16, TEXT, object_name="IconButton"
        )
        self.btn_settings_top.setToolTip("Settings")
        self.btn_settings_top.clicked.connect(self._show_settings_dialog)
        self.btn_help_top = IconButton("help", 32, 16, TEXT, object_name="IconButton")
        self.btn_help_top.setToolTip("Keyboard shortcuts")
        self.btn_help_top.clicked.connect(self._show_help)
        lay.addWidget(self.btn_narrow_rail)
        lay.addWidget(self.btn_settings_top)
        lay.addWidget(self.btn_help_top)
        return bar

    def _build_kpi_strip(self) -> QFrame:
        strip = QFrame()
        strip.setObjectName("Card")
        strip.setFixedHeight(88)
        lay = QHBoxLayout(strip)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.kpi_values: list[QLabel] = []
        self.kpi_labels: list[QLabel] = []
        for i in range(4):
            cell = QWidget()
            cell_lay = QVBoxLayout(cell)
            cell_lay.setContentsMargins(20, 14, 16, 12)
            cell_lay.setSpacing(2)
            value = QLabel("—")
            value.setStyleSheet("color: #f4f7fb; font-size: 20px; font-weight: 700;")
            label = QLabel("OUTPUT")
            label.setStyleSheet(
                "color: #aab4c4; font-size: 9px; font-weight: 600; letter-spacing: 0.4px;"
            )
            cell_lay.addWidget(value)
            cell_lay.addWidget(label)
            lay.addWidget(cell, stretch=1)
            self.kpi_values.append(value)
            self.kpi_labels.append(label)
            if i < 3:
                div = QWidget()
                div_lay = QVBoxLayout(div)
                div_lay.setContentsMargins(0, 16, 0, 16)
                line = QFrame()
                line.setFixedWidth(1)
                line.setStyleSheet(f"background-color: {BORDER};")
                div_lay.addWidget(line)
                lay.addWidget(div)
        return strip

    def _build_quick_controls(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        card.setFixedHeight(204)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Quick controls")
        title.setStyleSheet("color: #f4f7fb; font-size: 13px; font-weight: 600;")
        header.addWidget(title)
        header.addStretch()
        reset = QPushButton("Reset")
        reset.setObjectName("LinkButton")
        reset.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #aab4c4;"
            " font-size: 11px; font-weight: 600; padding: 0px; }"
            "QPushButton:hover { color: #f4f7fb; }"
        )
        reset.setCursor(Qt.PointingHandCursor)
        reset.clicked.connect(self._reset_quick_controls)
        header.addWidget(reset)
        lay.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(28)

        slider_col = QWidget()
        slider_col.setMaximumWidth(360)
        slider_col.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sl_lay = QVBoxLayout(slider_col)
        sl_lay.setContentsMargins(0, 0, 0, 0)
        sl_lay.setSpacing(10)
        self.quick_zoom_widget = LabeledSlider(
            "Zoom", 10, 30, 10, fmt=lambda v: f"{v / 10:.1f}x", parent=slider_col
        )
        self.quick_bright_widget = LabeledSlider(
            "Brightness", -100, 100, 0, fmt=lambda v: f"{100 + v}%", parent=slider_col
        )
        self.quick_exposure_widget = LabeledSlider(
            "Exposure",
            0,
            100,
            50,
            fmt=lambda v: f"{(v - 50) / 50 * 2:+.1f} EV",
            parent=slider_col,
        )
        self.quick_zoom_widget.valueChanged.connect(
            lambda v: (
                None if self._syncing_ui else self._apply_patch({"zoom": v / 10.0})
            )
        )
        self.quick_bright_widget.valueChanged.connect(
            lambda v: None if self._syncing_ui else self._apply_patch({"brightness": v})
        )
        self.quick_exposure_widget.valueChanged.connect(
            lambda v: (
                None if self._syncing_ui else self._apply_patch({"exposure_value": v})
            )
        )
        sl_lay.addWidget(self.quick_zoom_widget)
        sl_lay.addWidget(self.quick_bright_widget)
        sl_lay.addWidget(self.quick_exposure_widget)
        body.addWidget(slider_col, stretch=5)

        right_col = QWidget()
        right_lay = QVBoxLayout(right_col)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(8)
        chip_grid = QGridLayout()
        chip_grid.setContentsMargins(0, 4, 0, 0)
        chip_grid.setHorizontalSpacing(8)
        chip_grid.setVerticalSpacing(10)
        self.chip_mirror = self._make_chip("Mirror")
        self.chip_low_light = self._make_chip("Low light")
        self.chip_auto_frame = self._make_chip("Auto frame")
        self.chip_grid = self._make_chip("Grid")
        self.chip_safe_area = self._make_chip("Safe area")
        self.chip_mirror.clicked.connect(
            lambda: self._apply_patch({"flip_h": self.chip_mirror.isChecked()})
        )
        self.chip_low_light.clicked.connect(
            lambda: self._apply_patch(
                {
                    "exposure_mode": "software_auto"
                    if self.chip_low_light.isChecked()
                    else "hardware_auto"
                }
            )
        )
        self.chip_auto_frame.clicked.connect(
            lambda: self._apply_patch(
                {"framing": "fill" if self.chip_auto_frame.isChecked() else "fit"}
            )
        )
        self.chip_grid.clicked.connect(self._on_grid_chip)
        self.chip_safe_area.clicked.connect(self._on_safe_area_chip)
        chip_grid.addWidget(self.chip_mirror, 0, 0)
        chip_grid.addWidget(self.chip_low_light, 0, 1)
        chip_grid.addWidget(self.chip_auto_frame, 1, 0)
        chip_grid.addWidget(self.chip_grid, 1, 1)
        right_lay.addLayout(chip_grid)
        right_lay.addStretch()
        self.quick_hint = QLabel(
            "Output: Zoom, Brightness, Exposure, Mirror.\n"
            "Grid preview-only · P start/stop · S snapshot · R record"
        )
        self.quick_hint.setObjectName("Hint")
        self.quick_hint.setWordWrap(True)
        right_lay.addWidget(self.quick_hint)
        body.addWidget(right_col, stretch=4)
        lay.addLayout(body)
        return card

    def _make_chip(self, text: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("Chip")
        btn.setCheckable(True)
        btn.setFixedHeight(28)
        btn.setCursor(Qt.PointingHandCursor)
        return btn

    def _build_recording_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        card.setFixedHeight(224)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("Recording")
        title.setStyleSheet("color: #f4f7fb; font-size: 13px; font-weight: 600;")
        header.addWidget(title)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {DANGER}; font-size: 9px;")
        header.addWidget(dot)
        self.lbl_rec_timer = QLabel("00:00:00")
        self.lbl_rec_timer.setStyleSheet("color: #aab4c4; font-size: 10px;")
        header.addWidget(self.lbl_rec_timer)
        header.addStretch()
        lay.addLayout(header)

        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        self.btn_rec_stop = self._make_action_button(
            "stop", "Stop recording", "DangerOutline", height=44
        )
        self.btn_rec_stop.setFixedWidth(190)
        self.btn_rec_stop.clicked.connect(self._toggle_recording)
        self.btn_rec_snapshot = self._make_action_button(
            "", "Snapshot", "TopAction", height=44
        )
        self.btn_rec_snapshot.setFixedWidth(150)
        self.btn_rec_snapshot.clicked.connect(self._take_snapshot)
        self.btn_open_folder = self._make_action_button(
            "folder", "Open folder", "TopAction", height=44
        )
        self.btn_open_folder.setFixedWidth(150)
        self.btn_open_folder.clicked.connect(self._open_output_folder)
        buttons.addWidget(self.btn_rec_stop)
        buttons.addWidget(self.btn_rec_snapshot)
        buttons.addWidget(self.btn_open_folder)
        buttons.addStretch()
        lay.addLayout(buttons)

        note1 = QLabel(
            "Stop recording saves the MP4 to "
            f"{_display_path(self.config.output_dir)} and keeps the stream live. "
            "Stopping the stream also ends an active recording."
        )
        note1.setStyleSheet("color: #aab4c4; font-size: 10px;")
        note1.setWordWrap(True)
        lay.addWidget(note1)
        note2 = QLabel(
            "Recordings capture the processed output, including active overlays and image adjustments."
        )
        note2.setStyleSheet("color: #aab4c4; font-size: 9px;")
        note2.setWordWrap(True)
        lay.addWidget(note2)
        return card

    def _build_vcam_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        card.setFixedHeight(224)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)
        title = QLabel("Output")
        title.setStyleSheet("color: #f4f7fb; font-size: 13px; font-weight: 600;")
        lay.addWidget(title)
        rows: list[tuple[str, QLabel]] = []
        for key in ("Virtual camera", "Device", "Affected apps"):
            row = QHBoxLayout()
            k = QLabel(key)
            k.setStyleSheet("color: #aab4c4; font-size: 10px;")
            row.addWidget(k)
            row.addStretch()
            v = QLabel("")
            v.setStyleSheet("color: #f4f7fb; font-size: 10px; font-weight: 600;")
            row.addWidget(v)
            lay.addLayout(row)
            rows.append((key, v))
        self.lbl_vcam_card_state = rows[0][1]
        self.lbl_vcam_card_device = rows[1][1]
        self.lbl_vcam_card_apps = rows[2][1]
        self.lbl_vcam_card_apps.setText("Zoom, Meet, OBS")
        lay.addSpacing(2)
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.btn_vcam_fix = QPushButton("Fix virtual camera")
        self.btn_vcam_fix.setObjectName("Primary")
        self.btn_vcam_fix.setFixedSize(190, 38)
        self.btn_vcam_fix.setCursor(Qt.PointingHandCursor)
        self.btn_vcam_fix.clicked.connect(self._on_vcam_card_action)
        bottom.addWidget(self.btn_vcam_fix)
        self.lbl_vcam_card_note = QLabel(
            "The preview keeps running while output is down."
        )
        self.lbl_vcam_card_note.setStyleSheet("color: #6b7688; font-size: 9px;")
        self.lbl_vcam_card_note.setWordWrap(True)
        bottom.addWidget(self.lbl_vcam_card_note, stretch=1)
        lay.addLayout(bottom)
        return card

    def _build_sources_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("RailCard")
        lay = QVBoxLayout(rail)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        header = QWidget()
        header.setFixedHeight(52)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(20, 14, 20, 0)
        title = QLabel("Sources")
        title.setStyleSheet("color: #f4f7fb; font-size: 13px; font-weight: 600;")
        h_lay.addWidget(title)
        h_lay.addStretch()
        badge = QLabel("OUTPUT")
        badge.setObjectName("OutputBadge")
        h_lay.addWidget(badge)
        lay.addWidget(header)
        lay.addWidget(self._make_divider())
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("PageContent")
        content_lay = QVBoxLayout(content)
        content_lay.setContentsMargins(0, 4, 0, 8)
        content_lay.setSpacing(0)
        content_lay.addWidget(self.source_card)
        content_lay.addWidget(self._make_divider())
        content_lay.addWidget(self.connect_card)
        hint = QLabel(
            "USB uses adb reverse tunnels (:9000 media, :9001 control). "
            "Wi-Fi phones appear here for confirmation."
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        hint_wrap = QWidget()
        hw_lay = QVBoxLayout(hint_wrap)
        hw_lay.setContentsMargins(20, 10, 20, 10)
        hw_lay.addWidget(hint)
        content_lay.addWidget(hint_wrap)
        content_lay.addStretch()
        scroll.setWidget(content)
        lay.addWidget(scroll, stretch=1)
        return rail

    def _build_telemetry_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("RailCard")
        lay = QVBoxLayout(rail)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        header = QWidget()
        header.setFixedHeight(52)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(20, 14, 20, 0)
        title = QLabel("Telemetry")
        title.setStyleSheet("color: #f4f7fb; font-size: 13px; font-weight: 600;")
        h_lay.addWidget(title)
        h_lay.addStretch()
        badge = QLabel("OUTPUT")
        badge.setObjectName("OutputBadge")
        h_lay.addWidget(badge)
        lay.addWidget(header)
        lay.addWidget(self._make_divider())
        lay.addWidget(self.tech_card)
        shortcut_title = QWidget()
        st_lay = QVBoxLayout(shortcut_title)
        st_lay.setContentsMargins(20, 10, 20, 0)
        st_lay.addWidget(section_label("SHORTCUTS"))
        lay.addWidget(shortcut_title)
        shortcuts = QLabel(
            "P  start / stop streaming\nS  save snapshot\nR  start / stop recording\nEsc  leave fullscreen / close advanced"
        )
        shortcuts.setObjectName("MonoBox")
        shortcuts.setWordWrap(True)
        shortcuts.setStyleSheet(
            "QLabel#MonoBox { background-color: #161a23; border: 1px solid #262c3a;"
            " border-radius: 9px; padding: 12px; color: #aab4c4; font-size: 10px;"
            " font-family: 'Cascadia Mono', Consolas, monospace; }"
        )
        wrap = QWidget()
        wrap_lay = QVBoxLayout(wrap)
        wrap_lay.setContentsMargins(20, 8, 20, 16)
        wrap_lay.addWidget(shortcuts)
        lay.addWidget(wrap)
        lay.addStretch()
        return rail

    # -- first-run / error states -------------------------------------------

    def _build_first_run_left(self) -> QWidget:
        wrapper = QWidget()
        wrapper.setObjectName("LeftColumn")
        lay = QVBoxLayout(wrapper)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(20)

        stage = QFrame()
        stage.setObjectName("Card")
        stage_lay = QVBoxLayout(stage)
        stage_lay.setContentsMargins(24, 10, 24, 24)
        stage_lay.setSpacing(4)
        stage_lay.addStretch()
        halo = HaloIcon("video", "#4fe3c1", parent=stage)
        self._first_run_halo = halo
        stage_lay.addWidget(halo, alignment=Qt.AlignHCenter)
        title = QLabel("No source connected")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #f4f7fb; font-size: 20px; font-weight: 600;")
        stage_lay.addWidget(title)
        body = QLabel(
            "Plug a phone in over USB, connect over Wi-Fi, or use a local camera. "
            "LKam will pick it up automatically."
        )
        body.setAlignment(Qt.AlignCenter)
        body.setWordWrap(True)
        body.setStyleSheet("color: #aab4c4; font-size: 10px;")
        stage_lay.addWidget(body)
        stage_lay.addSpacing(20)
        btns = QHBoxLayout()
        btns.setSpacing(12)
        btns.addStretch()
        btn_usb = self._make_action_button(
            "usb", "Connect over USB", "TopPrimary", height=38
        )
        btn_usb.clicked.connect(self._adb_connect)
        btn_wifi = self._make_action_button(
            "wifi", "Scan Wi-Fi", "TopAction", height=38
        )
        btn_wifi.clicked.connect(self._first_run_scan_wifi)
        btn_local = self._make_action_button(
            "camera", "Use local camera", "TopAction", height=38
        )
        btn_local.clicked.connect(self._first_run_use_local)
        btns.addWidget(btn_usb)
        btns.addWidget(btn_wifi)
        btns.addWidget(btn_local)
        btns.addStretch()
        stage_lay.addLayout(btns)
        stage_lay.addStretch()
        lay.addWidget(stage, stretch=1)

        get_started = QFrame()
        get_started.setObjectName("Card")
        get_started.setFixedHeight(316)
        gs_lay = QVBoxLayout(get_started)
        gs_lay.setContentsMargins(20, 14, 20, 14)
        gs_lay.setSpacing(8)
        header = QHBoxLayout()
        head_txt = QVBoxLayout()
        head_txt.setContentsMargins(0, 0, 0, 0)
        head_txt.setSpacing(2)
        gs_title = QLabel("Get started")
        gs_title.setStyleSheet("color: #f4f7fb; font-size: 13px; font-weight: 600;")
        gs_sub = QLabel("Steps route by source. No account, no cloud.")
        gs_sub.setStyleSheet("color: #aab4c4; font-size: 9px;")
        head_txt.addWidget(gs_title)
        head_txt.addWidget(gs_sub)
        header.addLayout(head_txt)
        header.addStretch()
        route_frame = QFrame()
        route_frame.setObjectName("InnerCard")
        route_frame.setFixedSize(356, 34)
        route_lay = QHBoxLayout(route_frame)
        route_lay.setContentsMargins(4, 3, 4, 3)
        route_lay.setSpacing(4)
        self._route_buttons: dict[str, QPushButton] = {}
        for key, text in (
            ("usb", "Phone · USB"),
            ("wifi", "Phone · Wi-Fi"),
            ("local", "Local camera"),
        ):
            btn = QPushButton(text)
            btn.setObjectName("SegmentedButton")
            btn.setCheckable(True)
            btn.setFixedHeight(26)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._set_get_started_route(k))
            route_lay.addWidget(btn, stretch=1)
            self._route_buttons[key] = btn
        self._route_frame = route_frame
        header.addWidget(route_frame)
        gs_lay.addLayout(header)

        self._step_rows: list[tuple[QLabel, QLabel, QLabel]] = []
        steps_wrap = QVBoxLayout()
        steps_wrap.setContentsMargins(0, 2, 0, 0)
        steps_wrap.setSpacing(10)
        for idx in range(3):
            row = QFrame()
            row.setObjectName("InnerCard")
            row.setFixedHeight(60)
            r_lay = QHBoxLayout(row)
            r_lay.setContentsMargins(14, 0, 14, 0)
            r_lay.setSpacing(14)
            num = QLabel(str(idx + 1))
            num.setFixedSize(28, 28)
            num.setAlignment(Qt.AlignCenter)
            if idx == 0:
                num.setStyleSheet(
                    "background-color: #0f2a27; border: 1px solid #4fe3c1;"
                    " border-radius: 14px; color: #4fe3c1; font-size: 11px; font-weight: 600;"
                )
            else:
                num.setStyleSheet(
                    "background-color: transparent; border: 1px solid #262c3a;"
                    " border-radius: 14px; color: #aab4c4; font-size: 11px; font-weight: 600;"
                )
            r_lay.addWidget(num)
            txt = QVBoxLayout()
            txt.setContentsMargins(0, 0, 0, 0)
            txt.setSpacing(2)
            st_title = QLabel("")
            st_title.setStyleSheet("color: #f4f7fb; font-size: 11px; font-weight: 600;")
            st_desc = QLabel("")
            st_desc.setStyleSheet("color: #aab4c4; font-size: 9px;")
            txt.addWidget(st_title)
            txt.addWidget(st_desc)
            r_lay.addLayout(txt, stretch=1)
            r_lay.addWidget(Icon("info", 16, "#aab4c4"))
            steps_wrap.addWidget(row)
            self._step_rows.append((num, st_title, st_desc))
        gs_lay.addLayout(steps_wrap)
        lay.addWidget(get_started)
        self._set_get_started_route("usb")
        return wrapper

    def _set_get_started_route(self, key: str) -> None:
        for name, btn in self._route_buttons.items():
            btn.setChecked(name == key)
        routes = {
            "usb": (
                (
                    "Enable USB debugging",
                    "Settings → About phone → tap Build number 7 times, then enable USB debugging in Developer options.",
                ),
                (
                    "Allow this computer",
                    "Accept the RSA prompt on the phone. LKam only requests camera access, not file access.",
                ),
                (
                    "Press Start",
                    "Pick a resolution and hit Start. The virtual camera appears in Zoom, Meet and OBS.",
                ),
            ),
            "wifi": (
                (
                    "Connect to the same network",
                    "Put your phone and computer on the same Wi-Fi network.",
                ),
                (
                    "Open Devices in the Android app",
                    "Pick this computer from the list or enter its address manually.",
                ),
                (
                    "Confirm pairing",
                    "Approve the phone on the desktop, then tap Start sharing on the phone.",
                ),
            ),
            "local": (
                ("Connect a camera", "Plug in a USB webcam or use a built-in camera."),
                (
                    "Refresh sources",
                    "Click Use local camera to pick the detected device.",
                ),
                ("Press Start", "The virtual camera appears in Zoom, Meet and OBS."),
            ),
        }
        for idx, (title, desc) in enumerate(routes[key]):
            _num, title_lbl, desc_lbl = self._step_rows[idx]
            title_lbl.setText(title)
            desc_lbl.setText(desc)

    def _first_run_scan_wifi(self) -> None:
        self._set_toast("Scanning for phones on your network…")
        self._refresh_status()

    def _first_run_use_local(self) -> None:
        from ..local_camera import discover_local_cameras

        devices = discover_local_cameras()
        if not devices:
            self._set_toast(
                "No local camera detected. Connect a camera and try again.", error=True
            )
            return
        source = devices[0].get("source")
        self._syncing_ui = True
        for i in range(self.source_card.cmb_source.count()):
            data = self.source_card.cmb_source.itemData(i)
            if (
                isinstance(data, dict)
                and data.get("type") == "local"
                and data.get("source") == source
            ):
                self.source_card.cmb_source.setCurrentIndex(i)
                break
        self._syncing_ui = False
        self._on_source_changed(0)
        self._toggle_stream()

    def _build_error_left(self) -> QWidget:
        wrapper = QWidget()
        wrapper.setObjectName("LeftColumn")
        lay = QVBoxLayout(wrapper)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(20)

        stage = QFrame()
        stage.setObjectName("Card")
        stage.setStyleSheet(
            "QFrame#Card { background-color: #0d0f14; border: 1px solid #3a252b; border-radius: 12px; }"
        )
        stage_lay = QVBoxLayout(stage)
        stage_lay.setContentsMargins(24, 16, 24, 16)
        stage_lay.setSpacing(2)
        stage_lay.addStretch()
        halo = HaloIcon("warning", "#ff4d5e", error=True, parent=stage)
        self._error_halo = halo
        stage_lay.addWidget(halo, alignment=Qt.AlignHCenter)
        title = QLabel("Camera stream lost")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #f4f7fb; font-size: 20px; font-weight: 600;")
        stage_lay.addWidget(title)
        self._error_title = title
        body = QLabel(
            "The phone stopped sending frames. Reconnect the cable or switch to Wi-Fi to keep the session."
        )
        body.setAlignment(Qt.AlignCenter)
        body.setWordWrap(True)
        body.setStyleSheet("color: #aab4c4; font-size: 10px;")
        stage_lay.addWidget(body)
        self._error_body = body
        stage_lay.addSpacing(14)
        btns = QHBoxLayout()
        btns.setSpacing(12)
        btns.addStretch()
        btn_reconnect = self._make_action_button(
            "refresh", "Reconnect", "TopPrimary", height=38
        )
        btn_reconnect.clicked.connect(self._reconnect_stream)
        self.btn_error_primary = btn_reconnect
        btn_wifi = self._make_action_button("wifi", "Use Wi-Fi", "TopAction", height=38)
        btn_wifi.clicked.connect(self._error_use_wifi)
        self.btn_error_secondary = btn_wifi
        btns.addWidget(btn_reconnect)
        btns.addWidget(btn_wifi)
        btns.addStretch()
        stage_lay.addLayout(btns)
        stage_lay.addSpacing(8)
        self.lbl_error_footer = QLabel("Last frame just now · reconnecting is safe")
        self.lbl_error_footer.setAlignment(Qt.AlignCenter)
        self.lbl_error_footer.setStyleSheet("color: #6b7688; font-size: 9px;")
        stage_lay.addWidget(self.lbl_error_footer)
        stage_lay.addStretch()
        lay.addWidget(stage, stretch=1)

        err_kpi = QFrame()
        err_kpi.setObjectName("Card")
        err_kpi.setFixedHeight(88)
        k_lay = QHBoxLayout(err_kpi)
        k_lay.setContentsMargins(0, 0, 0, 0)
        k_lay.setSpacing(0)
        specs = (
            ("—", "OUTPUT", "#f4f7fb"),
            ("—", "FPS", "#f4f7fb"),
            ("—", "BITRATE", "#f4f7fb"),
            ("OFF", "LINK", "#ff4d5e"),
        )
        for i, (val, label, color) in enumerate(specs):
            cell = QWidget()
            cl = QVBoxLayout(cell)
            cl.setContentsMargins(20, 14, 16, 12)
            cl.setSpacing(2)
            v = QLabel(val)
            v.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: 700;")
            l = QLabel(label)
            l.setStyleSheet(
                "color: #aab4c4; font-size: 9px; font-weight: 600; letter-spacing: 0.4px;"
            )
            cl.addWidget(v)
            cl.addWidget(l)
            k_lay.addWidget(cell, stretch=1)
            if i < 3:
                div = QWidget()
                dl = QVBoxLayout(div)
                dl.setContentsMargins(0, 16, 0, 16)
                line = QFrame()
                line.setFixedWidth(1)
                line.setStyleSheet(f"background-color: {BORDER};")
                dl.addWidget(line)
                k_lay.addWidget(div)
        lay.addWidget(err_kpi)

        log_card = QFrame()
        log_card.setObjectName("Card")
        log_card.setFixedHeight(226)
        lc_lay = QVBoxLayout(log_card)
        lc_lay.setContentsMargins(20, 14, 20, 12)
        lc_lay.setSpacing(8)
        h_row = QHBoxLayout()
        l_title = QLabel("Connection log")
        l_title.setStyleSheet("color: #f4f7fb; font-size: 13px; font-weight: 600;")
        h_row.addWidget(l_title)
        h_row.addStretch()
        copy_btn = QPushButton("Copy")
        copy_btn.setObjectName("LinkButton")
        copy_btn.setCursor(Qt.PointingHandCursor)
        copy_btn.clicked.connect(lambda: self._set_toast("Connection log copied"))
        h_row.addWidget(copy_btn)
        lc_lay.addLayout(h_row)
        self._error_log_rows: list[tuple[QLabel, QLabel, QLabel]] = []
        for idx in range(4):
            row_w = QWidget()
            rw_lay = QHBoxLayout(row_w)
            rw_lay.setContentsMargins(0, 2, 0, 2)
            rw_lay.setSpacing(12)
            t = QLabel("--:--:--")
            t.setFixedWidth(58)
            t.setStyleSheet(
                "color: #6b7688; font-size: 9px; font-family: 'Cascadia Mono', Consolas, monospace;"
            )
            lvl = QLabel("INFO")
            lvl.setFixedSize(48, 18)
            lvl.setAlignment(Qt.AlignCenter)
            lvl.setStyleSheet(
                "background-color: #0f2a27; color: #4fe3c1; border-radius: 4px;"
                " font-size: 8px; font-weight: 600;"
            )
            txt = QLabel("")
            txt.setStyleSheet("color: #aab4c4; font-size: 10px;")
            rw_lay.addWidget(t)
            rw_lay.addWidget(lvl)
            rw_lay.addWidget(txt, stretch=1)
            lc_lay.addWidget(row_w)
            self._error_log_rows.append((t, lvl, txt))
        lc_lay.addStretch()
        lay.addWidget(log_card)
        self._update_error_log()
        return wrapper

    def _log_event(self, level: str, text: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self._event_log.append((stamp, level, text))
        self._event_log = self._event_log[-4:]
        if hasattr(self, "_error_log_rows"):
            self._update_error_log()

    def _update_error_log(self) -> None:
        if not hasattr(self, "_error_log_rows"):
            return
        entries = list(self._event_log)
        if not entries:
            entries = [("--:--:--", "INFO", "Waiting for a source")]
        while len(entries) < 4:
            entries.insert(0, ("", "", ""))
        for (t_lbl, lvl_lbl, txt_lbl), (stamp, level, text) in zip(
            self._error_log_rows, entries[-4:]
        ):
            t_lbl.setText(stamp)
            lvl_lbl.setText(level)
            txt_lbl.setText(text)
            if level == "ERROR":
                lvl_lbl.setStyleSheet(
                    "background-color: #2a1216; color: #ff4d5e; border-radius: 4px; font-size: 8px; font-weight: 600;"
                )
            elif level == "WARN":
                lvl_lbl.setStyleSheet(
                    "background-color: #2b2210; color: #f5b942; border-radius: 4px; font-size: 8px; font-weight: 600;"
                )
            else:
                lvl_lbl.setStyleSheet(
                    "background-color: #0f2a27; color: #4fe3c1; border-radius: 4px; font-size: 8px; font-weight: 600;"
                )

    def _reconnect_stream(self) -> None:
        self._log_event("INFO", "Reconnecting stream")
        self._reconnect_attempt += 1
        self._retry_failed_mode = False
        self._reconnecting_mode = True
        self._had_phone_stream = True
        self._update_error_view()
        self._apply_patch({"streaming": False})
        self._adb_connect()
        self._refresh_status()
        QTimer.singleShot(2200, self._retry_stream_after_reconnect)

    def _retry_stream_after_reconnect(self) -> None:
        if not self._reconnecting_mode:
            return
        if (
            self._selected_source().get("type") == "phone"
            and not self.settings.streaming
        ):
            self._apply_patch({"streaming": True})
        QTimer.singleShot(8000, self._check_reconnect_timeout)

    def _check_reconnect_timeout(self) -> None:
        st = self._last_status or self.server.get_full_status()
        if (
            self._reconnecting_mode
            and not st.get("connected")
            and int(st.get("phone_clients") or 0) == 0
        ):
            self._reconnecting_mode = False
            self._retry_failed_mode = True
            self._retry_failed_at = time.strftime("%H:%M:%S")
            self._log_event("ERROR", "Reconnect attempt failed (timeout)")
            self._log_event("WARN", "Virtual camera stopped publishing")
            self._update_error_view()
            self._refresh_status()
            self.toast.show_message(
                "Retry failed",
                f"Still no connection to {self._phone_display_name()}. Check the cable or try Wi-Fi, then retry.",
                error=True,
            )

    def _update_error_view(self) -> None:
        if not hasattr(self, "_error_title"):
            return
        if self._retry_failed_mode:
            self._error_title.setText("Retry failed — still disconnected")
            self._error_body.setText(
                "The reconnect attempt timed out after 8 seconds. Check the USB cable or switch to Wi-Fi, then try again."
            )
            self._set_button_content(
                self.btn_error_primary, "refresh", "Try again", "TopPrimary"
            )
            self._set_button_content(
                self.btn_error_secondary, "wifi", "Use Wi-Fi", "TopAction"
            )
            self.lbl_error_footer.setText(
                f"Attempt {self._reconnect_attempt} of 3 · last try {self._retry_failed_at} · 0 frames received"
            )
        else:
            self._error_title.setText("Camera stream lost")
            self._error_body.setText(
                "The phone stopped sending frames. Reconnect the cable or switch to Wi-Fi to keep the session."
            )
            self._set_button_content(
                self.btn_error_primary, "refresh", "Reconnect", "TopPrimary"
            )
            self._set_button_content(
                self.btn_error_secondary, "wifi", "Use Wi-Fi", "TopAction"
            )
            self.lbl_error_footer.setText("Last frame just now · reconnecting is safe")

    def _on_vcam_card_action(self) -> None:
        if self._vcam_error_active:
            self._show_vcam_error_overlay()
        else:
            self._set_toast(
                "Test frame sent",
                subtitle="Other apps can now read the virtual camera.",
            )

    def _show_vcam_error_overlay(self) -> None:
        st = self._last_status or {}
        device = str(
            st.get("vcam_device") or self.config.vcam_device or _default_vcam_device()
        )
        if "/dev" not in device and "LKam" not in device:
            device = f"{device} missing"
        if self._vcam_overlay is not None:
            self._vcam_overlay.deleteLater()
        overlay = VcamErrorOverlay(
            self.centralWidget(),
            device,
            width=self.settings.width,
            height=self.settings.height,
            on_retry=self._retry_vcam,
        )
        overlay.setGeometry(self.centralWidget().rect())
        overlay.show()
        overlay.raise_()
        self._vcam_overlay = overlay

    def _retry_vcam(self) -> None:
        with self.pipeline._lock:
            self.pipeline._vcam_failed_spec = None
            self.pipeline._vcam_retry_at = 0.0
        self._set_toast("Retrying virtual camera…")

    def _update_vcam_mode(self, st: dict) -> None:
        enabled = bool(st.get("vcam_enabled"))
        error = str(st.get("vcam_error") or "")
        active = bool(st.get("vcam_active"))
        device = str(
            st.get("vcam_device") or self.config.vcam_device or _default_vcam_device()
        )
        if enabled and error:
            if not self._vcam_error_active:
                self._vcam_error_active = True
                self._vcam_had_error = True
                self._vcam_recovered = False
                self._log_event("WARN", "Virtual camera stopped publishing")
                self._show_vcam_error_overlay()
                self.toast.show_message(
                    "Virtual camera not publishing",
                    "Preview is live. Other apps see no camera.",
                    warning=True,
                )
            self.lbl_vcam_card_state.setText("Not publishing")
            self.lbl_vcam_card_state.setStyleSheet(
                "color: #f5b942; font-size: 10px; font-weight: 600;"
            )
            self.lbl_vcam_card_device.setText(
                f"{device} missing" if "/" in device else device
            )
            self.lbl_vcam_card_device.setStyleSheet(
                "color: #ff4d5e; font-size: 10px; font-weight: 600;"
            )
            self.btn_vcam_fix.setText("Fix virtual camera")
            self.btn_vcam_fix.setObjectName("Primary")
            self.btn_vcam_fix.setStyle(self.btn_vcam_fix.style())
            self.lbl_vcam_card_note.setText(
                "The preview keeps running while output is down."
            )
        elif enabled and active:
            was_error = self._vcam_error_active
            self._vcam_error_active = False
            if self._vcam_had_error and was_error and not self._vcam_recovered:
                self._vcam_recovered = True
                self._log_event("INFO", "Virtual camera publishing")
                self.toast.show_message(
                    "Virtual camera publishing",
                    f"{device} is visible to Zoom, Meet and OBS.",
                )
            self.lbl_vcam_card_state.setText("Publishing")
            self.lbl_vcam_card_state.setStyleSheet(
                "color: #4ade9b; font-size: 10px; font-weight: 600;"
            )
            self.lbl_vcam_card_device.setText(device)
            self.lbl_vcam_card_device.setStyleSheet(
                "color: #f4f7fb; font-size: 10px; font-weight: 600;"
            )
            self.btn_vcam_fix.setText("Send test frame")
            self.btn_vcam_fix.setObjectName("Primary")
            self.btn_vcam_fix.setStyle(self.btn_vcam_fix.style())
            self.lbl_vcam_card_note.setText(
                f"All apps — Zoom, Meet, OBS — can now see {device}."
            )
        else:
            self._vcam_error_active = False
            if not enabled:
                self._vcam_recovered = False
            self.lbl_vcam_card_state.setText("Not publishing")
            self.lbl_vcam_card_state.setStyleSheet(
                "color: #f5b942; font-size: 10px; font-weight: 600;"
            )
            self.lbl_vcam_card_device.setText(device)
            self.lbl_vcam_card_device.setStyleSheet("color: #aab4c4; font-size: 10px;")
            self.btn_vcam_fix.setText("Fix virtual camera")
            self.lbl_vcam_card_note.setText(
                "The preview keeps running while output is down."
            )

        show_card = (enabled and (bool(error) or self._vcam_recovered)) and not bool(
            st.get("is_recording")
        )
        self._vcam_card_active = show_card
        if show_card:
            self.left_stack.setCurrentWidget(self.vcam_card)
            self.left_stack.setFixedHeight(224)
        elif (
            not bool(st.get("is_recording"))
            and self.left_stack.currentWidget() is self.vcam_card
        ):
            self.left_stack.setCurrentWidget(self.quick_card)
            self.left_stack.setFixedHeight(204)

    def _error_use_wifi(self) -> None:
        self._had_phone_stream = False
        self._retry_failed_mode = False
        self._reconnecting_mode = False
        self._reconnect_attempt = 0
        self._apply_patch({"streaming": False})
        self._active_nav = "sources"
        self._update_nav_styles()
        self._refresh_status()

    def _build_connect_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("RailCard")
        lay = QVBoxLayout(rail)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        header = QWidget()
        header.setFixedHeight(52)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(20, 14, 20, 0)
        title = QLabel("Connect a device")
        title.setStyleSheet("color: #f4f7fb; font-size: 13px; font-weight: 600;")
        h_lay.addWidget(title)
        lay.addWidget(header)
        lay.addWidget(self._make_divider())
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("PageContent")
        c_lay = QVBoxLayout(content)
        c_lay.setContentsMargins(20, 14, 20, 16)
        c_lay.setSpacing(9)

        c_lay.addWidget(section_label("USB"))
        usb_card = QFrame()
        usb_card.setObjectName("InnerCardStrong")
        usb_card.setFixedHeight(110)
        u_lay = QVBoxLayout(usb_card)
        u_lay.setContentsMargins(14, 12, 14, 10)
        u_lay.setSpacing(6)
        u_top = QHBoxLayout()
        u_top.setSpacing(10)
        u_ring = QFrame()
        u_ring.setFixedSize(36, 36)
        u_ring.setStyleSheet("background-color: #0f2a27; border-radius: 18px;")
        ur_lay = QHBoxLayout(u_ring)
        ur_lay.setContentsMargins(0, 0, 0, 0)
        ur_lay.addWidget(Icon("usb", 20, ACCENT), alignment=Qt.AlignCenter)
        u_top.addWidget(u_ring)
        u_txt = QVBoxLayout()
        u_txt.setContentsMargins(0, 0, 0, 0)
        u_txt.setSpacing(2)
        u_title = QLabel("USB connection")
        u_title.setStyleSheet("color: #f4f7fb; font-size: 11px; font-weight: 600;")
        self.lbl_connect_usb_status = QLabel("Waiting for a device...")
        self.lbl_connect_usb_status.setStyleSheet("color: #aab4c4; font-size: 9px;")
        u_txt.addWidget(u_title)
        u_txt.addWidget(self.lbl_connect_usb_status)
        u_top.addLayout(u_txt, stretch=1)
        u_lay.addLayout(u_top)
        progress = QWidget()
        progress.setFixedHeight(4)
        progress.setStyleSheet("background-color: #262c3a; border-radius: 2px;")
        self.connect_usb_fill = QWidget(progress)
        self.connect_usb_fill.setStyleSheet(
            "background-color: #4fe3c1; border-radius: 2px;"
        )
        self.connect_usb_fill.setGeometry(0, 0, 96, 4)
        progress._fill = self.connect_usb_fill  # type: ignore[attr-defined]
        self.connect_usb_track = progress
        u_lay.addWidget(progress)
        self.lbl_connect_usb_hint = QLabel("Run adb devices to check authorisation")
        self.lbl_connect_usb_hint.setStyleSheet("color: #6b7688; font-size: 9px;")
        u_lay.addWidget(self.lbl_connect_usb_hint)
        c_lay.addWidget(usb_card)

        c_lay.addWidget(section_label("WI-FI DISCOVERY"))
        self.connect_wifi_list = QVBoxLayout()
        self.connect_wifi_list.setSpacing(8)
        c_lay.addLayout(self.connect_wifi_list)
        ip_field = QLineEdit()
        ip_field.setPlaceholderText("192.168.1.24")
        ip_field.setFixedHeight(40)
        self.connect_ip_field = ip_field
        c_lay.addWidget(ip_field)
        ip_hint = QLabel("Enter an address if discovery is blocked")
        ip_hint.setStyleSheet("color: #6b7688; font-size: 9px;")
        c_lay.addWidget(ip_hint)

        c_lay.addSpacing(4)
        c_lay.addWidget(section_label("VIRTUAL CAMERA"))
        self.lbl_connect_vcam = QLabel("Not publishing — start a source first.")
        self.lbl_connect_vcam.setStyleSheet("color: #aab4c4; font-size: 10px;")
        self.lbl_connect_vcam.setWordWrap(True)
        c_lay.addWidget(self.lbl_connect_vcam)

        diag = QFrame()
        diag.setObjectName("InnerCard")
        d_lay = QVBoxLayout(diag)
        d_lay.setContentsMargins(14, 12, 14, 12)
        d_lay.setSpacing(8)
        d_title = QLabel("Diagnostics")
        d_title.setStyleSheet("color: #f4f7fb; font-size: 11px; font-weight: 600;")
        d_sub = QLabel("Checking...")
        d_sub.setStyleSheet("color: #6b7688; font-size: 9px;")
        self._diag_sub = d_sub
        d_lay.addWidget(d_title)
        d_lay.addWidget(d_sub)
        self._diag_rows: dict[str, tuple[QLabel, QLabel]] = {}
        for key, label in (
            ("adb", "adb"),
            ("vcam", "virtual camera"),
            ("discovery", "discovery"),
        ):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)
            dot = QLabel("●")
            dot.setStyleSheet("color: #6b7688; font-size: 7px;")
            name = QLabel(label)
            name.setStyleSheet("color: #aab4c4; font-size: 10px;")
            val = QLabel("Checking")
            val.setStyleSheet("color: #aab4c4; font-size: 9px;")
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(dot)
            row.addWidget(name)
            row.addStretch()
            row.addWidget(val)
            d_lay.addLayout(row)
            self._diag_rows[key] = (dot, val)
        run_again = QPushButton("Run again")
        run_again.setObjectName("RowButton")
        run_again.setFixedHeight(38)
        run_again.setCursor(Qt.PointingHandCursor)
        run_again.clicked.connect(self._refresh_connect_diagnostics)
        d_lay.addWidget(run_again)
        c_lay.addWidget(diag)
        c_lay.addStretch()
        scroll.setWidget(content)
        lay.addWidget(scroll, stretch=1)
        return rail

    def _refresh_connect_diagnostics(self) -> None:
        self._refresh_adb_devices()
        self._refresh_status()

    def _update_connect_rail(self, st: dict) -> None:
        if not hasattr(self, "connect_wifi_list"):
            return
        # USB card
        active_devs = [
            d for d in self._adb_device_list if getattr(d, "state", "") == "device"
        ]
        if active_devs:
            model = (
                getattr(active_devs[0], "model", "")
                or getattr(active_devs[0], "serial", "Android device")
            ).replace("_", " ")
            self.lbl_connect_usb_status.setText(f"{model} detected — ready to connect")
            self.lbl_connect_usb_hint.setText(
                "Click Connect over USB or launch the LKam app"
            )
            self.connect_usb_fill.setFixedWidth(288)
            adb_ok = True
        else:
            self.lbl_connect_usb_status.setText("Waiting for a device...")
            self.lbl_connect_usb_hint.setText("Run adb devices to check authorisation")
            self.connect_usb_fill.setFixedWidth(96)
            adb_ok = False
        for key, (dot, val) in self._diag_rows.items():
            if key == "adb":
                dot.setStyleSheet(
                    f"color: {ACCENT if adb_ok else DANGER}; font-size: 7px;"
                )
                val.setText("Device ready" if adb_ok else "No device authorised")
                val.setStyleSheet(
                    f"color: {'#aab4c4' if adb_ok else DANGER_TEXT}; font-size: 9px;"
                    " border: none; background: transparent;"
                )
            elif key == "vcam":
                if st.get("vcam_active"):
                    dot.setStyleSheet(f"color: {ACCENT}; font-size: 7px;")
                    val.setText("Publishing")
                    val.setStyleSheet("color: #aab4c4; font-size: 9px;")
                elif st.get("vcam_error"):
                    dot.setStyleSheet(f"color: {DANGER}; font-size: 7px;")
                    val.setText("Error")
                    val.setStyleSheet(f"color: {DANGER_TEXT}; font-size: 9px;")
                elif st.get("vcam_enabled"):
                    dot.setStyleSheet(f"color: {ACCENT}; font-size: 7px;")
                    val.setText("Idle")
                    val.setStyleSheet("color: #aab4c4; font-size: 9px;")
                else:
                    dot.setStyleSheet("color: #6b7688; font-size: 7px;")
                    val.setText("Disabled")
                    val.setStyleSheet("color: #aab4c4; font-size: 9px;")
            elif key == "discovery":
                ok = bool(st.get("lan_ips"))
                dot.setStyleSheet(
                    f"color: {ACCENT if ok else '#6b7688'}; font-size: 7px;"
                )
                val.setText("Listening" if ok else "Offline")
                val.setStyleSheet("color: #aab4c4; font-size: 9px;")

        # Virtual camera status line
        if st.get("vcam_active"):
            self.lbl_connect_vcam.setText(
                f"Publishing to {st.get('vcam_device') or 'LKam Virtual Camera'}."
            )
        elif st.get("vcam_error"):
            self.lbl_connect_vcam.setText(
                f"Virtual camera error: {st.get('vcam_error')}"
            )
        else:
            self.lbl_connect_vcam.setText("Not publishing — start a source first.")

        # Wi-Fi discovered phones
        while self.connect_wifi_list.count():
            item = self.connect_wifi_list.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        phones = st.get("discovered_phones") or []
        if not phones:
            empty = QLabel(
                "No phones found yet. Open LKam on the phone and choose Wi-Fi pairing."
            )
            empty.setStyleSheet("color: #6b7688; font-size: 9px;")
            empty.setWordWrap(True)
            self.connect_wifi_list.addWidget(empty)
        else:
            for p in phones:
                row = QFrame()
                row.setObjectName("InnerCard")
                row.setFixedHeight(54)
                r_lay = QHBoxLayout(row)
                r_lay.setContentsMargins(14, 0, 10, 0)
                r_lay.setSpacing(10)
                r_lay.addWidget(Icon("monitor", 18, "#aab4c4"))
                txt = QVBoxLayout()
                txt.setContentsMargins(0, 0, 0, 0)
                txt.setSpacing(1)
                name = QLabel(str(p.get("name") or p.get("ip") or "Phone"))
                name.setStyleSheet("color: #f4f7fb; font-size: 11px; font-weight: 600;")
                ip = QLabel(str(p.get("ip") or ""))
                ip.setStyleSheet("color: #aab4c4; font-size: 9px;")
                txt.addWidget(name)
                txt.addWidget(ip)
                r_lay.addLayout(txt, stretch=1)
                dot = QLabel("●")
                dot.setStyleSheet(
                    f"color: {ACCENT if p.get('approved') else '#6b7688'}; font-size: 7px;"
                )
                r_lay.addWidget(dot)
                pair = QPushButton("Invite" if p.get("approved") else "Pair")
                pair.setFixedSize(50, 24)
                pair.setStyleSheet(
                    "QPushButton { background: transparent; border: 1px solid #1f6b5c;"
                    " border-radius: 6px; color: #4fe3c1; font-size: 9px; font-weight: 600; padding: 0px; }"
                )
                pair.setCursor(Qt.PointingHandCursor)
                ip_val = str(p.get("ip") or "")
                pair.clicked.connect(
                    lambda _=False, target=ip_val: self._confirm_wifi(target)
                )
                r_lay.addWidget(pair)
                self.connect_wifi_list.addWidget(row)

    # -- navigation / panels ------------------------------------------------

    def _update_nav_styles(self) -> None:
        live = self._is_streaming()
        for key, (btn, icon, label, badge) in self._nav_widgets.items():
            selected = key == self._active_nav
            btn.setChecked(selected)
            bar = self._nav_bars.get(key)
            if bar is not None:
                bar.setVisible(selected)
                bar.raise_()
            icon.set_color(ACCENT if selected else TEXT_MUTED)
            label.setStyleSheet(
                f"color: {'#f4f7fb' if selected else '#aab4c4'};"
                f" font-size: 12px; font-weight: {'600' if selected else '400'};"
            )
            if key == "video" and live:
                badge.setText("LIVE")
                badge.show()
            else:
                badge.hide()

    def _on_nav_clicked(self, key: str) -> None:
        self._active_nav = key
        if key == "video":
            self.rail_stack.setCurrentWidget(self.controls_card)
            self.controls_card.set_tab("camera", emit=False)
        elif key == "controls":
            self.rail_stack.setCurrentWidget(self.controls_card)
            self.controls_card.set_tab("image", emit=False)
        elif key == "overlays":
            self.rail_stack.setCurrentWidget(self.controls_card)
            self.controls_card.set_tab("overlay", emit=False)
        elif key == "sources":
            self.rail_stack.setCurrentWidget(self.sources_rail)
        elif key == "telemetry":
            self.rail_stack.setCurrentWidget(self.telemetry_rail)
        self._update_nav_styles()
        self._refresh_status()
        if self._narrow_mode:
            self._show_narrow_rail()

    def _on_rail_tab_changed(self, key: str) -> None:
        mapping = {"camera": "video", "image": "controls", "overlay": "overlays"}
        self._active_nav = mapping.get(key, "video")
        self.rail_stack.setCurrentWidget(self.controls_card)
        self._update_nav_styles()
        self._refresh_status()

    def _on_grid_chip(self) -> None:
        self._grid_on = self.chip_grid.isChecked()
        self._sync_preview_flags()

    def _on_safe_area_chip(self) -> None:
        self._safe_area_on = self.chip_safe_area.isChecked()
        self._sync_preview_flags()

    def _reset_quick_controls(self) -> None:
        self._grid_on = False
        self._safe_area_on = False
        self._apply_patch(
            {
                "zoom": 1.0,
                "brightness": 0,
                "exposure_value": 50,
                "flip_h": False,
                "framing": "fit",
                "exposure_mode": "hardware_auto",
            }
        )

    def _sync_preview_flags(self) -> None:
        if not hasattr(self, "preview"):
            return
        self.preview.show_grid = self._grid_on
        self.preview.show_safe_area = self._safe_area_on
        self.preview.update()

    # -- source / capability helpers ---------------------------------------

    def _selected_source(self) -> dict:
        return self.source_card.selected_source()

    def _update_custom_source_enabled(self) -> None:
        is_custom = self._selected_source().get("type") == "custom"
        self.source_card.set_custom_enabled(is_custom)

    def _update_source_specific_controls(self) -> None:
        is_phone = self._selected_source().get("type") == "phone"
        self.controls_card.phone_controls.setVisible(is_phone)
        self.connect_card.setVisible(is_phone)
        self.chip_low_light.setVisible(is_phone)
        self.chip_safe_area.setVisible(not is_phone)
        self._update_source_card_info()

    def _phone_display_name(self) -> str:
        for dev in self._adb_device_list:
            model = getattr(dev, "model", "") or ""
            if model:
                return model.replace("_", " ")
            serial = getattr(dev, "serial", "") or ""
            if serial:
                return serial
        peer = str(self._last_status.get("active_peer") or "")
        if peer:
            for phone in self._last_status.get("discovered_phones") or []:
                if str(phone.get("ip") or "") == peer and phone.get("name"):
                    return str(phone["name"])
        return "Android phone"

    def _display_source_name(self, source: object) -> str:
        if source is None:
            return "-"
        if source in self._camera_labels_by_source:
            return self._camera_labels_by_source[source]
        try:
            return f"Camera {int(source)}"
        except (TypeError, ValueError):
            return str(source)

    def _source_identity(self) -> tuple:
        source = self._selected_source()
        if source.get("type") == "local":
            return ("local", source.get("source"))
        if source.get("type") == "custom":
            return ("custom", self.source_card.custom_text())
        return ("phone", None)

    def _update_source_card_info(self) -> None:
        if not hasattr(self, "controls_card"):
            return
        source = self._selected_source()
        st = self._last_status or {}
        local_active = bool(st.get("local_camera_active"))
        local_source = st.get("local_camera_source")
        measured_fps = float(st.get("fps") or 0.0)
        fps = measured_fps if measured_fps > 0 else float(self.settings.fps)
        sw = int(st.get("source_width") or self.settings.width)
        sh = int(st.get("source_height") or self.settings.height)
        fps_tag = f"{round(fps)} fps"
        if local_active or source.get("type") == "local":
            if local_active and local_source is not None:
                name = self._display_source_name(local_source)
            elif source.get("type") == "local":
                name = self._display_source_name(source.get("source"))
            else:
                name = "Local camera"
            self.controls_card.set_source_info(
                name,
                f"Local · {sw} × {sh} · {fps_tag}",
                "camera",
            )
        elif source.get("type") == "custom":
            text = self.source_card.custom_text() or "Custom source"
            self.controls_card.set_source_info(
                text,
                f"Custom source · {sw} × {sh} · {fps_tag}",
                "monitor",
            )
        else:
            name = self._phone_display_name()
            peer = str(st.get("active_peer") or "")
            transport = str(st.get("active_transport") or "USB")
            if transport == "Local Camera":
                transport = "USB"
            if peer and transport == "TCP":
                transport = "USB"
            self.controls_card.set_source_info(
                name,
                f"{transport} · {sw} × {sh} · {fps_tag}",
                "phone",
            )

    def _refresh_source_capabilities(self) -> None:
        source = self._selected_source()
        probe_source: object | None = None
        if source.get("type") == "local":
            probe_source = source.get("source")
        elif source.get("type") == "custom":
            text = self.source_card.custom_text()
            if text and "://" not in text:
                from ..local_camera import parse_camera_source

                probe_source = parse_camera_source(text)
        if probe_source is None:
            return
        identity = self._source_identity()

        def worker() -> None:
            from ..local_camera import probe_camera_capabilities

            caps = probe_camera_capabilities(probe_source)
            resolutions = caps.get("resolutions") or []
            fps_values = caps.get("fps") or []
            if resolutions and fps_values:
                self.capabilities_signal.emit(
                    {
                        "identity": identity,
                        "resolutions": resolutions,
                        "fps": fps_values,
                        "auto_controls": caps.get("auto_controls") or {},
                        "manual_controls": caps.get("manual_controls") or {},
                    }
                )

        threading.Thread(target=worker, daemon=True).start()

    def _on_capabilities_probed(self, payload: dict) -> None:
        if payload.get("identity") != self._source_identity():
            return
        auto_controls = payload.get("auto_controls") or {}
        support = {
            key: bool(auto_controls.get(key, True))
            for key in ("auto_white_balance", "auto_exposure", "auto_focus")
        }
        self._apply_capabilities(
            payload.get("resolutions") or [],
            payload.get("fps") or [],
            support,
            payload.get("manual_controls") or {},
        )

    def _on_custom_source_edited(self) -> None:
        if self._syncing_ui or self._selected_source().get("type") != "custom":
            return
        self._capabilities_key = None
        self._refresh_source_capabilities()
        self._update_source_card_info()

    def _apply_capabilities(
        self,
        resolutions: list,
        fps_values: list,
        auto_support: dict | None = None,
        manual_controls: dict | None = None,
    ) -> None:
        if auto_support is not None:
            self._auto_support = {
                key: bool(auto_support.get(key, True))
                for key in ("auto_white_balance", "auto_exposure", "auto_focus")
            }
        if manual_controls is not None:
            self._manual_support = {
                key: bool((manual_controls.get(key) or {}).get("supported", True))
                for key in ("exposure", "balance", "focus")
            }
            self.server.set_manual_controls(
                self._manual_support, manual_controls or None
            )
        res_opts: list[tuple[int, int]] = []
        for item in resolutions:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            try:
                width = int(item[0])
                height = int(item[1])
            except (TypeError, ValueError):
                continue
            if (
                160 <= width <= 3840
                and 120 <= height <= 2160
                and (width, height) not in res_opts
            ):
                res_opts.append((width, height))
        fps_opts: list[int] = []
        for item in fps_values:
            try:
                value = int(item)
            except (TypeError, ValueError):
                continue
            if 1 <= value <= 60 and value not in fps_opts:
                fps_opts.append(value)
        if not res_opts or not fps_opts:
            return
        support_key = (
            self._auto_support["auto_white_balance"],
            self._auto_support["auto_exposure"],
            self._auto_support["auto_focus"],
            self._manual_support["exposure"],
            self._manual_support["balance"],
            self._manual_support["focus"],
        )
        key = (tuple(res_opts), tuple(fps_opts), support_key)
        if key == self._capabilities_key:
            return
        self._capabilities_key = key

        cur_w, cur_h, cur_fps = (
            self.settings.width,
            self.settings.height,
            self.settings.fps,
        )
        best_res = min(res_opts, key=lambda r: abs(r[0] - cur_w) + abs(r[1] - cur_h))
        best_fps = min(fps_opts, key=lambda f: abs(f - cur_fps))

        self.controls_card.cmb_res.blockSignals(True)
        self.controls_card.cmb_res.clear()
        for width, height in res_opts:
            self.controls_card.cmb_res.addItem(f"{width} × {height}", (width, height))
        self.controls_card.cmb_res.blockSignals(False)
        self.controls_card.cmb_fps.blockSignals(True)
        self.controls_card.cmb_fps.clear()
        for value in fps_opts:
            self.controls_card.cmb_fps.addItem(f"{value} fps", value)
        self.controls_card.cmb_fps.blockSignals(False)
        for i in range(self.controls_card.cmb_res.count()):
            if self.controls_card.cmb_res.itemData(i) == best_res:
                self.controls_card.cmb_res.setCurrentIndex(i)
                break
        for i in range(self.controls_card.cmb_fps.count()):
            if self.controls_card.cmb_fps.itemData(i) == best_fps:
                self.controls_card.cmb_fps.setCurrentIndex(i)
                break

        patch = {"width": best_res[0], "height": best_res[1], "fps": int(best_fps)}
        if (self.settings.width, self.settings.height, self.settings.fps) != (
            patch["width"],
            patch["height"],
            patch["fps"],
        ):
            self._apply_patch(patch)
        else:
            self._sync_controls_from_settings()

    # -- settings patch / sync ---------------------------------------------

    def _apply_patch(self, patch: dict) -> None:
        self.settings.update(patch)
        if patch.get("streaming") is False and self.pipeline.is_recording:
            path = self.pipeline.stop_recording()
            self._recording_started_at = None
            if path is not None:
                self._set_toast("Recording saved", subtitle=path.name)
        self.server.notify_settings_changed()
        self._sync_controls_from_settings()

    def _sync_controls_from_settings(self) -> None:
        self._syncing_ui = True
        try:
            s = self.settings
            sync_from_settings(
                self.controls_card,
                s,
                self._auto_support,
                self._manual_support,
                self._face_detection_available,
                lambda: self._syncing_ui,
            )
            self.controls_card.btn_torch.setChecked(s.torch)
            self._sync_quick_controls()
            self._sync_preview_flags()
            self._update_stream_button()
            self._update_source_specific_controls()
            self.preview.update_cursor()
        finally:
            self._syncing_ui = False

    def _sync_quick_controls(self) -> None:
        s = self.settings
        self.quick_zoom_widget.set_value(round(s.zoom * 10))
        self.quick_bright_widget.set_value(int(s.brightness))
        self.quick_exposure_widget.set_value(int(s.exposure_value))
        self.chip_mirror.setChecked(bool(s.flip_h))
        self.chip_low_light.setChecked(s.exposure_mode == "software_auto")
        self.chip_auto_frame.setChecked(s.framing.startswith("fill"))
        self.chip_grid.setChecked(self._grid_on)
        self.chip_safe_area.setChecked(self._safe_area_on)

    def _is_streaming(self) -> bool:
        source = self._selected_source()
        if source.get("type") == "phone":
            return bool(self.settings.streaming) and (
                bool(self._last_status.get("connected"))
                or int(self._last_status.get("phone_clients") or 0) > 0
            )
        return bool(self._last_status.get("local_camera_active"))

    def _update_stream_button(self, active: bool | None = None) -> None:
        if active is None:
            source = self._selected_source()
            if source.get("type") == "phone":
                active = bool(self.settings.streaming)
            else:
                active = bool(
                    self._last_status.get("local_camera_active")
                    or (hasattr(self, "server") and self.server.local_camera_active())
                )
        if hasattr(self, "btn_stream"):
            if active:
                self._set_button_content(
                    self.btn_stream, "stop", "Stop streaming", "TopDanger"
                )
            else:
                self._set_button_content(
                    self.btn_stream, "play", "Start streaming", "TopPrimary"
                )
        self._stream_button_state = active
        self._update_nav_styles()

    # -- source switching ---------------------------------------------------

    def _on_source_changed(self, _index: int = 0) -> None:
        if self._syncing_ui:
            return
        self._source_user_selected = True
        self._update_custom_source_enabled()
        self._update_source_specific_controls()
        if self.settings.streaming:
            self._apply_patch({"streaming": False})
        if self.server.local_camera_active():
            self.server.stop_local_camera()
        self._clear_preview()
        self._capabilities_key = None
        self._refresh_source_capabilities()
        self._update_stream_button()

    def _clear_preview(self) -> None:
        self.preview.clear_frame()
        self._refresh_preview_idle_text()

    def _set_source_info(self, text: str = "", error: bool = False) -> None:
        self.source_card.set_source_info(text, error)

    def _refresh_camera_sources(self) -> None:
        if self.server.local_camera_active():
            self._set_source_info("Stop the camera before refreshing.", error=True)
            return
        self.source_card.btn_source_refresh.setEnabled(False)
        self._scanning_cameras = True
        self._set_source_info("Scanning cameras...")

        def worker() -> None:
            from ..local_camera import discover_local_cameras

            devices = discover_local_cameras()
            self.camera_sources_signal.emit(devices)

        threading.Thread(target=worker, daemon=True).start()

    def _set_camera_sources(self, devices: list) -> None:
        self.source_card.btn_source_refresh.setEnabled(True)
        current = self._selected_source()
        if current.get("type") == "local" and not any(
            device.get("source") == current.get("source") for device in devices
        ):
            devices = [
                *devices,
                {
                    "source": current.get("source"),
                    "label": f"Camera {current.get('source')}",
                },
            ]
        if self.server.local_camera_active() and not devices:
            self._scanning_cameras = False
            self._set_source_info("Stop the camera before refreshing.", error=True)
            return
        self._camera_labels_by_source = {}
        for device in devices:
            source = device.get("source")
            label = str(device.get("label") or f"Camera {source}")
            self._camera_labels_by_source[source] = label
        items: list[tuple[str, dict]] = [("Phone (Android app)", {"type": "phone"})]
        for device in devices:
            source = device.get("source")
            label = self._camera_labels_by_source.get(source, f"Camera {source}")
            items.append((label, {"type": "local", "source": source}))
        items.append(("Custom camera / URL", {"type": "custom"}))
        self.source_card.set_items(items)
        target = 0
        first_local_index: int | None = None
        for i in range(1, self.source_card.cmb_source.count()):
            data = self.source_card.cmb_source.itemData(i)
            if isinstance(data, dict) and data.get("type") == "local":
                first_local_index = i
                break
        for i in range(self.source_card.cmb_source.count()):
            data = self.source_card.cmb_source.itemData(i)
            if not isinstance(data, dict):
                continue
            if (
                current.get("type") == "local"
                and data.get("type") == "local"
                and data.get("source") == current.get("source")
            ) or (
                current.get("type") in ("phone", "custom")
                and data.get("type") == current.get("type")
            ):
                target = i
                break
        if (
            target == 0
            and current.get("type") == "phone"
            and not self._source_user_selected
            and first_local_index is not None
            and self.server.phone_control_clients() == 0
            and not self.settings.streaming
        ):
            target = first_local_index
        self.source_card.set_current_index(target)
        self._update_custom_source_enabled()
        self._cameras_scanned = True
        self._scanning_cameras = False
        self._discovered_camera_labels = [
            self._camera_labels_by_source.get(
                device.get("source"), f"Camera {device.get('source')}"
            )
            for device in devices
        ]
        self._rebuild_devices()
        self._refresh_preview_idle_text()
        self._update_source_specific_controls()
        self._refresh_source_capabilities()
        self._update_stream_button()

    def _refresh_preview_idle_text(self) -> None:
        if self._discovered_camera_labels:
            cameras = ", ".join(self._discovered_camera_labels)
            self.preview.set_idle_text(
                f"No source connected\nAvailable: {cameras}\nClick here or press Start streaming."
            )
        elif self._cameras_scanned:
            self.preview.set_idle_text(
                "No local cameras detected\nConnect a camera or choose Phone, then click Refresh."
            )
        else:
            self.preview.set_idle_text(
                "No source connected\nConnect a phone or local camera to begin."
            )

    def _set_custom_source(self, value: str) -> None:
        self._syncing_ui = True
        try:
            for i in range(self.source_card.cmb_source.count()):
                data = self.source_card.cmb_source.itemData(i)
                if isinstance(data, dict) and data.get("type") == "custom":
                    self.source_card.cmb_source.setCurrentIndex(i)
                    break
            self.source_card.txt_custom_source.setText(value)
            self._update_custom_source_enabled()
        finally:
            self._syncing_ui = False
        self._capabilities_key = None
        self._refresh_source_capabilities()
        self._update_source_specific_controls()
        self._update_stream_button()

    def _resolve_local_source(self) -> int | str | None:
        source = self._selected_source()
        if source.get("type") == "custom":
            text = self.source_card.custom_text()
            if not text:
                self._set_toast(
                    "Enter a camera index, device path, or stream URL", error=True
                )
                return None
            from ..local_camera import parse_camera_source

            return parse_camera_source(text)
        if source.get("type") == "local":
            return source.get("source")
        return None

    # -- stream / recording -------------------------------------------------

    def _toggle_stream(self) -> None:
        source = self._selected_source()
        if source.get("type") == "phone":
            next_state = not self.settings.streaming
            self._apply_patch({"streaming": next_state})
            if not next_state:
                self._clear_preview()
            self._refresh_status()
            return
        if self.server.local_camera_active():
            self.server.stop_local_camera()
            if self.pipeline.is_recording:
                path = self.pipeline.stop_recording()
                self._recording_started_at = None
                if path is not None:
                    self._set_toast("Recording saved", subtitle=path.name)
            self._clear_preview()
        else:
            local_source = self._resolve_local_source()
            if local_source is None:
                return
            try:
                self.server.start_local_camera(local_source)
            except (RuntimeError, OSError) as exc:
                self._set_toast(str(exc), error=True)
                self._update_stream_button()
                self._refresh_status()
                return
        self._update_stream_button()
        self._refresh_status()

    def _on_preview_pan(self, zx: float, zy: float) -> None:
        self._apply_patch({"zoom_x": zx, "zoom_y": zy})

    def _on_preview_zoom(self, zoom: float) -> None:
        self._apply_patch({"zoom": zoom})

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _take_snapshot(self) -> None:
        try:
            path = self.pipeline.save_snapshot()
            self._set_toast("Snapshot saved", subtitle=path.name)
        except (RuntimeError, OSError) as exc:
            self._set_toast(str(exc), error=True)

    def _open_output_folder(self) -> None:
        try:
            self.config.output_dir.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config.output_dir)))
        except OSError as exc:
            self._set_toast(str(exc), error=True)

    def _toggle_recording(self) -> None:
        if self.pipeline.is_recording:
            path = self.pipeline.stop_recording()
            self._recording_started_at = None
            self.left_stack.setCurrentWidget(self.quick_card)
            self.left_stack.setFixedHeight(204)
            self._set_toast("Recording saved", subtitle=path.name if path else "")
        else:
            try:
                self.pipeline.start_recording()
            except (RuntimeError, OSError) as exc:
                self._set_toast(str(exc), error=True)
                return
            self._recording_started_at = time.monotonic()
            self.left_stack.setCurrentWidget(self.rec_card)
            self.left_stack.setFixedHeight(224)
            self._set_toast(
                "Recording started",
                subtitle="Recording the processed output to the output folder.",
            )
        self._refresh_status()

    # -- frame delivery -----------------------------------------------------

    def _enqueue_frame(self, raw_rgb: bytes, w: int, h: int) -> None:
        with self._frame_lock:
            self._pending_frame = (raw_rgb, w, h)
            if self._frame_signal_pending:
                return
            self._frame_signal_pending = True
        self.frame_signal.emit()

    def _deliver_pending_frame(self) -> None:
        with self._frame_lock:
            frame = self._pending_frame
            self._pending_frame = None
            if frame is None:
                self._frame_signal_pending = False
                return
        raw_rgb, w, h = frame
        img = QImage(raw_rgb, w, h, w * 3, QImage.Format_RGB888).copy()
        self.preview.set_frame_pixmap(QPixmap.fromImage(img))
        with self._frame_lock:
            if self._pending_frame is None:
                self._frame_signal_pending = False
                return
        QTimer.singleShot(0, self.frame_signal.emit)

    def _on_remote_settings(self, _settings: dict) -> None:
        self._sync_controls_from_settings()

    # -- ADB / devices / status / toasts ------------------------------------

    def _set_adb_devices(self, text: str) -> None:
        self._adb_has_devices = text.startswith("ADB: ")
        self.connect_card.set_adb_devices_text(text)
        self._rebuild_devices()

    def _set_adb_device_list(self, devices: list) -> None:
        self._adb_device_list = list(devices)
        self._rebuild_devices()
        if hasattr(self, "_diag_sub"):
            self._diag_sub.setText(f"Last check {time.strftime('%H:%M:%S')}")

    def _clear_device_rows(self) -> None:
        while self.device_list_layout.count():
            item = self.device_list_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _device_row(self, label: str, icon_name: str, active: bool) -> QWidget:
        row = QWidget()
        row.setFixedHeight(34)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(10, 0, 12, 0)
        lay.setSpacing(10)
        lay.addWidget(Icon(icon_name, 15, TEXT_MUTED))
        lbl = QLabel(label)
        lbl.setStyleSheet("color: #aab4c4; font-size: 10px;")
        lbl.setToolTip(label)
        lay.addWidget(lbl, stretch=1)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {ACCENT if active else '#6b7688'}; font-size: 7px;")
        lay.addWidget(dot)
        return row

    def _rebuild_devices(self) -> None:
        if not hasattr(self, "device_list_layout"):
            return
        self._clear_device_rows()
        rows = 0
        for dev in self._adb_device_list:
            model = (
                getattr(dev, "model", "")
                or getattr(dev, "serial", "")
                or "Android phone"
            ).replace("_", " ")
            state = getattr(dev, "state", "")
            self.device_list_layout.addWidget(
                self._device_row(model, "phone", state == "device")
            )
            rows += 1
        for name in self._discovered_camera_labels:
            self.device_list_layout.addWidget(self._device_row(name, "camera", True))
            rows += 1
        if rows == 0:
            empty = QLabel("No devices yet")
            empty.setStyleSheet("color: #aab4c4; font-size: 10px;")
            empty_wrap = QWidget()
            ew_lay = QHBoxLayout(empty_wrap)
            ew_lay.setContentsMargins(8, 2, 8, 4)
            ew_lay.addWidget(empty)
            self.device_list_layout.addWidget(empty_wrap)
            connect = QPushButton()
            connect.setObjectName("RowButton")
            connect.setFixedHeight(34)
            connect.setCursor(Qt.PointingHandCursor)
            c_lay = QHBoxLayout(connect)
            c_lay.setContentsMargins(12, 0, 10, 0)
            c_lay.setSpacing(10)
            ic = Icon("link", 15, "#f4f7fb")
            ic.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            c_lay.addWidget(ic)
            lbl = QLabel("Connect a device")
            lbl.setStyleSheet("color: #f4f7fb; font-size: 11px; font-weight: 600;")
            lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            c_lay.addWidget(lbl, stretch=1)
            connect.clicked.connect(self._adb_connect)
            self.device_list_layout.addWidget(connect)

    def _set_toast(self, text: str, error: bool = False, subtitle: str = "") -> None:
        if not hasattr(self, "toast"):
            return
        self._toast_serial += 1
        serial = self._toast_serial
        if subtitle:
            title = text
        elif error:
            title, subtitle = text, ""
        elif text.startswith("Saved: "):
            title, subtitle = "Snapshot saved", text[len("Saved: ") :]
        elif text.startswith("USB ready"):
            title, subtitle = "Connected", text
        elif text.startswith("ADB error"):
            title, subtitle = "ADB error", text
        elif (
            "invite" in text.lower()
            or "Failed to invite" in text
            or text.startswith("Recording")
        ):
            title, subtitle = text, ""
        else:
            title, subtitle = text, ""
        self.toast.show_message(title, subtitle, error=error)
        QTimer.singleShot(3600, lambda: self._hide_toast(serial))

    def _hide_toast(self, serial: int) -> None:
        if serial == self._toast_serial and hasattr(self, "toast"):
            self.toast.hide()

    def _adb_connect(self) -> None:
        self.connect_card.set_connect_enabled(False)

        def worker() -> None:
            ok, msg = adb.setup_reverse_tunnel(self.config.h264_port)
            adb.setup_reverse_tunnel(self.config.control_port)
            if ok:
                launched, lmsg = adb.launch_native_app()
                self.toast_signal.emit(
                    "USB ready & launched app" if launched else f"USB ready ({lmsg})"
                )
            else:
                self.toast_signal.emit(f"ADB error: {msg}")
            self._refresh_adb_devices()

        threading.Thread(target=worker, daemon=True).start()
        QTimer.singleShot(1200, lambda: self.connect_card.set_connect_enabled(True))

    def _refresh_adb_devices(self) -> None:
        def worker() -> None:
            ok, devs, msg = adb.list_devices()
            if not ok:
                text = msg or "ADB unavailable"
                devices: list[Any] = []
            elif not devs:
                text = "No ADB devices"
                devices = []
            else:
                text = "ADB: " + ", ".join(
                    f"{d.model or d.serial} ({d.state})" for d in devs
                )
                devices = list(devs)
            self.adb_device_list_signal.emit(devices)
            self.adb_devices_signal.emit(text)

        threading.Thread(target=worker, daemon=True).start()

    def _show_settings_dialog(self) -> None:
        if self.settings_overlay is not None:
            self.settings_overlay.deleteLater()
        overlay = SettingsOverlay(
            self.centralWidget(),
            self.settings,
            self.config,
            self._last_status,
            on_apply_patch=self._apply_patch,
            pairing_code=self.server.new_pairing_code(),
            on_new_pairing_code=self.server.new_pairing_code,
        )
        overlay.setGeometry(self.centralWidget().rect())
        overlay.show()
        overlay.raise_()
        overlay.setFocus()
        self.settings_overlay = overlay

    def _show_help(self) -> None:
        self._set_toast(
            "Shortcuts: P start/stop · S snapshot · R record · Esc fullscreen/advanced"
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit,)):
            super().keyPressEvent(event)
            return
        key = event.key()
        if key == Qt.Key_P:
            self._toggle_stream()
        elif key == Qt.Key_S:
            self._take_snapshot()
        elif key == Qt.Key_R:
            self._toggle_recording()
        elif key == Qt.Key_Escape:
            if self.isFullScreen():
                self.showNormal()
            elif self.controls_card.advanced_panel.isVisible():
                self.controls_card._toggle_advanced()
        else:
            super().keyPressEvent(event)

    # -- periodic status refresh -------------------------------------------

    def _refresh_status(self) -> None:
        st = self.server.get_full_status()
        self._last_status = st
        if self._selected_source().get("type") == "phone":
            phone_caps = st.get("phone_capabilities") or {}
            if phone_caps.get("resolutions") and phone_caps.get("fps"):
                auto_controls = phone_caps.get("auto_controls") or {
                    "auto_white_balance": True,
                    "auto_exposure": True,
                    "auto_focus": True,
                }
                manual_controls = phone_caps.get("manual_controls") or {
                    "exposure": {"supported": True},
                    "balance": {"supported": True},
                    "focus": {"supported": True},
                }
                self._apply_capabilities(
                    phone_caps.get("resolutions") or [],
                    phone_caps.get("fps") or [],
                    auto_controls,
                    manual_controls,
                )

        local_active = bool(st.get("local_camera_active"))
        local_error = str(st.get("local_camera_error") or "")
        phone_clients = int(st.get("phone_clients") or 0)
        connected = bool(st.get("connected")) or phone_clients > 0
        stream_working = bool(st.get("connected")) and (
            local_active or (phone_clients > 0 and bool(self.settings.streaming))
        )
        if not stream_working and self.preview._pixmap is not None:
            self.preview.clear_frame()

        prev_working = bool(getattr(self, "_prev_stream_working", False))
        if stream_working and not prev_working:
            self._log_event(
                "INFO",
                f"Session started · {self.settings.width}x{self.settings.height} · H.264",
            )
        elif (
            prev_working
            and not stream_working
            and self.settings.streaming
            and phone_clients == 0
        ):
            self._log_event("ERROR", "USB device removed (ENODEV)")
            self._log_event("WARN", "Virtual camera stopped publishing")
        elif prev_working and not stream_working and not self.settings.streaming:
            self._log_event("INFO", "Stream stopped")
        self._prev_stream_working = stream_working

        self._apply_view_mode(
            st, local_active, stream_working, phone_clients, connected
        )
        if stream_working and self._stream_started_at is None:
            self._stream_started_at = time.monotonic()
        elif not stream_working:
            self._stream_started_at = None

        self._update_vcam_mode(st)
        if (
            self._vcam_overlay is not None
            and self._vcam_overlay.isVisible()
            and not self._vcam_error_active
        ):
            self._vcam_overlay.hide()
        self._update_stream_button()
        self._update_topbar(st, local_active, stream_working, phone_clients, connected)
        self._update_kpi(st, local_active)
        self._update_recording_card(st)
        self._update_preview(st, local_active, stream_working, phone_clients)
        self._update_source_card_info()
        self._update_vcam_card(st)
        if self._first_run_mode:
            self._update_connect_rail(st)

        if local_error:
            self._set_source_info(f"Camera error: {local_error}", error=True)
            if self.preview._pixmap is None or self.preview._pixmap.isNull():
                self.preview.set_idle_text(
                    f"Camera stream lost\n{local_error}", error=True
                )
        elif self._scanning_cameras:
            self._set_source_info("Scanning cameras...")
        else:
            self._set_source_info()
            if self.preview._pixmap is None or self.preview._pixmap.isNull():
                self._refresh_preview_idle_text()

        wifi_addrs = st.get("native_wifi_addrs") or [
            f"127.0.0.1:{self.config.h264_port}"
        ]
        phones = st.get("discovered_phones") or []
        self._wifi_phone_ips = self.connect_card.set_wifi_phones(
            phones, self._confirm_wifi, self._wifi_phone_ips
        )
        src = (
            f"{st['source_width']}x{st['source_height']}"
            if st.get("source_width")
            else "-"
        )
        rx_mbps = float(st.get("rx_kbps") or 0) / 1000.0
        total_mb = float(st.get("total_bytes") or 0) / (1024 * 1024)
        tech_peer = (
            self._display_source_name(st.get("active_peer"))
            if local_active
            else (st.get("active_peer") or "")
        )
        fps = float(st.get("fps") or 0.0)
        transport = st.get("active_transport") or "None"
        transport_line = f"{transport} · {tech_peer}" if tech_peer else str(transport)
        bt_short = (
            f"RFCOMM ch{st.get('bt_channel')} (listening)"
            if st.get("bt_active")
            else "Unavailable"
        )
        self.tech_card.set_text(
            f"Transport : {transport_line}\n"
            f"Codec     : {st.get('codec') or 'Idle'}\n"
            f"Decode    : {float(st.get('decode_ms') or 0):.1f} ms\n"
            f"Source    : {src}\n"
            f"Output    : {self.settings.width}x{self.settings.height}\n"
            f"FPS       : {fps:.1f}\n"
            f"Bitrate   : {rx_mbps:.2f} Mbps\n"
            f"Total     : {total_mb:.2f} MB\n"
            f"Frames    : {st.get('total_frames', 0)}\n"
            f"USB       : {st.get('native_usb_addr')}\n"
            f"Wi-Fi     : {wifi_addrs[0]}\n"
            f"Bluetooth : {bt_short}\n"
            f"H264 port : {self.config.h264_port}\n"
            f"Ctrl port : {self.config.control_port}\n"
            f"UDP port  : {self.config.discovery_port}"
        )

    def _apply_view_mode(
        self,
        st: dict,
        local_active: bool,
        stream_working: bool,
        phone_clients: int,
        connected: bool,
    ) -> None:
        control_clients = int(st.get("control_clients") or 0)
        if phone_clients > 0 and self.settings.streaming:
            self._had_phone_stream = True
            self._reconnecting_mode = False
            self._retry_failed_mode = False
            self._reconnect_attempt = 0
        if (
            not self.settings.streaming
            and not self._reconnecting_mode
            and not self._retry_failed_mode
        ):
            self._had_phone_stream = False
        error_mode = bool(
            (
                (
                    self._had_phone_stream
                    and self.settings.streaming
                    and phone_clients == 0
                    and not local_active
                    and not stream_working
                )
                or self._reconnecting_mode
                or self._retry_failed_mode
            )
            and not stream_working
            and not local_active
        )

        first_run = bool(
            not stream_working
            and not local_active
            and not self.settings.streaming
            and phone_clients == 0
            and control_clients == 0
        )
        if error_mode:
            first_run = False
        self._first_run_mode = first_run
        self._error_mode = error_mode
        self.normal_left.setVisible(not first_run and not error_mode)
        self.first_run_left.setVisible(first_run)
        self.error_left.setVisible(error_mode)
        if first_run:
            self.rail_stack.setCurrentWidget(self.connect_rail)
        elif error_mode:
            self.rail_stack.setCurrentWidget(self.blank_rail)
        elif self.rail_stack.currentWidget() in (self.connect_rail, self.blank_rail):
            if self._active_nav == "sources":
                self.rail_stack.setCurrentWidget(self.sources_rail)
            elif self._active_nav == "telemetry":
                self.rail_stack.setCurrentWidget(self.telemetry_rail)
            else:
                self.rail_stack.setCurrentWidget(self.controls_card)
                tab_map = {
                    "video": "camera",
                    "controls": "image",
                    "overlays": "overlay",
                }
                self.controls_card.set_tab(
                    tab_map.get(self._active_nav, "camera"), emit=False
                )

    def _update_topbar(
        self,
        st: dict,
        local_active: bool,
        stream_working: bool,
        phone_clients: int,
        connected: bool,
    ) -> None:
        is_recording = bool(st.get("is_recording"))
        if getattr(self, "_first_run_mode", False):
            self.lbl_screen_title.setText("Welcome to LKam")
            self.lbl_screen_subtitle.setText(
                "Connect a phone or camera to start a session"
            )
            self.action_box.hide()
            self.btn_help_top.hide()
            self.btn_settings_top.show()
            self.pill_status.setText("NO SOURCE")
            self.pill_status.set_variant("PillIdle")
            self.pill_status.show()
            self.pill_latency.hide()
            self.pill_rec.hide()
            return
        if getattr(self, "_error_mode", False):
            self.lbl_screen_title.setText("Live preview")
            if self._retry_failed_mode:
                self.lbl_screen_subtitle.setText(
                    f"{self._phone_display_name()} · retry failed {self._retry_failed_at}"
                )
            else:
                self.lbl_screen_subtitle.setText(
                    f"{self._phone_display_name()} · disconnected"
                )
            self.action_box.hide()
            self.btn_help_top.hide()
            self.btn_settings_top.show()
            self.pill_status.setText("DISCONNECTED")
            self.pill_status.set_variant("PillLive")
            self.pill_status.show()
            self.pill_latency.hide()
            self.pill_rec.hide()
            return
        self.action_box.show()
        self.btn_help_top.show()
        self.btn_settings_top.show()
        measured_fps = float(st.get("fps") or 0.0)
        fps = measured_fps if measured_fps > 0 else float(self.settings.fps)
        sw = int(st.get("source_width") or self.settings.width)
        sh = int(st.get("source_height") or self.settings.height)
        if local_active:
            local_name = self._display_source_name(st.get("local_camera_source"))
            title = "Local camera"
            subtitle = f"{local_name} · UVC · {sw} × {sh} · {round(fps)} fps"
        else:
            titles = {
                "video": "Live preview",
                "sources": "Sources",
                "controls": "Camera controls",
                "overlays": "Overlay editor",
                "telemetry": "Telemetry",
            }
            title = titles.get(self._active_nav, "Live preview")
            if is_recording:
                title = "Overlay editor"
            if stream_working or phone_clients > 0 or connected:
                device = self._phone_display_name()
                transport = str(st.get("active_transport") or "USB")
                if transport == "TCP":
                    transport = "USB 2.0"
                elif transport == "Local Camera":
                    transport = "USB"
                subtitle = f"{device} · {transport} · {sw} × {sh} · {round(fps)} fps"
                if is_recording:
                    subtitle += (
                        f" · recording to {_display_path(self.config.output_dir)}"
                    )
            elif self.settings.streaming:
                subtitle = f"{self._phone_display_name()} · connecting..."
            else:
                subtitle = (
                    "No source connected · choose Sources to connect a phone or camera"
                )
        self.lbl_screen_title.setText(title)
        self.lbl_screen_subtitle.setText(subtitle)

        self._set_button_content(self.btn_snapshot, "", "Snapshot", "TopAction")
        if is_recording:
            self._set_button_content(
                self.btn_record, "stop", "Stop recording", "TopRecordActive"
            )
        else:
            self._set_button_content(
                self.btn_record, "record", "Record", "TopAction", icon_color=DANGER
            )

        if is_recording:
            for btn in (self.btn_snapshot, self.btn_record, self.btn_stream):
                self.action_layout.removeWidget(btn)
            self.action_layout.addWidget(self.btn_stream)
            self.action_layout.addWidget(self.btn_snapshot)
            self.action_layout.addWidget(self.btn_record)
        else:
            for btn in (self.btn_snapshot, self.btn_record, self.btn_stream):
                self.action_layout.removeWidget(btn)
            self.action_layout.addWidget(self.btn_snapshot)
            self.action_layout.addWidget(self.btn_record)
            self.action_layout.addWidget(self.btn_stream)

        decode_ms = float(st.get("decode_ms") or 0.0)
        self.pill_status.setStyleSheet("")
        self.pill_latency.setStyleSheet("")
        if is_recording:
            self.pill_status.hide()
            self.pill_latency.hide()
            self.pill_rec.setText("REC")
            self.pill_rec.set_variant("PillLive")
            self.pill_rec.show()
        elif local_active:
            self.pill_status.setText("CAM 2")
            self.pill_status.set_variant("PillTeal")
            self.pill_status.show()
            if decode_ms > 0:
                self.pill_latency.setText(f"● {round(decode_ms)} ms")
                self.pill_latency.set_variant("PillTeal")
                self.pill_latency.show()
            else:
                self.pill_latency.hide()
            self.pill_rec.hide()
        elif stream_working or connected:
            self.pill_status.setText("LIVE")
            self.pill_status.set_variant("PillLive")
            self.pill_status.show()
            if decode_ms > 0:
                self.pill_latency.setText(f"{round(decode_ms)} ms")
                self.pill_latency.set_variant("PillTeal")
                self.pill_latency.show()
            else:
                self.pill_latency.hide()
            self.pill_rec.hide()
        elif phone_clients > 0 or self.settings.streaming:
            self.pill_status.setText("CONNECTING")
            self.pill_status.set_variant("PillIdle")
            self.pill_status.show()
            self.pill_latency.hide()
            self.pill_rec.hide()
        else:
            self.pill_status.setText("OFF")
            self.pill_status.set_variant("PillIdle")
            self.pill_status.show()
            self.pill_latency.hide()
            self.pill_rec.hide()
        if self._vcam_card_active and not is_recording:
            self.pill_status.show()
            if self._vcam_error_active:
                self.pill_status.setText("●  PREVIEW ONLY")
                self.pill_status.setStyleSheet(
                    "background-color: #2b2210; border: 1px solid #f5b942; color: #f5b942;"
                    " border-radius: 11px; padding: 3px 10px; font-size: 10px; font-weight: 600;"
                )
            else:
                self.pill_status.setText("●  PUBLISHING")
                self.pill_status.setStyleSheet(
                    "background-color: #0f2a27; border: 1px solid #1f6b5c; color: #4fe3c1;"
                    " border-radius: 11px; padding: 3px 10px; font-size: 10px; font-weight: 600;"
                )
            self.pill_latency.hide()
            self.pill_rec.hide()
        if self._narrow_mode:
            self.pill_latency.hide()

    def _update_kpi(self, st: dict, local_active: bool) -> None:
        fps = float(st.get("fps") or 0.0)
        rx_mbps = float(st.get("rx_kbps") or 0) / 1000.0
        is_recording = bool(st.get("is_recording"))
        rec_duration = float(st.get("recording_duration") or 0.0)
        if local_active:
            sw = int(st.get("source_width") or self.settings.width)
            sh = int(st.get("source_height") or self.settings.height)
            values = [
                str(sw),
                str(sh),
                f"{fps:.0f}" if fps > 0 else "—",
                f"{rx_mbps:.1f}" if rx_mbps > 0 else "—",
            ]
            labels = ["WIDTH", "HEIGHT", "FPS", "BITRATE"]
        elif is_recording:
            written_gb = "—"
            rec_file = str(st.get("recording_file") or "")
            if rec_file:
                try:
                    written_gb = f"{Path(rec_file).stat().st_size / 1_000_000_000:.1f}"
                except OSError:
                    written_gb = "—"
            values = [
                _fmt_mmss(rec_duration),
                _res_tag(self.settings.width, self.settings.height),
                f"{rx_mbps:.1f}" if rx_mbps > 0 else "—",
                written_gb,
            ]
            labels = ["REC TIME", "OUTPUT", "BITRATE", "GB WRITTEN"]
        else:
            decode_ms = float(st.get("decode_ms") or 0.0)
            values = [
                _res_tag(self.settings.width, self.settings.height),
                f"{fps:.0f}" if fps > 0 else "—",
                f"{rx_mbps:.1f}" if rx_mbps > 0 else "—",
                f"{round(decode_ms)}" if decode_ms > 0 else "—",
            ]
            labels = ["OUTPUT", "FPS", "BITRATE", "LATENCY"]
        for i in range(4):
            self.kpi_values[i].setText(values[i])
            self.kpi_labels[i].setText(labels[i])

    def _update_preview(
        self,
        st: dict,
        local_active: bool,
        stream_working: bool,
        phone_clients: int,
    ) -> None:
        is_recording = bool(st.get("is_recording"))
        fps = float(st.get("fps") or 0.0)
        rx_mbps = float(st.get("rx_kbps") or 0) / 1000.0
        out_w = self.settings.width
        out_h = self.settings.height
        if local_active:
            src_w = int(st.get("source_width") or out_w)
            src_h = int(st.get("source_height") or out_h)
            self.preview.mode = "REC" if is_recording else "CAM 2"
            self.preview.source_text = f"Desk camera · {self._display_source_name(st.get('local_camera_source'))}"
            meta_bits = []
            if fps > 0:
                meta_bits.append(_hud_res(src_w, src_h, fps))
            if rx_mbps > 0:
                meta_bits.append(f"{rx_mbps:.1f} Mbps")
            self.preview.meta_text = (
                " · ".join(meta_bits) if (stream_working or local_active) else ""
            )
        elif stream_working:
            self.preview.mode = "REC" if is_recording else "LIVE"
            facing = "Front" if self.settings.facing == "user" else "Back"
            self.preview.source_text = f"{self._phone_display_name()} · {facing} camera"
            meta_bits = []
            if fps > 0:
                meta_bits.append(_hud_res(out_w, out_h, fps))
            if rx_mbps > 0:
                meta_bits.append(f"{rx_mbps:.1f} Mbps")
            self.preview.meta_text = " · ".join(meta_bits)
        else:
            self.preview.mode = "IDLE"
            self.preview.source_text = ""
            self.preview.meta_text = ""
        self.preview.recording = is_recording
        if is_recording:
            self.preview.timer_text = _fmt_hms(
                float(st.get("recording_duration") or 0.0)
            )
        elif stream_working and self._stream_started_at is not None:
            self.preview.timer_text = _fmt_hms(
                time.monotonic() - self._stream_started_at
            )
        else:
            self.preview.timer_text = ""
        self.preview.show_grid = self._grid_on
        self.preview.show_safe_area = self._safe_area_on
        self.preview.update()

    def _update_recording_card(self, st: dict) -> None:
        is_recording = bool(st.get("is_recording"))
        if is_recording:
            self.left_stack.setCurrentWidget(self.rec_card)
            self.left_stack.setFixedHeight(224)
            rec_duration = float(st.get("recording_duration") or 0.0)
            self.lbl_rec_timer.setText(_fmt_hms(rec_duration))
        else:
            if self.left_stack.currentWidget() is self.rec_card:
                self.left_stack.setCurrentWidget(self.quick_card)
                self.left_stack.setFixedHeight(204)

    def _update_vcam_card(self, st: dict) -> None:
        if not st.get("vcam_enabled"):
            self.lbl_vcam_dot.setStyleSheet("color: #6b7688; font-size: 7px;")
            self.lbl_vcam_status.setText("Not publishing")
            self.lbl_vcam_status.setStyleSheet("color: #aab4c4; font-size: 9px;")
            self.lbl_vcam_badge.setText("OFF")
            self.lbl_vcam_badge.setStyleSheet(
                "color: #aab4c4; font-size: 8px; font-weight: 600;"
            )
        elif st.get("vcam_active"):
            device = str(st.get("vcam_device") or self.config.vcam_device or "Active")
            self.lbl_vcam_dot.setStyleSheet(f"color: {ACCENT}; font-size: 7px;")
            self.lbl_vcam_status.setText(device)
            self.lbl_vcam_status.setStyleSheet("color: #aab4c4; font-size: 9px;")
            self.lbl_vcam_badge.setText("LIVE")
            self.lbl_vcam_badge.setStyleSheet(
                f"color: {GREEN}; font-size: 8px; font-weight: 600;"
            )
        else:
            err = st.get("vcam_error")
            if err:
                self.lbl_vcam_dot.setStyleSheet(f"color: {DANGER}; font-size: 7px;")
                self.lbl_vcam_status.setText("Virtual cam error")
                self.lbl_vcam_status.setStyleSheet(
                    f"color: {DANGER_TEXT}; font-size: 9px;"
                )
                self.lbl_vcam_badge.setText("ERR")
                self.lbl_vcam_badge.setStyleSheet(
                    f"color: {DANGER}; font-size: 8px; font-weight: 600;"
                )
                self.lbl_vcam_status.setToolTip(str(err))
            else:
                self.lbl_vcam_dot.setStyleSheet("color: #6b7688; font-size: 7px;")
                self.lbl_vcam_status.setText("Not active")
                self.lbl_vcam_status.setStyleSheet("color: #aab4c4; font-size: 9px;")
                self.lbl_vcam_badge.setText("OFF")
                self.lbl_vcam_badge.setStyleSheet(
                    "color: #aab4c4; font-size: 8px; font-weight: 600;"
                )

    def _confirm_wifi(self, ip: str) -> None:
        ok = self.server.confirm_wifi_phone(ip)
        self._set_toast(
            f"Sent Wi-Fi invite to {ip}" if ok else f"Failed to invite {ip}",
            error=not ok,
        )
