# -*- coding: utf-8 -*-
#
# codimension - Jedi background worker
# Copyright (C) 2026  Codimension Team
# The license is described in the LICENSE file at the root directory.
#

"""Run Jedi complete / signatures / definitions / occurrences off the GUI thread.

Each request carries a generation id. A newer request cancels the previous
one: stale results are dropped when they arrive.
"""

from __future__ import annotations

from autocomplete.completelists import (
    apply_jedi_environment,
    clear_jedi_environment,
    completion_from_snapshot,
    definitions_from_snapshot,
    occurrences_from_disk,
    occurrences_from_snapshot,
    signatures_from_snapshot,
    snapshot_jedi_environment,
)
from ui.qt import QObject, QThread, QTimer, pyqtSignal

JEDI_DEBOUNCE_MS = 80


class _JediWorker(QObject):
    """Execute one Jedi snapshot request."""

    sigFinished = pyqtSignal(int, str, object)
    sigFailed = pyqtSignal(int, str, str)

    def __init__(self, generation: int, kind: str, payload: dict):
        QObject.__init__(self)
        self.__generation = generation
        self.__kind = kind
        self.__payload = payload

    def run(self) -> None:
        """Compute the requested Jedi result and emit it."""
        try:
            env = self.__payload.get("jediEnv")
            if not env:
                raise RuntimeError("Jedi worker is missing the GUI environment snapshot")
            apply_jedi_environment(env)
            text = self.__payload["text"]
            file_name = self.__payload["fileName"]
            line = self.__payload["line"]
            pos = self.__payload["pos"]
            if self.__kind == "complete":
                result = completion_from_snapshot(
                    text,
                    file_name,
                    line,
                    pos,
                    fallback_words=self.__payload.get("fallback") or [],
                )
            elif self.__kind == "signatures":
                result = signatures_from_snapshot(text, file_name, line, pos)
            elif self.__kind == "definitions":
                result = definitions_from_snapshot(text, file_name, line, pos)
            elif self.__kind == "occurrences":
                result = occurrences_from_snapshot(text, file_name, line, pos)
            else:
                raise ValueError("Unknown Jedi request: " + self.__kind)
            self.sigFinished.emit(self.__generation, self.__kind, result)
        except Exception as exc:
            self.sigFailed.emit(self.__generation, self.__kind, str(exc) or exc.__class__.__name__)
        finally:
            clear_jedi_environment()


class JediTaskDriver(QObject):
    """Debounced Jedi driver owned by one text editor."""

    sigFinished = pyqtSignal(int, str, object)
    sigFailed = pyqtSignal(int, str, str)

    def __init__(self, parent=None):
        QObject.__init__(self, parent)
        self.__generation: int = 0
        self.__thread: QThread | None = None
        self.__worker: _JediWorker | None = None
        self.__orphans: list[QThread] = []
        self.__pending: tuple[str, dict] | None = None
        self.__timer = QTimer(self)
        self.__timer.setSingleShot(True)
        self.__timer.timeout.connect(self.__launchPending)

    def generation(self) -> int:
        """Current request generation."""
        return self.__generation

    def request(self, kind: str, payload: dict) -> int:
        """Queue ``kind`` with debounce and return the new generation id."""
        self.__generation += 1
        snap = dict(payload)
        snap["jediEnv"] = snapshot_jedi_environment()
        self.__pending = (kind, snap)
        self.__timer.start(JEDI_DEBOUNCE_MS)
        return self.__generation

    def cancel(self) -> None:
        """Drop the pending request and ignore in-flight results."""
        self.__generation += 1
        self.__pending = None
        self.__timer.stop()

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

    def __launchPending(self) -> None:
        """Start the latest queued request on a worker thread."""
        pending = self.__pending
        self.__pending = None
        if pending is None:
            return
        kind, payload = pending
        generation = self.__generation
        previous = self.__thread
        try:
            previous_running = previous is not None and previous.isRunning()
        except RuntimeError:
            previous_running = False
        if previous_running and previous is not None:
            previous.quit()
            if previous not in self.__orphans:
                self.__orphans.append(previous)
                previous.finished.connect(self.__dropOrphan)
        self.__worker = _JediWorker(generation, kind, payload)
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

    def __dropOrphan(self) -> None:
        """Forget a previous Jedi thread after it has stopped."""
        sender = self.sender()
        if sender in self.__orphans:
            self.__orphans.remove(sender)

    def __onThreadFinished(self) -> None:
        """Drop worker references after the native thread has stopped."""
        sender = self.sender()
        if sender is self.__thread:
            self.__worker = None
            self.__thread = None
        elif sender in self.__orphans:
            self.__orphans.remove(sender)

    def __onFinished(self, generation: int, kind: str, result: object) -> None:
        if generation != self.__generation:
            return
        self.sigFinished.emit(generation, kind, result)

    def __onFailed(self, generation: int, kind: str, message: str) -> None:
        if generation != self.__generation:
            return
        self.sigFailed.emit(generation, kind, message)


