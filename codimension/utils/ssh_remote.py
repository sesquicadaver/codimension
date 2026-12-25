# -*- coding: utf-8 -*-
#
# codimension - SSH remote project open/create (Qt-free)
# Copyright (C) 2026  Codimension Team
# The license is described in the LICENSE file at the root directory.
#

"""Remote-first project open/create over SFTP.

Profiles (non-secret) live under ``~/.codimension3/ssh_hosts.json``.
Passwords go to the OS keyring (preferred) or ``ssh_password_<id>`` mode 0600.
Local working copies are cached under ``~/.codimension3/remote-projects/<id>/``.

R183: ``profile.id`` and remote project names are basename allowlists only;
local cache mkdir/rmtree/write is constrained with ``realpath``/``commonpath``.

R184: SSH host authenticity — ``RejectPolicy`` by default, load known_hosts,
optional TOFU only after explicit trust, pin ``host_key_fingerprint`` in the
profile; fingerprint mismatch fails closed.

R211: with a profile pin, compare the presented key inside
``MissingHostKeyPolicy.missing_host_key()`` so mismatch raises *before*
authentication (credentials are never sent on a wrong host key).

R213: ``binding.json`` is accepted only after :func:`validate_binding`
(open project dir, remote-projects cache, saved host profile match).

R221: ``validate_binding`` also requires ``local_root`` to equal
``remote_cache_dir(profile, remote_root)`` so a crafted ``remote_root``
cannot retarget Save/Run/Debug while staying under the same profile cache.

R185: Download hardening — ``lstat`` (no symlink follow), reject symlinks,
nonzero default file/byte caps, streamed reads, staging + atomic swap into
the local cache.

Paramiko is optional at import time; call :func:`require_paramiko` before live use.

R243: ``upload_file`` streams local bytes with the same size budget as download,
writes a unique ``*.cdm-upload-<op>.partial`` remote staging file, then renames
into place.

R248: replace uses ``posix_rename`` when available; otherwise backup/swap/rollback.
``FakeSftpSession.rename`` matches standard SFTP (dest must not exist).

R255 / R261: durable replace — UUID staging/backup names, process-local and
remote locks, atomic marker writes, **intent phase before each destructive
rename**, recovery that never deletes the sole valid copy, and sibling-path
validation on markers.
"""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import posixpath
import re
import stat as statmod
import tempfile
import threading
import time
import uuid
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Optional, Protocol, Sequence, runtime_checkable

from utils.atomic_io import atomic_write_text
from utils.settings import SETTINGS_DIR

HOSTS_FILENAME = "ssh_hosts.json"
BINDING_FILENAME = "binding.json"
KNOWN_HOSTS_FILENAME = "ssh_known_hosts"
KEYRING_SERVICE = "codimension-ssh"
TOKEN_FILE_MODE = 0o600

# R185: fail-closed defaults. ``0`` / env ``0`` is treated as the default cap.
MAX_REMOTE_FILES = 50_000
MAX_REMOTE_BYTES = 512 * 1024 * 1024  # 512 MiB
ENV_MAX_FILES = "CDM_SSH_MAX_FILES"
ENV_MAX_BYTES = "CDM_SSH_MAX_BYTES"
DOWNLOAD_CHUNK_BYTES = 256 * 1024
SKIP_DIR_NAMES = frozenset({".git", ".hg", ".svn", "__pycache__", ".venv", "venv", "node_modules"})

# R183: path-containment — profile ids and project names are basename-only allowlists.
_SAFE_ID = re.compile(r"[^a-zA-Z0-9._-]+")
_PROFILE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
_PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


@dataclass(frozen=True)
class SshHostProfile:
    """Non-secret SSH host profile."""

    id: str
    host: str
    port: int = 22
    user: str = ""
    auth: str = "key"  # key | password
    identity_file: str = ""
    label: str = ""
    # R184: OpenSSH-style ``SHA256:…`` pin of the remote host key (empty = unset).
    host_key_fingerprint: str = ""

    def normalized(self) -> "SshHostProfile":
        """Validate and normalize fields (R183: profile id is basename-safe)."""
        host = (self.host or "").strip()
        if not host:
            raise ValueError("host must be non-empty")
        auth = (self.auth or "key").strip().lower()
        if auth not in ("key", "password"):
            raise ValueError("auth must be 'key' or 'password'")
        port = int(self.port or 22)
        if port < 1 or port > 65535:
            raise ValueError("port out of range")
        raw_id = (self.id or "").strip()
        if raw_id:
            pid = sanitize_ssh_profile_id(raw_id)
        else:
            pid = sanitize_ssh_profile_id(_make_profile_id(host, self.user, port))
        fp = normalize_host_key_fingerprint(self.host_key_fingerprint)
        return SshHostProfile(
            id=pid,
            host=host,
            port=port,
            user=(self.user or "").strip(),
            auth=auth,
            identity_file=os.path.expanduser((self.identity_file or "").strip()),
            label=(self.label or "").strip() or f"{self.user + '@' if self.user else ''}{host}",
            host_key_fingerprint=fp,
        )

    def to_dict(self) -> dict[str, object]:
        """JSON-safe mapping (never includes secrets)."""
        return asdict(self.normalized())


@dataclass(frozen=True)
class RemoteProjectBinding:
    """Maps a local cache directory to a remote project root."""

    profile_id: str
    host: str
    port: int
    user: str
    auth: str
    identity_file: str
    remote_root: str
    remote_cdm3: str
    local_root: str
    local_cdm3: str

    def to_dict(self) -> dict[str, str]:
        """JSON-safe mapping."""
        return {k: str(v) for k, v in asdict(self).items()}


@dataclass(frozen=True)
class RemoteStat:
    """``lstat`` result (mode + size); never follows symlinks (R185)."""

    mode: int
    size: int


@runtime_checkable
class SftpSession(Protocol):
    """Minimal SFTP surface for remote project sync."""

    def listdir(self, path: str) -> list[str]:
        """List entry names (not including ``.`` / ``..``)."""

    def lstat(self, path: str) -> RemoteStat:
        """``lstat`` attrs for ``path`` (do not follow symlinks)."""

    def isdir(self, path: str) -> bool:
        """True when ``path`` is a directory (via ``lstat``, not follow)."""

    def isfile(self, path: str) -> bool:
        """True when ``path`` is a regular file (via ``lstat``, not follow)."""

    def mkdir(self, path: str, *, mode: int = 0o755) -> None:
        """Create a directory (parents not required for Fake; Paramiko may need parents)."""

    def makedirs(self, path: str, *, mode: int = 0o755) -> None:
        """Create ``path`` and parents."""

    def read_bytes(self, path: str) -> bytes:
        """Read an entire file."""

    def iter_file_chunks(self, path: str, *, chunk_size: int = DOWNLOAD_CHUNK_BYTES) -> Iterator[bytes]:
        """Yield file contents in chunks (no full-buffer requirement)."""

    def write_bytes(self, path: str, data: bytes) -> None:
        """Write/replace an entire file."""

    def write_file_chunks(
        self,
        path: str,
        chunks: Iterator[bytes],
        *,
        max_bytes: int | None = None,
    ) -> int:
        """Stream ``chunks`` into ``path``; return bytes written (R243)."""

    def rename(self, src: str, dst: str) -> None:
        """Atomic rename/move of a remote path (dest must not exist — SFTP)."""

    def posix_rename(self, src: str, dst: str) -> None:
        """POSIX rename that may replace an existing destination (R248)."""

    def remove(self, path: str) -> None:
        """Remove a remote file."""

    def close(self) -> None:
        """Release the session."""


