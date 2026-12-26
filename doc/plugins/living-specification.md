# Living Specification: Плагіни Codimension

> **Мова / Language:** Українська | [English](../en/plugins/living-specification.md)

<!-- markdownlint-disable MD060 -->

**Версія:** 1.11  
**Дата:** 2026-12-26  
**Джерело:** [plugins-implementation-plan.md](plugins-implementation-plan.md)

Матриця відповідності «ТЗ → модуль → тести». Оновлюється при кожній зміні плагінів.

---

## 1. Матриця ТЗ → модуль → тести

| ТЗ (план) | Модуль | Файли | Тести |
| --------- | ------ | ----- | ----- |
| **Фаза 1: Coverage** | cdmplugins.coverage | coverage.cdmp, __init__.py, coveragedriver.py, coverageresultviewer.py | Smoke: Run with coverage (Ctrl+Shift+C), вкладка результатів |
| **Фаза 2: Bandit** | cdmplugins.bandit | bandit.cdmp, __init__.py, banditdriver.py (LintDriverBase), banditresultviewer.py | Smoke: Run bandit (Ctrl+Shift+B); unit: tests/test_lint_drivers.py |
| **Фаза 3: pip-audit** | cdmplugins.pipaudit | pipaudit.cdmp, __init__.py, pipauditdriver.py, pipauditresultviewer.py | Smoke: Audit dependencies (Ctrl+Shift+A), вкладка CVE |
| **Фаза 4: Ruff format** | cdmplugins.ruffformat | ruffformat.cdmp, __init__.py, ruffformatdriver.py, ruffformatconfig.py | Smoke: Format (Ctrl+Shift+F), format-on-save (config) |
| **Фаза 5: TODO panel** | cdmplugins.todopanel | todopanel.cdmp, __init__.py, todopaneldriver.py, todopanelviewer.py, todoscanner.py | Smoke: Scan TODO (Ctrl+Shift+O), unit: tests/test_todoscanner.py |
| **Референс: Ruff** | cdmplugins.ruff | ruff.cdmp, __init__.py, ruffdriver.py (LintDriverBase), ruffresultviewer.py | Smoke: Run ruff (Ctrl+Shift+R); unit: tests/test_lint_drivers.py |
| **Референс: Mypy** | cdmplugins.mypy | mypy.cdmp, mypydriver.py (JSONL) | Smoke: Ctrl+Shift+M; unit: tests/test_lint_drivers.py |
| **Референс: Pytest** | cdmplugins.pytest | pytest.cdmp, __init__.py, pytestdriver.py, pytestresultviewer.py | Smoke: Run pytest (Ctrl+Shift+T) |
| **Базовий клас** | cdmplugins.lintdriverbase | lintdriverbase.py, process_env.py | systemEnvironment + non-blocking stop |
| **Git VCS / PAT** | cdmplugins.git | gitconfig.py, credentials.py, githubapi.py | gh→keyring→0600; tests/test_credentials_and_atomic.py |
| **Atomic `.cdm3`** | utils.atomic_io / project_schema | atomic_io.py, project_schema.py, project.py | atomic save; schema on load/update/reload; R190/R219 external reload=`updateProperties` + `__rebuildAfterPropertyChange`; UUID immutable; **R228** blank disk UUID restored atomically; `userProjectDir` never remounted mid-session |
| **Project scan T050–T052 / R277** | utils.project_scan / project / watcher | project_scan.py, project.py, watcher.py | path-aware exclude; packaging ``build``/``dist`` skip; symlink visited; async scan; tests/test_project_scan.py, tests/test_import_diagram_r277.py |
| **Slow-scan ignore prompt** | utils.slow_scan_prompt / ui.slowscanignoredlg / project | 30s → hot dir + ancestor combo (top-level default); Continue does not persist seen; Accept applies; tests/test_slow_scan_prompt.py |
| **qutepart drawLine float** | editor.qutepart_compat / qpartwrap / texteditor | Override indent paint with int coords (never monkeypatch ``QPainter.drawLine`` — breaks ``QLineF``); tests/test_qutepart_compat.py |
| **flow_ast docstring spans** | parsers.flow_ast + flowui.scopeitems | `_DocstringFrag` body/beginLine/sideComment; scopeitems підставляє span з ``body``, якщо полів немає, тож hide-decorators scroll restore не падає | tests/test_flow_ast.py; tests/conformance/test_flow_docstrings.py; tests/test_scopeitems_docstring_spans.py |
| **Pylint toolbar (Import DGM)** | cdmplugins.pylint + editor_toolbar | Bundled 1.0.5; skip non-PlainTextEditor; tests/test_editor_toolbar_helper.py |
| Packaging / CI T060–T067 | pyproject / CI | pyproject.toml, requirements.txt, requirements-runtime.txt, constraints.txt, ci.yml, release.yml, scripts/offscreen_gui_smoke.py | deps groups; matrix 3.10–3.13; constraints gate; wheel; offscreen smoke; release verify; **R260** coverage gate on core/infra/app/plugins/utils/mcp (≥65%) + `tests/test_reliability_r260.py` |
| **Shim identity T071–T073** | parsers / bootstrap | parsers/__init__.py, check_package_relative_imports.py | unified cdmpyparser/cdmcfparser aliases; T072 CI gate |
| **Headless core T080–T082** | core / infrastructure | core/syntax.py, core/flow.py, infrastructure/* | tests/test_core_headless.py |
| **ApplicationServices R101 / R236** | app | app/__init__.py, app/services.py | headless façade + fakes; create/load/switch/unload; tests/test_app_services.py; test_app_services_r236.py; T085 covers `codimension/app` |
| **App routing R102 / R236** | ui + globals + startup | globals.py `appServices`; mainwindow / mainmenu / projectviewer / recentprojectsviewer / codimension.py | UI→app→project (no direct createNew/load/unload); **R257**/**R265** prevalidate + full detach/unload/load/attach transaction + rollback; tests/test_r102_app_routing.py, test_app_services_r257.py, test_app_services_r265.py |
| **Smoke + wrapt R197/R276** | scripts/offscreen_gui_smoke + inspect_compat + pylintdriver | graceful Qt teardown; formatargspec for wrapt 1.12; pylint subprocess via ``pylint_python_argv``; імпорт wrapt пропускається, якщо пакета немає | tests/test_r197_smoke_wrapt.py |
| **Core import graph T085 / R100** | CI + utils | scripts/check_core_import_graph.py; utils/importutils.py | no Qt/UI in core/infrastructure/app; `importutils` Qt-free + progress callback; tests/test_importutils.py, test_t085_core_import_graph.py |
| **MainWindow routing T083** | ui.mainwindow / mainwindow_debug | mainwindow.py, mainwindow_debug.py | MRO mixins; no extendInstance; DebuggerMixin |
| **Lazy GlobalData T084** | utils.globals | globals.py | create-on-first-call; tests/test_globals_lazy.py |
| **Debugger session e2e T100–T102** | debugger + utils.run / runmanager | run.py (`_debuggerClientPath`); tests/debugger/ | session-first offscreen: stop-at-first-line, continue, step/stop |
| **Debugger CI T103** | CI | `.github/workflows/ci.yml` | `QT_QPA_PLATFORM=offscreen pytest tests/debugger/ -m debugger_session` |
| **Debugger mixin routing T110–T111** | ui.mainwindow_debug + tests/debugger | host.py `create_mixin_host`; test_mixin_routing.py | switchDebugMode chrome + `_onDbgGo`→remoteContinue |
| **Debugger widget smoke T120** | debugger.bpwp / excpt | test_widgets_bpwp.py, test_widgets_exceptions.py; pytest-qt | offscreen panel add/clear/ignore; Skin bootstrap fixture |
| **Debugger full-IDE T130** | ui.mainwindow + utils.skin | `ide_bootstrap.py`, `test_full_ide_smoke.py`; `PACKAGE_SKIN_DIR` package-relative; `.github/workflows/debugger-full-ide-nightly.yml` | env `CDM_FULL_IDE_SMOKE=1`; nightly (не PR-blocker); моніторити workflow |
| **Project venv bootstrap T140** | utils.venvbootstrap + ui.venvsetupdlg / venvprocess | venvbootstrap.py, venvsetupdlg.py, venvprocess.py; tests/test_venv_bootstrap.py, test_venv_process.py | explicit VENV/Update; async QProcess; R189 create-in-final + backup/rollback (no staging rename) |
| **Analysis env refresh T141** | utils.venvbootstrap + project + status bar | `describeAnalysisPythonSource`, `requestAnalysisEnvironmentRefresh`, `Project.refreshAnalysisEnvironment`, `sbAnalysisEnv`; tests/test_venv_bootstrap.py | re-analyze after VENV/Update; Env: project/session/auto/IDE; unresolved opt-in multi-select |
| **AnalysisEnvironment R110** | utils.analysis_environment | analysis_environment.py | frozen dataclass (path/kind/site-packages/project_id); parity with describe kinds; tests/test_analysis_environment.py |
| **buildAnalysisEnvironment R111** | utils.venvbootstrap | `buildAnalysisEnvironment`; `getEffectiveProjectPython` / status via env | single constructor; precedence tests in test_analysis_environment.py |
| **Drivers ↔ AnalysisEnvironment R112** | cdmplugins.process_env + drivers | `resolve_tool_python_and_environment`; LintDriverBase / coverage / pytest / pipaudit / ruffformat | PYTHONPATH/VIRTUAL_ENV from env; tests/test_lint_drivers.py, test_process_env.py |
| **Analysis cache registry R113** | utils.analysis_cache + brief/flow caches | `invalidate(project\|file\|env)`; ControlFlowInfoCache; wire env refresh / FS / save | tests/test_analysis_cache.py |
| **Auto-attach project venv R114** | utils.venvbootstrap + Settings + Options | `maybeAutoAttachProjectVenv`; superseded by R176 policy | tests/test_venv_bootstrap.py |
| **Project venv policy R176** | utils.venvbootstrap + Settings + Options + status bar | `projectVenvPolicy` (`manual`/`auto_session`/`auto_persist`); `applyProjectVenvPolicyOnOpen`; diagnostics WARNINGs; Env: double-click | tests/test_venv_bootstrap.py |
| **Log click-to-source R177** | utils.log_location + ui.logviewer + importutils | `parse_log_location`; import errors `path:line:`; Log click → `openFile`; frozen stdlib resolved | tests/test_log_location.py, test_importutils.py |
| **Tool host fallback R178** | cdmplugins.process_env | `python_module_available`; explicit `use_ide_host` (no silent fallback) | tests/test_process_env.py |
| **Install missing tool R179** | cdmplugins.tool_host + drivers | Dialog Install / IDE once / Cancel; pip into mutable project venv | tests/test_process_env.py |
| **Tool probe env isolation** | cdmplugins.process_env | Clean-env ``python_module_available``; strip IDE PYTHONPATH for tool QProcess | tests/test_process_env.py |
| **Product docs isolation** | utils.embedded_docs + package_docs_filter + doc/user | Help fail-closed → `doc/user/index.md`; shared wheel filter; no repo-root `.cdm3` | tests/test_embedded_docs.py |
| **Recent files prune** | utils.fsenv + recent viewer + IDE smoke | Drop missing/`pytest-of-*`/`t130-script`; smoke uses temp Settings dir | tests/test_fsenv.py |
| **Recent projects prune** | utils.settings + recentprojectsviewer + ui.filedialogs | Native dir pickers; QFileSystemModel completers; prune/clear recent `.cdm3` | tests/test_recent_projects_prune.py |
| **Local deploy ctl** | scripts/codimension_ctl.sh + run_codimension.sh | install/uninstall for `.venv`; optional desktop; `--purge-config`; launch via run script | manual smoke after install |
| **Qt plugins R279** | ui.qt_bootstrap + run_codimension.sh | ``QT_PLUGIN_PATH`` → PyQt5 ``Qt5/plugins``; restore cleared ``libraryPaths`` before QApplication | tests/test_qt_bootstrap_r279.py |
| **Qt plugins C1** | ui.qt_bootstrap + tests/conftest.py + run_codimension.sh | Якщо ``QLibraryInfo`` шлях без ``platforms/``, fallback на ``realpath(PyQt5.__file__/Qt5/plugins)``; pytest bootstrap до QApplication | tests/test_qt_bootstrap_r279.py |
| **Debugger string decode H1** | debugger.variablesbrowser | ``ast.literal_eval`` лише для ``str``; без ``eval`` у процесі IDE | tests/test_debugger_string_decode_h1.py |
| **Interpreter probe H2** | ui.runparamsdlg | ``[path, '-c', code]`` без shell; відхиляти не-файл | tests/test_interpreter_probe_h2.py |
| **URL download H3** | editor.qpartwrap | лише http/https; timeout на urlopen; стеля байтів; worker thread | tests/test_url_download_h3.py |
| **Brief token index H4** | parsers.source_spans | абсолютні позиції токенів один раз; бінарний пошук заголовка | tests/test_source_spans.py, tests/test_brief_positions.py, tests/conformance/test_brief_contract.py |
| **Jedi worker H5** | autocomplete.jediworker + editor.texteditor | complete/signatures/definitions поза GUI; debounce/cancel; кеш префікса | tests/test_jedi_worker_h5.py |
| **killAll deadline M7** | utils.runmanager | дедлайн очікування redirected процесів; повторний stop після timeout | tests/test_killall_deadline_m7.py |
| **Exception HTML M6** | codimension.py exceptionHook | html.escape шляху і stack trace; truncated form закриває `</pre>` | tests/test_exception_html_m6.py |
| **Web resource caps M4** | utils.webresourcecache | лише http/https; timeout і стеля байтів як H3; bounded wait; BackgroundTaskRegistry | tests/test_webresource_caps_m4.py |
| **GitHub API cap M5** | cdmplugins.git.githubapi | чанкове читання успішного тіла і HTTPError зі стелею; overflow без розбору JSON | tests/test_github_api_cap_m5.py |
| **TODO walk M2** | cdmplugins.todopanel.todoscanner | skip `.venv`/`.git`/кешів; стеля файлів і часу обходу | tests/test_todoscanner.py |
| **TODO worker M3** | cdmplugins.todopanel.todopaneldriver | `sigFailed` замість порожнього списку; `deleteLater` worker і thread | tests/test_todopanel_driver_m3.py |
| **Flow cache M8** | editor.flowuiwidget + utils.controlflowinfocache | clean файл читає controlFlowInfoCache; dirty лишає parse буфера | tests/test_flow_cache_m8.py |
| **Analysis cache LRU M10** | utils.briefmodinfocache + controlflowinfocache | LRU стеля 256; `invalidate_analysis_caches('project')` чистить обидва | tests/test_analysis_cache_lru_m10.py |
| **Docker e2e skip M9** | tests/test_docker_execution.py | skip, якщо `python:3.12-slim` немає і pull не вдався; argv-тести без змін | tests/test_docker_execution.py |
| **MCP budget zero M11** | mcp_backend.policy | `0` = default, стелі walker лишаються | tests/test_mcp_walker_r238.py |
| **Bandit medium M12** | .github/workflows/ci.yml | Bandit `-ll`; точковий `# nosec` для debuggee/k8s/SSH; smoke `CDM_SMOKE_HARD_EXIT=1` | tests/test_ci_bandit_m12.py, tests/test_qt_bootstrap_r279.py, tests/test_debugger_string_decode_h1.py |
| **Disasm pyc M13** | analysis.disasm | `.pyc` через `with`; відмова marshal поза temp/проєктом/буфером | tests/test_disasm_pyc_m13.py |
| **Docs SSH debug M1** | NOTES/FORK/ROADMAP + scripts/check_docs.py | SSH Debug/Profile як у README; gate на застаріле «SSH debug deferred» | tests/test_check_docs.py |
| **Pylint 4 M14** | pyproject.toml + constraints.txt + .pylintrc | pylint 4.1.5; текстовий вивід драйвера; shim argv лишається | tests/test_pylint_upgrade_m14.py, tests/test_r197_smoke_wrapt.py |
| **Dead abs_pos L1** | parsers.brief_ast + parsers.flow_ast | `_abs_pos` прибрано; позиції лишаються на SourceIndex/TokenIndex | tests/test_brief_positions.py, tests/conformance/test_flow_ui_coupling.py |
| **MCP get_symbols L6** | mcp_backend.tools + core.symbol_index | фільтр file/kind без копії всього індексу; ліміт відповіді лишається | tests/test_mcp_get_symbols_l6.py, tests/test_mcp_r182.py |
| **K8s profile outfile L3** | utils.k8s_execution | унікальне ім’я в `cwd` job; argv і job stub збігаються | tests/test_k8s_profile_outfile_l3.py |
| **Disasm same-name L4** | analysis.disasm | обхід за `id(code)`; `dis.dis(..., depth=0)`; однакові короткі імена не зникають; тести приймають `LOAD_CONST` і `RETURN_CONST` | tests/test_disasm_same_name_l4.py, tests/test_disasm_pyc_m13.py |
| **Qt image formats L5** | utils.fileutils | `supportedImageFormats` лише на першому запиті зображення | tests/test_fileutils_image_formats_l5.py |
| **GitHub PAT redirect H1** | cdmplugins.git.githubapi | редірект лише на `api.github.com`; PAT не йде на інший хост | tests/test_github_api_redirect_h1.py, tests/test_github_api_cap_m5.py |
| **Pixmap plugin menu H2** | ui.pixmapwidget | `pluginMenus.items()` замість `iteritems` | tests/test_full_review_gui_h2_h7.py |
| **Outline empty selection H3** | ui.outline | порожній вибір не читає `None.itemType` | tests/test_full_review_gui_h2_h7.py |
| **Watchpoint model H4** | debugger.watchpointmodel | редагування/enable емітять `sigDataAboutToBeChanged` | tests/test_full_review_gui_h2_h7.py, tests/test_watchpoints.py |
| **Close&Delete breakpoints H5** | ui.editorsmanager + editor.texteditor + editor.bpmargin | `TextEditor.deleteAllBreakpoints`; `len(lines)` | tests/test_full_review_gui_h2_h7.py |
| **Profile call menu H6** | profiling.proftable | `QAction.data()` як Python-об’єкт | tests/test_full_review_gui_h2_h7.py |
| **Find Name opened files H7** | ui.findname | без проєкту читає властивість `text` | tests/test_full_review_gui_h2_h7.py |
| **Download redirect M1** | editor.qpartwrap + utils.webresourcecache + utils.httpfetch | кожен hop лишається http/https; публічний хост не йде на private | tests/test_full_review_medium.py |
| **Interpreter probe timeout M2** | ui.runparamsdlg + utils.run | `checkOutput(..., timeout=5)` | tests/test_full_review_medium.py |
| **Git GUI ops M3** | cdmplugins.git | GUI `run_git` через `call_off_gui`; `getStatus` лишається на VCS-потоці | tests/test_full_review_medium.py |
| **SSH dialog off GUI M4** | ui.sshprojectdlg | connect / open / create через `call_off_gui` | tests/test_full_review_medium.py |
| **SSH zero caps M5** | utils.ssh_remote | `0` повертає дефолтні стелі | tests/test_full_review_medium.py, tests/test_ssh_remote_project.py |
| **Docs tip M6** | ROADMAP* + FORK* + scripts/check_docs.py | tip `master@98c15088`; R180–R182 не deferred | tests/test_full_review_medium.py, tests/test_check_docs.py |
| **Jedi no GUI wait M7** | autocomplete.jediworker | немає `wait(200)` на GUI | tests/test_full_review_medium.py |
| **Jedi env snapshot M8** | autocomplete.completelists + jediworker | worker бере GUI snapshot, не `GlobalData`/`QDir` | tests/test_full_review_medium.py |
| **Ruff on-save M9** | cdmplugins.ruffformat | format-on-save через `RuffFormatDriver` QProcess | tests/test_full_review_medium.py |
| **MCP session sources M10** | mcp_backend.tools | `get_cfg` / `analyze_taint` читають `session.sources` | tests/test_full_review_medium.py |
| **Update check off GUI M11** | ui.mainwindow | `check_for_updates` і `download_and_verify` через `call_off_gui` | tests/test_full_review_medium.py |
| **Pylint tool host M12** | cdmplugins.pylint | tool host + rcfile timeout 15s | tests/test_full_review_medium.py |
| **Debug remap M13** | debugger.server | remap на ClearBP, SyntaxError, Exception, CallTrace, BPCondition, Signal | tests/test_full_review_medium.py |
| **Call trace regex M14** | debugger.calltraceviewer | unmatched column не відкриває файл | tests/test_full_review_medium.py |
| **Vulture timeout M15** | analysis.notused | timeout, stdout cap, off GUI | tests/test_full_review_medium.py |
| **PlantUML timeout M16** | utils.plantumlcache | `timeout=30`, `wait(5000)` | tests/test_full_review_medium.py |
| **Graphviz timeout M17** | diagram.plaindotparser | `checkOutput(..., timeout=30)` | tests/test_full_review_medium.py |
| **Prologue widget M18** | utils.runmanager | timeout перевіряє `item.widget is not None` | tests/test_full_review_medium.py |
| **Deps overlay worker M19** | utils.dependency_overlay + editor.flowuiwidget | parse графа поза GUI; notify без повторного parse | tests/test_full_review_medium.py, tests/test_dependency_overlay.py |
| **kubectl timeout M20** | utils.k8s_execution | `subprocess.run(..., timeout=...)` | tests/test_full_review_medium.py |
| **checkOutput no shell L1** | utils.run | `useShell=True` відхиляється; argv-список | tests/test_full_review_low.py |
| **pyc binary gate L2** | analysis.disasm | `getCompiledfileBinary` кличе `assert_allowed_pyc_path` і стелю байтів | tests/test_full_review_low.py |
| **Import diagram parse worker L3** | diagram.importsdgm | розбір учасників на worker; без `briefModinfoCache` на GUI | tests/test_full_review_low.py, tests/test_import_diagram_no_processevents.py |
| **Product print L4** | flowui.docitems + editor.qpartwrap | немає `print`; debug через `logging` | tests/test_full_review_low.py |
| **Outline class methods L5** | ui.outlinebrowser | `ClassMethodScope` ітерує `currentItem.childItems` | tests/test_full_review_low.py |
| **Badge draw L6** | flowui.cellelement | `drawBadges` малює `aboveBadges` | tests/test_full_review_low.py |
| **QUrl password L7** | debugger.client.clientbase | дамп без `password` | tests/test_full_review_low.py |
| **Variable filter glob L8** | debugger.client.clientbase | фільтр як glob, не сирий regex | tests/test_full_review_low.py |
| **check.sh CI scope L9** | scripts/check.sh | ruff/format/mypy як у CI | tests/test_full_review_low.py |
| **Constraints message L10** | scripts/check_constraints.py | помилка називає constraints gate | tests/test_full_review_low.py |
| **Hidden tooltip escape L11** | flowui.textmixin | прихований текст через `html.escape` | tests/test_full_review_low.py |
| **Graphviz quotes L12** | diagram.importsdgm | лапки в підписах екрануються | tests/test_full_review_low.py |
| **CML match/except* L13** | flowui.cml | валідація обходить `match` і `except*` | tests/test_full_review_low.py |
| **Git analytics timeout L14** | utils.git_analytics + cdmplugins.git | timeout і пункт меню звіту | tests/test_full_review_low.py, tests/test_git_analytics.py |
| **Venv helper timeout L15** | utils.venvbootstrap | create/pip мають timeout | tests/test_full_review_low.py |
| **TODO scan caps L17** | cdmplugins.todopanel.todoscanner | стеля файлів/часу; помилки не ковтаються | tests/test_full_review_low.py, tests/test_todoscanner.py |
| **Language lookup GUI** | ui.language_lookup + editor.texteditor | definition/references поза GUI; без WaitCursor на час LSP | tests/test_language_lookup_gui.py |
| **Import diagram Graphviz** | diagram.importsdgm + .github/workflows/ci.yml | layout Graphviz у worker; сцена лишається на GUI; CI ставить `graphviz`; без `dot` тести пропускаються | tests/test_import_diagram_layout_thread.py |
| **Import diagram parse yield** | diagram.importsdgm | розбір учасників без `processEvents`; worker-потік | tests/test_import_diagram_no_processevents.py |
| **Jedi occurrences GUI** | autocomplete.jediworker + editor.texteditor | occurrences поза GUI; без WaitCursor | tests/test_jedi_occurrences_gui.py |
| **Import diagram scan thread** | diagram.importsdgm + utils.fileutils | скан каталогу/проєкту поза GUI; той самий набір і порядок файлів | tests/test_import_diagram_scan_thread.py |
| **Find where used GUI** | ui.mainwindow + autocomplete.jediworker | дисковий Jedi для браузерів поза GUI; без WaitCursor | tests/test_find_where_used_gui.py |
| **Occurrences search again GUI** | search.occurrencesprovider + autocomplete.jediworker | повторний пошук occurrences: дисковий Jedi поза GUI | tests/test_search_again_gui.py |
| **Legacy PyPI plugins R280** | pyproject / requirements* | Drop ``cdmgcplugin`` / ``cdmsysinfoplugin`` (no ``[Codimension]``; R225 gate); IDE GC built-in | tests/test_legacy_pypi_plugins_r280.py |
| **Import resolve R281** | utils.importutils | Project PathFinder before IDE ``utils``/``core``; file-dir last; ``third_party/*/src``; skip in-tree pip hints | tests/test_importutils.py (r281_*) |
| **Import diagram ImportWhat labels** | utils.importutils / diagram.importsdgm | ``import_label_text`` / ``join_connection_labels``; DOT labels never concat ``ImportWhat`` | tests/test_importutils.py (import_label_*, resolve_imports_what_*) |
| **DependencyManifest R120** | utils.dependency_manifest | `buildDependencyManifest`; lock_hint; export script; collectInstallSources delegate | tests/test_dependency_manifest.py |
| **ExecutionTarget R121** | core.execution | Protocol `run`/`debug`/`profile`/`which_python`; ExecutionRequest/Result/Plan (R187) | tests/test_execution_target.py |
| **LocalExecutionTarget R122** | utils.local_execution + utils.run | `prepare_*` для IDE argv; `run` виконує (R187); `getCwdCmdEnv` | tests/test_local_execution.py, test_run_argv.py |
| **DockerExecutionTarget R123** | utils.docker_execution | image + workspace mount + `docker run` argv; docker-or-skip | tests/test_docker_execution.py |
| **SSHExecutionTarget R124** | utils.ssh_execution | `SSHTransport` + Fake/Subprocess; remote-path sync MVP | tests/test_ssh_execution.py; [ssh-execution.md](../technology/ssh-execution.md) |
| **SSH remote project open/create** | utils.ssh_remote + ui.sshprojectdlg + ui.sshbrowse | Профілі; Paramiko/Fake SFTP; R183 path containment; R184 host-key RejectPolicy + fingerprint pin + TOFU UI; R211 pin у `missing_host_key` до auth; R213 `validate_binding`; **R221** `local_root` == `remote_cache_dir(profile, remote_root)`; R185 lstat/reject symlink + nonzero caps + stream + staging swap; **R248**/**R255**/**R261** durable atomic replace (intent phases, atomic marker, remote lock, no sole-copy loss); remote Browse… | tests/test_ssh_remote_project.py; test_ssh_r248.py; test_ssh_r255.py; test_ssh_r261.py; [ssh-remote-project.md](../technology/ssh-remote-project.md) |
| **SSH remote save/run** | utils.ssh_project_runtime + runmanager | R186 async Save upload + Run (cancel/timeout/output cap); SYNC_* ≠ local save | tests/test_ssh_project_runtime.py |
| **SSH remote IDE Debug R198** | utils.ssh_ide_debug + runmanager + debugger.server | reverse tunnel (R212: bind `127.0.0.1`) + remote `client_cdm_dbg`; path remap з containment; cancellable poll; FakeReverseTunnel | tests/test_ssh_ide_debug_r198.py; [ssh-remote-project.md](../technology/ssh-remote-project.md) |
| **SSH remote Profile R199** | utils.ssh_project_runtime | remote cProfile + download artifact; cancel/timeout; IDE report emit | tests/test_ssh_project_runtime.py (r199_*) |
| **KubernetesExecutionTarget R125** | utils.k8s_execution | prepare vs run (R187); terminal Succeeded/Failed; UUID name; finally cleanup | tests/test_k8s_execution.py; [k8s-execution.md](../technology/k8s-execution.md) |
| **SymbolIndex schema R130** | core.symbol_index | SymbolRecord/Kind/SourceSpan/SymbolIndex | tests/test_symbol_index.py |
| **SymbolIndex ← brief_ast R131** | utils.symbol_index_brief | `index_source` / `build_symbol_index` + on_file | tests/test_symbol_index_brief.py |
| **SymbolIndex queries R132** | core.symbol_index + search.occurrencesprovider | `find_definitions` / `find_references`; index→occurrences bridge | tests/test_symbol_index_queries.py, test_occurrencesprovider.py |
| **DependencyGraph R133** | utils.dependency_graph | `build_dependency_graph` / from_sources; JSON/DOT; local vs external | tests/test_dependency_graph.py |
| **MetricProvider R134** | core.metrics + utils.radon_cc_provider | Protocol + registry; radon CC adapter | tests/test_metric_provider.py |
| **OverlayLayer R135** | core.overlay + utils.overlay_host | Protocol + registry; flow redraw / editor update attach | tests/test_overlay.py |
| **Advanced metrics R136** | utils.radon_metrics_pack | MI + Halstead volume + raw LOC as MetricProvider | tests/test_radon_metrics_pack.py |
| **Git analytics R137** | utils.git_analytics | churn/hotspot from `git log --numstat`; text formatter | tests/test_git_analytics.py |
| **Risk score R138** | core.risk_score | `cdm-risk-v2`; R194 confidence; missing metrics ≠ M=0 | tests/test_risk_score.py |
| **Branching policy R170** | docs | CONTRIBUTING(+.en): `master` + `feature/*`/`fix/*`; no direct push; `ci-gate` | GitHub branch protection + docs gate |
| **CFG graph model R140.a / R216** | core.cfg | R188 per-scope ENTRY/EXIT; break/continue loop stack; finally routing; R216 loop-else + non-exhaustive match→join; not security-proof | tests/test_cfg_graph.py; tests/test_cfg_r216.py; [cfg-graph.md](../technology/cfg-graph.md) |
| **CFG canvas bind R140.b** | flowui.cfg_adapter + vcanvas/flowuiwidget | `bind_cfg_graph` у `layoutModule`; `getCfgGraph`; CF-дерево = layout payload | tests/test_cfg_adapter.py |
| **CFG frame map R141** | core.cfg_frames + debugger.stackviewer | `map_frame_to_cfg_node` / stack; tooltip CFG id; manual: stop у debugger → tip показує node | tests/test_cfg_frames.py |
| **CFG graph diff R142** | core.cfg_diff | `diff_cfg_graphs` / `diff_cfg_sources`; стабільні content keys; add/remove/change | tests/test_cfg_diff.py |
| **Taint MVP R143** | core.taint | Function-local sources→sinks; R194 `heuristic`+`confidence`; **R227** `posonlyargs` + may-taint branch join; **R239** forward CFG (no whole-list re-exec; throw-point try; match no-match; loop-else); **R258**/**R267** `ExitKind→env` maps (NORMAL fall-through only; terminal kinds bubble; `finally` per edge; nested loop exits without shared collector) | tests/test_taint.py, test_taint_r239.py, test_taint_r258.py, test_taint_r267.py; [taint-mvp.md](../uk/technology/taint-mvp.md) |
| **Plugin capabilities R150** | plugins.capabilities + plugins.policy + pluginmanager | `PluginCapabilitySpec` / negotiate; **R220** fail-closed static policy before import; **R225** third-party requires complete ``[Codimension]`` (no legacy fallback); **R232**/**R254**/**R264** re-check manifest + file identity (explicit ``valid``; oversized/unreadable deny; fd-relative walk; symlink dirs fail-closed) before every import / re-enable; R191 user-disabled before import | tests/test_plugin_capabilities.py, test_plugin_policy.py, test_plugin_policy_r220.py, test_plugin_policy_r225.py, test_plugin_policy_r232.py, test_plugin_policy_r254.py, test_plugin_policy_r264.py |
| **AI context R151** | core.ai_context | Pack SymbolIndex + CFG slice для символу; JSON; без мережі | tests/test_ai_context.py |
| **AI UI R152** | core.ai_ui + core.ai_tasks + core.ai_http + core.ai_project_context + core.ai_docstring + core.ai_findings + core.ai_budget + ui.ai* + editor/Options | Analyze; Google docstring; Chat; R192 budgeted HTTP + cancel + base_url trust; **R237** redirect hop + final URL trust; **R218** versioned `DocstringTarget`; **R231** structured `AiFinding` + global token/cost budget on `ANALYZE_PROJECT` + SARIF-like export; **R241** hard job contract (post-check / deadline / cancel / provider output caps / audit evidence+path); **R249** cost-aware provider `max_output_tokens` (min of token/cost remainder + contract); **R259**/**R268** evidence in declared line slice + finite budget env/kwargs; **R269** AI ``QThread`` ``deleteLater`` + ``shutdown`` close barrier | tests/test_ai_ui.py, test_ai_tasks.py, test_ai_http.py, test_ai_http_r237.py, test_ai_docstring_r218.py, test_ai_findings_r231.py, test_ai_budget_r241.py, test_ai_budget_r249.py, test_ai_validation_r259.py, test_ai_validation_r268.py, test_ai_lifecycle_r269.py, … |
| **Feature flags R174** | core.feature_flags | Persistent JSON flags; env overrides; гейт AI UI | tests/test_feature_flags.py |
| **Safe mode R175** | core.safe_mode + codimension/pluginmanager/overlays | `--safe-mode` / `CDM_SAFE_MODE`; без плагінів і overlays | tests/test_safe_mode.py |
| **Env overlay R160** | utils.environment_overlay + editor.flowuinavbar | Бейджі `env:source` + path на flow nav через R135; status bar → `env` | tests/test_environment_overlay.py |
| **Deps overlay R161** | utils.dependency_overlay + diagram.depsitems | Edge heat з DependencyGraph; nav badges; tint connector | tests/test_dependency_overlay.py |
| **Deploy overlay R162** | utils.deployment_overlay + editor.flowuinavbar | Read-only Dockerfile/Compose hints; nav badges | tests/test_deployment_overlay.py; fixtures/deployment |
| **Release channel R171** | cdmverspec | `release_channel` + `get_release_channel` / env override; одна версія | tests/test_cdmverspec.py |
| **Channel promotion R181** | utils.channel_promotion + scripts/promote_release_channel.py + release.yml | ladder `dev→beta→stable`; tag↔channel validate; no branch theatre | tests/test_channel_promotion_r181.py; [release-channels.md](../technology/release-channels.md) |
| **Update check R172 / R215 / R222** | utils.update_check + update_provenance + ui.mainmenu/mainwindow | GitHub Releases read-only; trusted HTTPS host/path; size-capped JSON; redirect hops + final `geturl()` re-validated; діалог новішого тега | tests/test_update_check.py; tests/test_update_provenance_r215.py; tests/test_update_redirect_r222.py; [release-channels.md](../technology/release-channels.md) |
| **Update download R173 / R215 / R222** | utils.update_download + update_provenance + ui.mainwindow | Download у cache; SHA-256 fail closed; trusted download hosts; stream + size budgets; redirect hop trust; ``manifest.json`` | tests/test_update_download.py; tests/test_update_redirect_r222.py; [release-channels.md](../technology/release-channels.md) |
| **Update apply R180 / R215** | utils.update_apply + portable_profile + ui.mainwindow | re-verify (stream hash) → pip install; rollback previous; ``importlib.metadata`` version probe; ``CDM_HOME`` | tests/test_update_apply_r180.py |
| **MCP backend R182 / R214 / R223 / R238** | mcp_backend + optional ``mcp`` SDK | stdio MCP над headless core; ``CDM_MCP_TOKEN`` fail-closed; immutable ``--workspace`` / ``CDM_MCP_WORKSPACE``; in-walk file/byte/depth/entry/dir budgets; fd-safe ``scandir``+``O_NOFOLLOW`` (``walker``); 7 MVP tools | tests/test_mcp_r182.py; tests/test_mcp_walker_r223.py; tests/test_mcp_walker_r238.py; [mcp-backend.md](../technology/mcp-backend.md) |
| **Polyglot layer R200+** | core.language/semantic/structural/bindings/dependency_edges/cross_language_nav/tasks/document_store/…; infrastructure.lsp_* + file_uri + python_semantic + tree_sitter_structural + ffi_bindings + ffi_structural + build_tasks; app.language_services; ui.language_controller | Registry→…→BindingIndex→typed deps/cross-nav→TaskProviders; Stage 1–4 = R200–R208; R209 lifecycle; **R233** generation-safe restart+initialize; **R234** pending lock + generation keys; **R244**/**R252** transport lease + initialized handshake barrier; **R253**/**R262** generation-atomic sync+notify+request (restart → re-didOpen); **R266** immutable worker lease + reader invalidate + strict range→UNRESOLVED; **R256** pending rollback + URI NUL/NOFOLLOW; R210 server→client; R217/R226/**R240**/**R250** FFI EXACT (edge-specific structural identity; pybind11 real `.def` call_expression); **R224/R235/R263** DocumentStore (workspace-shared, versioned edits, bounded loader; canonical URI identity; OPEN_BUFFER beats DISK); **R225** plugin manifest; **R229** caps match provider APIs; **R230** IDE workspace attach/detach; **R242** editor buffer sync + capability-driven goto-def/occurrences + Python headless semantic | tests/test_language_r200.py … r210.py; test_language_r224.py; test_language_r235.py; test_language_r263.py; test_language_r206.py; test_language_r226.py; test_language_r240.py; test_language_r250.py; test_language_r229.py; test_language_r230.py; test_language_r233.py; test_language_r234.py; test_language_r244.py; test_language_r252.py; test_language_r253.py; test_language_r256.py; test_language_r262.py; test_language_r266.py; test_language_r242.py; [polyglot-language-layer.md](../technology/polyglot-language-layer.md); R200–R210 + R217 + R224–R226 + R263 + R229–R230 + R233–R235 + R240 + R244 + R246 + R250 + R252–R253 + R256 + R262 + R266 DONE |
| **Flow AST fallback** | codimension.parsers.flow_ast | flow_ast.py | unit: tests/test_flow_ast.py (docstring spans); conformance: tests/conformance/ (T004–T028.1); comment binder: parsers/comment_binder.py; UI coupling: test_flow_ui_coupling.py |
| **Brief AST fallback** | codimension.parsers.brief_ast | brief_ast.py | unit: tests/test_brief_ast.py; conformance: tests/conformance/ (T006–T018) |
| **Parser contract** | docs | [technology/parser-contract.md](../technology/parser-contract.md), [uk](../uk/technology/parser-contract.md) | Living Spec + conformance gates |
| **Source spans** | codimension.parsers.source_spans | source_spans.py (T003) | unit: tests/test_source_spans.py |
| **Binary hexdump** | codimension.utils.binfiles | binfiles.py | unit: tests/test_binfiles.py |
| **Markdown (mistune 3)** | codimension.utils.md | md.py | unit: tests/test_md.py |
| **FS smart zoom** | codimension.editor.flowuiwidget | flowuiwidget.py | unit: tests/test_flowuiwidget.py |
| **Debugger watchpoints** | codimension.debugger | wputils.py, editwatchpoint.py, server.py, wpointviewer.py | unit: tests/test_watchpoints.py |
| **Greenlet debugger** | codimension.debugger.client | threadextension_cdm_dbg.py, threadutils_cdm_dbg.py | unit: tests/test_greenlet_trace.py |
| **Occurrences search redo** | codimension.search | occurrencesprovider.py, searchresultsviewer.py | unit: tests/test_occurrencesprovider.py, tests/test_search_again_gui.py |

