# -*- coding: utf-8 -*-
"""M8: clean on-disk files reuse controlFlowInfoCache."""

from __future__ import annotations

import parsers  # noqa: F401
from cdmcfparser import getControlFlowFromMemory
from utils.analysis_cache import (
    get_control_flow_info_cache,
    reset_analysis_cache_registry_for_tests,
)
from utils.controlflowinfocache import control_flow_for_display


class _Parent:
    def __init__(self, path: str, modified: bool) -> None:
        self._path = path
        self._modified = modified

    def getFileName(self) -> str:
        return self._path

    def isModified(self) -> bool:
        return self._modified


def test_clean_file_does_not_reparse_buffer(tmp_path, monkeypatch) -> None:
    """Showing a clean file twice must not parse the editor buffer."""
    reset_analysis_cache_registry_for_tests()
    cache = get_control_flow_info_cache()
    cache.clear()

    source = tmp_path / "clean.py"
    source.write_text("def foo():\n    return 1\n", encoding="utf-8")
    parent = _Parent(str(source), modified=False)

    memory_calls = {"n": 0}

    def _count_memory(text):
        memory_calls["n"] += 1
        return getControlFlowFromMemory(text)

    monkeypatch.setattr("cdmcfparser.getControlFlowFromMemory", _count_memory)

    first = control_flow_for_display(parent, source.read_text(encoding="utf-8"), cache=cache)
    second = control_flow_for_display(parent, source.read_text(encoding="utf-8"), cache=cache)

    assert memory_calls["n"] == 0
    assert first is second
    assert cache.size() == 1


def test_dirty_buffer_parses_memory(tmp_path, monkeypatch) -> None:
    """A modified buffer still goes through getControlFlowFromMemory."""
    reset_analysis_cache_registry_for_tests()
    cache = get_control_flow_info_cache()

    source = tmp_path / "dirty.py"
    source.write_text("x = 1\n", encoding="utf-8")
    parent = _Parent(str(source), modified=True)

    memory_calls = {"n": 0}

    def _count_memory(text):
        memory_calls["n"] += 1
        return getControlFlowFromMemory(text)

    monkeypatch.setattr("cdmcfparser.getControlFlowFromMemory", _count_memory)
    control_flow_for_display(parent, "x = 2\n", cache=cache)
    assert memory_calls["n"] == 1
