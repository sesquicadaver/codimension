# -*- coding: utf-8 -*-
"""Import-diagram parse yields with QTimer and does not pump processEvents."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "codimension" / "diagram" / "importsdgm.py"


def test_import_diagram_progress_does_not_call_process_events() -> None:
    """The progress dialog must not re-enter the GUI loop while parsing."""
    text = SOURCE.read_text(encoding="utf-8")
    assert "QApplication.processEvents" not in text
    assert ".processEvents(" not in text
    assert "QTimer.singleShot(0, self.__parseNext)" in text
    assert "def __parseNext" in text
    assert "self.__addSingleFileToDataModel(info, fName)" in text
    assert "self.__addSingleFileToDataModel(info, self.__path)" in text
