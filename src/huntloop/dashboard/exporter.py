"""Export a read-only JSON snapshot of the stores for the static web dashboard (PRD I3, I4).

The exporter only reads: the trace store, the memory store (if it has versions), the task files
and the per-dataset log databases. It writes ``index.json`` and one ``runs/<run_id>.json`` per
run into an output folder. Output is deterministic: sorted keys, stable ordering, and the only
export-time value is ``generated_at``.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel

from huntloop import __version__
from huntloop.agent.batch import latest_finished, split_of
from huntloop.config import Config
from huntloop.dashboard.models import (
    SCHEMA_VERSION,
    BatchSnapshot,
    DatasetSnapshot,
    IndexSnapshot,
    MemoryItemSnapshot,
    MemorySnapshot,
    MemoryVersionSnapshot,
    ModelIds,
    RunDetail,
    RunSummary,
    StageSnapshot,
    StepSnapshot,
    TaskSnapshot,
    Verification,
)
from huntloop.data.download import load_manifest
from huntloop.memory.store import MemoryStore
from huntloop.tasks.models import Splits, Task, load_splits, load_tasks
from huntloop.tools.sql import ReadOnlyDatabase
from huntloop.traces.store import RunRecord, TraceStore
from huntloop.verify import normalize_rows

SIZE_LIMIT_BYTES = 5_000_000
CAPPED_OBSERVATION_CHARS = 500
MAX_TABLE_ROWS = 200
SUBMIT_TOOL = "submit_answer"

TACTIC_NAMES = {
    "TA0001": "Initial Access",
    "TA0002": "Execution",
    "TA0003": "Persistence",
    "TA0004": "Privilege Escalation",
    "TA0005": "Defense Evasion",
    "TA0006": "Credential Access",
    "TA0007": "Discovery",
    "TA0008": "Lateral Movement",
    "TA0009": "Collection",
    "TA0010": "Exfiltration",
    "TA0011": "Command and Control",
    "TA0040": "Impact",
}

# The stages of the harness, in the order the dashboard draws them. Keep this in step with
# docs/architecture.md, section 10.
HARNESS: tuple[StageSnapshot, ...] = (
    StageSnapshot(
        id="retrieve",
        name="Retrieve memory",
        status="built",
        milestone=None,
        component="C12",
        description=(
            "Finds memory items for a task by keyword (SQLite FTS5) and renders them into the "
            "prompt within a token budget. Built and tested, but the run command does not call "
            "it yet, so baseline runs carry an empty memory section."
        ),
        module="huntloop.memory.store.MemoryStore.search",
    ),
    StageSnapshot(
        id="hunt",
        name="Hunt (ReAct)",
        status="built",
        milestone=None,
        component="C3, C4",
        description=(
            "The agent calls one read-only SQL tool per step (list_tables, describe_table, "
            "sample_rows, run_sql) and ends by submitting one SELECT. Each run ends in exactly "
            "one outcome."
        ),
        module="huntloop.agent.runtime.AgentRuntime",
    ),
    StageSnapshot(
        id="verify",
        name="Verify",
        status="built",
        milestone=None,
        component="C5",
        description=(
            "Runs the submitted SELECT read-only and compares its rows with the gold rows as "
            "multisets. Column names are ignored; the model never sees the gold SQL."
        ),
        module="huntloop.verify.verify",
    ),
    StageSnapshot(
        id="diagnose",
        name="Diagnose",
        status="planned",
        milestone="M3",
        component="C7",
        description=(
            "Finds the first step where a failed run diverges from a reference: a passing "
            "attempt on the same task, or the gold SQL broken into steps."
        ),
        module=None,
    ),
    StageSnapshot(
        id="cluster",
        name="Cluster",
        status="planned",
        milestone="M3",
        component="C8",
        description=(
            "Labels each failure tool_usage, reasoning, planning or one_off and groups them. "
            "An update is only proposed when a bucket has at least three similar failures."
        ),
        module=None,
    ),
    StageSnapshot(
        id="reflect",
        name="Reflect",
        status="planned",
        milestone="M3",
        component="C9",
        description=(
            "A stronger model proposes one memory item or skill from a failure cluster, linked "
            "to the traces it came from."
        ),
        module=None,
    ),
    StageSnapshot(
        id="gate1",
        name="Gate 1 · quality",
        status="built",
        milestone=None,
        component="C10",
        description=(
            "Checks a candidate's size, near-duplicates, task-specific literals and gold-SQL "
            "leaks. Built and tested; no loop calls it yet."
        ),
        module="huntloop.gates.quality.check_quality",
    ),
    StageSnapshot(
        id="gate2",
        name="Gate 2 · regression",
        status="planned",
        milestone="M4",
        component="C11",
        description=(
            "Re-runs the regression set and the target cluster with the candidate applied. "
            "Accepts only if no regression-set pass is lost and the target gains at least one."
        ),
        module=None,
    ),
    StageSnapshot(
        id="memory",
        name="Memory store",
        status="built",
        milestone=None,
        component="C12",
        description=(
            "Versioned lessons and skills. Every update is a new store version; a rollback "
            "copies an earlier version, and nothing is ever deleted."
        ),
        module="huntloop.memory.store.MemoryStore",
    ),
)


@dataclass(frozen=True)
class ExportReport:
    """What an export wrote."""

    out_dir: Path
    batches: int
    runs: int
    index_bytes: int
    run_bytes: int
    observation_cap: int | None

    @property
    def total_bytes(self) -> int:
        """Size of every file written."""
        return self.index_bytes + self.run_bytes


@dataclass
class _Gold:
    """A task's gold result, as the dashboard shows it."""

    columns: list[str]
    rows: list[list[object]]


