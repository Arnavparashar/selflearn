"""SQLite store for runs and their steps (PRD O1, O2, O3).

Every run records the task, the models, the memory store version it used, the memory items that
were retrieved, each step, the final answer and the verdict. Traces are queryable with any SQLite
viewer and can be exported as JSON lines.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Literal, Self

from pydantic import BaseModel

from huntloop.verify import VerificationResult

Mode = Literal["baseline", "learn", "frozen", "gate"]

MAX_OBSERVATION_CHARS = 4000
TRUNCATION_MARKER = "\n...[truncated]"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    actor_model TEXT NOT NULL,
    reflector_model TEXT NOT NULL,
    memory_version INTEGER NOT NULL,
    retrieved_item_ids TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    answer_rows TEXT,
    passed INTEGER,
    precision REAL,
    recall REAL,
    f1 REAL,
    batch TEXT NOT NULL DEFAULT '',
    prompt_version TEXT NOT NULL DEFAULT '',
    outcome TEXT
);
CREATE TABLE IF NOT EXISTS steps (
    run_id TEXT NOT NULL REFERENCES runs (run_id),
    step_index INTEGER NOT NULL,
    thought TEXT NOT NULL,
    tool TEXT NOT NULL,
    args TEXT NOT NULL,
    observation TEXT NOT NULL,
    latency_ms REAL NOT NULL,
    prompt_tokens INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    PRIMARY KEY (run_id, step_index)
);
CREATE INDEX IF NOT EXISTS idx_runs_task ON runs (task_id);
"""

# Columns added after the first schema; a store file made earlier gets them on open.
_ADDED_RUN_COLUMNS = {
    "batch": "TEXT NOT NULL DEFAULT ''",
    "prompt_version": "TEXT NOT NULL DEFAULT ''",
    "outcome": "TEXT",
}


class StepRecord(BaseModel):
    """One agent step: a thought, a tool call and what came back."""

    index: int
    thought: str
    tool: str
    args: dict[str, object]
    observation: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int


class RunRecord(BaseModel):
    """A run with its steps and verdict."""

    run_id: str
    task_id: str
    mode: Mode
    actor_model: str
    reflector_model: str
    memory_version: int
    retrieved_item_ids: list[str]
    started_at: str
    finished_at: str | None = None
    answer_rows: list[list[object]] | None = None
    passed: bool | None = None
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    batch: str = ""
    prompt_version: str = ""
    outcome: str | None = None
    steps: list[StepRecord] = []


def _json_default(value: object) -> str:
    """Encode bytes cells as hex when serializing result rows."""
    if isinstance(value, bytes):
        return value.hex()
    msg = f"Cannot serialize {type(value).__name__}"
    raise TypeError(msg)


