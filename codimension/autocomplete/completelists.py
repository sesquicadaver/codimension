# -*- coding: utf-8 -*-
#
# codimension - graphics python two-way code editor and analyzer
# Copyright (C) 2010-2017  Sergey Satskiy <sergey.satskiy@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#

"""Utilities to build completeion lists to suggest to the user"""

import logging
import os
import os.path
import sys
import threading

import jedi
from jedi.api.project import Project
from ui.qt import QDir
from utils.fileutils import getFileContent
from utils.globals import GlobalData

from .bufferutils import getEditorTags

# Global variables to avoid creating a jedi project every time
jediProject = None
_jedi_tls = threading.local()


def snapshot_jedi_environment():
    """Capture project paths and ``sys.path`` on the GUI thread for a worker."""
    project = GlobalData().project
    if project.isLoaded():
        j_path = project.getProjectDir()
        added_paths = []
        for path in project.getImportDirsAsAbsolutePaths():
            if path not in added_paths:
                added_paths.append(path)
        if j_path not in added_paths:
            added_paths.append(j_path)
    else:
        j_path = os.path.realpath(QDir.homePath())
        added_paths = []
    sys_path = GlobalData().originalSysPath
    if not sys_path:
        sys_path = sys.path
    return {
        "jPath": j_path,
        "addedPaths": list(added_paths),
        "sysPath": list(sys_path),
        "homePath": os.path.realpath(QDir.homePath()),
    }


def apply_jedi_environment(env):
    """Install a GUI-captured Jedi environment on the current thread."""
    _jedi_tls.env = dict(env) if env else None
    _jedi_tls.project = None


def clear_jedi_environment():
    """Drop the thread-local Jedi environment after a worker finishes."""
    _jedi_tls.env = None
    _jedi_tls.project = None


def _project_from_env(env):
    """Build a Jedi ``Project`` from a snapshot dict."""
    return Project(
        env["jPath"],
        sys_path=list(env.get("sysPath") or sys.path),
        added_sys_path=list(env.get("addedPaths") or []),
    )


def getJediProject(force=False):
    """Provides a jedi project"""
    global jediProject

    env = getattr(_jedi_tls, "env", None)
    if env is not None:
        cached = getattr(_jedi_tls, "project", None)
        if force or cached is None:
            _jedi_tls.project = _project_from_env(env)
        return _jedi_tls.project

    if force or jediProject is None:
        snap = snapshot_jedi_environment()
        jediProject = _project_from_env(snap)

    return jediProject


def getJediScript(code, srcPath):
    """Provides the jedi Script object considering the current project"""
    if not os.path.isabs(srcPath):
        env = getattr(_jedi_tls, "env", None)
        home = env["homePath"] if env and env.get("homePath") else os.path.realpath(QDir.homePath())
        srcPath = home + os.path.sep + srcPath
    return jedi.Script(code=code, path=srcPath, project=getJediProject())


def signatures_from_snapshot(text, fileName, line, pos):
    """Return serializable call signatures for a buffer snapshot."""
    try:
        script = getJediScript(text, fileName)
        raw = script.get_signatures(line=line + 1, column=pos)
    except Exception as exc:
        logging.error("jedi library failed to provide call signatures: " + str(exc))
        return []
    result = []
    for signature in raw:
        params = []
        for param in signature.params:
            description = param.description
            prefix = len(param.type) + 1
            params.append(description[prefix:] if len(description) > prefix else description)
        bracket = signature.bracket_start or (line + 1, pos)
        result.append(
            {
                "name": signature.name,
                "params": params,
                "index": signature.index,
                "bracket_start": (bracket[0], bracket[1]),
            }
        )
    return result


def getCallSignatures(editor, fileName):
    """Provides a list of call signatures"""
    line, pos = editor.cursorPosition
    return signatures_from_snapshot(editor.text, fileName, line, pos)