def _jsonable(value: object) -> object:
    """Make a SQLite value JSON-safe (bytes become hex)."""
    return value.hex() if isinstance(value, bytes) else value


def _dump(model: BaseModel, *, drop_none_keys: tuple[str, ...] = ()) -> bytes:
    """Serialize a model as sorted-key JSON with a trailing newline."""
    data = model.model_dump(mode="json")
    for key in drop_none_keys:
        if data.get(key) is None:
            data.pop(key, None)
    text = json.dumps(data, sort_keys=True, indent=1, ensure_ascii=False)
    return (text + "\n").encode("utf-8")


def _gold_status(submitted: list[list[object]] | None, gold: list[list[object]]) -> list[str]:
    """Mark each gold row matched (a submitted row consumed it) or missing."""
    available = Counter(normalize_rows(submitted or []))
    status = []
    for row in normalize_rows(gold):
        if available[row] > 0:
            available[row] -= 1
            status.append("matched")
        else:
            status.append("missing")
    return status


def _submitted_status(
    submitted: list[list[object]] | None, gold: list[list[object]]
) -> list[str] | None:
    """Mark each submitted row matched (it consumed a gold row) or extra."""
    if submitted is None:
        return None
    available = Counter(normalize_rows(gold))
    status = []
    for row in normalize_rows(submitted):
        if available[row] > 0:
            available[row] -= 1
            status.append("matched")
        else:
            status.append("extra")
    return status


def _dataset_snapshots(cfg: Config) -> list[DatasetSnapshot]:
    """Row counts and time span for every manifest dataset that has a database."""
    manifest = load_manifest(cfg.datasets_manifest)
    out: list[DatasetSnapshot] = []
    for entry in sorted(manifest.datasets, key=lambda e: e.id):
        path = cfg.paths.db_dir / f"{entry.id}.sqlite"
        if not path.is_file():
            continue
        with ReadOnlyDatabase(path, 10, cfg.agent.query_timeout_s) as db:
            tables = {}
            for table in db.list_tables():
                count = db.run_sql(f'SELECT COUNT(*) FROM "{table}"')  # noqa: S608
                tables[table] = int(cast("int", count.rows[0][0])) if count.rows else 0
            span = db.run_sql("SELECT MIN(ts), MAX(ts) FROM raw_events")
        start, end = span.rows[0] if span.rows else (None, None)
        out.append(
            DatasetSnapshot(
                id=entry.id,
                tactic_id=entry.tactic,
                tactic_name=TACTIC_NAMES.get(entry.tactic, entry.tactic),
                tables=dict(sorted(tables.items())),
                span_start=cast("str | None", start),
                span_end=cast("str | None", end),
            )
        )
    return out


