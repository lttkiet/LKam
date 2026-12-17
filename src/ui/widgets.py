"""Shared UI widgets and builder helpers for the LKam desktop UI."""

from __future__ import annotations

import math
from typing import Any, Callable

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .styles import (
    ACCENT,
    BG,
    BORDER,
    BORDER_STRONG,
    INNER_BG,
    INNER_BG_HOVER,
    TEXT,
    TEXT_MUTED,
)


class Icon(QWidget):
    """Small painted line icon, scales cleanly on every platform."""

    def __init__(
        self,
        name: str,
        size: int = 16,
        color: str = TEXT_MUTED,
        stroke: float = 1.4,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.name = name
        self.color = color
        self.stroke = stroke
        self._size = size
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_color(self, color: str) -> None:
        if color != self.color:
            self.color = color
            self.update()

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        scale = self._size / 16.0
        painter.scale(scale, scale)
        pen = QPen(QColor(self.color))
        pen.setWidthF(self.stroke)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        self._draw(painter, self.name)
        painter.end()

    def _draw(self, p: QPainter, name: str) -> None:
        if name in ("logo", "video"):
            p.drawRoundedRect(QRectF(1.5, 4.2, 9.0, 7.6), 1.6, 1.6)
            p.drawPolygon(
                QPolygonF(
                    [
                        QPointF(11.2, 7.2),
                        QPointF(14.5, 5.2),
                        QPointF(14.5, 10.8),
                        QPointF(11.2, 8.8),
                    ]
                )
            )
        elif name == "folder":
            path = QPainterPath()
            path.moveTo(1.5, 4.0)
            path.lineTo(6.0, 4.0)
            path.lineTo(7.5, 5.5)
            path.lineTo(14.5, 5.5)
            path.lineTo(14.5, 12.0)
            path.lineTo(1.5, 12.0)
            path.closeSubpath()
            p.drawPath(path)
        elif name == "sliders":
            for y, knob_x in ((4.2, 5.2), (8.0, 10.4), (11.8, 6.5)):
                p.drawLine(QPointF(1.8, y), QPointF(14.2, y))
                p.setBrush(QColor(BG))
                p.drawEllipse(QPointF(knob_x, y), 1.6, 1.6)
                p.setBrush(Qt.NoBrush)
        elif name == "layers":
            p.drawPolygon(
                QPolygonF(
                    [QPointF(8, 2), QPointF(14, 5.2), QPointF(8, 8.4), QPointF(2, 5.2)]
                )
            )
            p.drawPolyline(
                QPolygonF([QPointF(2.4, 8.0), QPointF(8, 11.0), QPointF(13.6, 8.0)])
            )
            p.drawPolyline(
                QPolygonF([QPointF(2.4, 10.6), QPointF(8, 13.6), QPointF(13.6, 10.6)])
            )
        elif name == "cpu":
            p.drawRoundedRect(QRectF(4.0, 4.0, 8.0, 8.0), 1.4, 1.4)
            p.drawRect(QRectF(6.2, 6.2, 3.6, 3.6))
            for v in (6.0, 8.0, 10.0):
                p.drawLine(QPointF(v, 1.6), QPointF(v, 4.0))
                p.drawLine(QPointF(v, 12.0), QPointF(v, 14.4))
                p.drawLine(QPointF(1.6, v), QPointF(4.0, v))
                p.drawLine(QPointF(12.0, v), QPointF(14.4, v))
        elif name == "phone":
            p.drawRoundedRect(QRectF(4.6, 1.4, 6.8, 13.2), 1.5, 1.5)
            p.drawPoint(QPointF(8.0, 12.6))
        elif name == "camera":
            p.drawRoundedRect(QRectF(1.5, 4.6, 13.0, 9.0), 1.5, 1.5)
            p.drawEllipse(QPointF(8.0, 9.1), 2.3, 2.3)
            p.drawLine(QPointF(5.0, 4.6), QPointF(6.0, 2.8))
            p.drawLine(QPointF(6.0, 2.8), QPointF(10.0, 2.8))
            p.drawLine(QPointF(10.0, 2.8), QPointF(11.0, 4.6))
        elif name == "settings":
            p.drawEllipse(QPointF(8.0, 8.0), 2.4, 2.4)
            p.drawEllipse(QPointF(8.0, 8.0), 4.8, 4.8)
            for i in range(8):
                angle = math.radians(i * 45)
                p.drawLine(
                    QPointF(8 + 5.4 * math.cos(angle), 8 + 5.4 * math.sin(angle)),
                    QPointF(8 + 6.9 * math.cos(angle), 8 + 6.9 * math.sin(angle)),
                )
        elif name == "help":
            p.drawEllipse(QRectF(1.8, 1.8, 12.4, 12.4))
            p.drawArc(QRectF(5.7, 4.6, 4.6, 4.2), 200 * 16, 280 * 16)
            p.drawLine(QPointF(8.0, 9.4), QPointF(8.0, 10.4))
            p.drawPoint(QPointF(8.0, 12.0))
        elif name == "refresh":
            p.drawArc(QRectF(2.6, 2.6, 10.8, 10.8), 35 * 16, 290 * 16)
            p.drawPolyline(
                QPolygonF([QPointF(11.4, 2.0), QPointF(13.4, 4.4), QPointF(10.3, 5.1)])
            )
        elif name == "sun":
            p.drawEllipse(QPointF(8.0, 8.0), 2.7, 2.7)
            for i in range(8):
                angle = math.radians(i * 45)
                p.drawLine(
                    QPointF(8 + 4.5 * math.cos(angle), 8 + 4.5 * math.sin(angle)),
                    QPointF(8 + 6.5 * math.cos(angle), 8 + 6.5 * math.sin(angle)),
                )
        elif name == "droplet":
            path = QPainterPath()
            path.moveTo(8.0, 1.8)
            path.cubicTo(7.0, 4.2, 4.0, 6.6, 4.0, 9.6)
            path.cubicTo(4.0, 12.0, 5.8, 13.8, 8.0, 13.8)
            path.cubicTo(10.2, 13.8, 12.0, 12.0, 12.0, 9.6)
            path.cubicTo(12.0, 6.6, 9.0, 4.2, 8.0, 1.8)
            p.drawPath(path)
        elif name == "maximize":
            p.drawPolyline(
                QPolygonF([QPointF(2.2, 5.5), QPointF(2.2, 2.2), QPointF(5.5, 2.2)])
            )
            p.drawPolyline(
                QPolygonF([QPointF(10.5, 2.2), QPointF(13.8, 2.2), QPointF(13.8, 5.5)])
            )
            p.drawPolyline(
                QPolygonF(
                    [QPointF(13.8, 10.5), QPointF(13.8, 13.8), QPointF(10.5, 13.8)]
                )
            )
            p.drawPolyline(
                QPolygonF([QPointF(5.5, 13.8), QPointF(2.2, 13.8), QPointF(2.2, 10.5)])
            )
        elif name == "flip":
            p.drawLine(QPointF(8.0, 1.8), QPointF(8.0, 14.2))
            p.drawPolyline(
                QPolygonF([QPointF(5.2, 4.0), QPointF(2.0, 8.0), QPointF(5.2, 12.0)])
            )
            p.drawPolyline(
                QPolygonF([QPointF(10.8, 4.0), QPointF(14.0, 8.0), QPointF(10.8, 12.0)])
            )
        elif name == "rotate":
            p.drawArc(QRectF(2.5, 2.5, 11.0, 11.0), 50 * 16, 290 * 16)
            p.drawPolyline(
                QPolygonF([QPointF(10.0, 1.6), QPointF(13.2, 3.2), QPointF(11.3, 6.0)])
            )
        elif name == "chevron-down":
            p.drawPolyline(
                QPolygonF([QPointF(4.0, 6.2), QPointF(8.0, 10.2), QPointF(12.0, 6.2)])
            )
        elif name == "chevron-right":
            p.drawPolyline(
                QPolygonF([QPointF(6.2, 4.0), QPointF(10.2, 8.0), QPointF(6.2, 12.0)])
            )
        elif name == "chevron-left":
            p.drawPolyline(
                QPolygonF([QPointF(9.8, 4.0), QPointF(5.8, 8.0), QPointF(9.8, 12.0)])
            )
        elif name == "save":
            p.drawLine(QPointF(8.0, 2.0), QPointF(8.0, 9.6))
            p.drawPolyline(
                QPolygonF([QPointF(5.0, 6.8), QPointF(8.0, 9.8), QPointF(11.0, 6.8)])
            )
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(2.0, 10.0),
                        QPointF(2.0, 13.8),
                        QPointF(14.0, 13.8),
                        QPointF(14.0, 10.0),
                    ]
                )
            )
        elif name == "stop":
            p.drawRoundedRect(QRectF(3.4, 3.4, 9.2, 9.2), 1.2, 1.2)
        elif name == "record":
            p.setBrush(QColor(self.color))
            p.drawEllipse(QPointF(8.0, 8.0), 3.2, 3.2)
            p.setBrush(Qt.NoBrush)
        elif name == "more":
            for x in (3.5, 8.0, 12.5):
                p.drawEllipse(QPointF(x, 8.0), 1.0, 1.0)
        elif name == "info":
            p.drawEllipse(QRectF(1.8, 1.8, 12.4, 12.4))
            p.drawLine(QPointF(8.0, 7.0), QPointF(8.0, 11.4))
            p.drawPoint(QPointF(8.0, 4.8))
        elif name == "grid":
            p.drawRect(QRectF(2.2, 2.2, 11.6, 11.6))
            p.drawLine(QPointF(8.0, 2.2), QPointF(8.0, 13.8))
            p.drawLine(QPointF(2.2, 8.0), QPointF(13.8, 8.0))
        elif name == "check":
            p.drawPolyline(
                QPolygonF([QPointF(2.8, 8.4), QPointF(6.4, 11.8), QPointF(13.2, 4.6)])
            )
        elif name == "warning":
            p.drawPolygon(
                QPolygonF([QPointF(8.0, 2.0), QPointF(14.4, 13.2), QPointF(1.6, 13.2)])
            )
            p.drawLine(QPointF(8.0, 5.8), QPointF(8.0, 9.8))
            p.drawPoint(QPointF(8.0, 11.5))
        elif name == "monitor":
            p.drawRoundedRect(QRectF(1.5, 2.4, 13.0, 8.8), 1.2, 1.2)
            p.drawLine(QPointF(8.0, 11.2), QPointF(8.0, 13.6))
            p.drawLine(QPointF(5.0, 13.6), QPointF(11.0, 13.6))
        elif name == "mic":
            p.drawRoundedRect(QRectF(5.5, 1.5, 5.0, 8.2), 2.5, 2.5)
            p.drawArc(QRectF(3.0, 5.5, 10.0, 6.0), 180 * 16, 180 * 16)
            p.drawLine(QPointF(8.0, 11.5), QPointF(8.0, 14.0))
        elif name == "external":
            p.drawPolyline(
                QPolygonF([QPointF(6.5, 3.0), QPointF(13.0, 3.0), QPointF(13.0, 9.5)])
            )
            p.drawLine(QPointF(13.0, 3.0), QPointF(6.5, 9.5))
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(10.0, 11.0),
                        QPointF(4.0, 11.0),
                        QPointF(4.0, 3.0),
                        QPointF(6.0, 3.0),
                    ]
                )
            )
        elif name == "play":
            p.drawPolygon(
                QPolygonF([QPointF(5.0, 3.0), QPointF(13.0, 8.0), QPointF(5.0, 13.0)])
            )
        elif name == "pause":
            p.drawLine(QPointF(5.5, 3.2), QPointF(5.5, 12.8))
            p.drawLine(QPointF(10.5, 3.2), QPointF(10.5, 12.8))
        elif name == "wifi":
            for r in (3.0, 5.5, 8.0):
                p.drawArc(QRectF(8 - r, 9 - r * 0.6, r * 2, r * 1.4), 30 * 16, 120 * 16)
            p.drawPoint(QPointF(8.0, 11.6))
        elif name == "bluetooth":
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(8.0, 1.5),
                        QPointF(11.5, 4.8),
                        QPointF(8.0, 8.0),
                        QPointF(11.5, 11.2),
                        QPointF(8.0, 14.5),
                        QPointF(8.0, 1.5),
                        QPointF(4.5, 4.8),
                        QPointF(11.5, 11.2),
                    ]
                )
            )
            p.drawLine(QPointF(4.5, 11.2), QPointF(11.5, 4.8))
        elif name == "lock":
            p.drawRoundedRect(QRectF(3.2, 7.2, 9.6, 6.8), 1.5, 1.5)
            p.drawArc(QRectF(4.8, 2.2, 6.4, 8.0), 0, 180 * 16)
        elif name == "image":
            p.drawRoundedRect(QRectF(1.8, 2.6, 12.4, 10.8), 1.5, 1.5)
            p.drawEllipse(QPointF(5.4, 6.0), 1.2, 1.2)
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(2.8, 11.0),
                        QPointF(6.2, 7.8),
                        QPointF(9.0, 10.0),
                        QPointF(11.2, 8.4),
                        QPointF(13.4, 10.8),
                    ]
                )
            )
        elif name == "usb":
            p.drawLine(QPointF(8.0, 14.0), QPointF(8.0, 2.0))
            p.drawPolygon(
                QPolygonF([QPointF(8.0, 1.4), QPointF(10.0, 4.0), QPointF(6.0, 4.0)])
            )
            p.drawLine(QPointF(8.0, 10.5), QPointF(4.2, 8.4))
            p.drawLine(QPointF(8.0, 8.2), QPointF(11.8, 6.1))
            p.drawEllipse(QPointF(3.8, 8.2), 1.1, 1.1)
            p.drawRect(QRectF(11.0, 4.8, 2.2, 2.2))
            p.drawEllipse(QPointF(8.0, 13.2), 1.0, 1.0)
        elif name == "moon":
            path = QPainterPath()
            path.moveTo(11.6, 10.8)
            path.cubicTo(8.0, 11.8, 4.8, 8.6, 5.8, 5.0)
            path.cubicTo(6.2, 3.8, 7.0, 2.8, 8.0, 2.2)
            path.cubicTo(4.6, 2.4, 2.0, 5.2, 2.4, 8.6)
            path.cubicTo(2.8, 12.0, 6.2, 14.2, 9.4, 13.0)
            path.cubicTo(10.6, 12.6, 11.4, 11.8, 11.6, 10.8)
            p.drawPath(path)
        elif name == "link":
            p.drawEllipse(QRectF(1.8, 5.4, 6.4, 5.2))
            p.drawEllipse(QRectF(7.8, 5.4, 6.4, 5.2))
            p.drawLine(QPointF(5.2, 8.0), QPointF(10.8, 8.0))
        elif name == "close":
            p.drawLine(QPointF(3.8, 3.8), QPointF(12.2, 12.2))
            p.drawLine(QPointF(12.2, 3.8), QPointF(3.8, 12.2))
        else:
            p.drawEllipse(QPointF(8.0, 8.0), 4.0, 4.0)


