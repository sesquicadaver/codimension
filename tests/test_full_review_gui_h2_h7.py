# -*- coding: utf-8 -*-
"""H2–H7: Python 3 / PyQt5 crashes on ordinary IDE actions."""

from __future__ import annotations

from pathlib import Path

import parsers  # noqa: F401
import pytest
from debugger.watchpointmodel import WatchPointModel
from PyQt5.QtCore import QModelIndex


@pytest.fixture
def skin_ready(qapp):
    """Load the default Skin so pixmap and outline modules can import."""
    del qapp
    from utils.globals import GlobalData
    from utils.settings import Settings
    from utils.skin import Skin, populateSampleSkin

    Settings()
    populateSampleSkin()
    skin = Skin()
    skin.loadByName(Settings()["skin"])
    GlobalData().skin = skin
    return GlobalData()


def test_h2_pixmap_context_menu_iterates_plugin_dict(skin_ready, monkeypatch) -> None:
    """Pixmap tab plugin menus must iterate a Python 3 dict."""
    del skin_ready
    from PyQt5.QtWidgets import QMenu
    from ui.pixmapwidget import PixmapTabWidget

    menus = {"ruff": QMenu("Ruff")}

    class _Editors:
        def getPluginMenus(self):
            return menus

    widget = PixmapTabWidget.__new__(PixmapTabWidget)
    widget._PixmapTabWidget__editorsManager = _Editors()
    shown: list[object] = []

    def _exec(self, *_args, **_kwargs):
        shown.append(self)
        return None

    monkeypatch.setattr(QMenu, "exec_", _exec)
    PixmapTabWidget._PixmapTabWidget__onContextMenu(widget, None)
    assert shown


def test_h3_outline_empty_selection_does_not_touch_none(skin_ready) -> None:
    """Clearing the outline selection disables Find where used."""
    del skin_ready
    from ui.outline import FileOutlineViewer, OutlineAttributes
    from ui.viewitems import FunctionItemType

    class _Button:
        def __init__(self) -> None:
            self.enabled = True

        def setEnabled(self, value: bool) -> None:
            self.enabled = bool(value)

    viewer = FileOutlineViewer.__new__(FileOutlineViewer)
    attrs = OutlineAttributes()
    attrs.contentItem = None
    viewer._FileOutlineViewer__currentUUID = "u1"
    viewer._FileOutlineViewer__outlineBrowsers = {"u1": attrs}
    viewer.findButton = _Button()
    FileOutlineViewer._FileOutlineViewer__updateButtons(viewer)
    assert viewer.findButton.enabled is False

    class _Item:
        itemType = FunctionItemType

    attrs.contentItem = _Item()
    FileOutlineViewer._FileOutlineViewer__updateButtons(viewer)
    assert viewer.findButton.enabled is True


def test_h4_watchpoint_edit_and_enable_emit_existing_signal(qapp) -> None:
    """Editing or toggling a watchpoint uses ``sigDataAboutToBeChanged``."""
    del qapp
    model = WatchPointModel()
    model.addWatchPoint("x > 1", "", (False, True, 0))
    index = model.index(0, 0, QModelIndex())
    seen: list[tuple[int, int]] = []

    def _about(start, end) -> None:
        seen.append((start.row(), end.row()))

    model.sigDataAboutToBeChanged.connect(_about)
    model.setWatchPointByIndex(index, "x > 2", "", (False, True, 1))
    model.setWatchPointEnabledByIndex(index, False)
    assert model.getWatchPointByIndex(index)[0] == "x > 2"
    assert model.getWatchPointByIndex(index)[3] is False
    assert seen == [(0, 0), (0, 0)]


def test_h5_text_editor_exposes_delete_all_breakpoints() -> None:
    """Close and delete can call the editor breakpoint helper."""
    source = Path(__file__).resolve().parents[1] / "codimension" / "editor" / "bpmargin.py"
    text = source.read_text(encoding="utf-8")
    assert "len(self._qpart.lines)" in text
    assert "self._qpart.lines()" not in text
    editor_src = Path(__file__).resolve().parents[1] / "codimension" / "editor" / "texteditor.py"
    assert "def deleteAllBreakpoints" in editor_src.read_text(encoding="utf-8")


def test_h5_delete_all_breakpoints_uses_line_count(skin_ready) -> None:
    """``deleteAllBreakpoints`` measures qutepart ``lines`` with ``len``."""
    del skin_ready
    from editor.bpmargin import CDMBreakpointMargin

    captured: list[tuple[int, int]] = []

    class _Lines(list):
        """Sequence stand-in: not callable, supports ``len``."""

    class _Qpart:
        lines = _Lines(["a", "b", "c"])

    margin = CDMBreakpointMargin.__new__(CDMBreakpointMargin)
    margin._qpart = _Qpart()

    def _delete(start, count) -> None:
        captured.append((start, count))

    margin._CDMBreakpointMargin__deleteBreakPointsInLineRange = _delete
    CDMBreakpointMargin.deleteAllBreakpoints(margin)
    assert captured == [(1, 3)]


def test_h6_profile_menu_reads_qaction_data_as_python_object(skin_ready) -> None:
    """Callers/callees selection uses ``QAction.data()`` without ``toString``."""
    del skin_ready
    from profiling.proftable import ProfileTableViewer
    from PyQt5.QtWidgets import QAction, QTreeWidget, QTreeWidgetItem

    table = QTreeWidget()
    item = QTreeWidgetItem(["", "1", "0", "0", "0", "0", "mod.py:1", "fn"])
    table.addTopLevelItem(item)

    class _ProfItem:
        def match(self, locationAndName: str) -> bool:
            return locationAndName == "mod.py:1:fn"

    table.topLevelItem = lambda _index: _ProfItem()  # type: ignore[method-assign]
    table.topLevelItemCount = lambda: 1  # type: ignore[method-assign]
    table.clearSelection = lambda: None  # type: ignore[method-assign]
    table.scrollToItem = lambda _item: None  # type: ignore[method-assign]
    selected: list[object] = []
    table.setCurrentItem = lambda current: selected.append(current)  # type: ignore[method-assign]

    viewer = ProfileTableViewer.__new__(ProfileTableViewer)
    viewer._ProfileTableViewer__table = table
    action = QAction("fn")
    action.setData("mod.py:1:fn")
    ProfileTableViewer._ProfileTableViewer__onCallContextMenu(viewer, action)
    assert selected


def test_h7_find_name_opened_path_uses_text_property() -> None:
    """Find Name without a project reads the editor ``text`` property."""
    source = Path(__file__).resolve().parents[1] / "codimension" / "ui" / "findname.py"
    text = source.read_text(encoding="utf-8")
    assert "widget.getEditor().text()" not in text
    assert "widget.getEditor().text" in text
    sample = type("E", (), {"text": "abc"})()
    assert sample.text == "abc"
    with pytest.raises(TypeError):
        sample.text()
