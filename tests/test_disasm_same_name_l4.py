# -*- coding: utf-8 -*-
"""L4: same short code-object names are both disassembled."""

from __future__ import annotations

from pathlib import Path

import parsers  # noqa: F401
from analysis.disasm import getFileDisassembled, recursiveDisassembly


def _assert_returns_const(text: str, value: int) -> None:
    """Python 3.10/3.11 emit LOAD_CONST; 3.12+ emit RETURN_CONST for ``return N``."""
    token = f"({value})"
    assert token in text
    assert "LOAD_CONST" in text or "RETURN_CONST" in text


def test_same_method_name_in_two_classes_is_kept(tmp_path: Path) -> None:
    """Both ``helper`` bodies must appear under qualified headers."""
    source = tmp_path / "same.py"
    source.write_text(
        "class A:\n"
        "    def helper(self):\n"
        "        return 1\n"
        "class B:\n"
        "    def helper(self):\n"
        "        return 2\n",
        encoding="utf-8",
    )
    _props, text = getFileDisassembled(str(source), 0, stringify=False)
    assert "Disassembly of A.helper:" in text
    assert "Disassembly of B.helper:" in text
    helper_a = text.split("Disassembly of A.helper:", 1)[1].split("Disassembly of ", 1)[0]
    helper_b = text.split("Disassembly of B.helper:", 1)[1].split("Disassembly of ", 1)[0]
    _assert_returns_const(helper_a, 1)
    _assert_returns_const(helper_b, 2)


def test_second_module_with_same_short_name_is_not_skipped() -> None:
    """A later walk must not inherit visited names from an earlier module."""
    first = compile("def helper():\n    return 1\n", "one.py", "exec")
    second = compile("def helper():\n    return 2\n", "two.py", "exec")
    recursiveDisassembly(first)
    text = recursiveDisassembly(second)
    assert "Disassembly of helper:" in text
    helper = text.split("Disassembly of helper:", 1)[1]
    _assert_returns_const(helper, 2)