def _task_snapshots(tasks: list[Task], splits: Splits) -> list[TaskSnapshot]:
    """Tasks with their split, sorted by id."""
    split_name = split_of(splits)
    return [
        TaskSnapshot(
            task_id=t.task_id,
            dataset=t.dataset,
            tactic=t.attack_tactic,
            tier=t.tier,
            split=cast("Any", split_name[t.task_id]),
            question=t.question,
            gold_sql=t.gold_sql,
            ordered=t.ordered,
        )
        for t in sorted(tasks, key=lambda t: t.task_id)
        if t.task_id in split_name
    ]


def _gold_result(cfg: Config, task: Task) -> _Gold:
    """Run a task's gold SQL read-only and keep up to ``MAX_TABLE_ROWS`` rows."""
    with ReadOnlyDatabase(
        cfg.paths.db_dir / f"{task.dataset}.sqlite", MAX_TABLE_ROWS, cfg.agent.query_timeout_s
    ) as db:
        result = db.run_sql(task.gold_sql)
    return _Gold(
        columns=list(result.columns),
        rows=[[_jsonable(v) for v in row] for row in result.rows],
    )


def _submitted_columns(cfg: Config, task: Task, sql: str) -> list[str] | None:
    """Column names of a submitted query, by running it read-only again (None on error)."""
    with ReadOnlyDatabase(
        cfg.paths.db_dir / f"{task.dataset}.sqlite", 1, cfg.agent.query_timeout_s
    ) as db:
        result = db.run_sql(sql)
    return None if result.error is not None else list(result.columns)


def _submitted_sql(run: RunRecord) -> str | None:
    """The SQL of the run's last ``submit_answer`` step, if it had one."""
    for step in reversed(run.steps):
        sql = step.args.get("sql")
        if step.tool == SUBMIT_TOOL and isinstance(sql, str):
            return sql
    return None


def _summary(run: RunRecord, task: Task, split: str, *, is_latest: bool) -> RunSummary:
    """Build a run's summary row."""
    started = run.started_at
    finished = run.finished_at or started
    wall = (datetime.fromisoformat(finished) - datetime.fromisoformat(started)).total_seconds()
    return RunSummary(
        run_id=run.run_id,
        batch=run.batch,
        task_id=run.task_id,
        dataset=task.dataset,
        tier=task.tier,
        split=cast("Any", split),
        tactic=task.attack_tactic,
        mode=run.mode,
        outcome=run.outcome or "",
        passed=bool(run.passed),
        steps=len(run.steps),
        prompt_tokens=sum(s.prompt_tokens for s in run.steps),
        completion_tokens=sum(s.completion_tokens for s in run.steps),
        latency_ms=round(sum(s.latency_ms for s in run.steps), 1),
        wall_s=round(wall, 1),
        precision=run.precision or 0.0,
        recall=run.recall or 0.0,
        f1=run.f1 or 0.0,
        started_at=started,
        actor_model=run.actor_model,
        prompt_version=run.prompt_version,
        memory_version=run.memory_version,
        is_latest=is_latest,
    )


def _detail(
    cfg: Config,
    summary: RunSummary,
    run: RunRecord,
    task: Task,
    gold: _Gold,
    obs_cap: int | None,
) -> RunDetail:
    """Build a run's full record."""
    steps = []
    for s in run.steps:
        observation = s.observation
        if obs_cap is not None and len(observation) > obs_cap:
            observation = observation[:obs_cap] + "\n...[cut for the dashboard]"
        steps.append(
            StepSnapshot(
                index=s.index,
                thought=s.thought,
                tool=s.tool,
                args=s.args,
                observation=observation,
                latency_ms=round(s.latency_ms, 1),
                prompt_tokens=s.prompt_tokens,
                completion_tokens=s.completion_tokens,
            )
        )
    sql = _submitted_sql(run)
    ran = run.outcome in ("passed", "wrong_result")
    rows = [[_jsonable(v) for v in r] for r in (run.answer_rows or [])] if ran else None
    return RunDetail(
        **summary.model_dump(),
        steps_detail=steps,
        submitted_sql=sql,
        submitted_columns=_submitted_columns(cfg, task, sql) if (sql and ran) else None,
        submitted_rows=rows,
        submitted_row_status=cast("Any", _submitted_status(rows, gold.rows)),
        gold_columns=gold.columns,
        gold_rows=gold.rows,
        gold_row_status=cast("Any", _gold_status(rows, gold.rows)),
        verification=Verification(
            passed=bool(run.passed),
            precision=run.precision or 0.0,
            recall=run.recall or 0.0,
            f1=run.f1 or 0.0,
        ),
    )


