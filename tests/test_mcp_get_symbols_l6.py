# -*- coding: utf-8 -*-
"""L6: MCP get_symbols filters a large index without copying every record."""

from __future__ import annotations

from pathlib import Path

from core.symbol_index import SymbolIndex, SymbolKind, build_symbol
from mcp_backend import tools
from mcp_backend.policy import WorkspacePolicy
from mcp_backend.session import WorkspaceSession


def _session_with_index(root: Path, index: SymbolIndex) -> WorkspaceSession:
    """Open a session bound to ``root`` and install a prebuilt index."""
    session = WorkspaceSession(policy=WorkspacePolicy(allowed_root=str(root)))
    session.root = str(root)
    session.index = index
    return session


def test_symbols_iterator_filters_without_snapshot() -> None:
    """``symbols`` yields matches and is not a materialized tuple."""
    index = SymbolIndex()
    for i in range(2000):
        index.add(build_symbol(f"fn_{i}", SymbolKind.FUNCTION, "a.py", i, i + 1))
        index.add(build_symbol(f"Cls_{i}", SymbolKind.CLASS, "b.py", i, i + 1))
    streamed = index.symbols(file="b.py", kind=SymbolKind.CLASS)
    assert not isinstance(streamed, (list, tuple))
    matched = list(streamed)
    assert len(matched) == 2000
    assert all(record.kind is SymbolKind.CLASS and record.file == "b.py" for record in matched)
    assert len(index) == 4000


def test_get_symbols_filters_large_index_and_keeps_limit(tmp_path: Path) -> None:
    """File/kind filters and the 500-cap stay in force on a large index."""
    target = tmp_path / "wanted.py"
    target.write_text("class Wanted:\n    pass\n", encoding="utf-8")
    index = SymbolIndex()
    wanted_path = str(target)
    for i in range(1500):
        index.add(build_symbol(f"noise_{i}", SymbolKind.FUNCTION, str(tmp_path / "other.py"), i, i + 1))
        index.add(build_symbol(f"Wanted_{i}", SymbolKind.CLASS, wanted_path, i, i + 1))
    session = _session_with_index(tmp_path, index)

    payload = tools.get_symbols(session, file="wanted.py", kind="class", limit=500)
    assert payload["count"] == 500
    assert payload["truncated"] is True
    assert all(item["kind"] == "class" for item in payload["symbols"])
    assert all(item["file"] == wanted_path for item in payload["symbols"])
    assert payload["symbols"][0]["name"] == "Wanted_0"
    assert payload["symbols"][-1]["name"] == "Wanted_499"

    small = tools.get_symbols(session, file=wanted_path, kind="class", limit=10)
    assert small["count"] == 10
    assert small["truncated"] is True
    assert [item["name"] for item in small["symbols"]] == [f"Wanted_{i}" for i in range(10)]
