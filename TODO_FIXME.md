# TODO_FIXME — Список виявлених проблем для виправлення

> **Мова / Language:** Українська | [English](TODO_FIXME.en.md)

**Дата перевірки:** 2026-12-25 (повне рев’ю @ `master@98c15088`)  
**Проєкт:** форк [SergeySatskiy/codimension](https://github.com/SergeySatskiy/codimension). Активний: https://github.com/sesquicadaver/codimension

## Повне рев’ю 2026-12-24 (огляд @ 98c15088)

ID цього розділу — знахідки `docs/full-code-review.md`. Вони не збігаються з ID лінійних виправлень нижче.

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| H1 | GitHub REST слідує редіректам і може передати PAT на інший хост | P1 | ✅ |
| H2 | Контекстне меню вкладки зображення кличе `dict.iteritems()` | P1 | ✅ |
| H3 | Порожній вибір в outline падає на `None.itemType` | P1 | ✅ |
| H4 | Увімкнення та редагування watchpoint кличе відсутній `dataAboutToBeChanged` | P1 | ✅ |
| H5 | Close&Delete текстової вкладки обривається на `deleteAllBreakpoints` | P1 | ✅ |
| H6 | Меню callers/callees профілю кличе `QAction.data().toString()` | P1 | ✅ |
| H7 | Find Name без проєкту викликає `.text()` замість властивості | P1 | ✅ |
| M1 | Download і web-cache перевіряють схему лише початкового URL | P2 | 🔓 OPEN |
| M2 | `probe_python3_interpreter` кличе `checkOutput` без timeout на GUI | P2 | 🔓 OPEN |
| M3 | Git-команди плагіна виконуються на GUI-потоці | P2 | 🔓 OPEN |
| M4 | SSH-діалог чекає connect / open на GUI під WaitCursor | P2 | 🔓 OPEN |
| M5 | Ліміти SSH-стейджингу вимикаються нулем | P2 | 🔓 OPEN |
| M6 | Залишок документаційного дрейфу: tip ROADMAP і FORK R180–R182 | P2 | 🔓 OPEN |
| M7 | Jedi driver може чекати попередній потік до 200 ms на GUI | P2 | 🔓 OPEN |
| M8 | Jedi worker читає `GlobalData` і `QDir` | P2 | 🔓 OPEN |
| M9 | ruff format on-save кличе `subprocess.run` на GUI | P2 | 🔓 OPEN |
| M10 | MCP `get_cfg` і `analyze_taint` читають диск, а не `session.sources` | P2 | 🔓 OPEN |
| M11 | Перевірка й завантаження оновлення тримають GUI під WaitCursor | P2 | 🔓 OPEN |
| M12 | pylint стартує через `sys.executable`; генерація rcfile без дедлайну | P2 | 🔓 OPEN |
| M13 | Віддалений debug мапить імена файлів не в усіх повідомленнях | P2 | 🔓 OPEN |
| M14 | Подвійний клік у call trace використовує імена без перевірки regex | P2 | 🔓 OPEN |
| M15 | Dead-code analysis читає vulture на GUI без timeout | P2 | 🔓 OPEN |
| M16 | PlantUML: `subprocess.call` і `thread.wait()` без timeout | P2 | 🔓 OPEN |
| M17 | Graphviz для діаграми імпортів: `checkOutput` без timeout | P2 | 🔓 OPEN |
| M18 | Таймаут прологу debug звертається до `item.widget`, який є `None` | P2 | 🔓 OPEN |
| M19 | Overlay залежностей парсить до 250 файлів на GUI під час redraw flow | P2 | 🔓 OPEN |
| M20 | kubectl transport не ставить timeout на `subprocess.run` | P2 | 🔓 OPEN |
| L1 | `checkOutput` лишає гілку `shell=True` | P3 | 🔓 OPEN |
| L2 | `getCompiledfileBinary` не кличе `assert_allowed_pyc_path` і читає весь файл | P3 | 🔓 OPEN |
| L3 | Імпортна діаграма парсить учасників на GUI | P3 | 🔓 OPEN |
| L4 | Залишкові `print` у продукті | P3 | 🔓 OPEN |
| L5 | `ClassMethodScope` в outline browser ітерує залишковий `item` | P3 | 🔓 OPEN |
| L6 | `CellElement.drawBadges` рекурсивно кличе себе | P3 | 🔓 OPEN |
| L7 | Дамп змінних debugger включає `QUrl.password` | P3 | 🔓 OPEN |
| L8 | Фільтр змінних компілює рядок як regex | P3 | 🔓 OPEN |
| L9 | `scripts/check.sh` вужчий за CI | P3 | 🔓 OPEN |
| L10 | `scripts/check_constraints.py` при помилці пише «docs check failed» | P3 | 🔓 OPEN |
| L11 | Tooltip прихованого тексту flow без `html.escape` | P3 | 🔓 OPEN |
| L12 | `DgmModule.toGraphviz` не екранує лапки | P3 | 🔓 OPEN |
| L13 | `validateCMLComments` не обходить `except*` і гілки `match` | P3 | 🔓 OPEN |
| L14 | `git_analytics.build_git_analytics` без timeout і без продуктового виклику | P3 | 🔓 OPEN |
| L15 | `createVenvInPlace` / `runPipInstall` без timeout | P3 | 🔓 OPEN |
| L16 | Інтерфейсні `NotImplementedError` | P3 | контракт підкласів, не заглушка |
| L17 | `scan_project` у TODO-панелі без стелі файлів/часу і ковтає винятки | P3 | 🔓 OPEN |

## Лінійні виправлення 2026-12-20 (огляд @ 7a956464)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| C1 | GUI/pytest: `QLibraryInfo` дає непридатний шлях плагінів на non-ASCII prefix | P0 | ✅ |
| H1 | Debugger UI: `eval()` рядка змінної в процесі IDE | P1 | ✅ |
| H2 | Run Parameters: перевірка інтерпретатора через `shell=True` | P1 | ✅ |
| H3 | Download and show: необмежений `urlopen` у GUI без схеми/timeout | P1 | ✅ |
| H4 | Brief parser: повторний `line_text`/`tok_abs` на кожен заголовок | P1 | ✅ |
| H5 | Jedi complete/signatures/definitions синхронно в GUI | P1 | ✅ |
| M7 | `killAll` на закритті IDE чекає процеси без дедлайну | P2 | ✅ |
| M6 | Unhandled exception dialog вставляє текст винятку в HTML без екранування | P2 | ✅ |
| M4 | Markdown web cache: необмежений `urlopen` без схеми/timeout/стелі | P2 | ✅ |
| M5 | GitHub API читає тіло відповіді без стелі байтів | P2 | ✅ |
| M2 | TODO scan_directory обходить `.venv`/`.git` без стелі файлів і часу | P2 | ✅ |
| M3 | TODO worker ковтає виняток порожнім списком і не робить `deleteLater` | P2 | ✅ |
| M8 | Flow UI завжди парсить буфер, навіть для незміненого файлу | P2 | ✅ |
| M10 | Brief і flow кеші ростуть без стелі записів | P2 | ✅ |
| M9 | Docker e2e падає, якщо образу немає і `docker pull` не вдався | P2 | ✅ |
| M11 | `CDM_MCP_MAX_*=0` знімає стелі walker | P2 | ✅ |
| M12 | CI Bandit лише high (`-lll`); smoke hard-exit лишається | P2 | ✅ |
| M13 | `marshal.load` .pyc без `with` і без перевірки шляху | P2 | ✅ |
| M1 | NOTES/FORK досі кажуть, що SSH debug deferred | P2 | ✅ |
| M14 | Bundled pylint 2.5.3 застарів | P2 | ✅ |
| L1 | Невикористані `_abs_pos` у brief_ast і flow_ast | P3 | ✅ |
| L6 | MCP `get_symbols` копіює весь індекс перед фільтром | P3 | ✅ |
| L2 | `NotImplementedError`/`pass` у wizard, debuggee resolver, lint driver | P3 | контракт підкласів, не заглушка |
| L3 | K8s profile default `/tmp/codimension-profile.out` | P3 | ✅ |
| L4 | `recursiveDisassembly` і глобальний `DIS_OBJECTS` за короткими іменами | P3 | ✅ |
| L5 | `fileutils` кличе `QImageReader.supportedImageFormats()` на імпорті | P3 | ✅ |
| GUI-DEF | Language definition/references з WaitCursor у GUI | P2 | ✅ |
| GUI-DOT | Graphviz імпорт-діаграми в GUI-потоці | P2 | ✅ |
| GUI-PARSE | Імпорт-діаграма качає `processEvents` під час розбору учасників | P2 | ✅ |
| GUI-OCC | Python Jedi occurrences з WaitCursor у GUI | P2 | ✅ |
| GUI-SCAN | Імпорт-діаграма сканує каталог у GUI-потоці | P2 | ✅ |
| GUI-WHERE | Browser findWhereUsed з WaitCursor на дисковому Jedi | P2 | ✅ |
| GUI-AGAIN | Occurrences searchAgain з дисковим Jedi у GUI-потоці | P2 | ✅ |

## Відкриті блокери (аудит 2026-09-24 @ fdb29cad)

Підтверджених **P0** немає. **P1: 0**. **P2: 0** — хвиля **R269–R275** ✅; **R276**–**R281** ✅. Зріз `codi-last.md` @ master@fdb29cad (Qt/QThread lifecycle) закритий.

### Hotfix (поза ROADMAP-чергою)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| HF-01 | Import diagram: ``str + ImportWhat`` при побудові graphviz labels | P1 | ✅ (import_label_text) |

### Повторний аудит 2026-09-24 (`codi-last.md` @ fdb29cad) — P1 черга

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P1-01 | `AiTaskDriver`: немає `deleteLater` / `shutdown` / wait; close IDE під час AI → QThread destroyed | P1 | ✅ R269 |
| P1-02 | Project scan: timeout 5s скидає handle активного `QThread` | P1 | ✅ R270 |
| P1-03 | Global `exceptionHook` → `application.exit(1)` для будь-якого uncaught callback | P1 | ✅ R272 |

### P2 / технічний борг (аудит 2026-09-24 @ fdb29cad)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P2-01 | Shutdown без централізованого quiescence barrier | P2 | ✅ R271 |
| P2-02 | Примусовий `gc.collect()` на close проявляє Qt ownership defects | P2 | ✅ R271 |
| P2-03 | CI smoke `os._exit(0)` маскує interpreter teardown | P2 | ✅ R274 |
| P2-04 | AI worker/thread без `deleteLater` можуть накопичуватися | P2 | ✅ R269 |
| P2-05 | VCS `thread.wait()` без timeout → hang на close | P2 | ✅ R275 |
| P2-06 | IDE pylint subprocess: `python -m pylint` → wrapt/`formatargspec` на 3.11+ | P2 | ✅ R276 |
| P2-07 | Import diagram: `build/lib` дзеркало дублює всі ModuleOfInterest | P2 | ✅ R277 |
| P2-08 | Update VENV: `pip install native` з optional ImportError-імпорту | P2 | ✅ R278 |
| P2-09 | GUI launch: `Could not find the Qt platform plugin "xcb" in ""` | P2 | ✅ R279 |
| P2-10 | Legacy PyPI `cdmgcplugin`/`cdmsysinfoplugin` fail R225 `[Codimension]` gate | P2 | ✅ R280 |
| P2-11 | Import resolve: IDE `utils`/`core` + nested dirs false-unresolved project pkgs | P2 | ✅ R281 |

### Історія: аудит 2026-09-09 @ f44c8dc4 (хвиля R261–R268 ✅)

**Дата перевірки (історія):** 2026-09-09 (статичний аудит @ `master@f44c8dc4` / `codi-last.md`; хвилі R209–R260 інтегровані)

Підтверджених **P0** немає. **P1: 0**. **P2: 0** (хвиля R261–R268 закрита @ f44c8dc4). Хвиля R252–R260 інтегрована; зріз `codi-last.md` @ master@f44c8dc4.

### Повторний аудит 2026-09-09 (`codi-last.md` @ f44c8dc4) — P1 черга

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P1-01 | SSH replace: crash між `dest→backup` і `dest_moved` → recovery `staged` знищує єдину valid copy | P1 | ✅ R261 |
| P1-02 | R253: `notify()` без `expect_generation` → `didChange` на новій generation без `didOpen` | P1 | ✅ R262 |
| P1-03 | DocumentStore: URI alias (`file://localhost`) може замінити `OPEN_BUFFER` дисковим `DISK` | P1 | ✅ R263 |
| P1-04 | Plugin identity: symlinked directories не в `package_sha256`, але імпортуються | P1 | ✅ R264 |

### P2 / технічний борг (аудит 2026-09-09 @ f44c8dc4)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P2-01 | Project lifecycle: `unload` поза rollback `try`; `before_unload` може від’єднати workspace без restore | P2 | ✅ R265 |
| P2-02 | LSP reader EOF не invalidує transport; workers тримають mutable `self._proc` | P2 | ✅ R266 |
| P2-03 | LSP range decoder кидає на malformed position замість `UNRESOLVED` | P2 | ✅ R266 |
| P2-04 | Taint: один ExitKind/env; terminal envs губляться перед `finally`; nested loop collectors | P2 | ✅ R267 |
| P2-05 | AI explicit kwargs (`deadline_sec=NaN`/negative) не fail-closed як env parser | P2 | ✅ R268 |

### Стан хвилі R252–R260 (зріз f44c8dc4)

| Task | Результат |
|------|-----------|
| R252 | ✅ Закрито |
| R253 | ✅ Закрито (залишок R262) |
| R254 | ✅ Закрито (залишок R264) |
| R255 | ⚠️ Не повністю → залишок **R261** |
| R256 | ✅ Закрито |
| R257 | ✅ Закрито (залишок R265) |
| R258 | ✅ Закрито (залишок R267 ✅) |
| R259 | ✅ Закрито (залишок R268 ✅) |
| R260 | ✅ Закрито за обсягом |

### Повторний аудит 2026-09-09 (`codi-last.md` @ eaa3dfee) — P1 черга (інтегрована; див. залишки вище)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P1-01 | LSP: application request після `ensure_initialized` може піти в новий transport до handshake | P1 | ✅ R252 |
| P1-02 | LSP semantic: `didOpen/didChange` і `request` не в одній generation | P1 | ✅ R253 + ✅ R262 |
| P1-03 | Plugin package identity fail-open для oversized/unreadable member (`package_sha256=""`) | P1 | ✅ R254 + ✅ R264 |
| P1-04 | SSH fallback replace: фіксовані staging/backup імена; не crash/concurrency-safe | P1 | ✅ R255 (залишок → R261) |

### P2 / технічний борг (аудит 2026-09-09 @ eaa3dfee) — інтегрований

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P2-01 | LSP pending leak при encode/write failure | P2 | ✅ R256 |
| P2-02 | URI: NUL у percent-decode; direct loader може обійти `O_NOFOLLOW` | P2 | ✅ R256 |
| P2-03 | Project switch: unload без rollback після `before_load` | P2 | ✅ R257 + ✅ R265 |
| P2-04 | Taint: terminal branch environment у звичайному join | P2 | ✅ R258 (залишок → R267) |
| P2-05 | AI evidence не прив’язане до declared line range | P2 | ✅ R259 |
| P2-06 | AI budget parser приймає `NaN` / non-finite | P2 | ✅ R259 (залишок → R268) |
| P2-07 | CI coverage floor 30% все ще низький | P2 | ✅ R260 |

### Повторний аудит 2026-09-08 (`codi-last.md` @ 645d655) — P1 черга (закрита)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P1-01 | LSP: pending+write не атомарні з transport generation; старі server→client msgs забруднюють новий process | P1 | ✅ R244 |
| P1-02 | Editor semantic snapshot `version=0` регресує DocumentStore/LSP; Save As без close(old) | P1 | ✅ R245 |
| P1-03 | UI ігнорує UNRESOLVED; percent-encoded URI stale disk; loader FIFO/TOCTOU | P1 | ✅ R246 |
| P1-04 | MCP: `sorted(scandir)` матеріалізує весь каталог до `max_entries` | P1 | ✅ R247 |
| P1-05 | SSH Save: Paramiko `rename` не замінює існуючий dest (потрібен posix_rename/swap) | P1 | ✅ R248 |
| P1-06 | AI cost budget: provider `max_tokens` може перевищити cost remainder | P1 | ✅ R249 |
| P1-07 | pybind11 EXACT без CST `.def()` call_expression (regex у module body) | P1 | ✅ R250 |

### P2 / технічний борг (аудит 2026-09-08) — закритий

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P2-01…06 | AI finding wrong file; plugin package identity; non-transactional switch; terminal taint; R242 editor gaps; CI floor | P2 | ✅ R251 |

### Повторний аудит 2026-09-07 (`codi-last.md` @ 45e33f6) — P1 черга (закрита)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P1-01 | Plugin re-enable: `materializePlugin` → `loadPlugins()` без повторної manifest/file-identity перевірки | P1 | ✅ R232 |
| P1-02 | LSP: після crash request може піти до нового `initialize` | P1 | ✅ R233 |
| P1-03 | LSP: race/`InvalidStateError` у `_pending` без lock + generation | P1 | ✅ R234 |
| P1-04 | DocumentStore: falsy empty store, stale disk, `(0,0)`, unversioned edits, unbounded loader | P1 | ✅ R235 |
| P1-05 | Create Project обходить R230 lifecycle (`createNew` без ApplicationServices) | P1 | ✅ R236 |
| P1-09 | AI HTTP: redirects без re-validate trust (як Updater R222) | P1 | ✅ R237 |
| P1-08 | MCP walker: unbounded `listdir` + TOCTOU path escape | P1 | ✅ R238 |
| P1-07 | Taint: whole-list re-exec → sink-before-source; exception/match/loop-else gaps | P1 | ✅ R239 |
| P1-06 | FFI `EXACT`: structural proof не завжди edge-specific identity | P1 | ✅ R240 |
| P1-10 | AI budgets soft; немає cancel/deadline/evidence hard validation | P1 | ✅ R241 |

### P2 / технічний борг (аудит 2026-09-07) — закритий

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P2-01 | Polyglot controller не підключений до editor actions; Python stub vs `supports()` | P2 | ✅ R242 |
| P2-02…07 | File URI encoding; risk confidence vs custom weights; SSH upload unbounded; CI coverage/Bandit; Actions pins; docs drift | P2 | ✅ R243 |

### Аудит 2026-09-05 (`codi-last.md` @ 340e97dc) — P1 черга (закрита)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P1-02 | LSP: немає didChange/didClose; stale `_opened` після restart | P1 | ✅ R209 |
| P1-03 | LSP: немає обробки server→client requests | P1 | ✅ R210 |
| P1-06 | SSH: host-key pin перевіряється після authentication | P1 | ✅ R211 |
| P1-08 | SSH Debug: empty reverse-bind; path `..` escape; busy poll | P1 | ✅ R212 |
| P1-07 | SSH: `binding.json` без перевірки vs cache/profile | P1 | ✅ R213 |
| P1-09 | MCP: довільний локальний каталог без immutable root / budgets | P1 | ✅ R214 |
| P1-10 | Updater: SHA-256 без provenance; unbounded read; broken version probe | P1 | ✅ R215 |
| P1-11 | CFG: loop-else bypass + non-exhaustive match без no-match edge | P1 | ✅ R216 |
| P1-05 | FFI: `EXACT` без повного registration chain | P1 | ✅ R217 |
| P1-13 | AI docstring apply: wrong symbol / corrupt code | P1 | ✅ R218 |
| P1-15 | External `.cdm3` reload split-brain / UUID | P1 | ✅ R219 |
| P1-16 | Plugin capability policy після import | P1 | ✅ R220 |

### Повторний аудит 2026-09-06 (`codi-last.md` @ 8824ff3c) — P1 черга (закрита)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| P1-01 | SSH binding: `local_root` ≠ `remote_cache_dir(profile, remote_root)` | P1 | ✅ R221 |
| P1-02 | Updater: redirect chain без re-validate trust | P1 | ✅ R222 |
| P1-03 | MCP budgets після необмеженого traversal | P1 | ✅ R223 |
| P1-04 | Cross-file LSP locations → `SourceSpan(0,0)` | P1 | ✅ R224 |
| P1-07 | Plugin pre-import policy ще fail-open (legacy fallback) | P1 | ✅ R225 |
| P1-06 | FFI `EXACT` без structural registration proof | P1 | ✅ R226 |
| P1-08 | Taint: немає `posonlyargs`; branch env overwrite | P1 | ✅ R227 |
| P1-09 | Blank UUID після load → identity drift | P1 | ✅ R228 |
| P1-05 | Polyglot capabilities ≠ provider API | P1 | ✅ R229–R230 |
| P1-AI | AI prose synthesis без Finding/budgets | P1 | ✅ R231 |

### UX hardening (поза ROADMAP-чергою)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| UX-SCAN | Повільний скан великих дерев без пропозиції ignore | P2 | ✅ 30s prompt + `excludeFromProjectTree` |
| UX-DRAWLINE | qutepart `paintEvent` / whitespace: `drawLine` float mid-Y → TypeError (PyQt5) | P1 | ✅ override paint (no QPainter monkeypatch; sip QLineF safe) |
| UX-DRAWLINE2 | After #152 monkeypatch, flow UI `painter.drawLine(QLineF)` → unbound TypeError | P0 | ✅ remove monkeypatch; int coords in override |
| UX-DOCSPAN | flow_ast `_DocstringFrag` без `beginLine`/`body` → crash hide-comments | P0 | ✅ spans з AST stmt |
| UX-PYLINT-TB | pylint `sigFileTypeChanged` → `ImportDgmTabWidget` без `toolbar` | P1 | ✅ bundled pylint 1.0.5 + `editor_toolbar` |

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| A201 | SSH: `profile.id` / project name без path-containment → `_rm_tree`/write поза cache | P1 | ✅ R183 |
| A202 | SSH: `AutoAddPolicy` — host authenticity вимкнена (MITM) | P1 | ✅ R184 |
| A203 | SSH download: `stat` замість `lstat`, symlink follow, unlimited defaults, no staging swap | P1 | ✅ R185 |
| A204 | SSH Run/Save блокують GUI; немає cancel/timeout/output cap; Save≠SYNCED | P1 | ✅ R186 |
| A205 | `ExecutionTarget.run` = prepare argv (`exit_code=None`), не виконання | P1 | ✅ R187 |
| A206 | Kubernetes: wait Ready ≠ Complete; hash argv; cleanup не в finally | P1 | ✅ R187 |
| A207 | CFG: global EXIT; break/continue без loop stack; непридатний для data-flow/security | P1 | ✅ R188 |
| A208 | VENV: rename staging→final ламає shebang/activate (попереднє D02/B07 недостатнє) | P1 | ✅ R189 |
| A209 | Зовнішнє оновлення `.cdm3`: split-brain; UUID mutable після load | P1 | ✅ R190 |
| A210 | Plugin policy після `import` plugin code (не fail-closed) | P1 | ✅ R191 |

### P2 / hardening (активна хвиля ROADMAP R192–R197)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| A220 | AI: `response.read()` до limit; немає budget/cancel; keyed `base_url` без trust policy | P2 | ✅ R192 |
| A221 | Settings: валідний JSON не-dict ламає startup; import-time singleton | P2 | ✅ R193 |
| A222 | Taint/risk: евристика; missing metrics → штучно низький risk | P2 | ✅ R194 |
| A223 | Архітектура: `utils` side-effects; boundary gate не інвертує залежності | P2 | ✅ R195–R196 |
| A224 | Smoke: `os._exit(0)` без normal shutdown; constraints/wrapt drift | P2 | ✅ R197 |

## Закриті (історичний аудит)

| ID | Проблема | Пріоритет | Статус |
|----|----------|-----------|--------|
| B01 / B02 / C01 / D01 | VENV identity/UUID/destination/base combo | P0–P1 | ✅ |
| D03 | Redirected argv + `shell=False` | P1 | ✅ (redirected) |
| E01 / E02 | Custom-terminal launcher `${prog}` + Profile cProfile | P1 | ✅ |
| E04 / F07 | Stale cleanup symlink traversal у `/tmp` | P1 | ✅ |
| E04 (штатний unlink) | Launcher cleanup до execvp | P1 | ✅ |
| E05 | Profile timeout від shell `&` евристики; orphan `.done` | P1 | ✅ |
| E06 | noexec execute-probe; обмеження shell-safe paths | P1 | ✅ |
| D02 / B07 | VENV staging+commit (MVP) | P1 | ✅ (superseded by A208 / R189) |
| C02 / C03 | Interpreter probe; recreate=`sys.executable` | P1 | ✅ |
| B03 | Project scan cancel/join/coalescing | P1 | ✅ |
| B04 | brief keyword/name/colon + target/alias positions | P1 | ✅ |
| D05 | Encoding cookie на 2-му рядку після false «coding» | P1 | ✅ |
| B05 / D04 | CML clustering + indentation scopes | P1 | ✅ |
| B06 | `case` keyword через `rfind` | P1 | ✅ |
| D06 | Side comments багаторядкових headers | P1 | ✅ |
| D07 / B08 | Production startup + plugin load | P1 | ✅ |
| C04 | Flow UI import → `pytest.skip` | P1 | ✅ |
| B11 | Docs drift | P2 | ✅ |
| B09 / B10 / C05 | Schema paths / atomic settings / UUID persist | P2 | ✅ |
| D08 / E03 / G01 | Constraints / release verify / branch protection | P2 | ✅ |

## Інфраструктура

| Тема | Стан |
|------|------|
| **CI** | перевіряти latest green Actions на HEAD (не static count у README) |
| **Docs gate** | `python scripts/check_docs.py` (links/images/dirs/anchors/ref/HTML; UA↔EN; TODO↔Living Spec; CI matrix) |
| **Nightly full-IDE** | weekly, не PR-blocker |
| **Living Spec** | матриця модулів; без static SHA/test count |
| **Статус продукту** | Alpha — remote execution / CFG-as-proof не production-ready |

Жива матриця: [doc/plugins/living-specification.md](doc/plugins/living-specification.md).