def _fingerprint(finished: list[RunRecord]) -> str:
    """Identify a batch's inputs: models, prompt versions and each task's first prompt size.

    Two batches with the same fingerprint ran the same model with the same prompt and the same
    schema text, so differences between them are run-to-run noise.
    """
    sizes = sorted((r.task_id, r.steps[0].prompt_tokens if r.steps else 0) for r in finished)
    payload = [
        sorted({r.actor_model for r in finished}),
        sorted({r.prompt_version for r in finished}),
        sizes,
    ]
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()[:12]


def _batch_snapshot(name: str, runs: list[RunRecord]) -> BatchSnapshot:
    """Summarize one batch from its runs."""
    finished = latest_finished(runs)
    n = len(finished)
    passed = sum(1 for r in finished if r.passed)
    walls = [
        (
            datetime.fromisoformat(r.finished_at or r.started_at)
            - datetime.fromisoformat(r.started_at)
        ).total_seconds()
        for r in finished
    ]
    return BatchSnapshot(
        name=name,
        mode=finished[0].mode,
        actor_models=sorted({r.actor_model for r in finished}),
        prompt_versions=sorted({r.prompt_version for r in finished}),
        started_at=min(r.started_at for r in runs),
        finished_at=max(r.finished_at or r.started_at for r in finished),
        runs_recorded=len(runs),
        tasks_finished=n,
        passed=passed,
        pass_rate=round(passed / n, 4),
        outcomes=dict(sorted(Counter(r.outcome or "" for r in finished).items())),
        mean_steps=round(sum(len(r.steps) for r in finished) / n, 2),
        mean_prompt_tokens=round(sum(s.prompt_tokens for r in finished for s in r.steps) / n, 1),
        mean_completion_tokens=round(
            sum(s.completion_tokens for r in finished for s in r.steps) / n, 1
        ),
        mean_latency_ms=round(sum(s.latency_ms for r in finished for s in r.steps) / n, 1),
        wall_s=round(sum(walls), 1),
        input_fingerprint=_fingerprint(finished),
    )


def _memory_snapshot(store_path: Path) -> MemorySnapshot | None:
    """Read the memory store, or None when it has no versions (or no tables)."""
    if not store_path.is_file():
        return None
    con = sqlite3.connect(store_path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        has_table = con.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'memory_store_versions'"
        ).fetchone()
        if has_table is None:
            return None
        versions = con.execute(
            "SELECT v.store_version, v.created_at, v.reason, "
            "(SELECT COUNT(*) FROM memory_membership m WHERE m.store_version = v.store_version) "
            "FROM memory_store_versions v ORDER BY v.store_version"
        ).fetchall()
    finally:
        con.close()
    if not versions:
        return None
    with MemoryStore(store_path) as store:
        items = store.list_items()
        current = store.current_version()
    return MemorySnapshot(
        current_version=current,
        versions=[
            MemoryVersionSnapshot(store_version=v, created_at=c, reason=r, item_count=n)
            for v, c, r, n in versions
        ],
        items=[
            MemoryItemSnapshot(
                id=i.id,
                kind=i.kind,
                title=i.title,
                description=i.description,
                content=i.content,
                bucket=i.bucket,
                attack_tactics=i.attack_tactics,
                source_traces=i.source_traces,
            )
            for i in items
        ],
    )


