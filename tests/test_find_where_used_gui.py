# -*- coding: utf-8 -*-
"""Browser Find where used runs disk Jedi off the GUI thread."""

from __future__ import annotations

import threading
from pathlib import Path

import parsers  # noqa: F401
from autocomplete.completelists import occurrences_from_disk
from autocomplete.jediworker import JediDiskLookupDriver
from ui.qt import QApplication, QEventLoop, QTimer

ROOT = Path(__file__).resolve().parents[1]
MAINWINDOW = ROOT / "codimension" / "ui" / "mainwindow.py"


def test_occurrences_from_disk_finds_a_reference(tmp_path) -> None:
    """Disk Jedi lookup keeps the browser 1-based line/column contract."""
    source = tmp_path / "sample.py"
    source.write_text("value = 1\nprint(value)\n", encoding="utf-8")
    hits = occurrences_from_disk(str(source), 1, 1)
    assert len(hits) >= 2
    assert {hit["line"] for hit in hits} >= {1, 2}
    assert hits[0]["name"] == "value"


def test_find_where_used_does_not_set_wait_cursor() -> None:
    """Browser Find where used must not block the GUI with WaitCursor."""
    text = MAINWINDOW.read_text(encoding="utf-8")
    start = text.index("def findWhereUsed")
    end = text.index("def __onFindWhereUsedFailed")
    body = text[start:end]
    assert "WaitCursor" not in body
    assert "getOccurrences" not in body
    assert "__jediDiskDriver.request" in body


def test_disk_lookup_driver_runs_off_gui_thread(qapp, tmp_path) -> None:
    """The disk Jedi driver must resolve occurrences on a worker thread."""
    source = tmp_path / "sample.py"
    source.write_text("value = 1\nprint(value)\n", encoding="utf-8")
    driver = JediDiskLookupDriver()
    seen: dict[str, object] = {}
    gui_thread = threading.current_thread()
    loop = QEventLoop()

    original = occurrences_from_disk

    def _tracked(*args, **kwargs):
        seen["thread"] = threading.current_thread()
        seen["gui"] = gui_thread
        return original(*args, **kwargs)

    import autocomplete.jediworker as jediworker

    jediworker.occurrences_from_disk = _tracked  # type: ignore[method-assign]
    try:
        driver.sigFinished.connect(lambda *_args: loop.quit())
        driver.sigFailed.connect(lambda *_args: loop.quit())
        driver.request({"fileName": str(source), "line": 1, "pos": 1})
        QTimer.singleShot(20000, loop.quit)
        loop.exec_()
    finally:
        jediworker.occurrences_from_disk = original  # type: ignore[method-assign]
        driver.shutdown()

    assert "thread" in seen
    assert seen["thread"] is not seen["gui"]
    assert QApplication.instance() is qapp
