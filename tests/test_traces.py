"""Tests for huntloop.traces.store."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from huntloop.traces.store import (
    MAX_OBSERVATION_CHARS,
    TRUNCATION_MARKER,
    StepRecord,
    TraceStore,
)
from huntloop.verify import VerificationResult


@pytest.fixture
def store(tmp_path: Path) -> Iterator[TraceStore]:
    with TraceStore(tmp_path / "nested" / "store.sqlite") as trace_store:
        yield trace_store


def _step(index: int, observation: str = "ok", **kw: object) -> StepRecord:
    fields: dict[str, object] = {
        "index": index,
        "thought": f"thought {index}",
        "tool": "run_sql",
        "args": {"query": "SELECT 1"},
        "observation": observation,
        "latency_ms": 12.5,
        "prompt_tokens": 100,
        "completion_tokens": 20,
    }
    fields.update(kw)
    return StepRecord.model_validate(fields)


def _start(store: TraceStore, task_id: str = "t1", mode: str = "baseline", version: int = 0) -> str:
    return store.start_run(task_id, mode, "actor-m", "reflector-m", version, ["mem_1", "mem_2"])  # type: ignore[arg-type]


def test_full_round_trip(store: TraceStore) -> None:
    run_id = _start(store, version=3)
    assert run_id.startswith("run_")
    assert len(run_id) == len("run_") + 12
    store.add_step(run_id, _step(0))
    store.add_step(run_id, _step(1, tool="submit_answer", args={"rows": [[1, "a"]]}))
    store.finish_run(
        run_id,
        [(1, "a"), (2, b"\x01")],
        VerificationResult(passed=True, precision=1.0, recall=0.5, f1=2 / 3),
    )
    run = store.get_run(run_id)
    assert run.task_id == "t1"
    assert run.mode == "baseline"
    assert (run.actor_model, run.reflector_model) == ("actor-m", "reflector-m")
    assert run.memory_version == 3
    assert run.retrieved_item_ids == ["mem_1", "mem_2"]
    assert run.passed is True
    assert (run.precision, run.recall) == (1.0, 0.5)
    assert run.answer_rows == [[1, "a"], [2, "01"]]
    assert run.finished_at is not None
    assert run.steps[1].args == {"rows": [[1, "a"]]}
    assert run.steps[0].latency_ms == 12.5
    assert (run.steps[0].prompt_tokens, run.steps[0].completion_tokens) == (100, 20)


def test_unfinished_run_has_no_verdict(store: TraceStore) -> None:
    run = store.get_run(_start(store))
    assert run.passed is None
    assert run.answer_rows is None
    assert run.steps == []


def test_steps_come_back_in_order(store: TraceStore) -> None:
    run_id = _start(store)
    for index in (2, 0, 1):
        store.add_step(run_id, _step(index))
    assert [s.index for s in store.get_run(run_id).steps] == [0, 1, 2]


def test_long_observation_is_truncated_with_marker(store: TraceStore) -> None:
    run_id = _start(store)
    store.add_step(run_id, _step(0, observation="x" * 10_000))
    observation = store.get_run(run_id).steps[0].observation
    assert len(observation) == MAX_OBSERVATION_CHARS
    assert observation.endswith(TRUNCATION_MARKER)
    store.add_step(run_id, _step(1, observation="y" * MAX_OBSERVATION_CHARS))
    assert store.get_run(run_id).steps[1].observation == "y" * MAX_OBSERVATION_CHARS


def test_unknown_run_raises(store: TraceStore) -> None:
    with pytest.raises(ValueError, match="Unknown run"):
        store.add_step("run_missing", _step(0))
    with pytest.raises(ValueError, match="Unknown run"):
        store.finish_run(
            "run_missing", [], VerificationResult(passed=False, precision=0, recall=0, f1=0)
        )
    with pytest.raises(ValueError, match="Unknown run"):
        store.get_run("run_missing")


def test_list_runs_filters(store: TraceStore) -> None:
    a = _start(store, "t1", "baseline", 0)
    b = _start(store, "t2", "learn", 1)
    c = _start(store, "t1", "learn", 1)
    assert [r.run_id for r in store.list_runs()] == [a, b, c]
    assert [r.run_id for r in store.list_runs(task_id="t1")] == [a, c]
    assert [r.run_id for r in store.list_runs(mode="learn")] == [b, c]
    assert [r.run_id for r in store.list_runs(memory_version=1, task_id="t1")] == [c]
    assert store.list_runs(mode="gate") == []


def test_export_jsonl(store: TraceStore, tmp_path: Path) -> None:
    run_id = _start(store)
    store.add_step(run_id, _step(0, observation="é"))
    out = tmp_path / "export" / "runs.jsonl"
    assert store.export_jsonl(out) == 1
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    parsed = json.loads(lines[0])
    assert parsed["run_id"] == run_id
    assert parsed["steps"][0]["observation"] == "é"


def test_data_persists_across_connections(tmp_path: Path) -> None:
    path = tmp_path / "s.sqlite"
    with TraceStore(path) as first:
        run_id = _start(first)
    with TraceStore(path) as second:
        assert second.get_run(run_id).task_id == "t1"
