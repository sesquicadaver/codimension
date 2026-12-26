# -*- coding: utf-8 -*-
"""L1–L17: low findings from the full review of master@98c15088."""

from __future__ import annotations

import fnmatch
import inspect
import os
import py_compile
import re
import threading
from pathlib import Path

import parsers  # noqa: F401
import pytest

_ROOT = Path(__file__).resolve().parents[1]


def test_l1_check_output_refuses_shell() -> None:
    """checkOutput must not run a command through the shell."""
    from utils.run import checkOutput

    with pytest.raises(Exception, match="shell"):
        checkOutput("echo hi", useShell=True)
    text = (_ROOT / "codimension" / "utils" / "run.py").read_text(encoding="utf-8")
    assert "shell=useShell" not in text
    assert "shell=False" in text


def test_l2_compiled_binary_refuses_foreign_pyc(tmp_path: Path) -> None:
    """getCompiledfileBinary applies the same path gate as disassembly."""
    from analysis.disasm import getCompiledfileBinary

    source = tmp_path / "ok.py"
    source.write_text("X = 1\n", encoding="utf-8")
    foreign_dir = Path.home() / f".cdm-l2-foreign-{os.getpid()}"
    foreign_dir.mkdir(exist_ok=True)
    try:
        foreign = foreign_dir / "evil.pyc"
        py_compile.compile(str(source), str(foreign), doraise=True)
        with pytest.raises(Exception, match="Refusing to deserialize"):
            getCompiledfileBinary(str(foreign), "evil.py", 0)
    finally:
        for child in foreign_dir.iterdir():
            child.unlink()
        foreign_dir.rmdir()


def test_l2_compiled_binary_reads_allowed_pyc(tmp_path: Path) -> None:
    """A .pyc next to its source still returns the binary payload."""
    from analysis.disasm import getCompiledfileBinary

    source = tmp_path / "mod.py"
    source.write_text("VALUE = 2\n", encoding="utf-8")
    pyc = tmp_path / "mod.pyc"
    py_compile.compile(str(source), str(pyc), doraise=True)
    props, content = getCompiledfileBinary(str(pyc), str(source), 0)
    assert props
    assert content[:4]


def test_l3_parse_worker_builds_model_off_gui(qapp, tmp_path) -> None:
    """Participant parse runs on a worker and does not touch the brief GUI cache."""
    from diagram.importsdgm import (
        ImportDiagramOptions,
        ImportParseSnapshot,
        ImportsDiagramDialog,
        _ImportParseWorker,
        build_import_diagram_model,
    )
    from ui.qt import QEventLoop, QThread, QTimer

    source = tmp_path / "mod.py"
    source.write_text("import os\n", encoding="utf-8")
    snapshot = ImportParseSnapshot(
        ImportsDiagramDialog.SingleFile,
        str(source),
        "",
        [str(source)],
        ImportDiagramOptions(),
        str(tmp_path),
    )
    model, errors = build_import_diagram_model(snapshot)
    assert model.modules
    assert isinstance(errors, list)

    seen: dict[str, object] = {}
    gui = threading.current_thread()
    loop = QEventLoop()
    import diagram.importsdgm as importsdgm

    original = importsdgm.build_import_diagram_model

    def _tracked(snapshot_arg, should_cancel=None, on_progress=None):
        seen["thread"] = threading.current_thread()
        return original(snapshot_arg, should_cancel=should_cancel, on_progress=on_progress)

    importsdgm.build_import_diagram_model = _tracked
    worker = _ImportParseWorker(snapshot, threading.Event())
    thread = QThread()
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.sigFinished.connect(lambda _model, _errors: loop.quit())
    worker.sigFailed.connect(lambda _message: loop.quit())
    worker.sigFinished.connect(thread.quit)
    worker.sigFailed.connect(thread.quit)
    try:
        thread.start()
        QTimer.singleShot(8000, loop.quit)
        loop.exec_()
        thread.wait(2000)
    finally:
        importsdgm.build_import_diagram_model = original
    assert seen.get("thread") is not None
    assert seen["thread"] is not gui
    source_text = (_ROOT / "codimension" / "diagram" / "importsdgm.py").read_text(encoding="utf-8")
    assert "class _ImportParseWorker" in source_text
    assert "def __parseNext" not in source_text
    assert "briefModinfoCache.get" not in source_text
    assert qapp is not None


def test_l4_product_print_leftovers_are_gone() -> None:
    """Doc cells and the editor debug helper no longer write to stdout."""
    docitems = (_ROOT / "codimension" / "flowui" / "docitems.py").read_text(encoding="utf-8")
    qpart = (_ROOT / "codimension" / "editor" / "qpartwrap.py").read_text(encoding="utf-8")
    assert "print(" not in docitems
    assert "print(" not in qpart
    assert "logging.debug" in qpart


def test_l5_class_method_scope_iterates_current_item() -> None:
    """ClassMethodScope walks methods of the current class item."""
    text = (_ROOT / "codimension" / "ui" / "outlinebrowser.py").read_text(encoding="utf-8")
    assert "for child in currentItem.childItems:" in text
    class_method = text.split("scopeType == context.ClassMethodScope", 1)[1]
    assert "for item in item.childItems:" not in class_method.split("return True", 1)[0]


