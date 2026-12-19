# -*- coding: utf-8 -*-
"""L5: importing fileutils must not query Qt image formats."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODMENSION = ROOT / "codimension"


def test_fileutils_import_does_not_query_image_formats() -> None:
    """``supportedImageFormats`` runs on the first image query, not at import."""
    script = r"""
from ui.qt_bootstrap import ensure_qt_platform_plugins
ensure_qt_platform_plugins()
from ui.qt import QApplication, QImageReader

app = QApplication.instance() or QApplication([])
calls = {"n": 0}
original = QImageReader.supportedImageFormats

def counted():
    calls["n"] += 1
    return original()

QImageReader.supportedImageFormats = counted
import utils.fileutils as fileutils
assert calls["n"] == 0, calls
assert fileutils.isImageViewable("image/png") in (True, False)
assert calls["n"] == 1, calls
assert fileutils.isImageViewable("image/png") in (True, False)
assert calls["n"] == 1, calls
print("ok", calls["n"])
"""
    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONPATH"] = str(CODMENSION) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "ok 1" in proc.stdout
