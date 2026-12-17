"""Technical telemetry panel for the Telemetry view."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from .widgets import section_label


class TechCard(QFrame):
    """Transport/codec/telemetry text shown in the right rail."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Card")
        self.setStyleSheet("QFrame#Card { background: transparent; border: none; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)
        lay.addWidget(section_label("STREAM TELEMETRY"))
        self.lbl_tech = QLabel("Waiting for telemetry...")
        self.lbl_tech.setObjectName("MonoBox")
        self.lbl_tech.setWordWrap(False)
        self.lbl_tech.setTextInteractionFlags(self.lbl_tech.textInteractionFlags())
        lay.addWidget(self.lbl_tech)
        self.lbl_tech.setStyleSheet(
            "QLabel#MonoBox { background-color: #161a23; border: 1px solid #262c3a;"
            " border-radius: 9px; padding: 12px; color: #aab4c4; font-size: 10px;"
            " font-family: 'Cascadia Mono', Consolas, monospace; }"
        )

    def set_text(self, text: str) -> None:
        self.lbl_tech.setText(text)
