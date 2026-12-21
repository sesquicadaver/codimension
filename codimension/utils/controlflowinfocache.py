# -*- coding: utf-8 -*-
#
# codimension - graphics python two-way code editor and analyzer
# Copyright (C) 2026  Codimension
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#

"""Control-flow parse result cache (R113).

Mirrors ``BriefModuleInfoCache``: path → (mtime, control-flow object).
"""

from __future__ import annotations

import logging
import os.path
from collections import OrderedDict
from os.path import exists, getmtime, realpath
from typing import Any

DEFAULT_MAX_ENTRIES = 256


def _parse_control_flow_from_file(path: str) -> Any:
    """Parse via ``core.flow`` so shims / C extensions stay consistent."""
    from core.flow import parse_control_flow_from_file

    return parse_control_flow_from_file(path)


def control_flow_for_display(parent_widget, editor_text, cache=None):
    """Return control flow for the current buffer.

    An unmodified file on disk is read through the control-flow cache.
    A dirty or unsaved buffer is parsed from memory.
    """
    file_name = ""
    modified = True
    if parent_widget is not None:
        try:
            file_name = parent_widget.getFileName() or ""
            modified = bool(parent_widget.isModified())
        except Exception:
            file_name = ""
            modified = True
    if file_name and (not modified) and os.path.isfile(file_name):
        try:
            if cache is None:
                from .analysis_cache import get_control_flow_info_cache

                cache = get_control_flow_info_cache()
            return cache.get(file_name)
        except Exception as exc:
            logging.debug("Control-flow cache unavailable for %s: %s", file_name, exc)
    from cdmcfparser import getControlFlowFromMemory

    return getControlFlowFromMemory(editor_text)


class ControlFlowInfoCache:
    """Provides a control-flow parse cache keyed by absolute path."""

    def __init__(self, max_entries: int = DEFAULT_MAX_ENTRIES) -> None:
        # abs file path → (modification time, control flow)
        self.__cache: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self.__max_entries = max(1, int(max_entries))

    def get(self, path: str) -> Any:
        """Provide the required control-flow object, refreshing on mtime."""
        path = realpath(path)
        try:
            entry = self.__cache[path]
            if not exists(path):
                del self.__cache[path]
                raise Exception("Cannot open " + path)

            last_mod_time = getmtime(path)
            if last_mod_time <= entry[0]:
                self.__cache.move_to_end(path)
                return entry[1]

            info = _parse_control_flow_from_file(path)
            self.__store(path, (last_mod_time, info))
            return info
        except KeyError:
            if not exists(path):
                raise Exception("Cannot open " + path)

            info = _parse_control_flow_from_file(path)
            self.__store(path, (getmtime(path), info))
            return info

    def __store(self, path: str, value: tuple[float, Any]) -> None:
        """Insert or refresh ``path`` and evict the least recently used entry."""
        self.__cache[path] = value
        self.__cache.move_to_end(path)
        while len(self.__cache) > self.__max_entries:
            self.__cache.popitem(last=False)

    def remove(self, path: str) -> None:
        """Remove one file from the map."""
        path = realpath(path)
        self.__cache.pop(path, None)

    def clear(self) -> None:
        """Clear the cache."""
        self.__cache = OrderedDict()

    def __contains__(self, path: str) -> bool:
        """True when ``path`` has a cached entry (no mtime check)."""
        return realpath(path) in self.__cache

    def size(self) -> int:
        """Number of cached paths."""
        return len(self.__cache)
