"""Native cross-platform PySide6 desktop UI for LKam."""

from __future__ import annotations

import threading
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QImage, QMouseEvent, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from . import adb
from .config import AppConfig, RESOLUTION_PRESETS, StreamSettings
from .face_detector import face_detection_available
from .local_camera import (
    discover_local_cameras,
    parse_camera_source,
    probe_camera_capabilities,
)
from .pipeline import FramePipeline
from .server import WebcamServer

DARK_STYLE = """
QMainWindow, QWidget#Root, QWidget#RightContainer {
    background-color: #0f1117;
}
QWidget {
    color: #eef1f7;
    font-family: Inter, "Segoe UI", sans-serif;
    font-size: 13px;
}
QLabel {
    background-color: transparent;
}
QFrame#Card {
    background-color: #181b24;
    border: 1px solid #2e3446;
    border-radius: 10px;
}
QLabel#Title {
    font-size: 16px;
    font-weight: 700;
}
QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 600;
    margin-bottom: 4px;
}
QLabel#Muted {
    color: #98a2b3;
    font-size: 12px;
}
QLabel#Badge {
    background-color: #222633;
    border: 1px solid #2e3446;
    border-radius: 11px;
    padding: 4px 10px;
    color: #98a2b3;
    font-weight: 600;
    font-size: 12px;
}
QLabel#MonoBox {
    background-color: #222633;
    border: 1px solid #2e3446;
    border-radius: 8px;
    padding: 8px 10px;
    font-family: monospace;
    font-size: 12px;
    color: #cbd5e1;
}
QPushButton {
    background-color: #222633;
    border: 1px solid #2e3446;
    border-radius: 8px;
    padding: 7px 12px;
    font-weight: 600;
}
QPushButton:hover {
    border-color: #4f8cff;
}
QPushButton#Primary {
    background-color: #4f8cff;
    border-color: #4f8cff;
    color: #ffffff;
}
QPushButton#Danger {
    background-color: #ef4444;
    border-color: #ef4444;
    color: #ffffff;
}
QPushButton:checked {
    background-color: #243b6b;
    border-color: #4f8cff;
    color: #cfe0ff;
}
QComboBox {
    background-color: #222633;
    border: 1px solid #2e3446;
    border-radius: 8px;
    padding: 5px 10px;
}
QComboBox:disabled {
    color: #6b7280;
    background-color: #181b24;
}
QLineEdit {
    background-color: #222633;
    border: 1px solid #2e3446;
    border-radius: 8px;
    padding: 6px 10px;
    color: #eef1f7;
    selection-background-color: #4f8cff;
    selection-color: #ffffff;
}
QLineEdit:focus {
    border-color: #4f8cff;
}
QLineEdit:disabled {
    color: #6b7280;
    background-color: #181b24;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #2e3446;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #4f8cff;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #eef1f7;
    border: 2px solid #4f8cff;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}
QSlider::handle:horizontal:hover {
    background: #ffffff;
    border-color: #7aa8ff;
}
QScrollBar:vertical {
    background: #0f1117;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2e3446;
    min-height: 24px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #4f8cff;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
QScrollBar:horizontal {
    background: #0f1117;
    height: 10px;
    margin: 0;
}
QScrollBar::handle:horizontal {
    background: #2e3446;
    min-width: 24px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal:hover {
    background: #4f8cff;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
}
"""