class _JediDiskWorker(QObject):
    """Execute one disk Jedi occurrences request."""

    sigFinished = pyqtSignal(int, object)
    sigFailed = pyqtSignal(int, str)

    def __init__(self, generation: int, payload: dict):
        QObject.__init__(self)
        self.__generation = generation
        self.__payload = payload

    def run(self) -> None:
        """Read the file, resolve occurrences, and emit serializable records."""
        try:
            env = self.__payload.get("jediEnv")
            if not env:
                raise RuntimeError("Jedi disk worker is missing the GUI environment snapshot")
            apply_jedi_environment(env)
            result = occurrences_from_disk(
                self.__payload["fileName"],
                self.__payload["line"],
                self.__payload["pos"],
            )
            self.sigFinished.emit(self.__generation, result)
        except Exception as exc:
            self.sigFailed.emit(self.__generation, str(exc) or exc.__class__.__name__)
        finally:
            clear_jedi_environment()


class JediDiskLookupDriver(QObject):
    """Disk Jedi occurrences driver for browser Find where used and search redo."""

    sigFinished = pyqtSignal(int, object)
    sigFailed = pyqtSignal(int, str)

    def __init__(self, parent=None):
        QObject.__init__(self, parent)
        self.__generation: int = 0
        self.__thread: QThread | None = None
        self.__worker: _JediDiskWorker | None = None
        self.__orphans: list[QThread] = []

    def generation(self) -> int:
        """Current request generation."""
        return self.__generation

    def request(self, payload: dict) -> int:
        """Start a disk occurrences lookup and return the new generation id."""
        self.__generation += 1
        generation = self.__generation
        previous = self.__thread
        try:
            previous_running = previous is not None and previous.isRunning()
        except RuntimeError:
            previous_running = False
        if previous_running and previous is not None:
            previous.quit()
            if previous not in self.__orphans:
                self.__orphans.append(previous)
                previous.finished.connect(self.__dropOrphan)
        snap = dict(payload)
        snap["jediEnv"] = snapshot_jedi_environment()
        self.__worker = _JediDiskWorker(generation, snap)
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

    def __dropOrphan(self) -> None:
        """Forget a previous disk Jedi thread after it has stopped."""
        sender = self.sender()
        if sender in self.__orphans:
            self.__orphans.remove(sender)

    def __onThreadFinished(self) -> None:
        """Drop worker references after the native thread has stopped."""
        sender = self.sender()
        if sender is self.__thread:
            self.__worker = None
            self.__thread = None
        elif sender in self.__orphans:
            self.__orphans.remove(sender)

    def __onFinished(self, generation: int, result: object) -> None:
        if generation != self.__generation:
            return
        self.sigFinished.emit(generation, result)

    def __onFailed(self, generation: int, message: str) -> None:
        if generation != self.__generation:
            return
        self.sigFailed.emit(generation, message)
