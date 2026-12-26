# -*- coding: utf-8 -*-
"""M6: unhandled-exception dialog must treat exception markup as text."""

from __future__ import annotations

import html

import parsers  # noqa: F401


def test_exception_markup_stays_text_in_dialog_html() -> None:
    """Markup in the exception message and path must not become HTML tags."""
    import codimension.codimension as cdm

    payload = '<img src=x onerror="alert(1)">'
    path = "/tmp/<settings>/unhandledexceptions.log"
    trace = "Traceback (most recent call last):\nRuntimeError: " + payload
    body = cdm.format_unhandled_exception_html(True, path, False, trace)

    assert payload not in body
    assert html.escape(payload) in body
    assert "<img" not in body
    assert html.escape(path) in body
    assert body.count("<pre>") == 1
    assert body.count("</pre>") == 1


def test_truncated_stack_closes_pre() -> None:
    """A stack longer than 32 lines must close ``<pre>``, not open a second one."""
    import codimension.codimension as cdm

    lines = ["<script>alert(1)</script>"] + ["line %s" % index for index in range(40)]
    body = cdm.format_unhandled_exception_html(False, "/tmp/log", True, "\n".join(lines))

    assert "<script>" not in body
    assert html.escape("<script>alert(1)</script>") in body
    assert "truncated" in body
    assert body.count("<pre>") == 1
    assert body.count("</pre>") == 1
    assert "</pre></body></html>" in body


def test_exception_hook_dialog_receives_escaped_markup(monkeypatch) -> None:
    """exceptionHook must pass escaped HTML to the modal dialog."""
    import codimension.codimension as cdm

    shown = {}

    class _App:
        def exit(self, _code: int) -> None:
            return

    class _GD:
        application = _App()
        mainWindow = object()

        def getLogViewerContent(self):
            return ""

    def _warning(_parent, _title, message):
        shown["message"] = message

    monkeypatch.setattr(cdm, "GlobalData", lambda: _GD())
    monkeypatch.setattr(cdm, "SETTINGS_DIR", "/tmp/")
    monkeypatch.setattr(cdm.QMessageBox, "warning", staticmethod(_warning))
    monkeypatch.setattr(cdm.QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr("builtins.open", lambda *a, **k: (_ for _ in ()).throw(OSError("no")))

    payload = "<b>not-bold</b>"
    cdm.exceptionHook(RuntimeError, RuntimeError(payload), None)
    assert payload not in shown["message"]
    assert html.escape(payload) in shown["message"]
