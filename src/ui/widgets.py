"""Shared UI builder helpers used by the main window."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSlider, QVBoxLayout


def card_frame() -> QFrame:
    """Create a styled card frame (object name ``Card``)."""
    frame = QFrame()
    frame.setObjectName("Card")
    return frame


def add_slider(
    parent_layout: QVBoxLayout,
    name: str,
    lo: int,
    hi: int,
    val: int,
    on_change: Any,
    fmt: Any = None,
    is_syncing: Callable[[], bool] = lambda: False,
) -> tuple[QSlider, QLabel]:
    """Add a labeled slider row to ``parent_layout`` and return ``(slider, label)``.

    ``is_syncing`` lets the caller suppress change callbacks while the UI is
    being refreshed from settings (mirrors ``MainWindow._syncing_ui``).
    """
    row = QHBoxLayout()
    lbl = QLabel(f"{name}: {fmt(val) if fmt else val}")
    lbl.setMinimumWidth(135)
    sld = QSlider(Qt.Horizontal)
    sld.setRange(lo, hi)
    sld.setValue(val)

    def handle(v: int) -> None:
        lbl.setText(f"{name}: {fmt(v) if fmt else v}")
        if not is_syncing():
            on_change(v)

    sld.valueChanged.connect(handle)
    row.addWidget(lbl)
    row.addWidget(sld, stretch=1)
    parent_layout.addLayout(row)
    return sld, lbl
