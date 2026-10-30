# HuntLoop

A threat hunting agent that answers questions by writing SQL over Windows security logs, learns from its failures, and keeps an improvement only if it passes quality and regression gates.

## Status

**Milestone 1: foundation.** The deterministic base is built and tested. There is no agent loop yet.

## What works now

- **Data:** download seven OTRF host datasets, verify their hashes, and load each one into its own normalized SQLite file. Rebuilding the same input gives a byte-identical file.
- **Read-only SQL tools:** a query runner that opens the database read-only, allows only `SELECT`, caps rows, enforces a timeout, and returns SQL problems as data instead of raising.
- **Verifier:** compares a submitted result with the gold result (order-insensitive unless the question asks for order) and gives precision, recall and F1.
- **Tasks:** a task and split format, a validator that runs every gold query and checks its result hash, and five sample tasks.
- **Trace store:** every run and step is stored in SQLite and can be exported as JSON lines.
- **Memory store:** versioned lessons and skills with keyword search (SQLite FTS5) and rollback. History is never deleted.
- **Gate 1:** quality checks on a candidate memory item (size, near-duplicates, task-specific literals, gold SQL leaks).
- **LLM client:** one small client for any OpenAI-compatible endpoint (Ollama, NVIDIA API).
- **CLI:** `download`, `load-data`, `schema`, `sql`, `validate-tasks`, `list-memory`, `rollback`, `show-trace`.

## Architecture

The agent has two loops. The runtime loop solves one task. The improvement loop learns from failures between tasks and lets an update in only if it clears two gates. The full design, requirements and evaluation plan are in [`docs/prd-self-evolving-threat-hunter.md`](docs/prd-self-evolving-threat-hunter.md). The research background is in [`docs/self-learning-agents-reference.md`](docs/self-learning-agents-reference.md).

```
src/huntloop/
  data/      download, schema, loader      tasks/    models, validator
  tools/     read-only SQL                 verify.py result verifier
  traces/    run and step store            memory/   models, versioned store
  gates/     Gate 1 (quality)              llm/      OpenAI-compatible client
  config.py  typed config                  cli.py    command line
```

All settings (paths, limits, model ids, thresholds) live in [`config/default.yaml`](config/default.yaml). Models are never hardcoded.

## Setup

Python 3.11 or newer is required, with SQLite FTS5 (included in standard builds).

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
source .venv/bin/activate
```

## Quickstart

```
huntloop download          # fetch the datasets listed in config/datasets.yaml into data/raw
huntloop load-data         # build one SQLite file per dataset in data/db
huntloop schema psh_lsass_memory_dump_comsvcs
huntloop sql psh_lsass_memory_dump_comsvcs "SELECT process_name, command_line FROM process_events"
huntloop validate-tasks    # run every gold query and check hashes and splits
```

Every command accepts `--config PATH`. `data/` is gitignored: log data is downloaded, never committed.

The five tasks in `tasks/tasks.jsonl` are samples (their notes start with `SAMPLE:`). Real tasks are authored later: write the gold SQL, check the result by hand, then run `huntloop validate-tasks --write-hashes` to record its hash.

## Development

```powershell
scripts\check.ps1
```

This runs `ruff check`, `ruff format --check`, `mypy src` and `pytest` (coverage must stay at or above 85%), and stops at the first failure.

Install the git hooks once with:

```
pre-commit install
pre-commit install --hook-type pre-push
```

Commits run formatting, lint and type checks. Pushes also run the tests. CI runs the same four checks on Windows and Linux with Python 3.11 and 3.12.

## Data credit and license

Log data comes from the [OTRF Security Datasets](https://github.com/OTRF/Security-Datasets) (Open Threat Research Forge), released under the MIT license. This project does not redistribute the data; it downloads it from the source and checks its SHA-256.

## License

MIT. See [`LICENSE`](LICENSE).
