"""Video source picker for the Sources panel."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from .widgets import Icon, IconCombo, IconButton, inner_card, section_label

SourceChanged = Callable[[int], None]
Refresh = Callable[[], None]
CustomEdited = Callable[[], None]


class SourceCard(QFrame):
    """Choose Phone, a local camera, or a custom URL/device."""

    def __init__(
        self,
        on_source_changed: SourceChanged,
        on_refresh: Refresh,
        on_custom_edited: CustomEdited,
    ) -> None:
        super().__init__()
        self.setObjectName("Card")
        self.setStyleSheet("QFrame#Card { background: transparent; border: none; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 8)
        lay.setSpacing(10)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(section_label("SOURCE"))
        title_row.addStretch()
        self.btn_source_refresh = IconButton("refresh", 24, 14, "#aab4c4")
        self.btn_source_refresh.setToolTip("Refresh cameras")
        self.btn_source_refresh.clicked.connect(on_refresh)
        title_row.addWidget(self.btn_source_refresh)
        lay.addLayout(title_row)

        self.cmb_source = IconCombo()
        self.cmb_source.addItem("Phone (Android app)", {"type": "phone"})
        self.cmb_source.addItem("Custom camera / URL", {"type": "custom"})
        self.cmb_source.currentIndexChanged.connect(on_source_changed)
        lay.addWidget(self.cmb_source)

        self.txt_custom_source = QLineEdit()
        self.txt_custom_source.setPlaceholderText("Camera index, device path, or URL")
        self.txt_custom_source.editingFinished.connect(on_custom_edited)
        self.txt_custom_source.setVisible(False)
        self.txt_custom_source.setEnabled(False)
        lay.addWidget(self.txt_custom_source)

        self.lbl_source_info = QLabel("")
        self.lbl_source_info.setObjectName("Hint")
        self.lbl_source_info.setWordWrap(True)
        self.lbl_source_info.hide()
        lay.addWidget(self.lbl_source_info)

    def set_items(self, items: list[tuple[str, dict]]) -> None:
        self.cmb_source.clear()
        for label, data in items:
            self.cmb_source.addItem(label, data)

    def set_current_index(self, index: int) -> None:
        self.cmb_source.setCurrentIndex(index)

    def selected_source(self) -> dict:
        data = self.cmb_source.currentData()
        if isinstance(data, dict):
            return data
        return {"type": "phone"}

    def set_custom_enabled(self, is_custom: bool) -> None:
        self.txt_custom_source.setVisible(is_custom)
        self.txt_custom_source.setEnabled(is_custom)

    def set_source_info(self, text: str = "", error: bool = False) -> None:
        if text:
            self.lbl_source_info.setStyleSheet(
                "color: #ffb3ba;" if error else "color: #aab4c4;"
            )
            self.lbl_source_info.setText(text)
            self.lbl_source_info.setVisible(True)
        else:
            self.lbl_source_info.setStyleSheet("")
            self.lbl_source_info.setText("")
            self.lbl_source_info.setVisible(False)

    def custom_text(self) -> str:
        return self.txt_custom_source.text().strip()
