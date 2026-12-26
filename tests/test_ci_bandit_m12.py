# -*- coding: utf-8 -*-
"""M12: CI Bandit gate is medium, smoke hard-exit stays, required tests exist."""

from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_CI = _ROOT / ".github" / "workflows" / "ci.yml"


def _ci_text() -> str:
    """Return the CI workflow source."""
    return _CI.read_text(encoding="utf-8")


def test_ci_bandit_uses_medium_severity() -> None:
    """Required Bandit job fails on medium findings (``-ll``), not only high."""
    text = _ci_text()
    assert "bandit -r codimension cdmplugins -ll -ii -q" in text
    assert "bandit -r codimension cdmplugins -lll -ii -q" not in text


def test_ci_keeps_smoke_hard_exit() -> None:
    """Offscreen smoke still uses the hard-exit escape until atexit is stable."""
    assert "CDM_SMOKE_HARD_EXIT=1" in _ci_text()


def test_required_qt_and_debugger_tests_are_in_suite() -> None:
    """Qt bootstrap and debugger eval tests stay in the mandatory pytest tree."""
    tests = _ROOT / "tests"
    assert (tests / "test_qt_bootstrap_r279.py").is_file()
    assert (tests / "test_debugger_string_decode_h1.py").is_file()
    ci = _ci_text()
    assert "pytest tests/" in ci