class FakeSftpSession:
    """In-memory SFTP for contract tests (POSIX paths)."""

    def __init__(self, tree: Optional[Mapping[str, object]] = None) -> None:
        # path -> bytes for files; directories implied by prefixes; symlinks optional.
        self.files: dict[str, bytes] = {}
        self.dirs: set[str] = {"/"}
        self.symlinks: dict[str, str] = {}
        if tree:
            self._ingest("", tree)

    def _ingest(self, prefix: str, node: Mapping[str, object] | object) -> None:
        if isinstance(node, Mapping):
            path = prefix or "/"
            self.dirs.add(_norm_remote(path))
            for name, child in node.items():
                child_path = posixpath.join(path if path != "/" else "", name)
                if isinstance(child, (bytes, bytearray)):
                    self.files[_norm_remote(child_path)] = bytes(child)
                    self.dirs.add(_norm_remote(posixpath.dirname(child_path) or "/"))
                elif isinstance(child, str):
                    self.files[_norm_remote(child_path)] = child.encode("utf-8")
                    self.dirs.add(_norm_remote(posixpath.dirname(child_path) or "/"))
                else:
                    self._ingest(child_path, child)
        else:
            raise TypeError("FakeSftpSession tree leaves must be str/bytes or nested mappings")

    def add_symlink(self, path: str, target: str) -> None:
        """Register a symlink entry (for R185 contract tests)."""
        path = _norm_remote(path)
        parent = _norm_remote(posixpath.dirname(path) or "/")
        if parent not in self.dirs:
            self.makedirs(parent)
        self.symlinks[path] = str(target)
        self.files.pop(path, None)
        self.dirs.discard(path)

    def listdir(self, path: str) -> list[str]:
        path = _norm_remote(path)
        if not self.isdir(path):
            raise FileNotFoundError(path)
        prefix = "" if path == "/" else path.strip("/") + "/"
        names: set[str] = set()
        for d in self.dirs:
            if d == "/" or d == path:
                continue
            rel = d.lstrip("/")
            if prefix and not rel.startswith(prefix):
                continue
            rest = rel[len(prefix) :] if prefix else rel
            if rest and "/" not in rest:
                names.add(rest)
        for f in self.files:
            rel = f.lstrip("/")
            if prefix and not rel.startswith(prefix):
                continue
            rest = rel[len(prefix) :] if prefix else rel
            if rest and "/" not in rest:
                names.add(rest)
        for link in self.symlinks:
            rel = link.lstrip("/")
            if prefix and not rel.startswith(prefix):
                continue
            rest = rel[len(prefix) :] if prefix else rel
            if rest and "/" not in rest:
                names.add(rest)
        return sorted(names)

    def lstat(self, path: str) -> RemoteStat:
        path = _norm_remote(path)
        if path in self.symlinks:
            target = self.symlinks[path]
            return RemoteStat(mode=statmod.S_IFLNK | 0o777, size=len(target.encode("utf-8")))
        if path in self.files:
            data = self.files[path]
            return RemoteStat(mode=statmod.S_IFREG | 0o644, size=len(data))
        if path in self.dirs:
            return RemoteStat(mode=statmod.S_IFDIR | 0o755, size=0)
        raise FileNotFoundError(path)

    def isdir(self, path: str) -> bool:
        try:
            return statmod.S_ISDIR(self.lstat(path).mode)
        except FileNotFoundError:
            return False

    def isfile(self, path: str) -> bool:
        try:
            return statmod.S_ISREG(self.lstat(path).mode)
        except FileNotFoundError:
            return False

    def mkdir(self, path: str, *, mode: int = 0o755) -> None:
        del mode
        path = _norm_remote(path)
        parent = _norm_remote(posixpath.dirname(path) or "/")
        if parent != "/" and parent not in self.dirs:
            raise FileNotFoundError(parent)
        self.dirs.add(path)
        self.symlinks.pop(path, None)
        self.files.pop(path, None)

    def makedirs(self, path: str, *, mode: int = 0o755) -> None:
        path = _norm_remote(path)
        parts = [p for p in path.split("/") if p]
        cur = "/"
        for part in parts:
            cur = posixpath.join(cur, part)
            if cur not in self.dirs:
                self.mkdir(cur, mode=mode)

    def read_bytes(self, path: str) -> bytes:
        path = _norm_remote(path)
        if path in self.symlinks:
            raise RuntimeError(f"refusing to read symlink: {path}")
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path]

    def iter_file_chunks(self, path: str, *, chunk_size: int = DOWNLOAD_CHUNK_BYTES) -> Iterator[bytes]:
        data = self.read_bytes(path)
        size = max(1, int(chunk_size))
        for offset in range(0, len(data), size):
            yield data[offset : offset + size]

    def write_bytes(self, path: str, data: bytes) -> None:
        path = _norm_remote(path)
        parent = _norm_remote(posixpath.dirname(path) or "/")
        if parent not in self.dirs:
            self.makedirs(parent)
        self.symlinks.pop(path, None)
        self.files[path] = data

    def write_file_chunks(
        self,
        path: str,
        chunks: Iterator[bytes],
        *,
        max_bytes: int | None = None,
    ) -> int:
        """Write ``chunks`` to ``path`` (overwrite); return bytes written."""
        buf = bytearray()
        limit = None if max_bytes is None else int(max_bytes)
        for chunk in chunks:
            if not chunk:
                continue
            buf.extend(chunk)
            if limit is not None and limit > 0 and len(buf) > limit:
                raise RuntimeError(f"upload exceeds size limit ({limit} bytes)")
        self.write_bytes(path, bytes(buf))
        return len(buf)

    def rename(self, src: str, dst: str) -> None:
        """Rename/move ``src`` to ``dst`` (files only; dest must not exist — R248)."""
        src_n = _norm_remote(src)
        dst_n = _norm_remote(dst)
        if src_n not in self.files:
            raise FileNotFoundError(src_n)
        if dst_n in self.files or dst_n in self.dirs or dst_n in self.symlinks:
            raise OSError(errno.EEXIST, os.strerror(errno.EEXIST), dst_n)
        parent = _norm_remote(posixpath.dirname(dst_n) or "/")
        if parent not in self.dirs:
            self.makedirs(parent)
        self.files[dst_n] = self.files.pop(src_n)
        self.symlinks.pop(src_n, None)

    def posix_rename(self, src: str, dst: str) -> None:
        """Rename ``src`` onto ``dst``, replacing an existing file (R248)."""
        src_n = _norm_remote(src)
        dst_n = _norm_remote(dst)
        if src_n not in self.files:
            raise FileNotFoundError(src_n)
        if dst_n in self.dirs and dst_n != src_n:
            raise OSError(errno.EISDIR, os.strerror(errno.EISDIR), dst_n)
        parent = _norm_remote(posixpath.dirname(dst_n) or "/")
        if parent not in self.dirs:
            self.makedirs(parent)
        self.files.pop(dst_n, None)
        self.symlinks.pop(dst_n, None)
        self.files[dst_n] = self.files.pop(src_n)
        self.symlinks.pop(src_n, None)

    def remove(self, path: str) -> None:
        """Remove a file."""
        path = _norm_remote(path)
        if path not in self.files:
            raise FileNotFoundError(path)
        del self.files[path]
        self.symlinks.pop(path, None)

    def close(self) -> None:
        return None


class ParamikoSftpSession:
    """SFTP session backed by Paramiko."""

    def __init__(self, client, profile: Optional[SshHostProfile] = None) -> None:
        self._client = client
        self.profile = profile
        self._sftp = client.open_sftp()

    def listdir(self, path: str) -> list[str]:
        return sorted(self._sftp.listdir(_norm_remote(path)))

    def lstat(self, path: str) -> RemoteStat:
        attrs = self._sftp.lstat(_norm_remote(path))
        mode = int(getattr(attrs, "st_mode", 0) or 0)
        size = int(getattr(attrs, "st_size", 0) or 0)
        return RemoteStat(mode=mode, size=max(0, size))

    def isdir(self, path: str) -> bool:
        try:
            return statmod.S_ISDIR(self.lstat(path).mode)
        except OSError:
            return False

    def isfile(self, path: str) -> bool:
        try:
            return statmod.S_ISREG(self.lstat(path).mode)
        except OSError:
            return False

    def mkdir(self, path: str, *, mode: int = 0o755) -> None:
        self._sftp.mkdir(_norm_remote(path), mode=mode)

    def makedirs(self, path: str, *, mode: int = 0o755) -> None:
        path = _norm_remote(path)
        parts = [p for p in path.split("/") if p]
        cur = "/"
        for part in parts:
            cur = posixpath.join(cur, part)
            if not self.isdir(cur):
                try:
                    self.mkdir(cur, mode=mode)
                except OSError:
                    if not self.isdir(cur):
                        raise

    def read_bytes(self, path: str) -> bytes:
        return b"".join(self.iter_file_chunks(path))

    def iter_file_chunks(self, path: str, *, chunk_size: int = DOWNLOAD_CHUNK_BYTES) -> Iterator[bytes]:
        size = max(1, int(chunk_size))
        with self._sftp.open(_norm_remote(path), "rb") as handle:
            while True:
                chunk = handle.read(size)
                if not chunk:
                    break
                yield bytes(chunk)

    def write_bytes(self, path: str, data: bytes) -> None:
        path = _norm_remote(path)
        parent = _norm_remote(posixpath.dirname(path) or "/")
        if parent != "/" and not self.isdir(parent):
            self.makedirs(parent)
        with self._sftp.open(path, "wb") as handle:
            handle.write(data)

    def write_file_chunks(
        self,
        path: str,
        chunks: Iterator[bytes],
        *,
        max_bytes: int | None = None,
    ) -> int:
        """Write ``chunks`` to ``path`` (overwrite); return bytes written."""
        path = _norm_remote(path)
        parent = _norm_remote(posixpath.dirname(path) or "/")
        if parent != "/" and not self.isdir(parent):
            self.makedirs(parent)
        written = 0
        limit = None if max_bytes is None else int(max_bytes)
        with self._sftp.open(path, "wb") as handle:
            for chunk in chunks:
                if not chunk:
                    continue
                written += len(chunk)
                if limit is not None and limit > 0 and written > limit:
                    raise RuntimeError(f"upload exceeds size limit ({limit} bytes)")
                handle.write(chunk)
        return written

    def rename(self, src: str, dst: str) -> None:
        """Rename/move ``src`` to ``dst`` on the remote filesystem (no overwrite)."""
        self._sftp.rename(_norm_remote(src), _norm_remote(dst))

    def posix_rename(self, src: str, dst: str) -> None:
        """POSIX rename that may replace an existing destination (R248)."""
        posix = getattr(self._sftp, "posix_rename", None)
        if not callable(posix):
            raise OSError(errno.ENOTSUP, "SFTP posix_rename is not available")
        posix(_norm_remote(src), _norm_remote(dst))

    def remove(self, path: str) -> None:
        """Remove a remote file."""
        self._sftp.remove(_norm_remote(path))

    def close(self) -> None:
        try:
            self._sftp.close()
        finally:
            self._client.close()