def definitions_from_snapshot(text, fileName, line, pos):
    """Return definition records for a buffer snapshot."""
    result = []
    try:
        script = getJediScript(text, fileName)
        definitions = script.infer(line=line + 1, column=pos)

        # Filter out those on which there is no way to jump
        for definition in definitions:
            path = definition.module_path
            if definition.line is None or definition.column is None:
                continue
            if path is None and definition.in_builtin_module():
                continue
            result.append(
                [
                    path if path else fileName,
                    definition.line,
                    definition.column,
                    definition.type,
                    definition.docstring(),
                    definition.module_name,
                ]
            )
    except Exception as exc:
        logging.error("jedi library failed to provide definitions: " + str(exc))
    return result


def getDefinitions(editor, fileName):
    """Provides the definition location or None"""
    line, pos = editor.cursorPosition
    return definitions_from_snapshot(editor.text, fileName, line, pos)


def occurrences_from_snapshot(text, fileName, line, pos):
    """Return occurrence records for a buffer snapshot.

    ``line`` and ``pos`` are 0-based, matching the other Jedi snapshot helpers.
    Each record is a dict with ``name``, ``line``, and ``module_path``.
    """
    try:
        script = getJediScript(text, fileName)
        references = script.get_references(line=line + 1, column=pos)
    except Exception as exc:
        logging.error("jedi library failed to provide usages: " + str(exc))
        return []
    result = []
    for definition in references:
        path = definition.module_path
        result.append(
            {
                "name": definition.name,
                "line": definition.line,
                "module_path": str(path) if path else None,
            }
        )
    return result


def occurrences_from_disk(fileName, line, pos):
    """Return occurrence records for a file on disk.

    ``line`` is 1-based. ``pos`` is the column used by browser and
    search-again callers; it is decremented when greater than zero, matching
    ``getOccurrences(None, ...)``.
    """
    if pos is not None and pos > 0:
        pos -= 1
    try:
        text = getFileContent(fileName)
    except Exception as exc:
        logging.error("Cannot read file " + fileName + ": " + str(exc))
        return []
    try:
        script = getJediScript(text, fileName)
        references = script.get_references(line=line, column=pos)
    except Exception as exc:
        logging.error("jedi library failed to provide usages: " + str(exc))
        return []
    result = []
    for definition in references:
        path = definition.module_path
        result.append(
            {
                "name": definition.name,
                "line": definition.line,
                "module_path": str(path) if path else None,
            }
        )
    return result


def getOccurrences(editor, fileName, line=None, pos=None):
    """Provides occurences for the current editor position"""
    if editor is not None:
        line, pos = editor.cursorPosition
        text = editor.text
        return occurrences_from_snapshot(text, fileName, line, pos)

    if pos > 0:
        pos -= 1
    try:
        text = getFileContent(fileName)
    except Exception as exc:
        logging.error("Cannot read file " + fileName + ": " + str(exc))
        return []

    # Disk callers pass a 1-based line and a 1-based column that was already
    # decremented above. Keep that contract and return Jedi definition objects.
    try:
        script = getJediScript(text, fileName)
        return script.get_references(line=line, column=pos)
    except Exception as exc:
        logging.error("jedi library failed to provide usages: " + str(exc))
    return []


def completion_from_snapshot(text, fileName, line, pos, fallback_words=None):
    """Return Jedi completion names for a buffer snapshot.

    ``fallback_words`` is used when Jedi returns nothing. Callers on the GUI
    thread should collect editor tags before handing the snapshot to a worker.
    """
    items = []
    try:
        script = getJediScript(text, fileName)
        for item in script.complete(line=line + 1, column=pos):
            items.append(item.name)
    except Exception as exc:
        logging.error("jedi library could not provide completions: " + str(exc))

    if items:
        return items
    return list(fallback_words or [])


def getCompletionList(editor, fileName):
    """Provides a list for completion"""
    if not editor.isPythonBuffer():
        return list(getEditorTags(editor))

    line, pos = editor.cursorPosition
    return completion_from_snapshot(
        editor.text,
        fileName,
        line,
        pos,
        fallback_words=list(getEditorTags(editor)),
    )
