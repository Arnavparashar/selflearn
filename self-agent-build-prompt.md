# Build Prompt: HuntLoop Foundation (Milestone 1)

> Paste everything below the line into Claude Code, opened in `C:\Self-Agent`.
> Before running: create `C:\Self-Agent\docs\` and put `prd-self-evolving-threat-hunter.md` and `self-learning-agents-reference.md` inside it.

---

## 1. Role

You are a senior Python engineer setting up a new open-source project from an empty folder. The code is going into a public portfolio and will be read by hiring managers, so it must be clean, typed, tested, documented and consistent. Favor small, readable modules over clever ones. The owner wants to understand every line, so do not add anything that is not specified here.

## 2. Context

- Project: **HuntLoop**, a self-evolving threat hunting agent. It answers hunting questions by writing SQL over Windows security logs in SQLite, learns from its failures, and keeps an improvement only if it passes quality and regression gates.
- Full spec: `docs/prd-self-evolving-threat-hunter.md`. Read it fully before writing code. Requirement IDs below (D1, V1, G1...) refer to it.
- Research background: `docs/self-learning-agents-reference.md`. Read Sections 4 and 6 only.
- This task covers **milestone 1: tooling plus the deterministic foundation**. No LLM agent loop yet.

## 3. Environment

- OS: Windows. Shell: PowerShell. Folder: `C:\Self-Agent` (empty except `docs/`).
- No GPU. Everything must run on CPU.
- Python: **3.11 or newer is required** (`sqlite3.Connection.set_authorizer(None)` needs 3.11). Check `python --version` first. If it is older, stop and report.
- Check that the SQLite build has FTS5: `python -c "import sqlite3; sqlite3.connect(':memory:').execute('create virtual table t using fts5(x)')"`. If it fails, stop and report.
- Use a local virtual environment at `.venv` (`python -m venv .venv`, then `.venv\Scripts\python -m pip install -e ".[dev]"`).
- All code must be cross-platform: use `pathlib`, never hardcode `\` or `/` separators, open text files with `encoding="utf-8"`.

## 4. Hard rules

1. Do not create, stage or commit anything in git, except: if the folder is not a git repo, run `git init` so pre-commit hooks can be installed. No commits.
2. Do not add dependencies, features, files or commands beyond this prompt. If you think something is missing, list it in the final report instead of building it.
3. Never hardcode model names, URLs, paths or thresholds in code. They come from `config/default.yaml`.
4. No network calls in tests. LLM calls are tested with `httpx.MockTransport`. Data tests use small fixtures created in the test.
5. Don't guess OTRF field names. Profile the real downloaded data first (Phase 3) and build the mapping from what you observe.
6. Never write or commit log data into the repo. Downloaded data lives in `data/`, which is gitignored.
7. Work through all phases without stopping for confirmation. Stop early only if blocked by something in Section 3. After each phase, run the full check (Section 7) and fix everything before moving on.

## 5. Tooling (Phase 1)

### 5.1 Dependencies (`pyproject.toml`)

Build backend: `hatchling`. Package name `huntloop`, src layout (`src/huntloop`). `requires-python = ">=3.11"`.

Runtime:
| Package | Constraint |
|---|---|
| pydantic | `>=2.14` |
| pyyaml | `>=6.0.3` |
| typer | `>=0.27` |
| httpx | `>=0.28.1` |

Dev extra `[dev]`:
| Package | Constraint |
|---|---|
| ruff | `==0.17.3` |
| mypy | `==2.4.1` |
| pytest | `>=9.2` |
| pytest-cov | `>=7.1` |
| pre-commit | `>=4.7` |
| types-PyYAML | latest |

Console script: `huntloop = "huntloop.cli:app"`.

### 5.2 Ruff

In `pyproject.toml`:
- `line-length = 100`, `target-version = "py311"`, `src = ["src", "tests"]`.
- `[tool.ruff.lint] select = ["E", "W", "F", "I", "N", "UP", "B", "C4", "SIM", "PTH", "PT", "RUF", "S", "ANN", "D"]`
- `[tool.ruff.lint.pydocstyle] convention = "google"`
- Per-file ignores: `tests/**` ignores `S101`, `ANN`, `D`.
- `[tool.ruff.format] line-ending = "lf"`, `docstring-code-format = true`.
- Any `# noqa` must name the rule and give a reason on the same line, e.g. `# noqa: S608 - agent SQL is the product; DB is read-only with an authorizer`.

### 5.3 Mypy

`strict = true` for `src/`, `plugins = ["pydantic.mypy"]`, `python_version = "3.11"`.

### 5.4 Pytest and coverage

- `testpaths = ["tests"]`, `addopts = "-ra --strict-markers --cov=huntloop --cov-report=term-missing"`
- `[tool.coverage.report] fail_under = 85`, `show_missing = true`
- Shared fixtures in `tests/conftest.py`.

### 5.5 Automatic checks

`.pre-commit-config.yaml`:
| Repo | rev | Hooks |
|---|---|---|
| `https://github.com/pre-commit/pre-commit-hooks` | `v6.0.0` | `trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-toml`, `check-added-large-files` (maxkb 500), `mixed-line-ending` (`--fix=lf`) |
| `https://github.com/astral-sh/ruff-pre-commit` | `v0.17.3` | `ruff-check` with `--fix`, `ruff-format` |
| `https://github.com/pre-commit/mirrors-mypy` | `v2.4.1` | `mypy` on `src/`, with `additional_dependencies` for pydantic, types-PyYAML, typer, httpx |
| local | n/a | `pytest` on `pre-push` stage only: `python -m pytest -q` |

Install both stages: `pre-commit install` and `pre-commit install --hook-type pre-push`.

`.github/workflows/ci.yml`: on push and pull_request. Matrix `os: [windows-latest, ubuntu-latest]` and `python: ["3.11", "3.12"]`. Steps: `actions/checkout@v7`, `actions/setup-python@v7`, install `-e ".[dev]"`, `ruff check .`, `ruff format --check .`, `mypy src`, `pytest`.

`scripts/check.ps1`: runs in order, stops at the first failure, uses the `.venv` interpreter:
`ruff check .` → `ruff format --check .` → `mypy src` → `pytest`.

### 5.6 Other repo files

- `.gitignore`: Python standard, plus `.venv/`, `data/`, `runs/`, `.coverage`, `htmlcov/`, `*.sqlite`, `*.db`.
- `.gitattributes`: `* text=auto eol=lf`, and `*.ps1 text eol=crlf`.
- `.editorconfig`: utf-8, lf, final newline, 4-space indent for py, 2 for yaml/json/md.
- `LICENSE`: MIT, copyright holder "Arnav Parashar", year 2026.
- `README.md`: see Section 9.

## 6. Repository layout

```
C:\Self-Agent
├── config/
│   ├── default.yaml
│   └── datasets.yaml
├── docs/                         (already present)
├── scripts/
│   └── check.ps1
├── src/huntloop/
│   ├── __init__.py               (exports __version__ = "0.1.0")
│   ├── py.typed
│   ├── cli.py
│   ├── config.py
│   ├── data/
│   │   ├── __init__.py
│   │   ├── download.py
│   │   ├── schema.py
│   │   └── loader.py
│   ├── tasks/
│   │   ├── __init__.py
│   │   ├── models.py
│   │   └── validate.py
│   ├── tools/
│   │   ├── __init__.py
│   │   └── sql.py
│   ├── verify.py
│   ├── traces/
│   │   ├── __init__.py
│   │   └── store.py
│   ├── memory/
│   │   ├── __init__.py
│   │   ├── models.py
│   │   └── store.py
│   ├── gates/
│   │   ├── __init__.py
│   │   └── quality.py
│   └── llm/
│       ├── __init__.py
│       └── client.py
├── tasks/
│   ├── tasks.jsonl
│   └── splits.json
├── tests/
│   ├── conftest.py
│   └── test_<module>.py          (one per module)
├── .github/workflows/ci.yml
├── .pre-commit-config.yaml
├── .gitignore  .gitattributes  .editorconfig
├── LICENSE
├── pyproject.toml
└── README.md
```

Every public function and class has type hints and a Google-style docstring. Module docstrings state which PRD requirement IDs the module covers.

## 7. Definition of "check passes"

All four green, with zero warnings suppressed without a reason:
`ruff check .` · `ruff format --check .` · `mypy src` · `pytest` (coverage ≥ 85%).

## 8. Module specifications (Phases 2 to 6)

### Phase 2: Config, SQL tools, verifier

#### 8.1 `config.py`
- Pydantic models mirroring `config/default.yaml`, `extra="forbid"` so typos fail loudly.
- `load_config(path: Path | None = None) -> Config`. Default path: `config/default.yaml`, resolved relative to the project root.
- Relative paths in config resolve against the project root, not the current working directory.
- `config/default.yaml` contents:

```yaml
paths:
  raw_dir: data/raw
  db_dir: data/db
  tasks_file: tasks/tasks.jsonl
  splits_file: tasks/splits.json
  store_path: runs/huntloop.sqlite
datasets_manifest: config/datasets.yaml
agent:
  max_steps: 15
  max_result_rows: 200
  query_timeout_s: 10
  retrieval_top_k: 5
  memory_token_budget: 1500
improve:
  reference_attempts: 3
  min_cluster_size: 3
  decay_after_tasks: 20
gates:
  max_item_chars: 1200
  near_duplicate_jaccard: 0.85
  gold_sql_ngram: 12
models:
  actor:
    base_url: http://localhost:11434/v1
    model: qwen3:8b
    api_key_env: null
    timeout_s: 120
  reflector:
    base_url: https://integrate.api.nvidia.com/v1
    model: CHANGE_ME
    api_key_env: NVIDIA_API_KEY
    timeout_s: 120
```

Tests: loads default; unknown key fails; relative paths resolve to project root; missing file gives a clear error.

#### 8.2 `tools/sql.py` (PRD A2, A3, D5)
Class `ReadOnlyDatabase(path: Path, max_rows: int, timeout_s: float)`, usable as a context manager.
- Open with a URI built from `path.resolve().as_uri() + "?mode=ro"` and `uri=True`. A missing file raises `FileNotFoundError` before connecting.
- `run_sql(query: str) -> SqlResult`:
  - Install an authorizer for the duration of the call that allows only `SQLITE_SELECT`, `SQLITE_READ`, `SQLITE_FUNCTION` and `SQLITE_RECURSIVE`, and denies everything else. Remove it afterwards with `set_authorizer(None)`.
  - Enforce the timeout with `set_progress_handler` against a `time.monotonic()` deadline. Remove the handler afterwards.
  - Fetch at most `max_rows + 1` rows to detect truncation. Return at most `max_rows`.
  - Never raise for SQL problems. Return `SqlResult` with `error` set (syntax error, denied action, timeout, multiple statements).
- `SqlResult` (pydantic): `columns: list[str]`, `rows: list[tuple[...]]`, `truncated: bool`, `error: str | None`, `elapsed_ms: float`.
- `list_tables() -> list[str]`, `describe_table(name) -> list[ColumnInfo]`, `sample_rows(name, n=3) -> SqlResult`. Validate `name` against `list_tables()` before use, never interpolate unvalidated names.
- `schema_summary() -> str`: every table with columns, types and 3 sample rows, deterministic order. This is what the agent prompt will use later.

Tests: SELECT works; INSERT, UPDATE, DELETE, DROP, ATTACH and PRAGMA writes all return an error and change nothing; two statements return an error; a recursive CTE that runs forever hits the timeout; row cap and `truncated`; bad table name in `describe_table` raises `ValueError`; summary is deterministic across two calls.

#### 8.3 `verify.py` (PRD V1, V2, V3)
- `normalize_value(v)`: `None` stays `None`; `bool` → `int`; float that is integral → `int`; other floats rounded to 6 decimals; `str` → stripped; bytes → hex string.
- `normalize_rows(rows) -> list[tuple]`.
- `verify(submitted, gold, *, ordered: bool) -> VerificationResult`:
  - Column count mismatch → fail, all scores 0.
  - `passed`: ordered → normalized lists equal; unordered → `collections.Counter` of normalized rows equal.
  - Row-level `precision`, `recall`, `f1` with multiset intersection. Both empty → pass, all scores 1.0. Submitted empty and gold non-empty → 0.0.
  - Column names are ignored. Only values matter.
- `result_hash(rows, *, ordered: bool) -> str`: sha256 hex of canonical JSON (`sort_keys`, `separators=(",", ":")`) of normalized rows, sorted first when unordered.
- The verifier only receives result rows, never SQL text.

Tests: order-insensitive pass; ordered fail on reordering; duplicates counted correctly; float tolerance; partial-credit math; hash stable across row order when unordered and sensitive when ordered.

### Phase 3: Data

#### 8.4 `config/datasets.yaml` and `data/download.py`
- Source: OTRF Security Datasets, MIT license, `https://github.com/OTRF/Security-Datasets`. Host datasets live under `datasets/atomic/windows/<tactic>/host/` as `.zip` (some `.tar.gz`).
- Manifest entries: `id`, `tactic` (ATT&CK tactic id), `repo_path`, and `sha256` (empty until the first download).
- Start with this verified entry:
  `id: psh_lsass_memory_dump_comsvcs`, `tactic: TA0006`, `repo_path: datasets/atomic/windows/credential_access/host/psh_lsass_memory_dump_comsvcs.zip`
- Add 5 to 7 more: one small host dataset (under 5 MB zipped) from each of the `execution`, `persistence`, `privilege_escalation`, `defense_evasion`, `discovery` and `lateral_movement` folders, if present. Browse the repo to confirm the exact paths. Prefer datasets that contain Sysmon events.
- Download from `https://raw.githubusercontent.com/OTRF/Security-Datasets/master/<repo_path>` into `paths.raw_dir`. Skip files already present with a matching hash. On first download, write the hash back into the manifest. A later mismatch raises.
- Extract `.zip` and `.tar.gz` safely: reject members with absolute paths or `..`.
- Tests: use a local fake HTTP transport (no network). Hash mismatch raises. Path traversal member is rejected.

#### 8.5 Profiling step (do this before writing `loader.py`)
Write a throwaway script outside `src/` (delete it afterwards, do not commit it) that reads the downloaded JSON (one record per line) and prints:
- counts by `(Channel, EventID)`,
- the union of field names for each `(Channel, EventID)`,
- one example record (minus `Message`) for Sysmon EIDs 1, 3, 10, 11, 12, 13 and Security EIDs 4624, 4625, 4688, where present.

Already observed in `psh_lsass_memory_dump_comsvcs`: records are JSON lines with fields such as `Channel`, `EventID` (int), `Hostname`, `TimeCreated` (format `2020-10-18 07:50:06.220`), `ProcessId` as a hex string like `0x12d8` in Security events, plus a long `Message`. Confirm everything else from your own profiling. Put the final field mapping in a table in the `loader.py` module docstring.

#### 8.6 `data/schema.py` and `data/loader.py` (PRD D1, D2)
Schema: exactly the six tables in PRD Section 5.2 (`process_events`, `network_events`, `logon_events`, `file_events`, `registry_events`, `raw_events`), with these rules:
- `event_id INTEGER` is the record's position after deterministic sorting. It is the primary key in `raw_events` and shared by the typed table row for the same record.
- Every record goes into `raw_events` (`event_id`, `ts`, `host`, `channel`, `windows_event_id`, `raw_json`). Records with a known mapping also go into one typed table.
- Expected mapping, to confirm by profiling: Sysmon 1 and Security 4688 → `process_events`; Sysmon 3 → `network_events`; Security 4624 (`status='success'`) and 4625 (`status='failure'`) → `logon_events`; Sysmon 11, 23, 26 → `file_events`; Sysmon 12, 13, 14 → `registry_events`. Adjust to what the data actually contains and document it.
- `ts`: ISO 8601 text, `YYYY-MM-DD HH:MM:SS.fff`, UTC. Document which source field is used.
- Process ids: always stored as `INTEGER`. Parse hex strings (`0x...`) and decimal strings.
- Indexes on `ts`, `host`, `process_id` and `parent_process_id` where those columns exist.

Loader `build_database(raw_files, out_path) -> LoadReport` with row counts per table and records skipped (with reasons):
- Deterministic (D2): sort records by `(ts, source file name, line number)`; fixed `PRAGMA page_size = 4096`; `journal_mode = DELETE`; insert in that order; `VACUUM` at the end; never store load-time timestamps. Building the same input twice must produce byte-identical files (check the sha256 in a test).
- Malformed lines are skipped and counted, not fatal.
- One SQLite file per dataset: `paths.db_dir/<dataset id>.sqlite`.

Tests: a small synthetic JSON-lines fixture covering every mapped event type, hex and decimal pids, a malformed line and an unmapped event; correct table routing; byte-identical rebuild.

### Phase 4: Tasks

#### 8.7 `tasks/models.py` and `tasks/validate.py` (PRD D3, D4)
- `Task` model: `task_id`, `dataset`, `attack_tactic`, `tier` (`easy|medium|hard`), `question`, `gold_sql`, `ordered: bool = False`, `gold_result_hash`, `notes`.
- `Splits` model: `learning`, `regression`, `test`, each a list of task ids. Validation: no overlaps, every id exists in the task file, and nothing is missing.
- `validate_tasks(tasks, db_dir, ...) -> list[ValidationIssue]`: runs each `gold_sql` through `ReadOnlyDatabase`. Flags SQL errors, empty results, truncated results and hash mismatches.
- `--write-hashes` mode fills `gold_result_hash` for new tasks. Use it only after a human has checked the result.
- Write **5 sample tasks** against the loaded LSASS dump dataset: 2 easy, 2 medium, 1 hard. Each must validate and have a `notes` field explaining why the answer is correct. Mark each with `"notes": "SAMPLE: ..."`. Put all 5 in `learning` in `splits.json` and leave `regression` and `test` empty. The owner authors the real task set later.

Tests: split overlap detected; unknown id detected; validation catches an SQL error, an empty result and a hash mismatch on a fixture DB.

### Phase 5: Stores and gate

#### 8.8 `traces/store.py` (PRD O1, O2, O3)
SQLite at `paths.store_path` (create parent dirs). Tables `runs` and `steps`.
- `start_run(task_id, mode, actor_model, reflector_model, memory_version, retrieved_item_ids) -> run_id` (`run_` + 12 hex chars from `uuid4`).
- `add_step(run_id, step)`: `index`, `thought`, `tool`, `args` (JSON), `observation` (truncated to 4,000 chars with a marker), `latency_ms`, `prompt_tokens`, `completion_tokens`.
- `finish_run(run_id, answer_rows, verification)` stores the verdict and scores.
- `get_run(run_id) -> RunRecord` with steps in order; `list_runs(filters)`; `export_jsonl(path)`.
- `mode` is one of `baseline|learn|frozen|gate`.
- Tests: full round trip; step ordering; export produces valid JSON lines; adding a step to an unknown run raises.

#### 8.9 `memory/models.py` and `memory/store.py` (PRD M1 to M3, U1 to U3)
- `MemoryItem`: `id`, `kind` (`lesson|skill`), `title`, `description`, `content`, `bucket` (`tool_usage|reasoning|planning|one_off`), `attack_tactics: list[str]`, `source_traces: list[str]` (at least 1). Skills also need `params: list[str]` and `sql_template` (required when `kind="skill"`, where `content` is the template). Every `{param}` placeholder in the template must appear in `params`, and vice versa.
- Versioning: tables for item versions (`item_id`, `item_version`, payload) and store versions (`store_version`, `created_at`, `reason`), plus a membership table (`store_version`, `item_id`, `item_version`). The store version is a full snapshot of which item versions are active.
- API:
  - `current_version() -> int` (0 for an empty store).
  - `apply(added_or_updated: list[MemoryItem], removed_ids: list[str], reason: str) -> int` creates a new store version in one transaction. An item with an existing id becomes a new item version.
  - `list_items(version: int | None = None)`.
  - `rollback(to_version, reason)` creates a **new** version whose membership copies `to_version`. History is never deleted.
  - `search(query, top_k) -> list[MemoryItem]`: FTS5 over title, description and content, limited to the current version's members, ranked by `bm25`. Build the MATCH expression from `\w+` tokens, each double-quoted and joined with `OR`, so user text can never break FTS syntax. An empty query returns an empty list.
- Tests: apply and list; item update creates a new item version; rollback restores earlier membership and keeps history; search ranks a relevant item first and ignores items not in the current version; a query with quotes and FTS operators does not error; skill validation (missing param, extra param).

#### 8.10 `gates/quality.py` (PRD G1)
`check_quality(candidate, existing, *, forbidden_literals, gold_sqls, config) -> Gate1Result(passed, checks: dict[str, bool], reasons: list[str])`. All checks always run (no short circuit) so the log shows every failure:
1. `size`: `len(description) + len(content) <= max_item_chars`.
2. `not_duplicate`: Jaccard similarity of lowercase `\w+` token sets against every existing item's title and content is below `near_duplicate_jaccard`.
3. `no_literals`: none of the `forbidden_literals` (case-insensitive) appear, and no IPv4 address, GUID or ISO-like timestamp matches by regex.
4. `no_gold_leak`: no `gold_sql_ngram` consecutive normalized tokens (lowercased, whitespace collapsed) shared with any gold SQL.

Tests: one failing case and one passing case per check; multiple failures reported together.

### Phase 6: LLM client and CLI

#### 8.11 `llm/client.py`
- `ChatMessage` (`role`, `content`), `Completion` (`text`, `prompt_tokens`, `completion_tokens`, `latency_ms`).
- `LLMClient` as a `typing.Protocol` with `complete(messages, *, temperature=0.0, max_tokens=None) -> Completion`.
- `OpenAICompatibleClient(model_config)`: POST `{base_url}/chat/completions` with httpx. Ollama and the NVIDIA API both expose this interface. Read the API key from the env var named in config (none if `null`). Raise a clear `LLMError` on HTTP errors, timeouts or a malformed body. Missing usage fields default to 0.
- `make_client(role: Literal["actor", "reflector"], config) -> LLMClient`.
- Tests with `httpx.MockTransport` only: success parse, auth header present when the key is set and absent when not, HTTP 500 → `LLMError`, malformed JSON → `LLMError`.

#### 8.12 `cli.py` (Typer)
Commands (only these):
- `download` — fetch datasets in the manifest.
- `load-data [--dataset ID]` — build the SQLite DBs and print the load report.
- `schema DATASET` — print `schema_summary()`.
- `sql DATASET "QUERY"` — run a read-only query and print a table (used for authoring tasks).
- `validate-tasks [--write-hashes]` — exit code 1 if any issue.
- `list-memory [--version N]`, `rollback VERSION --reason TEXT`.
- `show-trace RUN_ID`.

Every command takes `--config PATH`. Use proper exit codes and no stack traces for expected errors. Test with `typer.testing.CliRunner` using fixture config and data.

## 9. README.md

Sections: one-line pitch; status ("Milestone 1: foundation"); what works now; architecture overview linking `docs/prd-self-evolving-threat-hunter.md`; setup on Windows (PowerShell) and Linux/macOS; quickstart (`download` → `load-data` → `schema` → `sql` → `validate-tasks`); development (running `scripts/check.ps1`, pre-commit, CI); data credit and license (OTRF Security Datasets, MIT, with link); project license. No badges that point to services that aren't set up.

## 10. Out of scope (do not build)

Agent ReAct loop, prompts, diagnoser, failure clustering, reflector, Gate 2, curator, eval runner, dashboard, embeddings, any `run` or `eval` CLI command. These are later milestones in the PRD.

## 11. Final report (your last message)

1. Tree of files created.
2. Output summary of `scripts/check.ps1`: ruff, format, mypy, pytest pass counts and coverage %.
3. Datasets chosen (id, tactic, path, zipped size) and row counts per table per DB.
4. The final OTRF field mapping table.
5. The 5 sample tasks (question and gold SQL) and their validation result.
6. Any deviations from this prompt and why.
7. Anything you think is missing, as a list (not built).
8. Commands for the owner to run next.

## 12. Sources

- PRD and research: `docs/prd-self-evolving-threat-hunter.md`, `docs/self-learning-agents-reference.md`
- OTRF Security Datasets (MIT): https://github.com/OTRF/Security-Datasets
- SQLite URI filenames and `mode=ro`: https://www.sqlite.org/uri.html
- SQLite FTS5 and `bm25`: https://www.sqlite.org/fts5.html
- Python `sqlite3` (`set_authorizer`, `set_progress_handler`): https://docs.python.org/3/library/sqlite3.html
- Ruff configuration: https://docs.astral.sh/ruff/configuration/
- pre-commit: https://pre-commit.com
- Ollama OpenAI compatibility: https://github.com/ollama/ollama/blob/main/docs/openai.md
