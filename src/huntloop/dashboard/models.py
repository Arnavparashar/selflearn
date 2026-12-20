"""Pydantic models of the dashboard snapshot (``index.json`` and ``runs/<run_id>.json``).

The web app mirrors these in zod (``web/src/schema/snapshot.ts``). Change ``SCHEMA_VERSION``
whenever a field is added, removed or renamed, in both places.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

SCHEMA_VERSION = 1

Row = list[object]


class _Strict(BaseModel):
    """Base model that rejects unknown keys."""

    model_config = ConfigDict(extra="forbid")


class StageSnapshot(_Strict):
    """One stage of the harness (runtime and improvement loop)."""

    id: str
    name: str
    status: Literal["built", "planned"]
    milestone: str | None
    component: str
    description: str
    module: str | None


class DatasetSnapshot(_Strict):
    """One log dataset: its ATT&CK tactic, size and time span."""

    id: str
    tactic_id: str
    tactic_name: str
    tables: dict[str, int]
    span_start: str | None
    span_end: str | None


class TaskSnapshot(_Strict):
    """One hunting task with its split."""

    task_id: str
    dataset: str
    tactic: str
    tier: Literal["easy", "medium", "hard"]
    split: Literal["learning", "regression", "test"]
    question: str
    gold_sql: str
    ordered: bool


class BatchSnapshot(_Strict):
    """Summary of one batch. Only the latest finished run of each task counts."""

    name: str
    mode: str
    actor_models: list[str]
    prompt_versions: list[str]
    started_at: str
    finished_at: str
    runs_recorded: int
    tasks_finished: int
    passed: int
    pass_rate: float
    outcomes: dict[str, int]
    mean_steps: float
    mean_prompt_tokens: float
    mean_completion_tokens: float
    mean_latency_ms: float
    wall_s: float
    input_fingerprint: str


class RunSummary(_Strict):
    """One finished run, without its steps."""

    run_id: str
    batch: str
    task_id: str
    dataset: str
    tier: Literal["easy", "medium", "hard"]
    split: Literal["learning", "regression", "test"]
    tactic: str
    mode: str
    outcome: str
    passed: bool
    steps: int
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    wall_s: float
    precision: float
    recall: float
    f1: float
    started_at: str
    actor_model: str
    prompt_version: str
    memory_version: int
    is_latest: bool


class StepSnapshot(_Strict):
    """One agent step."""

    index: int
    thought: str
    tool: str
    args: dict[str, object]
    observation: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int


class Verification(_Strict):
    """The verifier's verdict."""

    passed: bool
    precision: float
    recall: float
    f1: float


class RunDetail(RunSummary):
    """A run with every step and the result tables."""

    steps_detail: list[StepSnapshot]
    submitted_sql: str | None
    submitted_columns: list[str] | None
    submitted_rows: list[Row] | None
    submitted_row_status: list[Literal["matched", "extra"]] | None
    gold_columns: list[str]
    gold_rows: list[Row]
    gold_row_status: list[Literal["matched", "missing"]]
    verification: Verification


class MemoryVersionSnapshot(_Strict):
    """One memory store version."""

    store_version: int
    created_at: str
    reason: str
    item_count: int


class MemoryItemSnapshot(_Strict):
    """One memory item active in the current store version."""

    id: str
    kind: str
    title: str
    description: str
    content: str
    bucket: str
    attack_tactics: list[str]
    source_traces: list[str]


class MemorySnapshot(_Strict):
    """The memory store, present only when it has versions."""

    current_version: int
    versions: list[MemoryVersionSnapshot]
    items: list[MemoryItemSnapshot]


class ModelIds(_Strict):
    """Model ids from the config."""

    actor: str
    reflector: str


class IndexSnapshot(_Strict):
    """Everything the list and summary views need."""

    schema_version: int
    generated_at: str
    huntloop_version: str
    prompt_versions: list[str]
    models: ModelIds
    datasets: list[DatasetSnapshot]
    tasks: list[TaskSnapshot]
    batches: list[BatchSnapshot]
    runs: list[RunSummary]
    harness: list[StageSnapshot]
    memory: MemorySnapshot | None = None
