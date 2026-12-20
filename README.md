# HuntLoop

A threat hunting agent that answers questions by writing SQL over Windows security logs, learns from its failures, and keeps an improvement only if it passes quality and regression gates.

## Status

**Milestone 2: agent runtime and first baseline.** The foundation (data, tools, verifier, tasks, stores) is joined by a working agent loop that solves tasks with read-only SQL tools and a way to run and report a batch of tasks. There is no learning yet; the baseline is the starting point for it.

## What works now

- **Data:** download seven OTRF host datasets, verify their hashes, and load each one into its own normalized SQLite file. Rebuilding the same input gives a byte-identical file.
- **Read-only SQL tools:** a query runner that opens the database read-only, allows only `SELECT`, caps rows, enforces a timeout, and returns SQL problems as data instead of raising.
- **Verifier:** compares a submitted result with the gold result (order-insensitive unless the question asks for order) and gives precision, recall and F1.
- **Tasks:** a task and split format, a validator that runs every gold query and checks its result hash, and a 40-task pilot set with fixed splits.
- **Trace store:** every run and step is stored in SQLite and can be exported as JSON lines.
- **Memory store:** versioned lessons and skills with keyword search (SQLite FTS5) and rollback. History is never deleted.
- **Gate 1:** quality checks on a candidate memory item (size, near-duplicates, task-specific literals, gold SQL leaks).
- **LLM client:** one small client for any OpenAI-compatible endpoint (Ollama, NVIDIA API). It supports tool calling, a `seed`, and a `think` switch; reasoning is kept in a separate `thought` field, logged in the trace and never sent back as history.
- **Agent runtime** (`src/huntloop/agent/`): a loop that calls the model, runs one tool call per step (`list_tables`, `describe_table`, `sample_rows`, `run_sql`, `submit_answer`), and ends with exactly one outcome: `passed`, `wrong_result`, `submit_sql_error`, `step_limit`, `context_budget` or `llm_error`. The prompt has a version (`PROMPT_VERSION`), and a memory section that is left out when there is no memory.
- **Batches:** `run` solves a split (or one task) and records every run under a batch name; `report` summarizes a batch.
- **CLI** (`python -m huntloop`): `download`, `load-data`, `schema`, `sql`, `validate-tasks`, `run`, `report`, `export-dashboard`, `list-memory`, `rollback`, `show-trace`.
- **Dashboard** (`web/`): a static web app that reads a JSON snapshot exported from the stores. Overview with the harness graph, runs table, trace inspector, batch comparison and datasets. See [Dashboard](#dashboard).

## Architecture

The agent has two loops. The runtime loop solves one task. The improvement loop learns from failures between tasks and lets an update in only if it clears two gates. The full design, requirements and evaluation plan are in [`docs/prd-self-evolving-threat-hunter.md`](docs/prd-self-evolving-threat-hunter.md). The research background is in [`docs/self-learning-agents-reference.md`](docs/self-learning-agents-reference.md). How the system is built today, and what is planned, is shown diagram by diagram in [`docs/architecture.md`](docs/architecture.md).

```
src/huntloop/
  data/      download, schema, loader      tasks/    models, validator
  tools/     read-only SQL                 verify.py result verifier
  agent/     runtime, tools, prompt, batch
  dashboard/ snapshot export          web/      static web dashboard (React)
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

## Local model (Ollama)

The actor model runs locally through Ollama. Ollama defaults to a 4k context window on GPUs with less than 24 GB of memory, and its OpenAI-compatible API cannot change that, so the model is created from a Modelfile that sets a 16k context and temperature 0:

```
ollama pull qwen3:8b
ollama create huntloop-qwen3-8b -f ollama/Modelfile
```

`models.actor.context_tokens` in `config/default.yaml` must match `num_ctx` in `ollama/Modelfile`; the agent stops a run with outcome `context_budget` rather than overflow it.

**Thinking.** Qwen3 thinks by default, which is slow and spends the reply budget. On Ollama's `/v1/chat/completions` the `think` field is ignored; the switch that works is `reasoning_effort: "none"`. The client sends it whenever `think=false` and the model config has `thinking_control: ollama`, and puts any reasoning it receives in `Completion.thought`.

## Quickstart

```
python -m huntloop download          # fetch the datasets listed in config/datasets.yaml into data/raw
python -m huntloop load-data         # build one SQLite file per dataset in data/db
python -m huntloop schema psh_lsass_memory_dump_comsvcs
python -m huntloop sql psh_lsass_memory_dump_comsvcs "SELECT process_name, command_line FROM process_events"
python -m huntloop validate-tasks    # run every gold query and check hashes and splits
python -m huntloop run --mode baseline --split all --batch baseline-v1 --resume
python -m huntloop report --batch baseline-v1
```

`run` takes `--split {learning,regression,test,all}`, `--task ID`, `--limit N` and `--resume` (skip tasks already finished in the batch; a run that ended in `llm_error` is tried again). It prints one line per task. `report` prints pass rates overall and per split, tier and dataset, outcome counts, mean steps, tokens and time per task, and total wall time. Inspect any run with `python -m huntloop show-trace RUN_ID`.

`python -m huntloop` is the primary way to run the CLI. The `huntloop` command that `pip install` creates does the same thing, but it is an `.exe` launcher that Windows Application Control can block; `python -m huntloop` runs through the Python interpreter and is not affected.

Every command accepts `--config PATH`. `data/` is gitignored: log data is downloaded, never committed.

`tasks/tasks.jsonl` holds the 40-task pilot set, with splits in `tasks/splits.json` and a table for the owner's review in [`docs/tasks-review.md`](docs/tasks-review.md). To add a task: write the gold SQL, check the result by hand, then run `python -m huntloop validate-tasks --write-hashes` to record its hash.

## Dashboard

A static web app shows every run, step and comparison from the trace store. It has no backend: it reads a JSON snapshot, so it can be hosted anywhere, including GitHub Pages.

![Overview: the harness graph, the stage inspector and the headline numbers](docs/screenshots/overview-1440.jpg)

![Trace inspector for a failed run: each step with its SQL and result, and the submitted rows against the gold rows](docs/screenshots/trace-failed-1440.png)

Screens: **Overview** (the harness graph, headline numbers, recent runs), **Runs** (filterable, sortable table), **Trace** (every step of one run, then the submitted result against the gold result), **Evals** (compare two batches, with the list of tasks whose outcome changed) and **Datasets**. More screenshots, including phone width, are in [`docs/screenshots/`](docs/screenshots).

```powershell
python -m huntloop export-dashboard          # write web/public/data (all batches)
cd web
npm ci
npm run dev                                  # http://localhost:5173
npm run check                                # typecheck, lint, format, tests, build
```

`export-dashboard` only reads the stores. It writes `index.json` (everything the list views need) and one `runs/<run_id>.json` per run, which the trace screen loads on demand. Output is deterministic and small (about 0.5 MB for 121 runs); if it would pass 5 MB, observations are cut and the command says so. `--batches NAME` limits the export and `--out PATH` changes the folder. The snapshot in `web/public/data` is committed, so a fresh clone can build the site without running anything.

**GitHub Pages.** `.github/workflows/pages.yml` builds `web/` and deploys it on every push to `main` or `master`. Enable it once in the repository: Settings, Pages, Source: GitHub Actions. The site uses relative URLs, so it works under any repository name.

**Accessibility.** Text meets WCAG AA contrast, every control works from the keyboard (`Ctrl+K` search, `j` and `k` between steps, `Esc` back to the runs), and motion stops when the system asks for reduced motion. `node e2e/axe.mjs` (with the dev server running) checks every screen with axe-core, and `node e2e/shots.mjs OUTDIR` rebuilds the screenshots using your installed Chrome.

## Development

```powershell
scripts\check.ps1
```

This runs `ruff check`, `ruff format --check`, `mypy src` and `pytest` (coverage must stay at or above 85%), then `npm run check` in `web/` when `web/node_modules` exists, and stops at the first failure.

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
