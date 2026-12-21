# -*- coding: utf-8 -*-
#
# Codimension - Python 3 experimental IDE
# Copyright (C) 2025  Codimension
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#

"""GitHub REST API client for Git plugin.

Uses Personal Access Token (PAT) from gitconfig.
Docs: https://docs.github.com/en/rest
"""

import json
import re
import urllib.error
import urllib.request

# Same body cap as editor Download and show (H3) and the markdown cache (M4).
API_MAX_BYTES = 2 * 1024 * 1024
API_CHUNK_BYTES = 64 * 1024


def _read_capped_bytes(stream, max_bytes: int = API_MAX_BYTES) -> bytes:
    """Read ``stream`` in chunks and refuse bodies larger than ``max_bytes``.

    Raises ``ValueError`` on overflow so the caller does not parse a truncated
    JSON document.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = stream.read(API_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValueError("GitHub API response exceeded the byte limit")
        chunks.append(chunk)
    return b"".join(chunks)


def _parse_repo_spec(spec: str) -> tuple[str, str] | None:
    """Parse owner/repo from spec. Returns (owner, repo) or None.

    Accepts: owner/repo, https://github.com/owner/repo, https://github.com/owner/repo.git
    """
    spec = spec.strip()
    if not spec:
        return None
    # https://github.com/owner/repo or git@github.com:owner/repo.git
    m = re.search(r"github\.com[:/]([^/]+)/([^/\s?#]+?)(?:\.git)?$", spec)
    if m:
        return (m.group(1), m.group(2).removesuffix(".git"))
    # owner/repo (no scheme)
    if "/" in spec and "://" not in spec:
        parts = spec.split("/", 1)
        if len(parts) == 2 and parts[0] and parts[1]:
            return (parts[0], parts[1].removesuffix(".git"))
    return None


def _get_owner_repo(git_root: str | None = None) -> tuple[str, str] | None:
    """Get owner/repo from config override or git remote. Returns (owner, repo) or None.

    When github_repo_override is set, git_root is optional (View PRs without git repo).
    """
    try:
        from .gitconfig import get_default_remote, get_github_repo_override
        from .gitdriver import run_git

        override = get_github_repo_override()
        if override:
            pair = _parse_repo_spec(override)
            if pair:
                return pair

        if not git_root:
            return None

        remote = get_default_remote()
        stdout, _, code = run_git(git_root, ["remote", "get-url", remote])
        if code != 0:
            stdout, _, code = run_git(git_root, ["remote", "get-url", "origin"])
        if code != 0:
            stdout, _, code = run_git(git_root, ["remote", "get-url", "default"])
        if code != 0 or not stdout.strip():
            return None
        url = stdout.strip()
        return _parse_repo_spec(url)
    except Exception:
        pass
    return None


def _api_request(
    method: str,
    path: str,
    token: str | None,
    data: dict | None = None,
) -> tuple[dict | list | None, str | None]:
    """Make GitHub API request. Returns (response_json, error_message)."""
    if not token:
        return None, "GitHub token not configured. Set it in Plugins → Git → Settings."
    url = "https://api.github.com" + path
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    body = json.dumps(data).encode("utf-8") if data else None
    if body:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310
            raw = _read_capped_bytes(resp)
            text = raw.decode("utf-8")
            return json.loads(text) if text else {}, None
    except urllib.error.HTTPError as e:
        try:
            err_body = _read_capped_bytes(e).decode("utf-8")
            err_json = json.loads(err_body)
            msg = err_json.get("message", err_body[:200])
        except ValueError as overflow:
            if "byte limit" in str(overflow):
                return None, str(overflow)
            msg = str(e)
        except Exception:
            msg = str(e)
        return None, f"GitHub API error {e.code}: {msg}"
    except ValueError as e:
        if "byte limit" in str(e):
            return None, str(e)
        return None, str(e)
    except urllib.error.URLError as e:
        return None, f"Network error: {e.reason}"
    except Exception as e:
        return None, str(e)


def get_repo_prs_url(git_root: str | None = None) -> str | None:
    """Return GitHub PRs page URL for the repo, or None.

    When github_repo_override is set, git_root can be None.
    """
    pair = _get_owner_repo(git_root)
    if not pair:
        return None
    owner, repo = pair
    return f"https://github.com/{owner}/{repo}/pulls"


def create_pull_request(
    git_root: str,
    base: str,
    title: str,
    body: str = "",
) -> tuple[str | None, str | None]:
    """Create a pull request. Returns (html_url, error_message)."""
    pair = _get_owner_repo(git_root)
    if not pair:
        return None, "Could not determine GitHub owner/repo from remote."

    try:
        from .gitdriver import run_git

        stdout, _, code = run_git(git_root, ["rev-parse", "--abbrev-ref", "HEAD"])
        if code != 0 or not stdout.strip():
            return None, "Could not determine current branch."
        head = stdout.strip()
    except Exception as e:
        return None, str(e)

    owner, repo = pair
    path = f"/repos/{owner}/{repo}/pulls"
    data = {"title": title, "head": head, "base": base}
    if body:
        data["body"] = body

    token = None
    try:
        from .gitconfig import get_github_token

        token = get_github_token()
    except ImportError:
        pass

    resp, err = _api_request("POST", path, token, data)
    if err:
        return None, err
    if resp and isinstance(resp, dict):
        return resp.get("html_url"), None
    return None, "Unexpected API response"


def list_pull_requests(git_root: str, state: str = "open") -> tuple[list | None, str | None]:
    """List pull requests. Returns (list of PR dicts, error_message)."""
    pair = _get_owner_repo(git_root)
    if not pair:
        return None, "Could not determine GitHub owner/repo from remote."
    owner, repo = pair
    path = f"/repos/{owner}/{repo}/pulls?state={state}&per_page=30"

    token = None
    try:
        from .gitconfig import get_github_token

        token = get_github_token()
    except ImportError:
        pass

    resp, err = _api_request("GET", path, token)
    if err:
        return None, err
    if isinstance(resp, list):
        return resp, None
    return None, "Unexpected API response"
