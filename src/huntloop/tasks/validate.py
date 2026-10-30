"""Check that every task's gold SQL runs and matches its stored hash (PRD D3, D4)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from huntloop.tasks.models import Splits, Task
from huntloop.tools.sql import ReadOnlyDatabase, SqlResult
from huntloop.verify import result_hash

IssueKind = Literal[
    "missing_database",
    "sql_error",
    "empty_result",
    "truncated_result",
    "missing_hash",
    "hash_mismatch",
    "duplicate_task_id",
    "split_overlap",
    "unknown_task_id",
    "unassigned_task",
]


class ValidationIssue(BaseModel):
    """One problem found in the task set."""

    task_id: str | None
    kind: IssueKind
    message: str


def _run_gold(task: Task, db_dir: Path, max_rows: int, timeout_s: float) -> SqlResult | str:
    """Run a task's gold SQL.

    Returns:
        The query result, or an error message if the database is missing.
    """
    db_path = db_dir / f"{task.dataset}.sqlite"
    if not db_path.is_file():
        return f"database not found: {db_path}"
    with ReadOnlyDatabase(db_path, max_rows, timeout_s) as database:
        return database.run_sql(task.gold_sql)


def validate_tasks(
    tasks: Sequence[Task], db_dir: Path, *, max_rows: int, timeout_s: float
) -> list[ValidationIssue]:
    """Run every gold query and compare with the stored hash.

    Args:
        tasks: Tasks to check.
        db_dir: Folder holding ``<dataset>.sqlite`` files.
        max_rows: Row cap, as the agent will see it.
        timeout_s: Per-query timeout.

    Returns:
        One issue per problem: SQL error, empty result, truncated result, missing or mismatching
        hash, missing database, or a repeated task id.
    """
    issues: list[ValidationIssue] = []
    for task_id, count in Counter(task.task_id for task in tasks).items():
        if count > 1:
            issues.append(
                ValidationIssue(
                    task_id=task_id, kind="duplicate_task_id", message=f"id used {count} times"
                )
            )
    for task in tasks:
        result = _run_gold(task, db_dir, max_rows, timeout_s)
        if isinstance(result, str):
            issues.append(
                ValidationIssue(task_id=task.task_id, kind="missing_database", message=result)
            )
        elif result.error is not None:
            issues.append(
                ValidationIssue(task_id=task.task_id, kind="sql_error", message=result.error)
            )
        elif not result.rows:
            issues.append(
                ValidationIssue(
                    task_id=task.task_id, kind="empty_result", message="gold query returned no rows"
                )
            )
        elif result.truncated:
            issues.append(
                ValidationIssue(
                    task_id=task.task_id,
                    kind="truncated_result",
                    message=f"gold query returned more than {max_rows} rows",
                )
            )
        elif not task.gold_result_hash:
            issues.append(
                ValidationIssue(
                    task_id=task.task_id, kind="missing_hash", message="gold_result_hash is empty"
                )
            )
        elif result_hash(result.rows, ordered=task.ordered) != task.gold_result_hash:
            issues.append(
                ValidationIssue(
                    task_id=task.task_id,
                    kind="hash_mismatch",
                    message="gold result does not match gold_result_hash",
                )
            )
    return issues


def compute_missing_hashes(
    tasks: Sequence[Task], db_dir: Path, *, max_rows: int, timeout_s: float
) -> dict[str, str]:
    """Hash the gold result of every task that has no hash yet.

    Only use this after a human has checked each result. Tasks whose gold query fails, is empty
    or is truncated are left out, so they stay flagged by ``validate_tasks``.

    Args:
        tasks: Tasks to hash.
        db_dir: Folder holding ``<dataset>.sqlite`` files.
        max_rows: Row cap.
        timeout_s: Per-query timeout.

    Returns:
        Mapping of task id to new hash.
    """
    hashes: dict[str, str] = {}
    for task in tasks:
        if task.gold_result_hash:
            continue
        result = _run_gold(task, db_dir, max_rows, timeout_s)
        if (
            isinstance(result, SqlResult)
            and result.error is None
            and result.rows
            and not result.truncated
        ):
            hashes[task.task_id] = result_hash(result.rows, ordered=task.ordered)
    return hashes


def validate_splits(splits: Splits, tasks: Sequence[Task]) -> list[ValidationIssue]:
    """Check that the splits partition the task set.

    Args:
        splits: The split lists.
        tasks: All tasks.

    Returns:
        Issues for ids used more than once (within or across splits), ids that are not tasks, and
        tasks that are in no split.
    """
    issues: list[ValidationIssue] = []
    known = {task.task_id for task in tasks}
    counts = Counter(splits.all_ids())
    for task_id, count in sorted(counts.items()):
        if count > 1:
            issues.append(
                ValidationIssue(
                    task_id=task_id,
                    kind="split_overlap",
                    message=f"id appears {count} times across the splits",
                )
            )
        if task_id not in known:
            issues.append(
                ValidationIssue(
                    task_id=task_id, kind="unknown_task_id", message="id is not in the task file"
                )
            )
    for task_id in sorted(known - set(counts)):
        issues.append(
            ValidationIssue(task_id=task_id, kind="unassigned_task", message="task is in no split")
        )
    return issues