def require_paramiko():
    """Import paramiko or raise a clear error."""
    try:
        import paramiko  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "SSH remote projects require the 'paramiko' package. "
            "Install with: pip install 'paramiko>=3.0'  (or re-run: ./scripts/codimension_ctl.sh install --yes)"
        ) from exc
    return paramiko


class UnknownHostKeyError(RuntimeError):
    """Raised when the remote host key is not in known_hosts and TOFU was not granted."""

    def __init__(self, hostname: str, fingerprint: str, key_type: str = "") -> None:
        self.hostname = hostname
        self.fingerprint = fingerprint
        self.key_type = key_type
        detail = f"Unknown SSH host key for {hostname}: {fingerprint}"
        if key_type:
            detail += f" ({key_type})"
        detail += ". Confirm the fingerprint (TOFU) or add the host to known_hosts."
        super().__init__(detail)


class HostKeyFingerprintMismatch(RuntimeError):
    """Raised when the live host key does not match the profile pin (fail closed)."""

    def __init__(self, hostname: str, expected: str, actual: str) -> None:
        self.hostname = hostname
        self.expected = expected
        self.actual = actual
        super().__init__(
            f"SSH host key mismatch for {hostname}: expected {expected}, got {actual}. "
            "Connection refused (possible MITM)."
        )


class BindingValidationError(ValueError):
    """Raised when ``binding.json`` fails trust checks (R213 / audit P1-07)."""


def normalize_host_key_fingerprint(raw: str) -> str:
    """Normalize an OpenSSH-style fingerprint to ``SHA256:…`` (no trailing ``=``)."""
    text = (raw or "").strip()
    if not text:
        return ""
    if text.lower().startswith("sha256:"):
        body = text.split(":", 1)[1].strip().rstrip("=")
        if not body:
            raise ValueError("empty host key fingerprint")
        return "SHA256:" + body
    # Accept bare base64 body.
    body = text.rstrip("=")
    if not re.fullmatch(r"[A-Za-z0-9+/]+", body):
        raise ValueError("invalid host key fingerprint")
    return "SHA256:" + body


def ssh_host_key_fingerprint(key: Any) -> str:
    """Return OpenSSH ``SHA256:…`` fingerprint for a Paramiko PKey."""
    import base64

    digest = hashlib.sha256(key.asbytes()).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")


def known_hosts_paths(settings_dir: Optional[str] = None) -> list[str]:
    """Ordered known_hosts files to load (existing paths only)."""
    paths: list[str] = []
    user_kh = os.path.expanduser(os.path.join("~", ".ssh", "known_hosts"))
    paths.append(user_kh)
    base = _settings_base(settings_dir)
    paths.append(os.path.join(base, KNOWN_HOSTS_FILENAME))
    return [p for p in paths if os.path.isfile(p)]


def load_ssh_client_host_keys(client: Any, settings_dir: Optional[str] = None) -> None:
    """Load system + user + Codimension known_hosts into ``client``."""
    try:
        client.load_system_host_keys()
    except Exception as exc:
        logging.debug("load_system_host_keys skipped: %s", exc)
    for path in known_hosts_paths(settings_dir):
        try:
            client.load_host_keys(path)
        except Exception as exc:
            logging.warning("Could not load known_hosts %s: %s", path, exc)


def _reject_missing_host_key_policy(paramiko_mod: Any) -> Any:
    """MissingHostKeyPolicy that raises :class:`UnknownHostKeyError` (R184)."""

    class _Reject(paramiko_mod.MissingHostKeyPolicy):
        def missing_host_key(self, client, hostname, key):  # noqa: ANN001
            del client
            raise UnknownHostKeyError(hostname, ssh_host_key_fingerprint(key), key.get_name())

    return _Reject()


def _trust_once_host_key_policy(paramiko_mod: Any) -> Any:
    """Accept one unknown host key into the in-memory host key store (TOFU)."""

    class _TrustOnce(paramiko_mod.MissingHostKeyPolicy):
        def missing_host_key(self, client, hostname, key):  # noqa: ANN001
            client.get_host_keys().add(hostname, key.get_name(), key)
            logging.info(
                "TOFU: accepted SSH host key for %s (%s)",
                hostname,
                ssh_host_key_fingerprint(key),
            )

    return _TrustOnce()


def _pinned_host_key_policy(paramiko_mod: Any, expected_fingerprint: str) -> Any:
    """Accept an unknown host key only when its fingerprint matches the pin (R211).

    Runs during the SSH handshake inside ``missing_host_key``, *before*
    authentication — so a wrong key never receives password/agent credentials.
    """
    expected = normalize_host_key_fingerprint(expected_fingerprint)
    if not expected:
        raise ValueError("pinned host key fingerprint must be non-empty")

    class _Pinned(paramiko_mod.MissingHostKeyPolicy):
        def missing_host_key(self, client, hostname, key):  # noqa: ANN001
            actual = ssh_host_key_fingerprint(key)
            if actual != expected:
                raise HostKeyFingerprintMismatch(hostname, expected, actual)
            client.get_host_keys().add(hostname, key.get_name(), key)
            logging.info(
                "Pinned SSH host key accepted for %s (%s)",
                hostname,
                actual,
            )

    return _Pinned()


def verify_remote_host_key_fingerprint(client: Any, expected: str, *, hostname: str) -> str:
    """Fail closed when the live server key fingerprint ≠ ``expected`` pin."""
    transport = client.get_transport()
    if transport is None:
        raise RuntimeError("SSH transport missing after connect")
    key = transport.get_remote_server_key()
    actual = ssh_host_key_fingerprint(key)
    exp = normalize_host_key_fingerprint(expected)
    if actual != exp:
        raise HostKeyFingerprintMismatch(hostname, exp, actual)
    return actual


def open_paramiko_ssh_client(
    profile: SshHostProfile,
    *,
    password: str = "",
    trust_unknown_host: bool = False,
    settings_dir: Optional[str] = None,
) -> tuple[Any, SshHostProfile]:
    """Connect an ``SSHClient`` with R184/R211 host-key policy.

    Returns ``(client, profile)`` where ``profile`` may gain a new
    ``host_key_fingerprint`` pin when TOFU was granted.

    When ``host_key_fingerprint`` is set, the pin is enforced inside
    ``MissingHostKeyPolicy`` (R211) so authentication does not run against a
    mismatched unknown host key. A post-connect check remains as defense in
    depth for keys already present in ``known_hosts``.
    """
    paramiko = require_paramiko()
    cfg = profile.normalized()
    client = paramiko.SSHClient()
    load_ssh_client_host_keys(client, settings_dir)
    if cfg.host_key_fingerprint:
        # R211: verify pin during handshake — never TrustOnce+post-check.
        client.set_missing_host_key_policy(_pinned_host_key_policy(paramiko, cfg.host_key_fingerprint))
    elif trust_unknown_host:
        client.set_missing_host_key_policy(_trust_once_host_key_policy(paramiko))
    else:
        client.set_missing_host_key_policy(_reject_missing_host_key_policy(paramiko))
    kwargs: dict[str, object] = {
        "hostname": cfg.host,
        "port": cfg.port,
        "username": cfg.user or None,
        "allow_agent": True,
        "look_for_keys": True,
        "timeout": 30,
    }
    if cfg.auth == "password":
        if not password:
            raise ValueError("password auth selected but password is empty")
        kwargs["password"] = password
        kwargs["look_for_keys"] = False
        kwargs["allow_agent"] = False
    elif cfg.identity_file:
        kwargs["key_filename"] = cfg.identity_file
    client.connect(**kwargs)
    transport = client.get_transport()
    if transport is None:
        client.close()
        raise RuntimeError("SSH transport missing after connect")
    actual = ssh_host_key_fingerprint(transport.get_remote_server_key())
    if cfg.host_key_fingerprint:
        # known_hosts path may skip missing_host_key — still fail closed on pin.
        if actual != cfg.host_key_fingerprint:
            client.close()
            raise HostKeyFingerprintMismatch(cfg.host, cfg.host_key_fingerprint, actual)
        return client, cfg
    if trust_unknown_host:
        pinned = replace(cfg, host_key_fingerprint=actual)
        return client, pinned
    # Connected via known_hosts without a profile pin — pin now for next time.
    return client, replace(cfg, host_key_fingerprint=actual)


def connect_paramiko_sftp(
    profile: SshHostProfile,
    *,
    password: str = "",
    trust_unknown_host: bool = False,
    settings_dir: Optional[str] = None,
) -> ParamikoSftpSession:
    """Open a live SFTP session for ``profile`` (R184 host-key verification)."""
    client, pinned = open_paramiko_ssh_client(
        profile,
        password=password,
        trust_unknown_host=trust_unknown_host,
        settings_dir=settings_dir,
    )
    return ParamikoSftpSession(client, pinned)


def hosts_path(settings_dir: Optional[str] = None) -> str:
    """Path to the host profiles JSON file."""
    base = settings_dir or SETTINGS_DIR
    return os.path.join(base, HOSTS_FILENAME)


