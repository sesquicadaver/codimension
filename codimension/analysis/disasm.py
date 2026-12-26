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

"""Disassembling files and buffers"""

import binascii
import dis
import marshal
import os
import os.path
import platform
import py_compile
import struct
import sys
import tempfile
import time
from io import StringIO
from types import CodeType

from utils.fileutils import makeTempFile, saveToFile

OPT_NO_OPTIMIZATION = 0
OPT_OPTIMIZE_ASSERT = 1
OPT_OPTIMIZE_DOCSTRINGS = 2
MAX_PYC_BYTES = 32 * 1024 * 1024

_CONVERSION = {
    OPT_NO_OPTIMIZATION: "no optimization",
    OPT_OPTIMIZE_ASSERT: "assert optimization",
    OPT_OPTIMIZE_DOCSTRINGS: "assert + docstring optimization",
}


def optToString(optimization):
    """Converts optimization into a string"""
    try:
        return _CONVERSION[optimization]
    except KeyError:
        return "unknown optimization"


def safeUnlink(path):
    """No exception unlink"""
    try:
        os.unlink(path)
    except OSError:
        pass


def getCodeDisassembly(code):
    """Provides disassembly of one code object, without nested objects."""
    fileLikeObject = StringIO()
    # depth=0 keeps nested bodies out of this listing. The recursive walk
    # prints each code object once under its qualified name.
    dis.dis(code, file=fileLikeObject, depth=0)
    fileLikeObject.seek(0)
    return fileLikeObject.read()


def recursiveDisassembly(codeObject, name=None, seen=None):
    """Disassemble ``codeObject`` and every nested code object once.

    ``seen`` holds ``id(codeObject)`` values for this walk only. Short
    ``co_name`` values are not used as the visited key, so two methods named
    ``helper`` in different classes both appear, and a later module in the
    same process is not skipped because an earlier module used the same name.
    """
    if seen is None:
        seen = set()
    marker = id(codeObject)
    if marker in seen:
        return ""
    seen.add(marker)

    what = "module" if name is None else name
    disassembly = getCodeDisassembly(codeObject)
    res = "\n\nDisassembly of " + what + ":\n" + disassembly
    for item in codeObject.co_consts:
        if isinstance(item, CodeType):
            itemName = item.co_name
            if name:
                itemName = name + "." + itemName
            res += recursiveDisassembly(item, itemName, seen)
    return res


# The idea is taken from here:
# https://stackoverflow.com/questions/11141387/given-a-python-pyc-file-is-there-a-tool-that-let-me-view-the-bytecode
# https://stackoverflow.com/questions/32562163/how-can-i-understand-a-pyc-file-content
def _path_is_under(path, root):
    """True when ``path`` resolves inside ``root`` (or is ``root`` itself)."""
    if not path or not root:
        return False
    real = os.path.realpath(path)
    root_real = os.path.realpath(root)
    try:
        return os.path.commonpath([real, root_real]) == root_real
    except ValueError:
        return False


def allowed_pyc_roots():
    """Directories whose ``.pyc`` files may be unmarshalled in the IDE process.

    Includes the process temp directory (IDE compile output), the settings
    directory, and the loaded project root when one is open.
    """
    roots = [tempfile.gettempdir()]
    try:
        from utils.settings import SETTINGS_DIR

        if SETTINGS_DIR:
            roots.append(SETTINGS_DIR)
    except Exception:
        pass
    try:
        from utils.globals import GlobalData

        project = GlobalData().project
        if project is not None and project.isLoaded():
            project_dir = project.getProjectDir()
            if project_dir:
                roots.append(project_dir)
    except Exception:
        pass
    return roots


def assert_allowed_pyc_path(pyc_path, py_path=None):
    """Refuse marshal of a ``.pyc`` that is outside the buffer, project, or temp.

    ``py_path`` is the companion source path. When it is absolute, a ``.pyc``
    sitting next to that source is treated as belonging to the current buffer.
    """
    real = os.path.realpath(pyc_path)
    for root in allowed_pyc_roots():
        if _path_is_under(real, root):
            return
    if py_path and os.path.isabs(str(py_path)):
        parent = os.path.dirname(os.path.realpath(py_path))
        if parent and _path_is_under(real, parent):
            return
    raise Exception(
        "Refusing to deserialize .pyc outside the current buffer, project, or IDE temp directory: " + str(pyc_path)
    )


def getCompiledfileDisassembled(pycPath, pyPath, optimization, forBuffer=False):
    """Reads the .pyc file and provides the plain text disassembly"""
    props = [("Python version", platform.python_version()), ("Python interpreter path", sys.executable)]

    assert_allowed_pyc_path(pycPath, pyPath)

    # Python 3.7+ .pyc header: magic (4) + flags (4) + timestamp (4) + size (4)
    with open(pycPath, "rb") as pycFile:
        magic = pycFile.read(4)
        pycFile.read(4)  # flags (unused)
        timestamp = pycFile.read(4)
        size = pycFile.read(4)
        size = struct.unpack("I", size)[0]
        code = marshal.load(pycFile)  # nosec B302
    magic = binascii.hexlify(magic).decode("utf-8")
    timestamp = time.asctime(time.localtime(struct.unpack("I", timestamp)[0]))

    # In terpreter magic is not really interesting because the version
    # and path are already provided. So suppress them
    # props.append(('Interpreter magic', magic))
    # props.append(('Interpreter timestamp', timestamp))

    bufferSpec = ""
    if forBuffer:
        bufferSpec = " (unsaved buffer)"
    props.append(("Python module", pyPath + bufferSpec))
    props.append(("Optimization", optToString(optimization)))

    disassembly = recursiveDisassembly(code)

    return props, disassembly


