"""Desktop application entrypoint: start the receiver, then run PySide6."""

from __future__ import annotations

import threading
from typing import Any

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def run_desktop_app(
    config: Any,
    settings: Any,
    pipeline: Any,
    server: Any,
    auto_adb: bool = False,
    initial_camera: str | None = None,
) -> None:
    """Start the native receiver and run the PySide6 desktop UI.

    Kept as a stable public entrypoint: ``src.run`` and the legacy
    ``src.desktop_ui`` module both re-export this function.
    """
    server.start_sync()

    if auto_adb:

        def init_adb() -> None:
            from .. import adb

            ok, _ = adb.setup_reverse_tunnel(config.h264_port)
            adb.setup_reverse_tunnel(config.control_port)
            if ok:
                adb.launch_native_app()

        threading.Thread(target=init_adb, daemon=True).start()

    app = QApplication.instance() or QApplication([])
    win = MainWindow(config, settings, pipeline, server, initial_camera=initial_camera)
    win.show()
    try:
        app.exec()
    finally:
        pipeline.on_rgb_frame = None
        server.on_remote_settings = None
        server.stop_sync()
