"""Technical details card."""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from .widgets import card_frame


class TechCard(QFrame):
    """``Technical Details`` card showing transport/codec/telemetry text."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(6)
        title = QLabel("Technical Details")
        title.setObjectName("SectionTitle")
        lay.addWidget(title)
        self.lbl_tech = QLabel("Waiting for telemetry...")
        self.lbl_tech.setObjectName("MonoBox")
        self.lbl_tech.setWordWrap(True)
        self.lbl_tech.setFont(QFont("monospace", 10))
        lay.addWidget(self.lbl_tech)

    def set_text(self, text: str) -> None:
        self.lbl_tech.setText(text)
