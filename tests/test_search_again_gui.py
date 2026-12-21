# -*- coding: utf-8 -*-
"""Occurrences searchAgain runs disk Jedi off the GUI thread."""

from __future__ import annotations

import threading
import types
from pathlib import Path

import parsers  # noqa: F401
from autocomplete.completelists import occurrences_from_disk
from search.occurrencesprovider import OccurrencesSearchProvider
from ui.qt import QApplication, QEventLoop, QTimer
from utils.globals import GlobalData

ROOT = Path(__file__).resolve().parents[1]
PROVIDER = ROOT / "codimension" / "search" / "occurrencesprovider.py"


def test_search_again_does_not_call_disk_jedi_on_gui() -> None:
    """Redo must queue the disk lookup instead of calling Jedi on the GUI."""
    text = PROVIDER.read_text(encoding="utf-8")
    start = text.index("def searchAgain")
    end = text.index("def __onSearchAgainFailed")
    body = text[start:end]
    assert "WaitCursor" not in body
    assert "getOccurrences" not in body
    assert "__ensureDiskDriver().request" in body


def test_search_again_shows_report_after_worker(qapp, tmp_path) -> None:
    """searchAgain must resolve disk Jedi on a worker and show the report on GUI."""
    source = tmp_path / "sample.py"
    source.write_text("value = 1\nprint(value)\n", encoding="utf-8")

    previous_main = GlobalData().mainWindow
    GlobalData().mainWindow = types.SimpleNamespace(getWidgetForFileName=lambda _name: None)

    provider = OccurrencesSearchProvider()
    reports: list[tuple] = []
    seen: dict[str, object] = {}
    gui_thread = threading.current_thread()
    loop = QEventLoop()

    class _Viewer:
        def showReport(self, provider_id, result, parameters, search_id):
            reports.append((provider_id, result, parameters, search_id))
            loop.quit()

    original = occurrences_from_disk

    def _tracked(*args, **kwargs):
        seen["thread"] = threading.current_thread()
        seen["gui"] = gui_thread
        return original(*args, **kwargs)

    import autocomplete.jediworker as jediworker

    jediworker.occurrences_from_disk = _tracked  # type: ignore[method-assign]
    try:
        provider.searchAgain(
            "redo-1",
            {
                "name": "value",
                "filename": str(source),
                "line": 1,
                "column": 1,
            },
            _Viewer(),
        )
        QTimer.singleShot(20000, loop.quit)
        loop.exec_()
    finally:
        jediworker.occurrences_from_disk = original  # type: ignore[method-assign]
        provider.shutdown()
        GlobalData().mainWindow = previous_main

    assert "thread" in seen
    assert seen["thread"] is not seen["gui"]
    assert reports
    provider_id, result, parameters, search_id = reports[0]
    assert provider_id == OccurrencesSearchProvider.getName()
    assert search_id == "redo-1"
    assert parameters["filename"] == str(source)
    assert result
    assert result[0].fileName == str(source)
    assert {match.line for match in result[0].matches} >= {1, 2}
    assert QApplication.instance() is qapp