class PreviewLabel(QLabel):
    """Video preview supporting drag-to-pan when zoomed and mouse-wheel zoom."""

    pan_changed = Signal(float, float)
    zoom_changed = Signal(float)
    start_requested = Signal()

    def __init__(self, settings: StreamSettings) -> None:
        super().__init__(
            "◉\n\nNo active video source\n\nClick here or press Start Stream."
        )
        self.settings = settings
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumSize(220, 160)
        self._apply_idle_style(error=False)
        self._pixmap: QPixmap | None = None
        self._dragging = False
        self._start_pos = None
        self._start_zx = 0.5
        self._start_zy = 0.5

    def _apply_idle_style(self, error: bool) -> None:
        color = "#fca5a5" if error else "#98a2b3"
        border = "#ef4444" if error else "#2e3446"
        self.setStyleSheet(
            f"background-color: #08090d; border: 1px solid {border}; border-radius: 8px; "
            f"color: {color}; padding: 24px; font-size: 13px;"
        )

    def set_frame_pixmap(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self._render_scaled()

    def set_idle_text(self, text: str, error: bool = False) -> None:
        if self._pixmap is None or self._pixmap.isNull():
            self._apply_idle_style(error)
            self.setText(text)

    def clear_frame(self) -> None:
        self._pixmap = None
        self.clear()
        self._apply_idle_style(False)
        self.update_cursor()

    def _render_scaled(self) -> None:
        if self._pixmap is None or self._pixmap.isNull():
            return
        target = self.contentsRect().size()
        if target.width() <= 0 or target.height() <= 0:
            return
        scaled = self._pixmap.scaled(target, Qt.KeepAspectRatio, Qt.FastTransformation)
        self.setPixmap(scaled)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self._render_scaled()

    def update_cursor(self) -> None:
        if self._dragging:
            self.setCursor(Qt.ClosedHandCursor)
        elif self._pixmap is None or self._pixmap.isNull():
            self.setCursor(Qt.PointingHandCursor)
        elif self.settings.zoom > 1.01:
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and (
            self._pixmap is None or self._pixmap.isNull()
        ):
            event.accept()
            return
        if event.button() == Qt.LeftButton and self.settings.zoom > 1.01:
            self._dragging = True
            self._start_pos = event.position()
            self._start_zx = self.settings.zoom_x
            self._start_zy = self.settings.zoom_y
            self.update_cursor()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and self._start_pos is not None:
            w = max(1, self.width())
            h = max(1, self.height())
            z = max(1.01, self.settings.zoom)
            dx = (event.position().x() - self._start_pos.x()) / (w / z)
            dy = (event.position().y() - self._start_pos.y()) / (h / z)
            nx = max(0.0, min(1.0, round(self._start_zx - dx, 2)))
            ny = max(0.0, min(1.0, round(self._start_zy - dy, 2)))
            self.pan_changed.emit(nx, ny)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and (
            self._pixmap is None or self._pixmap.isNull()
        ):
            self.start_requested.emit()
            event.accept()
            return
        if self._dragging:
            self._dragging = False
            self.update_cursor()
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = 0.1 if event.angleDelta().y() > 0 else -0.1
        nz = max(1.0, min(3.0, round(self.settings.zoom + delta, 1)))
        if nz != self.settings.zoom:
            self.zoom_changed.emit(nz)
        event.accept()


class MainWindow(QMainWindow):
    """Main native desktop window with fixed video preview and scrollable controls."""

    frame_signal = Signal()
    toast_signal = Signal(str)
    remote_settings_signal = Signal(dict)
    adb_devices_signal = Signal(str)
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
        self._body_vertical: bool | None = None
        self._face_detection_available = face_detection_available()

        self.setWindowTitle("LKam")
        self._fit_to_screen()
        self.setStyleSheet(DARK_STYLE)

        self.frame_signal.connect(self._deliver_pending_frame)
        self.toast_signal.connect(self._set_toast)
        self.remote_settings_signal.connect(self._on_remote_settings)
        self.pipeline.on_rgb_frame = self._enqueue_frame

        self._build_ui()
        self.adb_devices_signal.connect(self._set_adb_devices)
        self.camera_sources_signal.connect(self._set_camera_sources)
        self.capabilities_signal.connect(self._on_capabilities_probed)
        self.server.on_remote_settings = self.remote_settings_signal.emit
        self._sync_controls_from_settings()

        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._refresh_status)
        self._status_timer.start(750)
        self._adb_timer = QTimer(self)
        self._adb_timer.timeout.connect(self._refresh_adb_devices)
        self._adb_timer.start(5000)
        self._refresh_adb_devices()
        self._refresh_camera_sources()
        if initial_camera is not None:
            self._set_custom_source(initial_camera)
            self._toggle_stream()

    def _fit_to_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1220, 760)
            return
        avail = screen.availableGeometry()
        width = min(1220, max(480, int(avail.width() * 0.95)))
        height = min(760, max(400, int(avail.height() * 0.9)))
        self.resize(width, height)

    def _update_body_orientation(self) -> None:
        vertical = self.width() < 1000
        if vertical == self._body_vertical:
            return
        self._body_vertical = vertical
        if vertical:
            self._body_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self._body_layout.setStretchFactor(self._left_card, 1)
            self._body_layout.setStretchFactor(self._right_scroll, 1)
        else:
            self._body_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            self._body_layout.setStretchFactor(self._left_card, 3)
            self._body_layout.setStretchFactor(self._right_scroll, 2)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self._update_body_orientation()

    def _card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        return frame

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(10)

        # Header
        header = QVBoxLayout()
        header.setSpacing(6)
        title_row = QHBoxLayout()
        title = QLabel("LKam")
        title.setObjectName("Title")
        title_row.addWidget(title)
        title_row.addStretch()
        self.badge_stream = QLabel("No active source")
        self.badge_stream.setObjectName("Badge")
        title_row.addWidget(self.badge_stream)
        header.addLayout(title_row)
        badge_row = QHBoxLayout()
        self.badge_fps = QLabel("0.0 FPS")
        self.badge_fps.setObjectName("Badge")
        self.badge_vcam = QLabel("Virtual Cam: —")
        self.badge_vcam.setObjectName("Badge")
        self.badge_rec = QLabel("REC 0.0s")
        self.badge_rec.setObjectName("Badge")
        self.badge_rec.hide()
        for b in (self.badge_fps, self.badge_vcam, self.badge_rec):
            badge_row.addWidget(b)
        badge_row.addStretch()
        header.addLayout(badge_row)
        outer.addLayout(header)

        # Main split: video preview + scrollable controls
        body = QHBoxLayout()
        body.setSpacing(14)
        self._body_layout = body

        # Left column (ONLY the video preview card, never scrolls)
        left_card = self._card()
        self._left_card = left_card
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(14, 14, 14, 14)
        left_layout.setSpacing(10)

        lbl_prev = QLabel("Live Preview")
        lbl_prev.setObjectName("SectionTitle")
        left_layout.addWidget(lbl_prev)

        self.preview = PreviewLabel(self.settings)
        self.preview.pan_changed.connect(self._on_preview_pan)
        self.preview.zoom_changed.connect(self._on_preview_zoom)
        self.preview.start_requested.connect(self._toggle_stream)
        left_layout.addWidget(self.preview, stretch=1)

        actions = QGridLayout()
        actions.setHorizontalSpacing(6)
        actions.setVerticalSpacing(6)
        self.btn_stream = QPushButton("Start Stream")
        self.btn_stream.setObjectName("Primary")
        self.btn_stream.clicked.connect(self._toggle_stream)

        self.btn_snapshot = QPushButton("Snapshot")
        self.btn_snapshot.clicked.connect(self._take_snapshot)

        self.btn_record = QPushButton("Start Recording")
        self.btn_record.clicked.connect(self._toggle_recording)

        self.lbl_toast = QLabel("")
        self.lbl_toast.setObjectName("Muted")
        actions.addWidget(self.btn_stream, 0, 0)
        actions.addWidget(self.btn_snapshot, 0, 1)
        actions.addWidget(self.btn_record, 1, 0)
        actions.addWidget(self.lbl_toast, 1, 1)
        left_layout.addLayout(actions)

        self.lbl_vcam_hint = QLabel("")
        self.lbl_vcam_hint.setObjectName("Muted")
        self.lbl_vcam_hint.setWordWrap(True)
        self.lbl_vcam_hint.hide()
        left_layout.addWidget(self.lbl_vcam_hint)

        # Right column (Scrollable Controls)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(220)
        right_container = QWidget()
        right_container.setObjectName("RightContainer")
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(0, 0, 6, 0)
        right_layout.setSpacing(12)

        right_layout.addWidget(self._build_source_card())
        self.connect_card = self._build_connect_card()
        right_layout.addWidget(self.connect_card)
        self.controls_card = self._build_controls_card()
        self.controls_card.hide()
        right_layout.addWidget(self.controls_card)
        self.tech_card = self._build_tech_card()
        self.tech_card.hide()
        right_layout.addWidget(self.tech_card)
        right_layout.addStretch()

        scroll.setWidget(right_container)
        self._right_scroll = scroll
        body.addWidget(left_card, stretch=3)
        body.addWidget(scroll, stretch=2)
        outer.addLayout(body, stretch=1)
        for label in self.findChildren(QLabel, "SectionTitle"):
            label.setWordWrap(True)
        for combo in self.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(8)
        self._update_body_orientation()

    def _build_source_card(self) -> QFrame:
        card = self._card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        t = QLabel("Video Source")
        t.setObjectName("SectionTitle")
        lay.addWidget(t)

        row = QHBoxLayout()
        self.cmb_source = QComboBox()
        self.cmb_source.addItem("Phone (Android app)", {"type": "phone"})
        self.cmb_source.addItem("Custom camera / URL", {"type": "custom"})
        self.cmb_source.currentIndexChanged.connect(self._on_source_changed)
        self.btn_source_refresh = QPushButton("Refresh")
        self.btn_source_refresh.clicked.connect(self._refresh_camera_sources)
        row.addWidget(self.cmb_source, stretch=1)
        row.addWidget(self.btn_source_refresh)
        lay.addLayout(row)

        self.txt_custom_source = QLineEdit()
        self.txt_custom_source.setPlaceholderText("Camera index, device path, or URL")
        self.txt_custom_source.editingFinished.connect(self._on_custom_source_edited)
        self.txt_custom_source.setVisible(False)
        self.txt_custom_source.setEnabled(False)
        lay.addWidget(self.txt_custom_source)

        self.lbl_source_info = QLabel("")
        self.lbl_source_info.setObjectName("Muted")
        self.lbl_source_info.setWordWrap(True)
        self.lbl_source_info.hide()
        lay.addWidget(self.lbl_source_info)
        return card

    def _build_connect_card(self) -> QFrame:
        card = self._card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        t = QLabel("Connect Phone")
        t.setObjectName("SectionTitle")
        lay.addWidget(t)

        adb_row = QHBoxLayout()
        self.btn_adb_connect = QPushButton("Connect USB")
        self.btn_adb_connect.clicked.connect(self._adb_connect)
        self.btn_adb_refresh = QPushButton("Refresh")
        self.btn_adb_refresh.clicked.connect(self._refresh_adb_devices)
        adb_row.addWidget(self.btn_adb_connect)
        adb_row.addWidget(self.btn_adb_refresh)
        lay.addLayout(adb_row)

        self.lbl_adb_devices = QLabel("Checking ADB devices...")
        self.lbl_adb_devices.setObjectName("Muted")
        self.lbl_adb_devices.setWordWrap(True)
        lay.addWidget(self.lbl_adb_devices)

        self.wifi_phones_box = QVBoxLayout()
        lay.addLayout(self.wifi_phones_box)
        self._wifi_phone_ips: list[str] = []
        return card

    def _build_controls_card(self) -> QFrame:
        card = self._card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        t = QLabel("Camera & Image Controls")
        t.setObjectName("SectionTitle")
        lay.addWidget(t)

        # Resolution
        row_res = QHBoxLayout()
        row_res.addWidget(QLabel("Resolution"))
        self.cmb_res = QComboBox()
        for key, (w, h) in RESOLUTION_PRESETS.items():
            self.cmb_res.addItem(f"{key} ({w}x{h})", (w, h))
        self.cmb_res.currentIndexChanged.connect(self._on_res_changed)
        row_res.addWidget(self.cmb_res)
        lay.addLayout(row_res)

        # FPS
        row_fps = QHBoxLayout()
        row_fps.addWidget(QLabel("Frame Rate"))
        self.cmb_fps = QComboBox()
        for f in (15, 24, 30, 60):
            self.cmb_fps.addItem(f"{f} FPS", f)
        self.cmb_fps.currentIndexChanged.connect(self._on_fps_changed)
        row_fps.addWidget(self.cmb_fps)
        lay.addLayout(row_fps)

        # Framing
        row_frame = QHBoxLayout()
        row_frame.addWidget(QLabel("Framing"))
        self.cmb_framing = QComboBox()
        for label, value in (
            ("Fit (letterbox)", "fit"),
            ("Fill (center crop)", "fill"),
            ("Fill top", "fill-top"),
            ("Fill bottom", "fill-bottom"),
            ("Fill left", "fill-left"),
            ("Fill right", "fill-right"),
            ("Stretch", "stretch"),
        ):
            self.cmb_framing.addItem(label, value)
        self.cmb_framing.currentIndexChanged.connect(self._on_framing_changed)
        row_frame.addWidget(self.cmb_framing)
        lay.addLayout(row_frame)

        # Phone camera & Torch
        self.phone_controls = QWidget()
        row_cam = QGridLayout(self.phone_controls)
        row_cam.setContentsMargins(0, 0, 0, 0)
        self.btn_back = QPushButton("Back")
        self.btn_back.setCheckable(True)
        self.btn_front = QPushButton("Front")
        self.btn_front.setCheckable(True)
        self.btn_torch = QPushButton("Torch")
        self.btn_torch.setCheckable(True)
        self.btn_back.clicked.connect(
            lambda: self._apply_patch({"facing": "environment"})
        )
        self.btn_front.clicked.connect(lambda: self._apply_patch({"facing": "user"}))
        self.btn_torch.clicked.connect(
            lambda: self._apply_patch({"torch": not self.settings.torch})
        )
        row_cam.addWidget(self.btn_back, 0, 0)
        row_cam.addWidget(self.btn_front, 0, 1)
        row_cam.addWidget(self.btn_torch, 1, 0, 1, 2)
        lay.addWidget(self.phone_controls)

        # Per-feature camera/image control modes
        feature_modes = (
            ("exposure", "Exposure", "Exposure Level"),
            ("balance", "Balance", "Temperature"),
            ("focus", "Focus", "Focus Level"),
        )
        for key, title, slider_name in feature_modes:
            row_mode = QHBoxLayout()
            row_mode.addWidget(QLabel(title))
            combo = QComboBox()
            for label, value in (
                ("Hardware Auto", "hardware_auto"),
                ("Software Auto", "software_auto"),
                ("Manual", "manual"),
            ):
                combo.addItem(label, value)
            combo.currentIndexChanged.connect(
                lambda _idx=0, k=f"{key}_mode", c=combo: self._on_feature_mode_changed(
                    k, c
                )
            )
            row_mode.addWidget(combo, stretch=1)
            lay.addLayout(row_mode)
            if key == "exposure":
                self.cmb_exposure_mode = combo
                self.sld_exposure_value, self.lbl_exposure_value = self._add_slider(
                    lay,
                    slider_name,
                    0,
                    100,
                    50,
                    lambda v: self._apply_patch({"exposure_value": v}),
                )
            elif key == "balance":
                self.cmb_balance_mode = combo
                self.sld_balance_temp, self.lbl_balance_temp = self._add_slider(
                    lay,
                    slider_name,
                    2000,
                    10000,
                    5000,
                    lambda v: self._apply_patch({"balance_temperature": v}),
                    fmt=lambda v: f"{v}K",
                )
                self.sld_balance_temp.setSingleStep(100)
                self.sld_balance_temp.setPageStep(500)
            else:
                self.cmb_focus_mode = combo
                self.sld_focus_value, self.lbl_focus_value = self._add_slider(
                    lay,
                    slider_name,
                    0,
                    100,
                    50,
                    lambda v: self._apply_patch({"focus_value": v}),
                )
                self.focus_target_widget = QWidget()
                row_target = QHBoxLayout(self.focus_target_widget)
                row_target.setContentsMargins(0, 0, 0, 0)
                row_target.addWidget(QLabel("Focus Target"))
                self.cmb_focus_target = QComboBox()
                for label, value in (
                    ("Closest Face", "face"),
                    ("Center", "center"),
                ):
                    self.cmb_focus_target.addItem(label, value)
                self.cmb_focus_target.currentIndexChanged.connect(
                    self._on_focus_target_changed
                )
                row_target.addWidget(self.cmb_focus_target, stretch=1)
                lay.addWidget(self.focus_target_widget)

        # Transform
        row_tr = QGridLayout()
        self.btn_flip_h = QPushButton("Flip H")
        self.btn_flip_h.setCheckable(True)
        self.btn_flip_v = QPushButton("Flip V")
        self.btn_flip_v.setCheckable(True)
        self.btn_rotate = QPushButton("Rotate 0°")
        self.btn_flip_h.clicked.connect(
            lambda: self._apply_patch({"flip_h": not self.settings.flip_h})
        )
        self.btn_flip_v.clicked.connect(
            lambda: self._apply_patch({"flip_v": not self.settings.flip_v})
        )
        self.btn_rotate.clicked.connect(
            lambda: self._apply_patch({"rotation": (self.settings.rotation + 90) % 360})
        )
        row_tr.addWidget(self.btn_flip_h, 0, 0)
        row_tr.addWidget(self.btn_flip_v, 0, 1)
        row_tr.addWidget(self.btn_rotate, 1, 0, 1, 2)
        lay.addLayout(row_tr)

        # Sliders
        self.sld_bright, self.lbl_bright = self._add_slider(
            lay,
            "Brightness",
            -100,
            100,
            0,
            lambda v: self._apply_patch({"brightness": v}),
        )
        self.sld_contrast, self.lbl_contrast = self._add_slider(
            lay,
            "Contrast",
            50,
            200,
            100,
            lambda v: self._apply_patch({"contrast": v / 100.0}),
            fmt=lambda v: f"{v / 100:.2f}x",
        )
        self.sld_sat, self.lbl_sat = self._add_slider(
            lay,
            "Saturation",
            0,
            200,
            100,
            lambda v: self._apply_patch({"saturation": v / 100.0}),
            fmt=lambda v: f"{v / 100:.2f}x",
        )
        self.sld_zoom, self.lbl_zoom = self._add_slider(
            lay,
            "Digital Zoom",
            10,
            30,
            10,
            lambda v: self._apply_patch({"zoom": v / 10.0}),
            fmt=lambda v: f"{v / 10:.1f}x",
        )
        self.sld_zx, self.lbl_zx = self._add_slider(
            lay,
            "Zoom Pan X",
            0,
            100,
            50,
            lambda v: self._apply_patch({"zoom_x": v / 100.0}),
            fmt=lambda v: f"{v}%",
        )
        self.sld_zy, self.lbl_zy = self._add_slider(
            lay,
            "Zoom Pan Y",
            0,
            100,
            50,
            lambda v: self._apply_patch({"zoom_y": v / 100.0}),
            fmt=lambda v: f"{v}%",
        )
        self.sld_sharp, self.lbl_sharp = self._add_slider(
            lay,
            "Sharpness",
            0,
            20,
            0,
            lambda v: self._apply_patch({"sharpness": v / 10.0}),
            fmt=lambda v: f"{v / 10:.1f}",
        )

        # Effects & separated Reset action
        row_fx = QHBoxLayout()
        self.btn_gray = QPushButton("Grayscale")
        self.btn_gray.setCheckable(True)
        self.btn_gray.clicked.connect(
            lambda: self._apply_patch({"grayscale": not self.settings.grayscale})
        )
        row_fx.addWidget(self.btn_gray)
        lay.addLayout(row_fx)

        # Text overlay
        row_overlay = QHBoxLayout()
        row_overlay.addWidget(QLabel("Overlay"))
        self.txt_overlay = QLineEdit()
        self.txt_overlay.setPlaceholderText("Overlay text ({time})")
        self.txt_overlay.textChanged.connect(self._on_overlay_text_changed)
        row_overlay.addWidget(self.txt_overlay, stretch=1)
        lay.addLayout(row_overlay)

        row_overlay_pos = QHBoxLayout()
        row_overlay_pos.addWidget(QLabel("Position"))
        self.cmb_overlay_pos = QComboBox()
        for label, value in (
            ("Top Left", "top-left"),
            ("Top Right", "top-right"),
            ("Bottom Left", "bottom-left"),
            ("Bottom Right", "bottom-right"),
        ):
            self.cmb_overlay_pos.addItem(label, value)
        self.cmb_overlay_pos.currentIndexChanged.connect(self._on_overlay_pos_changed)
        row_overlay_pos.addWidget(self.cmb_overlay_pos)
        lay.addLayout(row_overlay_pos)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet(
            "background-color: #2e3446; max-height: 1px; margin-top: 4px;"
        )
        lay.addWidget(sep)

        btn_reset = QPushButton("Reset Image")
        btn_reset.setStyleSheet("color: #fca5a5; border-color: #5b2b2b;")
        btn_reset.clicked.connect(self._reset_image)
        lay.addWidget(btn_reset)
        return card

    def _add_slider(
        self,
        parent_layout: QVBoxLayout,
        name: str,
        lo: int,
        hi: int,
        val: int,
        on_change: Any,
        fmt: Any = None,
    ) -> tuple[QSlider, QLabel]:
        row = QHBoxLayout()
        lbl = QLabel(f"{name}: {fmt(val) if fmt else val}")
        lbl.setMinimumWidth(110)
        lbl.setWordWrap(True)
        sld = QSlider(Qt.Horizontal)
        sld.setRange(lo, hi)
        sld.setValue(val)

        def handle(v: int) -> None:
            lbl.setText(f"{name}: {fmt(v) if fmt else v}")
            if not self._syncing_ui:
                on_change(v)

        sld.valueChanged.connect(handle)
        row.addWidget(lbl)
        row.addWidget(sld, stretch=1)
        parent_layout.addLayout(row)
        return sld, lbl

    def _build_tech_card(self) -> QFrame:
        card = self._card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(6)
        t = QLabel("Technical Details")
        t.setObjectName("SectionTitle")
        lay.addWidget(t)
        self.lbl_tech = QLabel("Waiting for telemetry...")
        self.lbl_tech.setObjectName("MonoBox")
        self.lbl_tech.setWordWrap(True)
        self.lbl_tech.setFont(QFont("monospace", 10))
        lay.addWidget(self.lbl_tech)
        return card

    def _on_feature_mode_changed(self, key: str, combo: QComboBox) -> None:
        if self._syncing_ui:
            return
        value = combo.currentData()
        if isinstance(value, str):
            self._apply_patch({key: value})

    def _on_focus_target_changed(self, _index: int = 0) -> None:
        if self._syncing_ui:
            return
        value = self.cmb_focus_target.currentData()
        if isinstance(value, str):
            self._apply_patch({"focus_target": value})

    def _apply_patch(self, patch: dict) -> None:
        self.settings.update(patch)
        self.server.notify_settings_changed()
        self._sync_controls_from_settings()

    def _sync_controls_from_settings(self) -> None:
        self._syncing_ui = True
        try:
            s = self.settings
            for i in range(self.cmb_res.count()):
                if self.cmb_res.itemData(i) == (s.width, s.height):
                    self.cmb_res.setCurrentIndex(i)
                    break
            for i in range(self.cmb_fps.count()):
                if self.cmb_fps.itemData(i) == s.fps:
                    self.cmb_fps.setCurrentIndex(i)
                    break
            for i in range(self.cmb_framing.count()):
                if self.cmb_framing.itemData(i) == s.framing:
                    self.cmb_framing.setCurrentIndex(i)
                    break
            for i in range(self.cmb_overlay_pos.count()):
                if self.cmb_overlay_pos.itemData(i) == s.overlay_position:
                    self.cmb_overlay_pos.setCurrentIndex(i)
                    break
            if self.txt_overlay.text() != s.overlay_text:
                self.txt_overlay.setText(s.overlay_text)
            self.btn_back.setChecked(s.facing == "environment")
            self.btn_front.setChecked(s.facing == "user")
            self.btn_torch.setChecked(s.torch)
            feature_widgets = (
                (
                    "exposure",
                    self.cmb_exposure_mode,
                    self.sld_exposure_value,
                    self.lbl_exposure_value,
                    s.exposure_mode,
                    self._auto_support["auto_exposure"],
                ),
                (
                    "balance",
                    self.cmb_balance_mode,
                    self.sld_balance_temp,
                    self.lbl_balance_temp,
                    s.balance_mode,
                    self._auto_support["auto_white_balance"],
                ),
                (
                    "focus",
                    self.cmb_focus_mode,
                    self.sld_focus_value,
                    self.lbl_focus_value,
                    s.focus_mode,
                    self._auto_support["auto_focus"],
                ),
            )
            for key, combo, slider, label, mode, hw_auto_supported in feature_widgets:
                for i in range(combo.count()):
                    if combo.itemData(i) == mode:
                        combo.setCurrentIndex(i)
                        break
                show_manual = mode == "manual"
                slider.setVisible(show_manual)
                label.setVisible(show_manual)
                model = combo.model()
                item = model.item(0) if hasattr(model, "item") else None
                if item is not None:
                    item.setEnabled(hw_auto_supported)
                    item.setText(
                        "Hardware Auto"
                        if hw_auto_supported
                        else "Hardware Auto (unavailable)"
                    )
                if hw_auto_supported:
                    combo.setToolTip("")
                else:
                    combo.setToolTip("Hardware Auto is not supported by this camera")
                if self._manual_support[key]:
                    slider.setToolTip("")
                else:
                    slider.setToolTip(
                        "Hardware manual control unavailable; applied in software"
                    )
            self.sld_balance_temp.setValue(s.balance_temperature)
            self.sld_exposure_value.setValue(s.exposure_value)
            self.sld_focus_value.setValue(s.focus_value)
            for i in range(self.cmb_focus_target.count()):
                if self.cmb_focus_target.itemData(i) == s.focus_target:
                    self.cmb_focus_target.setCurrentIndex(i)
                    break
            self.focus_target_widget.setVisible(
                s.focus_mode == "software_auto"
                and self._manual_support["focus"]
                and self._face_detection_available
            )
            self.btn_flip_h.setChecked(s.flip_h)
            self.btn_flip_v.setChecked(s.flip_v)
            self.btn_rotate.setText(f"Rotate {s.rotation}°")
            self.btn_gray.setChecked(s.grayscale)
            self._update_stream_button()

            self.sld_bright.setValue(s.brightness)
            self.sld_contrast.setValue(int(round(s.contrast * 100)))
            self.sld_sat.setValue(int(round(s.saturation * 100)))
            self.sld_zoom.setValue(int(round(s.zoom * 10)))
            self.sld_zx.setValue(int(round(s.zoom_x * 100)))
            self.sld_zy.setValue(int(round(s.zoom_y * 100)))
            self.sld_sharp.setValue(int(round(s.sharpness * 10)))
            self._update_source_specific_controls()
            self.preview.update_cursor()
        finally:
            self._syncing_ui = False

    def _update_source_specific_controls(self) -> None:
        is_phone = self._selected_source().get("type") == "phone"
        if hasattr(self, "phone_controls"):
            self.phone_controls.setVisible(is_phone)
        if hasattr(self, "connect_card"):
            self.connect_card.setVisible(is_phone)

    def _display_source_name(self, source: object) -> str:
        if source is None:
            return "—"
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
            return ("custom", self.txt_custom_source.text().strip())
        return ("phone", None)

    def _refresh_source_capabilities(self) -> None:
        source = self._selected_source()
        probe_source: object | None = None
        if source.get("type") == "local":
            probe_source = source.get("source")
        elif source.get("type") == "custom":
            text = self.txt_custom_source.text().strip()
            if text and "://" not in text:
                probe_source = parse_camera_source(text)
        if probe_source is None:
            return
        identity = self._source_identity()

        def worker() -> None:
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
            if 160 <= width <= 3840 and 120 <= height <= 2160:
                if (width, height) not in res_opts:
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
        best_res = min(
            res_opts,
            key=lambda r: abs(r[0] - cur_w) + abs(r[1] - cur_h),
        )
        best_fps = min(fps_opts, key=lambda f: abs(f - cur_fps))

        self._syncing_ui = True
        try:
            self.cmb_res.clear()
            for width, height in res_opts:
                preset = next(
                    (
                        name
                        for name, (pw, ph) in RESOLUTION_PRESETS.items()
                        if (pw, ph) == (width, height)
                    ),
                    None,
                )
                label = (
                    f"{preset} ({width}x{height})" if preset else f"{width}x{height}"
                )
                self.cmb_res.addItem(label, (width, height))
            self.cmb_fps.clear()
            for value in fps_opts:
                self.cmb_fps.addItem(f"{value} FPS", value)
            for i in range(self.cmb_res.count()):
                if self.cmb_res.itemData(i) == best_res:
                    self.cmb_res.setCurrentIndex(i)
                    break
            for i in range(self.cmb_fps.count()):
                if self.cmb_fps.itemData(i) == best_fps:
                    self.cmb_fps.setCurrentIndex(i)
                    break
        finally:
            self._syncing_ui = False
        patch = {"width": best_res[0], "height": best_res[1], "fps": int(best_fps)}
        if (self.settings.width, self.settings.height, self.settings.fps) != (
            patch["width"],
            patch["height"],
            patch["fps"],
        ):
            self._apply_patch(patch)
        else:
            self._sync_controls_from_settings()

    def _selected_source(self) -> dict:
        data = self.cmb_source.currentData() if hasattr(self, "cmb_source") else None
        if isinstance(data, dict):
            return data
        return {"type": "phone"}

    def _update_custom_source_enabled(self) -> None:
        is_custom = self._selected_source().get("type") == "custom"
        self.txt_custom_source.setVisible(is_custom)
        self.txt_custom_source.setEnabled(is_custom)

    def _update_stream_button(self, active: bool | None = None) -> None:
        if active is None:
            source = self._selected_source()
            if source.get("type") == "phone":
                active = bool(self.settings.streaming)
            else:
                active = self.server.local_camera_active()
        if active == self._stream_button_state:
            return
        self._stream_button_state = active
        self.btn_stream.setText("Stop Stream" if active else "Start Stream")
        self.btn_stream.setObjectName("Danger" if active else "Primary")
        self.btn_stream.setStyle(self.btn_stream.style())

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
        if text:
            self.lbl_source_info.setStyleSheet("color: #fca5a5;" if error else "")
            self.lbl_source_info.setText(text)
            self.lbl_source_info.setVisible(True)
        else:
            self.lbl_source_info.setStyleSheet("")
            self.lbl_source_info.setText("")
            self.lbl_source_info.setVisible(False)

    def _refresh_camera_sources(self) -> None:
        if self.server.local_camera_active():
            self._set_source_info("Stop the camera before refreshing.", error=True)
            return
        self.btn_source_refresh.setEnabled(False)
        self._scanning_cameras = True
        self._set_source_info("Scanning cameras...")

        def worker() -> None:
            devices = discover_local_cameras()
            self.camera_sources_signal.emit(devices)

        threading.Thread(target=worker, daemon=True).start()

    def _set_camera_sources(self, devices: list) -> None:
        self.btn_source_refresh.setEnabled(True)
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
        self._syncing_ui = True
        try:
            self.cmb_source.clear()
            self.cmb_source.addItem("Phone (Android app)", {"type": "phone"})
            for device in devices:
                source = device.get("source")
                label = self._camera_labels_by_source.get(source, f"Camera {source}")
                self.cmb_source.addItem(label, {"type": "local", "source": source})
            self.cmb_source.addItem("Custom camera / URL", {"type": "custom"})
            target = 0
            first_local_index: int | None = None
            for i in range(1, self.cmb_source.count()):
                data = self.cmb_source.itemData(i)
                if isinstance(data, dict) and data.get("type") == "local":
                    first_local_index = i
                    break
            for i in range(self.cmb_source.count()):
                data = self.cmb_source.itemData(i)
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
            self.cmb_source.setCurrentIndex(target)
            self._update_custom_source_enabled()
        finally:
            self._syncing_ui = False
        self._cameras_scanned = True
        self._scanning_cameras = False
        self._discovered_camera_labels = [
            self._camera_labels_by_source.get(
                device.get("source"), f"Camera {device.get('source')}"
            )
            for device in devices
        ]
        self._refresh_preview_idle_text()
        self._update_source_specific_controls()
        self._refresh_source_capabilities()
        self._update_stream_button()

    def _refresh_preview_idle_text(self) -> None:
        if self._discovered_camera_labels:
            cameras = ", ".join(self._discovered_camera_labels)
            self.preview.set_idle_text(
                f"◉\n\nNo active video source\n\nAvailable: {cameras}\n"
                "Click here or press Start Stream."
            )
        elif self._cameras_scanned:
            self.preview.set_idle_text(
                "◉\n\nNo local cameras detected\n\n"
                "Connect a camera or choose Phone, then click Refresh Cameras."
            )
        else:
            self.preview.set_idle_text(
                "◉\n\nNo active video source\n\nClick here or press Start Stream."
            )

    def _set_custom_source(self, value: str) -> None:
        self._syncing_ui = True
        try:
            for i in range(self.cmb_source.count()):
                data = self.cmb_source.itemData(i)
                if isinstance(data, dict) and data.get("type") == "custom":
                    self.cmb_source.setCurrentIndex(i)
                    break
            self.txt_custom_source.setText(value)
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
            text = self.txt_custom_source.text().strip()
            if not text:
                self._set_toast("Enter a camera index, device path, or stream URL")
                return None
            return parse_camera_source(text)
        if source.get("type") == "local":
            return source.get("source")
        return None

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

    def _on_res_changed(self) -> None:
        if self._syncing_ui:
            return
        data = self.cmb_res.currentData()
        if data:
            self._apply_patch({"width": data[0], "height": data[1]})

    def _on_fps_changed(self) -> None:
        if self._syncing_ui:
            return
        fps = self.cmb_fps.currentData()
        if fps:
            self._apply_patch({"fps": int(fps)})

    def _on_framing_changed(self) -> None:
        if self._syncing_ui:
            return
        data = self.cmb_framing.currentData()
        if data:
            self._apply_patch({"framing": data})

    def _on_overlay_text_changed(self, text: str) -> None:
        if self._syncing_ui:
            return
        self._apply_patch({"overlay_text": text})

    def _on_overlay_pos_changed(self) -> None:
        if self._syncing_ui:
            return
        data = self.cmb_overlay_pos.currentData()
        if data:
            self._apply_patch({"overlay_position": data})

    def _on_preview_pan(self, zx: float, zy: float) -> None:
        self._apply_patch({"zoom_x": zx, "zoom_y": zy})

    def _on_preview_zoom(self, zoom: float) -> None:
        self._apply_patch({"zoom": zoom})

    def _reset_image(self) -> None:
        self._apply_patch(
            {
                "flip_h": False,
                "flip_v": False,
                "rotation": 0,
                "brightness": 0,
                "contrast": 1.0,
                "saturation": 1.0,
                "zoom": 1.0,
                "zoom_x": 0.5,
                "zoom_y": 0.5,
                "sharpness": 0.0,
                "grayscale": False,
                "framing": "fit",
                "overlay_text": "",
                "overlay_position": "bottom-left",
            }
        )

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
        img = QImage(raw_rgb, w, h, w * 3, QImage.Format_RGB888)
        self.preview.set_frame_pixmap(QPixmap.fromImage(img))
        with self._frame_lock:
            if self._pending_frame is None:
                self._frame_signal_pending = False
                return
        QTimer.singleShot(0, self.frame_signal.emit)

    def _on_remote_settings(self, _settings: dict) -> None:
        self._sync_controls_from_settings()

    def _set_adb_devices(self, text: str) -> None:
        self._adb_has_devices = text.startswith("ADB: ")
        self.lbl_adb_devices.setText(text)

    def _set_toast(self, text: str, error: bool = False) -> None:
        self.lbl_toast.setText(text)
        self.lbl_toast.setStyleSheet("color: #fca5a5;" if error else "")

    def _take_snapshot(self) -> None:
        try:
            path = self.pipeline.save_snapshot()
            self._set_toast(f"Saved: {path.name}")
        except (RuntimeError, OSError) as exc:
            self._set_toast(str(exc), error=True)

    def _toggle_recording(self) -> None:
        if self.pipeline.is_recording:
            path = self.pipeline.stop_recording()
            self.btn_record.setText("Start Recording")
            self.btn_record.setObjectName("")
            self.btn_record.setStyle(self.btn_record.style())
            self._set_toast(f"Saved: {path.name}" if path else "Stopped")
        else:
            try:
                self.pipeline.start_recording()
                self.btn_record.setText("Stop Recording")
                self.btn_record.setObjectName("Danger")
                self.btn_record.setStyle(self.btn_record.style())
                self._set_toast("Recording...")
            except (RuntimeError, OSError) as exc:
                self._set_toast(str(exc), error=True)

    def _adb_connect(self) -> None:
        self.btn_adb_connect.setEnabled(False)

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
        QTimer.singleShot(1200, lambda: self.btn_adb_connect.setEnabled(True))

    def _refresh_adb_devices(self) -> None:
        def worker() -> None:
            ok, devs, msg = adb.list_devices()
            if not ok:
                text = msg or "ADB unavailable"
            elif not devs:
                text = "No ADB devices"
            else:
                text = "ADB: " + ", ".join(
                    f"{d.model or d.serial} ({d.state})" for d in devs
                )
            self.adb_devices_signal.emit(text)

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_status(self) -> None:
        st = self.server.get_full_status()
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
        local_source = st.get("local_camera_source")
        local_error = str(st.get("local_camera_error") or "")
        self._update_stream_button()
        phone_clients = int(st.get("phone_clients") or 0)
        stream_working = bool(st.get("connected")) and (
            local_active or (phone_clients > 0 and bool(self.settings.streaming))
        )
        self.controls_card.setVisible(stream_working)
        self.tech_card.setVisible(stream_working)
        if not stream_working and self.preview._pixmap is not None:
            self.preview.clear_frame()
        connected = bool(st.get("connected")) or phone_clients > 0
        if local_active:
            local_name = self._display_source_name(local_source)
            self.badge_stream.setText(f"Source: {local_name}")
            self.badge_stream.setStyleSheet("color: #22c55e; border-color: #22c55e;")
        elif st.get("active_transport"):
            peer = f" ({st['active_peer']})" if st.get("active_peer") else ""
            self.badge_stream.setText(f"Connected: {st['active_transport']}{peer}")
            self.badge_stream.setStyleSheet("color: #22c55e; border-color: #22c55e;")
        elif connected:
            self.badge_stream.setText("Phone Connected")
            self.badge_stream.setStyleSheet("color: #22c55e; border-color: #22c55e;")
        elif int(st.get("control_clients") or 0) > 0:
            self.badge_stream.setText("Phone ready (idle)")
            self.badge_stream.setStyleSheet("color: #f59e0b; border-color: #f59e0b;")
        elif self._adb_has_devices:
            self.badge_stream.setText("Android detected (ADB)")
            self.badge_stream.setStyleSheet("color: #f59e0b; border-color: #f59e0b;")
        else:
            self.badge_stream.setText("No active source")
            self.badge_stream.setStyleSheet("")

        if local_error:
            self._set_source_info(f"Camera error: {local_error}", error=True)
            if self.preview._pixmap is None or self.preview._pixmap.isNull():
                self.preview.set_idle_text(
                    f"◉\n\nCamera error\n\n{local_error}",
                    error=True,
                )
        elif self._scanning_cameras:
            self._set_source_info("Scanning cameras...")
        else:
            self._set_source_info()
            if self.preview._pixmap is None or self.preview._pixmap.isNull():
                self._refresh_preview_idle_text()

        fps = float(st.get("fps") or 0.0)
        self.badge_fps.setText(f"{fps:.1f} FPS")

        if not st.get("vcam_enabled"):
            self.badge_vcam.setText("Virtual Cam: Disabled")
            self.badge_vcam.setStyleSheet("")
            self.lbl_vcam_hint.hide()
        elif st.get("vcam_active"):
            self.badge_vcam.setText(f"Virtual Cam: {st.get('vcam_device') or 'Active'}")
            self.badge_vcam.setStyleSheet("color: #22c55e; border-color: #22c55e;")
            self.lbl_vcam_hint.hide()
        else:
            err = st.get("vcam_error")
            if err:
                self.badge_vcam.setText("Virtual Cam: Error")
                self.badge_vcam.setStyleSheet("color: #ef4444; border-color: #ef4444;")
                self.lbl_vcam_hint.setStyleSheet("color: #fca5a5;")
                self.lbl_vcam_hint.setText(f"Virtual cam error: {err}")
                self.lbl_vcam_hint.show()
            else:
                self.badge_vcam.setText("Virtual Cam: Not Active")
                self.badge_vcam.setStyleSheet("")
                self.lbl_vcam_hint.hide()

        if st.get("is_recording"):
            self.badge_rec.show()
            self.badge_rec.setText(
                f"REC {float(st.get('recording_duration') or 0):.1f}s"
            )
            self.badge_rec.setStyleSheet("color: #ef4444; border-color: #ef4444;")
        else:
            self.badge_rec.hide()

        wifi_addrs = st.get("native_wifi_addrs") or [
            f"127.0.0.1:{self.config.h264_port}"
        ]
        bt_line = (
            f"Bluetooth: RFCOMM ch{st.get('bt_channel')} (Listening)"
            if st.get("bt_active")
            else f"Bluetooth: Unavailable ({st.get('bt_error') or 'disabled'})"
        )

        # Update discovered Wi-Fi phones if changed
        phones = st.get("discovered_phones") or []
        ips = [f"{p['ip']}:{p.get('approved')}" for p in phones]
        if ips != self._wifi_phone_ips:
            self._wifi_phone_ips = ips
            while self.wifi_phones_box.count():
                item = self.wifi_phones_box.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            for p in phones:
                row_w = QWidget()
                row_l = QHBoxLayout(row_w)
                row_l.setContentsMargins(0, 2, 0, 2)
                row_l.addWidget(QLabel(f"{p['name']} ({p['ip']})"), stretch=1)
                btn = QPushButton(
                    "Invite Again" if p.get("approved") else "Confirm & Connect"
                )
                if not p.get("approved"):
                    btn.setObjectName("Primary")
                ip_val = p["ip"]
                btn.clicked.connect(
                    lambda _=False, target=ip_val: self._confirm_wifi(target)
                )
                row_l.addWidget(btn)
                self.wifi_phones_box.addWidget(row_w)

        src = (
            f"{st['source_width']}x{st['source_height']}"
            if st.get("source_width")
            else "—"
        )
        rx_mbps = float(st.get("rx_kbps") or 0) / 1000.0
        total_mb = float(st.get("total_bytes") or 0) / (1024 * 1024)
        tech_peer = (
            self._display_source_name(st.get("active_peer"))
            if local_active
            else (st.get("active_peer") or "")
        )
        self.lbl_tech.setText(
            f"Transport : {st.get('active_transport') or 'None'} {tech_peer}\n"
            f"Codec     : {st.get('codec') or 'Idle'} | Decode: {float(st.get('decode_ms') or 0):.1f} ms\n"
            f"Source    : {src} -> Output: {self.settings.width}x{self.settings.height} | FPS: {fps:.1f}\n"
            f"Bitrate   : {rx_mbps:.2f} Mbps | Total: {total_mb:.2f} MB | Frames: {st.get('total_frames', 0)}\n"
            f"USB       : {st.get('native_usb_addr')}\n"
            f"Wi-Fi     : {wifi_addrs[0]}\n"
            f"{bt_line}\n"
            f"Ports     : H.264 :{self.config.h264_port} | Ctrl :{self.config.control_port} | UDP :{self.config.discovery_port}"
        )

    def _confirm_wifi(self, ip: str) -> None:
        ok = self.server.confirm_wifi_phone(ip)
        self._set_toast(
            f"Sent Wi-Fi invite to {ip}" if ok else f"Failed to invite {ip}"
        )


def run_desktop_app(
    config: AppConfig,
    settings: StreamSettings,
    pipeline: FramePipeline,
    server: WebcamServer,
    auto_adb: bool = False,
    initial_camera: str | None = None,
) -> None:
    """Start the native receiver and run the PySide6 desktop UI."""
    server.start_sync()

    if auto_adb:

        def init_adb() -> None:
            ok, _ = adb.setup_reverse_tunnel(config.h264_port)
            adb.setup_reverse_tunnel(config.control_port)
            if ok:
                adb.launch_native_app()

        threading.Thread(target=init_adb, daemon=True).start()

    app = QApplication.instance() or QApplication([])
    win = MainWindow(config, settings, pipeline, server, initial_camera=initial_camera)
    win.show()
    try:
        app.exec()
    finally:
        pipeline.on_rgb_frame = None
        server.on_remote_settings = None
        server.stop_sync()
