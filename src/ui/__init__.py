"""Native PySide6 desktop UI package for LKam.

Public entrypoint: :func:`src.ui.app.run_desktop_app`.
The legacy module :mod:`src.desktop_ui` re-exports it for backward
compatibility with existing importers.

Submodules are importable individually; importing the package itself does
not pull in PySide6 until :mod:`src.ui.app` is imported.
"""

from __future__ import annotations

__all__ = []
