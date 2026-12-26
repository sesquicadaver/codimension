# -*- coding: utf-8 -*-
#
# codimension - graphics python two-way code editor and analyzer
# Copyright (C) 2010-2017  Sergey Satskiy <sergey.satskiy@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#

"""imports diagram dialog"""

import logging
import os
import os.path
import threading

from cdmpyparser import getBriefModuleInfoFromFile, getBriefModuleInfoFromMemory
from ui.qt import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QLabel,
    QObject,
    QProgressBar,
    Qt,
    QThread,
    QTimer,
    QVBoxLayout,
    pyqtSignal,
)
from utils.fileutils import isPythonFileHeadless
from utils.globals import GlobalData
from utils.importutils import (
    collectOptionalImportNamesFromFiles,
    getRequirementsHint,
    getUnresolvedPackageNames,
    import_label_text,
    resolveImports,
)
from utils.pixmapcache import getPixmap
from utils.project_scan import is_packaging_artifact_basename, path_has_packaging_artifact

from .importsdgmgraphics import (
    ImportsDgmBuiltInModule,
    ImportsDgmDependConn,
    ImportsDgmDocConn,
    ImportsDgmDocNote,
    ImportsDgmEdgeLabel,
    ImportsDgmModuleOfInterest,
    ImportsDgmOtherPrjModule,
    ImportsDgmSystemWideModule,
    ImportsDgmUnknownModule,
)
from .plaindotparser import getGraphFromDescriptionData


def layout_import_graph(dot_source, dpi_x, dpi_y):
    """Run Graphviz and normalize the graph. Safe to call off the GUI thread."""
    graph = getGraphFromDescriptionData(dot_source)
    graph.normalize(dpi_x, dpi_y)
    return graph


