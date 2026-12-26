# -*- coding: utf-8 -*-
"""H1: debugger variable strings are decoded with literal_eval, never eval."""

from __future__ import annotations

import ast
from pathlib import Path

from debugger.variablesbrowser import decode_debugger_string_repr


def test_decode_plain_string_repr() -> None:
    """A normal debuggee repr must round-trip to the original text."""
    assert decode_debugger_string_repr(repr("hello")) == "hello"
    assert decode_debugger_string_repr(repr("a\nb")) == "a\nb"


def test_decode_rejects_non_string_literal() -> None:
    """Numbers and containers are not debugger string values."""
    assert decode_debugger_string_repr("123") is None
    assert decode_debugger_string_repr("['x']") is None


def test_malicious_repr_is_not_executed(tmp_path: Path) -> None:
    """A crafted protocol string must not run code in the IDE process."""
    marker = tmp_path / "executed"
    payload = f"__import__('pathlib').Path({str(marker)!r}).write_text('pwned')"
    assert decode_debugger_string_repr(payload) is None
    assert not marker.exists()


def test_variablesbrowser_source_has_no_eval() -> None:
    """The IDE-side variables browser must not call builtin eval."""
    source = Path(__file__).resolve().parents[1] / "codimension" / "debugger" / "variablesbrowser.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "eval":
            raise AssertionError("variablesbrowser.py still calls eval()")