---

## 2. CI-перевірки

| Перевірка | Команда | Джерело |
| --------- | ------- | ------- |
| T072 import gate | `python scripts/check_package_relative_imports.py` | .github/workflows/ci.yml |
| T085/R100 import graph | `python scripts/check_core_import_graph.py` | .github/workflows/ci.yml |
| R103 module boundaries | `python scripts/check_module_boundaries.py` | .github/workflows/ci.yml |
| Ruff lint | `ruff check codimension cdmplugins` | .github/workflows/ci.yml |
| Ruff format | `ruff format --check codimension cdmplugins` | .github/workflows/ci.yml |
| Mypy | `mypy $(find codimension cdmplugins -name '*.py' ! -path '*/flowui/everything.py')` | .github/workflows/ci.yml |
| Smoke | `import codimension; import cdmplugins` | .github/workflows/ci.yml |
| Offscreen GUI | `QT_QPA_PLATFORM=offscreen python scripts/offscreen_gui_smoke.py` | .github/workflows/ci.yml |
| Wheel | `python -m build` + clean venv `pip install` + `pip check` | .github/workflows/ci.yml |
| pip-audit | `pip-audit -r requirements.txt` | .github/workflows/ci.yml |
| Pytest | `pytest tests/` (matrix 3.10–3.13; count from latest green Actions run) | .github/workflows/ci.yml |
| Docs links | `python scripts/check_docs.py` (links/images/dirs/anchors/ref/HTML; UA↔EN; TODO↔Living Spec; CI matrix) | .github/workflows/ci.yml |