def _now() -> str:
    """Return the current UTC time as ISO 8601 text."""
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class TraceStore:
    """Read and write run traces."""

    def __init__(self, path: Path) -> None:
        """Open (and create if needed) the store.

        Args:
            path: SQLite file; parent folders are created.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(path)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA foreign_keys = ON")
        self._con.executescript(_SCHEMA)
        have = {row["name"] for row in self._con.execute("PRAGMA table_info(runs)")}
        with self._con:
            for column, definition in _ADDED_RUN_COLUMNS.items():
                if column not in have:
                    self._con.execute(f"ALTER TABLE runs ADD COLUMN {column} {definition}")

    def __enter__(self) -> Self:
        """Enter the context manager."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Close the connection."""
        self.close()

    def close(self) -> None:
        """Close the connection."""
        self._con.close()

    def _require_run(self, run_id: str) -> None:
        """Raise ``ValueError`` unless the run exists."""
        found = self._con.execute("SELECT 1 FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if found is None:
            msg = f"Unknown run: {run_id}"
            raise ValueError(msg)

    def start_run(
        self,
        task_id: str,
        mode: Mode,
        actor_model: str,
        reflector_model: str,
        memory_version: int,
        retrieved_item_ids: Sequence[str],
        *,
        batch: str = "",
        prompt_version: str = "",
    ) -> str:
        """Record the start of a run.

        Args:
            task_id: The task being attempted.
            mode: Evaluation mode.
            actor_model: Model id of the acting model.
            reflector_model: Model id of the reflector model.
            memory_version: Memory store version in use.
            retrieved_item_ids: Ids of the memory items put in the prompt.
            batch: Name of the batch of runs this belongs to.
            prompt_version: Version of the system prompt the agent used.

        Returns:
            The new run id (``run_`` plus 12 hex characters).
        """
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        with self._con:
            self._con.execute(
                "INSERT INTO runs (run_id, task_id, mode, actor_model, reflector_model, "
                "memory_version, retrieved_item_ids, started_at, batch, prompt_version) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    task_id,
                    mode,
                    actor_model,
                    reflector_model,
                    memory_version,
                    json.dumps(list(retrieved_item_ids)),
                    _now(),
                    batch,
                    prompt_version,
                ),
            )
        return run_id

    def add_step(self, run_id: str, step: StepRecord) -> None:
        """Append a step to a run.

        The observation is cut to 4,000 characters, ending in a marker, if it is longer.

        Args:
            run_id: An existing run.
            step: The step to store.

        Raises:
            ValueError: If the run does not exist.
        """
        self._require_run(run_id)
        observation = step.observation
        if len(observation) > MAX_OBSERVATION_CHARS:
            keep = MAX_OBSERVATION_CHARS - len(TRUNCATION_MARKER)
            observation = observation[:keep] + TRUNCATION_MARKER
        with self._con:
            self._con.execute(
                "INSERT INTO steps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    step.index,
                    step.thought,
                    step.tool,
                    json.dumps(step.args, default=_json_default),
                    observation,
                    step.latency_ms,
                    step.prompt_tokens,
                    step.completion_tokens,
                ),
            )

    def finish_run(
        self,
        run_id: str,
        answer_rows: Sequence[Sequence[object]],
        verification: VerificationResult,
        *,
        outcome: str | None = None,
    ) -> None:
        """Store the final answer and verdict.

        Args:
            run_id: An existing run.
            answer_rows: Rows the agent submitted (empty if it never submitted a result).
            verification: The verifier's verdict and scores.
            outcome: How the run ended (for example ``passed`` or ``step_limit``).

        Raises:
            ValueError: If the run does not exist.
        """
        self._require_run(run_id)
        with self._con:
            self._con.execute(
                "UPDATE runs SET finished_at = ?, answer_rows = ?, passed = ?, precision = ?, "
                "recall = ?, f1 = ?, outcome = ? WHERE run_id = ?",
                (
                    _now(),
                    json.dumps([list(row) for row in answer_rows], default=_json_default),
                    int(verification.passed),
                    verification.precision,
                    verification.recall,
                    verification.f1,
                    outcome,
                    run_id,
                ),
            )

    def _load_run(self, row: sqlite3.Row) -> RunRecord:
        """Build a ``RunRecord`` (with steps in order) from a ``runs`` row."""
        steps = self._con.execute(
            "SELECT step_index, thought, tool, args, observation, latency_ms, prompt_tokens, "
            "completion_tokens FROM steps WHERE run_id = ? ORDER BY step_index",
            (row["run_id"],),
        ).fetchall()
        return RunRecord(
            run_id=row["run_id"],
            task_id=row["task_id"],
            mode=row["mode"],
            actor_model=row["actor_model"],
            reflector_model=row["reflector_model"],
            memory_version=row["memory_version"],
            retrieved_item_ids=json.loads(row["retrieved_item_ids"]),
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            answer_rows=json.loads(row["answer_rows"]) if row["answer_rows"] is not None else None,
            passed=None if row["passed"] is None else bool(row["passed"]),
            precision=row["precision"],
            recall=row["recall"],
            f1=row["f1"],
            batch=row["batch"],
            prompt_version=row["prompt_version"],
            outcome=row["outcome"],
            steps=[
                StepRecord(
                    index=s["step_index"],
                    thought=s["thought"],
                    tool=s["tool"],
                    args=json.loads(s["args"]),
                    observation=s["observation"],
                    latency_ms=s["latency_ms"],
                    prompt_tokens=s["prompt_tokens"],
                    completion_tokens=s["completion_tokens"],
                )
                for s in steps
            ],
        )

    def get_run(self, run_id: str) -> RunRecord:
        """Load one run with its steps in order.

        Args:
            run_id: The run id.

        Returns:
            The run record.

        Raises:
            ValueError: If the run does not exist.
        """
        self._require_run(run_id)
        row = self._con.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return self._load_run(row)

    def list_runs(
        self,
        *,
        task_id: str | None = None,
        mode: Mode | None = None,
        memory_version: int | None = None,
        batch: str | None = None,
    ) -> list[RunRecord]:
        """List runs, oldest first.

        Args:
            task_id: Only runs of this task.
            mode: Only runs in this mode.
            memory_version: Only runs that used this memory store version.
            batch: Only runs in this batch.

        Returns:
            Matching runs with their steps.
        """
        clauses, params = [], []
        for column, value in (
            ("task_id", task_id),
            ("mode", mode),
            ("memory_version", memory_version),
            ("batch", batch),
        ):
            if value is not None:
                clauses.append(f"{column} = ?")
                params.append(value)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._con.execute(
            f"SELECT * FROM runs{where} ORDER BY rowid",  # noqa: S608 - columns are constants
            params,
        ).fetchall()
        return [self._load_run(row) for row in rows]

    def export_jsonl(self, path: Path) -> int:
        """Write every run, with its steps, as one JSON object per line.

        Args:
            path: Destination file; parent folders are created.

        Returns:
            The number of runs written.
        """
        runs = self.list_runs()
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(run.model_dump(), ensure_ascii=False) for run in runs]
        path.write_text("".join(line + "\n" for line in lines), encoding="utf-8", newline="\n")
        return len(runs)
