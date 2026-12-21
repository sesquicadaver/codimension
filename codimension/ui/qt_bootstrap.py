# -*- coding: utf-8 -*-
#
# codimension - graphics python two-way code editor and analyzer
# Copyright (C) 2026  Codimension Team
# The license is described in the LICENSE file at the root directory.
#
# pylint: disable=C0305

"""Ensure PyQt5 Qt platform plugins are discoverable before QApplication."""

from __future__ import annotations

import os
from typing import Optional


def _plugins_dir_if_usable(path: Optional[str]) -> Optional[str]:
    """Return ``path`` when it exists and contains a ``platforms`` directory."""
    if path and os.path.isdir(os.path.join(path, "platforms")):
        return path
    return None


def _plugins_dir_from_pyqt5_file() -> Optional[str]:
    """Resolve ``Qt5/plugins`` next to the installed PyQt5 package file."""
    try:
        import PyQt5

        return os.path.realpath(os.path.join(os.path.dirname(PyQt5.__file__), "Qt5", "plugins"))
    except Exception:
        return None


def pyqt5_plugins_dir() -> Optional[str]:
    """Return PyQt5's ``Qt5/plugins`` directory when the platforms tree exists.

    ``QLibraryInfo.location(PluginsPath)`` is preferred. When that string is
    missing on disk (for example a garbled non-ASCII prefix), fall back to
    ``realpath`` of the directory beside ``PyQt5.__file__``.
    """
    library_path: Optional[str] = None
    try:
        from PyQt5.QtCore import QLibraryInfo

        library_path = QLibraryInfo.location(QLibraryInfo.PluginsPath)
    except Exception:
        library_path = None
    usable = _plugins_dir_if_usable(library_path)
    if usable:
        return usable
    return _plugins_dir_if_usable(_plugins_dir_from_pyqt5_file())


def ensure_qt_platform_plugins() -> Optional[str]:
    """Register PyQt5 platform plugins on the Qt library search path.

    Empty ``QT_PLUGIN_PATH`` / ``QT_QPA_PLATFORM_PLUGIN_PATH`` or a cleared
    ``QCoreApplication.libraryPaths()`` list produces::

        Could not find the Qt platform plugin "xcb" in ""

    Call this before constructing ``QApplication``.
    """
    plugins = pyqt5_plugins_dir()
    if not plugins:
        return None

    # Empty string in the environment is worse than unset for some Qt builds.
    if os.environ.get("QT_PLUGIN_PATH") == "":
        del os.environ["QT_PLUGIN_PATH"]
    if os.environ.get("QT_QPA_PLATFORM_PLUGIN_PATH") == "":
        del os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"]

    current = os.environ.get("QT_PLUGIN_PATH", "")
    parts = [part for part in current.split(os.pathsep) if part]
    if plugins not in parts:
        parts.insert(0, plugins)
        os.environ["QT_PLUGIN_PATH"] = os.pathsep.join(parts)

    try:
        from PyQt5.QtCore import QCoreApplication

        paths = [part for part in QCoreApplication.libraryPaths() if part]
        if plugins not in paths:
            QCoreApplication.setLibraryPaths([plugins] + [p for p in paths if p != plugins])
    except Exception:
        pass

    return plugins