---

## 3. Відповідність плану

- [x] Усі плагіни в `cdmplugins/`
- [x] setup.py оновлено
- [x] requirements.txt оновлено
- [x] Документація оновлена (plugins.md, living-specification.md)
- [x] CI: перевіряти останній green Actions run на `master` (не зберігати static SHA/test count у цьому файлі)
- [x] Документація: [doc/README.md](../README.md)

### Відкриті пункти аудиту (після PR #37 / 44cc1794)

| ID | Тема | Статус |
|----|------|--------|
| B01–B02 / C01 / D01 / E01 / E02 | VENV guards, base interpreter, custom-terminal argv/profile | ✅ |
| E04 / F07 | launcher unlink + symlink-safe stale cleanup (one-shot legacy `/tmp`) | ✅ |
| E05 | profile marker + start-based timeout + `.done` cleanup | ✅ |
| E06 | exec probe + DQ-safe paths (spaces/Unicode; shebang no whitespace) | ✅ |
| D02 / B07 | transactional VENV create/recreate (superseded by R189 create-in-final) | ✅ |
| C02 / C03 | interpreter probe + recreate base (no silent IDE version swap) | ✅ |
| B04 / D05 | brief header/target positions + encoding cookie line-2 | ✅ |
| B05 / B06 / D04 / D06 | CML clustering, case token, multiline side comments | ✅ |
| D07 / B08 / C04 | production startup + plugin load; Flow UI import gate | ✅ |
| B03 | cooperative scan cancel + coalescing + no GUI sync fallback | ✅ |
| B11 | Docs drift / docs gate coverage / `doc/uk` parity | ✅ |
| B09 / B10 / C05 | schema on all update paths; atomic settings flush; uuid4 + immediate persist; R193 non-dict reject + lazy Settings() | ✅ |
| D08 / E03 / G01 | constraints snapshot; release verify + OIDC publish; `ci-gate` + master protection | ✅ |

