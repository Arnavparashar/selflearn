"""Command line interface (PRD I1).

Expected problems (bad config, missing files, unknown ids) print a one-line ``error:`` message
and exit with code 1, without a stack trace. Task validation problems also exit with code 1.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Annotated, NoReturn

import httpx
import typer

from huntloop.agent.batch import format_report, run_batch, select_tasks, split_of
from huntloop.agent.runtime import AgentRuntime, RunResult
from huntloop.config import PROJECT_ROOT, Config, ConfigError, load_config
from huntloop.dashboard.exporter import export_dashboard
from huntloop.data.download import DownloadError, download_datasets, load_manifest
from huntloop.data.loader import build_database
from huntloop.llm.client import make_client
from huntloop.memory.store import MemoryStore
from huntloop.tasks.models import Task, load_splits, load_tasks, save_tasks
from huntloop.tasks.validate import compute_missing_hashes, validate_splits, validate_tasks
from huntloop.tools.sql import ReadOnlyDatabase, SqlValue
from huntloop.traces.store import TraceStore

app = typer.Typer(
    help="HuntLoop: a self-evolving threat hunting agent.",
    no_args_is_help=True,
    add_completion=False,
)

ConfigOption = Annotated[
    Path | None,
    typer.Option("--config", help="Config file. Defaults to config/default.yaml."),
]

_MAX_CELL_CHARS = 120


class RunMode(StrEnum):
    """Evaluation modes the ``run`` command supports so far."""

    baseline = "baseline"


class SplitOption(StrEnum):
    """Which split ``run`` uses."""

    learning = "learning"
    regression = "regression"
    test = "test"
    all = "all"


def _fail(message: str) -> NoReturn:
    """Print an error and exit with code 1."""
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code=1)


@contextmanager
def _expected_errors() -> Iterator[None]:
    """Turn expected exceptions into a one-line error and exit code 1."""
    try:
        yield
    except (ConfigError, DownloadError, FileNotFoundError, ValueError, KeyError) as exc:
        _fail(str(exc.args[0]) if isinstance(exc, KeyError) and exc.args else str(exc))


def _open_database(config: Config, dataset: str) -> ReadOnlyDatabase:
    """Open a dataset's database read-only with the agent's limits."""
    return ReadOnlyDatabase(
        config.paths.db_dir / f"{dataset}.sqlite",
        max_rows=config.agent.max_result_rows,
        timeout_s=config.agent.query_timeout_s,
    )


def _cell(value: SqlValue) -> str:
    """Render one result cell."""
    text = "NULL" if value is None else value.hex() if isinstance(value, bytes) else str(value)
    text = text.replace("\n", "\\n")
    return text if len(text) <= _MAX_CELL_CHARS else text[: _MAX_CELL_CHARS - 3] + "..."


def _format_table(columns: Sequence[str], rows: Sequence[Sequence[SqlValue]]) -> str:
    """Render rows as an aligned text table."""
    cells = [[_cell(value) for value in row] for row in rows]
    widths = [max([len(name), *(len(row[i]) for row in cells)]) for i, name in enumerate(columns)]
    lines = ["  ".join(name.ljust(w) for name, w in zip(columns, widths, strict=True))]
    lines.append("  ".join("-" * w for w in widths))
    lines.extend("  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)) for row in cells)
    return "\n".join(line.rstrip() for line in lines)


@app.command()
def download(config: ConfigOption = None) -> None:
    """Download and extract the datasets listed in the manifest."""
    with _expected_errors():
        cfg = load_config(config)
        with httpx.Client(follow_redirects=True, timeout=cfg.download_timeout_s) as client:
            fetched = download_datasets(cfg.datasets_manifest, cfg.paths.raw_dir, client)
        if fetched:
            typer.echo(f"downloaded: {', '.join(fetched)}")
        else:
            typer.echo("all datasets already downloaded")


@app.command("load-data")
def load_data(
    dataset: Annotated[str | None, typer.Option("--dataset", help="Only this dataset id.")] = None,
    config: ConfigOption = None,
) -> None:
    """Build the normalized SQLite database for each dataset and print the load report."""
    with _expected_errors():
        cfg = load_config(config)
        manifest = load_manifest(cfg.datasets_manifest)
        entries = [manifest.get(dataset)] if dataset else manifest.datasets
        for entry in entries:
            raw_files = sorted((cfg.paths.raw_dir / entry.id).rglob("*.json"))
            if not raw_files:
                _fail(
                    f"no raw files for {entry.id} in {cfg.paths.raw_dir}; run `huntloop download`"
                )
            report = build_database(raw_files, cfg.paths.db_dir / f"{entry.id}.sqlite")
            typer.echo(f"{entry.id}: {report.records_read} records read -> {report.out_path}")
            for table, count in report.rows.items():
                typer.echo(f"  {table:<22}{count:>8}")
            if report.collector_timestamp_records:
                typer.echo(
                    f"  collector timestamp: {report.collector_timestamp_records} record(s) "
                    "timed by @timestamp (no Sysmon offset for the host)"
                )
            if report.skipped:
                skipped = ", ".join(f"{reason}={n}" for reason, n in report.skipped.items())
                typer.echo(f"  skipped: {skipped}")


@app.command()
def schema(dataset: str, config: ConfigOption = None) -> None:
    """Print the schema summary the agent sees for a dataset."""
    with _expected_errors():
        cfg = load_config(config)
        with _open_database(cfg, dataset) as database:
            typer.echo(database.schema_summary(), nl=False)


@app.command()
def sql(dataset: str, query: str, config: ConfigOption = None) -> None:
    """Run a read-only query against a dataset and print the result table."""
    with _expected_errors():
        cfg = load_config(config)
        with _open_database(cfg, dataset) as database:
            result = database.run_sql(query)
    if result.error is not None:
        _fail(result.error)
    typer.echo(_format_table(result.columns, result.rows))
    note = " (truncated)" if result.truncated else ""
    typer.echo(f"({len(result.rows)} rows{note}, {result.elapsed_ms:.1f} ms)")


@app.command("validate-tasks")
def validate_tasks_command(
    write_hashes: Annotated[
        bool,
        typer.Option(
            "--write-hashes",
            help="Fill gold_result_hash for tasks that have none. Check the results by hand first.",
        ),
    ] = False,
    config: ConfigOption = None,
) -> None:
    """Run every gold query, check hashes and splits. Exits 1 if anything is wrong."""
    with _expected_errors():
        cfg = load_config(config)
        tasks = load_tasks(cfg.paths.tasks_file)
        max_rows, timeout_s = cfg.agent.max_result_rows, cfg.agent.query_timeout_s
        if write_hashes:
            hashes = compute_missing_hashes(
                tasks, cfg.paths.db_dir, max_rows=max_rows, timeout_s=timeout_s
            )
            if hashes:
                tasks = [
                    t.model_copy(update={"gold_result_hash": hashes[t.task_id]})
                    if t.task_id in hashes
                    else t
                    for t in tasks
                ]
                save_tasks(cfg.paths.tasks_file, tasks)
            typer.echo(f"wrote {len(hashes)} hashes: {', '.join(hashes) or '-'}")
        issues = validate_tasks(tasks, cfg.paths.db_dir, max_rows=max_rows, timeout_s=timeout_s)
        issues += validate_splits(load_splits(cfg.paths.splits_file), tasks)
    for issue in issues:
        typer.echo(f"{issue.task_id or '-'}: {issue.kind}: {issue.message}")
    if issues:
        typer.echo(f"{len(issues)} issue(s) found", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"OK: {len(tasks)} tasks valid")


@app.command("list-memory")
def list_memory(
    version: Annotated[int | None, typer.Option("--version", help="Store version.")] = None,
    config: ConfigOption = None,
) -> None:
    """List the memory items active in a store version (default: the current one)."""
    with _expected_errors():
        cfg = load_config(config)
        if not cfg.paths.store_path.is_file():
            typer.echo("store version 0 (empty; no store file yet)")
            return
        with MemoryStore(cfg.paths.store_path) as store:
            resolved = store.current_version() if version is None else version
            versions = store.item_versions(resolved)
            items = store.list_items(resolved)
    typer.echo(f"store version {resolved}: {len(items)} item(s)")
    for item in items:
        typer.echo(f"  {item.id}  v{versions[item.id]}  {item.kind}  {item.bucket}  {item.title}")


@app.command()
def rollback(
    version: int,
    reason: Annotated[str, typer.Option("--reason", help="Why you are rolling back.")],
    config: ConfigOption = None,
) -> None:
    """Restore an earlier memory version by creating a new version that copies it."""
    with _expected_errors():
        cfg = load_config(config)
        if not cfg.paths.store_path.is_file():
            _fail(f"no store file at {cfg.paths.store_path}")
        with MemoryStore(cfg.paths.store_path) as store:
            new_version = store.rollback(version, reason)
    typer.echo(f"rolled back to version {version}; new current version is {new_version}")


@app.command()
def run(
    batch: Annotated[str, typer.Option("--batch", help="Name for this set of runs.")],
    mode: Annotated[RunMode, typer.Option("--mode", help="Evaluation mode.")] = RunMode.baseline,
    split: Annotated[SplitOption, typer.Option("--split", help="Which split to run.")] = (
        SplitOption.all
    ),
    task: Annotated[str | None, typer.Option("--task", help="Run only this task id.")] = None,
    limit: Annotated[int | None, typer.Option("--limit", help="Run only the first N.")] = None,
    resume: Annotated[
        bool, typer.Option("--resume", help="Skip tasks already finished in this batch.")
    ] = False,
    config: ConfigOption = None,
) -> None:
    """Run the agent on tasks and store every run. Prints one line per task."""
    with _expected_errors():
        cfg = load_config(config)
        tasks = load_tasks(cfg.paths.tasks_file)
        splits = load_splits(cfg.paths.splits_file)
        chosen = select_tasks(tasks, splits, split.value, task_id=task, limit=limit)
        split_name = split_of(splits)

        def progress(position: int, total: int, item: Task, result: RunResult | None) -> None:
            label = f"[{position:>{len(str(total))}}/{total}] {item.task_id:<22}"
            detail = f"{split_name[item.task_id]:<10} {item.tier:<6}"
            if result is None:
                typer.echo(f"{label} {detail} skipped (already finished in this batch)")
                return
            typer.echo(
                f"{label} {detail} {result.outcome:<16} steps={result.steps:<2} "
                f"tokens={result.prompt_tokens + result.completion_tokens:<6} "
                f"{result.wall_s:.1f}s"
            )

        with TraceStore(cfg.paths.store_path) as store:
            runtime = AgentRuntime(
                make_client("actor", cfg), cfg, store, mode=mode.value, batch=batch
            )
            try:
                results = run_batch(
                    runtime, store, chosen, batch, resume=resume, on_result=progress
                )
            except RuntimeError as exc:
                _fail(str(exc))
    passed = sum(1 for r in results if r.passed)
    typer.echo(
        f"batch {batch}: ran {len(results)}, skipped {len(chosen) - len(results)}, "
        f"passed {passed}/{len(results)}"
    )


@app.command()
def report(
    batch: Annotated[str, typer.Option("--batch", help="Batch name.")],
    config: ConfigOption = None,
) -> None:
    """Summarize a batch: pass rates, outcomes, steps, tokens and time."""
    with _expected_errors():
        cfg = load_config(config)
        if not cfg.paths.store_path.is_file():
            _fail(f"no store file at {cfg.paths.store_path}")
        with TraceStore(cfg.paths.store_path) as store:
            runs = store.list_runs(batch=batch)
        text = format_report(
            batch, runs, load_tasks(cfg.paths.tasks_file), load_splits(cfg.paths.splits_file)
        )
    typer.echo(text)


@app.command("export-dashboard")
def export_dashboard_command(
    out: Annotated[
        Path,
        typer.Option("--out", help="Folder for index.json and runs/ (relative to the project)."),
    ] = Path("web/public/data"),
    batches: Annotated[
        list[str] | None,
        typer.Option("--batches", help="Only this batch (repeat for several). Default: all."),
    ] = None,
    config: ConfigOption = None,
) -> None:
    """Write a read-only JSON snapshot of the runs for the static web dashboard."""
    with _expected_errors():
        cfg = load_config(config)
        target = out if out.is_absolute() else PROJECT_ROOT / out
        report = export_dashboard(cfg, target, batches=batches or None)
    typer.echo(f"exported {report.runs} runs from {report.batches} batch(es) to {report.out_dir}")
    typer.echo(
        f"index.json {report.index_bytes / 1024:.0f} KB, "
        f"run files {report.run_bytes / 1024:.0f} KB, "
        f"total {report.total_bytes / 1024:.0f} KB"
    )
    if report.observation_cap is not None:
        typer.echo(
            f"over 5 MB: observations were cut to {report.observation_cap} characters",
            err=True,
        )


@app.command("show-trace")
def show_trace(run_id: str, config: ConfigOption = None) -> None:
    """Print a run and all of its steps."""
    with _expected_errors():
        cfg = load_config(config)
        if not cfg.paths.store_path.is_file():
            _fail(f"no store file at {cfg.paths.store_path}")
        with TraceStore(cfg.paths.store_path) as store:
            run = store.get_run(run_id)
    typer.echo(
        f"{run.run_id}  task={run.task_id}  mode={run.mode}  memory_version={run.memory_version}"
    )
    typer.echo(f"actor={run.actor_model}  reflector={run.reflector_model}")
    typer.echo(
        f"batch={run.batch or '-'}  prompt_version={run.prompt_version or '-'}  "
        f"outcome={run.outcome or '-'}"
    )
    typer.echo(f"retrieved: {', '.join(run.retrieved_item_ids) or '-'}")
    typer.echo(f"started: {run.started_at}  finished: {run.finished_at or '-'}")
    if run.passed is None:
        typer.echo("verdict: not finished")
    else:
        typer.echo(
            f"verdict: {'PASS' if run.passed else 'FAIL'}  "
            f"precision={run.precision:.3f}  recall={run.recall:.3f}  f1={run.f1:.3f}"
        )
    for step in run.steps:
        typer.echo(
            f"\n--- step {step.index}  tool={step.tool}  {step.latency_ms:.0f} ms  "
            f"tokens={step.prompt_tokens}/{step.completion_tokens}"
        )
        typer.echo(f"thought: {step.thought}")
        typer.echo(f"args: {step.args}")
        typer.echo(f"observation: {step.observation}")