def _render(
    cfg: Config, batches: list[str] | None, generated_at: str, obs_cap: int | None
) -> tuple[dict[str, bytes], int, int]:
    """Build every output file in memory.

    Returns:
        ``(files, batch_count, run_count)`` where ``files`` maps relative paths to bytes.

    Raises:
        ValueError: If the trace store is missing or a named batch has no finished run.
    """
    if not cfg.paths.store_path.is_file():
        msg = f"no store file at {cfg.paths.store_path}"
        raise ValueError(msg)
    tasks = load_tasks(cfg.paths.tasks_file)
    splits = load_splits(cfg.paths.splits_file)
    by_id = {t.task_id: t for t in tasks}
    split_name = split_of(splits)

    with TraceStore(cfg.paths.store_path) as store:
        all_runs = [r for r in store.list_runs() if r.batch and r.outcome is not None]
    grouped: dict[str, list[RunRecord]] = {}
    for run in sorted(all_runs, key=lambda r: (r.started_at, r.run_id)):
        grouped.setdefault(run.batch, []).append(run)
    if batches:
        missing = [b for b in batches if b not in grouped]
        if missing:
            msg = f"no finished runs in batch: {', '.join(missing)}"
            raise ValueError(msg)
        grouped = {b: grouped[b] for b in sorted(set(batches))}

    batch_snaps = sorted(
        (_batch_snapshot(name, runs) for name, runs in grouped.items()),
        key=lambda b: (b.started_at, b.name),
    )
    golds: dict[str, _Gold] = {}
    summaries: list[RunSummary] = []
    files: dict[str, bytes] = {}
    for name in [b.name for b in batch_snaps]:
        runs = grouped[name]
        latest_ids = {r.run_id for r in latest_finished(runs)}
        for run in runs:
            task = by_id.get(run.task_id)
            if task is None or run.task_id not in split_name:
                continue
            summary = _summary(
                run, task, split_name[run.task_id], is_latest=run.run_id in latest_ids
            )
            gold = golds.setdefault(task.task_id, _gold_result(cfg, task))
            summaries.append(summary)
            detail = _detail(cfg, summary, run, task, gold, obs_cap)
            files[f"runs/{run.run_id}.json"] = _dump(detail)

    index = IndexSnapshot(
        schema_version=SCHEMA_VERSION,
        generated_at=generated_at,
        huntloop_version=__version__,
        prompt_versions=sorted({s.prompt_version for s in summaries}),
        models=ModelIds(actor=cfg.models.actor.model, reflector=cfg.models.reflector.model),
        datasets=_dataset_snapshots(cfg),
        tasks=_task_snapshots(tasks, splits),
        batches=batch_snaps,
        runs=sorted(summaries, key=lambda s: (s.started_at, s.run_id)),
        harness=list(HARNESS),
        memory=_memory_snapshot(cfg.paths.store_path),
    )
    files["index.json"] = _dump(index, drop_none_keys=("memory",))
    return files, len(batch_snaps), len(summaries)


def export_dashboard(
    cfg: Config,
    out_dir: Path,
    *,
    batches: list[str] | None = None,
    generated_at: str | None = None,
) -> ExportReport:
    """Write the dashboard snapshot.

    If the output would be larger than 5 MB, observations are cut to 500 characters and the
    report says so (``observation_cap``).

    Args:
        cfg: Application configuration (paths, model ids).
        out_dir: Folder to write ``index.json`` and ``runs/`` into. Existing ``runs/run_*.json``
            files are removed first so the folder matches the export.
        batches: Only these batches; all batches when None.
        generated_at: Value for ``generated_at``; the current UTC time when None.

    Returns:
        What was written.

    Raises:
        ValueError: If the trace store is missing or a named batch has no finished run.
    """
    stamp = generated_at or datetime.now(UTC).isoformat(timespec="seconds")
    files, n_batches, n_runs = _render(cfg, batches, stamp, None)
    cap: int | None = None
    if sum(len(b) for b in files.values()) > SIZE_LIMIT_BYTES:
        cap = CAPPED_OBSERVATION_CHARS
        files, n_batches, n_runs = _render(cfg, batches, stamp, cap)

    runs_dir = out_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    for old in runs_dir.glob("run_*.json"):
        old.unlink()
    for rel, data in files.items():
        (out_dir / rel).write_bytes(data)
    index_bytes = len(files["index.json"])
    return ExportReport(
        out_dir=out_dir,
        batches=n_batches,
        runs=n_runs,
        index_bytes=index_bytes,
        run_bytes=sum(len(b) for rel, b in files.items() if rel != "index.json"),
        observation_cap=cap,
    )
