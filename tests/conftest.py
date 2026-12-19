# -*- coding: utf-8 -*-
"""Pytest configuration for Codimension tests."""

import os
import sys

import pytest

# Ensure project root and codimension package dir are in path (cdmplugins imports plugins, ui, utils)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODMENSION_DIR = os.path.join(ROOT, "codimension")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if CODMENSION_DIR not in sys.path:
    sys.path.insert(0, CODMENSION_DIR)

# Headless Qt for any test that constructs QApplication (T100 / offscreen CI).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _bootstrap_qt_platform_plugins() -> None:
    """Register PyQt5 platform plugins before any test constructs QApplication."""
    try:
        # CODMENSION_DIR is first on sys.path, so ``ui`` is the package name.
        # Importing ``codimension.ui`` here would bind ``codimension`` to the
        # inner ``codimension.py`` module and break later package imports.
        from ui.qt_bootstrap import ensure_qt_platform_plugins
    except ImportError:
        return
    ensure_qt_platform_plugins()


_bootstrap_qt_platform_plugins()


@pytest.fixture(scope="session")
def qapp():
    """Single QApplication instance for widget/driver tests."""
    _bootstrap_qt_platform_plugins()
    try:
        from ui.qt import QApplication
    except ImportError:
        from PyQt5.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app
