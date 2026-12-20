"""Tests for huntloop.tasks."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from huntloop.tasks.models import Splits, Task, load_splits, load_tasks, save_tasks
from huntloop.tasks.validate import compute_missing_hashes, validate_splits, validate_tasks
from huntloop.verify import result_hash

PROJECT_TASKS = Path(__file__).resolve().parents[1] / "tasks"


def _task(task_id: str = "t1", sql: str = "SELECT name FROM people ORDER BY id", **kw) -> Task:
    fields = {
        "task_id": task_id,
        "dataset": "sample",
        "attack_tactic": "TA0001",
        "tier": "easy",
        "question": "q?",
        "gold_sql": sql,
    }
    fields.update(kw)
    return Task(**fields)


@pytest.fixture
def db_dir(tmp_path: Path, sample_db: Path) -> Path:
    folder = tmp_path / "db"
    folder.mkdir()
    sample_db.rename(folder / "sample.sqlite")
    return folder


def _kinds(issues) -> list[str]:
    return [i.kind for i in issues]


def test_roundtrip_tasks_and_splits(tmp_path: Path) -> None:
    tasks = [_task("a"), _task("b", ordered=True, notes="é")]
    path = tmp_path / "x" / "tasks.jsonl"
    save_tasks(path, tasks)
    assert load_tasks(path) == tasks
    splits_path = tmp_path / "splits.json"
    splits_path.write_text(json.dumps({"learning": ["a"], "regression": [], "test": ["b"]}))
    assert load_splits(splits_path).test == ["b"]


def test_task_rejects_unknown_fields() -> None:
    with pytest.raises(ValueError, match="extra"):
        Task.model_validate({**_task().model_dump(), "extra": 1})


def test_valid_task_has_no_issues(db_dir: Path) -> None:
    good = _task(
        gold_result_hash=result_hash([("ann",), ("bob",), ("cy",), ("di",), ("ed",)], ordered=False)
    )
    assert validate_tasks([good], db_dir, max_rows=100, timeout_s=5) == []


def test_sql_error_detected(db_dir: Path) -> None:
    issues = validate_tasks(
        [_task(sql="SELECT nope FROM people")], db_dir, max_rows=100, timeout_s=5
    )
    assert _kinds(issues) == ["sql_error"]


def test_empty_result_detected(db_dir: Path) -> None:
    issues = validate_tasks(
        [_task(sql="SELECT name FROM people WHERE id > 99")], db_dir, max_rows=100, timeout_s=5
    )
    assert _kinds(issues) == ["empty_result"]


def test_truncated_result_detected(db_dir: Path) -> None:
    issues = validate_tasks([_task()], db_dir, max_rows=2, timeout_s=5)
    assert _kinds(issues) == ["truncated_result"]


def test_missing_and_mismatching_hash_detected(db_dir: Path) -> None:
    assert _kinds(validate_tasks([_task()], db_dir, max_rows=100, timeout_s=5)) == ["missing_hash"]
    wrong = _task(gold_result_hash="0" * 64)
    assert _kinds(validate_tasks([wrong], db_dir, max_rows=100, timeout_s=5)) == ["hash_mismatch"]


def test_missing_database_and_duplicate_id(db_dir: Path) -> None:
    orphan = _task("a", dataset="nope")
    issues = validate_tasks([orphan, _task("a")], db_dir, max_rows=100, timeout_s=5)
    assert "missing_database" in _kinds(issues)
    assert "duplicate_task_id" in _kinds(issues)


def test_compute_missing_hashes(db_dir: Path) -> None:
    tasks = [
        _task("fresh"),
        _task("hashed", gold_result_hash="keep"),
        _task("bad", sql="SELECT nope FROM people"),
        _task("empty", sql="SELECT name FROM people WHERE id > 99"),
        _task("gone", dataset="nope"),
    ]
    hashes = compute_missing_hashes(tasks, db_dir, max_rows=100, timeout_s=5)
    assert list(hashes) == ["fresh"]
    updated = _task("fresh", gold_result_hash=hashes["fresh"])
    assert validate_tasks([updated], db_dir, max_rows=100, timeout_s=5) == []
    # Truncated results are never hashed.
    assert compute_missing_hashes([_task("big")], db_dir, max_rows=2, timeout_s=5) == {}


def test_split_overlap_detected() -> None:
    splits = Splits(learning=["a", "b"], regression=["b"], test=[])
    issues = validate_splits(splits, [_task("a"), _task("b")])
    assert _kinds(issues) == ["split_overlap"]
    assert issues[0].task_id == "b"


def test_duplicate_within_one_split_is_an_overlap() -> None:
    issues = validate_splits(Splits(learning=["a", "a"], regression=[], test=[]), [_task("a")])
    assert _kinds(issues) == ["split_overlap"]


def test_unknown_and_unassigned_ids_detected() -> None:
    splits = Splits(learning=["a", "ghost"], regression=[], test=[])
    issues = validate_splits(splits, [_task("a"), _task("b")])
    assert sorted(_kinds(issues)) == ["unassigned_task", "unknown_task_id"]


def test_clean_splits_have_no_issues() -> None:
    splits = Splits(learning=["a"], regression=["b"], test=["c"])
    assert validate_splits(splits, [_task("a"), _task("b"), _task("c")]) == []


HELD_OUT_DATASETS = {"empire_uac_shellapi_fodhelper", "empire_shell_net_local_users"}


def test_repository_task_files_are_consistent() -> None:
    tasks = load_tasks(PROJECT_TASKS / "tasks.jsonl")
    splits = load_splits(PROJECT_TASKS / "splits.json")
    # The splits cover every task exactly once (no overlap, no unknown or unassigned id).
    assert validate_splits(splits, tasks) == []
    assert len({t.task_id for t in tasks}) == len(tasks)

    by_id = {t.task_id: t for t in tasks}
    held_out_ids = {t.task_id for t in tasks if t.dataset in HELD_OUT_DATASETS}
    # The test split is exactly the held-out datasets; learning and regression never touch them.
    assert held_out_ids
    assert set(splits.test) == held_out_ids
    for name in ("learning", "regression"):
        assert not {by_id[i].dataset for i in getattr(splits, name)} & HELD_OUT_DATASETS, name
    # Every split has every difficulty tier.
    for name in ("learning", "regression", "test"):
        tiers = {by_id[i].tier for i in getattr(splits, name)}
        assert tiers == {"easy", "medium", "hard"}, name


def test_db_file_is_unchanged_by_validation(db_dir: Path) -> None:
    before = (db_dir / "sample.sqlite").read_bytes()
    validate_tasks([_task()], db_dir, max_rows=100, timeout_s=5)
    assert (db_dir / "sample.sqlite").read_bytes() == before
    assert sqlite3.connect(db_dir / "sample.sqlite").execute(
        "select count(*) from people"
    ).fetchone() == (5,)
