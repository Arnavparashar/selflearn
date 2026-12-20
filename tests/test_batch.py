"""Tests for batch selection, resume, the report and the run/report CLI commands. No network."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from tests.test_agent import FakeClient, call, reply
from typer.testing import CliRunner

import huntloop.cli as cli
from huntloop.agent.batch import (
    finished_task_ids,
    format_report,
    run_batch,
    select_tasks,
    split_of,
)
from huntloop.agent.runtime import AgentRuntime
from huntloop.agent.tools import SUBMIT_TOOL
from huntloop.config import Config
from huntloop.llm.client import LLMError
from huntloop.tasks.models import Splits, Task, save_tasks
from huntloop.traces.store import TraceStore
from huntloop.verify import VerificationResult

RIGHT = "SELECT name FROM people WHERE score >= 4"
WRONG = "SELECT name FROM people"
GOLD = "SELECT name FROM people WHERE score > 2"
runner = CliRunner()


def _task(task_id: str, tier: str = "easy") -> Task:
    return Task(
        task_id=task_id,
        dataset="sample",
        attack_tactic="TA0002",
        tier=tier,  # type: ignore[arg-type]
        question="Which people scored above 2?",
        gold_sql=GOLD,
    )


TASKS = [_task("a", "easy"), _task("b", "medium"), _task("c", "hard"), _task("d", "easy")]
SPLITS = Splits(learning=["b", "a"], regression=["c"], test=["d"])


@pytest.fixture
def store(tmp_path: Path):
    with TraceStore(tmp_path / "traces.sqlite") as s:
        yield s


def _runtime(client: FakeClient, config: Config, store: TraceStore, db: Path) -> AgentRuntime:
    return AgentRuntime(client, config, store, db_dir=db.parent, batch="bt")


# ---------------------------------------------------------------- selection


def test_select_named_split_keeps_its_order() -> None:
    assert [t.task_id for t in select_tasks(TASKS, SPLITS, "learning")] == ["b", "a"]


def test_select_all_follows_split_order() -> None:
    assert [t.task_id for t in select_tasks(TASKS, SPLITS, "all")] == ["b", "a", "c", "d"]


def test_select_one_task_and_limit() -> None:
    assert [t.task_id for t in select_tasks(TASKS, SPLITS, "all", task_id="c")] == ["c"]
    assert [t.task_id for t in select_tasks(TASKS, SPLITS, "all", limit=2)] == ["b", "a"]


def test_select_errors() -> None:
    with pytest.raises(ValueError, match="Unknown task"):
        select_tasks(TASKS, SPLITS, "all", task_id="zzz")
    with pytest.raises(ValueError, match="not in split 'test'"):
        select_tasks(TASKS, SPLITS, "test", task_id="a")
    with pytest.raises(ValueError, match="at least 1"):
        select_tasks(TASKS, SPLITS, "all", limit=0)


def test_split_of() -> None:
    assert split_of(SPLITS) == {"b": "learning", "a": "learning", "c": "regression", "d": "test"}


# ---------------------------------------------------------------- resume


def test_resume_skips_finished_tasks_and_retries_llm_errors(
    config: Config, store: TraceStore, sample_db: Path
) -> None:
    first = FakeClient(
        [
            reply(call(SUBMIT_TOOL, sql=RIGHT)),  # a: passed
            LLMError("down"),  # b: llm_error
        ]
    )
    results = run_batch(_runtime(first, config, store, sample_db), store, TASKS[:2], "bt")
    assert [r.outcome for r in results] == ["passed", "llm_error"]
    assert finished_task_ids(store, "bt") == {"a"}

    second = FakeClient([reply(call(SUBMIT_TOOL, sql=WRONG))])  # only b runs again
    seen: list[tuple[int, str, bool]] = []

    def on_result(position: int, total: int, task: Task, result: Any) -> None:
        seen.append((position, task.task_id, result is None))

    results = run_batch(
        _runtime(second, config, store, sample_db),
        store,
        TASKS[:2],
        "bt",
        resume=True,
        on_result=on_result,
    )
    assert [(r.task_id, r.outcome) for r in results] == [("b", "wrong_result")]
    assert seen == [(1, "a", True), (2, "b", False)]
    assert len(second.requests) == 1
    assert len(store.list_runs(batch="bt")) == 3


def test_without_resume_everything_runs_again(
    config: Config, store: TraceStore, sample_db: Path
) -> None:
    client = FakeClient([reply(call(SUBMIT_TOOL, sql=RIGHT)), reply(call(SUBMIT_TOOL, sql=RIGHT))])
    runtime = _runtime(client, config, store, sample_db)
    run_batch(runtime, store, TASKS[:1], "bt")
    run_batch(runtime, store, TASKS[:1], "bt")
    assert len(store.list_runs(batch="bt")) == 2


def test_unfinished_run_is_not_counted_as_finished(store: TraceStore) -> None:
    store.start_run("a", "baseline", "m", "r", 0, [], batch="bt")
    assert finished_task_ids(store, "bt") == set()


# ---------------------------------------------------------------- report


def _finished(
    store: TraceStore, task_id: str, outcome: str, passed: bool, batch: str = "bt"
) -> None:
    run_id = store.start_run(
        task_id, "baseline", "m1", "r", 0, [], batch=batch, prompt_version="v1"
    )
    from huntloop.traces.store import StepRecord

    store.add_step(
        run_id,
        StepRecord(
            index=1,
            thought="",
            tool="run_sql",
            args={},
            observation="x",
            latency_ms=2000.0,
            prompt_tokens=100,
            completion_tokens=20,
        ),
    )
    score = 1.0 if passed else 0.0
    store.finish_run(
        run_id,
        [],
        VerificationResult(passed=passed, precision=score, recall=score, f1=score),
        outcome=outcome,
    )


def test_report_numbers(store: TraceStore) -> None:
    _finished(store, "a", "wrong_result", False)
    _finished(store, "a", "passed", True)  # a later run replaces the earlier one
    _finished(store, "b", "step_limit", False)
    _finished(store, "c", "passed", True)
    _finished(store, "d", "llm_error", False)
    store.start_run("d", "baseline", "m1", "r", 0, [], batch="bt")  # unfinished: ignored
    _finished(store, "a", "passed", True, batch="other")  # other batch: ignored

    text = format_report("bt", store.list_runs(batch="bt"), TASKS, SPLITS)

    assert "Batch bt: 4 tasks finished (of 6 runs recorded)" in text
    assert "actor: m1   prompt version: v1" in text
    assert "Pass rate overall: 2/4 = 50.0%" in text
    rows = {
        line.split()[0]: line.split()[-1]
        for line in text.splitlines()
        if line.startswith("  ") and "%" in line
    }
    assert rows["learning"] == "50.0%"
    assert rows["regression"] == "100.0%"
    assert rows["test"] == "0.0%"
    assert rows["easy"] == "50.0%"
    assert rows["medium"] == "0.0%"
    assert rows["hard"] == "100.0%"
    assert "sample" in text
    for line, count in [("passed", 2), ("step_limit", 1), ("llm_error", 1), ("wrong_result", 0)]:
        assert any(row.split() == [line, str(count)] for row in text.splitlines()), (
            f"{line} {count}"
        )
    assert "steps              1.0" in text
    assert "tokens             120  (prompt 100, completion 20)" in text
    assert "model time         2.0 s" in text
    assert "Total wall time:" in text


def test_report_with_no_finished_runs_fails(store: TraceStore) -> None:
    store.start_run("a", "baseline", "m1", "r", 0, [], batch="bt")
    with pytest.raises(ValueError, match="No finished runs in batch 'bt'"):
        format_report("bt", store.list_runs(batch="bt"), TASKS, SPLITS)


def test_report_total_time_formats_hours(store: TraceStore) -> None:
    _finished(store, "a", "passed", True)
    run = store.list_runs(batch="bt")[0]
    long_run = run.model_copy(
        update={
            "started_at": "2026-01-01T00:00:00+00:00",
            "finished_at": "2026-01-01T02:03:04+00:00",
        }
    )
    text = format_report("bt", [long_run], TASKS, SPLITS)
    assert "Total wall time: 2h 03m 04s" in text
    short = run.model_copy(
        update={
            "started_at": "2026-01-01T00:00:00+00:00",
            "finished_at": "2026-01-01T00:02:05+00:00",
        }
    )
    assert "Total wall time: 2m 05s" in format_report("bt", [short], TASKS, SPLITS)


# ---------------------------------------------------------------- CLI


@pytest.fixture
def cli_env(tmp_config: Path, sample_db: Path) -> Path:
    cfg = yaml.safe_load(tmp_config.read_text(encoding="utf-8"))
    db_dir = Path(cfg["paths"]["db_dir"])
    db_dir.mkdir(parents=True)
    shutil.copy(sample_db, db_dir / "sample.sqlite")
    save_tasks(Path(cfg["paths"]["tasks_file"]), TASKS)
    Path(cfg["paths"]["splits_file"]).write_text(SPLITS.model_dump_json(), encoding="utf-8")
    return tmp_config


def _fake_client(monkeypatch: pytest.MonkeyPatch, script: list[Any]) -> FakeClient:
    client = FakeClient(script)
    monkeypatch.setattr(cli, "make_client", lambda role, config: client)
    return client


def test_cli_run_and_report(cli_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_client(
        monkeypatch,
        [reply(call(SUBMIT_TOOL, sql=RIGHT)), reply(call(SUBMIT_TOOL, sql=WRONG))],
    )
    done = runner.invoke(
        cli.app,
        ["run", "--batch", "x1", "--split", "learning", "--config", str(cli_env)],
    )
    assert done.exit_code == 0, done.output
    lines = done.output.strip().splitlines()
    assert lines[0].split()[1:4] == ["b", "learning", "medium"]
    assert "passed" in lines[0]
    assert "wrong_result" in lines[1]
    assert lines[-1] == "batch x1: ran 2, skipped 0, passed 1/2"

    report = runner.invoke(cli.app, ["report", "--batch", "x1", "--config", str(cli_env)])
    assert report.exit_code == 0, report.output
    assert "Pass rate overall: 1/2 = 50.0%" in report.output


def test_cli_run_resume_skips(cli_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_client(monkeypatch, [reply(call(SUBMIT_TOOL, sql=RIGHT))])
    args = ["run", "--batch", "x2", "--task", "a", "--config", str(cli_env)]
    assert runner.invoke(cli.app, args).exit_code == 0

    client = _fake_client(monkeypatch, [])
    again = runner.invoke(cli.app, [*args, "--resume"])
    assert again.exit_code == 0, again.output
    assert "skipped (already finished in this batch)" in again.output
    assert "ran 0, skipped 1" in again.output
    assert client.requests == []


def test_cli_run_limit_and_unknown_task(cli_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_client(monkeypatch, [reply(call(SUBMIT_TOOL, sql=RIGHT))])
    one = runner.invoke(cli.app, ["run", "--batch", "x3", "--limit", "1", "--config", str(cli_env)])
    assert one.exit_code == 0, one.output
    assert "ran 1" in one.output

    bad = runner.invoke(
        cli.app, ["run", "--batch", "x3", "--task", "zzz", "--config", str(cli_env)]
    )
    assert bad.exit_code == 1
    assert "Unknown task" in bad.output


def test_cli_run_reports_a_broken_gold_query(
    cli_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = yaml.safe_load(cli_env.read_text(encoding="utf-8"))
    broken = _task("a").model_copy(update={"gold_sql": "SELECT nope FROM people"})
    save_tasks(Path(cfg["paths"]["tasks_file"]), [broken, *TASKS[1:]])
    _fake_client(monkeypatch, [])
    result = runner.invoke(
        cli.app, ["run", "--batch", "x4", "--task", "a", "--config", str(cli_env)]
    )
    assert result.exit_code == 1
    assert "Gold query of a failed" in result.output


def test_cli_report_errors(cli_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    missing = runner.invoke(cli.app, ["report", "--batch", "nope", "--config", str(cli_env)])
    assert missing.exit_code == 1
    assert "no store file" in missing.output

    _fake_client(monkeypatch, [reply(call(SUBMIT_TOOL, sql=RIGHT))])
    runner.invoke(cli.app, ["run", "--batch", "x5", "--task", "a", "--config", str(cli_env)])
    empty = runner.invoke(cli.app, ["report", "--batch", "nope", "--config", str(cli_env)])
    assert empty.exit_code == 1
    assert "No finished runs" in empty.output


def test_cli_show_trace_prints_batch_and_outcome(
    cli_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_client(monkeypatch, [reply(call(SUBMIT_TOOL, sql=RIGHT), thought="why")])
    runner.invoke(cli.app, ["run", "--batch", "x6", "--task", "a", "--config", str(cli_env)])
    cfg = yaml.safe_load(cli_env.read_text(encoding="utf-8"))
    with TraceStore(Path(cfg["paths"]["store_path"])) as s:
        run_id = s.list_runs(batch="x6")[0].run_id
    shown = runner.invoke(cli.app, ["show-trace", run_id, "--config", str(cli_env)])
    assert shown.exit_code == 0, shown.output
    assert "batch=x6" in shown.output
    assert "outcome=passed" in shown.output
    assert "thought: why" in shown.output
    assert json.loads(json.dumps(shown.output))  # plain text, no markup crash
