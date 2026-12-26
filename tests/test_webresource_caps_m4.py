# -*- coding: utf-8 -*-
"""M4: markdown web resource cache is http(s)-only, capped, and bounded."""

from __future__ import annotations

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import parsers  # noqa: F401
import pytest
from utils.background_task_registry import get_background_task_registry
from utils.webresourcecache import (
    WebResourceCache,
    WebResourceError,
    fetch_web_resource_bytes,
)


class _Handler(BaseHTTPRequestHandler):
    """Tiny HTTP handler used by web-resource tests."""

    payload = b"ok-body"

    def do_GET(self) -> None:  # noqa: N802
        body = self.payload
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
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


class _HungThread:
    """QThread stand-in whose wait never reports finished."""

    def __init__(self) -> None:
        self.wait_calls: list[int] = []

    def isRunning(self) -> bool:  # noqa: N802
        return True

    def wait(self, timeout_ms: int) -> bool:
        self.wait_calls.append(int(timeout_ms))
        time.sleep(max(0, int(timeout_ms)) / 1000.0)
        return False

    def requestInterruption(self) -> None:  # noqa: N802
        return None

    def quit(self) -> None:
        return None


def test_rejects_non_http_schemes(tmp_path, qapp) -> None:
    """file: and ftp: must not start a retriever thread."""
    cache = WebResourceCache(str(tmp_path / "cache"))
    with pytest.raises(WebResourceError, match="http and https"):
        fetch_web_resource_bytes("file:///etc/passwd")
    with pytest.raises(WebResourceError, match="http and https"):
        fetch_web_resource_bytes("ftp://example.test/file")
    assert cache.getResource("file:///etc/passwd", "uuid") is None
    assert cache.hasLiveThreads() is False


def test_download_overflow(http_server) -> None:
    """Bodies larger than the byte cap must be rejected."""
    _Handler.payload = b"x" * 200
    with pytest.raises(WebResourceError, match="byte limit"):
        fetch_web_resource_bytes(_url(http_server), timeout=2, max_bytes=50)
    _Handler.payload = b"ok-body"


def test_fetch_success(http_server) -> None:
    """A small http body is returned in full."""
    _Handler.payload = b"hello-m4"
    assert fetch_web_resource_bytes(_url(http_server), timeout=2, max_bytes=1024) == b"hello-m4"
    _Handler.payload = b"ok-body"


def test_thread_finish_wait_is_bounded(tmp_path, qapp) -> None:
    """GUI-side thread.wait() must return after the bounded timeout."""
    cache = WebResourceCache(str(tmp_path / "cache"))
    hung = _HungThread()
    fname = str(tmp_path / "cache" / "hung")
    cache._WebResourceCache__threads[fname] = hung

    started = time.monotonic()
    cache._WebResourceCache__onThreadFinish(fname, timeout_ms=200)
    elapsed = time.monotonic() - started

    assert hung.wait_calls == [200]
    assert elapsed < 1.5
    assert elapsed >= 0.15
    assert fname in cache._WebResourceCache__threads


def test_cache_registers_with_background_registry(tmp_path, qapp) -> None:
    """Web resource retrievers participate in the shutdown registry."""
    registry = get_background_task_registry()
    cache = WebResourceCache(str(tmp_path / "cache"))
    assert "web-resource-cache" in registry.dump_state()["registered"]
    hung = _HungThread()
    cache._WebResourceCache__threads["hung"] = hung
    assert cache.hasLiveThreads() is True
    assert cache.waitForShutdown(50) is False
    cache.requestShutdown()
