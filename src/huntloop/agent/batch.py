"""Run a batch of tasks and summarize it (PRD I1, 9.1, 9.2).

A batch is a named set of runs. ``select_tasks`` picks tasks from the fixed splits,
``run_batch`` runs them one by one (and can resume an interrupted batch), and ``format_report``
turns the stored runs into the numbers the evaluation protocol needs.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from typing import Literal

from huntloop.agent.runtime import OUTCOMES, AgentRuntime, RunResult, duration_s
from huntloop.tasks.models import Splits, Task
from huntloop.traces.store import RunRecord, TraceStore

SplitChoice = Literal["learning", "regression", "test", "all"]
TIERS = ("easy", "medium", "hard")
SPLIT_NAMES = ("learning", "regression", "test")
RETRIED_OUTCOME = "llm_error"  # an infrastructure failure, retried on --resume


def split_of(splits: Splits) -> dict[str, str]:
    """Map each task id to the name of its split.

    Args:
        splits: The split lists.

    Returns:
        ``{task_id: split_name}``.
    """
    return {tid: name for name in SPLIT_NAMES for tid in getattr(splits, name)}


def select_tasks(
    tasks: Sequence[Task],
    splits: Splits,
    split: SplitChoice,
    *,
    task_id: str | None = None,
    limit: int | None = None,
) -> list[Task]:
    """Choose the tasks of a run.

    Args:
        tasks: Every task.
        splits: The split lists.
        split: One split name, or ``all``. A named split keeps the order of its list in
            ``splits.json`` (the learning stream order matters); ``all`` follows the learning,
            regression, test order.
        task_id: Only this task (it must be in the chosen split).
        limit: Keep only the first N of the selection.

    Returns:
        The selected tasks in run order.

    Raises:
        ValueError: If ``task_id`` is unknown or not in the chosen split, or ``limit`` < 1.
    """
    by_id = {t.task_id: t for t in tasks}
    names = SPLIT_NAMES if split == "all" else (split,)
    ids = [tid for name in names for tid in getattr(splits, name)]
    if task_id is not None:
        if task_id not in by_id:
            msg = f"Unknown task: {task_id}"
            raise ValueError(msg)
        if task_id not in ids:
            msg = f"Task {task_id} is not in split '{split}'"
            raise ValueError(msg)
        ids = [task_id]
    if limit is not None:
        if limit < 1:
            msg = "--limit must be at least 1"
            raise ValueError(msg)
        ids = ids[:limit]
    return [by_id[tid] for tid in ids]


def finished_task_ids(store: TraceStore, batch: str) -> set[str]:
    """Task ids that already have a finished run in a batch.

    A run that ended in ``llm_error`` does not count: the model server failed, the agent did not,
    so ``--resume`` tries that task again.

    Args:
        store: The trace store.
        batch: Batch name.

    Returns:
        The task ids to skip when resuming.
    """
    return {
        run.task_id
        for run in store.list_runs(batch=batch)
        if run.outcome is not None and run.outcome != RETRIED_OUTCOME
    }


def run_batch(
    runtime: AgentRuntime,
    store: TraceStore,
    tasks: Sequence[Task],
    batch: str,
    *,
    resume: bool = False,
    on_result: Callable[[int, int, Task, RunResult | None], None] | None = None,
) -> list[RunResult]:
    """Run tasks one after another.

    Args:
        runtime: The agent runtime (it already knows the batch name).
        store: The trace store, used to find finished tasks when resuming.
        tasks: Tasks to run, in order.
        batch: Batch name.
        resume: Skip tasks already finished in this batch.
        on_result: Called after each task as ``(position, total, task, result)``; ``result`` is
            None for a skipped task.

    Returns:
        The results of the tasks that ran (skipped ones are left out).
    """
    skip = finished_task_ids(store, batch) if resume else set()
    results: list[RunResult] = []
    for position, task in enumerate(tasks, start=1):
        if task.task_id in skip:
            if on_result is not None:
                on_result(position, len(tasks), task, None)
            continue
        result = runtime.run(task)
        results.append(result)
        if on_result is not None:
            on_result(position, len(tasks), task, result)
    return results


def latest_finished(runs: Sequence[RunRecord]) -> list[RunRecord]:
    """Keep the latest finished run of each task (runs are oldest first)."""
    latest: dict[str, RunRecord] = {}
    for run in runs:
        if run.outcome is not None:
            latest[run.task_id] = run
    return list(latest.values())


def _rate(runs: Sequence[RunRecord]) -> str:
    """Format ``passed/total = percent`` for a group of runs."""
    passed = sum(1 for r in runs if r.passed)
    return f"{passed}/{len(runs)} = {100 * passed / len(runs):.1f}%"


def _duration(seconds: float) -> str:
    """Format seconds as ``1h 02m 03s``-style text."""
    whole = round(seconds)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    return f"{minutes}m {secs:02d}s" if minutes else f"{secs}s"


def format_report(
    batch: str,
    runs: Sequence[RunRecord],
    tasks: Sequence[Task],
    splits: Splits,
) -> str:
    """Summarize a batch.

    Args:
        batch: Batch name, for the title.
        runs: The batch's runs, oldest first. Only the latest finished run of each task counts.
        tasks: Every task (for tier and dataset).
        splits: The split lists.

    Returns:
        A text report: pass rate overall and per split, tier and dataset; outcome counts; mean
        steps, tokens and time per task; total wall time.

    Raises:
        ValueError: If the batch has no finished run.
    """
    finished = latest_finished(runs)
    if not finished:
        msg = f"No finished runs in batch '{batch}'"
        raise ValueError(msg)
    by_task = {t.task_id: t for t in tasks}
    split_name = split_of(splits)
    versions = sorted({r.prompt_version for r in finished})
    models = sorted({r.actor_model for r in finished})

    lines = [
        f"Batch {batch}: {len(finished)} tasks finished (of {len(runs)} runs recorded)",
        f"actor: {', '.join(models)}   prompt version: {', '.join(versions)}",
        "",
        f"Pass rate overall: {_rate(finished)}",
    ]

    def section(title: str, keys: Sequence[str], key_of: Callable[[RunRecord], str]) -> None:
        lines.append("")
        lines.append(f"Pass rate by {title}:")
        for key in keys:
            group = [r for r in finished if key_of(r) == key]
            if group:
                lines.append(f"  {key:<42} {_rate(group)}")

    section("split", SPLIT_NAMES, lambda r: split_name.get(r.task_id, "?"))
    section("tier", TIERS, lambda r: by_task[r.task_id].tier)
    datasets = sorted({by_task[r.task_id].dataset for r in finished})
    section("dataset", datasets, lambda r: by_task[r.task_id].dataset)

    counts = Counter(r.outcome for r in finished)
    lines += ["", "Outcomes:"]
    lines += [f"  {name:<18} {counts.get(name, 0)}" for name in OUTCOMES]

    n = len(finished)
    steps = sum(len(r.steps) for r in finished) / n
    prompt = sum(s.prompt_tokens for r in finished for s in r.steps) / n
    completion = sum(s.completion_tokens for r in finished for s in r.steps) / n
    llm_s = sum(s.latency_ms for r in finished for s in r.steps) / n / 1000
    wall = [duration_s(r.started_at, r.finished_at) for r in finished]
    lines += [
        "",
        "Mean per task:",
        f"  steps              {steps:.1f}",
        f"  tokens             {prompt + completion:.0f}  (prompt {prompt:.0f}, "
        f"completion {completion:.0f})",
        f"  model time         {llm_s:.1f} s",
        f"  wall time          {sum(wall) / n:.1f} s",
        "",
        f"Total wall time: {_duration(sum(wall))}",
    ]
    return "\n".join(lines)
