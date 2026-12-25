# -*- coding: utf-8 -*-
"""H1: GitHub REST must not forward a PAT across a redirect hop."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request

import parsers  # noqa: F401
import pytest

from cdmplugins.git.githubapi import (
    GitHubApiUrlError,
    assert_github_api_url,
    github_api_urlopen,
)


class _SrcHandler(BaseHTTPRequestHandler):
    """Redirect ``/src`` to the destination URL stored on the server."""

    dest_url = ""

    def do_GET(self) -> None:  # noqa: N802
        self.send_response(302)
        self.send_header("Location", self.dest_url)
        self.end_headers()

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


class _DstHandler(BaseHTTPRequestHandler):
    """Record Authorization if a redirected request arrives."""

    seen_auth: list[str | None] = []

    def do_GET(self) -> None:  # noqa: N802
        self.seen_auth.append(self.headers.get("Authorization"))
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


def _serve(handler):
    """Start a local HTTP server on an ephemeral port."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop(server, thread) -> None:
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


def test_assert_github_api_url_accepts_api_host() -> None:
    """The production GitHub API origin is accepted."""
    assert_github_api_url("https://api.github.com/repos/owner/repo")


def test_assert_github_api_url_rejects_other_host() -> None:
    """A hop to another host is refused before Authorization can leak."""
    with pytest.raises(GitHubApiUrlError, match="trusted host"):
        assert_github_api_url("https://evil.example/steal")


def test_redirect_to_other_host_does_not_forward_pat() -> None:
    """A 302 to a different host must not deliver the Bearer token."""
    dst_handler = type("Dst", (_DstHandler,), {"seen_auth": []})
    dst, dst_thread = _serve(dst_handler)
    src_handler = type("Src", (_SrcHandler,), {})
    src, src_thread = _serve(src_handler)
    try:
        dst_host, dst_port = dst.server_address[:2]
        src_handler.dest_url = f"http://localhost:{dst_port}/dst"
        src_host, src_port = src.server_address[:2]
        req = Request(
            f"http://{src_host}:{src_port}/src",
            headers={"Authorization": "Bearer SECRETTOKEN"},
        )
        with pytest.raises(GitHubApiUrlError, match="trusted host"):
            github_api_urlopen(
                req,
                timeout=5,
                allowed_hosts={"127.0.0.1"},
                require_https=False,
            )
        assert dst_handler.seen_auth == []
        del dst_host
    finally:
        _stop(src, src_thread)
        _stop(dst, dst_thread)


def test_same_host_redirect_is_followed() -> None:
    """A hop that stays on the trusted host is allowed."""
    dst_handler = type("DstOk", (_DstHandler,), {"seen_auth": []})
    dst, dst_thread = _serve(dst_handler)
    src_handler = type("SrcOk", (_SrcHandler,), {})
    src, src_thread = _serve(src_handler)
    try:
        dst_host, dst_port = dst.server_address[:2]
        src_handler.dest_url = f"http://{dst_host}:{dst_port}/dst"
        src_host, src_port = src.server_address[:2]
        req = Request(
            f"http://{src_host}:{src_port}/src",
            headers={"Authorization": "Bearer SECRETTOKEN"},
        )
        with github_api_urlopen(
            req,
            timeout=5,
            allowed_hosts={"127.0.0.1"},
            require_https=False,
        ) as resp:
            assert resp.read() == b'{"ok": true}'
        assert dst_handler.seen_auth == ["Bearer SECRETTOKEN"]
    finally:
        _stop(src, src_thread)
        _stop(dst, dst_thread)
