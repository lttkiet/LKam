"""Connect phone card: ADB USB tunnel + discovered Wi-Fi phones."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtWidgets import (
    QHBoxLayout,
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .widgets import card_frame

AdbConnect = Callable[[], None]
AdbRefresh = Callable[[], None]
ConfirmWifi = Callable[[str], None]


class ConnectCard(QFrame):
    """``Connect Phone`` card: ADB USB reverse tunnel and Wi-Fi phone invites."""

    def __init__(
        self,
        on_adb_connect: AdbConnect,
        on_adb_refresh: AdbRefresh,
        on_confirm_wifi: ConfirmWifi,
    ) -> None:
        super().__init__()
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        title = QLabel("Connect Phone")
        title.setObjectName("SectionTitle")
        lay.addWidget(title)

        adb_row = QHBoxLayout()
        self.btn_adb_connect = QPushButton("Connect USB")
        self.btn_adb_connect.clicked.connect(on_adb_connect)
        self.btn_adb_refresh = QPushButton("Refresh")
        self.btn_adb_refresh.clicked.connect(on_adb_refresh)
        adb_row.addWidget(self.btn_adb_connect)
        adb_row.addWidget(self.btn_adb_refresh)
        lay.addLayout(adb_row)

        self.lbl_adb_devices = QLabel("Checking ADB devices...")
        self.lbl_adb_devices.setObjectName("Muted")
        self.lbl_adb_devices.setWordWrap(True)
        lay.addWidget(self.lbl_adb_devices)

        self.wifi_phones_box = QVBoxLayout()
        lay.addLayout(self.wifi_phones_box)

    # -- data helpers ------------------------------------------------------

    def set_adb_devices_text(self, text: str) -> None:
        self.lbl_adb_devices.setText(text)

    def set_connect_enabled(self, enabled: bool) -> None:
        self.btn_adb_connect.setEnabled(enabled)

    def set_wifi_phones(
        self,
        phones: list[dict],
        on_confirm: ConfirmWifi,
        current_ips: list[str],
    ) -> list[str]:
        """Rebuild the discovered-Wi-Fi-phone rows; return the new ip list."""
        ips = [f"{p['ip']}:{p.get('approved')}" for p in phones]
        if ips == current_ips:
            return current_ips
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
            btn.clicked.connect(lambda _=False, target=ip_val: on_confirm(target))
            row_l.addWidget(btn)
            self.wifi_phones_box.addWidget(row_w)
        return ips
