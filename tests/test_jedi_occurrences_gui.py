# -*- coding: utf-8 -*-
"""Python Jedi occurrences run off the GUI thread."""

from __future__ import annotations

import threading
from pathlib import Path

import parsers  # noqa: F401
from autocomplete.completelists import getOccurrences, occurrences_from_snapshot
from autocomplete.jediworker import JediTaskDriver
from ui.qt import QApplication, QEventLoop, QTimer

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "codimension" / "editor" / "texteditor.py"


def test_occurrences_snapshot_finds_a_reference() -> None:
    """A local name still produces occurrence records."""
    hits = occurrences_from_snapshot("value = 1\nprint(value)\n", "snap.py", 0, 2)
    assert len(hits) >= 2
    assert {hit["line"] for hit in hits} >= {1, 2}
    assert hits[0]["name"] == "value"


def test_disk_get_occurrences_keeps_jedi_objects(tmp_path) -> None:
    """Disk ``getOccurrences(None, ...)`` still returns Jedi definition objects."""
    source = tmp_path / "sample.py"
    source.write_text("value = 1\nprint(value)\n", encoding="utf-8")
    definitions = getOccurrences(None, str(source), 1, 1)
    assert definitions
    assert definitions[0].line is not None
    assert definitions[0].module_path is not None
    assert definitions[0].name == "value"


def test_editor_occurrences_do_not_set_wait_cursor() -> None:
    """The editor occurrences path must not block the GUI with WaitCursor."""
    text = EDITOR.read_text(encoding="utf-8")
    start = text.index("def __show_python_occurrences")
    end = text.index("def __apply_python_occurrences")
    body = text[start:end]
    assert "WaitCursor" not in body
    assert "getOccurrences" not in body
    assert '"occurrences"' in body


def test_occurrences_worker_runs_off_gui_thread(qapp) -> None:
    """The Jedi driver must resolve occurrences on a worker thread."""
    driver = JediTaskDriver()
    seen: dict[str, object] = {}
    gui_thread = threading.current_thread()
    loop = QEventLoop()

    original = occurrences_from_snapshot

    def _tracked(*args, **kwargs):
        seen["thread"] = threading.current_thread()
        seen["gui"] = gui_thread
        return original(*args, **kwargs)

    import autocomplete.jediworker as jediworker

    jediworker.occurrences_from_snapshot = _tracked  # type: ignore[method-assign]
    try:
        driver.sigFinished.connect(lambda *_args: loop.quit())
        driver.sigFailed.connect(lambda *_args: loop.quit())
        driver.request(
            "occurrences",
            {
                "text": "value = 1\nprint(value)\n",
                "fileName": "snap.py",
                "line": 0,
                "pos": 2,
            },
        )
        QTimer.singleShot(20000, loop.quit)
        loop.exec_()
    finally:
        jediworker.occurrences_from_snapshot = original  # type: ignore[method-assign]
        driver.shutdown()

    assert "thread" in seen
    assert seen["thread"] is not seen["gui"]
    assert QApplication.instance() is qapp