def load_host_profiles(settings_dir: Optional[str] = None) -> list[SshHostProfile]:
    """Load saved host profiles (empty list if missing/corrupt)."""
    path = hosts_path(settings_dir)
    if not os.path.isfile(path):
        return []
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logging.warning("Could not read SSH host profiles: %s", exc)
        return []
    items = raw.get("hosts", []) if isinstance(raw, dict) else []
    out: list[SshHostProfile] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            out.append(
                SshHostProfile(
                    id=str(item.get("id", "")),
                    host=str(item.get("host", "")),
                    port=int(item.get("port", 22) or 22),
                    user=str(item.get("user", "")),
                    auth=str(item.get("auth", "key")),
                    identity_file=str(item.get("identity_file", "")),
                    label=str(item.get("label", "")),
                    host_key_fingerprint=str(item.get("host_key_fingerprint", "")),
                ).normalized()
            )
        except (TypeError, ValueError) as exc:
            logging.warning("Skipping invalid SSH host profile: %s", exc)
    return out


def save_host_profiles(profiles: Sequence[SshHostProfile], settings_dir: Optional[str] = None) -> None:
    """Persist non-secret host profiles."""
    path = hosts_path(settings_dir)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    payload = {"hosts": [p.normalized().to_dict() for p in profiles]}
    atomic_write_text(path, json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def upsert_host_profile(profile: SshHostProfile, settings_dir: Optional[str] = None) -> SshHostProfile:
    """Insert or replace a profile by id and save."""
    cfg = profile.normalized()
    existing = [p for p in load_host_profiles(settings_dir) if p.id != cfg.id]
    existing.append(cfg)
    existing.sort(key=lambda p: p.label.lower())
    save_host_profiles(existing, settings_dir)
    return cfg


def password_file_path(profile_id: str, settings_dir: Optional[str] = None) -> str:
    """Fallback password file path (mode 0600)."""
    base = _settings_base(settings_dir)
    safe = sanitize_ssh_profile_id(profile_id)
    return os.path.join(base, f"ssh_password_{safe}")


def store_ssh_password(profile_id: str, password: str, settings_dir: Optional[str] = None) -> None:
    """Store password in keyring or a 0600 file."""
    safe_id = sanitize_ssh_profile_id(profile_id)
    try:
        import keyring

        keyring.set_password(KEYRING_SERVICE, safe_id, password or "")
        return
    except Exception:
        pass
    path = password_file_path(safe_id, settings_dir)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".ssh-pass-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(password or "")
        os.chmod(tmp, TOKEN_FILE_MODE)
        os.replace(tmp, path)
        os.chmod(path, TOKEN_FILE_MODE)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def load_ssh_password(profile_id: str, settings_dir: Optional[str] = None) -> str:
    """Load password from keyring or fallback file."""
    if not profile_id:
        return ""
    try:
        safe_id = sanitize_ssh_profile_id(profile_id)
    except ValueError:
        return ""
    try:
        import keyring

        value = keyring.get_password(KEYRING_SERVICE, safe_id)
        if value is not None:
            return str(value)
    except Exception:
        pass
    path = password_file_path(safe_id, settings_dir)
    if not os.path.isfile(path):
        return ""
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""


def remote_projects_root(settings_dir: Optional[str] = None) -> str:
    """Absolute root of local remote-project caches (R183 container)."""
    return os.path.join(_settings_base(settings_dir), "remote-projects")


def remote_cache_dir(profile: SshHostProfile, remote_root: str, settings_dir: Optional[str] = None) -> str:
    """Deterministic local cache directory for a remote project root.

    Always under ``<settings>/remote-projects/<safe-id>/<digest>/`` (R183).
    """
    cfg = profile.normalized()
    digest = hashlib.sha256(f"{cfg.id}:{_norm_remote(remote_root)}".encode("utf-8")).hexdigest()[:16]
    cache_root = remote_projects_root(settings_dir)
    candidate = os.path.join(cache_root, cfg.id, digest)
    return assert_local_path_under(cache_root, candidate)


def find_remote_cdm3(session: SftpSession, remote_path: str) -> str:
    """Resolve a remote ``.cdm3`` path from a file or directory."""
    path = _norm_remote(remote_path)
    if session.isfile(path):
        if not path.lower().endswith(".cdm3"):
            raise ValueError(f"remote path is not a .cdm3 project file: {path}")
        return path
    if not session.isdir(path):
        raise FileNotFoundError(f"remote path not found: {path}")
    names = [n for n in session.listdir(path) if n.lower().endswith(".cdm3")]
    if not names:
        raise FileNotFoundError(f"no .cdm3 project file in remote directory: {path}")
    names.sort()
    return _norm_remote(posixpath.join(path, names[0]))


def resolve_download_limits(
    *,
    max_files: Optional[int] = None,
    max_bytes: Optional[int] = None,
) -> tuple[int, int]:
    """Return ``(max_files, max_bytes)``; ``0`` is treated as the default cap.

    Explicit kwargs win; otherwise read ``CDM_SSH_MAX_FILES`` /
    ``CDM_SSH_MAX_BYTES``; otherwise module defaults (R185 nonzero caps).
    """
    files = MAX_REMOTE_FILES if max_files is None else int(max_files)
    size = MAX_REMOTE_BYTES if max_bytes is None else int(max_bytes)
    if max_files is None:
        raw = os.environ.get(ENV_MAX_FILES, "").strip()
        if raw:
            files = int(raw)
    if max_bytes is None:
        raw = os.environ.get(ENV_MAX_BYTES, "").strip()
        if raw:
            size = int(raw)
    if files <= 0:
        files = MAX_REMOTE_FILES
    if size <= 0:
        size = MAX_REMOTE_BYTES
    return files, size


def make_download_staging_dir(local_root: str, *, must_be_under: str) -> str:
    """Return a unique sibling staging path under the cache container (R185)."""
    local_root = assert_local_path_under(must_be_under, local_root)
    parent = os.path.dirname(local_root) or "."
    base = os.path.basename(local_root) or "cache"
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in base)[:64] or "cache"
    staging = os.path.join(parent, f".cdm-ssh-stage-{safe}-{os.getpid()}-{time.time_ns()}")
    return assert_local_path_under(must_be_under, staging)


def discard_staged_download(staging: Optional[str], *, must_be_under: str) -> None:
    """Best-effort removal of a download staging directory (R185)."""
    if not staging:
        return
    try:
        if os.path.lexists(staging):
            _rm_tree(staging, must_be_under=must_be_under)
    except (OSError, ValueError):
        logging.debug("discard staged SSH download failed: %s", staging, exc_info=True)


def commit_staged_download(local_root: str, staging: str, *, must_be_under: str) -> None:
    """Atomically replace ``local_root`` with ``staging`` (same-parent rename, R185)."""
    local_root = assert_local_path_under(must_be_under, local_root)
    staging = assert_local_path_under(must_be_under, staging)
    if local_root == staging:
        raise RuntimeError("staging path must differ from final download destination")
    if not os.path.isdir(staging):
        raise RuntimeError(f"staged download missing: {staging}")

    parent = os.path.dirname(local_root) or "."
    os.makedirs(parent, exist_ok=True)

    backup = None
    if os.path.lexists(local_root):
        backup = f"{local_root}.cdm-bak-{os.getpid()}-{time.time_ns()}"
        backup = assert_local_path_under(must_be_under, backup)
        try:
            os.rename(local_root, backup)
        except OSError as exc:
            raise RuntimeError(f"cannot move existing cache aside: {local_root}: {exc}") from exc
    try:
        os.rename(staging, local_root)
    except OSError as exc:
        if backup and not os.path.lexists(local_root):
            try:
                os.rename(backup, local_root)
                backup = None
            except OSError:
                logging.exception("failed to restore SSH cache backup after commit error")
        raise RuntimeError(f"cannot commit staged download to {local_root}: {exc}") from exc
    discard_staged_download(backup, must_be_under=must_be_under)


def download_remote_tree(
    session: SftpSession,
    remote_root: str,
    local_root: str,
    *,
    max_files: Optional[int] = None,
    max_bytes: Optional[int] = None,
) -> int:
    """Recursively download ``remote_root`` into ``local_root``. Return file count.

    R185: uses ``lstat`` (rejects symlinks), streams file bodies, and enforces
    nonzero default caps (``MAX_REMOTE_FILES`` / ``MAX_REMOTE_BYTES``). Pass
    a positive limit, or set ``CDM_SSH_MAX_FILES`` / ``CDM_SSH_MAX_BYTES``.
    ``0`` is treated as the default cap, not unlimited.
    """
    limit_files, limit_bytes = resolve_download_limits(max_files=max_files, max_bytes=max_bytes)
    remote_root = _norm_remote(remote_root)
    os.makedirs(local_root, exist_ok=True)
    count = 0
    total = 0
    stack = [remote_root]
    while stack:
        current = stack.pop()
        for name in session.listdir(current):
            if name in SKIP_DIR_NAMES or name in (".", ".."):
                continue
            remote_item = _norm_remote(posixpath.join(current, name))
            rel = remote_item[len(remote_root) :].lstrip("/") if remote_item != remote_root else ""
            local_item = os.path.join(local_root, *rel.split("/")) if rel else local_root
            try:
                meta = session.lstat(remote_item)
            except (OSError, FileNotFoundError):
                continue
            if statmod.S_ISLNK(meta.mode):
                raise RuntimeError(f"refusing remote symlink: {remote_item}")
            if statmod.S_ISDIR(meta.mode):
                os.makedirs(local_item, exist_ok=True)
                stack.append(remote_item)
                continue
            if not statmod.S_ISREG(meta.mode):
                continue
            if limit_bytes > 0 and meta.size > 0 and total + meta.size > limit_bytes:
                raise RuntimeError(f"remote project exceeds download size limit ({limit_bytes} bytes)")
            count += 1
            if limit_files > 0 and count > limit_files:
                raise RuntimeError(f"remote project exceeds file count limit ({limit_files})")
            os.makedirs(os.path.dirname(local_item) or ".", exist_ok=True)
            with open(local_item, "wb") as handle:
                for chunk in session.iter_file_chunks(remote_item, chunk_size=DOWNLOAD_CHUNK_BYTES):
                    total += len(chunk)
                    if limit_bytes > 0 and total > limit_bytes:
                        raise RuntimeError(f"remote project exceeds download size limit ({limit_bytes} bytes)")
                    handle.write(chunk)
    return count


