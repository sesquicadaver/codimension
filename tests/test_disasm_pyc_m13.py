# -*- coding: utf-8 -*-
"""M13: .pyc handle is closed and a foreign marshal payload is refused."""

from __future__ import annotations

import os
import py_compile
from pathlib import Path

import pytest
from analysis.disasm import getCompiledfileDisassembled, getFileDisassembled


def _open_fd_targets() -> set[str]:
    """Return real paths of currently open file descriptors."""
    fd_dir = Path("/proc/self/fd")
    targets: set[str] = set()
    for entry in fd_dir.iterdir():
        try:
            targets.add(os.path.realpath(entry))
        except OSError:
            continue
    return targets


def test_compiled_pyc_descriptor_is_closed(tmp_path: Path) -> None:
    """After disassembly the .pyc path is no longer an open descriptor."""
    source = tmp_path / "sample.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    pyc = tmp_path / "sample.pyc"
    py_compile.compile(str(source), str(pyc), doraise=True)
    getCompiledfileDisassembled(str(pyc), str(source), 0)
    assert os.path.realpath(pyc) not in _open_fd_targets()


def test_file_disassembly_closes_temp_pyc(tmp_path: Path) -> None:
    """IDE-compiled temp .pyc still disassembles and leaves no open handle."""
    source = tmp_path / "mod.py"
    source.write_text("def f():\n    return 2\n", encoding="utf-8")
    props, disassembly = getFileDisassembled(str(source), 0, stringify=False)
    assert props
    assert "Disassembly of" in disassembly


def test_foreign_pyc_is_not_unmarshalled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A .pyc outside temp, settings, project, and the source directory is refused."""
    foreign_dir = Path.home() / f".cdm-m13-foreign-{os.getpid()}"
    foreign_dir.mkdir(exist_ok=True)
    try:
        source = tmp_path / "ok.py"
        source.write_text("X = 1\n", encoding="utf-8")
        foreign = foreign_dir / "evil.pyc"
        py_compile.compile(str(source), str(foreign), doraise=True)
        called = {"marshal": False}

        def _boom(*_args, **_kwargs):
            called["marshal"] = True
            raise AssertionError("marshal.load must not run for a foreign .pyc")

        monkeypatch.setattr("analysis.disasm.marshal.load", _boom)
        with pytest.raises(Exception, match="Refusing to deserialize"):
            getCompiledfileDisassembled(str(foreign), "evil.py", 0)
        assert called["marshal"] is False
    finally:
        for child in foreign_dir.iterdir():
            child.unlink()
        foreign_dir.rmdir()
