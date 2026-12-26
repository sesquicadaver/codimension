# -*- coding: utf-8 -*-
"""M14: bundled pylint is 4.x and IDE text output still parses."""

from __future__ import annotations

import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_MSG = re.compile(r"^[CRWE]+([0-9]{4})?:")


def test_bundled_pylint_is_4x() -> None:
    """Runtime pin moved off pylint 2.5.3."""
    assert version("pylint").startswith("4.")


def test_pylint_text_output_matches_driver_parser(tmp_path: Path) -> None:
    """``--msg-template`` lines still match the plugin driver regexp."""
    source = tmp_path / "sample.py"
    source.write_text("x = 1\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pylint",
            "--rcfile",
            str(ROOT / ".pylintrc"),
            "--output-format",
            "text",
            "--msg-template",
            "{msg_id}:{line:3d},{column}: {obj}: {msg}",
            str(source),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    lines = [line for line in result.stdout.splitlines() if _MSG.match(line)]
    assert lines, result.stdout + result.stderr
    assert any(line.startswith("C0114:") for line in lines)