def _safe_remove_remote(session: SftpSession, target: str) -> None:
    """Best-effort remove of a remote path."""
    rem = getattr(session, "remove", None)
    if not callable(rem):
        return
    try:
        rem(_norm_remote(target))
    except (OSError, FileNotFoundError, RuntimeError):
        return


def _remote_path_exists(session: SftpSession, path: str) -> bool:
    """True when ``path`` exists (file/dir/symlink) on the session."""
    try:
        if callable(getattr(session, "lstat", None)):
            session.lstat(path)
            return True
    except (OSError, FileNotFoundError):
        return False
    isfile = getattr(session, "isfile", None)
    isdir = getattr(session, "isdir", None)
    try:
        if callable(isfile) and isfile(path):
            return True
        if callable(isdir) and isdir(path):
            return True
    except (OSError, FileNotFoundError):
        return False
    return False


# R255 / R261: replace serialization (process-local + remote lock file).
_REPLACE_LOCKS_GUARD = threading.Lock()
_DEST_REPLACE_LOCKS: dict[str, threading.RLock] = {}

REPLACE_MARKER_SUFFIX = ".cdm-replace-txn"
REPLACE_LOCK_SUFFIX = ".cdm-replace-lock"
_PHASE_PREPARE = "prepare"
_PHASE_STAGED = "staged"  # legacy alias of prepare (R255 markers)
_PHASE_INTENT_BACKUP = "intent_backup"
_PHASE_DEST_MOVED = "dest_moved"
_PHASE_COMMITTED = "committed"
_KNOWN_REPLACE_PHASES = frozenset(
    {
        _PHASE_PREPARE,
        _PHASE_STAGED,
        _PHASE_INTENT_BACKUP,
        _PHASE_DEST_MOVED,
        _PHASE_COMMITTED,
    }
)

# Optional fault-injection hook for tests: ``hook(checkpoint_name)``.
_replace_checkpoint_hook: Callable[[str], None] | None = None


def _replace_checkpoint(name: str) -> None:
    """Invoke the optional R261 fault-injection hook."""
    hook = _replace_checkpoint_hook
    if hook is not None:
        hook(name)


def _lock_for_dest(dest: str) -> threading.RLock:
    """Return the process-local reentrant mutex for ``dest`` (R255)."""
    key = _norm_remote(dest)
    with _REPLACE_LOCKS_GUARD:
        lock = _DEST_REPLACE_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _DEST_REPLACE_LOCKS[key] = lock
        return lock


def _replace_marker_path(dest: str) -> str:
    return _norm_remote(dest) + REPLACE_MARKER_SUFFIX


def _replace_lock_path(dest: str) -> str:
    return _norm_remote(dest) + REPLACE_LOCK_SUFFIX


def _expected_backup_path(dest: str, op_id: str) -> str:
    return f"{_norm_remote(dest)}.cdm-upload-{op_id}.bak"


def _same_parent(left: str, right: str) -> bool:
    return _norm_remote(posixpath.dirname(left) or "/") == _norm_remote(posixpath.dirname(right) or "/")


def _posix_rename_unsupported(exc: BaseException) -> bool:
    """True when ``posix_rename`` is definitively unavailable (safe to fallback)."""
    if isinstance(exc, (AttributeError, NotImplementedError)):
        return True
    if isinstance(exc, OSError):
        unsupported = {errno.ENOTSUP, errno.EOPNOTSUPP}
        enosys = getattr(errno, "ENOSYS", None)
        if enosys is not None:
            unsupported.add(enosys)
        if exc.errno in unsupported:
            return True
        msg = str(exc).lower()
        if "not available" in msg or "not supported" in msg or "unsupported" in msg:
            return True
    if isinstance(exc, RuntimeError):
        msg = str(exc).lower()
        if "not available" in msg or "not supported" in msg:
            return True
    return False


def _try_posix_rename(session: SftpSession, src: str, dst: str) -> bool:
    """Attempt ``posix_rename``; True on success, False if unsupported.

    Ambiguous I/O failures propagate so backup-swap is not run after a possible
    replace (R255).
    """
    cached = getattr(session, "_cdm_posix_rename_supported", None)
    if cached is False:
        return False
    posix = getattr(session, "posix_rename", None)
    if not callable(posix):
        setattr(session, "_cdm_posix_rename_supported", False)
        return False
    try:
        posix(src, dst)
    except Exception as exc:
        if _posix_rename_unsupported(exc):
            setattr(session, "_cdm_posix_rename_supported", False)
            return False
        raise
    setattr(session, "_cdm_posix_rename_supported", True)
    return True


@dataclass(frozen=True)
class ReplaceTransaction:
    """Durable replace journal entry written beside the destination (R255 / R261)."""

    op_id: str
    dest: str
    staging: str
    backup: str
    phase: str

    def to_json_bytes(self) -> bytes:
        """Serialize the marker payload."""
        return (
            json.dumps(
                {
                    "op_id": self.op_id,
                    "dest": self.dest,
                    "staging": self.staging,
                    "backup": self.backup,
                    "phase": self.phase,
                },
                separators=(",", ":"),
            )
            + "\n"
        ).encode("utf-8")

    @staticmethod
    def from_json_bytes(raw: bytes) -> Optional["ReplaceTransaction"]:
        """Parse a marker; return ``None`` when malformed."""
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            return None
        if not isinstance(data, Mapping):
            return None
        try:
            return ReplaceTransaction(
                op_id=str(data["op_id"]),
                dest=_norm_remote(str(data["dest"])),
                staging=_norm_remote(str(data["staging"])),
                backup=_norm_remote(str(data["backup"])),
                phase=str(data["phase"]),
            )
        except (KeyError, TypeError, ValueError):
            return None


def _validate_txn_for_dest(txn: ReplaceTransaction, dest: str) -> bool:
    """True when marker is bound to ``dest`` with safe sibling artifact paths (R261)."""
    dest_n = _norm_remote(dest)
    if txn.dest != dest_n:
        return False
    if not txn.op_id or any(ch in txn.op_id for ch in "/\\"):
        return False
    if txn.phase not in _KNOWN_REPLACE_PHASES:
        return False
    if txn.backup != _expected_backup_path(dest_n, txn.op_id):
        return False
    if not _same_parent(txn.staging, dest_n):
        return False
    if not _same_parent(txn.backup, dest_n):
        return False
    if txn.staging == dest_n or txn.backup == dest_n:
        return False
    return True


def _write_replace_marker(session: SftpSession, txn: ReplaceTransaction) -> None:
    """Atomically publish the marker via temp sibling + rename (R261)."""
    marker = _replace_marker_path(txn.dest)
    tmp = f"{marker}.{txn.op_id}.partial"
    try:
        session.write_bytes(tmp, txn.to_json_bytes())
        _replace_checkpoint("after_marker_write_tmp")
        if _try_posix_rename(session, tmp, marker):
            _replace_checkpoint("after_marker_publish")
            return
        if _remote_path_exists(session, marker):
            _safe_remove_remote(session, marker)
        session.rename(tmp, marker)
        _replace_checkpoint("after_marker_publish")
    except Exception:
        _safe_remove_remote(session, tmp)
        raise


def _read_replace_marker(session: SftpSession, dest: str) -> ReplaceTransaction | None:
    marker = _replace_marker_path(dest)
    if not _remote_path_exists(session, marker):
        return None
    try:
        raw = session.read_bytes(marker)
    except (OSError, FileNotFoundError, RuntimeError):
        return None
    return ReplaceTransaction.from_json_bytes(raw)


def _clear_staging_and_marker(session: SftpSession, txn: ReplaceTransaction) -> None:
    """Remove staging + marker; never touches backup (R261)."""
    _safe_remove_remote(session, txn.staging)
    _safe_remove_remote(session, _replace_marker_path(txn.dest))


def _clear_replace_artifacts(
    session: SftpSession,
    txn: ReplaceTransaction,
    *,
    allow_backup_delete: bool,
) -> None:
    """Clear replace siblings; backup deleted only when explicitly allowed (R261)."""
    _safe_remove_remote(session, txn.staging)
    if allow_backup_delete:
        _safe_remove_remote(session, txn.backup)
    _safe_remove_remote(session, _replace_marker_path(txn.dest))


