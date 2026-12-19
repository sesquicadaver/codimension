# -*- coding: utf-8 -*-
"""Language-controller definition and references run off the GUI thread."""

from __future__ import annotations

import threading

import parsers  # noqa: F401
from ui.language_lookup import LanguageLookupDriver
from ui.qt import QEventLoop, QTimer


class _FakeController:
    """Record the thread that served a definition query."""

    def __init__(self) -> None:
        self.thread = None

    def definition(self, _document, _offset):
        self.thread = threading.current_thread()
        return ("hit",)

    def references(self, _document, _offset):
        self.thread = threading.current_thread()
        return ("ref",)


def test_language_lookup_runs_off_gui_thread(qapp) -> None:
    """definition must not execute on the GUI thread."""
    driver = LanguageLookupDriver()
    controller = _FakeController()
    gui = threading.current_thread()
    loop = QEventLoop()
    seen: dict[str, object] = {}

    def _done(_generation, kind, result):
        seen["kind"] = kind
        seen["result"] = result
        loop.quit()

    driver.sigFinished.connect(_done)
    driver.sigFailed.connect(lambda *_args: loop.quit())
    driver.request("definition", {"controller": controller, "document": object(), "offset": 0})
    QTimer.singleShot(5000, loop.quit)
    loop.exec_()
    driver.shutdown()

    assert seen.get("kind") == "definition"
    assert seen.get("result") == ("hit",)
    assert controller.thread is not None
    assert controller.thread is not gui
    assert qapp is not None
