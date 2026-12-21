# -*- coding: utf-8 -*-
"""M5: GitHub API client must refuse oversized response bodies."""

from __future__ import annotations

import io
import json
import sys
import urllib.error
from pathlib import Path

import parsers  # noqa: F401
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cdmplugins.git.githubapi import API_MAX_BYTES, _api_request, _read_capped_bytes  # noqa: E402


class _Stream:
    """Minimal readable body used by overflow tests."""

    def __init__(self, payload: bytes) -> None:
        self._buf = io.BytesIO(payload)

    def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None

    def close(self) -> None:
        self._buf.close()


def test_read_capped_bytes_overflow() -> None:
    """A body larger than the cap must raise before JSON parsing."""
    payload = b"x" * 80
    with pytest.raises(ValueError, match="byte limit"):
        _read_capped_bytes(_Stream(payload), max_bytes=50)


def test_api_request_overflow_does_not_parse_truncated_json(monkeypatch) -> None:
    """Overflow on a 200 response must return an error, not a parsed object."""
    oversized = json.dumps({"ok": True, "pad": "y" * (API_MAX_BYTES + 10)}).encode("utf-8")

    def _urlopen(_req, timeout=30):
        return _Stream(oversized)

    monkeypatch.setattr("cdmplugins.git.githubapi.urllib.request.urlopen", _urlopen)
    data, err = _api_request("GET", "/repos/owner/repo", "token")
    assert data is None
    assert err is not None
    assert "byte limit" in err


def test_api_request_http_error_overflow(monkeypatch) -> None:
    """Overflow on an HTTPError body must also refuse to parse JSON."""
    oversized = b"{" + b"z" * (API_MAX_BYTES + 10)

    def _urlopen(_req, timeout=30):
        raise urllib.error.HTTPError(
            "https://api.github.com/repos/owner/repo",
            500,
            "boom",
            hdrs=None,
            fp=_Stream(oversized),
        )

    monkeypatch.setattr("cdmplugins.git.githubapi.urllib.request.urlopen", _urlopen)
    data, err = _api_request("GET", "/repos/owner/repo", "token")
    assert data is None
    assert err is not None
    assert "byte limit" in err


def test_api_request_small_json_still_parses(monkeypatch) -> None:
    """A body under the cap is decoded as JSON."""

    def _urlopen(_req, timeout=30):
        return _Stream(b'{"html_url": "https://example.test/pr/1"}')

    monkeypatch.setattr("cdmplugins.git.githubapi.urllib.request.urlopen", _urlopen)
    data, err = _api_request("GET", "/repos/owner/repo", "token")
    assert err is None
    assert data == {"html_url": "https://example.test/pr/1"}
