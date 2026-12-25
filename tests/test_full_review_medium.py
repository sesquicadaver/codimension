# -*- coding: utf-8 -*-
"""M1–M20: medium findings from the full review of master@98c15088."""

from __future__ import annotations

import inspect
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import parsers  # noqa: F401
import pytest

_ROOT = Path(__file__).resolve().parents[1]


class _RedirectHandler(BaseHTTPRequestHandler):
    """HTTP handler that 302s to ``redirect_to`` or returns ``ok-body``."""

    redirect_to = ""

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/go") and self.redirect_to:
            self.send_response(302)
            self.send_header("Location", self.redirect_to)
            self.end_headers()
            return
        body = b"ok-body"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


@pytest.fixture
def http_server():
    """Local HTTP server on an ephemeral port."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _RedirectHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _base(server: ThreadingHTTPServer) -> str:
    host, port = server.server_address[:2]
    return f"http://{host}:{port}"


def test_m1_download_follows_http_redirect(http_server) -> None:
    """Same-host http redirect still returns the final body."""
    from editor.qpartwrap import download_url_bytes
    from utils.webresourcecache import fetch_web_resource_bytes

    _RedirectHandler.redirect_to = _base(http_server) + "/ok"
    url = _base(http_server) + "/go"
    assert download_url_bytes(url, timeout=2, max_bytes=1024) == b"ok-body"
    assert fetch_web_resource_bytes(url, timeout=2, max_bytes=1024) == b"ok-body"


def test_m1_download_rejects_file_redirect(http_server) -> None:
    """A hop onto file: must be refused after the first http URL."""
    from editor.qpartwrap import DownloadError, download_url_bytes
    from utils.webresourcecache import WebResourceError, fetch_web_resource_bytes

    _RedirectHandler.redirect_to = "file:///etc/passwd"
    url = _base(http_server) + "/go"
    with pytest.raises((DownloadError, Exception)):
        download_url_bytes(url, timeout=2, max_bytes=1024)
    with pytest.raises((WebResourceError, Exception)):
        fetch_web_resource_bytes(url, timeout=2, max_bytes=1024)


def test_m1_public_to_private_redirect_refused(monkeypatch) -> None:
    """A public original host must not follow a hop onto loopback."""
    from utils import httpfetch

    monkeypatch.setattr(httpfetch, "_host_is_non_public", lambda host: host in {"127.0.0.1", "localhost"})
    with pytest.raises(httpfetch.HttpFetchError, match="non-public"):
        httpfetch.assert_redirect_target("https://example.com/a", "http://127.0.0.1/secret")


def test_m2_probe_and_checkoutput_accept_timeout() -> None:
    """Interpreter probe passes a finite timeout into checkOutput."""
    from ui.runparamsdlg import probe_python3_interpreter
    from utils.run import checkOutput

    src = inspect.getsource(probe_python3_interpreter)
    assert "timeout=5" in src
    assert "timeout" in inspect.signature(checkOutput).parameters
    assert probe_python3_interpreter(__import__("sys").executable) is True


def test_m3_git_gui_ops_leave_the_gui_thread() -> None:
    """Plugin GUI git commands go through the off-GUI helper."""
    text = (_ROOT / "cdmplugins" / "git" / "__init__.py").read_text(encoding="utf-8")
    assert "_run_git_gui" in text
    assert "call_off_gui" in text
    assert "stdout, stderr, code = run_git(root, args)" not in text
    get_status = text.split("def getStatus", 1)[1].split("def _filter_and_convert", 1)[0]
    assert "run_git(" in get_status
    assert "_run_git_gui" not in get_status


def test_m4_ssh_dialog_offloads_connect_and_open() -> None:
    """SSH project dialog waits off the GUI thread."""
    text = (_ROOT / "codimension" / "ui" / "sshprojectdlg.py").read_text(encoding="utf-8")
    assert "call_off_gui" in text
    assert "open_remote_project" in text


def test_m5_zero_ssh_caps_use_defaults() -> None:
    """CDM_SSH_MAX_*=0 restores the nonzero defaults."""
    from utils.ssh_remote import MAX_REMOTE_BYTES, MAX_REMOTE_FILES, resolve_download_limits

    files, size = resolve_download_limits(max_files=0, max_bytes=0)
    assert files == MAX_REMOTE_FILES
    assert size == MAX_REMOTE_BYTES


def test_m6_roadmap_tip_and_fork_are_current() -> None:
    """Docs tip is the reviewed master and FORK no longer defers R180–R182."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("check_docs", _ROOT / "scripts" / "check_docs.py")
    assert spec is not None and spec.loader is not None
    check_docs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check_docs)
    assert check_docs.check_roadmap_tip_and_fork(_ROOT) == []
    for rel in ("ROADMAP.md", "ROADMAP.uk.md"):
        assert "master@98c15088" in (_ROOT / rel).read_text(encoding="utf-8")
    assert "Відкладено: R180–R182" not in (_ROOT / "FORK.md").read_text(encoding="utf-8")
    assert "Deferred: R180–R182" not in (_ROOT / "FORK.en.md").read_text(encoding="utf-8")


