# -*- coding: utf-8 -*-
"""Import-diagram directory scan runs off the GUI thread."""

from __future__ import annotations

import os
import threading
from pathlib import Path

import parsers  # noqa: F401
from diagram.importsdgm import (
    _ImportScanWorker,
    collect_directory_python_files,
    collect_project_python_files,
)
from ui.qt import QEventLoop, QThread, QTimer
from utils.fileutils import isPythonFileHeadless

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "codimension" / "diagram" / "importsdgm.py"


def _reference_directory_scan(root: str) -> list[str]:
    """Reproduce the previous walk order with the same artifact filters."""
    from utils.project_scan import is_packaging_artifact_basename

    files: list[str] = []
    scan_root = os.path.realpath(root)

    def _walk(path: str) -> None:
        at_root = os.path.realpath(path.rstrip(os.path.sep)) == scan_root
        for item in os.listdir(path):
            if is_packaging_artifact_basename(item, at_project_root=at_root):
                continue
            if os.path.isdir(path + item):
                _walk(path + item + os.path.sep)
                continue
            if isPythonFileHeadless(path + item):
                files.append(os.path.realpath(path + item))

    _walk(scan_root + os.path.sep)
    return files


def test_headless_python_check_classifies_source_files(tmp_path) -> None:
    """Headless mime classification must keep Python files and skip text files."""
    py_file = tmp_path / "mod.py"
    py_file.write_text("x = 1\n", encoding="utf-8")
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("hello\n", encoding="utf-8")
    assert isPythonFileHeadless(str(py_file)) is True
    assert isPythonFileHeadless(str(txt_file)) is False


def test_directory_scan_keeps_file_set_and_order(qapp, tmp_path) -> None:
    """Worker scan order and membership match the previous GUI walk."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "b.py").write_text("b = 1\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    (tmp_path / "readme.txt").write_text("no\n", encoding="utf-8")
    build = tmp_path / "build"
    build.mkdir()
    (build / "hidden.py").write_text("h = 1\n", encoding="utf-8")

    expected = _reference_directory_scan(str(tmp_path))
    actual = collect_directory_python_files(str(tmp_path))
    assert actual == expected
    assert all(path.endswith(".py") for path in actual)
    assert not any(path.endswith("hidden.py") for path in actual)
    assert qapp is not None


def test_project_scan_preserves_snapshot_order(qapp, tmp_path) -> None:
    """Project participant filtering keeps the snapshot order."""
    first = tmp_path / "z.py"
    second = tmp_path / "a.py"
    skip = tmp_path / "skip.txt"
    first.write_text("z = 1\n", encoding="utf-8")
    second.write_text("a = 1\n", encoding="utf-8")
    skip.write_text("no\n", encoding="utf-8")
    snapshot = [str(first), str(skip), str(second), str(first)]
    files = collect_project_python_files(snapshot, str(tmp_path))
    assert files == [os.path.realpath(str(first)), os.path.realpath(str(second))]
    assert qapp is not None


def test_import_scan_worker_runs_off_gui_thread(qapp, tmp_path) -> None:
    """The participant scan worker must not run on the GUI thread."""
    (tmp_path / "mod.py").write_text("x = 1\n", encoding="utf-8")
    seen: dict[str, object] = {}
    gui = threading.current_thread()
    loop = QEventLoop()

    original = collect_directory_python_files

    def _tracked(root, should_cancel=None):
        seen["thread"] = threading.current_thread()
        return original(root, should_cancel)

    import diagram.importsdgm as importsdgm

    importsdgm.collect_directory_python_files = _tracked
    worker = _ImportScanWorker(1, str(tmp_path), [], None, threading.Event())
    thread = QThread()
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.sigFinished.connect(lambda _files: loop.quit())
    worker.sigFailed.connect(lambda _message: loop.quit())
    worker.sigFinished.connect(thread.quit)
    worker.sigFailed.connect(thread.quit)
    try:
        thread.start()
        QTimer.singleShot(8000, loop.quit)
        loop.exec_()
        thread.wait(2000)
    finally:
        importsdgm.collect_directory_python_files = original
        if thread.isRunning():
            thread.quit()
            thread.wait(2000)

    assert "thread" in seen
    assert seen["thread"] is not gui
    assert qapp is not None


def test_progress_dialog_starts_scan_worker() -> None:
    """Directory and project participant lists are collected on a worker."""
    text = SOURCE.read_text(encoding="utf-8")
    assert "self.__startParticipantScan()" in text
    assert "class _ImportScanWorker" in text
    assert "collect_directory_python_files" in text
