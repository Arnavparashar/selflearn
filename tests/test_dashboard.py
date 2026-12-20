"""Tests for the dashboard snapshot exporter. No network."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
import yaml
from tests.test_agent import FakeClient, call, reply
from typer.testing import CliRunner

import huntloop.cli as cli
import huntloop.dashboard.exporter as exporter
from huntloop.agent.batch import run_batch
from huntloop.agent.runtime import AgentRuntime
from huntloop.agent.tools import SUBMIT_TOOL
from huntloop.config import Config, load_config
from huntloop.dashboard.exporter import (
    HARNESS,
    _gold_status,
    _jsonable,
    _submitted_status,
    export_dashboard,
)
from huntloop.dashboard.models import SCHEMA_VERSION, IndexSnapshot, RunDetail
from huntloop.memory.models import MemoryItem
from huntloop.memory.store import MemoryStore
from huntloop.tasks.models import Splits, Task, save_tasks
from huntloop.traces.store import TraceStore
from huntloop.verify import VerificationResult

RIGHT = "SELECT name FROM people WHERE score >= 4"
WRONG = "SELECT name FROM people"
GOLD = "SELECT name FROM people WHERE score > 2"
runner = CliRunner()
STAMP = "2026-01-01T00:00:00+00:00"


def _task(task_id: str, tier: str = "easy") -> Task:
    return Task(
        task_id=task_id,
        dataset="sample",
        attack_tactic="TA0002",
        tier=tier,  # type: ignore[arg-type]
        question="Which people scored above 2?",
        gold_sql=GOLD,
    )


TASKS = [_task("a"), _task("b", "medium")]
SPLITS = Splits(learning=["a"], regression=[], test=["b"])


@pytest.fixture
def env(tmp_config: Path) -> Path:
    """A tmp config with a database, tasks, splits, manifest and two finished batches."""
    cfg = yaml.safe_load(tmp_config.read_text(encoding="utf-8"))
    db_dir = Path(cfg["paths"]["db_dir"])
    db_dir.mkdir(parents=True)
    con = sqlite3.connect(db_dir / "sample.sqlite")
    con.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, score REAL)")
    con.executemany(
        "INSERT INTO people VALUES (?, ?, ?)",
        [(1, "ann", 1.5), (2, "bob", 2.0), (3, "cy", None), (4, "di", 4.25), (5, "ed", 5.0)],
    )
    con.execute("CREATE TABLE raw_events (event_id INTEGER, ts TEXT)")
    con.executemany(
        "INSERT INTO raw_events VALUES (?, ?)",
        [(1, "2020-01-01 10:00:00.000"), (2, "2020-01-01 10:05:00.000")],
    )
    con.commit()
    con.close()
    save_tasks(Path(cfg["paths"]["tasks_file"]), TASKS)
    Path(cfg["paths"]["splits_file"]).write_text(SPLITS.model_dump_json(), encoding="utf-8")
    Path(cfg["datasets_manifest"]).write_text(
        yaml.safe_dump(
            {
                "source_base_url": "https://example.test/",
                "datasets": [{"id": "sample", "tactic": "TA0002", "repo_path": "x.zip"}],
            }
        ),
        encoding="utf-8",
    )
    config = load_config(tmp_config)
    with TraceStore(config.paths.store_path) as store:
        for batch in ("b1", "b2"):
            client = FakeClient(
                [
                    reply(call("list_tables"), thought="look"),
                    reply(call(SUBMIT_TOOL, sql=RIGHT)),
                    reply(call(SUBMIT_TOOL, sql=WRONG)),
                ]
            )
            runtime = AgentRuntime(client, config, store, batch=batch)
            run_batch(runtime, store, TASKS, batch)
    return tmp_config


def _cfg(env: Path) -> Config:
    return load_config(env)


def _read(out: Path, rel: str) -> dict:
    return json.loads((out / rel).read_text(encoding="utf-8"))


def test_export_validates_against_the_models(env: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    report = export_dashboard(_cfg(env), out, generated_at=STAMP)
    index = IndexSnapshot.model_validate_json((out / "index.json").read_text(encoding="utf-8"))
    assert index.schema_version == SCHEMA_VERSION
    assert index.generated_at == STAMP
    assert [b.name for b in index.batches] == ["b1", "b2"]
    assert (report.batches, report.runs) == (2, 4)
    assert len(index.runs) == 4
    assert [t.task_id for t in index.tasks] == ["a", "b"]
    assert {t.task_id: t.split for t in index.tasks} == {"a": "learning", "b": "test"}
    dataset = index.datasets[0]
    assert (dataset.id, dataset.tactic_id, dataset.tactic_name) == (
        "sample",
        "TA0002",
        "Execution",
    )
    assert dataset.tables["people"] == 5
    assert (dataset.span_start, dataset.span_end) == (
        "2020-01-01 10:00:00.000",
        "2020-01-01 10:05:00.000",
    )
    assert index.models.actor == _cfg(env).models.actor.model
    assert report.total_bytes == report.index_bytes + report.run_bytes
    assert report.observation_cap is None


def test_batch_summary_and_fingerprint(env: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    export_dashboard(_cfg(env), out, generated_at=STAMP)
    index = IndexSnapshot.model_validate(_read(out, "index.json"))
    b1, b2 = index.batches
    assert (b1.tasks_finished, b1.passed, b1.pass_rate) == (2, 1, 0.5)
    assert b1.outcomes == {"passed": 1, "wrong_result": 1}
    assert b1.mean_steps == 1.5
    assert b1.mode == "baseline"
    assert b1.input_fingerprint == b2.input_fingerprint  # same model, prompt and prompt sizes


def test_run_files_are_lazy_and_complete(env: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    export_dashboard(_cfg(env), out, generated_at=STAMP)
    index = IndexSnapshot.model_validate(_read(out, "index.json"))
    assert sorted(p.name for p in (out / "runs").iterdir()) == sorted(
        f"{r.run_id}.json" for r in index.runs
    )
    assert "steps_detail" not in _read(out, "index.json")["runs"][0]
    passed = next(r for r in index.runs if r.task_id == "a" and r.batch == "b1")
    detail = RunDetail.model_validate(_read(out, f"runs/{passed.run_id}.json"))
    assert [s.tool for s in detail.steps_detail] == ["list_tables", SUBMIT_TOOL]
    assert detail.steps_detail[0].thought == "look"
    assert detail.submitted_sql == RIGHT
    assert detail.submitted_columns == ["name"]
    assert detail.submitted_rows == [["di"], ["ed"]]
    assert detail.submitted_row_status == ["matched", "matched"]
    assert detail.gold_columns == ["name"]
    assert detail.gold_rows == [["di"], ["ed"]]
    assert detail.gold_row_status == ["matched", "matched"]
    assert detail.verification.passed
    assert detail.passed
    assert (detail.steps, detail.prompt_tokens, detail.completion_tokens) == (2, 200, 20)


def test_wrong_result_marks_extra_rows(env: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    export_dashboard(_cfg(env), out, generated_at=STAMP)
    index = IndexSnapshot.model_validate(_read(out, "index.json"))
    wrong = next(r for r in index.runs if r.task_id == "b" and r.batch == "b1")
    detail = RunDetail.model_validate(_read(out, f"runs/{wrong.run_id}.json"))
    assert detail.outcome == "wrong_result"
    assert detail.submitted_row_status == ["extra", "extra", "extra", "matched", "matched"]
    assert detail.gold_row_status == ["matched", "matched"]


def test_output_is_deterministic(env: Path, tmp_path: Path) -> None:
    one, two = tmp_path / "one", tmp_path / "two"
    export_dashboard(_cfg(env), one, generated_at=STAMP)
    export_dashboard(_cfg(env), two, generated_at=STAMP)
    names = sorted(p.relative_to(one).as_posix() for p in one.rglob("*.json"))
    assert names == sorted(p.relative_to(two).as_posix() for p in two.rglob("*.json"))
    for name in names:
        assert (one / name).read_bytes() == (two / name).read_bytes(), name
    text = (one / "index.json").read_text(encoding="utf-8")
    assert text == json.dumps(json.loads(text), sort_keys=True, indent=1, ensure_ascii=False) + "\n"


def test_only_generated_at_changes_between_exports(env: Path, tmp_path: Path) -> None:
    one, two = tmp_path / "one", tmp_path / "two"
    export_dashboard(_cfg(env), one, generated_at="2026-01-01T00:00:00+00:00")
    export_dashboard(_cfg(env), two, generated_at="2026-02-02T00:00:00+00:00")
    a, b = _read(one, "index.json"), _read(two, "index.json")
    assert a.pop("generated_at") != b.pop("generated_at")
    assert a == b


def test_default_generated_at_is_now(env: Path, tmp_path: Path) -> None:
    export_dashboard(_cfg(env), tmp_path / "out")
    assert _read(tmp_path / "out", "index.json")["generated_at"].endswith("+00:00")


def test_memory_key_is_omitted_when_the_store_has_no_versions(env: Path, tmp_path: Path) -> None:
    export_dashboard(_cfg(env), tmp_path / "out", generated_at=STAMP)
    assert "memory" not in _read(tmp_path / "out", "index.json")


def test_memory_key_present_when_the_store_has_versions(env: Path, tmp_path: Path) -> None:
    config = _cfg(env)
    item = MemoryItem(
        id="mem_1",
        kind="lesson",
        title="Use DISTINCT",
        description="d",
        content="Return distinct rows.",
        bucket="reasoning",
        source_traces=["run_x"],
    )
    with MemoryStore(config.paths.store_path) as memory:
        memory.apply([item], [], "first")
    export_dashboard(config, tmp_path / "out", generated_at=STAMP)
    index = IndexSnapshot.model_validate(_read(tmp_path / "out", "index.json"))
    assert index.memory is not None
    assert index.memory.current_version == 1
    assert [(v.store_version, v.reason, v.item_count) for v in index.memory.versions] == [
        (1, "first", 1)
    ]
    assert [i.id for i in index.memory.items] == ["mem_1"]


def test_batches_filter_and_unknown_batch(env: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    report = export_dashboard(_cfg(env), out, batches=["b2"], generated_at=STAMP)
    index = IndexSnapshot.model_validate(_read(out, "index.json"))
    assert [b.name for b in index.batches] == ["b2"]
    assert report.runs == 2
    assert len(list((out / "runs").iterdir())) == 2
    with pytest.raises(ValueError, match="no finished runs in batch: nope"):
        export_dashboard(_cfg(env), tmp_path / "x", batches=["nope"])


def test_stale_run_files_are_removed(env: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    export_dashboard(_cfg(env), out, generated_at=STAMP)
    (out / "runs" / "run_stale.json").write_text("{}", encoding="utf-8")
    (out / "runs" / "keep.txt").write_text("x", encoding="utf-8")
    export_dashboard(_cfg(env), out, generated_at=STAMP)
    assert not (out / "runs" / "run_stale.json").exists()
    assert (out / "runs" / "keep.txt").exists()


def test_rerun_marks_only_the_latest_run(env: Path, tmp_path: Path) -> None:
    config = _cfg(env)
    with TraceStore(config.paths.store_path) as store:
        client = FakeClient([reply(call(SUBMIT_TOOL, sql=RIGHT))])
        run_batch(AgentRuntime(client, config, store, batch="b1"), store, TASKS[1:], "b1")
    export_dashboard(config, tmp_path / "out", generated_at=STAMP)
    index = IndexSnapshot.model_validate(_read(tmp_path / "out", "index.json"))
    b_runs = [r for r in index.runs if r.batch == "b1" and r.task_id == "b"]
    assert [r.is_latest for r in b_runs] == [False, True]
    b1 = index.batches[0]
    assert (b1.runs_recorded, b1.tasks_finished, b1.passed) == (3, 2, 2)


def test_size_cap_cuts_observations(
    env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(exporter, "SIZE_LIMIT_BYTES", 1)
    monkeypatch.setattr(exporter, "CAPPED_OBSERVATION_CHARS", 10)
    out = tmp_path / "out"
    report = export_dashboard(_cfg(env), out, generated_at=STAMP)
    assert report.observation_cap == 10
    index = IndexSnapshot.model_validate(_read(out, "index.json"))
    detail = RunDetail.model_validate(_read(out, f"runs/{index.runs[0].run_id}.json"))
    assert any("[cut for the dashboard]" in s.observation for s in detail.steps_detail)


def test_missing_store_is_an_error(tmp_config: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no store file"):
        export_dashboard(load_config(tmp_config), tmp_path / "out")


def test_run_of_an_unknown_task_is_skipped(env: Path, tmp_path: Path) -> None:
    config = _cfg(env)
    with TraceStore(config.paths.store_path) as store:
        run_id = store.start_run("ghost", "baseline", "m", "r", 0, [], batch="b1")
        store.finish_run(
            run_id,
            [],
            VerificationResult(passed=False, precision=0, recall=0, f1=0),
            outcome="llm_error",
        )
    export_dashboard(config, tmp_path / "out", generated_at=STAMP)
    index = IndexSnapshot.model_validate(_read(tmp_path / "out", "index.json"))
    assert all(r.task_id != "ghost" for r in index.runs)


def test_row_status_handles_duplicates_and_missing() -> None:
    gold = [["a"], ["b"], ["b"]]
    submitted = [["b"], ["b"], ["b"], ["c"]]
    assert _submitted_status(submitted, gold) == ["matched", "matched", "extra", "extra"]
    assert _gold_status(submitted, gold) == ["missing", "matched", "matched"]
    assert _gold_status([["a"]], gold) == ["matched", "missing", "missing"]
    assert _gold_status(None, gold) == ["missing", "missing", "missing"]
    assert _submitted_status(None, gold) is None


def test_bytes_cells_become_hex() -> None:
    assert _jsonable(b"\x01\xff") == "01ff"
    assert _jsonable("x") == "x"


def test_harness_stages_match_the_architecture() -> None:
    assert [s.id for s in HARNESS] == [
        "retrieve",
        "hunt",
        "verify",
        "diagnose",
        "cluster",
        "reflect",
        "gate1",
        "gate2",
        "memory",
    ]
    assert {s.id for s in HARNESS if s.status == "planned"} == {
        "diagnose",
        "cluster",
        "reflect",
        "gate2",
    }
    assert all((s.milestone is not None) == (s.status == "planned") for s in HARNESS)


def test_cli_export_dashboard(env: Path, tmp_path: Path) -> None:
    out = tmp_path / "cli_out"
    done = runner.invoke(
        cli.app,
        ["export-dashboard", "--out", str(out), "--batches", "b1", "--config", str(env)],
    )
    assert done.exit_code == 0, done.output
    assert "exported 2 runs from 1 batch(es)" in done.output
    assert "total" in done.output
    assert (out / "index.json").is_file()


def test_cli_export_dashboard_reports_a_missing_store(tmp_config: Path, tmp_path: Path) -> None:
    done = runner.invoke(
        cli.app, ["export-dashboard", "--out", str(tmp_path / "o"), "--config", str(tmp_config)]
    )
    assert done.exit_code == 1
    assert "no store file" in done.output


def test_cli_warns_when_capped(env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(exporter, "SIZE_LIMIT_BYTES", 1)
    done = runner.invoke(
        cli.app, ["export-dashboard", "--out", str(tmp_path / "o"), "--config", str(env)]
    )
    assert done.exit_code == 0, done.output
    assert "over 5 MB" in done.output
