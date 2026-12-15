"""Camera & image controls card."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import RESOLUTION_PRESETS, StreamSettings
from .widgets import add_slider, card_frame

ApplyPatch = Callable[[dict], None]
GetSettings = Callable[[], StreamSettings]

# Shared reset patch so the "Reset Image" button applies the same defaults.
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
}


class ControlsCard(QFrame):
    """``Camera & Image Controls`` card.

    User actions call ``on_apply_patch`` with a settings patch. The card is
    kept in sync with the settings model via :func:`sync_from_settings`, which
    the window calls whenever settings change (it passes a ``syncing`` guard so
    slider callbacks are suppressed while the UI is being refreshed).
    """

    def __init__(
        self,
        get_settings: GetSettings,
        on_apply_patch: ApplyPatch,
    ) -> None:
        super().__init__()
        self.setObjectName("Card")
        self.get_settings = get_settings
        self.on_apply_patch = on_apply_patch
        self._window_syncing = lambda: False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        title = QLabel("Camera & Image Controls")
        title.setObjectName("SectionTitle")
        lay.addWidget(title)

        # --- Resolution ---
        row_res = QHBoxLayout()
        row_res.addWidget(QLabel("Resolution"))
        self.cmb_res = QComboBox()
        for key, (w, h) in RESOLUTION_PRESETS.items():
            self.cmb_res.addItem(f"{key} ({w}x{h})", (w, h))
        self.cmb_res.currentIndexChanged.connect(self._on_res_changed)
        row_res.addWidget(self.cmb_res)
        lay.addLayout(row_res)

        # --- Frame rate ---
        row_fps = QHBoxLayout()
        row_fps.addWidget(QLabel("Frame Rate"))
        self.cmb_fps = QComboBox()
        for f in (15, 24, 30, 60):
            self.cmb_fps.addItem(f"{f} FPS", f)
        self.cmb_fps.currentIndexChanged.connect(self._on_fps_changed)
        row_fps.addWidget(self.cmb_fps)
        lay.addLayout(row_fps)

        # --- Framing ---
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

        # --- Phone camera & torch ---
        self.phone_controls = QWidget()
        row_cam = QGridLayout(self.phone_controls)
        row_cam.setContentsMargins(0, 0, 0, 0)
        self.btn_back = QPushButton("Back")
        self.btn_back.setCheckable(True)
        self.btn_front = QPushButton("Front")
        self.btn_front.setCheckable(True)
        self.btn_torch = QPushButton("Torch")
        self.btn_torch.setCheckable(True)
        self.btn_back.clicked.connect(self._on_back)
        self.btn_front.clicked.connect(self._on_front)
        self.btn_torch.clicked.connect(self._on_torch)
        row_cam.addWidget(self.btn_back, 0, 0)
        row_cam.addWidget(self.btn_front, 0, 1)
        row_cam.addWidget(self.btn_torch, 1, 0, 1, 2)
        lay.addWidget(self.phone_controls)

        # --- Per-feature camera/image control modes ---
        self.cmb_exposure_mode = self._add_feature_mode(
            lay, "Exposure", "exposure_mode", "exposure"
        )
        (
            self.sld_exposure_value,
            self.lbl_exposure_value,
        ) = self._add_slider_row(
            lay,
            "Exposure Level",
            0,
            100,
            50,
            lambda v: self._patch({"exposure_value": v}),
        )
        self.cmb_balance_mode = self._add_feature_mode(
            lay, "Balance", "balance_mode", "balance"
        )
        (
            self.sld_balance_temp,
            self.lbl_balance_temp,
        ) = self._add_slider_row(
            lay,
            "Temperature",
            2000,
            10000,
            5000,
            lambda v: self._patch({"balance_temperature": v}),
            fmt=lambda v: f"{v}K",
        )
        self.sld_balance_temp.setSingleStep(100)
        self.sld_balance_temp.setPageStep(500)
        self.cmb_focus_mode = self._add_feature_mode(
            lay, "Focus", "focus_mode", "focus"
        )
        (
            self.sld_focus_value,
            self.lbl_focus_value,
        ) = self._add_slider_row(
            lay,
            "Focus Level",
            0,
            100,
            50,
            lambda v: self._patch({"focus_value": v}),
        )
        self.focus_target_widget = QWidget()
        row_target = QHBoxLayout(self.focus_target_widget)
        row_target.setContentsMargins(0, 0, 0, 0)
        row_target.addWidget(QLabel("Focus Target"))
        self.cmb_focus_target = QComboBox()
        for label, value in (("Closest Face", "face"), ("Center", "center")):
            self.cmb_focus_target.addItem(label, value)
        self.cmb_focus_target.currentIndexChanged.connect(self._on_focus_target_changed)
        row_target.addWidget(self.cmb_focus_target, stretch=1)
        lay.addWidget(self.focus_target_widget)

        # --- Transform ---
        row_tr = QGridLayout()
        self.btn_flip_h = QPushButton("Flip H")
        self.btn_flip_h.setCheckable(True)
        self.btn_flip_v = QPushButton("Flip V")
        self.btn_flip_v.setCheckable(True)
        self.btn_rotate = QPushButton("Rotate 0°")
        self.btn_flip_h.clicked.connect(self._on_flip_h)
        self.btn_flip_v.clicked.connect(self._on_flip_v)
        self.btn_rotate.clicked.connect(self._on_rotate)
        row_tr.addWidget(self.btn_flip_h, 0, 0)
        row_tr.addWidget(self.btn_flip_v, 0, 1)
        row_tr.addWidget(self.btn_rotate, 1, 0, 1, 2)
        lay.addLayout(row_tr)

        # --- Sliders ---
        self.sld_bright, self.lbl_bright = self._add_slider_row(
            lay,
            "Brightness",
            -100,
            100,
            0,
            lambda v: self._patch({"brightness": v}),
        )
        self.sld_contrast, self.lbl_contrast = self._add_slider_row(
            lay,
            "Contrast",
            50,
            200,
            100,
            lambda v: self._patch({"contrast": v / 100.0}),
            fmt=lambda v: f"{v / 100:.2f}x",
        )
        self.sld_sat, self.lbl_sat = self._add_slider_row(
            lay,
            "Saturation",
            0,
            200,
            100,
            lambda v: self._patch({"saturation": v / 100.0}),
            fmt=lambda v: f"{v / 100:.2f}x",
        )
        self.sld_zoom, self.lbl_zoom = self._add_slider_row(
            lay,
            "Digital Zoom",
            10,
            30,
            10,
            lambda v: self._patch({"zoom": v / 10.0}),
            fmt=lambda v: f"{v / 10:.1f}x",
        )
        self.sld_zx, self.lbl_zx = self._add_slider_row(
            lay,
            "Zoom Pan X",
            0,
            100,
            50,
            lambda v: self._patch({"zoom_x": v / 100.0}),
            fmt=lambda v: f"{v}%",
        )
        self.sld_zy, self.lbl_zy = self._add_slider_row(
            lay,
            "Zoom Pan Y",
            0,
            100,
            50,
            lambda v: self._patch({"zoom_y": v / 100.0}),
            fmt=lambda v: f"{v}%",
        )
        self.sld_sharp, self.lbl_sharp = self._add_slider_row(
            lay,
            "Sharpness",
            0,
            20,
            0,
            lambda v: self._patch({"sharpness": v / 10.0}),
            fmt=lambda v: f"{v / 10:.1f}",
        )

        # --- Effects & overlay ---
        row_fx = QHBoxLayout()
        self.btn_gray = QPushButton("Grayscale")
        self.btn_gray.setCheckable(True)
        self.btn_gray.clicked.connect(self._on_gray)
        row_fx.addWidget(self.btn_gray)
        lay.addLayout(row_fx)

        row_overlay = QHBoxLayout()
        row_overlay.addWidget(QLabel("Overlay"))
        self.txt_overlay = QLineEdit()
        self.txt_overlay.setPlaceholderText("Overlay text ({time})")
        self.txt_overlay.textChanged.connect(lambda t: self._patch({"overlay_text": t}))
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
        btn_reset.clicked.connect(lambda: self._patch(dict(RESET_PATCH)))
        lay.addWidget(btn_reset)

    # -- internal helpers --------------------------------------------------

    def _patch(self, patch: dict) -> None:
        self.on_apply_patch(patch)

    def _add_feature_mode(
        self,
        parent_layout: QVBoxLayout,
        title: str,
        mode_key: str,
        feature_key: str,
    ) -> QComboBox:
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
            lambda _idx=0, k=mode_key, c=combo: self._patch({k: c.currentData()})
        )
        row_mode.addWidget(combo, stretch=1)
        parent_layout.addLayout(row_mode)
        setattr(self, f"cmb_{feature_key}_mode", combo)
        return combo

    def _add_slider_row(
        self,
        parent_layout: QVBoxLayout,
        name: str,
        lo: int,
        hi: int,
        val: int,
        on_change: Callable[[int], None],
        fmt: Callable[[int], str] | None = None,
    ) -> tuple[Any, QLabel]:
        from .widgets import add_slider

        return add_slider(
            parent_layout,
            name,
            lo,
            hi,
            val,
            lambda v: self._guard_sync(on_change, v),
            fmt=fmt,
            is_syncing=lambda: self._syncing(),
        )

    def _syncing(self) -> bool:
        return getattr(self, "_window_syncing", lambda: False)()

    def _guard_sync(self, on_change: Callable[[int], None], v: int) -> None:
        if not self._syncing():
            on_change(v)

    # -- user action handlers ----------------------------------------------

    def _on_res_changed(self) -> None:
        data = self.cmb_res.currentData()
        if data:
            self._patch({"width": data[0], "height": data[1]})

    def _on_fps_changed(self) -> None:
        fps = self.cmb_fps.currentData()
        if fps:
            self._patch({"fps": int(fps)})

    def _on_framing_changed(self) -> None:
        data = self.cmb_framing.currentData()
        if data:
            self._patch({"framing": data})

    def _on_back(self) -> None:
        self._patch({"facing": "environment"})

    def _on_front(self) -> None:
        self._patch({"facing": "user"})

    def _on_torch(self) -> None:
        self._patch({"torch": not self.get_settings().torch})

    def _on_focus_target_changed(self, _index: int = 0) -> None:
        value = self.cmb_focus_target.currentData()
        if isinstance(value, str):
            self._patch({"focus_target": value})

    def _on_flip_h(self) -> None:
        self._patch({"flip_h": not self.get_settings().flip_h})

    def _on_flip_v(self) -> None:
        self._patch({"flip_v": not self.get_settings().flip_v})

    def _on_rotate(self) -> None:
        self._patch({"rotation": (self.get_settings().rotation + 90) % 360})

    def _on_gray(self) -> None:
        self._patch({"grayscale": not self.get_settings().grayscale})

    def _on_overlay_pos_changed(self) -> None:
        data = self.cmb_overlay_pos.currentData()
        if data:
            self._patch({"overlay_position": data})


def sync_from_settings(
    card: ControlsCard,
    settings: StreamSettings,
    auto_support: dict,
    manual_support: dict,
    face_detection_available: bool,
    window_syncing: Callable[[], bool],
) -> None:
    """Refresh every control widget from ``settings``.

    ``window_syncing`` is the window's sync guard; the card stores it so slider
    callbacks are suppressed while the UI is being refreshed.
    """
    card._window_syncing = window_syncing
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
    for i in range(card.cmb_overlay_pos.count()):
        if card.cmb_overlay_pos.itemData(i) == s.overlay_position:
            card.cmb_overlay_pos.setCurrentIndex(i)
            break
    if card.txt_overlay.text() != s.overlay_text:
        card.txt_overlay.setText(s.overlay_text)

    card.btn_back.setChecked(s.facing == "environment")
    card.btn_front.setChecked(s.facing == "user")
    card.btn_torch.setChecked(s.torch)

    feature_widgets = (
        (
            "exposure",
            card.cmb_exposure_mode,
            card.sld_exposure_value,
            card.lbl_exposure_value,
            s.exposure_mode,
            auto_support.get("auto_exposure", True),
            manual_support.get("exposure", True),
        ),
        (
            "balance",
            card.cmb_balance_mode,
            card.sld_balance_temp,
            card.lbl_balance_temp,
            s.balance_mode,
            auto_support.get("auto_white_balance", True),
            manual_support.get("balance", True),
        ),
        (
            "focus",
            card.cmb_focus_mode,
            card.sld_focus_value,
            card.lbl_focus_value,
            s.focus_mode,
            auto_support.get("auto_focus", True),
            manual_support.get("focus", True),
        ),
    )
    for key, combo, slider, label, mode, hw_auto, manual_ok in feature_widgets:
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
            item.setEnabled(hw_auto)
            item.setText("Hardware Auto" if hw_auto else "Hardware Auto (unavailable)")
        combo.setToolTip(
            "" if hw_auto else "Hardware Auto is not supported by this camera"
        )
        slider.setToolTip(
            ""
            if manual_ok
            else "Hardware manual control unavailable; applied in software"
        )

    card.sld_balance_temp.setValue(s.balance_temperature)
    card.sld_exposure_value.setValue(s.exposure_value)
    card.sld_focus_value.setValue(s.focus_value)
    for i in range(card.cmb_focus_target.count()):
        if card.cmb_focus_target.itemData(i) == s.focus_target:
            card.cmb_focus_target.setCurrentIndex(i)
            break
    card.focus_target_widget.setVisible(
        s.focus_mode == "software_auto"
        and manual_support.get("focus", True)
        and face_detection_available
    )
    card.btn_flip_h.setChecked(s.flip_h)
    card.btn_flip_v.setChecked(s.flip_v)
    card.btn_rotate.setText(f"Rotate {s.rotation}°")
    card.btn_gray.setChecked(s.grayscale)

    card.sld_bright.setValue(s.brightness)
    card.sld_contrast.setValue(int(round(s.contrast * 100)))
    card.sld_sat.setValue(int(round(s.saturation * 100)))
    card.sld_zoom.setValue(int(round(s.zoom * 10)))
    card.sld_zx.setValue(int(round(s.zoom_x * 100)))
    card.sld_zy.setValue(int(round(s.zoom_y * 100)))
    card.sld_sharp.setValue(int(round(s.sharpness * 10)))