def escape_graphviz_label(text):
    """Escape a Graphviz quoted-label value."""
    return str(text or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def collect_directory_python_files(root, should_cancel=None):
    """Collect Python files under ``root`` in the same order as the GUI scan.

    Directory listing order is preserved. Packaging artifacts are skipped with
    the same rules as the previous in-dialog walk. ``isPythonFileHeadless``
    keeps the Python classification without Qt icons.
    """
    files: list[str] = []
    scan_root = os.path.realpath(root)

    def _walk(path):
        if should_cancel is not None and should_cancel():
            return
        at_root = False
        try:
            at_root = os.path.realpath(path.rstrip(os.path.sep)) == scan_root
        except OSError:
            at_root = False
        for item in os.listdir(path):
            if should_cancel is not None and should_cancel():
                return
            if is_packaging_artifact_basename(item, at_project_root=at_root):
                continue
            if os.path.isdir(path + item):
                _walk(path + item + os.path.sep)
                continue
            if isPythonFileHeadless(path + item):
                files.append(os.path.realpath(path + item))

    _walk(scan_root + os.path.sep)
    return files


def collect_project_python_files(file_names, project_dir, should_cancel=None):
    """Filter a project file snapshot to Python participants, preserving order."""
    files: list[str] = []
    seen: set[str] = set()
    for fName in file_names:
        if should_cancel is not None and should_cancel():
            return files
        if not isPythonFileHeadless(fName):
            continue
        if path_has_packaging_artifact(fName, project_dir):
            continue
        real = os.path.realpath(fName)
        if real in seen:
            continue
        seen.add(real)
        files.append(real)
    return files


class _ImportScanWorker(QObject):
    """Directory or project participant scan for one import diagram."""

    sigFinished = pyqtSignal(object)
    sigFailed = pyqtSignal(str)

    def __init__(self, what, path, file_names, project_dir, cancel_event):
        QObject.__init__(self)
        self.__what = what
        self.__path = path
        self.__fileNames = list(file_names or [])
        self.__projectDir = project_dir
        self.__cancel = cancel_event

    def run(self):
        """Scan participants off the GUI thread and emit the file list."""
        try:
            cancelled = self.__cancel.is_set
            if self.__what == ImportsDiagramDialog.ProjectFiles:
                files = collect_project_python_files(self.__fileNames, self.__projectDir, cancelled)
            else:
                files = collect_directory_python_files(self.__path, cancelled)
            self.sigFinished.emit(files)
        except Exception as exc:
            self.sigFailed.emit(str(exc) or exc.__class__.__name__)


class ImportParseSnapshot:
    """GUI-captured inputs for an off-thread import-diagram parse."""

    def __init__(self, what, path, buf, files, options, project_dir):
        self.what = what
        self.path = path
        self.buf = buf
        self.files = list(files or [])
        self.options = options
        self.project_dir = project_dir or ""


def _module_title(fName):
    """Extract a module name out of the file name."""
    baseTitle = os.path.basename(fName).split(".")[0]
    if baseTitle != "__init__":
        return baseTitle
    dirName = os.path.dirname(fName)
    topDir = os.path.basename(dirName)
    return topDir + "(" + baseTitle + ")"


def _is_local_or_project(fName, resolvedPath, project_dir):
    """True if the module is a project one or is in the nested dirs."""
    if resolvedPath is None:
        return False
    if not os.path.isabs(resolvedPath):
        return False
    if project_dir:
        try:
            resolved = os.path.realpath(resolvedPath)
            root = os.path.realpath(project_dir)
            if resolved == root or resolved.startswith(root.rstrip(os.path.sep) + os.path.sep):
                return True
        except OSError:
            pass
    resolvedDir = os.path.dirname(resolvedPath)
    baseDir = os.path.dirname(fName)
    return resolvedDir.startswith(baseDir)


def _add_box_info(box, info, options):
    """Copy brief-module members onto a diagram box when options ask for them."""
    if info.docstring is not None:
        box.docstring = info.docstring.text
    if options.includeClasses:
        for klass in info.classes:
            box.classes.append(klass)
    if options.includeFuncs:
        for func in info.functions:
            box.funcs.append(func)
    if options.includeGlobs:
        for glob in info.globals:
            box.globs.append(glob)
    if options.includeConnText:
        for imp in info.imports:
            box.imports.append(imp)


def _system_wide_docstring(path):
    """Return a system-wide module docstring without Qt file classification."""
    if not isPythonFileHeadless(path):
        return ""
    try:
        info = getBriefModuleInfoFromFile(path)
        if info.docstring is not None:
            return info.docstring.text
    except Exception:
        return ""
    return ""


def _add_docstring_box(model, info, fName, modBoxName, options):
    """Add a docstring box when the diagram options request one."""
    if not options.includeDocs or info.docstring is None:
        return
    docBox = DgmDocstring()
    docBox.docstring = info.docstring
    docBox.refFile = fName
    docBoxName = model.addDocstringBox(docBox)
    conn = DgmConnection()
    conn.kind = DgmConnection.ModuleDoc
    conn.source = modBoxName
    conn.target = docBoxName
    model.addConnection(conn)
    rank = DgmRank()
    rank.firstObj = modBoxName
    rank.secondObj = docBoxName
    model.addRank(rank)


def _add_file_to_model(model, info, fName, options, project_dir, errors):
    """Add one parsed participant to ``model`` (safe off the GUI thread)."""
    if fName.endswith("__init__.py"):
        if not info.classes and not info.functions and not info.globals and not info.imports:
            return

    modBox = DgmModule()
    modBox.refFile = os.path.realpath(fName) if fName else fName
    modBox.kind = DgmModule.ModuleOfInterest
    modBox.title = _module_title(modBox.refFile)
    _add_box_info(modBox, info, options)
    modBoxName = model.addModule(modBox)
    _add_docstring_box(model, info, fName, modBoxName, options)

    resolvedImports, resolve_errors = resolveImports(fName, info.imports)
    if resolve_errors:
        errors.extend(resolve_errors)

    for item in resolvedImports:
        importName = item[0]
        resolvedPath = item[1]
        importedNames = item[2]
        impBox = DgmModule()
        impBox.title = importName
        if _is_local_or_project(fName, resolvedPath, project_dir):
            impBox.kind = DgmModule.OtherProjectModule
            impBox.refFile = os.path.realpath(resolvedPath)
            if isPythonFileHeadless(resolvedPath):
                otherInfo = getBriefModuleInfoFromFile(resolvedPath)
                _add_box_info(impBox, otherInfo, options)
        elif resolvedPath is None:
            impBox.kind = DgmModule.UnknownModule
        elif os.path.isabs(resolvedPath):
            impBox.kind = DgmModule.SystemWideModule
            impBox.refFile = os.path.realpath(resolvedPath)
            impBox.docstring = _system_wide_docstring(resolvedPath)
        else:
            impBox.kind = DgmModule.BuiltInModule

        impBoxName = model.addModule(impBox)
        impConn = DgmConnection()
        impConn.kind = DgmConnection.ModuleDependency
        impConn.source = modBoxName
        impConn.target = impBoxName
        if options.includeConnText:
            for impWhat in importedNames:
                text = import_label_text(impWhat)
                if text:
                    impConn.labels.append(text)
        model.addConnection(impConn)


def build_import_diagram_model(snapshot, should_cancel=None, on_progress=None):
    """Parse participants and return ``(model, errors)``. Safe off the GUI thread."""
    model = ImportDiagramModel()
    errors: list[str] = []
    if snapshot.what == ImportsDiagramDialog.SingleBuffer:
        info = getBriefModuleInfoFromMemory(str(snapshot.buf))
        _add_file_to_model(model, info, snapshot.path, snapshot.options, snapshot.project_dir, errors)
        if on_progress is not None:
            on_progress(1, snapshot.path)
        return model, errors

    files = snapshot.files
    if snapshot.what == ImportsDiagramDialog.SingleFile and not files:
        files = [snapshot.path]
    for index, fName in enumerate(files):
        if should_cancel is not None and should_cancel():
            break
        if on_progress is not None:
            on_progress(index + 1, fName)
        info = getBriefModuleInfoFromFile(fName)
        _add_file_to_model(model, info, fName, snapshot.options, snapshot.project_dir, errors)
    return model, errors


class _ImportParseWorker(QObject):
    """Parse import-diagram participants off the GUI thread."""

    sigFinished = pyqtSignal(object, object)
    sigProgress = pyqtSignal(int, str)
    sigFailed = pyqtSignal(str)

    def __init__(self, snapshot, cancel_event):
        QObject.__init__(self)
        self.__snapshot = snapshot
        self.__cancel = cancel_event

    def run(self):
        """Build the diagram model and emit it with collected import errors."""
        try:
            model, errors = build_import_diagram_model(
                self.__snapshot,
                should_cancel=self.__cancel.is_set,
                on_progress=lambda index, name: self.sigProgress.emit(index, name),
            )
            self.sigFinished.emit(model, errors)
        except Exception as exc:
            self.sigFailed.emit(str(exc) or exc.__class__.__name__)


class _ImportLayoutWorker(QObject):
    """Graphviz layout for one import diagram."""

    sigFinished = pyqtSignal(object)
    sigFailed = pyqtSignal(str)

    def __init__(self, dot_source, dpi_x, dpi_y):
        QObject.__init__(self)
        self.__dot = dot_source
        self.__dpiX = dpi_x
        self.__dpiY = dpi_y

    def run(self):
        """Layout the diagram and emit the normalized graph."""
        try:
            self.sigFinished.emit(layout_import_graph(self.__dot, self.__dpiX, self.__dpiY))
        except Exception as exc:
            self.sigFailed.emit(str(exc) or exc.__class__.__name__)


class DgmConnection:
    """Holds information about one connection"""

    # Connection types
    ModuleDoc = 0
    ModuleDependency = 1

    def __init__(self):
        self.objName = ""  # Unique object name
        self.kind = -1  # See connection types
        self.source = ""  # Connection start point
        self.target = ""  # Connection end point
        self.labels = []  # Connection labels: list of what imported

    def toGraphviz(self):
        """Serialize the connection in graphviz format"""
        attributes = 'id="' + self.objName + '", arrowhead=none'
        # Labels may historically hold ImportWhat objects from brief_ast; coerce.
        parts = []
        for item in self.labels or ():
            text = import_label_text(item)
            if text:
                parts.append(escape_graphviz_label(text))
        label = "\\n".join(parts)
        if label != "":
            attributes += ', label="' + label + '", fontname=Arial, fontsize=10'

        return self.source + " -> " + self.target + "[ " + attributes + " ];"

    def __eq__(self, other):
        """Checks if the connection connects the same objects"""
        return self.source == other.source and self.target == other.target


class DgmDocstring:
    """Holds information about one docstring"""

    def __init__(self):
        self.objName = ""  # Unique object name
        self.docstring = None  # Module docstring object

        self.refFile = ""  # File of the docstring

    def toGraphviz(self):
        """Serialize the docstring box in graphviz format"""
        escapedText = escape_graphviz_label(self.docstring.text)
        attributes = "shape=box, fontname=Arial, fontsize=10"
        return self.objName + " [ " + attributes + ', label="' + escapedText + '" ];'


class DgmModule:
    """Holds information about one module"""

    # Module types
    ModuleOfInterest = 0
    OtherProjectModule = 1
    SystemWideModule = 2
    BuiltInModule = 3
    UnknownModule = 4

    def __init__(self):
        self.objName = ""  # Unique object name
        self.kind = -1  # See module types
        self.title = ""  # title
        self.classes = []  # list of classes objects
        self.funcs = []  # list of funcs objects
        self.globs = []  # list of global var objects
        self.imports = []  # list of imports

        self.refFile = ""  # File of the module
        self.docstring = ""

    def toGraphviz(self):
        """Serialize the module box in graphviz format"""
        classesPart = ""
        funcsPart = ""
        globsPart = ""

        for klass in self.classes:
            if classesPart != "":
                classesPart += "\\n"
            classesPart += escape_graphviz_label(klass.name)
        for func in self.funcs:
            if funcsPart != "":
                funcsPart += "\\n"
            funcsPart += escape_graphviz_label(func.name)
        for glob in self.globs:
            if globsPart != "":
                globsPart += "\\n"
            globsPart += escape_graphviz_label(glob.name)

        spareForTopBottom = "\\n"

        attributes = "shape=box, fontname=Arial, fontsize=10"

        if self.isProjectModule():
            return (
                self.objName
                + " [ "
                + attributes
                + ', label="'
                + spareForTopBottom
                + escape_graphviz_label(self.title)
                + "\\n"
                + classesPart
                + "\\n"
                + funcsPart
                + "\\n"
                + globsPart
                + '" ];'
            )
        return self.objName + " [ " + attributes + ', label="' + escape_graphviz_label(self.title) + '" ];'

    def isProjectModule(self):
        """True if belongs to the project or the dir of interest"""
        return self.kind in [self.ModuleOfInterest, self.OtherProjectModule]

    def __eq__(self, other):
        """Compares two module boxes when they are added to the data model"""
        if self.isProjectModule() and other.isProjectModule():
            left = os.path.realpath(self.refFile) if self.refFile else ""
            right = os.path.realpath(other.refFile) if other.refFile else ""
            return left == right
        return self.refFile == other.refFile and self.kind == other.kind and self.title == other.title

    def getTooltip(self):
        """Provides a tooltip"""
        tooltip = ""
        if self.refFile != "":
            tooltip = self.refFile
        if self.docstring != "":
            if tooltip != "":
                tooltip += "\n\n"
            tooltip += self.docstring
        return tooltip


class DgmRank:
    """Holds information about one rank"""

    def __init__(self):
        self.firstObj = ""
        self.secondObj = ""

    def __eq__(self, other):
        """Compares two ranks"""
        return self.firstObj == other.firstObj and self.secondObj == other.secondObj

    def toGraphviz(self):
        """Serialize the rank in graphviz format"""
        return (
            '{ rank=same; "'
            + escape_graphviz_label(self.firstObj)
            + '"; "'
            + escape_graphviz_label(self.secondObj)
            + '"; }'
        )


class ImportDiagramModel:
    """Holds information about data model of an import diagram"""

    def __init__(self):
        self.modules = []
        self.docstrings = []
        self.connections = []
        self.ranks = []

        self.__objectsCounter = -1

    def clear(self):
        """Clears the diagram model"""
        self.modules = []
        self.docstrings = []
        self.connections = []
        self.ranks = []

        self.__objectsCounter = -1

    def toGraphviz(self):
        """Serialize the import diagram in graphviz format"""
        result = "digraph ImportsDiagram { "
        for item in self.docstrings:
            result += item.toGraphviz() + "\n"
        for item in self.modules:
            result += item.toGraphviz() + "\n"
        for item in self.connections:
            result += item.toGraphviz() + "\n"
        for item in self.ranks:
            result += item.toGraphviz() + "\n"
        result += "}"
        return result

    def __newName(self):
        """Generates a short name for the graphviz objects"""
        self.__objectsCounter += 1
        return "obj" + str(self.__objectsCounter)

    def addRank(self, rank):
        """Adds a rank"""
        for idx in range(0, len(self.ranks)):
            if self.ranks[idx] == rank:
                return
        self.ranks.append(rank)

    def addConnection(self, conn):
        """Adds a connection and provides its name"""
        # The connections can be added twice if there are two import directives
        index = -1
        for idx in range(0, len(self.connections)):
            if self.connections[idx] == conn:
                index = idx
                break

        if index == -1:
            # new connection, generate name and add
            conn.objName = self.__newName()
            self.connections.append(conn)
            return conn.objName

        # There is already such a connection. So merge labels.
        self.connections[index].labels += conn.labels
        return self.connections[index].objName

    def addDocstringBox(self, docBox):
        """Adds a module docstring"""
        # Docstring boxes cannot appear twice so just add it
        docBox.objName = self.__newName()
        self.docstrings.append(docBox)
        return docBox.objName

    def addModule(self, modBox):
        """Adds a module box"""
        # It might happened that the same module appeared more than once
        index = -1
        for idx in range(0, len(self.modules)):
            if self.modules[idx] == modBox:
                index = idx
                break

        if index == -1:
            # New module box, generate name and add it
            modBox.objName = self.__newName()
            self.modules.append(modBox)
            return modBox.objName

        # There is already such a box, so the box type might need to be
        # adjusted
        if modBox.kind == self.modules[index].kind:
            return self.modules[index].objName

        if modBox.kind == DgmModule.ModuleOfInterest:
            # Replace the existed one with a new one but keep the object name
            modBox.objName = self.modules[index].objName
            self.modules[index] = modBox
            return modBox.objName

        # No need in adjustments
        return self.modules[index].objName

    def findModule(self, name):
        """Searches for a module by the object name"""
        for obj in self.modules:
            if obj.objName == name:
                return obj
        return None

    def findConnection(self, name, tail=""):
        """Searches for a connection by the object name"""
        if tail == "":
            # Search by the connection name
            for obj in self.connections:
                if obj.objName == name:
                    return obj
            return None

        # Search by the name of the objects it connects
        for obj in self.connections:
            if obj.source == name and obj.target == tail:
                return obj
        return None

    def findDocstring(self, name):
        """Searches for a docstring by the object name"""
        for obj in self.docstrings:
            if obj.objName == name:
                return obj
        return None


class ImportDiagramOptions:
    """Holds the generated diagram settings"""

    def __init__(self):
        self.includeClasses = True
        self.includeFuncs = True
        self.includeGlobs = True
        self.includeDocs = False
        self.includeConnText = True


class ImportsDiagramDialog(QDialog):
    """Imports diagram properties dialog implementation"""

    # Options of providing a diagram
    SingleFile = 0
    DirectoryFiles = 1
    ProjectFiles = 2
    SingleBuffer = 3

    def __init__(self, option, path="", parent=None):
        QDialog.__init__(self, parent)

        self.__cancelRequest = False
        self.__inProgress = False
        self.__option = option
        self.__path = path

        # Avoid pylint complains
        self.includeClassesBox = None
        self.includeFuncsBox = None
        self.includeGlobsBox = None
        self.includeDocsBox = None
        self.includeConnTextBox = None

        self.options = ImportDiagramOptions()

        self.__createLayout()
        title = "Imports diagram settings for "
        if self.__option == self.SingleFile:
            title += os.path.basename(self.__path)
        elif self.__option == self.DirectoryFiles:
            title += "directory " + self.__path
        elif self.__option == self.ProjectFiles:
            title += "the whole project"
        else:
            title += "modified file " + os.path.basename(self.__path)
        self.setWindowTitle(title)

    def __updateOptions(self, state=None):
        """Updates the saved options"""
        self.options.includeClasses = self.includeClassesBox.isChecked()
        self.options.includeFuncs = self.includeFuncsBox.isChecked()
        self.options.includeGlobs = self.includeGlobsBox.isChecked()
        self.options.includeDocs = self.includeDocsBox.isChecked()
        self.options.includeConnText = self.includeConnTextBox.isChecked()

    def __createLayout(self):
        """Creates the dialog layout"""
        self.resize(400, 100)
        self.setSizeGripEnabled(True)

        verticalLayout = QVBoxLayout(self)

        # Check boxes
        self.includeClassesBox = QCheckBox(self)
        self.includeClassesBox.setText("Show &classes in modules")
        self.includeClassesBox.setChecked(self.options.includeClasses)
        self.includeClassesBox.stateChanged.connect(self.__updateOptions)
        self.includeFuncsBox = QCheckBox(self)
        self.includeFuncsBox.setText("Show &functions in modules")
        self.includeFuncsBox.setChecked(self.options.includeFuncs)
        self.includeFuncsBox.stateChanged.connect(self.__updateOptions)
        self.includeGlobsBox = QCheckBox(self)
        self.includeGlobsBox.setText("Show &global variables in modules")
        self.includeGlobsBox.setChecked(self.options.includeGlobs)
        self.includeGlobsBox.stateChanged.connect(self.__updateOptions)
        self.includeDocsBox = QCheckBox(self)
        self.includeDocsBox.setText("Show modules &docstrings")
        self.includeDocsBox.setChecked(self.options.includeDocs)
        self.includeDocsBox.stateChanged.connect(self.__updateOptions)
        self.includeConnTextBox = QCheckBox(self)
        self.includeConnTextBox.setText("Show connection &labels")
        self.includeConnTextBox.setChecked(self.options.includeConnText)
        self.includeConnTextBox.stateChanged.connect(self.__updateOptions)

        verticalLayout.addWidget(self.includeClassesBox)
        verticalLayout.addWidget(self.includeFuncsBox)
        verticalLayout.addWidget(self.includeGlobsBox)
        verticalLayout.addWidget(self.includeDocsBox)
        verticalLayout.addWidget(self.includeConnTextBox)

        # Buttons at the bottom
        buttonBox = QDialogButtonBox(self)
        buttonBox.setOrientation(Qt.Horizontal)
        buttonBox.setStandardButtons(QDialogButtonBox.Cancel)
        generateButton = buttonBox.addButton("Generate", QDialogButtonBox.ActionRole)
        generateButton.setDefault(True)
        generateButton.clicked.connect(self.accept)
        verticalLayout.addWidget(buttonBox)

        buttonBox.rejected.connect(self.close)


class ImportsDiagramProgress(QDialog):
    """Progress of the diagram generator"""

    def __init__(self, what, options, path="", buf="", parent=None):
        QDialog.__init__(self, parent)
        self.__cancelRequest = False
        self.__inProgress = False

        self.__what = what
        self.__options = options
        self.__path = path  # could be a dir or a file
        self.__buf = buf  # content in case of a modified file

        # Working process data
        self.__participantFiles = []  # Collected list of files
        self.__projectImportDirs = []
        self.__projectImportsCache = {}  # utils.settings -> /full/path/to.py
        self.__dirsToImportsCache = {}  # /dir/path -> { my.mod: path.py, ... }

        self.dataModel = ImportDiagramModel()
        self.scene = QGraphicsScene()
        self.__layoutThread = None
        self.__layoutWorker = None
        self.__scanThread = None
        self.__scanWorker = None
        self.__parseThread = None
        self.__parseWorker = None
        self.__scanCancel = threading.Event()
        self.__parseIndex = 0

        # Avoid pylint complains
        self.progressBar = None
        self.infoLabel = None

        self.__createLayout()
        self.setWindowTitle("Imports/dependencies diagram generator")
        QTimer.singleShot(0, self.__process)

    def keyPressEvent(self, event):
        """Processes the ESC key specifically"""
        if event.key() == Qt.Key_Escape:
            self.__onClose()
        else:
            QDialog.keyPressEvent(self, event)

    def __createLayout(self):
        """Creates the dialog layout"""
        self.resize(450, 20)
        self.setSizeGripEnabled(True)

        verticalLayout = QVBoxLayout(self)

        # Info label
        self.infoLabel = QLabel(self)
        verticalLayout.addWidget(self.infoLabel)

        # Progress bar
        self.progressBar = QProgressBar(self)
        self.progressBar.setValue(0)
        self.progressBar.setOrientation(Qt.Horizontal)
        verticalLayout.addWidget(self.progressBar)

        # Buttons
        buttonBox = QDialogButtonBox(self)
        buttonBox.setOrientation(Qt.Horizontal)
        buttonBox.setStandardButtons(QDialogButtonBox.Close)
        verticalLayout.addWidget(buttonBox)

        buttonBox.rejected.connect(self.__onClose)

    def __onClose(self):
        """triggered when the close button is clicked"""
        self.__cancelRequest = True
        self.__scanCancel.set()
        if not self.__inProgress:
            self.close()

    def __buildParticipants(self):
        """Builds a list of participating files and dirs"""
        if self.__what in [ImportsDiagramDialog.SingleBuffer, ImportsDiagramDialog.SingleFile]:
            # File exists but could be modified
            self.__path = os.path.realpath(self.__path)
            self.__participantFiles.append(self.__path)
            return

        if self.__what == ImportsDiagramDialog.ProjectFiles:
            project = GlobalData().project
            project_dir = project.getProjectDir() if project.isLoaded() else None
            self.__participantFiles = collect_project_python_files(list(project.filesList), project_dir)
            return

        # This is a recursive directory
        self.__path = os.path.realpath(self.__path)
        self.__participantFiles = collect_directory_python_files(self.__path)

    def __process(self):
        """Start participant discovery, then parse the model off the GUI thread."""
        # Intermediate working data
        self.__participantFiles = []
        self.__projectImportDirs = []
        self.__projectImportsCache = {}
        self.__allImportErrors = []
        self.__parseIndex = 0

        self.dataModel.clear()
        self.__inProgress = True

        try:
            self.infoLabel.setText("Building the list of files to analyze...")

            if self.__what in [ImportsDiagramDialog.DirectoryFiles, ImportsDiagramDialog.ProjectFiles]:
                self.__startParticipantScan()
                return

            # Single file / buffer: the participant list is one path.
            self.__buildParticipants()
            self.__beginParse()
        except Exception as exc:
            self.__failProgress(exc)

    def __startParticipantScan(self):
        """Collect directory or project participants off the GUI thread."""
        project = GlobalData().project
        project_dir = project.getProjectDir() if project.isLoaded() else None
        file_names = list(project.filesList) if self.__what == ImportsDiagramDialog.ProjectFiles else []
        scan_path = self.__path
        if self.__what == ImportsDiagramDialog.DirectoryFiles:
            scan_path = os.path.realpath(self.__path)
            self.__path = scan_path
        self.__scanCancel.clear()
        self.__scanWorker = _ImportScanWorker(
            self.__what,
            scan_path,
            file_names,
            project_dir,
            self.__scanCancel,
        )
        self.__scanThread = QThread(self)
        self.__scanWorker.moveToThread(self.__scanThread)
        self.__scanThread.started.connect(self.__scanWorker.run)
        self.__scanWorker.sigFinished.connect(self.__onScanFinished)
        self.__scanWorker.sigFailed.connect(self.__onScanFailed)
        self.__scanWorker.sigFinished.connect(self.__scanThread.quit)
        self.__scanWorker.sigFailed.connect(self.__scanThread.quit)
        self.__scanWorker.sigFinished.connect(self.__scanWorker.deleteLater)
        self.__scanWorker.sigFailed.connect(self.__scanWorker.deleteLater)
        self.__scanThread.start()

    def __onScanFailed(self, message):
        """Close the progress dialog when the participant scan fails."""
        self.__failProgress(Exception(message))

    def __onScanFinished(self, files):
        """Start parse after the worker returns the participant list."""
        if not self.__inProgress:
            return
        if self.__cancelRequest:
            QApplication.restoreOverrideCursor()
            self.__inProgress = False
            self.close()
            return
        self.__participantFiles = list(files or [])
        self.__beginParse()

    def __beginParse(self):
        """Snapshot GUI inputs and parse participants on a worker thread."""
        try:
            if self.__cancelRequest:
                QApplication.restoreOverrideCursor()
                self.close()
                return
            project = GlobalData().project
            project_dir = project.getProjectDir() if project.isLoaded() else ""
            files = list(self.__participantFiles or [])
            self.progressBar.setRange(0, max(1, len(files) or 1))
            snapshot = ImportParseSnapshot(
                self.__what,
                self.__path,
                self.__buf,
                files,
                self.__options,
                project_dir,
            )
            self.__scanCancel.clear()
            self.__parseWorker = _ImportParseWorker(snapshot, self.__scanCancel)
            self.__parseThread = QThread(self)
            self.__parseWorker.moveToThread(self.__parseThread)
            self.__parseThread.started.connect(self.__parseWorker.run)
            self.__parseWorker.sigProgress.connect(self.__onParseProgress)
            self.__parseWorker.sigFinished.connect(self.__onParseFinished)
            self.__parseWorker.sigFailed.connect(self.__onParseFailed)
            self.__parseWorker.sigFinished.connect(self.__parseThread.quit)
            self.__parseWorker.sigFailed.connect(self.__parseThread.quit)
            self.__parseWorker.sigFinished.connect(self.__parseWorker.deleteLater)
            self.__parseWorker.sigFailed.connect(self.__parseWorker.deleteLater)
            self.__parseThread.start()
        except Exception as exc:
            self.__failProgress(exc)

    def __onParseProgress(self, index, fName):
        """Update the progress label while the worker parses one file."""
        if not self.__inProgress:
            return
        self.progressBar.setValue(index)
        if fName:
            self.infoLabel.setText("Analyzing " + str(fName) + "...")

    def __onParseFailed(self, message):
        """Close the progress dialog when participant parse fails."""
        self.__failProgress(Exception(message))

    def __onParseFinished(self, model, errors):
        """Install the worker model and start Graphviz layout."""
        if not self.__inProgress:
            return
        if self.__cancelRequest:
            QApplication.restoreOverrideCursor()
            if model is not None:
                model.clear()
            self.dataModel.clear()
            self.__inProgress = False
            self.close()
            return
        self.dataModel = model if model is not None else ImportDiagramModel()
        self.__allImportErrors = list(errors or [])
        self.__finishParse()

    def __finishParse(self):
        """Drop scan state and start Graphviz layout off the GUI thread."""
        self.__participantFiles = None
        self.__projectImportDirs = None
        self.__projectImportsCache = None
        self.infoLabel.setText("Generating layout using graphviz...")
        self.__startLayout(self.dataModel.toGraphviz(), self.physicalDpiX(), self.physicalDpiY())

    def __failProgress(self, exc):
        """Close the progress dialog after a parse or scan failure."""
        QApplication.restoreOverrideCursor()
        logging.error(str(exc))
        self.__inProgress = False
        self.__onClose()

    def __startLayout(self, dot_source, dpi_x, dpi_y):
        """Start Graphviz layout on a worker thread."""
        self.__layoutWorker = _ImportLayoutWorker(dot_source, dpi_x, dpi_y)
        self.__layoutThread = QThread(self)
        self.__layoutWorker.moveToThread(self.__layoutThread)
        self.__layoutThread.started.connect(self.__layoutWorker.run)
        self.__layoutWorker.sigFinished.connect(self.__onLayoutFinished)
        self.__layoutWorker.sigFailed.connect(self.__onLayoutFailed)
        self.__layoutWorker.sigFinished.connect(self.__layoutThread.quit)
        self.__layoutWorker.sigFailed.connect(self.__layoutThread.quit)
        self.__layoutWorker.sigFinished.connect(self.__layoutWorker.deleteLater)
        self.__layoutWorker.sigFailed.connect(self.__layoutWorker.deleteLater)
        self.__layoutThread.start()

    def __onLayoutFailed(self, message):
        """Close the progress dialog when Graphviz layout fails."""
        QApplication.restoreOverrideCursor()
        logging.error(message)
        self.__inProgress = False
        self.__onClose()

    def __onLayoutFinished(self, graph):
        """Build the graphics scene on the GUI thread after Graphviz returns."""
        if self.__cancelRequest:
            QApplication.restoreOverrideCursor()
            if self.dataModel is not None:
                self.dataModel.clear()
            self.__inProgress = False
            self.close()
            return
        try:
            self.infoLabel.setText("Generating graphics scene...")
            self.__buildGraphicsScene(graph)
            self.dataModel = None
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            logging.error(str(exc))
            self.__inProgress = False
            self.__onClose()
            return

        QApplication.restoreOverrideCursor()
        self.infoLabel.setText("Done")
        self.__inProgress = False

        if self.__allImportErrors:
            optional = set()
            if GlobalData().project.isLoaded():
                optional = collectOptionalImportNamesFromFiles(GlobalData().project.filesList)
            unresolved = (
                getUnresolvedPackageNames(
                    self.__allImportErrors,
                    project_dir=GlobalData().project.getProjectDir() if GlobalData().project.isLoaded() else None,
                )
                - optional
            )
            hint = getRequirementsHint(
                GlobalData().project.getProjectDir() if GlobalData().project.isLoaded() else None,
                unresolved,
            )
            if hint:
                logging.warning(hint)
            else:
                logging.warning(
                    "Could not resolve %d import(s). This is often caused by relative imports "
                    "or project path settings, not missing pip packages.",
                    len(self.__allImportErrors),
                )
            # R177: always emit sample path:line errors (after hint) for Log click-to-source.
            for err in self.__allImportErrors[:10]:
                logging.warning(err)
            if len(self.__allImportErrors) > 10:
                logging.warning("... and %d more", len(self.__allImportErrors) - 10)

        self.accept()

    def __buildGraphicsScene(self, graph):
        """Builds the QT graphics scene"""
        self.scene.clear()
        self.scene.setSceneRect(0, 0, graph.width, graph.height)

        for edge in graph.edges:
            # self.scene.addItem( GraphicsEdge( edge, self ) )
            dataModelObj = self.dataModel.findConnection(edge.tail, edge.head)
            if dataModelObj is None:
                raise Exception("Cannot find the following connection: " + edge.tail + " -> " + edge.head)

            if dataModelObj.kind == DgmConnection.ModuleDoc:
                modObj = self.dataModel.findModule(dataModelObj.source)
                if modObj is None:
                    raise Exception("Cannot find module object: " + dataModelObj.source)
                self.scene.addItem(ImportsDgmDocConn(edge, modObj))
                continue
            if dataModelObj.kind == DgmConnection.ModuleDependency:
                # Find the source module object first
                modObj = self.dataModel.findModule(dataModelObj.source)
                if modObj is None:
                    raise Exception("Cannot find module object: " + dataModelObj.source)
                self.scene.addItem(ImportsDgmDependConn(edge, modObj, dataModelObj))

                if edge.label != "":
                    self.scene.addItem(ImportsDgmEdgeLabel(edge, modObj))
                continue

            raise Exception("Unexpected type of connection: " + str(dataModelObj.kind))

        for node in graph.nodes:
            dataModelObj = self.dataModel.findModule(node.name)
            if dataModelObj is None:
                dataModelObj = self.dataModel.findDocstring(node.name)
            if dataModelObj is None:
                raise Exception("Cannot find object " + node.name)

            if isinstance(dataModelObj, DgmDocstring):
                self.scene.addItem(ImportsDgmDocNote(node, dataModelObj.refFile, dataModelObj.docstring))
                continue

            # OK, this is a module rectangle. Switch by type of the module.
            if dataModelObj.kind == DgmModule.ModuleOfInterest:
                self.scene.addItem(
                    ImportsDgmModuleOfInterest(node, dataModelObj.refFile, dataModelObj, self.physicalDpiX())
                )
            elif dataModelObj.kind == DgmModule.OtherProjectModule:
                self.scene.addItem(
                    ImportsDgmOtherPrjModule(node, dataModelObj.refFile, dataModelObj, self.physicalDpiX())
                )
            elif dataModelObj.kind == DgmModule.SystemWideModule:
                self.scene.addItem(ImportsDgmSystemWideModule(node, dataModelObj.refFile, dataModelObj.docstring))
            elif dataModelObj.kind == DgmModule.BuiltInModule:
                self.scene.addItem(ImportsDgmBuiltInModule(node))
            elif dataModelObj.kind == DgmModule.UnknownModule:
                self.scene.addItem(ImportsDgmUnknownModule(node))
            else:
                raise Exception("Unexpected type of module: " + str(dataModelObj.kind))

            tooltip = dataModelObj.getTooltip()
            if tooltip:
                pixmap = getPixmap("diagramdoc.png")
                docItem = QGraphicsPixmapItem(pixmap)
                docItem.setToolTip(tooltip)
                posX = node.posX + node.width / 2.0 - pixmap.width() / 2.0
                posY = node.posY - node.height / 2.0 - pixmap.height() / 2.0
                docItem.setPos(posX, posY)
                self.scene.addItem(docItem)
