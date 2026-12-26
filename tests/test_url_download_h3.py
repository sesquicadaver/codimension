# -*- coding: utf-8 -*-
"""H3: editor URL download is http(s)-only, timed, and byte-capped."""

from __future__ import annotations

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import parsers  # noqa: F401
import pytest
from editor.qpartwrap import DownloadError, download_url_bytes, normalize_download_url


class _Handler(BaseHTTPRequestHandler):
    """Tiny HTTP handler used by download tests."""

    payload = b"ok-body"
    delay_sec = 0.0

    def do_GET(self) -> None:  # noqa: N802
        if self.delay_sec:
            time.sleep(self.delay_sec)
        body = self.payload
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


@pytest.fixture
def http_server():
    """Start a local HTTP server on an ephemeral port."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _url(server: ThreadingHTTPServer) -> str:
    host, port = server.server_address[:2]
    return f"http://{host}:{port}/payload"


def test_normalize_www_prefix() -> None:
    """Bare www. selections become http URLs."""
    assert normalize_download_url("www.example.test/a") == "http://www.example.test/a"


def test_rejects_non_http_schemes() -> None:
    """file:, ftp:, and custom schemes must not be fetched."""
    with pytest.raises(DownloadError, match="http and https"):
        download_url_bytes("file:///etc/passwd")
    with pytest.raises(DownloadError, match="http and https"):
        download_url_bytes("ftp://example.test/file")


def test_download_success(http_server) -> None:
    """A small http body is returned in full."""
    _Handler.payload = b"hello-h3"
    _Handler.delay_sec = 0.0
    assert download_url_bytes(_url(http_server), timeout=2, max_bytes=1024) == b"hello-h3"


def test_download_timeout(http_server) -> None:
    """A slow server must fail with the per-request timeout."""
    _Handler.payload = b"late"
    _Handler.delay_sec = 1.5
    with pytest.raises(DownloadError):
        download_url_bytes(_url(http_server), timeout=0.2, max_bytes=1024)
    _Handler.delay_sec = 0.0


def test_download_overflow(http_server) -> None:
    """Bodies larger than the byte cap must be rejected."""
    _Handler.payload = b"x" * 200
    _Handler.delay_sec = 0.0
    with pytest.raises(DownloadError, match="byte limit"):
        download_url_bytes(_url(http_server), timeout=2, max_bytes=50)


def test_qpartwrap_source_has_no_global_socket_timeout() -> None:
    """Download must not change the process-wide socket timeout."""
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "codimension" / "editor" / "qpartwrap.py").read_text(encoding="utf-8")
    assert "setdefaulttimeout" not in text
    assert "urlopen(url)" not in text