Подальша черга: [ROADMAP.uk.md](../../ROADMAP.uk.md) — **R232–R275** ✅; хвиля **R269–R275** (`codi-last.md` @ fdb29cad) закрита.

### Матриця меж модулів (R103 / R195)

Імпортер → дозволені **іменовані** шари (інші пакети поза матрицею). Qt заборонено в `core` / `infrastructure` / `app`. У `utils` Qt/ui/plugins лише через grandfather-список.

| Імпортер | Дозволено імпортувати |
| -------- | --------------------- |
| core | *(жоден іменований шар)* |
| infrastructure | core, utils |
| app | core, infrastructure, utils |
| utils | core, infrastructure, app (+ ui/plugins/qt лише `UTILS_LEGACY_EDGES`) |
| ui | core, infrastructure, app, utils, plugins |
| plugins | core, infrastructure, app, utils, ui |

Інвентар legacy: [utils-side-effect-inventory.md](../technology/utils-side-effect-inventory.md) / [uk](../uk/technology/utils-side-effect-inventory.md). R196+ зменшує allowlist.

Gate: `python scripts/check_module_boundaries.py`

---

## 4. Оновлення

При додаванні/зміні плагіна:

1. Додати рядок у матрицю (розд. 1).
2. Оновити setup.py (getPackages, package_data).
3. Оновити requirements.txt (якщо нова залежність).
4. Додати посилання на цей документ у MR.
