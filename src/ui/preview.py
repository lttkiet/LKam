"""Video preview widget: drag-to-pan when zoomed, mouse-wheel zoom, idle text."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent, QPixmap, QWheelEvent
from PySide6.QtWidgets import QLabel

from ..config import StreamSettings


class PreviewLabel(QLabel):
    """Video preview supporting drag-to-pan when zoomed and mouse-wheel zoom.

    Emits :attr:`start_requested` when the user clicks the empty preview (used
    to begin streaming) and :attr:`pan_changed`/`:attr:`zoom_changed` during
    interaction. Shows configurable idle text while no frame is active.
    """

    pan_changed = Signal(float, float)
    zoom_changed = Signal(float)
    start_requested = Signal()

    def __init__(self, settings: StreamSettings) -> None:
        super().__init__(
            "◉\n\nNo active video source\n\nClick here or press Start Stream."
        )
        self.settings = settings
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumSize(220, 160)
        self._apply_idle_style(error=False)
        self._pixmap: Optional[QPixmap] = None
        self._dragging = False
        self._start_pos = None
        self._start_zx = 0.5
        self._start_zy = 0.5

    # -- idle / error styling ---------------------------------------------

    def _apply_idle_style(self, error: bool) -> None:
        color = "#fca5a5" if error else "#98a2b3"
        border = "#ef4444" if error else "#2e3446"
        self.setStyleSheet(
            f"background-color: #08090d; border: 1px solid {border}; border-radius: 8px; "
            f"color: {color}; padding: 24px; font-size: 13px;"
        )

    def set_frame_pixmap(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self._render_scaled()

    def set_idle_text(self, text: str, error: bool = False) -> None:
        if self._pixmap is None or self._pixmap.isNull():
            self._apply_idle_style(error)
            self.setText(text)

    def clear_frame(self) -> None:
        self._pixmap = None
        self.clear()
        self._apply_idle_style(False)
        self.update_cursor()

    # -- scaling -----------------------------------------------------------

    def _render_scaled(self) -> None:
        if self._pixmap is None or self._pixmap.isNull():
            return
        target = self.contentsRect().size()
        if target.width() <= 0 or target.height() <= 0:
            return
        scaled = self._pixmap.scaled(target, Qt.KeepAspectRatio, Qt.FastTransformation)
        self.setPixmap(scaled)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self._render_scaled()

    # -- cursor / mouse interaction ---------------------------------------

    def update_cursor(self) -> None:
        if self._dragging:
            self.setCursor(Qt.ClosedHandCursor)
        elif self._pixmap is None or self._pixmap.isNull():
            self.setCursor(Qt.PointingHandCursor)
        elif self.settings.zoom > 1.01:
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and (
            self._pixmap is None or self._pixmap.isNull()
        ):
            event.accept()
            return
        if event.button() == Qt.LeftButton and self.settings.zoom > 1.01:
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
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and (
            self._pixmap is None or self._pixmap.isNull()
        ):
            self.start_requested.emit()
            event.accept()
            return
        if self._dragging:
            self._dragging = False
            self.update_cursor()
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = 0.1 if event.angleDelta().y() > 0 else -0.1
        nz = max(1.0, min(3.0, round(self.settings.zoom + delta, 1)))
        if nz != self.settings.zoom:
            self.zoom_changed.emit(nz)
        event.accept()