class IconButton(QPushButton):
    """Square icon button with hover background."""

    def __init__(
        self,
        icon_name: str,
        size: int = 32,
        icon_size: int = 16,
        color: str = TEXT_MUTED,
        checkable: bool = False,
        object_name: str = "IconButton",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setFixedSize(size, size)
        self.setCheckable(checkable)
        self.setCursor(Qt.PointingHandCursor)
        self.setText("")
        self._icon = Icon(icon_name, icon_size, color, parent=self)
        self._icon.move((size - icon_size) // 2, (size - icon_size) // 2)
        self._color = color
        self._checked_color = ACCENT

    def set_color(self, color: str) -> None:
        self._color = color
        self._sync_color()

    def set_checked_color(self, color: str) -> None:
        self._checked_color = color

    def _sync_color(self) -> None:
        self._icon.set_color(self._checked_color if self.isChecked() else self._color)

    def setChecked(self, checked: bool) -> None:  # type: ignore[override]
        super().setChecked(checked)
        self._sync_color()

    def nextCheckState(self) -> None:
        super().nextCheckState()
        self._sync_color()


class ToggleSwitch(QAbstractButton):
    """Pill toggle switch (44x24 or compact 36x20)."""

    def __init__(
        self,
        checked: bool = False,
        compact: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._compact = compact
        if compact:
            self.setFixedSize(36, 20)
        else:
            self.setFixedSize(44, 24)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, _event: Any) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        radius = rect.height() / 2
        if self.isChecked():
            p.setBrush(QColor(ACCENT))
            p.setPen(QPen(QColor(ACCENT), 1.0))
        else:
            p.setBrush(QColor(INNER_BG_HOVER if self.underMouse() else "#1d2230"))
            p.setPen(QPen(QColor(BORDER_STRONG), 1.0))
        p.drawRoundedRect(rect, radius, radius)
        knob = self.height() - 6 if not self._compact else self.height() - 4
        if self._compact:
            knob = 16
        x = self.width() - knob - 3 if self.isChecked() else 3
        y = (self.height() - knob) / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BG if self.isChecked() else "#aab4c4"))
        p.drawEllipse(QRectF(x, y, knob, knob))
        p.end()


