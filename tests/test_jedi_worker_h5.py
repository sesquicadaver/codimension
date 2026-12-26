# -*- coding: utf-8 -*-
"""H5: Jedi complete / signatures / definitions run off the GUI thread."""

from __future__ import annotations

import threading
import time

import parsers  # noqa: F401
from autocomplete.completelists import completion_from_snapshot
from autocomplete.jediworker import JediTaskDriver
from ui.qt import QApplication, QEventLoop, QTimer


def test_completion_snapshot_returns_names() -> None:
    """A tiny buffer still produces Jedi or fallback completion names."""
    words = completion_from_snapshot("import os\nos.\n", "snap.py", 1, 3, fallback_words=["fallback"])
    assert isinstance(words, list)
    assert words


def test_jedi_worker_runs_off_gui_thread(qapp) -> None:
    """The driver must execute Jedi on a worker thread, not the GUI thread."""
    driver = JediTaskDriver()
    seen: dict[str, object] = {}
    gui_thread = threading.current_thread()
    loop = QEventLoop()

    original = completion_from_snapshot

    def _tracked(*args, **kwargs):
        seen["thread"] = threading.current_thread()
        seen["gui"] = gui_thread
        return original(*args, **kwargs)

    import autocomplete.jediworker as jediworker

    jediworker.completion_from_snapshot = _tracked  # type: ignore[method-assign]
    try:
        driver.sigFinished.connect(lambda *_args: loop.quit())
        driver.sigFailed.connect(lambda *_args: loop.quit())
        driver.request(
            "complete",
            {
                "text": "import os\nos.\n",
                "fileName": "snap.py",
                "line": 1,
                "pos": 3,
                "fallback": ["fallback"],
            },
        )
        QTimer.singleShot(8000, loop.quit)
        loop.exec_()
    finally:
        jediworker.completion_from_snapshot = original  # type: ignore[method-assign]
        driver.shutdown()

    assert "thread" in seen
    assert seen["thread"] is not seen["gui"]
    assert QApplication.instance() is qapp


def test_stale_jedi_result_is_dropped(qapp) -> None:
    """A newer request must cancel delivery of the previous generation."""
    driver = JediTaskDriver()
    delivered: list[int] = []
    loop = QEventLoop()

    def _on_finished(generation, _kind, _result):
        delivered.append(generation)
        loop.quit()

    driver.sigFinished.connect(_on_finished)
    first = driver.request(
        "complete",
        {"text": "a = 1\n", "fileName": "a.py", "line": 0, "pos": 1, "fallback": []},
    )
    second = driver.request(
        "complete",
        {"text": "b = 2\n", "fileName": "b.py", "line": 0, "pos": 1, "fallback": []},
    )
    QTimer.singleShot(8000, loop.quit)
    loop.exec_()
    # Give a late first result a chance to arrive and be ignored.
    deadline = time.time() + 0.3
    while time.time() < deadline:
        QApplication.processEvents()
        time.sleep(0.01)
    driver.shutdown()
    assert first != second
    assert delivered == [second]
