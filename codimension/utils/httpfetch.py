# -*- coding: utf-8 -*-
#
# codimension - http(s) fetch with redirect-hop checks
# Copyright (C) 2026  Codimension
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#

"""Open an http/https URL and re-validate every redirect hop and the final URL.

A hop that changes host onto a private, loopback, or link-local address is
refused when the original host was public. The original host may itself be
local (a user-selected localhost URL).
"""

from __future__ import annotations

import ipaddress
import socket
import urllib.parse
from typing import Any, Optional
from urllib.request import HTTPRedirectHandler, Request, build_opener

_ALLOWED_SCHEMES = frozenset({"http", "https"})


class HttpFetchError(ValueError):
    """Raised when a URL or redirect hop is not http/https with a host."""


def is_allowed_http_url(url: str) -> bool:
    """Return True when ``url`` is an absolute http or https URL."""
    parsed = urllib.parse.urlparse(url or "")
    scheme = (parsed.scheme or "").lower()
    return scheme in _ALLOWED_SCHEMES and bool(parsed.netloc)


def assert_http_url(url: str) -> None:
    """Refuse a URL whose scheme or host is not http/https."""
    if not is_allowed_http_url(url):
        raise HttpFetchError("Only http and https URLs can be downloaded")


def _hostname(url: str) -> str:
    """Return the lowercase host of ``url`` without userinfo or port."""
    parsed = urllib.parse.urlparse(url or "")
    host = (parsed.hostname or "").strip().lower()
    return host


def _host_is_non_public(host: str) -> bool:
    """True when ``host`` resolves to a private, loopback, or link-local address."""
    if not host:
        return True
    if host in {"localhost", "localhost.localdomain"}:
        return True
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        raw = info[4][0]
        try:
            addr = ipaddress.ip_address(raw)
        except ValueError:
            continue
        if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
            return True
    return False


def assert_redirect_target(original_url: str, newurl: str) -> None:
    """Re-check scheme/host and refuse a public-to-private host change."""
    assert_http_url(newurl)
    orig_host = _hostname(original_url)
    new_host = _hostname(newurl)
    if orig_host == new_host:
        return
    if _host_is_non_public(orig_host):
        return
    if _host_is_non_public(new_host):
        raise HttpFetchError("Redirect to a non-public host is not allowed")


class HttpOnlyRedirectHandler(HTTPRedirectHandler):
    """Follow redirects only when the next URL stays on http/https."""

    def __init__(self, original_url: str) -> None:
        HTTPRedirectHandler.__init__(self)
        self._original_url = original_url

    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> Optional[Request]:
        """Validate ``newurl`` before urllib follows the hop."""
        assert_redirect_target(self._original_url, newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def urlopen_http(url: str, *, timeout: float) -> Any:
    """Open ``url`` and re-check every redirect hop and ``response.geturl()``."""
    assert_http_url(url)
    opener = build_opener(HttpOnlyRedirectHandler(url))
    resp = opener.open(url, timeout=timeout)
    geturl = getattr(resp, "geturl", None)
    final_url = str(geturl()) if callable(geturl) else ""
    if not final_url:
        final_url = url
    try:
        assert_redirect_target(url, final_url)
    except HttpFetchError:
        close = getattr(resp, "close", None)
        if callable(close):
            close()
        raise
    return resp
