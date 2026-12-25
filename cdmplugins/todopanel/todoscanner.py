# -*- coding: utf-8 -*-
#
# codimension - graphics python two-way code editor and analyzer
# Copyright (C) 2025  Codimension
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#

"""TODO/FIXME/XXX/HACK scanner.

Scans Python files for marker comments. No external dependencies.
"""

import os.path
import re
import time

# Match TODO, FIXME, XXX, HACK (case-insensitive) followed by optional : and text
_TODO_PATTERN = re.compile(
    r"\b(TODO|FIXME|XXX|HACK)\b\s*:?\s*(.*)$",
    re.IGNORECASE,
)

# Same trees as project_scan packaging artifacts and dependency-manifest skip dirs.
_SKIP_DIR_NAMES = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".cvs",
        ".venv",
        "venv",
        "env",
        "__pycache__",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "node_modules",
    }
)
_TOP_LEVEL_SKIP_DIRS = frozenset({"build", "dist", "htmlcov", ".eggs"})
MAX_SCAN_FILES = 5000
MAX_SCAN_SECONDS = 15.0
MAX_SCAN_FILE_BYTES = 1 * 1024 * 1024


def _should_skip_dirname(name, *, at_root):
    """True when a directory basename must not be entered during a walk."""
    if name in _SKIP_DIR_NAMES:
        return True
    if name.endswith(".egg-info"):
        return True
    if at_root and name in _TOP_LEVEL_SKIP_DIRS:
        return True
    return False


def scan_file(file_path, encoding="utf-8"):
    """Scan a single file for TODO markers.

    Returns list of dicts: {line, tag, text}. Missing files yield an empty
    list. Other I/O errors propagate so the panel can report them. Files
    larger than ``MAX_SCAN_FILE_BYTES`` are skipped.
    """
    results = []
    if not file_path or not os.path.isfile(file_path):
        return results
    size = os.path.getsize(file_path)
    if size > MAX_SCAN_FILE_BYTES:
        return results
    with open(file_path, encoding=encoding, errors="replace") as f:
        for line_no, line in enumerate(f, 1):
            match = _TODO_PATTERN.search(line)
            if match:
                tag = match.group(1).upper()
                text = (match.group(2) or "").strip()
                results.append({"line": line_no, "tag": tag, "text": text})
    return results


def scan_project(project, encoding="utf-8", max_files=MAX_SCAN_FILES, max_seconds=MAX_SCAN_SECONDS):
    """Scan project Python files for TODO markers.

    project: CodimensionProject instance with isLoaded(), getProjectDir(), filesList
    Stops after ``max_files`` Python files or ``max_seconds`` of wall time.
    File errors propagate to the caller.

    Returns list of dicts: {file, line, tag, text}
    """
    if not project.isLoaded():
        return []

    project_dir = project.getProjectDir()
    if not project_dir or not os.path.isdir(project_dir):
        return []

    all_results = []
    started = time.monotonic()
    files_seen = 0
    file_limit = max(0, int(max_files))
    time_limit = max(0.0, float(max_seconds))
    for item in project.filesList:
        if files_seen >= file_limit:
            break
        if time.monotonic() - started > time_limit:
            break
        if item.endswith(os.path.sep):
            continue
        if not item.lower().endswith(".py"):
            continue
        full_path = item if os.path.isabs(item) else os.path.normpath(project_dir + item)
        if not os.path.isfile(full_path):
            continue
        files_seen += 1
        for hit in scan_file(full_path, encoding):
            hit["file"] = full_path
            all_results.append(hit)
    return all_results


def scan_directory(
    dir_path,
    encoding="utf-8",
    max_files=MAX_SCAN_FILES,
    max_seconds=MAX_SCAN_SECONDS,
):
    """Scan a directory recursively for Python files with TODO markers.

    Skips venv, VCS, cache, and packaging trees. Stops after ``max_files``
    Python files or ``max_seconds`` of wall time so an unopened-project walk
    cannot run without bound.

    Returns list of dicts: {file, line, tag, text}
    """
    if not dir_path or not os.path.isdir(dir_path):
        return []

    all_results = []
    started = time.monotonic()
    files_seen = 0
    root_norm = os.path.normpath(dir_path)
    file_limit = max(0, int(max_files))
    time_limit = max(0.0, float(max_seconds))

    for root, dirs, files in os.walk(dir_path):
        if time.monotonic() - started > time_limit:
            break
        at_root = os.path.normpath(root) == root_norm
        dirs[:] = [name for name in dirs if not _should_skip_dirname(name, at_root=at_root)]
        for name in files:
            if files_seen >= file_limit:
                return all_results
            if time.monotonic() - started > time_limit:
                return all_results
            if not name.lower().endswith(".py"):
                continue
            files_seen += 1
            full_path = os.path.join(root, name)
            for hit in scan_file(full_path, encoding):
                hit["file"] = full_path
                all_results.append(hit)
    return all_results


def scan_single_file(file_path, encoding="utf-8"):
    """Scan a single file for TODO markers.

    Returns list of dicts: {file, line, tag, text}
    """
    if not file_path or not os.path.isfile(file_path):
        return []
    results = []
    for hit in scan_file(file_path, encoding):
        hit["file"] = file_path
        results.append(hit)
    return results
