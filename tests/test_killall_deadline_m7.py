# -*- coding: utf-8 -*-
"""M7: RunManager.killAll must return even if a process never finishes."""

from __future__ import annotations

import time

import parsers  # noqa: F401
from utils.runmanager import RunManager


class _HungWrapper:
    """Redirected process stand-in that ignores stop()."""

    def __init__(self) -> None:
        self.redirected = True
        self.stop_calls = 0

    def stop(self) -> None:
        self.stop_calls += 1


class _Item:
    def __init__(self, wrapper: _HungWrapper) -> None:
        self.procWrapper = wrapper


def test_killall_returns_when_process_never_finishes(qapp) -> None:
    """A hung redirected process must not keep killAll waiting forever."""
    manager = RunManager.__new__(RunManager)
    wrapper = _HungWrapper()
    manager._RunManager__processes = [_Item(wrapper)]

    started = time.monotonic()
    RunManager.killAll(manager, timeout_sec=0.2)
    elapsed = time.monotonic() - started

    assert wrapper.stop_calls >= 1
    assert elapsed < 2.0
    assert elapsed >= 0.15
