"""Video preview canvas with HUD, overlays, and pan/zoom interaction."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from ..config import StreamSettings


class PreviewLabel(QWidget):
    """Live preview widget for the video canvas."""

    pan_changed = Signal(float, float)
    zoom_changed = Signal(float)
    start_requested = Signal()
    snapshot_requested = Signal()
    record_requested = Signal()
    fullscreen_requested = Signal()

    def __init__(self, settings: StreamSettings) -> None:
        super().__init__()
        self.settings = settings
        self.setMinimumSize(320, 220)
        self.setMouseTracking(True)
        self._pixmap: Optional[QPixmap] = None
        self._dragging = False
        self._start_pos: QPointF | None = None
        self._start_zx = 0.5
        self._start_zy = 0.5
        self._idle_text = "No source connected"
        self._idle_error = False
        self._hover_button: str | None = None
        self._button_rects: dict[str, QRectF] = {}

        self.mode = "IDLE"
        self.timer_text = ""
        self.meta_text = ""
        self.source_text = ""
        self.show_grid = False
        self.show_safe_area = False
        self.show_logo = True
        self.show_frame_border = False
        self.show_lower_third = False
        self.privacy_blur = False
        self.recording = False

    # -- data ---------------------------------------------------------------

    def set_frame_pixmap(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self.update()

    def set_idle_text(self, text: str, error: bool = False) -> None:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if lines:
            # Old callers use "?\\n\\nTitle\\n\\nSubtitle"; keep the meaningful part.
            cleaned = [
                line for line in lines if line not in ("?", "No active video source")
            ]
            self._idle_text = "\n".join(cleaned) if cleaned else "No source connected"
        else:
            self._idle_text = "No source connected"
        self._idle_error = error
        self.update()

    def clear_frame(self) -> None:
        self._pixmap = None
        self.update_cursor()
        self.update()

    def update_cursor(self) -> None:
        if self._dragging:
            self.setCursor(Qt.ClosedHandCursor)
        elif self._hover_button:
            self.setCursor(Qt.PointingHandCursor)
        elif self._pixmap is None or self._pixmap.isNull():
            self.setCursor(Qt.PointingHandCursor)
        elif self.settings.zoom > 1.01:
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    # -- painting -----------------------------------------------------------

    def paintEvent(self, _event: Any) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)
        p.setClipPath(path)

        if self._pixmap is not None and not self._pixmap.isNull():
            p.fillRect(rect, QColor("#0b1016"))
            target = self._pixmap.size().scaled(
                rect.size().toSize(), Qt.KeepAspectRatio
            )
            x = rect.x() + (rect.width() - target.width()) / 2
            y = rect.y() + (rect.height() - target.height()) / 2
            p.drawPixmap(
                QRectF(x, y, target.width(), target.height()),
                self._pixmap,
                QRectF(self._pixmap.rect()),
            )
        else:
            self._paint_idle(p, rect)

        if self.show_grid:
            pen = QPen(QColor(255, 255, 255, 26), 1)
            p.setPen(pen)
            for i in (1, 2):
                x = rect.x() + rect.width() * i / 3
                y = rect.y() + rect.height() * i / 3
                p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
                p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

        if self.show_safe_area:
            pen = QPen(QColor(79, 227, 193, 90), 1)
            pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(28, 28, -28, -28), 6, 6)

        if self.show_frame_border:
            pen = QPen(QColor(79, 227, 193, 190), 1.2)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(10, 10, -10, -10), 8, 8)

        if self.show_logo:
            self._paint_logo(p, rect)

        if self.show_lower_third:
            lower = QRectF(rect.left() + 24, rect.bottom() - 124, 300, 56)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(8, 10, 15, 170))
            p.drawRoundedRect(lower, 6, 6)
            p.setPen(QColor("#f4f7fb"))
            f = QFont("Inter", 9)
            f.setPixelSize(12)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.drawText(
                lower.adjusted(14, 8, -10, -22),
                Qt.AlignLeft | Qt.AlignVCenter,
                "Studio A",
            )
            p.setPen(QColor("#aab4c4"))
            f.setPixelSize(9)
            f.setWeight(QFont.Normal)
            p.setFont(f)
            p.drawText(
                lower.adjusted(14, 26, -10, -6),
                Qt.AlignLeft | Qt.AlignVCenter,
                "LKam camera",
            )

        self._paint_hud(p, rect)
        p.end()

    def _paint_idle(self, p: QPainter, rect: QRectF) -> None:
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if self._idle_error:
            grad.setColorAt(0.0, QColor("#1f1215"))
            grad.setColorAt(1.0, QColor("#0b0d13"))
        else:
            grad.setColorAt(0.0, QColor("#0e1a1d"))
            grad.setColorAt(0.55, QColor("#0c1219"))
            grad.setColorAt(1.0, QColor("#0a0d13"))
        p.fillRect(rect, grad)

        cx = rect.center().x()
        cy = rect.center().y() - 18
        accent = QColor("#ff4d5e" if self._idle_error else "#4fe3c1")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 24))
        p.drawEllipse(QPointF(cx, cy), 42, 42)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(accent, 1.5))
        p.drawEllipse(QPointF(cx, cy), 32, 32)
        # video camera glyph
        p.drawRoundedRect(QRectF(cx - 13, cy - 8, 19, 16), 3, 3)
        p.drawPolygon(
            QPolygonF(
                [
                    QPointF(cx + 7, cy - 2),
                    QPointF(cx + 15, cy - 6),
                    QPointF(cx + 15, cy + 6),
                    QPointF(cx + 7, cy + 2),
                ]
            )
        )

        lines = self._idle_text.splitlines()
        title = lines[0] if lines else "No source connected"
        subtitle = (
            "\n".join(lines[1:])
            if len(lines) > 1
            else "Connect a phone or local camera to begin."
        )
        p.setPen(QColor("#f4f7fb"))
        f = QFont("Inter", 10)
        f.setPixelSize(15)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.drawText(
            QRectF(rect.left() + 30, cy + 54, rect.width() - 60, 24),
            Qt.AlignCenter,
            title,
        )
        p.setPen(QColor("#aab4c4"))
        f.setPixelSize(10)
        f.setWeight(QFont.Normal)
        p.setFont(f)
        p.drawText(
            QRectF(rect.left() + 50, cy + 82, rect.width() - 100, 48),
            Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
            subtitle,
        )

    def _paint_logo(self, p: QPainter, rect: QRectF) -> None:
        cx = rect.right() - 54
        cy = rect.top() + 50
        p.setPen(QPen(QColor("#4fe3c1"), 1.3))
        p.setBrush(QColor(8, 10, 15, 190))
        p.drawEllipse(QPointF(cx, cy), 20, 20)
        f = QFont("Inter", 8)
        f.setPixelSize(10)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor("#4fe3c1"))
        p.drawText(QRectF(cx - 20, cy - 20, 40, 40), Qt.AlignCenter, "LK")

    def _paint_hud(self, p: QPainter, rect: QRectF) -> None:
        # top-left status pill + timer
        pill = QRectF(rect.left() + 16, rect.top() + 16, 88, 24)
        mode = self.mode.upper()
        if mode in ("LIVE", "REC"):
            p.setBrush(QColor("#2a1216"))
            p.setPen(QPen(QColor("#ff4d5e"), 1))
            p.drawRoundedRect(pill, 12, 12)
            p.setBrush(QColor("#ff4d5e"))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(pill.left() + 15, pill.center().y()), 3.0, 3.0)
            text_color = QColor("#ff4d5e")
            label = "REC" if mode == "REC" else "LIVE"
        else:
            p.setBrush(QColor(8, 10, 15, 185))
            p.setPen(QPen(QColor("#374052"), 1))
            p.drawRoundedRect(pill, 12, 12)
            p.setPen(QPen(QColor("#f4f7fb"), 1.2))
            p.drawEllipse(QPointF(pill.left() + 15, pill.center().y()), 3.2, 3.2)
            p.drawPoint(QPointF(pill.left() + 15, pill.center().y()))
            text_color = QColor("#f4f7fb")
            label = mode if mode != "IDLE" else "OFF"
        f = QFont("Inter", 7)
        f.setPixelSize(10)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(text_color)
        p.drawText(pill.adjusted(23, 0, -6, 0), Qt.AlignLeft | Qt.AlignVCenter, label)

        if self.timer_text:
            f2 = QFont("Cascadia Mono", 8)
            f2.setPixelSize(10)
            p.setFont(f2)
            p.setPen(QColor("#f4f7fb"))
            p.drawText(
                QRectF(rect.left() + 112, rect.top() + 16, 160, 24),
                Qt.AlignLeft | Qt.AlignVCenter,
                self.timer_text,
            )

        if self.meta_text:
            meta_w = max(110.0, min(220.0, 12 + len(self.meta_text) * 6.8))
            meta = QRectF(rect.right() - 16 - meta_w, rect.top() + 16, meta_w, 24)
            p.setBrush(QColor(8, 10, 15, 185))
            p.setPen(QPen(QColor("#262c3a"), 1))
            p.drawRoundedRect(meta, 12, 12)
            f3 = QFont("Cascadia Mono", 7)
            f3.setPixelSize(9)
            p.setFont(f3)
            p.setPen(QColor("#aab4c4"))
            p.drawText(
                meta.adjusted(12, 0, -10, 0),
                Qt.AlignLeft | Qt.AlignVCenter,
                self.meta_text,
            )

        if self.source_text:
            f4 = QFont("Inter", 8)
            f4.setPixelSize(11)
            f4.setWeight(QFont.DemiBold)
            p.setFont(f4)
            p.setPen(QColor("#f4f7fb"))
            y = rect.bottom() - (48 if self._pixmap is not None else 25)
            p.drawText(
                QRectF(rect.left() + 20, y, rect.width() - 160, 18),
                Qt.AlignLeft | Qt.AlignVCenter,
                self.source_text,
            )

        if self._pixmap is not None and not self._pixmap.isNull():
            names = ("save", "record", "fullscreen")
            button_size = 32.0
            gap = 8.0
            total = button_size * 3 + gap * 2
            start_x = rect.right() - 16 - total
            top = rect.bottom() - 16 - button_size
            self._button_rects = {}
            for i, name in enumerate(names):
                r = QRectF(
                    start_x + i * (button_size + gap), top, button_size, button_size
                )
                self._button_rects[name] = r
                p.setBrush(QColor(8, 10, 15, 195))
                p.setPen(
                    QPen(
                        QColor("#374052")
                        if self._hover_button != name
                        else QColor("#4fe3c1"),
                        1,
                    )
                )
                p.drawRoundedRect(r, 8, 8)
                self._draw_button_icon(p, r, name)
        else:
            self._button_rects = {}

    def _draw_button_icon(self, p: QPainter, r: QRectF, name: str) -> None:
        c = r.center()
        p.setPen(QPen(QColor("#f4f7fb"), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if name == "save":
            p.drawLine(QPointF(c.x(), c.y() - 6), QPointF(c.x(), c.y() + 2))
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(c.x() - 3, c.y() - 1),
                        QPointF(c.x(), c.y() + 2),
                        QPointF(c.x() + 3, c.y() - 1),
                    ]
                )
            )
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(c.x() - 6, c.y() + 1),
                        QPointF(c.x() - 6, c.y() + 5),
                        QPointF(c.x() + 6, c.y() + 5),
                        QPointF(c.x() + 6, c.y() + 1),
                    ]
                )
            )
        elif name == "record":
            p.drawRoundedRect(QRectF(c.x() - 7, c.y() - 4, 10, 8), 1.5, 1.5)
            p.drawPolygon(
                QPolygonF(
                    [
                        QPointF(c.x() + 3, c.y() - 1),
                        QPointF(c.x() + 7, c.y() - 3),
                        QPointF(c.x() + 7, c.y() + 3),
                        QPointF(c.x() + 3, c.y() + 1),
                    ]
                )
            )
        elif name == "fullscreen":
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(c.x() - 6, c.y() - 2),
                        QPointF(c.x() - 6, c.y() - 6),
                        QPointF(c.x() - 2, c.y() - 6),
                    ]
                )
            )
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(c.x() + 2, c.y() - 6),
                        QPointF(c.x() + 6, c.y() - 6),
                        QPointF(c.x() + 6, c.y() - 2),
                    ]
                )
            )
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(c.x() + 6, c.y() + 2),
                        QPointF(c.x() + 6, c.y() + 6),
                        QPointF(c.x() + 2, c.y() + 6),
                    ]
                )
            )
            p.drawPolyline(
                QPolygonF(
                    [
                        QPointF(c.x() - 2, c.y() + 6),
                        QPointF(c.x() - 6, c.y() + 6),
                        QPointF(c.x() - 6, c.y() + 2),
                    ]
                )
            )

    # -- interaction --------------------------------------------------------

    def _button_at(self, pos: QPointF) -> str | None:
        for name, rect in self._button_rects.items():
            if rect.contains(pos):
                return name
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        if self._pixmap is None or self._pixmap.isNull():
            event.accept()
            return
        name = self._button_at(event.position())
        if name is not None:
            event.accept()
            return
        if self.settings.zoom > 1.01:
            self._dragging = True
            self._start_pos = event.position()
            self._start_zx = self.settings.zoom_x
            self._start_zy = self.settings.zoom_y
            self.update_cursor()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and self._start_pos is not None:
            w = max(1, self.width())
            h = max(1, self.height())
            z = max(1.01, self.settings.zoom)
            dx = (event.position().x() - self._start_pos.x()) / (w / z)
            dy = (event.position().y() - self._start_pos.y()) / (h / z)
            nx = max(0.0, min(1.0, round(self._start_zx - dx, 2)))
            ny = max(0.0, min(1.0, round(self._start_zy - dy, 2)))
            self.pan_changed.emit(nx, ny)
            return
        if self._pixmap is not None and not self._pixmap.isNull():
            hover = self._button_at(event.position())
            if hover != self._hover_button:
                self._hover_button = hover
                self.update_cursor()
                self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            super().mouseReleaseEvent(event)
            return
        if self._pixmap is None or self._pixmap.isNull():
            self.start_requested.emit()
            event.accept()
            return
        name = self._button_at(event.position())
        if name == "save":
            self.snapshot_requested.emit()
            event.accept()
            return
        if name == "record":
            self.record_requested.emit()
            event.accept()
            return
        if name == "fullscreen":
            self.fullscreen_requested.emit()
            event.accept()
            return
        if self._dragging:
            self._dragging = False
            self._start_pos = None
            self.update_cursor()
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event: Any) -> None:
        if self._hover_button:
            self._hover_button = None
            self.update_cursor()
            self.update()
        super().leaveEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = 0.1 if event.angleDelta().y() > 0 else -0.1
        nz = max(1.0, min(3.0, round(self.settings.zoom + delta, 1)))
        if nz != self.settings.zoom:
            self.zoom_changed.emit(nz)
        event.accept()
