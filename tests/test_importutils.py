# -*- coding: utf-8 -*-
"""Tests for import resolution helper functions."""

import importlib.util
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS_DIR = os.path.join(ROOT, "codimension", "utils")
PARSERS_DIR = os.path.join(ROOT, "codimension", "parsers")


def _load_importutils():
    """Load importutils without the full IDE dependency chain (Qt-free).

    Stubs are removed afterwards so later test modules see the real ``utils``
    package (collection order used to leave stub ``utils.run`` / ``fileutils``).
    """
    stub_keys = (
        "parsers",
        "parsers.brief_ast",
        "cdmpyparser",
        "utils",
        "utils.fileutils",
        "utils.globals",
        "utils.run",
        "utils.importutils",
    )
    saved = {key: sys.modules.get(key) for key in stub_keys}

    parsers_pkg = types.ModuleType("parsers")
    parsers_pkg.__path__ = [PARSERS_DIR]
    sys.modules["parsers"] = parsers_pkg

    spec = importlib.util.spec_from_file_location(
        "parsers.brief_ast",
        os.path.join(PARSERS_DIR, "brief_ast.py"),
    )
    brief_ast = importlib.util.module_from_spec(spec)
    sys.modules["parsers.brief_ast"] = brief_ast
    spec.loader.exec_module(brief_ast)
    sys.modules["cdmpyparser"] = brief_ast

    utils_pkg = types.ModuleType("utils")
    utils_pkg.__path__ = [UTILS_DIR]
    sys.modules["utils"] = utils_pkg

    fileutils = types.ModuleType("utils.fileutils")
    fileutils.isPythonFile = lambda path: str(path).endswith(".py")
    sys.modules["utils.fileutils"] = fileutils

    globals_mod = types.ModuleType("utils.globals")

    class _Project:
        @staticmethod
        def isLoaded():
            return False

    class _GlobalData:
        originalSysPath = list(sys.path)
        project = _Project()

    globals_mod.GlobalData = lambda: _GlobalData()
    sys.modules["utils.globals"] = globals_mod

    run_mod = types.ModuleType("utils.run")
    run_mod.getProjectPythonPath = lambda _project: None
    run_mod.getVenvSitePackages = lambda _python: None
    sys.modules["utils.run"] = run_mod

    spec = importlib.util.spec_from_file_location(
        "utils.importutils",
        os.path.join(UTILS_DIR, "importutils.py"),
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["utils.importutils"] = module
    try:
        spec.loader.exec_module(module)
        return module
    finally:
        for key, prev in saved.items():
            if prev is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = prev


_importutils = _load_importutils()
getUnresolvedPackageNames = _importutils.getUnresolvedPackageNames
getRequirementsHint = _importutils.getRequirementsHint
buildDirModules = _importutils.buildDirModules


def test_importutils_module_has_no_ui_qt_dependency():
    """R100: importutils must not pull ui.qt (gate + load-time check)."""
    assert not hasattr(_importutils, "QApplication")
    with open(os.path.join(UTILS_DIR, "importutils.py"), encoding="utf-8") as handle:
        source = handle.read()
    assert "ui.qt" not in source
    assert "QApplication" not in source


def test_get_unresolved_package_names_skips_relative_imports():
    """Relative imports must not produce empty pip package hints."""
    errors = [
        "Could not resolve 'from .foo import ...' at line 10",
        "Could not resolve 'from . import x' at line 11",
    ]
    assert getUnresolvedPackageNames(errors) == set()


def test_get_unresolved_package_names_collects_third_party():
    """Absolute third-party imports are collected for pip hints."""
    errors = [
        "Could not resolve 'from numpy import array' at line 2",
        "Could not resolve 'import requests' at line 3",
    ]
    assert getUnresolvedPackageNames(errors) == {"numpy", "requests"}


def test_get_unresolved_package_names_with_file_line_prefix():
    """R177: path:line: prefixes must not break package extraction."""
    errors = [
        "/proj/a.py:2: Could not resolve 'from numpy import array' at line 2",
        "/proj/b.py:3: Could not resolve 'import requests' at line 3",
    ]
    assert getUnresolvedPackageNames(errors) == {"numpy", "requests"}


def test_get_requirements_hint_returns_none_for_relative_only_errors(tmp_path):
    """No misleading pip hint when only relative imports failed."""
    errors = ["Could not resolve 'from .pkg import x' at line 1"]
    unresolved = getUnresolvedPackageNames(errors)
    assert getRequirementsHint(str(tmp_path), unresolved) is None


def test_r278_collect_optional_import_names_try_except_importerror():
    """try/except ImportError imports are optional and not pip packages."""
    collect = _importutils.collectOptionalImportNames
    source = (
        "try:\n"
        "    import native as _native_mod\n"
        "except (ImportError, AttributeError, RuntimeError, OSError):\n"
        "    _native_mod = None\n"
        "import requests\n"
    )
    assert collect(source) == {"native"}


def test_r278_filter_requirement_lines_skips_optional_packages():
    """requirements.txt lines for optional imports are dropped before pip."""
    filter_lines = _importutils.filterRequirementLines
    text = "native\nrequests>=2.0\n"
    filtered, skipped = filter_lines(text, {"native"})
    assert skipped == ["native"]
    assert "requests" in filtered
    assert "native" not in filtered.splitlines()


def test_r278_prepare_requirement_files_drops_empty_after_filter(tmp_path):
    prepare = _importutils.prepareRequirementFilesForInstall
    req = tmp_path / "requirements.txt"
    req.write_text("native\n", encoding="utf-8")
    out_dir = tmp_path / "out"
    paths, skipped = prepare([str(req)], {"native"}, temp_dir=str(out_dir))
    assert paths == []
    assert skipped == ["native"]


def test_build_dir_modules_reports_progress_without_qt(tmp_path):
    """buildDirModules uses a callable progress hook, not Qt widgets."""
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "mod.py").write_text("x = 1\n", encoding="utf-8")
    messages = []
    modules = buildDirModules(str(pkg), progress_callback=messages.append)
    assert "mod" in modules
    assert messages
    assert all(isinstance(m, str) and m.startswith("Scanning ") for m in messages)