class IconCombo(QComboBox):
    """Combo box with a painted chevron and optional field styling."""

    def __init__(self, parent: QWidget | None = None, field: bool = False) -> None:
        super().__init__(parent)
        if field:
            self.setObjectName("FieldCombo")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(32)

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        color = QColor(TEXT_MUTED)
        pen = QPen(color, 1.3)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        x = self.width() - 16
        y = self.height() / 2 - 2
        p.drawPolyline(
            QPolygonF([QPointF(x - 4, y), QPointF(x, y + 4), QPointF(x + 4, y)])
        )
        p.end()


class PillLabel(QLabel):
    def __init__(
        self, text: str = "", variant: str = "PillIdle", parent: QWidget | None = None
    ) -> None:
        super().__init__(text, parent)
        self.setObjectName(variant)
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def set_variant(self, variant: str) -> None:
        if self.objectName() != variant:
            self.setObjectName(variant)
            self.setStyle(self.style())


class LabeledSlider(QWidget):
    """Label + value header with a horizontal slider underneath."""

    valueChanged = Signal(int)

    def __init__(
        self,
        name: str,
        lo: int,
        hi: int,
        val: int,
        fmt: Callable[[int], str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._fmt = fmt or (lambda v: str(v))
        self._syncing = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.name_label = QLabel(name)
        self.name_label.setObjectName("Body")
        self.value_label = QLabel(self._fmt(val))
        self.value_label.setObjectName("Value")
        self.value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top.addWidget(self.name_label)
        top.addStretch()
        top.addWidget(self.value_label)
        lay.addLayout(top)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(lo, hi)
        self.slider.setValue(val)
        self.slider.setFixedHeight(16)
        self.slider.setCursor(Qt.PointingHandCursor)
        self.slider.valueChanged.connect(self._on_value)
        lay.addWidget(self.slider)

    def _on_value(self, value: int) -> None:
        self.value_label.setText(self._fmt(value))
        if not self._syncing:
            self.valueChanged.emit(value)

    def set_value(self, value: int) -> None:
        self._syncing = True
        try:
            self.slider.setValue(value)
            self.value_label.setText(self._fmt(self.slider.value()))
        finally:
            self._syncing = False

    def set_range(self, lo: int, hi: int) -> None:
        self.slider.setRange(lo, hi)

    def value(self) -> int:
        return self.slider.value()

    def set_text(self, text: str) -> None:
        self.value_label.setText(text)


def card_frame() -> QFrame:
    frame = QFrame()
    frame.setObjectName("Card")
    return frame


def inner_card() -> QFrame:
    frame = QFrame()
    frame.setObjectName("InnerCard")
    return frame


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    return line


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
    """Add a compact slider block to ``parent_layout``; return ``(slider, value_label)``."""
    block = LabeledSlider(name, lo, hi, val, fmt)
    block.valueChanged.connect(lambda v: None if is_syncing() else on_change(v))
    parent_layout.addWidget(block)
    return block.slider, block.value_label


def section_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("SectionLabel")
    return label