def _stringify(props, disassembly):
    """Combines the properties and disassembly into one string"""
    result = "-" * 80
    for item in props:
        result += "\n" + item[0] + ": " + item[1]
    result += "\n" + "-" * 80
    result += disassembly
    return result


def _getFileDisassembled(path, optimization):
    """Dsassembles a file"""
    if not os.path.exists(path):
        raise Exception("Cannot find " + path + " to disassemble")
    if not os.access(path, os.R_OK):
        raise Exception("No read permissions for " + path)

    tempPycFile = makeTempFile(suffix=".pyc")
    try:
        py_compile.compile(path, tempPycFile, doraise=True, optimize=optimization)
    except Exception as exc:
        safeUnlink(tempPycFile)
        raise Exception("Cannot disassemble file " + path + ": " + str(exc))

    try:
        props, disassembly = getCompiledfileDisassembled(tempPycFile, path, optimization)
    except Exception:
        safeUnlink(tempPycFile)
        raise

    safeUnlink(tempPycFile)
    return props, disassembly


def getFileDisassembled(path, optimization, stringify=True):
    """Dsassembles a file"""
    props, disassembly = _getFileDisassembled(path, optimization)
    if stringify:
        return _stringify(props, disassembly)
    return props, disassembly


def _getBufferDisassembled(content, encoding, path, optimization):
    """Disassembles a memory buffer"""
    tempSrcFile = makeTempFile(suffix=".py")
    tempPycFile = makeTempFile(suffix=".pyc")

    try:
        saveToFile(tempSrcFile, content, allowException=True, enc=encoding)
        py_compile.compile(tempSrcFile, tempPycFile, path, doraise=True, optimize=optimization)
    except Exception:
        safeUnlink(tempSrcFile)
        safeUnlink(tempPycFile)
        raise

    try:
        props, disassembly = getCompiledfileDisassembled(tempPycFile, path, optimization, True)
    except Exception:
        safeUnlink(tempSrcFile)
        safeUnlink(tempPycFile)
        raise

    safeUnlink(tempSrcFile)
    safeUnlink(tempPycFile)
    if path:
        return props, disassembly.replace('file "' + path + '",', 'unsaved buffer "' + path + '",')
    return props, disassembly


def getBufferDisassembled(content, encoding, path, optimization, stringify=True):
    """Disassembles a memory buffer"""
    props, disassembly = _getBufferDisassembled(content, encoding, path, optimization)
    if stringify:
        return _stringify(props, disassembly)
    return props, disassembly


def getCompiledfileBinary(pycPath, pyPath, optimization, forBuffer=False):
    """Reads the .pyc file and provides the plain text disassembly"""
    props = [("Python version", platform.python_version()), ("Python interpreter path", sys.executable)]

    assert_allowed_pyc_path(pycPath, pyPath)
    size = os.path.getsize(pycPath)
    if size > MAX_PYC_BYTES:
        raise Exception("Refusing to read .pyc larger than " + str(MAX_PYC_BYTES) + " bytes: " + str(pycPath))
    with open(pycPath, "rb") as pycFile:
        content = pycFile.read(MAX_PYC_BYTES + 1)
    if len(content) > MAX_PYC_BYTES:
        raise Exception("Refusing to read .pyc larger than " + str(MAX_PYC_BYTES) + " bytes: " + str(pycPath))

    # Python 3.7+ .pyc header: magic (4) + flags (4) + timestamp (4) + size (4)
    magic = content[0:4]
    timestamp = content[8:12]

    magic = binascii.hexlify(magic).decode("utf-8")
    timestamp = time.asctime(time.localtime(struct.unpack("I", timestamp)[0]))

    # Interpreter magic is not really interesting because the version
    # and path are already provided. So suppress them
    # props.append(('Interpreter magic', magic))
    # props.append(('Interpreter timestamp', timestamp))

    bufferSpec = ""
    if forBuffer:
        bufferSpec = " (unsaved buffer)"
    props.append(("Python module", pyPath + bufferSpec))
    props.append(("Optimization", optToString(optimization)))

    return props, content


def getFileBinary(path, optimization):
    """Provides the binary pyc content"""
    if not os.path.exists(path):
        raise Exception("Cannot find " + path + " to provide binary")
    if not os.access(path, os.R_OK):
        raise Exception("No read permissions for " + path)

    tempPycFile = makeTempFile(suffix=".pyc")
    try:
        py_compile.compile(path, tempPycFile, doraise=True, optimize=optimization)
    except Exception as exc:
        safeUnlink(tempPycFile)
        raise Exception("Cannot provide binary for file " + path + ": " + str(exc))

    try:
        props, content = getCompiledfileBinary(tempPycFile, path, optimization)
    except Exception:
        safeUnlink(tempPycFile)
        raise

    safeUnlink(tempPycFile)
    return props, content


def getBufferBinary(content, encoding, path, optimization):
    """Provides the binary pyc content"""
    tempSrcFile = makeTempFile(suffix=".py")
    tempPycFile = makeTempFile(suffix=".pyc")

    try:
        saveToFile(tempSrcFile, content, allowException=True, enc=encoding)
        py_compile.compile(tempSrcFile, tempPycFile, path, doraise=True, optimize=optimization)
    except Exception:
        safeUnlink(tempSrcFile)
        safeUnlink(tempPycFile)
        raise

    try:
        props, content = getCompiledfileBinary(tempPycFile, path, optimization, True)
    except Exception:
        safeUnlink(tempSrcFile)
        safeUnlink(tempPycFile)
        raise

    safeUnlink(tempSrcFile)
    safeUnlink(tempPycFile)
    return props, content