def test_resolve_frozen_stdlib_import_os(tmp_path):
    """Frozen stdlib modules (os/io on 3.11+) must resolve, not WARN."""
    resolve_imports = _importutils.resolveImports

    class _Imp:
        def __init__(self, name, line):
            self.name = name
            self.line = line
            self.what = []
            self.alias = ""

    path = str(tmp_path / "mod.py")
    (tmp_path / "mod.py").write_text("import os\nimport io\n", encoding="utf-8")
    resolved, errors = resolve_imports(path, [_Imp("os", 1), _Imp("io", 2)])
    assert not errors, errors
    names = {item[0] for item in resolved}
    assert "os" in names
    assert "io" in names


def test_import_resolution_visible_name_with_import_what():
    """getVisibleName must use ImportWhat.name (not concatenate the object)."""
    import cdmpyparser

    ImportResolution = _importutils.ImportResolution
    imp = cdmpyparser.Import("pkg", 1, 0, 0)
    what = cdmpyparser.ImportWhat("sub", 1, 5, 5)
    imp.what.append(what)
    resolution = ImportResolution(imp, 0, False, "/tmp/pkg/sub.py", None)
    assert resolution.getVisibleName() == "pkg.sub"


def test_import_label_text_and_join_connection_labels_accept_import_what():
    """Graphviz connection labels must coerce ImportWhat to str (diagram build)."""
    import cdmpyparser

    what = cdmpyparser.ImportWhat("estimate", 1, 5, 5)
    assert _importutils.import_label_text(what) == "estimate"
    assert _importutils.import_label_text("plain") == "plain"
    assert _importutils.import_label_text(None) == ""
    joined = _importutils.join_connection_labels([what, "horizon", what])
    assert joined == "estimate\\nhorizon\\nestimate"
    # Exact historical failure mode: str + ImportWhat
    label = ""
    for part in joined.split("\\n"):
        if label:
            label += "\\n"
        label += part
    assert "estimate" in label


