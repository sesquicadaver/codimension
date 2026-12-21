# -*- coding: utf-8 -*-
#
# codimension - language definition/references worker
# Copyright (C) 2026  Codimension
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#

"""Run language-controller definition and references off the GUI thread.

Each request carries a generation id. A newer request cancels delivery of
the previous one: stale results are dropped when they arrive.
"""

from __future__ import annotations

from ui.qt import QObject, QThread, pyqtSignal


class _LanguageLookupWorker(QObject):
    """Execute one definition or references query."""

    sigFinished = pyqtSignal(int, str, object)
    sigFailed = pyqtSignal(int, str, str)

    def __init__(self, generation: int, kind: str, payload: dict):
        QObject.__init__(self)
        self.__generation = generation
        self.__kind = kind
        self.__payload = payload

    def run(self) -> None:
        """Call the language controller and emit the locations."""
        try:
            controller = self.__payload["controller"]
            document = self.__payload["document"]
            offset = self.__payload["offset"]
            if self.__kind == "definition":
                result = controller.definition(document, offset)
            elif self.__kind == "references":
                result = controller.references(document, offset)
            else:
                raise ValueError("Unknown language lookup: " + self.__kind)
            self.sigFinished.emit(self.__generation, self.__kind, tuple(result or ()))
        except Exception as exc:
            self.sigFailed.emit(self.__generation, self.__kind, str(exc) or exc.__class__.__name__)


class LanguageLookupDriver(QObject):
    """Language lookup driver owned by one text editor."""

    sigFinished = pyqtSignal(int, str, object)
    sigFailed = pyqtSignal(int, str, str)

    def __init__(self, parent=None):
        QObject.__init__(self, parent)
        self.__generation: int = 0
        self.__thread: QThread | None = None
        self.__worker: _LanguageLookupWorker | None = None

    def generation(self) -> int:
        """Current request generation."""
        return self.__generation

    def request(self, kind: str, payload: dict) -> int:
        """Start ``kind`` on a worker thread and return the new generation id."""
        self.__generation += 1
        generation = self.__generation
        previous = self.__thread
        try:
            previous_running = previous is not None and previous.isRunning()
        except RuntimeError:
            previous_running = False
        if previous_running and previous is not None:
            previous.quit()
            previous.wait(200)
        self.__worker = _LanguageLookupWorker(generation, kind, payload)
        self.__thread = QThread(self)
        self.__worker.moveToThread(self.__thread)
        self.__thread.started.connect(self.__worker.run)
        self.__worker.sigFinished.connect(self.__onFinished)
        self.__worker.sigFailed.connect(self.__onFailed)
        self.__worker.sigFinished.connect(self.__thread.quit)
        self.__worker.sigFailed.connect(self.__thread.quit)
        self.__worker.sigFinished.connect(self.__worker.deleteLater)
        self.__worker.sigFailed.connect(self.__worker.deleteLater)
        self.__thread.finished.connect(self.__onThreadFinished)
        self.__thread.start()
        return generation

    def cancel(self) -> None:
        """Ignore in-flight results."""
        self.__generation += 1

    def shutdown(self, timeout_ms: int = 2000) -> None:
        """Cancel and wait for the worker thread."""
        self.cancel()
        thread = self.__thread
        try:
            running = thread is not None and thread.isRunning()
        except RuntimeError:
            running = False
        if running and thread is not None:
            thread.quit()
            thread.wait(max(0, int(timeout_ms)))
        self.__worker = None
        self.__thread = None

    def __onThreadFinished(self) -> None:
        """Drop worker references after the native thread has stopped."""
        sender = self.sender()
        if sender is self.__thread:
            self.__worker = None
            self.__thread = None

    def __onFinished(self, generation: int, kind: str, result: object) -> None:
        if generation != self.__generation:
            return
        self.sigFinished.emit(generation, kind, result)

    def __onFailed(self, generation: int, kind: str, message: str) -> None:
        if generation != self.__generation:
            return
        self.sigFailed.emit(generation, kind, message)
