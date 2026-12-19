# -*- coding: utf-8 -*-
"""M10: brief and flow caches evict the oldest entry past the cap."""

from __future__ import annotations

from pathlib import Path

import parsers  # noqa: F401
from utils.analysis_cache import (
    ensure_default_analysis_caches,
    get_brief_module_info_cache,
    get_control_flow_info_cache,
    invalidate_analysis_caches,
    reset_analysis_cache_registry_for_tests,
)
from utils.briefmodinfocache import BriefModuleInfoCache
from utils.controlflowinfocache import ControlFlowInfoCache


def _write_modules(tmp_path: Path, count: int) -> list[Path]:
    paths = []
    for index in range(count):
        path = tmp_path / ("mod%s.py" % index)
        path.write_text("x = %s\n" % index, encoding="utf-8")
        paths.append(path)
    return paths


def test_brief_cache_evicts_oldest_after_cap(tmp_path: Path) -> None:
    """The least recently used brief entry is dropped when the cap is exceeded."""
    paths = _write_modules(tmp_path, 3)
    cache = BriefModuleInfoCache(max_entries=2)
    cache.get(str(paths[0]))
    cache.get(str(paths[1]))
    cache.get(str(paths[0]))  # paths[0] becomes most recently used
    cache.get(str(paths[2]))
    assert cache.size() == 2
    assert paths[1] not in cache
    assert paths[0] in cache
    assert paths[2] in cache


def test_flow_cache_evicts_oldest_after_cap(tmp_path: Path) -> None:
    """The least recently used flow entry is dropped when the cap is exceeded."""
    paths = _write_modules(tmp_path, 3)
    cache = ControlFlowInfoCache(max_entries=2)
    cache.get(str(paths[0]))
    cache.get(str(paths[1]))
    cache.get(str(paths[2]))
    assert cache.size() == 2
    assert paths[0] not in cache
    assert paths[1] in cache
    assert paths[2] in cache


def test_project_invalidate_clears_brief_and_flow(tmp_path: Path) -> None:
    """Project unload uses invalidate_analysis_caches('project') for both caches."""
    reset_analysis_cache_registry_for_tests()
    ensure_default_analysis_caches()
    path = tmp_path / "mod.py"
    path.write_text("def hello():\n    return 1\n", encoding="utf-8")
    brief = get_brief_module_info_cache()
    flow = get_control_flow_info_cache()
    brief.get(str(path))
    flow.get(str(path))
    assert brief.size() == 1
    assert flow.size() == 1

    notified = invalidate_analysis_caches("project")
    assert notified == 2
    assert brief.size() == 0
    assert flow.size() == 0
    reset_analysis_cache_registry_for_tests()
