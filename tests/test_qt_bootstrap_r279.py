# -*- coding: utf-8 -*-
"""R279: Qt platform plugins bootstrap (xcb / empty QT_PLUGIN_PATH)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PyQt5.QtCore")


def _qlibraryinfo_plugins_path() -> str:
    """Return QLibraryInfo PluginsPath, or an empty string if Qt cannot report it."""
    from PyQt5.QtCore import QLibraryInfo

    try:
        return QLibraryInfo.location(QLibraryInfo.PluginsPath) or ""
    except Exception:
        return ""


def test_ensure_restores_library_paths_after_clear(monkeypatch) -> None:
    """Cleared libraryPaths must regain PyQt5 plugins before QApplication."""
    from PyQt5.QtCore import QCoreApplication
    from ui.qt_bootstrap import ensure_qt_platform_plugins, pyqt5_plugins_dir

    plugins = pyqt5_plugins_dir()
    assert plugins is not None
    library_path = _qlibraryinfo_plugins_path()
    if library_path and os.path.isdir(os.path.join(library_path, "platforms")):
        assert plugins == library_path
    else:
        import PyQt5

        fallback = os.path.realpath(os.path.join(os.path.dirname(PyQt5.__file__), "Qt5", "plugins"))
        assert os.path.realpath(plugins) == fallback

    monkeypatch.setenv("QT_PLUGIN_PATH", "")
    monkeypatch.setenv("QT_QPA_PLATFORM_PLUGIN_PATH", "")
    QCoreApplication.setLibraryPaths([])
    assert QCoreApplication.libraryPaths() == []

    restored = ensure_qt_platform_plugins()
    assert restored == plugins
    assert plugins in QCoreApplication.libraryPaths()
    assert os.environ.get("QT_PLUGIN_PATH", "").split(os.pathsep)[0] == plugins
    assert "QT_QPA_PLATFORM_PLUGIN_PATH" not in os.environ


def test_pyqt5_plugins_dir_has_platforms() -> None:
    """Vendored PyQt5 wheel must expose platforms/libqxcb (or offscreen)."""
    from ui.qt_bootstrap import pyqt5_plugins_dir

    plugins = pyqt5_plugins_dir()
    assert plugins is not None
    platforms = os.path.join(plugins, "platforms")
    assert os.path.isdir(platforms)
    so_names = {name for name in os.listdir(platforms) if name.startswith("libq")}
    assert so_names & {"libqxcb.so", "libqoffscreen.so"}


def test_pyqt5_plugins_dir_falls_back_when_qlibraryinfo_path_missing(monkeypatch) -> None:
    """Unusable QLibraryInfo path must fall back to PyQt5.__file__ plugins."""
    from PyQt5.QtCore import QLibraryInfo
    from ui.qt_bootstrap import pyqt5_plugins_dir

    monkeypatch.setattr(
        QLibraryInfo,
        "location",
        staticmethod(lambda *_args, **_kwargs: "/no/such/codimension/qt/plugins"),
    )
    plugins = pyqt5_plugins_dir()
    assert plugins is not None
    assert os.path.isdir(os.path.join(plugins, "platforms"))
    import PyQt5

    expected = os.path.realpath(os.path.join(os.path.dirname(PyQt5.__file__), "Qt5", "plugins"))
    assert os.path.realpath(plugins) == expected
