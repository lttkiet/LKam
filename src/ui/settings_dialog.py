"""Settings overlay modal for the LKam desktop UI."""

from __future__ import annotations

import random
import socket
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .widgets import (
    Icon,
    IconButton,
    IconCombo,
    section_label,
)


class SettingsOverlay(QWidget):
    """Dimmed full-window modal for the settings screen."""

    closed = Signal()

    HEADER_DEFAULT = "Changes apply immediately to the current session. Nothing is sent off this machine."
    FOOTER_DEFAULT = (
        "Changes apply to the current session only · not saved between launches"
    )

    def __init__(
        self,
        parent: QWidget,
        settings: Any,
        config: Any,
        last_status: dict,
        on_apply_patch: Callable[[dict], None] | None = None,
        pairing_code: str | None = None,
        on_new_pairing_code: Callable[[], str] | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.config = config
        self.last_status = dict(last_status or {})
        self.on_apply_patch = on_apply_patch
        self._on_new_pairing_code = on_new_pairing_code
        self._syncing_form = False
        self._dyn_labels: dict[str, QLabel] = {}
        self.setObjectName("SettingsOverlay")
        self.setStyleSheet("QWidget#SettingsOverlay { background-color: transparent; }")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.StrongFocus)
        self._nav_buttons: dict[str, tuple[QPushButton, Icon, QLabel, QFrame]] = {}
        self._devices_state = "pairing"
        self._pairing_phone = "Android phone"
        self._desktop_name = socket.gethostname()
        self._pairing_code = pairing_code or f"{random.randint(0, 999999):06d}"
        self._pairing_seconds = 120
        self._devices_layout: QVBoxLayout | None = None
        self._pairing_timer = QTimer(self)
        self._pairing_timer.setInterval(1000)
        self._pairing_timer.timeout.connect(self._tick_pairing)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addStretch()
        center = QHBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.addStretch()
        self.card = QFrame()
        self.card.setObjectName("SettingsCard")
        self.card.setFixedSize(720, 620)
        center.addWidget(self.card)
        center.addStretch()
        outer.addLayout(center)
        outer.addStretch()
        self._build_card()

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if hasattr(self, "card"):
            width = max(640, min(720, self.width() - 32))
            height = max(500, min(620, self.height() - 24))
            self.card.setFixedSize(width, height)

    def paintEvent(self, _event: Any) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(4, 6, 10, 150))
        p.end()

    def mousePressEvent(self, event: Any) -> None:
        if self.childAt(event.position().toPoint()) is self:
            self.close_overlay()
        super().mousePressEvent(event)

    def showEvent(self, event: Any) -> None:
        self._sync_from_state()
        super().showEvent(event)

    def close_overlay(self) -> None:
        self.closed.emit()
        self.hide()

    def _build_card(self) -> None:
        card = self.card
        card.setStyleSheet(
            "QFrame#SettingsCard { background-color: #10131a;"
            " border: 1px solid #262c3a; border-radius: 14px; }"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # Header
        header = QWidget()
        header.setFixedHeight(88)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(24, 20, 18, 14)
        h_lay.setSpacing(10)
        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(4)
        title = QLabel("Settings")
        title.setStyleSheet("color: #f4f7fb; font-size: 20px; font-weight: 700;")
        self.header_subtitle = QLabel(self.HEADER_DEFAULT)
        self.header_subtitle.setStyleSheet("color: #aab4c4; font-size: 10px;")
        title_col.addWidget(title)
        title_col.addWidget(self.header_subtitle)
        h_lay.addLayout(title_col, stretch=1)
        close_btn = IconButton("close", 28, 16, "#aab4c4", object_name="IconButton")
        close_btn.clicked.connect(self.close_overlay)
        h_lay.addWidget(close_btn, alignment=Qt.AlignTop)
        lay.addWidget(header)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background-color: #262c3a;")
        lay.addWidget(line)

        # Body: nav + pages
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        nav = QWidget()
        nav.setFixedWidth(180)
        nav_lay = QVBoxLayout(nav)
        nav_lay.setContentsMargins(8, 12, 8, 12)
        nav_lay.setSpacing(4)
        items = (
            ("general", "General", "settings"),
            ("capture", "Capture", "video"),
            ("vcam", "Virtual camera", "monitor"),
            ("overlays", "Overlays", "layers"),
            ("devices", "Devices", "monitor"),
            ("privacy", "Privacy", "lock"),
            ("about", "About", "info"),
        )
        for key, text, icon_name in items:
            btn = self._nav_button(key, text, icon_name)
            nav_lay.addWidget(btn)
        nav_lay.addStretch()
        body.addWidget(nav)

        self.pages = QStackedWidget()
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")
        self.pages.addWidget(self._build_general_page())
        self.pages.addWidget(
            self._dynamic_page(
                "CAPTURE",
                "Capture settings",
                "Live values for the current source and output. Change resolution and frame rate under General.",
                (
                    ("capture_resolution", "Output resolution"),
                    ("capture_fps", "Output frame rate"),
                    ("capture_encoder", "Phone encoder"),
                    ("capture_local_backend", "Local capture backend"),
                    ("capture_output", "Virtual camera output"),
                ),
            )
        )
        self.pages.addWidget(
            self._dynamic_page(
                "VIRTUAL CAMERA",
                "Virtual camera",
                "LKam publishes processed frames directly to the operating system virtual camera.",
                (
                    ("vcam_device", "Device"),
                    ("vcam_status", "Status"),
                    ("vcam_format", "Format"),
                    ("vcam_autostart", "Start with system"),
                ),
            )
        )
        self.pages.addWidget(
            self._dynamic_page(
                "OVERLAYS",
                "Overlay output",
                "These values come from the Overlays tab and are composited into the virtual camera, snapshots, and recordings.",
                (
                    ("overlay_timestamp", "Timestamp"),
                    ("overlay_logo", "Logo"),
                    ("overlay_frame_border", "Frame border"),
                    ("overlay_lower_third", "Lower third"),
                    ("overlay_privacy_blur", "Privacy blur"),
                    ("overlay_text", "Custom text"),
                ),
            )
        )
        self.pages.addWidget(self._build_devices_page())
        self.pages.addWidget(
            self._dynamic_page(
                "PRIVACY",
                "Privacy",
                "Everything stays on this machine. Nothing is uploaded or sent off device.",
                (
                    ("privacy_transport", "Phone camera stream"),
                    ("privacy_recordings", "Output folder"),
                    ("privacy_cloud", "Cloud sync"),
                    ("privacy_telemetry", "Telemetry"),
                ),
            )
        )
        self.pages.addWidget(
            self._simple_page(
                "ABOUT",
                "LKam",
                "Turn any connected camera into a virtual webcam.",
                (
                    ("Version", "1.0"),
                    (
                        "Virtual camera",
                        "Native Media Foundation (Windows) / V4L2 (Linux)",
                    ),
                    ("Android app", "Camera2 + MediaCodec H.264"),
                    ("License", "Local development build"),
                ),
            )
        )
        body.addWidget(self.pages, stretch=1)
        lay.addLayout(body, stretch=1)
        self._sync_from_state()

        line2 = QFrame()
        line2.setFixedHeight(1)
        line2.setStyleSheet("background-color: #262c3a;")
        lay.addWidget(line2)
        footer = QWidget()
        footer.setFixedHeight(64)
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(24, 0, 20, 0)
        self.footer_note = QLabel(self.FOOTER_DEFAULT)
        self.footer_note.setStyleSheet("color: #6b7688; font-size: 9px;")
        f_lay.addWidget(self.footer_note)
        f_lay.addStretch()
        done = QPushButton("Done")
        done.setObjectName("Primary")
        done.setFixedSize(124, 36)
        done.setCursor(Qt.PointingHandCursor)
        done.clicked.connect(self.close_overlay)
        f_lay.addWidget(done)
        lay.addWidget(footer)
        self._select_nav("general")

    def _nav_button(self, key: str, text: str, icon_name: str) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("SettingsNav")
        btn.setCheckable(True)
        btn.setFixedHeight(38)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(
            "QPushButton#SettingsNav { background: transparent; border: none;"
            " border-radius: 8px; padding: 0px; }"
            "QPushButton#SettingsNav:hover { background-color: #141923; }"
        )
        lay = QHBoxLayout(btn)
        lay.setContentsMargins(14, 0, 10, 0)
        lay.setSpacing(10)
        bar = QFrame(btn)
        bar.setGeometry(0, 8, 3, 22)
        bar.setStyleSheet("background-color: #4fe3c1; border-radius: 1px;")
        bar.hide()
        icon = Icon(icon_name, 16, "#aab4c4")
        icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        label = QLabel(text)
        label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(icon)
        lay.addWidget(label, stretch=1)
        btn.clicked.connect(lambda _=False, k=key: self._select_nav(k))
        self._nav_buttons[key] = (btn, icon, label, bar)
        return btn

    def _select_nav(self, key: str) -> None:
        if key != "devices" and hasattr(self, "header_subtitle"):
            self.header_subtitle.setText(self.HEADER_DEFAULT)
            self.footer_note.setText(self.FOOTER_DEFAULT)
            self._pairing_timer.stop()
        if key == "devices" and self._devices_layout is not None:
            self._sync_from_state()
            self._render_devices_page()
        else:
            self._sync_from_state()
        order = [
            "general",
            "capture",
            "vcam",
            "overlays",
            "devices",
            "privacy",
            "about",
        ]
        for name, (btn, icon, label, bar) in self._nav_buttons.items():
            selected = name == key
            btn.setChecked(selected)
            if selected:
                btn.setStyleSheet(
                    "QPushButton#SettingsNav { background-color: #0f2a27;"
                    " border: none; border-radius: 8px; padding: 0px; }"
                )
                bar.show()
                bar.raise_()
            else:
                btn.setStyleSheet(
                    "QPushButton#SettingsNav { background: transparent; border: none;"
                    " border-radius: 8px; padding: 0px; }"
                    "QPushButton#SettingsNav:hover { background-color: #141923; }"
                )
                bar.hide()
            icon.set_color("#4fe3c1" if selected else "#aab4c4")
            icon.update()
            label.setStyleSheet(
                f"color: {'#f4f7fb' if selected else '#aab4c4'};"
                f" font-size: 11px; font-weight: {'600' if selected else '400'};"
            )
        self.pages.setCurrentIndex(order.index(key))

    # -- General page -------------------------------------------------------

    def _build_general_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 18, 28, 16)
        lay.setSpacing(0)

        lay.addWidget(section_label("APPEARANCE"))
        lay.addSpacing(8)
        appearance = QHBoxLayout()
        appearance.setSpacing(8)
        self.theme_group = QButtonGroup(self)
        self.theme_group.setExclusive(True)
        theme_options = (
            ("dark", "Dark", "moon", True),
            ("light", "Light · planned", "sun", False),
            ("system", "System · planned", "monitor", False),
        )
        for key, label, icon_name, enabled in theme_options:
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setFixedHeight(54)
            btn.setCursor(Qt.PointingHandCursor if enabled else Qt.ArrowCursor)
            btn.setEnabled(enabled)
            lay_btn = QHBoxLayout(btn)
            lay_btn.setContentsMargins(14, 0, 10, 0)
            lay_btn.setSpacing(8)
            icon = Icon(icon_name, 16, "#4fe3c1" if key == "dark" else "#aab4c4")
            icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            lbl = QLabel(label)
            lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            lay_btn.addWidget(icon)
            lay_btn.addWidget(lbl, stretch=1)
            if key == "dark":
                btn.setChecked(True)
                btn.setStyleSheet(
                    "QPushButton { background-color: #0f2a27; border: 1px solid #4fe3c1;"
                    " border-radius: 9px; }"
                )
                lbl.setStyleSheet("color: #4fe3c1; font-size: 10px; font-weight: 600;")
            else:
                btn.setStyleSheet(
                    "QPushButton { background-color: #10131a; border: 1px solid #262c3a;"
                    " border-radius: 9px; }"
                    "QPushButton:disabled { background-color: #10131a; border: 1px solid #262c3a; }"
                )
                lbl.setStyleSheet("color: #aab4c4; font-size: 10px; font-weight: 600;")
            self.theme_group.addButton(btn)
            appearance.addWidget(btn, stretch=1)
        lay.addLayout(appearance)
        lay.addSpacing(22)

        lay.addWidget(section_label("CAPTURE DEFAULTS"))
        lay.addSpacing(12)
        defaults = QVBoxLayout()
        defaults.setSpacing(12)

        res_row = QHBoxLayout()
        res_lbl = QLabel("Resolution")
        res_lbl.setStyleSheet("color: #aab4c4; font-size: 11px;")
        res_row.addWidget(res_lbl)
        res_row.addStretch()
        self.cmb_default_res = IconCombo()
        self.cmb_default_res.setFixedSize(300, 32)
        for label, data in (
            ("1920 × 1080", (1920, 1080)),
            ("1280 × 720", (1280, 720)),
            ("854 × 480", (854, 480)),
            ("640 × 360", (640, 360)),
        ):
            self.cmb_default_res.addItem(label, data)
        self.cmb_default_res.currentIndexChanged.connect(self._apply_defaults)
        res_row.addWidget(self.cmb_default_res)
        defaults.addLayout(res_row)

        fps_row = QHBoxLayout()
        fps_lbl = QLabel("Frame rate")
        fps_lbl.setStyleSheet("color: #aab4c4; font-size: 11px;")
        fps_row.addWidget(fps_lbl)
        fps_row.addStretch()
        self.cmb_default_fps = IconCombo()
        self.cmb_default_fps.setFixedSize(300, 32)
        for label, data in (
            ("30 fps", 30),
            ("24 fps", 24),
            ("15 fps", 15),
            ("60 fps", 60),
        ):
            self.cmb_default_fps.addItem(label, data)
        self.cmb_default_fps.currentIndexChanged.connect(self._apply_defaults)
        fps_row.addWidget(self.cmb_default_fps)
        defaults.addLayout(fps_row)

        folder_row = QHBoxLayout()
        folder_lbl = QLabel("Output folder")
        folder_lbl.setStyleSheet("color: #aab4c4; font-size: 11px;")
        folder_row.addWidget(folder_lbl)
        folder_row.addStretch()
        folder_box = QFrame()
        folder_box.setObjectName("InnerCard")
        folder_box.setFixedSize(300, 32)
        fb_lay = QHBoxLayout(folder_box)
        fb_lay.setContentsMargins(11, 0, 8, 0)
        fb_lay.setSpacing(6)
        self.txt_snapshot_folder = QLineEdit()
        self.txt_snapshot_folder.setReadOnly(True)
        self.txt_snapshot_folder.setToolTip(
            "Set with --output-dir when launching LKam."
        )
        self.txt_snapshot_folder.setStyleSheet(
            "QLineEdit { background: transparent; border: none; padding: 0px;"
            " color: #f4f7fb; font-size: 11px; }"
        )
        fb_lay.addWidget(self.txt_snapshot_folder, stretch=1)
        fb_lay.addWidget(Icon("folder", 16, "#aab4c4"))
        folder_row.addWidget(folder_box)
        defaults.addLayout(folder_row)
        lay.addLayout(defaults)
        lay.addStretch()
        return page

    def _sync_from_state(self) -> None:
        if not hasattr(self, "cmb_default_res"):
            return
        s = self.settings
        self._syncing_form = True
        try:
            res_index = -1
            for i in range(self.cmb_default_res.count()):
                if self.cmb_default_res.itemData(i) == (s.width, s.height):
                    res_index = i
                    break
            if res_index < 0:
                self.cmb_default_res.addItem(
                    f"{s.width} × {s.height}", (s.width, s.height)
                )
                res_index = self.cmb_default_res.count() - 1
            self.cmb_default_res.setCurrentIndex(res_index)
            fps_index = -1
            for i in range(self.cmb_default_fps.count()):
                if self.cmb_default_fps.itemData(i) == s.fps:
                    fps_index = i
                    break
            if fps_index < 0:
                self.cmb_default_fps.addItem(f"{s.fps} fps", s.fps)
                fps_index = self.cmb_default_fps.count() - 1
            self.cmb_default_fps.setCurrentIndex(fps_index)
            output_dir = str(Path(self.config.output_dir).expanduser())
            self.txt_snapshot_folder.setText(output_dir)
            values = {
                "capture_resolution": f"{s.width} × {s.height}",
                "capture_fps": f"{s.fps} fps",
                "capture_encoder": "H.264 (MediaCodec)",
                "capture_local_backend": "OpenCV / UVC",
                "capture_output": f"{s.width} × {s.height} @ {s.fps} fps",
                "vcam_device": str(
                    self.last_status.get("vcam_device")
                    or self.config.vcam_device
                    or "LKam Virtual Camera"
                ),
                "vcam_status": "Publishing"
                if self.last_status.get("vcam_active")
                else "Not publishing",
                "vcam_format": "Media Foundation (Windows)"
                if sys.platform.startswith("win")
                else "V4L2 YUYV (Linux)",
                "vcam_autostart": "Not supported",
                "overlay_timestamp": "On" if s.overlay_timestamp else "Off",
                "overlay_logo": "On" if s.overlay_logo else "Off",
                "overlay_frame_border": "On" if s.overlay_frame_border else "Off",
                "overlay_lower_third": "On" if s.overlay_lower_third else "Off",
                "overlay_privacy_blur": "On" if s.privacy_blur else "Off",
                "overlay_text": s.overlay_text or "None",
                "privacy_transport": "Direct peer-to-peer or USB ADB",
                "privacy_recordings": output_dir,
                "privacy_cloud": "Off",
                "privacy_telemetry": "Local only",
            }
            for key, label in self._dyn_labels.items():
                label.setText(values.get(key, ""))
        finally:
            self._syncing_form = False

    def _apply_defaults(self) -> None:
        if self._syncing_form or self.on_apply_patch is None:
            return
        res = self.cmb_default_res.currentData()
        fps = self.cmb_default_fps.currentData()
        patch = {}
        if isinstance(res, (list, tuple)) and len(res) == 2:
            patch["width"] = int(res[0])
            patch["height"] = int(res[1])
        if isinstance(fps, int):
            patch["fps"] = fps
        if patch:
            self.on_apply_patch(patch)
            self._sync_from_state()

    # -- simple pages -------------------------------------------------------

    def _dynamic_page(
        self,
        section: str,
        title: str,
        subtitle: str,
        rows: tuple[tuple[str, str], ...],
    ) -> QWidget:
        page = QWidget()
        page.setObjectName("Page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 18, 28, 16)
        lay.setSpacing(10)
        lay.addWidget(section_label(section))
        heading = QLabel(title)
        heading.setStyleSheet("color: #f4f7fb; font-size: 16px; font-weight: 600;")
        lay.addWidget(heading)
        sub = QLabel(subtitle)
        sub.setStyleSheet("color: #aab4c4; font-size: 10px;")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addSpacing(6)
        for key, label_text in rows:
            row = QFrame()
            row.setObjectName("InnerCard")
            row.setFixedHeight(48)
            r_lay = QHBoxLayout(row)
            r_lay.setContentsMargins(14, 0, 14, 0)
            k = QLabel(label_text)
            k.setStyleSheet("color: #aab4c4; font-size: 11px;")
            v = QLabel("")
            self._dyn_labels[key] = v
            v.setStyleSheet("color: #f4f7fb; font-size: 10px; font-weight: 600;")
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            v.setWordWrap(True)
            r_lay.addWidget(k)
            r_lay.addStretch()
            r_lay.addWidget(v, stretch=1)
            lay.addWidget(row)
        lay.addStretch()
        return page

    def _simple_page(
        self,
        section: str,
        title: str,
        subtitle: str,
        rows: tuple[tuple[str, str], ...],
    ) -> QWidget:
        page = QWidget()
        page.setObjectName("Page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 18, 28, 16)
        lay.setSpacing(10)
        lay.addWidget(section_label(section))
        heading = QLabel(title)
        heading.setStyleSheet("color: #f4f7fb; font-size: 16px; font-weight: 600;")
        lay.addWidget(heading)
        sub = QLabel(subtitle)
        sub.setStyleSheet("color: #aab4c4; font-size: 10px;")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addSpacing(6)
        for key, value in rows:
            row = QFrame()
            row.setObjectName("InnerCard")
            row.setFixedHeight(48)
            r_lay = QHBoxLayout(row)
            r_lay.setContentsMargins(14, 0, 14, 0)
            k = QLabel(key)
            k.setStyleSheet("color: #aab4c4; font-size: 11px;")
            v = QLabel(value)
            v.setStyleSheet("color: #f4f7fb; font-size: 10px; font-weight: 600;")
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            v.setWordWrap(True)
            r_lay.addWidget(k)
            r_lay.addStretch()
            r_lay.addWidget(v, stretch=1)
            lay.addWidget(row)
        lay.addStretch()
        return page

    def _build_devices_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 18, 28, 16)
        lay.setSpacing(0)
        self._devices_layout = lay
        return page

    def show_devices_state(self, state: str, phone_name: str | None = None) -> None:
        self._devices_state = state
        if phone_name:
            self._pairing_phone = phone_name
        if state == "pairing":
            self._pairing_seconds = 120
        self._select_nav("devices")

    def _regenerate_code(self) -> None:
        if self._on_new_pairing_code is not None:
            self._pairing_code = self._on_new_pairing_code()
        else:
            self._pairing_code = f"{random.randint(0, 999999):06d}"
        self._pairing_seconds = 120

    def _tick_pairing(self) -> None:
        if self._devices_state != "pairing" or self._pairing_seconds <= 0:
            return
        self._pairing_seconds -= 1
        label = getattr(self, "_pairing_expiry_label", None)
        if label is not None:
            if self._pairing_seconds <= 0:
                label.setText("CODE EXPIRED")
                label.setStyleSheet("color: #ff4d5e; font-size: 8px; font-weight: 600;")
            else:
                mins, secs = divmod(self._pairing_seconds, 60)
                label.setText(f"EXPIRES IN {mins:02d}:{secs:02d}")

    def _copy_pairing_code(self) -> None:
        QApplication.clipboard().setText(self._pairing_code)

    def _render_devices_page(self) -> None:
        lay = self._devices_layout
        if lay is None:
            return
        while lay.count():
            item = lay.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())
        if self._devices_state == "linked":
            self._build_linked_devices(lay)
        else:
            self._build_pairing_devices(lay)

    def _clear_layout(self, layout: Any) -> None:
        while layout.count():
            child = layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
            elif child.layout() is not None:
                self._clear_layout(child.layout())

    def _build_pairing_devices(self, lay: QVBoxLayout) -> None:
        self._pairing_timer.start()
        self.header_subtitle.setText(
            "Pair a phone over Wi-Fi. Nothing is shared until you tap Start sharing on the phone."
        )
        self.footer_note.setText(
            f"Waiting for {self._pairing_phone} · nothing is shared until Start sharing on the phone"
        )
        lay.addWidget(section_label("PAIR A PHONE"))
        lay.addSpacing(8)
        heading = QLabel("Pair a phone over Wi-Fi")
        heading.setStyleSheet("color: #f4f7fb; font-size: 16px; font-weight: 600;")
        lay.addWidget(heading)
        sub = QLabel(
            f"On {self._pairing_phone} choose {self._desktop_name} and enter this 6-digit code. "
            "The code expires after 2 minutes."
        )
        sub.setStyleSheet("color: #aab4c4; font-size: 10px;")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addSpacing(14)

        code_card = QFrame()
        code_card.setObjectName("InnerCard")
        cc_lay = QVBoxLayout(code_card)
        cc_lay.setContentsMargins(16, 14, 16, 14)
        cc_lay.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(section_label("PAIRING CODE"))
        top.addStretch()
        mins, secs = divmod(max(0, self._pairing_seconds), 60)
        self._pairing_expiry_label = QLabel(f"EXPIRES IN {mins:02d}:{secs:02d}")
        self._pairing_expiry_label.setStyleSheet(
            "color: #f5b942; font-size: 8px; font-weight: 600;"
        )
        top.addWidget(self._pairing_expiry_label)
        cc_lay.addLayout(top)
        boxes = QHBoxLayout()
        boxes.setSpacing(8)
        boxes.addStretch()
        for ch in self._pairing_code:
            box = QLabel(ch)
            box.setFixedSize(56, 66)
            box.setAlignment(Qt.AlignCenter)
            box.setStyleSheet(
                "background-color: #161a23; border: 1px solid #374052; border-radius: 9px;"
                " color: #f4f7fb; font-size: 22px; font-weight: 700;"
            )
            boxes.addWidget(box)
        boxes.addStretch()
        cc_lay.addLayout(boxes)
        code_hint = QLabel(
            "Type this code on your phone. A new code replaces this one immediately."
        )
        code_hint.setStyleSheet("color: #aab4c4; font-size: 9px;")
        cc_lay.addWidget(code_hint)
        lay.addWidget(code_card)
        lay.addSpacing(12)

        waiting = QFrame()
        waiting.setObjectName("InnerCard")
        w_lay = QVBoxLayout(waiting)
        w_lay.setContentsMargins(14, 12, 14, 12)
        w_lay.setSpacing(4)
        w_top = QHBoxLayout()
        dot = QLabel("●")
        dot.setStyleSheet("color: #f5b942; font-size: 8px;")
        w_top.addWidget(dot)
        w_title = QLabel(f"Waiting for {self._pairing_phone}...")
        w_title.setStyleSheet("color: #f4f7fb; font-size: 11px; font-weight: 600;")
        w_top.addWidget(w_title)
        w_top.addStretch()
        w_lay.addLayout(w_top)
        w_body = QLabel(
            "Pairing usually takes a few seconds. After the phone accepts the code it shows Linked. "
            "Nothing is shared until you tap Start sharing on the phone."
        )
        w_body.setStyleSheet("color: #aab4c4; font-size: 9px;")
        w_body.setWordWrap(True)
        w_lay.addWidget(w_body)
        lay.addWidget(waiting)
        lay.addSpacing(12)

        btns = QHBoxLayout()
        btns.setSpacing(12)
        new_btn = QPushButton("New code")
        new_btn.setObjectName("RowButton")
        new_btn.setFixedSize(140, 40)
        new_btn.setCursor(Qt.PointingHandCursor)
        new_btn.clicked.connect(
            lambda: (self._regenerate_code(), self._render_devices_page())
        )
        copy_btn = QPushButton("Copy code")
        copy_btn.setObjectName("RowButton")
        copy_btn.setFixedSize(122, 40)
        copy_btn.setCursor(Qt.PointingHandCursor)
        copy_btn.clicked.connect(self._copy_pairing_code)
        btns.addWidget(new_btn)
        btns.addWidget(copy_btn)
        btns.addStretch()
        lay.addLayout(btns)
        lay.addStretch()

    def _build_linked_devices(self, lay: QVBoxLayout) -> None:
        self._pairing_timer.stop()
        self.header_subtitle.setText(
            f"{self._pairing_phone} is linked to {self._desktop_name} over Wi-Fi. Sharing has not started."
        )
        self.footer_note.setText(
            "Waiting for Start sharing on the phone · nothing is shared yet"
        )
        lay.addWidget(section_label("PAIR A PHONE"))
        lay.addSpacing(8)
        heading = QLabel("Phone linked")
        heading.setStyleSheet("color: #f4f7fb; font-size: 16px; font-weight: 600;")
        lay.addWidget(heading)
        sub = QLabel(
            f"{self._pairing_phone} is paired over Wi-Fi. Entering the code did not start a session."
        )
        sub.setStyleSheet("color: #aab4c4; font-size: 10px;")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addSpacing(14)

        linked_card = QFrame()
        linked_card.setStyleSheet(
            "QFrame { background-color: #0f211d; border: 1px solid #1f6b5c; border-radius: 12px; }"
        )
        lc_lay = QVBoxLayout(linked_card)
        lc_lay.setContentsMargins(16, 14, 16, 14)
        lc_lay.setSpacing(8)
        pill = QLabel("●  LINKED PHONE")
        pill.setStyleSheet(
            "color: #4ade9b; font-size: 9px; font-weight: 600; border: none; background: transparent;"
        )
        lc_lay.addWidget(pill)
        row = QHBoxLayout()
        name_col = QVBoxLayout()
        name_col.setSpacing(2)
        name = QLabel(self._pairing_phone)
        name.setStyleSheet(
            "color: #f4f7fb; font-size: 15px; font-weight: 600; border: none; background: transparent;"
        )
        detail = QLabel("Wi-Fi · defaults to 720p")
        detail.setStyleSheet(
            "color: #aab4c4; font-size: 9px; border: none; background: transparent;"
        )
        name_col.addWidget(name)
        name_col.addWidget(detail)
        row.addLayout(name_col, stretch=1)
        right_col = QVBoxLayout()
        right_col.setSpacing(2)
        r1 = QLabel(self._desktop_name)
        r1.setAlignment(Qt.AlignRight)
        r1.setStyleSheet(
            "color: #f4f7fb; font-size: 10px; font-weight: 600; border: none; background: transparent;"
        )
        r2 = QLabel("this network")
        r2.setAlignment(Qt.AlignRight)
        r2.setStyleSheet(
            "color: #aab4c4; font-size: 9px; border: none; background: transparent;"
        )
        right_col.addWidget(r1)
        right_col.addWidget(r2)
        row.addLayout(right_col)
        lc_lay.addLayout(row)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background-color: #1f6b5c; border: none;")
        lc_lay.addWidget(line)
        wait = QLabel(
            "Waiting for Start sharing on the phone. The desktop stays idle and nothing is sent until then."
        )
        wait.setStyleSheet(
            "color: #aab4c4; font-size: 9px; border: none; background: transparent;"
        )
        wait.setWordWrap(True)
        lc_lay.addWidget(wait)
        lay.addWidget(linked_card)
        lay.addSpacing(12)

        info = QFrame()
        info.setObjectName("InnerCard")
        i_lay = QVBoxLayout(info)
        i_lay.setContentsMargins(14, 12, 14, 12)
        i_lay.setSpacing(4)
        i_top = QHBoxLayout()
        dot = QLabel("●")
        dot.setStyleSheet("color: #4ade9b; font-size: 8px;")
        i_top.addWidget(dot)
        it = QLabel("Waiting for Start sharing on the phone")
        it.setStyleSheet("color: #f4f7fb; font-size: 11px; font-weight: 600;")
        i_top.addWidget(it)
        i_top.addStretch()
        i_lay.addLayout(i_top)
        ib = QLabel(
            "The phone now shows Linked with a separate Start sharing button. Sharing begins only when the phone taps it; the code only completed pairing."
        )
        ib.setStyleSheet("color: #aab4c4; font-size: 9px;")
        ib.setWordWrap(True)
        i_lay.addWidget(ib)
        lay.addWidget(info)
        lay.addSpacing(14)

        forget = QPushButton("Forget phone")
        forget.setObjectName("DangerOutline")
        forget.setFixedSize(150, 40)
        forget.setCursor(Qt.PointingHandCursor)
        forget.clicked.connect(
            lambda: (
                setattr(self, "_devices_state", "pairing"),
                self._render_devices_page(),
            )
        )
        lay.addWidget(forget, alignment=Qt.AlignLeft)
        lay.addStretch()
