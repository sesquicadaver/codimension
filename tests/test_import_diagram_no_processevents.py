# -*- coding: utf-8 -*-
"""Import-diagram parse runs on a worker and does not pump processEvents."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "codimension" / "diagram" / "importsdgm.py"


def test_import_diagram_progress_does_not_call_process_events() -> None:
    """The progress dialog must not re-enter the GUI loop while parsing."""
    text = SOURCE.read_text(encoding="utf-8")
    assert "QApplication.processEvents" not in text
    assert ".processEvents(" not in text
    assert "class _ImportParseWorker" in text
    assert "self.__parseWorker" in text
    assert "def __parseNext" not in text
