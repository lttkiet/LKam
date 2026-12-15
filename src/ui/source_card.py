"""Video source card: phone / local camera / custom source selection."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from .widgets import card_frame

SourceChanged = Callable[[int], None]
Refresh = Callable[[], None]
CustomEdited = Callable[[], None]


class SourceCard(QFrame):
    """``Video Source`` card: choose Phone, a local camera, or a custom URL."""

    def __init__(
        self,
        on_source_changed: SourceChanged,
        on_refresh: Refresh,
        on_custom_edited: CustomEdited,
    ) -> None:
        super().__init__()
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        title = QLabel("Video Source")
        title.setObjectName("SectionTitle")
        lay.addWidget(title)

        row = QHBoxLayout()
        self.cmb_source = QComboBox()
        self.cmb_source.addItem("Phone (Android app)", {"type": "phone"})
        self.cmb_source.addItem("Custom camera / URL", {"type": "custom"})
        self.cmb_source.currentIndexChanged.connect(on_source_changed)
        self.btn_source_refresh = QPushButton("Refresh")
        self.btn_source_refresh.clicked.connect(on_refresh)
        row.addWidget(self.cmb_source, stretch=1)
        row.addWidget(self.btn_source_refresh)
        lay.addLayout(row)

        self.txt_custom_source = QLineEdit()
        self.txt_custom_source.setPlaceholderText("Camera index, device path, or URL")
        self.txt_custom_source.editingFinished.connect(on_custom_edited)
        self.txt_custom_source.setVisible(False)
        self.txt_custom_source.setEnabled(False)
        lay.addWidget(self.txt_custom_source)

        self.lbl_source_info = QLabel("")
        self.lbl_source_info.setObjectName("Muted")
        self.lbl_source_info.setWordWrap(True)
        self.lbl_source_info.hide()
        lay.addWidget(self.lbl_source_info)

    # -- data helpers ------------------------------------------------------

    def set_items(self, items: list[tuple[str, dict]]) -> None:
        """Replace the combo contents with ``[(label, data), ...]``."""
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
            self.lbl_source_info.setStyleSheet("color: #fca5a5;" if error else "")
            self.lbl_source_info.setText(text)
            self.lbl_source_info.setVisible(True)
        else:
            self.lbl_source_info.setStyleSheet("")
            self.lbl_source_info.setText("")
            self.lbl_source_info.setVisible(False)

    def custom_text(self) -> str:
        return self.txt_custom_source.text().strip()