def test_m7_jedi_driver_does_not_wait_on_gui() -> None:
    """Jedi launch must not block the GUI on previous.wait(200)."""
    text = (_ROOT / "codimension" / "autocomplete" / "jediworker.py").read_text(encoding="utf-8")
    assert "wait(200)" not in text


def test_m8_jedi_worker_uses_gui_snapshot() -> None:
    """Worker payloads carry a GUI-captured Jedi environment."""
    worker = (_ROOT / "codimension" / "autocomplete" / "jediworker.py").read_text(encoding="utf-8")
    lists = (_ROOT / "codimension" / "autocomplete" / "completelists.py").read_text(encoding="utf-8")
    assert "snapshot_jedi_environment" in worker
    assert "apply_jedi_environment" in worker
    assert "jediEnv" in worker
    assert "threading.local" in lists


def test_m9_ruff_on_save_uses_qprocess_driver() -> None:
    """Format-on-save must not call subprocess.run on the GUI thread."""
    text = (_ROOT / "cdmplugins" / "ruffformat" / "__init__.py").read_text(encoding="utf-8")
    after = text.split("def __onAfterSave", 1)[1].split("def __canRun", 1)[0]
    assert "subprocess.run" not in after
    assert "__formatDriver.start" in after


def test_m10_mcp_cfg_and_taint_prefer_session_sources(tmp_path: Path) -> None:
    """Unsaved walker text wins over a later disk rewrite."""
    from mcp_backend import tools
    from mcp_backend.policy import WorkspacePolicy
    from mcp_backend.session import WorkspaceSession

    src = tmp_path / "mod.py"
    src.write_text("def greet():\n    return 1\n", encoding="utf-8")
    session = WorkspaceSession(policy=WorkspacePolicy(allowed_root=str(tmp_path)))
    tools.open_workspace(session, str(tmp_path))
    resolved = session.resolve_under_root("mod.py")
    session.sources[resolved] = "def greet(cmd):\n    import os\n    os.system(cmd)\n"
    src.write_text("def greet():\n    return 2\n", encoding="utf-8")
    cfg = tools.get_cfg(session, "mod.py")
    assert cfg["nodes"]
    taint = tools.analyze_taint(session, "mod.py", function="greet")
    assert taint["function"] == "greet"
    assert "os.system" not in src.read_text(encoding="utf-8")
    assert taint["findings"]


def test_m11_update_check_runs_off_gui() -> None:
    """Update check and verified download leave the GUI thread."""
    text = (_ROOT / "codimension" / "ui" / "mainwindow.py").read_text(encoding="utf-8")
    body = text.split("def _onCheckForUpdates", 1)[1].split("def _onAbout", 1)[0]
    assert "call_off_gui(check_for_updates" in body
    assert "download_and_verify" in body
    assert "call_off_gui" in body


def test_m12_pylint_uses_tool_host_and_rcfile_timeout() -> None:
    """Pylint resolves the project interpreter and bounds rcfile generation."""
    text = (_ROOT / "cdmplugins" / "pylint" / "pylintdriver.py").read_text(encoding="utf-8")
    assert "ensure_tool_python_and_environment" in text
    assert 'module="pylint"' in text
    assert "waitForFinished(_RCFILE_TIMEOUT_MS)" in text
    assert "self.__process.start(sys.executable" not in text


