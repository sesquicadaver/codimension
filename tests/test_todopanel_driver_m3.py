# -*- coding: utf-8 -*-
"""M3: TODO scan worker reports errors and clears thread references."""

from __future__ import annotations

import time

import parsers  # noqa: F401
from PyQt5.QtWidgets import QApplication

from cdmplugins.todopanel import todopaneldriver
from cdmplugins.todopanel.todopaneldriver import TodoPanelDriver


class _Project:
    def isLoaded(self) -> bool:
        return False


class _Editor:
    def __init__(self, path: str) -> None:
        self._path = path

    def getEncoding(self) -> str:
        return "utf-8"

    def getFileName(self) -> str:
        return self._path


class _Ide:
    def __init__(self, path: str) -> None:
        self.project = _Project()
        self.currentEditorWidget = _Editor(path)


def _wait_until(predicate, qapp, timeout_sec: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        qapp.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    qapp.processEvents()
    return predicate()


def test_scan_error_emits_failed_signal(tmp_path, qapp, monkeypatch) -> None:
    """A scan exception must emit sigFailed, not an empty result list."""
    source = tmp_path / "mod.py"
    source.write_text("# TODO: x\n", encoding="utf-8")

    def _boom(*_args, **_kwargs):
        raise RuntimeError("scan exploded")

    monkeypatch.setattr(todopaneldriver, "scan_directory", _boom)

    driver = TodoPanelDriver(_Ide(str(source)))
    finished: list = []
    failed: list[str] = []
    driver.sigFinished.connect(finished.append)
    driver.sigFailed.connect(failed.append)

    assert driver.start() is None
    assert _wait_until(lambda: bool(failed) or bool(finished), qapp)
    assert finished == []
    assert failed == ["scan exploded"]
    assert _wait_until(lambda: driver._TodoPanelDriver__thread is None, qapp)
    assert driver._TodoPanelDriver__worker is None
    assert driver.isInProcess() is False


def test_successful_scan_clears_worker_refs(tmp_path, qapp) -> None:
    """After a successful scan the driver drops worker and thread references."""
    source = tmp_path / "mod.py"
    source.write_text("# TODO: keep\n", encoding="utf-8")
    driver = TodoPanelDriver(_Ide(str(source)))
    finished: list = []
    driver.sigFinished.connect(finished.append)

    assert driver.start() is None
    assert _wait_until(lambda: bool(finished), qapp)
    assert finished[0]
    assert finished[0][0]["tag"] == "TODO"
    assert _wait_until(lambda: driver._TodoPanelDriver__thread is None, qapp)
    assert driver._TodoPanelDriver__worker is None
    QApplication.processEvents()
