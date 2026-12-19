# -*- coding: utf-8 -*-
"""H2: Run Parameters interpreter probe must not go through a shell."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Install cdmpyparser shim before utils.run is imported via the dialog module.
import parsers  # noqa: F401
from ui.runparamsdlg import probe_python3_interpreter


def test_probe_accepts_current_python() -> None:
    """The project interpreter is a Python 3 executable file."""
    assert probe_python3_interpreter(sys.executable) is True


def test_probe_rejects_missing_and_non_file(tmp_path: Path) -> None:
    """A missing path or a directory must not start a process."""
    assert isinstance(probe_python3_interpreter(str(tmp_path / "no-such-python")), str)
    assert isinstance(probe_python3_interpreter(str(tmp_path)), str)


def test_probe_path_with_spaces(tmp_path: Path) -> None:
    """Spaces in the interpreter path stay inside argv, not a shell word split."""
    spaced = tmp_path / "py interpreter"
    os.symlink(sys.executable, spaced)
    assert probe_python3_interpreter(str(spaced)) is True


def test_shell_metacharacters_do_not_run_commands(tmp_path: Path) -> None:
    """``;`` and ``$(...)`` in the path must not execute extra commands."""
    marker = tmp_path / "pwned"
    semicolon = f"{sys.executable}; touch {marker}"
    substitution = f"{sys.executable}$(touch {marker})"
    assert isinstance(probe_python3_interpreter(semicolon), str)
    assert isinstance(probe_python3_interpreter(substitution), str)
    assert not marker.exists()


def test_runparamsdlg_source_has_no_shell_probe() -> None:
    """The dialog module must not concatenate the interpreter into a shell line."""
    source = Path(__file__).resolve().parents[1] / "codimension" / "ui" / "runparamsdlg.py"
    text = source.read_text(encoding="utf-8")
    assert "useShell=True" not in text
    assert "path + ' -c" not in text
