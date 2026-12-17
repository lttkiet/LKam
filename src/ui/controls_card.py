"""Tabbed right-rail controls for the LKam desktop app."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..config import RESOLUTION_PRESETS, StreamSettings
from .widgets import (
    Icon,
    IconButton,
    IconCombo,
    LabeledSlider,
    ToggleSwitch,
    divider,
    inner_card,
    section_label,
)

ApplyPatch = Callable[[dict], None]
GetSettings = Callable[[], StreamSettings]

RESET_PATCH: dict = {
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
    "overlay_opacity": 80,
}

RESET_CAMERA_PATCH: dict = {
    "facing": "environment",
    "flip_h": False,
    "flip_v": False,
    "rotation": 0,
    "torch": False,
    "framing": "fit",
    "zoom": 1.0,
    "zoom_x": 0.5,
    "zoom_y": 0.5,
    "exposure_mode": "hardware_auto",
    "exposure_value": 50,
    "balance_mode": "hardware_auto",
    "balance_temperature": 5000,
    "focus_mode": "hardware_auto",
    "focus_value": 50,
    "focus_target": "center",
}

RESET_IMAGE_PATCH: dict = {
    "brightness": 0,
    "contrast": 1.0,
    "saturation": 1.0,
    "sharpness": 0.0,
    "grayscale": False,
}

FRAMING_ITEMS: tuple[tuple[str, str], ...] = (
    ("Fit · letterbox", "fit"),
    ("Fill · center", "fill"),
    ("Fill · top", "fill-top"),
    ("Fill · bottom", "fill-bottom"),
    ("Fill · left", "fill-left"),
    ("Fill · right", "fill-right"),
    ("Stretch", "stretch"),
)

ANCHORS: tuple[tuple[str, str], ...] = (
    ("top-left", "top-left"),
    ("top-center", "top-center"),
    ("top-right", "top-right"),
    ("middle-left", "middle-left"),
    ("center", "center"),
    ("middle-right", "middle-right"),
    ("bottom-left", "bottom-left"),
    ("bottom-center", "bottom-center"),
    ("bottom-right", "bottom-right"),
)

ANCHOR_LABELS: dict[str, str] = {
    "top-left": "Top left",
    "top-center": "Top center",
    "top-right": "Top right",
    "middle-left": "Middle left",
    "center": "Center",
    "middle-right": "Middle right",
    "bottom-left": "Bottom left",
    "bottom-center": "Bottom center",
    "bottom-right": "Bottom right",
}


def _row_button(
    icon_name: str, text: str, object_name: str = "RowButton"
) -> QPushButton:
    button = QPushButton()
    button.setObjectName(object_name)
    button.setCursor(Qt.PointingHandCursor)
    lay = QHBoxLayout(button)
    lay.setContentsMargins(14, 0, 14, 0)
    lay.setSpacing(10)
    icon = Icon(icon_name, 16, "#aab4c4")
    icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
    lay.addWidget(icon)
    label = QLabel(text)
    label.setStyleSheet("color: #aab4c4; font-size: 11px; font-weight: 600;")
    label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
    lay.addWidget(label, stretch=1)
    button.setFixedHeight(40)
    return button


class ControlsCard(QFrame):
    """Right control rail with Camera, Image, and Overlay tabs."""

    tabChanged = Signal(str)

    def __init__(
        self,
        get_settings: GetSettings,
        on_apply_patch: ApplyPatch,
    ) -> None:
        super().__init__()
        self.setObjectName("RailCard")
        self.get_settings = get_settings
        self.on_apply_patch = on_apply_patch
        self._window_syncing = lambda: False
        self.on_ui_flags_changed: Callable[[], None] | None = None
        self._active_tab = "camera"
        self._active_preset = "neutral"
        self._top_updating = False

        self.implicit_overlay_enabled = True
        self.logo_enabled = True
        self.frame_border_enabled = True
        self.lower_third_enabled = False
        self.privacy_blur_enabled = False
        self.denoise_enabled = True
        self.apply_to_recordings_enabled = True

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget()
        header.setFixedHeight(52)
        header_lay = QHBoxLayout(header)
        header_lay.setContentsMargins(20, 14, 20, 0)
        header_lay.setSpacing(0)
        self.tab_buttons: dict[str, QPushButton] = {}
        for key, label in (
            ("camera", "Camera"),
            ("image", "Image"),
            ("overlay", "Overlay"),
        ):
            btn = QPushButton(label)
            btn.setObjectName("RailTab")
            btn.setCheckable(True)
            btn.setAutoExclusive(False)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(32)
            btn.clicked.connect(lambda _=False, k=key: self.set_tab(k, emit=True))
            header_lay.addWidget(btn)
            header_lay.addSpacing(26)
            self.tab_buttons[key] = btn
        header_lay.addStretch()
        output_badge = QLabel("OUTPUT")
        output_badge.setObjectName("OutputBadge")
        output_badge.setAlignment(Qt.AlignCenter)
        header_lay.addWidget(output_badge)
        root.addWidget(header)

        rule = QFrame()
        rule.setStyleSheet(
            "background-color: #262c3a; max-height: 1px; min-height: 1px;"
        )
        root.addWidget(rule)

        self.pages = QStackedWidget()
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")
        root.addWidget(self.pages, stretch=1)

        self.camera_page = self._build_camera_page()
        self.image_page = self._build_image_page()
        self.overlay_page = self._build_overlay_page()
        for page in (self.camera_page, self.image_page, self.overlay_page):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)

        self.set_tab("camera", emit=False)
        self._metric_layouts = (
            (self.camera_page.layout(), 9),
            (self.image_page.layout(), 10),
            (self.overlay_page.layout(), 9),
        )

    def set_layout_metrics(self, compact: bool, dense: bool) -> None:
        for layout, base_spacing in self._metric_layouts:
            if layout is None:
                continue
            left = 12 if compact else 20
            top = 6 if dense else 14
            bottom = 6 if dense else 16
            layout.setContentsMargins(left, top, left, bottom)
            spacing = base_spacing
            if dense:
                spacing = max(4, base_spacing - 5)
            elif compact:
                spacing = max(6, base_spacing - 1)
            layout.setSpacing(spacing)

    def _is_syncing(self) -> bool:
        return bool(self._window_syncing())

    def _patch(self, patch: dict) -> None:
        self.on_apply_patch(patch)

    def _emit_ui_flags(self) -> None:
        if self.on_ui_flags_changed is not None:
            self.on_ui_flags_changed()

    def set_tab(self, key: str, emit: bool = True) -> None:
        if key not in self.tab_buttons:
            return
        self._active_tab = key
        for name, btn in self.tab_buttons.items():
            btn.setChecked(name == key)
        self.pages.setCurrentIndex(("camera", "image", "overlay").index(key))
        if emit:
            self.tabChanged.emit(key)

    def set_source_info(
        self, title: str, subtitle: str, icon_name: str = "phone"
    ) -> None:
        self.src_title.setText(title)
        self.src_subtitle.setText(subtitle)
        self.src_icon.name = icon_name
        self.src_icon.update()

    # -- camera page --------------------------------------------------------

    def _field_with_icon(self, icon_name: str, combo: IconCombo) -> QFrame:
        frame = QFrame()
        frame.setObjectName("InnerCard")
        frame.setFixedHeight(40)
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(10, 0, 4, 0)
        lay.setSpacing(6)
        lay.addWidget(Icon(icon_name, 14, "#aab4c4"))
        lay.addWidget(combo, stretch=1)
        return frame

    def _toggle_row(
        self,
        text: str,
        checked: bool,
        on_changed: Callable[[bool], None],
    ) -> QWidget:
        row = QWidget()
        row.setFixedHeight(28)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        label = QLabel(text)
        label.setStyleSheet("color: #aab4c4; font-size: 11px;")
        lay.addWidget(label)
        lay.addStretch()
        switch = ToggleSwitch(checked)
        switch.toggled.connect(
            lambda checked_value: self._on_toggle_guard(on_changed, checked_value)
        )
        lay.addWidget(switch)
        row._switch = switch  # type: ignore[attr-defined]
        return row

    def _on_toggle_guard(self, callback: Callable[[bool], None], value: bool) -> None:
        if self._top_updating:
            return
        callback(value)

    def _build_camera_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 14, 20, 16)
        lay.setSpacing(9)

        lay.addWidget(section_label("SOURCE"))
        src = QFrame()
        src.setObjectName("InnerCardStrong")
        src.setFixedHeight(64)
        src_lay = QHBoxLayout(src)
        src_lay.setContentsMargins(14, 10, 12, 10)
        src_lay.setSpacing(10)
        self.src_icon = Icon("phone", 20, "#4fe3c1")
        src_lay.addWidget(self.src_icon)
        src_text = QVBoxLayout()
        src_text.setContentsMargins(0, 0, 0, 0)
        src_text.setSpacing(2)
        self.src_title = QLabel("No source selected")
        self.src_title.setObjectName("Strong")
        self.src_subtitle = QLabel("Connect a phone or local camera")
        self.src_subtitle.setStyleSheet("color: #aab4c4; font-size: 9px;")
        src_text.addWidget(self.src_title)
        src_text.addWidget(self.src_subtitle)
        src_lay.addLayout(src_text, stretch=1)
        src_lay.addWidget(Icon("info", 16, "#aab4c4"))
        lay.addWidget(src)

        lay.addWidget(section_label("RESOLUTION"))
        res_frame = QFrame()
        res_frame.setObjectName("InnerCard")
        res_frame.setFixedHeight(40)
        res_lay = QHBoxLayout(res_frame)
        res_lay.setContentsMargins(10, 0, 4, 0)
        res_lay.setSpacing(2)
        res_lay.addWidget(Icon("maximize", 14, "#aab4c4"))
        self.cmb_res = IconCombo(field=True)
        self.cmb_res.setStyleSheet(
            "QComboBox#FieldCombo { background: transparent; border: none; padding: 8px 24px 8px 4px;"
            " color: #f4f7fb; font-size: 11px; }"
        )
        for key, (w, h) in RESOLUTION_PRESETS.items():
            self.cmb_res.addItem(f"{w} × {h}", (w, h))
        self.cmb_res.currentIndexChanged.connect(self._on_res_changed)
        res_lay.addWidget(self.cmb_res, stretch=1)
        self.cmb_fps = IconCombo(field=True)
        self.cmb_fps.setFixedWidth(78)
        self.cmb_fps.setStyleSheet(
            "QComboBox#FieldCombo { background: transparent; border: none; padding: 8px 18px 8px 2px;"
            " color: #aab4c4; font-size: 10px; }"
        )
        for f in (15, 24, 30, 60):
            self.cmb_fps.addItem(f"{f} fps", f)
        self.cmb_fps.currentIndexChanged.connect(self._on_fps_changed)
        res_lay.addWidget(self.cmb_fps)
        lay.addWidget(res_frame)

        # Exposure and white balance side-by-side
        exp_headers = QHBoxLayout()
        exp_headers.setSpacing(8)
        exp_headers.addWidget(section_label("EXPOSURE"), stretch=1)
        exp_headers.addWidget(section_label("WHITE BALANCE"), stretch=1)
        lay.addLayout(exp_headers)

        exp_row = QHBoxLayout()
        exp_row.setSpacing(8)
        exp_col = QVBoxLayout()
        exp_col.setSpacing(6)
        self.cmb_exposure_mode = IconCombo(field=True)
        for label, value in (
            ("Auto", "hardware_auto"),
            ("Software auto", "software_auto"),
            ("Manual", "manual"),
        ):
            self.cmb_exposure_mode.addItem(label, value)
        self.cmb_exposure_mode.currentIndexChanged.connect(
            self._on_exposure_mode_changed
        )
        exp_col.addWidget(self._field_with_icon("sun", self.cmb_exposure_mode))
        self.exp_slider_widget = LabeledSlider(
            "Exposure", 0, 100, 50, fmt=lambda v: f"{v}", parent=page
        )
        self.exp_slider_widget.valueChanged.connect(self._on_exposure_value_changed)
        self.exp_slider_widget.hide()
        self.sld_exposure_value = self.exp_slider_widget.slider
        self.lbl_exposure_value = self.exp_slider_widget.value_label
        exp_col.addWidget(self.exp_slider_widget)
        exp_row.addLayout(exp_col, stretch=1)

        wb_col = QVBoxLayout()
        wb_col.setSpacing(6)
        self.cmb_balance_mode = IconCombo(field=True)
        for label, value in (
            ("Auto", "hardware_auto"),
            ("Software auto", "software_auto"),
            ("Manual", "manual"),
        ):
            self.cmb_balance_mode.addItem(label, value)
        self.cmb_balance_mode.currentIndexChanged.connect(self._on_balance_mode_changed)
        wb_col.addWidget(self._field_with_icon("droplet", self.cmb_balance_mode))
        self.balance_slider_widget = LabeledSlider(
            "Temperature", 2000, 10000, 5000, fmt=lambda v: f"{v} K", parent=page
        )
        self.balance_slider_widget.slider.setSingleStep(100)
        self.balance_slider_widget.slider.setPageStep(500)
        self.balance_slider_widget.valueChanged.connect(self._on_balance_temp_changed)
        self.balance_slider_widget.hide()
        self.sld_balance_temp = self.balance_slider_widget.slider
        self.lbl_balance_temp = self.balance_slider_widget.value_label
        wb_col.addWidget(self.balance_slider_widget)
        exp_row.addLayout(wb_col, stretch=1)
        lay.addLayout(exp_row)

        lay.addWidget(section_label("FOCUS"))
        focus_frame = QFrame()
        focus_frame.setObjectName("InnerCard")
        focus_frame.setFixedHeight(36)
        focus_lay = QHBoxLayout(focus_frame)
        focus_lay.setContentsMargins(4, 3, 4, 3)
        focus_lay.setSpacing(4)
        self.btn_focus_auto = QPushButton("Auto")
        self.btn_focus_face = QPushButton("Face")
        self.btn_focus_manual = QPushButton("Manual")
        self._focus_group = QButtonGroup(self)
        self._focus_group.setExclusive(True)
        for btn in (self.btn_focus_auto, self.btn_focus_face, self.btn_focus_manual):
            btn.setObjectName("SegmentedButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(28)
            self._focus_group.addButton(btn)
            focus_lay.addWidget(btn, stretch=1)
        self.btn_focus_auto.clicked.connect(lambda: self._on_focus_segment("auto"))
        self.btn_focus_face.clicked.connect(lambda: self._on_focus_segment("face"))
        self.btn_focus_manual.clicked.connect(lambda: self._on_focus_segment("manual"))
        lay.addWidget(focus_frame)

        self.focus_slider_widget = LabeledSlider(
            "Focus level", 0, 100, 50, fmt=lambda v: f"{v}", parent=page
        )
        self.focus_slider_widget.valueChanged.connect(self._on_focus_value_changed)
        self.focus_slider_widget.hide()
        self.sld_focus_value = self.focus_slider_widget.slider
        self.lbl_focus_value = self.focus_slider_widget.value_label
        lay.addWidget(self.focus_slider_widget)

        lay.addWidget(section_label("FRAMING"))
        framing_row = QHBoxLayout()
        framing_row.setSpacing(8)
        framing_frame = QFrame()
        framing_frame.setObjectName("InnerCard")
        framing_frame.setFixedHeight(40)
        frame_lay = QHBoxLayout(framing_frame)
        frame_lay.setContentsMargins(10, 0, 4, 0)
        frame_lay.setSpacing(6)
        frame_lay.addWidget(Icon("maximize", 14, "#aab4c4"))
        self.cmb_framing = IconCombo(field=True)
        self.cmb_framing.setStyleSheet(
            "QComboBox#FieldCombo { background: transparent; border: none; padding: 8px 24px 8px 4px;"
            " color: #f4f7fb; font-size: 11px; }"
        )
        for label, value in FRAMING_ITEMS:
            self.cmb_framing.addItem(label, value)
        self.cmb_framing.currentIndexChanged.connect(self._on_framing_changed)
        frame_lay.addWidget(self.cmb_framing, stretch=1)
        framing_row.addWidget(framing_frame, stretch=1)
        self.btn_flip_h = IconButton(
            "flip", 40, 16, "#f4f7fb", checkable=True, object_name="SquareButton"
        )
        self.btn_flip_h.setToolTip("Flip horizontally")
        self.btn_flip_h.clicked.connect(self._on_flip_h)
        framing_row.addWidget(self.btn_flip_h)
        self.btn_rotate = IconButton(
            "rotate", 40, 16, "#f4f7fb", object_name="SquareButton"
        )
        self.btn_rotate.setToolTip("Rotate 90°")
        self.btn_rotate.clicked.connect(self._on_rotate)
        framing_row.addWidget(self.btn_rotate)
        lay.addLayout(framing_row)

        lay.addWidget(divider())

        self.sw_mirror = ToggleSwitch(False)
        self.sw_mirror.toggled.connect(self._on_mirror_toggled)
        lay.addWidget(self._row_with_switch("Mirror horizontally", self.sw_mirror))
        self.sw_privacy_blur = ToggleSwitch(False)
        self.sw_privacy_blur.toggled.connect(self._on_privacy_toggled)
        lay.addWidget(self._row_with_switch("Privacy blur", self.sw_privacy_blur))
        self.sw_hud_output = ToggleSwitch(False)
        lay.addWidget(self._row_with_switch("Show HUD in output", self.sw_hud_output))

        reset_btn = _row_button("refresh", "Reset camera controls")
        reset_btn.clicked.connect(lambda: self._patch(dict(RESET_CAMERA_PATCH)))
        lay.addWidget(reset_btn)

        self.btn_advanced = QPushButton()
        self.btn_advanced.setObjectName("SettingsButton")
        self.btn_advanced.setFixedHeight(32)
        self.btn_advanced.setCursor(Qt.PointingHandCursor)
        adv_lay = QHBoxLayout(self.btn_advanced)
        adv_lay.setContentsMargins(14, 0, 8, 0)
        adv_lay.setSpacing(6)
        adv_label = QLabel("Advanced camera settings")
        adv_label.setStyleSheet("color: #aab4c4; font-size: 10px;")
        adv_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        adv_lay.addWidget(adv_label, stretch=1)
        self._adv_icon = Icon("chevron-right", 16, "#aab4c4")
        adv_lay.addWidget(self._adv_icon)
        self.btn_advanced.clicked.connect(self._toggle_advanced)
        lay.addWidget(self.btn_advanced)

        self.advanced_panel = QWidget()
        adv_panel_lay = QVBoxLayout(self.advanced_panel)
        adv_panel_lay.setContentsMargins(0, 0, 0, 0)
        adv_panel_lay.setSpacing(8)

        self.phone_controls = QWidget()
        pc_lay = QHBoxLayout(self.phone_controls)
        pc_lay.setContentsMargins(0, 0, 0, 0)
        pc_lay.setSpacing(6)
        self.btn_back = QPushButton("Back")
        self.btn_front = QPushButton("Front")
        self.btn_torch = QPushButton("Torch")
        for btn, obj in (
            (self.btn_back, "Chip"),
            (self.btn_front, "Chip"),
            (self.btn_torch, "Chip"),
        ):
            btn.setObjectName(obj)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            pc_lay.addWidget(btn, stretch=1)
        self.btn_back.clicked.connect(self._on_back)
        self.btn_front.clicked.connect(self._on_front)
        self.btn_torch.clicked.connect(self._on_torch)
        adv_panel_lay.addWidget(self.phone_controls)

        self.btn_flip_v = QPushButton("Flip V")
        self.btn_flip_v.setObjectName("Chip")
        self.btn_flip_v.setCheckable(True)
        self.btn_flip_v.clicked.connect(self._on_flip_v)
        adv_panel_lay.addWidget(self.btn_flip_v)

        self.btn_gray = QPushButton("Grayscale")
        self.btn_gray.setObjectName("Chip")
        self.btn_gray.setCheckable(True)
        self.btn_gray.clicked.connect(self._on_gray)
        adv_panel_lay.addWidget(self.btn_gray)

        self.focus_target_widget = QWidget()
        target_row = QHBoxLayout(self.focus_target_widget)
        target_row.setContentsMargins(0, 0, 0, 0)
        target_lbl = QLabel("Focus target")
        target_lbl.setStyleSheet("color: #aab4c4; font-size: 10px;")
        target_row.addWidget(target_lbl)
        self.cmb_focus_target = IconCombo()
        for label, value in (("Closest face", "face"), ("Center", "center")):
            self.cmb_focus_target.addItem(label, value)
        self.cmb_focus_target.currentIndexChanged.connect(self._on_focus_target_changed)
        target_row.addWidget(self.cmb_focus_target, stretch=1)
        adv_panel_lay.addWidget(self.focus_target_widget)

        self.zoom_pan_x_widget = LabeledSlider(
            "Zoom pan X", 0, 100, 50, fmt=lambda v: f"{v}%", parent=page
        )
        self.zoom_pan_y_widget = LabeledSlider(
            "Zoom pan Y", 0, 100, 50, fmt=lambda v: f"{v}%", parent=page
        )
        self.zoom_pan_x_widget.valueChanged.connect(
            lambda v: None if self._is_syncing() else self._patch({"zoom_x": v / 100.0})
        )
        self.zoom_pan_y_widget.valueChanged.connect(
            lambda v: None if self._is_syncing() else self._patch({"zoom_y": v / 100.0})
        )
        self.sld_zx = self.zoom_pan_x_widget.slider
        self.lbl_zx = self.zoom_pan_x_widget.value_label
        self.sld_zy = self.zoom_pan_y_widget.slider
        self.lbl_zy = self.zoom_pan_y_widget.value_label
        adv_panel_lay.addWidget(self.zoom_pan_x_widget)
        adv_panel_lay.addWidget(self.zoom_pan_y_widget)

        self.advanced_panel.hide()
        lay.addWidget(self.advanced_panel)

        hint = QLabel("Controls change the virtual camera output live. Esc closes.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()
        return page

    def _row_with_switch(self, text: str, switch: ToggleSwitch) -> QWidget:
        row = QWidget()
        row.setFixedHeight(32)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        label = QLabel(text)
        label.setStyleSheet("color: #aab4c4; font-size: 11px;")
        lay.addWidget(label)
        lay.addStretch()
        lay.addWidget(switch)
        return row

    # -- image page ---------------------------------------------------------

    def _build_image_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 14, 20, 16)
        lay.setSpacing(10)

        lay.addWidget(section_label("PRESET"))
        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        self.preset_buttons: dict[str, QPushButton] = {}
        self._preset_group = QButtonGroup(self)
        self._preset_group.setExclusive(True)
        for key, label in (
            ("neutral", "Neutral"),
            ("warm", "Warm"),
            ("cool", "Cool"),
            ("mono", "Mono"),
        ):
            btn = QPushButton(label)
            btn.setObjectName("PresetChip")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(30)
            self._preset_group.addButton(btn)
            btn.clicked.connect(lambda _=False, k=key: self._apply_preset(k))
            preset_row.addWidget(btn, stretch=1)
            self.preset_buttons[key] = btn
        lay.addLayout(preset_row)

        self.bright_widget = LabeledSlider(
            "Brightness", -100, 100, 0, fmt=lambda v: f"{100 + v}%", parent=page
        )
        self.contrast_widget = LabeledSlider(
            "Contrast", 50, 200, 100, fmt=lambda v: f"{v}%", parent=page
        )
        self.sat_widget = LabeledSlider(
            "Saturation", 0, 200, 100, fmt=lambda v: f"{v}%", parent=page
        )
        self.sharp_widget = LabeledSlider(
            "Sharpness", 0, 200, 0, fmt=lambda v: f"{v}%", parent=page
        )
        self.bright_widget.valueChanged.connect(
            lambda v: None if self._is_syncing() else self._patch({"brightness": v})
        )
        self.contrast_widget.valueChanged.connect(
            lambda v: (
                None if self._is_syncing() else self._patch({"contrast": v / 100.0})
            )
        )
        self.sat_widget.valueChanged.connect(
            lambda v: (
                None if self._is_syncing() else self._patch({"saturation": v / 100.0})
            )
        )
        self.sharp_widget.valueChanged.connect(
            lambda v: (
                None if self._is_syncing() else self._patch({"sharpness": v / 100.0})
            )
        )
        self.sld_bright = self.bright_widget.slider
        self.lbl_bright = self.bright_widget.value_label
        self.sld_contrast = self.contrast_widget.slider
        self.lbl_contrast = self.contrast_widget.value_label
        self.sld_sat = self.sat_widget.slider
        self.lbl_sat = self.sat_widget.value_label
        self.sld_sharp = self.sharp_widget.slider
        self.lbl_sharp = self.sharp_widget.value_label
        self.sld_zoom = None
        self.lbl_zoom = None
        for widget in (
            self.bright_widget,
            self.contrast_widget,
            self.sat_widget,
            self.sharp_widget,
        ):
            lay.addWidget(widget)

        lay.addWidget(section_label("DETAIL"))
        self.sw_denoise = ToggleSwitch(True)
        self.sw_denoise.toggled.connect(self._on_denoise_toggled)
        lay.addWidget(self._row_with_switch("Denoise", self.sw_denoise))
        self.sw_auto_wb = ToggleSwitch(True)
        self.sw_auto_wb.toggled.connect(self._on_auto_wb_toggled)
        lay.addWidget(self._row_with_switch("Auto white balance", self.sw_auto_wb))
        self.sw_apply_recordings = ToggleSwitch(True)
        self.sw_apply_recordings.toggled.connect(self._on_apply_recordings_toggled)
        lay.addWidget(
            self._row_with_switch("Apply to recordings", self.sw_apply_recordings)
        )

        reset_btn = _row_button("refresh", "Reset image controls")
        reset_btn.clicked.connect(lambda: self._patch(dict(RESET_IMAGE_PATCH)))
        lay.addWidget(reset_btn)

        hint = QLabel(
            "Image controls change the virtual camera output after capture. Esc closes."
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        lut = QFrame()
        lut.setObjectName("InnerCard")
        lut_lay = QVBoxLayout(lut)
        lut_lay.setContentsMargins(14, 12, 14, 12)
        lut_lay.setSpacing(4)
        lut_title = QLabel("Look-up table")
        lut_title.setObjectName("Strong")
        lut_sub = QLabel("None · Import a .cube file")
        lut_sub.setStyleSheet("color: #aab4c4; font-size: 9px;")
        self.btn_import_lut = QPushButton("Import LUT")
        self.btn_import_lut.setObjectName("LinkButton")
        self.btn_import_lut.setCursor(Qt.PointingHandCursor)
        self.btn_import_lut.clicked.connect(self._import_lut)
        lut_lay.addWidget(lut_title)
        lut_lay.addWidget(lut_sub)
        lut_lay.addWidget(self.btn_import_lut, alignment=Qt.AlignLeft)
        self.lut_sub = lut_sub
        lay.addWidget(lut)
        lay.addStretch()
        return page

    # -- overlay page -------------------------------------------------------

    def _build_overlay_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 14, 20, 16)
        lay.setSpacing(9)

        lay.addWidget(section_label("OVERLAYS"))
        self.sw_timestamp = ToggleSwitch(True, compact=True)
        self.sw_logo = ToggleSwitch(True, compact=True)
        self.sw_border = ToggleSwitch(True, compact=True)
        self.sw_lower = ToggleSwitch(False, compact=True)
        self.sw_privacy = ToggleSwitch(False, compact=True)
        for switch in (
            self.sw_timestamp,
            self.sw_logo,
            self.sw_border,
            self.sw_lower,
            self.sw_privacy,
        ):
            switch.toggled.connect(lambda _v: self._emit_ui_flags())
        lay.addWidget(self._overlay_row("Timestamp", self.sw_timestamp))
        lay.addWidget(self._overlay_row("Logo", self.sw_logo))
        lay.addWidget(self._overlay_row("Frame border", self.sw_border))
        lay.addWidget(self._overlay_row("Lower third", self.sw_lower))
        lay.addWidget(self._overlay_row("Privacy blur", self.sw_privacy))

        lay.addWidget(section_label("CUSTOM TEXT"))
        self.txt_overlay = QLineEdit()
        self.txt_overlay.setPlaceholderText("Overlay text ({time})")
        self.txt_overlay.textChanged.connect(
            lambda text: (
                None if self._is_syncing() else self._patch({"overlay_text": text})
            )
        )
        lay.addWidget(self.txt_overlay)

        lay.addWidget(section_label("POSITION"))
        pos_row = QHBoxLayout()
        pos_row.setSpacing(14)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(4)
        self.anchor_buttons: dict[str, QPushButton] = {}
        for i, (position, _label) in enumerate(ANCHORS):
            btn = QPushButton()
            btn.setObjectName("AnchorButton")
            btn.setCheckable(True)
            btn.setAutoExclusive(False)
            btn.setFixedSize(20, 20)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, p=position: self._on_anchor_clicked(p))
            grid.addWidget(btn, i // 3, i % 3)
            self.anchor_buttons[position] = btn
        pos_row.addLayout(grid)
        pos_text = QVBoxLayout()
        pos_text.setContentsMargins(0, 2, 0, 0)
        pos_text.setSpacing(3)
        self.lbl_anchor_name = QLabel("Top right")
        self.lbl_anchor_name.setObjectName("Strong")
        self.lbl_anchor_sub = QLabel("9 anchors, 16px safe margin")
        self.lbl_anchor_sub.setStyleSheet("color: #aab4c4; font-size: 9px;")
        pos_text.addWidget(self.lbl_anchor_name)
        pos_text.addWidget(self.lbl_anchor_sub)
        pos_text.addStretch()
        pos_row.addLayout(pos_text, stretch=1)
        lay.addLayout(pos_row)

        lay.addWidget(section_label("OPACITY"))
        self.opacity_widget = LabeledSlider(
            "Overlay opacity", 0, 100, 80, fmt=lambda v: f"{v}%", parent=page
        )
        self.opacity_widget.valueChanged.connect(
            lambda v: (
                None if self._is_syncing() else self._patch({"overlay_opacity": v})
            )
        )
        lay.addWidget(self.opacity_widget)

        self.btn_add_overlay = QPushButton("Add overlay")
        self.btn_add_overlay.setObjectName("Primary")
        self.btn_add_overlay.setFixedHeight(40)
        self.btn_add_overlay.setCursor(Qt.PointingHandCursor)
        self.btn_add_overlay.clicked.connect(self._on_add_overlay)
        lay.addWidget(self.btn_add_overlay)

        hint = QLabel(
            "Overlays change the virtual camera output and are saved with snapshots."
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()
        return page

    def _overlay_row(self, text: str, switch: ToggleSwitch) -> QFrame:
        row = QFrame()
        row.setObjectName("InnerCard")
        row.setFixedHeight(40)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(12, 0, 8, 0)
        lay.setSpacing(8)
        lay.addWidget(switch)
        label = QLabel(text)
        label.setStyleSheet("color: #f4f7fb; font-size: 11px;")
        lay.addWidget(label)
        lay.addStretch()
        lay.addWidget(IconButton("more", 24, 14, "#aab4c4"))
        return row

    # -- event handlers -----------------------------------------------------

    def _on_res_changed(self) -> None:
        if self._is_syncing():
            return
        data = self.cmb_res.currentData()
        if data:
            self._patch({"width": int(data[0]), "height": int(data[1])})

    def _on_fps_changed(self) -> None:
        if self._is_syncing():
            return
        fps = self.cmb_fps.currentData()
        if fps:
            self._patch({"fps": int(fps)})

    def _on_framing_changed(self) -> None:
        if self._is_syncing():
            return
        data = self.cmb_framing.currentData()
        if data:
            self._patch({"framing": data})

    def _on_exposure_mode_changed(self) -> None:
        if self._is_syncing():
            return
        mode = self.cmb_exposure_mode.currentData()
        if mode:
            self._patch({"exposure_mode": mode})

    def _on_balance_mode_changed(self) -> None:
        if self._is_syncing():
            return
        mode = self.cmb_balance_mode.currentData()
        if mode:
            self._patch({"balance_mode": mode})

    def _on_exposure_value_changed(self, value: int) -> None:
        self._patch({"exposure_value": value})

    def _on_balance_temp_changed(self, value: int) -> None:
        self._patch({"balance_temperature": value})

    def _on_focus_value_changed(self, value: int) -> None:
        self._patch({"focus_value": value})

    def _on_focus_segment(self, segment: str) -> None:
        if self._is_syncing():
            return
        if segment == "auto":
            self._patch({"focus_mode": "hardware_auto", "focus_target": "center"})
        elif segment == "face":
            self._patch({"focus_mode": "software_auto", "focus_target": "face"})
        else:
            self._patch({"focus_mode": "manual"})

    def _on_focus_target_changed(self) -> None:
        if self._is_syncing():
            return
        value = self.cmb_focus_target.currentData()
        if isinstance(value, str):
            self._patch({"focus_target": value})

    def _on_back(self) -> None:
        self._patch({"facing": "environment"})

    def _on_front(self) -> None:
        self._patch({"facing": "user"})

    def _on_torch(self) -> None:
        self._patch({"torch": not self.get_settings().torch})

    def _on_flip_h(self) -> None:
        self._patch({"flip_h": not self.get_settings().flip_h})

    def _on_flip_v(self) -> None:
        self._patch({"flip_v": not self.get_settings().flip_v})

    def _on_rotate(self) -> None:
        self._patch({"rotation": (self.get_settings().rotation + 90) % 360})

    def _on_gray(self) -> None:
        self._patch({"grayscale": not self.get_settings().grayscale})

    def _on_mirror_toggled(self, checked: bool) -> None:
        if self._top_updating:
            return
        self._patch({"flip_h": checked})

    def _on_privacy_toggled(self, checked: bool) -> None:
        self.privacy_blur_enabled = checked
        self._emit_ui_flags()

    def _toggle_advanced(self) -> None:
        visible = not self.advanced_panel.isVisible()
        self.advanced_panel.setVisible(visible)
        self._adv_icon.name = "chevron-down" if visible else "chevron-right"
        self._adv_icon.update()

    def _apply_preset(self, key: str) -> None:
        if self._is_syncing():
            return
        self._active_preset = key
        if key == "neutral":
            self._patch(
                {
                    "brightness": 0,
                    "contrast": 1.0,
                    "saturation": 1.0,
                    "grayscale": False,
                    "balance_temperature": 5000,
                }
            )
        elif key == "warm":
            self._patch(
                {
                    "brightness": 4,
                    "contrast": 1.02,
                    "saturation": 1.08,
                    "grayscale": False,
                    "balance_temperature": 4600,
                }
            )
        elif key == "cool":
            self._patch(
                {
                    "brightness": 0,
                    "contrast": 1.02,
                    "saturation": 1.0,
                    "grayscale": False,
                    "balance_temperature": 6800,
                }
            )
        elif key == "mono":
            self._patch({"grayscale": True})

    def _on_denoise_toggled(self, checked: bool) -> None:
        if self._top_updating:
            return
        self.denoise_enabled = checked
        self._emit_ui_flags()

    def _on_auto_wb_toggled(self, checked: bool) -> None:
        if self._top_updating:
            return
        self._patch({"balance_mode": "hardware_auto" if checked else "manual"})
        self._emit_ui_flags()

    def _on_apply_recordings_toggled(self, checked: bool) -> None:
        if self._top_updating:
            return
        self.apply_to_recordings_enabled = checked
        self._emit_ui_flags()

    def _import_lut(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import LUT", "", "Cube LUT (*.cube)"
        )
        if path:
            name = path.replace("\\", "/").rsplit("/", 1)[-1]
            self.lut_sub.setText(f"{name} · Loaded")

    def _on_anchor_clicked(self, position: str) -> None:
        if self._is_syncing():
            return
        for name, btn in self.anchor_buttons.items():
            btn.setChecked(name == position)
        self.lbl_anchor_name.setText(ANCHOR_LABELS.get(position, position))
        self._patch({"overlay_position": position})

    def _on_add_overlay(self) -> None:
        if not self.txt_overlay.text().strip():
            self.txt_overlay.setText("Studio A")
        self.txt_overlay.setFocus()


def sync_from_settings(
    card: ControlsCard,
    settings: StreamSettings,
    auto_support: dict,
    manual_support: dict,
    face_detection_available: bool,
    window_syncing: Callable[[], bool],
) -> None:
    """Refresh every right-rail control widget from ``settings``."""
    card._window_syncing = window_syncing
    card._top_updating = True
    s = settings

    for i in range(card.cmb_res.count()):
        if card.cmb_res.itemData(i) == (s.width, s.height):
            card.cmb_res.setCurrentIndex(i)
            break
    for i in range(card.cmb_fps.count()):
        if card.cmb_fps.itemData(i) == s.fps:
            card.cmb_fps.setCurrentIndex(i)
            break
    for i in range(card.cmb_framing.count()):
        if card.cmb_framing.itemData(i) == s.framing:
            card.cmb_framing.setCurrentIndex(i)
            break
    if card.txt_overlay.text() != s.overlay_text:
        card.txt_overlay.setText(s.overlay_text)

    card.btn_back.setChecked(s.facing == "environment")
    card.btn_front.setChecked(s.facing == "user")
    card.btn_torch.setChecked(s.torch)
    card.btn_flip_h.setChecked(s.flip_h)
    card.btn_flip_v.setChecked(s.flip_v)
    card.btn_rotate.setToolTip(f"Rotate 90° · current {s.rotation}°")
    card.btn_gray.setChecked(s.grayscale)
    card.sw_mirror.setChecked(s.flip_h)
    card.sw_privacy_blur.setChecked(card.privacy_blur_enabled)
    card.sw_denoise.setChecked(card.denoise_enabled)
    card.sw_auto_wb.setChecked(s.balance_mode == "hardware_auto")
    card.sw_apply_recordings.setChecked(card.apply_to_recordings_enabled)

    # Exposure / balance / focus modes
    def _select_mode(combo: IconCombo, mode: str) -> None:
        for i in range(combo.count()):
            if combo.itemData(i) == mode:
                combo.setCurrentIndex(i)
                break

    _select_mode(card.cmb_exposure_mode, s.exposure_mode)
    _select_mode(card.cmb_balance_mode, s.balance_mode)
    card.exp_slider_widget.setVisible(s.exposure_mode == "manual")
    card.balance_slider_widget.setVisible(s.balance_mode == "manual")
    card.exp_slider_widget.set_value(s.exposure_value)
    card.balance_slider_widget.set_value(s.balance_temperature)
    card.focus_slider_widget.setVisible(s.focus_mode == "manual")
    card.focus_slider_widget.set_value(s.focus_value)

    hw_exp = auto_support.get("auto_exposure", True)
    hw_wb = auto_support.get("auto_white_balance", True)
    hw_focus = auto_support.get("auto_focus", True)
    card.cmb_exposure_mode.model().item(0).setEnabled(hw_exp)
    card.cmb_exposure_mode.model().item(0).setText(
        "Auto" if hw_exp else "Auto (unavailable)"
    )
    card.cmb_exposure_mode.setToolTip(
        "" if hw_exp else "Hardware auto exposure is not supported"
    )
    card.cmb_balance_mode.model().item(0).setEnabled(hw_wb)
    card.cmb_balance_mode.model().item(0).setText(
        "Auto" if hw_wb else "Auto (unavailable)"
    )
    card.cmb_balance_mode.setToolTip(
        "" if hw_wb else "Hardware auto white balance is not supported"
    )
    card.btn_focus_auto.setEnabled(hw_focus)
    card.btn_focus_auto.setToolTip(
        "" if hw_focus else "Hardware auto focus is not supported"
    )

    if s.focus_mode == "manual":
        card.btn_focus_manual.setChecked(True)
    elif s.focus_target == "face":
        card.btn_focus_face.setChecked(True)
    else:
        card.btn_focus_auto.setChecked(True)

    for i in range(card.cmb_focus_target.count()):
        if card.cmb_focus_target.itemData(i) == s.focus_target:
            card.cmb_focus_target.setCurrentIndex(i)
            break
    card.focus_target_widget.setVisible(
        s.focus_mode == "software_auto"
        and manual_support.get("focus", True)
        and face_detection_available
    )

    card.bright_widget.set_value(s.brightness)
    card.contrast_widget.set_value(int(round(s.contrast * 100)))
    card.sat_widget.set_value(int(round(s.saturation * 100)))
    card.sharp_widget.set_value(int(round(s.sharpness * 100)))
    card.zoom_pan_x_widget.set_value(int(round(s.zoom_x * 100)))
    card.zoom_pan_y_widget.set_value(int(round(s.zoom_y * 100)))

    if s.grayscale:
        card.preset_buttons["mono"].setChecked(True)
    elif card._active_preset in card.preset_buttons:
        card.preset_buttons[card._active_preset].setChecked(True)
    else:
        card.preset_buttons["neutral"].setChecked(True)

    for position, btn in card.anchor_buttons.items():
        btn.setChecked(position == s.overlay_position)
    card.lbl_anchor_name.setText(
        ANCHOR_LABELS.get(s.overlay_position, s.overlay_position)
    )
    card.opacity_widget.set_value(int(getattr(s, "overlay_opacity", 80)))
    card._top_updating = False
