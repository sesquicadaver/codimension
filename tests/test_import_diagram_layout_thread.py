# -*- coding: utf-8 -*-
"""Import-diagram Graphviz layout runs off the GUI thread."""

from __future__ import annotations

import shutil
import threading

import parsers  # noqa: F401
import pytest
from diagram.importsdgm import _ImportLayoutWorker, layout_import_graph
from ui.qt import QEventLoop, QThread, QTimer

pytestmark = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz 'dot' is not installed")


def test_layout_import_graph_builds_nodes(qapp) -> None:
    """A tiny digraph still normalizes into positioned nodes."""
    graph = layout_import_graph("digraph ImportsDiagram { a -> b; }", 96.0, 96.0)
    assert graph.nodes
    assert qapp is not None


def test_import_layout_worker_runs_off_gui_thread(qapp) -> None:
    """The layout worker must call Graphviz on its own thread."""
    seen: dict[str, object] = {}
    gui = threading.current_thread()
    loop = QEventLoop()

    original = layout_import_graph

    def _tracked(dot_source, dpi_x, dpi_y):
        seen["thread"] = threading.current_thread()
        return original(dot_source, dpi_x, dpi_y)

    import diagram.importsdgm as importsdgm

    importsdgm.layout_import_graph = _tracked
    worker = _ImportLayoutWorker("digraph ImportsDiagram { a -> b; }", 96.0, 96.0)
    thread = QThread()
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.sigFinished.connect(lambda _graph: loop.quit())
    worker.sigFailed.connect(lambda _message: loop.quit())
    worker.sigFinished.connect(thread.quit)
    worker.sigFailed.connect(thread.quit)
    try:
        thread.start()
        QTimer.singleShot(8000, loop.quit)
        loop.exec_()
        thread.wait(2000)
    finally:
        importsdgm.layout_import_graph = original
        if thread.isRunning():
            thread.quit()
            thread.wait(2000)

    assert "thread" in seen
    assert seen["thread"] is not gui
    assert qapp is not None


def test_layout_failure_is_reported(qapp) -> None:
    """A broken dot source fails inside the layout helper."""
    with pytest.raises(Exception):
        layout_import_graph("this is not dot", 96.0, 96.0)
    assert qapp is not None