def _acquire_remote_replace_lock(session: SftpSession, dest: str, op_id: str) -> str:
    """Create an exclusive remote lock file beside ``dest`` (R261).

    Returns the lock path. Stale locks older than one hour are replaced.
    """
    dest_n = _norm_remote(dest)
    lock_path = _replace_lock_path(dest_n)
    now = time.time()
    if _remote_path_exists(session, lock_path):
        try:
            raw = session.read_bytes(lock_path)
            data = json.loads(raw.decode("utf-8"))
            ts = float(data.get("ts", 0))
        except (
            OSError,
            FileNotFoundError,
            RuntimeError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            TypeError,
            ValueError,
        ):
            ts = 0.0
        if ts and (now - ts) < 3600:
            raise RuntimeError(f"remote replace lock held: {lock_path}")
        _safe_remove_remote(session, lock_path)
    payload = (json.dumps({"op_id": op_id, "pid": os.getpid(), "ts": now}, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )
    tmp = f"{lock_path}.{op_id}.partial"
    session.write_bytes(tmp, payload)
    if _remote_path_exists(session, lock_path):
        _safe_remove_remote(session, tmp)
        raise RuntimeError(f"remote replace lock held: {lock_path}")
    try:
        session.rename(tmp, lock_path)
    except OSError as exc:
        _safe_remove_remote(session, tmp)
        if getattr(exc, "errno", None) == errno.EEXIST:
            raise RuntimeError(f"remote replace lock held: {lock_path}") from exc
        raise
    return lock_path


def _release_remote_replace_lock(session: SftpSession, dest: str) -> None:
    """Best-effort removal of the remote replace lock."""
    _safe_remove_remote(session, _replace_lock_path(dest))


def recover_replace_transaction(session: SftpSession, dest: str) -> str:
    """Recover or finalize an orphaned replace for ``dest`` (R255 / R261).

    Returns ``noop``, ``restored_backup``, ``finalize``, ``abandoned``,
    ``cleanup``, ``invalid_marker``, or ``promoted_staging``.

    R261: never deletes ``backup`` while ``dest`` is absent. Legacy ``staged``
    markers that already moved ``dest→backup`` are treated as restore cases.
    """
    dest_n = _norm_remote(dest)
    txn = _read_replace_marker(session, dest_n)
    if txn is None:
        return "noop"
    if not _validate_txn_for_dest(txn, dest_n):
        # Refuse to act on crafted / foreign paths.
        return "invalid_marker"

    dest_exists = _remote_path_exists(session, dest_n)
    backup_exists = _remote_path_exists(session, txn.backup)
    staging_exists = _remote_path_exists(session, txn.staging)

    def _restore_backup() -> str:
        session.rename(txn.backup, dest_n)
        _clear_staging_and_marker(session, txn)
        return "restored_backup"

    if txn.phase in {_PHASE_PREPARE, _PHASE_STAGED}:
        # Critical R261 window: dest already renamed but marker never advanced.
        if not dest_exists and backup_exists:
            return _restore_backup()
        if not dest_exists and staging_exists and not backup_exists:
            session.rename(txn.staging, dest_n)
            _safe_remove_remote(session, _replace_marker_path(dest_n))
            return "promoted_staging"
        _clear_replace_artifacts(session, txn, allow_backup_delete=dest_exists)
        return "abandoned"

    if txn.phase == _PHASE_INTENT_BACKUP:
        if not dest_exists and backup_exists:
            # Destructive rename completed; roll back to last known good.
            return _restore_backup()
        if dest_exists:
            _clear_replace_artifacts(session, txn, allow_backup_delete=True)
            return "abandoned"
        if staging_exists:
            session.rename(txn.staging, dest_n)
            _safe_remove_remote(session, _replace_marker_path(dest_n))
            return "promoted_staging"
        _clear_staging_and_marker(session, txn)
        return "cleanup"

    if txn.phase == _PHASE_DEST_MOVED:
        if not dest_exists and backup_exists:
            return _restore_backup()
        if dest_exists:
            _clear_replace_artifacts(session, txn, allow_backup_delete=True)
            return "finalize"
        if staging_exists:
            session.rename(txn.staging, dest_n)
            _safe_remove_remote(session, _replace_marker_path(dest_n))
            # backup absent — nothing else to delete
            return "promoted_staging"
        _clear_staging_and_marker(session, txn)
        return "cleanup"

    if txn.phase == _PHASE_COMMITTED:
        _clear_replace_artifacts(session, txn, allow_backup_delete=dest_exists)
        return "cleanup"

    _clear_replace_artifacts(session, txn, allow_backup_delete=dest_exists)
    return "cleanup"


def make_upload_staging_path(dest: str, *, op_id: str | None = None) -> tuple[str, str]:
    """Return ``(staging_path, op_id)`` with a UUID suffix (R255)."""
    oid = (op_id or uuid.uuid4().hex).strip() or uuid.uuid4().hex
    dest_n = _norm_remote(dest)
    return f"{dest_n}.cdm-upload-{oid}.partial", oid


def _atomic_replace_remote_unlocked(
    session: SftpSession,
    staging: str,
    dest: str,
    *,
    op_id: str,
) -> None:
    """Replace ``dest`` with ``staging``; caller holds local + remote locks."""
    staging_n = _norm_remote(staging)
    dest_n = _norm_remote(dest)
    if staging_n == dest_n:
        return

    # Prefer true atomic replace without a journal. Ambiguous posix failures
    # must propagate before any backup/swap side effects (R255 / R261).
    if _try_posix_rename(session, staging_n, dest_n):
        _replace_checkpoint("after_posix_rename")
        return

    if not _remote_path_exists(session, dest_n):
        session.rename(staging_n, dest_n)
        _replace_checkpoint("after_staging_to_dest_fresh")
        return

    backup = _expected_backup_path(dest_n, op_id)
    txn = ReplaceTransaction(
        op_id=op_id,
        dest=dest_n,
        staging=staging_n,
        backup=backup,
        phase=_PHASE_PREPARE,
    )
    if not _validate_txn_for_dest(txn, dest_n):
        raise ValueError("replace artifacts must be siblings of destination")
    _write_replace_marker(session, txn)
    _replace_checkpoint("after_prepare_marker")

    # Intent BEFORE destroying dest (R261).
    txn = replace(txn, phase=_PHASE_INTENT_BACKUP)
    _write_replace_marker(session, txn)
    _replace_checkpoint("after_intent_backup_marker")

    _safe_remove_remote(session, backup)
    session.rename(dest_n, backup)
    _replace_checkpoint("after_dest_to_backup")

    txn = replace(txn, phase=_PHASE_DEST_MOVED)
    _write_replace_marker(session, txn)
    _replace_checkpoint("after_dest_moved_marker")

    try:
        session.rename(staging_n, dest_n)
        _replace_checkpoint("after_staging_to_dest")
    except Exception:
        try:
            if not _remote_path_exists(session, dest_n) and _remote_path_exists(session, backup):
                session.rename(backup, dest_n)
                _clear_staging_and_marker(session, txn)
        except (OSError, FileNotFoundError, RuntimeError):
            pass
        raise

    _safe_remove_remote(session, backup)
    _safe_remove_remote(session, _replace_marker_path(dest_n))
    _replace_checkpoint("after_cleanup")


def atomic_replace_remote(
    session: SftpSession,
    staging: str,
    dest: str,
    *,
    op_id: str | None = None,
) -> None:
    """Move ``staging`` onto ``dest``, replacing an existing file when needed.

    R248 / R255 / R261: prefers classified ``posix_rename``; otherwise durable
    backup/swap with intent-phased markers, atomic marker publish, sibling
    validation, and process-local + remote locks.
    """
    staging_n = _norm_remote(staging)
    dest_n = _norm_remote(dest)
    if staging_n == dest_n:
        return
    oid = (op_id or uuid.uuid4().hex).strip() or uuid.uuid4().hex
    with _lock_for_dest(dest_n):
        status = recover_replace_transaction(session, dest_n)
        if status == "invalid_marker":
            raise RuntimeError(f"invalid replace marker for {dest_n}")
        lock_path = _acquire_remote_replace_lock(session, dest_n, oid)
        try:
            status = recover_replace_transaction(session, dest_n)
            if status == "invalid_marker":
                raise RuntimeError(f"invalid replace marker for {dest_n}")
            _atomic_replace_remote_unlocked(session, staging_n, dest_n, op_id=oid)
        except Exception:
            # Journaled mid-flight failures: restore sole valid copy. Do not
            # delete staging on pre-journal failures (e.g. ambiguous posix EIO).
            recover_replace_transaction(session, dest_n)
            raise
        finally:
            _release_remote_replace_lock(session, dest_n)
            del lock_path


def upload_file(
    session: SftpSession,
    local_path: str,
    remote_path: str,
    *,
    max_bytes: int | None = None,
    chunk_size: int = DOWNLOAD_CHUNK_BYTES,
    cancel: Callable[[], bool] | None = None,
) -> None:
    """Upload one local file to ``remote_path`` with chunked I/O (R243 / R248 / R255 / R261).

    Streams the local file in ``chunk_size`` blocks, enforces a byte cap
    (default :data:`MAX_REMOTE_BYTES` / env), writes to a unique remote
    sibling, then atomically replaces ``remote_path`` via
    :func:`atomic_replace_remote`. ``cancel()`` returning True aborts.
    """
    path = Path(local_path)
    if not path.is_file():
        raise FileNotFoundError(local_path)
    limit = MAX_REMOTE_BYTES if max_bytes is None else int(max_bytes)
    if limit > 0:
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise RuntimeError(f"cannot stat local upload path: {local_path}") from exc
        if size > limit:
            raise RuntimeError(f"upload exceeds size limit ({limit} bytes)")

    dest = _norm_remote(remote_path)
    can_rename = callable(getattr(session, "rename", None))
    staging, op_id = make_upload_staging_path(dest) if can_rename else (dest, "")
    size = max(1, int(chunk_size))

    def _chunks() -> Iterator[bytes]:
        written = 0
        with path.open("rb") as handle:
            while True:
                if cancel is not None and cancel():
                    raise RuntimeError("SSH upload cancelled")
                chunk = handle.read(size)
                if not chunk:
                    break
                written += len(chunk)
                if limit > 0 and written > limit:
                    raise RuntimeError(f"upload exceeds size limit ({limit} bytes)")
                yield chunk

    def _do_upload() -> None:
        if can_rename:
            status = recover_replace_transaction(session, dest)
            if status == "invalid_marker":
                raise RuntimeError(f"invalid replace marker for {dest}")
            _safe_remove_remote(session, staging)
        write_chunks = getattr(session, "write_file_chunks", None)
        if callable(write_chunks):
            write_chunks(staging, _chunks(), max_bytes=limit if limit > 0 else None)
        else:
            data = b"".join(_chunks())
            session.write_bytes(staging, data)
        if can_rename and staging != dest:
            status = recover_replace_transaction(session, dest)
            if status == "invalid_marker":
                raise RuntimeError(f"invalid replace marker for {dest}")
            _atomic_replace_remote_unlocked(session, staging, dest, op_id=op_id)

    try:
        if can_rename:
            with _lock_for_dest(dest):
                lock_path = _acquire_remote_replace_lock(session, dest, op_id or uuid.uuid4().hex)
                try:
                    _do_upload()
                finally:
                    _release_remote_replace_lock(session, dest)
                    del lock_path
        else:
            _do_upload()
    except Exception:
        if can_rename and staging != dest:
            # Never delete the journal blindly — recover may need backup/staging.
            recover_replace_transaction(session, dest)
            if _remote_path_exists(session, staging) and _remote_path_exists(session, dest):
                _safe_remove_remote(session, staging)
        raise


def write_binding(binding: RemoteProjectBinding) -> None:
    """Persist binding next to the local cache root."""
    path = os.path.join(binding.local_root, BINDING_FILENAME)
    atomic_write_text(path, json.dumps(binding.to_dict(), indent=2) + "\n", encoding="utf-8")


def read_binding(local_root: str) -> Optional[RemoteProjectBinding]:
    """Load binding from a local cache directory (unchecked — use ``validate_binding``)."""
    path = os.path.join(local_root, BINDING_FILENAME)
    if not os.path.isfile(path):
        return None
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    try:
        return RemoteProjectBinding(
            profile_id=str(raw["profile_id"]),
            host=str(raw["host"]),
            port=int(raw["port"]),
            user=str(raw.get("user", "")),
            auth=str(raw.get("auth", "key")),
            identity_file=str(raw.get("identity_file", "")),
            remote_root=str(raw["remote_root"]),
            remote_cdm3=str(raw["remote_cdm3"]),
            local_root=str(raw["local_root"]),
            local_cdm3=str(raw["local_cdm3"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def validate_binding(
    binding: RemoteProjectBinding,
    *,
    project_dir: str,
    project_file: str = "",
    settings_dir: Optional[str] = None,
) -> RemoteProjectBinding:
    """Fail closed unless ``binding`` matches the open project + saved profile (R213/R221).

    Checks:

    * ``local_root`` realpath equals the open project directory;
    * ``local_root`` lives under ``<settings>/remote-projects/<profile_id>/``;
    * ``local_root`` equals ``remote_cache_dir(profile, remote_root)`` (R221);
    * ``local_cdm3`` is under ``local_root`` and matches the open ``.cdm3`` when given;
    * ``profile_id`` exists in saved host profiles;
    * ``host`` / ``port`` / ``user`` / ``auth`` match that profile;
    * ``remote_root`` / ``remote_cdm3`` are absolute POSIX paths under the root.
    """
    if not project_dir:
        raise BindingValidationError("project directory is empty")
    project_real = os.path.realpath(project_dir.rstrip(os.sep))
    local_real = os.path.realpath(binding.local_root)
    if local_real != project_real:
        raise BindingValidationError(f"binding local_root {local_real!r} != open project dir {project_real!r}")

    cache_root = os.path.realpath(remote_projects_root(settings_dir))
    try:
        assert_local_path_under(cache_root, local_real)
    except ValueError as exc:
        raise BindingValidationError(f"binding local_root outside remote-projects cache: {exc}") from exc

    profile_cache = os.path.join(cache_root, binding.profile_id)
    try:
        assert_local_path_under(profile_cache, local_real)
    except ValueError as exc:
        raise BindingValidationError(
            f"binding local_root outside profile cache for {binding.profile_id!r}: {exc}"
        ) from exc

    try:
        local_cdm3 = assert_local_path_under(local_real, os.path.realpath(binding.local_cdm3))
    except ValueError as exc:
        raise BindingValidationError(f"binding local_cdm3 escapes local_root: {exc}") from exc
    if not os.path.isfile(local_cdm3):
        raise BindingValidationError(f"binding local_cdm3 is not a file: {local_cdm3}")
    if project_file:
        open_cdm3 = os.path.realpath(project_file)
        if open_cdm3 != local_cdm3:
            raise BindingValidationError(f"binding local_cdm3 {local_cdm3!r} != open project file {open_cdm3!r}")

    profiles = {p.id: p.normalized() for p in load_host_profiles(settings_dir)}
    profile = profiles.get(binding.profile_id)
    if profile is None:
        raise BindingValidationError(f"unknown SSH profile_id: {binding.profile_id!r}")

    auth = (binding.auth or "key").strip().lower()
    if (
        binding.host != profile.host
        or int(binding.port) != int(profile.port)
        or (binding.user or "") != (profile.user or "")
        or auth != profile.auth
    ):
        raise BindingValidationError(f"binding host/port/user/auth does not match saved profile {profile.id!r}")

    remote_root = _norm_remote(binding.remote_root)
    if not remote_root.startswith("/"):
        raise BindingValidationError(f"binding remote_root must be absolute: {binding.remote_root!r}")
    try:
        remote_cdm3 = assert_remote_path_under(remote_root, _norm_remote(binding.remote_cdm3))
    except ValueError as exc:
        raise BindingValidationError(f"binding remote_cdm3 outside remote_root: {exc}") from exc

    # R221: local cache digest must be derived from this profile + remote_root.
    expected_root = os.path.realpath(remote_cache_dir(profile, remote_root, settings_dir))
    if local_real != expected_root:
        raise BindingValidationError(
            f"remote_root/cache identity mismatch: local_root {local_real!r} != expected {expected_root!r}"
        )

    # Return a binding reconciled to trusted profile identity + normalized paths.
    return RemoteProjectBinding(
        profile_id=profile.id,
        host=profile.host,
        port=profile.port,
        user=profile.user,
        auth=profile.auth,
        identity_file=profile.identity_file,
        remote_root=remote_root,
        remote_cdm3=remote_cdm3,
        local_root=local_real,
        local_cdm3=local_cdm3,
    )


def open_remote_project(
    session: SftpSession,
    profile: SshHostProfile,
    remote_path: str,
    *,
    settings_dir: Optional[str] = None,
) -> RemoteProjectBinding:
    """Download a remote project into the local cache and return the binding.

    R185: download into a sibling staging directory, then atomically rename
    into ``local_root`` so a failed sync does not leave a partial cache.
    """
    cfg = profile.normalized()
    remote_cdm3 = find_remote_cdm3(session, remote_path)
    remote_root = _norm_remote(posixpath.dirname(remote_cdm3) or "/")
    cache_root = remote_projects_root(settings_dir)
    local_root = remote_cache_dir(cfg, remote_root, settings_dir)
    os.makedirs(os.path.dirname(local_root) or ".", exist_ok=True)
    staging = make_download_staging_dir(local_root, must_be_under=cache_root)
    try:
        os.makedirs(staging, exist_ok=True)
        download_remote_tree(session, remote_root, staging)
        staged_cdm3 = assert_local_path_under(staging, os.path.join(staging, os.path.basename(remote_cdm3)))
        if not os.path.isfile(staged_cdm3):
            raise FileNotFoundError(f"downloaded tree is missing project file: {staged_cdm3}")
        commit_staged_download(local_root, staging, must_be_under=cache_root)
        staging = ""
    except Exception:
        discard_staged_download(staging, must_be_under=cache_root)
        raise
    local_cdm3 = assert_local_path_under(local_root, os.path.join(local_root, os.path.basename(remote_cdm3)))
    if not os.path.isfile(local_cdm3):
        raise FileNotFoundError(f"downloaded tree is missing project file: {local_cdm3}")
    binding = RemoteProjectBinding(
        profile_id=cfg.id,
        host=cfg.host,
        port=cfg.port,
        user=cfg.user,
        auth=cfg.auth,
        identity_file=cfg.identity_file,
        remote_root=remote_root,
        remote_cdm3=remote_cdm3,
        local_root=local_root,
        local_cdm3=local_cdm3,
    )
    write_binding(binding)
    return binding


def create_remote_project(
    session: SftpSession,
    profile: SshHostProfile,
    remote_parent: str,
    project_name: str,
    *,
    cdm3_body: str,
    settings_dir: Optional[str] = None,
) -> RemoteProjectBinding:
    """Create remote dir + ``.cdm3``, seed local cache, return binding."""
    cfg = profile.normalized()
    name = sanitize_remote_project_name(project_name)
    parent = _norm_remote(remote_parent)
    remote_root = assert_remote_path_under(parent, _norm_remote(posixpath.join(parent, name)))
    remote_cdm3 = assert_remote_path_under(remote_root, _norm_remote(posixpath.join(remote_root, f"{name}.cdm3")))
    if session.isdir(remote_root) or session.isfile(remote_root):
        raise FileExistsError(f"remote path already exists: {remote_root}")
    session.makedirs(remote_root)
    session.write_bytes(remote_cdm3, cdm3_body.encode("utf-8"))
    cache_root = remote_projects_root(settings_dir)
    local_root = remote_cache_dir(cfg, remote_root, settings_dir)
    if os.path.isdir(local_root):
        _rm_tree(local_root, must_be_under=cache_root)
    os.makedirs(local_root, exist_ok=True)
    local_cdm3 = assert_local_path_under(local_root, os.path.join(local_root, f"{name}.cdm3"))
    Path(local_cdm3).write_text(cdm3_body, encoding="utf-8")
    binding = RemoteProjectBinding(
        profile_id=cfg.id,
        host=cfg.host,
        port=cfg.port,
        user=cfg.user,
        auth=cfg.auth,
        identity_file=cfg.identity_file,
        remote_root=remote_root,
        remote_cdm3=remote_cdm3,
        local_root=local_root,
        local_cdm3=local_cdm3,
    )
    write_binding(binding)
    return binding


def default_cdm3_json(project_name: str, extra: Optional[Mapping[str, object]] = None) -> str:
    """Minimal valid ``.cdm3`` body for a new remote project."""
    props: dict[str, object] = {
        "uuid": "",
        "scriptname": "",
        "description": f"Remote SSH project {project_name}",
    }
    if extra:
        props.update(dict(extra))
    return cdm3_json_from_props(props)


def cdm3_json_from_props(props: Mapping[str, object]) -> str:
    """Build a validated ``.cdm3`` JSON document from property mapping."""
    from utils.project import merge_project_defaults, new_project_uuid
    from utils.project_schema import validate_project_props

    data = dict(props)
    if not str(data.get("uuid") or "").strip():
        data["uuid"] = new_project_uuid()
    merged = merge_project_defaults(validate_project_props(data))
    return json.dumps(merged, indent=4) + "\n"


def remote_relpath(project_root: str, remote_path: str) -> str:
    """Return path relative to ``project_root`` when possible (POSIX)."""
    root = _norm_remote(project_root)
    path = _norm_remote(remote_path)
    if path == root:
        return "."
    prefix = root if root.endswith("/") else root + "/"
    if path.startswith(prefix):
        return path[len(prefix) :]
    return path


def sanitize_ssh_profile_id(raw: str) -> str:
    """Return a basename-safe profile id or raise ``ValueError`` (R183).

    Rejects absolute paths, separators, ``.`` / ``..``, and any character
    outside ``[A-Za-z0-9._-]``. Empty input is rejected (callers generate ids).
    """
    text = (raw or "").strip()
    if not text:
        raise ValueError("profile id required")
    if text in (".", "..") or "/" in text or "\\" in text or os.path.isabs(text):
        raise ValueError("invalid profile id: path components are not allowed")
    if os.sep in text or (os.altsep and os.altsep in text):
        raise ValueError("invalid profile id: path separators are not allowed")
    if not _PROFILE_ID_RE.fullmatch(text):
        raise ValueError(
            "invalid profile id: use letters, digits, '.', '_' or '-' (1–80 chars, must start with alphanumeric)"
        )
    return text


def sanitize_remote_project_name(raw: str) -> str:
    """Return a basename-safe project name or raise ``ValueError`` (R183)."""
    name = (raw or "").strip()
    if name.lower().endswith(".cdm3"):
        name = name[: -len(".cdm3")].rstrip()
    if not name:
        raise ValueError("project name required")
    if name in (".", "..") or "/" in name or "\\" in name or os.path.isabs(name):
        raise ValueError("invalid project name: path components are not allowed")
    if os.sep in name or (os.altsep and os.altsep in name):
        raise ValueError("invalid project name: path separators are not allowed")
    if not _PROJECT_NAME_RE.fullmatch(name):
        raise ValueError(
            "invalid project name: use letters, digits, '.', '_' or '-' (1–128 chars, must start with alphanumeric)"
        )
    return name


def assert_remote_path_under(parent: str, child: str) -> str:
    """Ensure POSIX ``child`` is ``parent`` or a strict descendant (R183)."""
    parent_n = _norm_remote(parent)
    child_n = _norm_remote(child)
    if child_n == parent_n:
        return child_n
    prefix = parent_n if parent_n.endswith("/") else parent_n + "/"
    if not child_n.startswith(prefix):
        raise ValueError(f"remote path escapes parent {parent_n!r}: {child_n}")
    return child_n


def assert_local_path_under(root: str, path: str) -> str:
    """Ensure local ``path`` stays under ``root`` via ``commonpath`` (R183)."""
    root_norm = os.path.normpath(os.path.abspath(root))
    path_norm = os.path.normpath(os.path.abspath(path))
    try:
        common = os.path.commonpath([root_norm, path_norm])
    except ValueError as exc:
        raise ValueError(f"local path escapes container {root_norm!r}: {path_norm}") from exc
    if common != root_norm:
        raise ValueError(f"local path escapes container {root_norm!r}: {path_norm}")
    return path_norm


def _settings_base(settings_dir: Optional[str] = None) -> str:
    """Absolute settings directory (may not exist yet)."""
    return os.path.abspath(settings_dir or SETTINGS_DIR)


def _make_profile_id(host: str, user: str, port: int) -> str:
    raw = f"{user or 'user'}@{host}:{port}"
    cleaned = _SAFE_ID.sub("-", raw).strip("-").lower()[:80]
    if not cleaned or not cleaned[0].isalnum():
        cleaned = "h" + (cleaned or "ost")
        cleaned = cleaned[:80]
    # Ensure allowlist match after generation.
    if not _PROFILE_ID_RE.fullmatch(cleaned):
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
        cleaned = f"host-{digest}"
    return cleaned


def _norm_remote(path: str) -> str:
    text = (path or "").replace("\\", "/").strip()
    if not text:
        return "/"
    if text == "/":
        return "/"
    # Keep absolute POSIX form for SFTP.
    if not text.startswith("/"):
        text = "/" + text
    return posixpath.normpath(text)


def _rm_tree(path: str, *, must_be_under: str) -> None:
    """Remove a directory tree only when it is contained under ``must_be_under``."""
    import shutil

    target = assert_local_path_under(must_be_under, path)
    # Extra guard: never delete the container root itself.
    container = os.path.normpath(os.path.abspath(must_be_under))
    if target == container:
        raise ValueError(f"refusing to remove cache container root: {target}")
    shutil.rmtree(target, ignore_errors=True)


__all__ = [
    "BINDING_FILENAME",
    "BindingValidationError",
    "DOWNLOAD_CHUNK_BYTES",
    "FakeSftpSession",
    "HostKeyFingerprintMismatch",
    "MAX_REMOTE_BYTES",
    "MAX_REMOTE_FILES",
    "ParamikoSftpSession",
    "RemoteProjectBinding",
    "RemoteStat",
    "SftpSession",
    "SshHostProfile",
    "UnknownHostKeyError",
    "assert_local_path_under",
    "assert_remote_path_under",
    "atomic_replace_remote",
    "commit_staged_download",
    "connect_paramiko_sftp",
    "create_remote_project",
    "cdm3_json_from_props",
    "default_cdm3_json",
    "discard_staged_download",
    "download_remote_tree",
    "find_remote_cdm3",
    "known_hosts_paths",
    "load_host_profiles",
    "load_ssh_client_host_keys",
    "load_ssh_password",
    "make_download_staging_dir",
    "make_upload_staging_path",
    "normalize_host_key_fingerprint",
    "open_paramiko_ssh_client",
    "open_remote_project",
    "read_binding",
    "recover_replace_transaction",
    "remote_cache_dir",
    "remote_projects_root",
    "remote_relpath",
    "REPLACE_LOCK_SUFFIX",
    "REPLACE_MARKER_SUFFIX",
    "ReplaceTransaction",
    "require_paramiko",
    "resolve_download_limits",
    "sanitize_remote_project_name",
    "sanitize_ssh_profile_id",
    "save_host_profiles",
    "ssh_host_key_fingerprint",
    "store_ssh_password",
    "upload_file",
    "upsert_host_profile",
    "validate_binding",
    "verify_remote_host_key_fingerprint",
    "write_binding",
]
