"""Backward-compatibility shim for the legacy ``src.desktop_ui`` module.

The desktop UI has been modularized into the :mod:`src.ui` package:

- :mod:`src.ui.styles`      - Qt stylesheet (``DARK_STYLE``)
- :mod:`src.ui.widgets`     - shared builder helpers (``card_frame``, ``add_slider``)
- :mod:`src.ui.preview`     - ``PreviewLabel`` video preview widget
- :mod:`src.ui.source_card` - ``Video Source`` card
- :mod:`src.ui.connect_card` - ``Connect Phone`` card (ADB + Wi-Fi phones)
- :mod:`src.ui.controls_card` - ``Camera & Image Controls`` card
- :mod:`src.ui.tech_card`   - ``Technical Details`` card
- :mod:`src.ui.main_window` - ``MainWindow``
- :mod:`src.ui.app`         - :func:`run_desktop_app` public entrypoint

This module re-exports the public entrypoints so existing importers
(such as ``src.run``) keep working unchanged.
"""

from __future__ import annotations

from src.ui.app import run_desktop_app
from src.ui.main_window import MainWindow
from src.ui.preview import PreviewLabel
from src.ui.styles import DARK_STYLE

__all__ = ["DARK_STYLE", "MainWindow", "PreviewLabel", "run_desktop_app"]
