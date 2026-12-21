> **Мова / Language:** Українська | [English](../../technology/mcp-backend.md)

# MCP / remote agent backend (R182 / R214 / R223)

Codimension надає **headless** поверхню Model Context Protocol (MCP) над
існуючими core-API аналізу. IDE **не** залежить від MCP SDK.

## Встановлення

```shell
pip install 'codimension[mcp]'   # mcp>=2,<3
export CDM_MCP_TOKEN='your-secret'   # обовʼязково; fail-closed
export CDM_MCP_WORKSPACE='/path/to/project'   # або --workspace
codimension-mcp --workspace /path/to/project   # транспорт stdio
```

Пакет: `codimension/mcp_backend/` (назва свідома — щоб не затінювати PyPI-пакет
`mcp` у `sys.path`).

## Auth (fail-closed)

| Правило | Поведінка |
| ------- | --------- |
| Старт | Непорожній `CDM_MCP_TOKEN`; інакше код виходу `1` |
| Транспорт | Лише stdio в MVP — process-local trust після старту |
| Опційно на виклик | `hmac.compare_digest` у `mcp_backend.auth` |
| Немає SDK | Код виходу `2` з підказкою install |

Тихий старт без токена навмисно заборонений.

## Політика workspace (R214 / R223)

| Правило | Поведінка |
| ------- | --------- |
| Allowed root | Обовʼязково через `--workspace` або `CDM_MCP_WORKSPACE`; realpath; незмінний на час процесу |
| `open_workspace` | Лише каталоги під allowed root |
| Path tools | CFG / taint / фільтри файлів — під open root **і** allowed root |
| Бюджети | `CDM_MCP_MAX_FILES` (10000), `CDM_MCP_MAX_BYTES` (64 MiB), `CDM_MCP_MAX_DEPTH` (32), `CDM_MCP_MAX_ENTRIES` (100000), `CDM_MCP_MAX_DIRECTORIES` (10000); `0` трактується як default і не знімає стелю; перевищення → `ResourceBudgetError` |
| Walker (R223 / R238) | Depth / file / byte / entry / directory checks **під час** обходу (`mcp_backend.walker`); `scandir` (сортування імен); fd-relative `openat` + `O_NOFOLLOW` + `fstat` inode; symlink пропускаються; без повної матеріалізації `scan_project_files` |
| Глибина | Шляхи глибше `max_depth` пропускаються; каталоги на ліміті не обходяться |
| Модуль | `mcp_backend.policy.WorkspacePolicy` |

`0` для бюджету трактується як default і не знімає стелю.

## MVP tools

| Tool | Headless backend |
| ---- | ---------------- |
| `open_workspace` | `mcp_backend.walker` + `utils.symbol_index_brief` (budgeted in-walk) |
| `list_project_files` | Список файлів сесії |
| `get_symbols` | ітератор `core.symbol_index`; фільтр file/kind без копії індексу; стеля відповіді 500 (макс. 5000) |
| `lookup_symbol` | `find_definitions` / `find_references` |
| `get_cfg` | `core.cfg.build_cfg_graph_from_file` |
| `explain_symbol` | `core.ai_context.build_ai_context` |
| `analyze_taint` | `core.taint` (heuristic; не security proof) |

## Поза MVP

- Повний клон CAN-MCP
- Qt / UI / plugins у MCP-процесі
- ExecutionTarget / SSH run
- Мережевий MCP HTTP listener

## Гейти

- Qt-free: `scripts/check_core_import_graph.py` включає `mcp_backend`
- Матриця шарів: `mcp_backend` → лише `core|infrastructure|app|utils`
- Тести: `tests/test_mcp_r182.py`, `tests/test_mcp_walker_r223.py`, `tests/test_mcp_walker_r238.py`, `tests/test_mcp_get_symbols_l6.py`
