# -*- coding: utf-8 -*-
#
# codimension - run a blocking callable off the GUI thread
# Copyright (C) 2026  Codimension
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#

"""Run a blocking callable on a QThread while the GUI event loop stays live."""

from __future__ import annotations

from typing import Any, Callable

from ui.qt import QApplication, QEventLoop, QObject, QThread, QTimer, pyqtSignal


class _CallWorker(QObject):
    """Execute one callable and emit the result or the error text."""

    sigFinished = pyqtSignal(object)
    sigFailed = pyqtSignal(str)

    def __init__(self, fn: Callable[[], Any]) -> None:
        QObject.__init__(self)
        self.__fn = fn

    def run(self) -> None:
        """Call the stored function."""
        try:
            self.sigFinished.emit(self.__fn())
        except Exception as exc:
            self.sigFailed.emit(str(exc) or exc.__class__.__name__)


def call_off_gui(fn: Callable[[], Any], *, timeout_ms: int = 120000) -> Any:
    """Run ``fn`` on a worker thread and wait without freezing the GUI.

    The local event loop keeps painting and input alive. Raises
    ``RuntimeError`` when the worker fails or the wait times out.
    """
    parent = QApplication.instance()
    thread = QThread(parent)
    worker = _CallWorker(fn)
    worker.moveToThread(thread)
    loop = QEventLoop()
    box: dict[str, Any] = {"value": None, "error": None, "done": False, "timeout": False}

    def _ok(value: object) -> None:
        box["value"] = value
        box["done"] = True
        loop.quit()

    def _fail(message: str) -> None:
        box["error"] = message
        box["done"] = True
        loop.quit()

    def _timeout() -> None:
        box["timeout"] = True
        loop.quit()

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(_timeout)
    thread.started.connect(worker.run)
    worker.sigFinished.connect(_ok)
    worker.sigFailed.connect(_fail)
    worker.sigFinished.connect(thread.quit)
    worker.sigFailed.connect(thread.quit)
    thread.start()
    timer.start(max(0, int(timeout_ms)))
    if not box["done"] and not box["timeout"]:
        loop.exec_()
    timer.stop()
    if box["timeout"] and not box["done"]:
        thread.quit()
        thread.wait(1000)
        worker.deleteLater()
        thread.deleteLater()
        raise RuntimeError("Background call timed out")
    if not thread.wait(max(0, int(timeout_ms))):
        thread.quit()
        thread.wait(1000)
        worker.deleteLater()
        thread.deleteLater()
        raise RuntimeError("Background call timed out")
    worker.deleteLater()
    thread.deleteLater()
    if box["error"] is not None:
        raise RuntimeError(str(box["error"]))
    return box["value"]