def test_m13_debug_server_remaps_remaining_filenames() -> None:
    """ClearBP, syntax, exception, call trace, condition, and signal remap paths."""
    text = (_ROOT / "codimension" / "debugger" / "server.py").read_text(encoding="utf-8")
    for name in (
        "__handleClearBP",
        "__handleSyntaxError",
        "__handleException",
        "__handleCallTrace",
        "__handleBPConditionError",
        "__handleSignal",
    ):
        chunk = text.split(f"def {name}", 1)[1].split("\n    def ", 1)[0]
        assert "remap_debug_" in chunk, name


def test_m14_call_trace_ignores_unmatched_column() -> None:
    """Unexpected column text returns before openFile."""
    text = (_ROOT / "codimension" / "debugger" / "calltraceviewer.py").read_text(encoding="utf-8")
    body = text.split("def __itemActivated", 1)[1].split("class CallTraceViewer", 1)[0]
    assert "exactMatch" in body
    assert "return" in body


def test_m15_vulture_has_timeout_cap_and_off_gui() -> None:
    """Dead-code analysis bounds vulture and runs it off the GUI thread."""
    text = (_ROOT / "codimension" / "analysis" / "notused.py").read_text(encoding="utf-8")
    assert "VULTURE_TIMEOUT_SEC" in text
    assert "VULTURE_STDOUT_CAP" in text
    assert "call_off_gui" in text
    assert "process.stdout.read()" not in text


def test_m16_plantuml_timeouts() -> None:
    """PlantUML subprocess and thread wait have deadlines."""
    text = (_ROOT / "codimension" / "utils" / "plantumlcache.py").read_text(encoding="utf-8")
    assert "timeout=30" in text
    assert "wait(5000)" in text


def test_m17_plain_dot_timeout() -> None:
    """Graphviz layout for import diagrams has a timeout."""
    text = (_ROOT / "codimension" / "diagram" / "plaindotparser.py").read_text(encoding="utf-8")
    assert 'checkOutput(["dot", "-Tplain", fName], timeout=30)' in text


def test_m18_prologue_timeout_guards_widget() -> None:
    """Non-redirected DEBUG timeout must not touch a missing widget."""
    text = (_ROOT / "codimension" / "utils" / "runmanager.py").read_text(encoding="utf-8")
    body = text.split("def __onPrologueTimer", 1)[1]
    assert "item.widget is not None" in body


def test_m19_overlay_notify_does_not_parse_and_flow_uses_worker(tmp_path: Path) -> None:
    """Flow redraw schedules a worker; notify reuses cache only."""
    from utils.dependency_overlay import DependencyOverlayLayer
    from utils.overlay_host import flow_overlay_host, notify_flow_overlays

    host = flow_overlay_host()
    host.registry = type(host.registry)()
    layer = DependencyOverlayLayer()
    host.register(layer)
    notify_flow_overlays("redraw", path=str(tmp_path / "x.py"))
    assert layer.last_badge is not None
    assert layer.last_badge.edge_count == 0

    flow = (_ROOT / "codimension" / "editor" / "flowuiwidget.py").read_text(encoding="utf-8")
    assert "__scheduleDepsOverlay" in flow
    assert "build_graph_from_snapshot" in flow
    overlay = (_ROOT / "codimension" / "utils" / "dependency_overlay.py").read_text(encoding="utf-8")
    assert "parse=False" in overlay


def test_m20_kubectl_sets_timeout() -> None:
    """Live kubectl subprocesses have a timeout."""
    text = (_ROOT / "codimension" / "utils" / "k8s_execution.py").read_text(encoding="utf-8")
    assert text.count("timeout=max(1.0, float(self._wait_timeout_sec))") >= 2


def test_call_off_gui_returns_value(qapp) -> None:
    """The helper returns the worker result without freezing the event loop."""
    del qapp
    from ui.threadcall import call_off_gui

    seen = {"thread": None}

    def _work():
        seen["thread"] = threading.current_thread()
        time.sleep(0.01)
        return 7

    assert call_off_gui(_work, timeout_ms=5000) == 7
    assert seen["thread"] is not threading.current_thread()
