# -*- coding: utf-8 -*-
"""scopeitems docstring span helpers used by hide-decorators scroll restore."""

from __future__ import annotations

from types import SimpleNamespace

from flowui.scopeitems import _docstringAbsRange, _docstringLineRange


def test_docstring_helpers_prefer_frag_spans() -> None:
    """Direct beginLine/begin on the frag win over body."""
    frag = SimpleNamespace(beginLine=2, endLine=4, begin=10, end=40, body=None)
    assert _docstringLineRange(frag) == (2, 4)
    assert _docstringAbsRange(frag) == (10, 40)


def test_docstring_helpers_fall_back_to_body() -> None:
    """Missing frag spans still resolve from body for scroll restore."""
    body = SimpleNamespace(beginLine=3, endLine=5, begin=12, end=50)
    frag = SimpleNamespace(body=body)
    assert _docstringLineRange(frag) == (3, 5)
    assert _docstringAbsRange(frag) == (12, 50)


def test_docstring_helpers_none_when_spans_missing() -> None:
    """A frag without spans or body must not raise."""
    assert _docstringLineRange(None) == (None, None)
    assert _docstringAbsRange(SimpleNamespace()) == (None, None)