def test_resolve_imports_what_list_is_always_str(tmp_path):
    """resolveImports triple[2] must be list[str], never ImportWhat objects."""
    import cdmpyparser

    pkg = tmp_path / "mypkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "sub.py").write_text("X = 1\n", encoding="utf-8")
    src = tmp_path / "mod.py"
    src.write_text("from mypkg import sub\nfrom mypkg.sub import X\n", encoding="utf-8")
    info = cdmpyparser.getBriefModuleInfoFromMemory(src.read_text(encoding="utf-8"), str(src))
    resolved, errors = _importutils.resolveImports(str(src), info.imports)
    assert not errors, errors
    for _name, _path, what in resolved:
        assert isinstance(what, list)
        for item in what:
            assert isinstance(item, str), f"expected str label, got {type(item)!r}: {item!r}"


def test_r281_project_paths_precede_ide_and_file_dir(tmp_path, monkeypatch):
    """R281: project root wins over nested same-name dirs and IDE ``utils``."""
    import cdmpyparser

    project = tmp_path / "proj"
    nested = project / "interceptor" / "vision"
    top_vision = project / "vision"
    nested.mkdir(parents=True)
    top_vision.mkdir()
    (nested / "__init__.py").write_text("", encoding="utf-8")
    (top_vision / "__init__.py").write_text("", encoding="utf-8")
    (top_vision / "horizon_line.py").write_text("def estimate():\n    return 1\n", encoding="utf-8")
    utils_pkg = project / "utils"
    utils_pkg.mkdir()
    (utils_pkg / "__init__.py").write_text("", encoding="utf-8")
    (utils_pkg / "anomaly_detectors.py").write_text("X = 1\n", encoding="utf-8")
    core_pkg = project / "core"
    core_pkg.mkdir()
    (core_pkg / "control_adapter.py").write_text("class C: pass\n", encoding="utf-8")
    vendor_src = project / "third_party" / "freeyams" / "src"
    (vendor_src / "freeyams").mkdir(parents=True)
    (vendor_src / "freeyams" / "__init__.py").write_text("", encoding="utf-8")
    (vendor_src / "freeyams" / "messages.py").write_text("M = 1\n", encoding="utf-8")

    src = project / "interceptor" / "mod.py"
    src.write_text(
        "from vision.horizon_line import estimate\n"
        "from utils.anomaly_detectors import X\n"
        "from core.control_adapter import C\n"
        "from freeyams.messages import M\n",
        encoding="utf-8",
    )

    # Pretend the IDE already imported a colliding ``utils`` package.
    ide_utils = types.ModuleType("utils")
    ide_utils.__file__ = os.path.join(ROOT, "codimension", "utils", "__init__.py")
    ide_utils.__path__ = [os.path.join(ROOT, "codimension", "utils")]
    monkeypatch.setitem(sys.modules, "utils", ide_utils)

    class _Project:
        @staticmethod
        def isLoaded():
            return True

        @staticmethod
        def getProjectDir():
            return str(project) + os.sep

        @staticmethod
        def getImportDirsAsAbsolutePaths():
            return []

    class _GlobalData:
        originalSysPath = list(sys.path)
        project = _Project()

    monkeypatch.setattr(_importutils, "GlobalData", lambda: _GlobalData())

    info = cdmpyparser.getBriefModuleInfoFromMemory(src.read_text(encoding="utf-8"))
    resolved, errors = _importutils.resolveImports(str(src), info.imports)
    assert not errors, errors
    by_name = {name: path for name, path, _what in resolved}
    assert by_name["vision.horizon_line"].endswith(os.path.join("vision", "horizon_line.py"))
    assert "interceptor" not in by_name["vision.horizon_line"]
    assert by_name["utils.anomaly_detectors"].endswith(os.path.join("utils", "anomaly_detectors.py"))
    assert by_name["core.control_adapter"].endswith(os.path.join("core", "control_adapter.py"))
    assert by_name["freeyams.messages"].endswith(os.path.join("freeyams", "messages.py"))


def test_r281_unresolved_skips_project_local_packages(tmp_path):
    """pip hint must not list in-tree packages such as ``app`` / ``core``."""
    project = tmp_path / "proj"
    (project / "app").mkdir(parents=True)
    (project / "app" / "__init__.py").write_text("", encoding="utf-8")
    errors = [
        "Could not resolve 'from app.engine import ...' at line 2",
        "Could not resolve 'import requests' at line 3",
    ]
    names = getUnresolvedPackageNames(errors, project_dir=str(project))
    assert names == {"requests"}