def test_l6_draw_badges_delegates_to_above_badges() -> None:
    """CellElement.drawBadges draws the badge row instead of recursing."""
    text = (_ROOT / "codimension" / "flowui" / "cellelement.py").read_text(encoding="utf-8")
    assert "self.aboveBadges.draw(" in text
    assert "self.drawBadges(scene," not in text


def test_l7_qurl_dump_omits_password() -> None:
    """Debugger Qt dump does not emit QUrl.password."""
    text = (_ROOT / "codimension" / "debugger" / "client" / "clientbase_cdm_dbg.py").read_text(encoding="utf-8")
    assert "value.password()" not in text
    assert '("user"' in text


def test_l8_variable_filter_uses_glob_not_raw_regex() -> None:
    """Filter strings are compiled as globs, so regex metacharacters stay literal."""
    text = (_ROOT / "codimension" / "debugger" / "client" / "clientbase_cdm_dbg.py").read_text(encoding="utf-8")
    assert "fnmatch.translate(pattern)" in text
    compiled = re.compile(fnmatch.translate("__*"))
    assert compiled.match("__hidden")
    hostile = re.compile(fnmatch.translate("(a+)+$"))
    assert hostile.match("(a+)+$")
    assert hostile.match("aaaaaaaa") is None


def test_l9_check_sh_matches_ci_static_gates() -> None:
    """scripts/check.sh runs the same ruff and mypy scope as CI."""
    text = (_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
    assert "ruff check codimension cdmplugins" in text
    assert "ruff format --check codimension cdmplugins" in text
    assert "find codimension cdmplugins" in text
    assert "codimension/parsers/flow_ast.py" not in text


def test_l10_constraints_error_names_constraints_check() -> None:
    """A missing pin is reported as a constraints failure."""
    text = (_ROOT / "scripts" / "check_constraints.py").read_text(encoding="utf-8")
    assert "constraints check failed" in text
    assert "docs check failed" not in text


def test_l11_hidden_text_tooltip_escapes_html() -> None:
    """Hidden flow text is HTML-escaped before it becomes a tooltip."""
    text = (_ROOT / "codimension" / "flowui" / "textmixin.py").read_text(encoding="utf-8")
    assert "escape(TextMixin.__getDisplayText(graphicsItem, customText))" in text


def test_l12_module_graphviz_escapes_quotes() -> None:
    """A quote in a module title cannot break the Graphviz label."""
    from diagram.importsdgm import DgmModule, escape_graphviz_label

    box = DgmModule()
    box.objName = "obj0"
    box.kind = DgmModule.UnknownModule
    box.title = 'bad"name'
    rendered = box.toGraphviz()
    assert '\\"' in rendered
    assert escape_graphviz_label('a"b') == 'a\\"b'


def test_l13_cml_validation_walks_match_and_try_star() -> None:
    """CML validation visits match cases and except* clauses."""
    text = (_ROOT / "codimension" / "flowui" / "cml.py").read_text(encoding="utf-8")
    assert "TRY_STAR_FRAGMENT" in text
    assert "MATCH_FRAGMENT" in text
    from cdmcfparser import getControlFlowFromMemory
    from flowui.cml import CMLVersion

    match_src = "match x:\n    case 1:\n        # cml 1 zz\n        y = 1\n"
    cf = getControlFlowFromMemory(match_src)
    warnings = CMLVersion.validateCMLComments(cf, [], set())
    assert warnings
    assert any("zz" in str(item) for item in warnings)


def test_l14_git_analytics_sets_timeout_and_has_plugin_caller() -> None:
    """git log has a deadline and the Git plugin exposes the report."""
    from utils.git_analytics import build_git_analytics

    assert "timeout" in inspect.signature(build_git_analytics).parameters
    plugin = (_ROOT / "cdmplugins" / "git" / "__init__.py").read_text(encoding="utf-8")
    assert "build_git_analytics" in plugin
    assert "Git analytics" in plugin


def test_l15_venv_helpers_set_timeouts() -> None:
    """Default venv create and pip helpers pass a subprocess timeout."""
    text = (_ROOT / "codimension" / "utils" / "venvbootstrap.py").read_text(encoding="utf-8")
    assert "timeout=_VENV_CREATE_TIMEOUT_SEC" in text
    assert "timeout=_PIP_INSTALL_TIMEOUT_SEC" in text


def test_l17_scan_project_respects_file_cap(tmp_path: Path) -> None:
    """Project TODO scan stops at the file ceiling and reports hits."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "todoscanner_l17",
        _ROOT / "cdmplugins" / "todopanel" / "todoscanner.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    files = []
    for index in range(4):
        path = tmp_path / f"mod{index}.py"
        path.write_text(f"# TODO: item {index}\n", encoding="utf-8")
        files.append(str(path))

    class _Project:
        def isLoaded(self):
            return True

        def getProjectDir(self):
            return str(tmp_path) + os.sep

        filesList = files

    results = module.scan_project(_Project(), max_files=2)
    assert len(results) == 2
    source = (_ROOT / "cdmplugins" / "todopanel" / "todoscanner.py").read_text(encoding="utf-8")
    assert "except Exception:" not in source
