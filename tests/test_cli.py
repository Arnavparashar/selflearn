"""Tests for huntloop.cli, using fixture config and data."""

from __future__ import annotations

import io
import json
import os
import runpy
import subprocess
import sys
import zipfile
from pathlib import Path

import httpx
import pytest
import yaml
from typer.testing import CliRunner

from huntloop.cli import app
from huntloop.memory.models import MemoryItem
from huntloop.memory.store import MemoryStore
from huntloop.tasks.models import Task, load_tasks, save_tasks
from huntloop.traces.store import StepRecord, TraceStore
from huntloop.verify import VerificationResult

runner = CliRunner()
SYSMON = "Microsoft-Windows-Sysmon/Operational"


def _records() -> list[dict[str, object]]:
    base = {"Channel": SYSMON, "Hostname": "WS1", "EventTime": "2020-01-01 06:00:00"}
    return [
        {
            **base,
            "EventID": 1,
            "UtcTime": "2020-01-01 10:00:00.000",
            "User": "LAB\\bob",
            "Image": "C:\\Windows\\cmd.exe",
            "ProcessId": "10",
            "ParentImage": "C:\\Windows\\explorer.exe",
            "ParentProcessId": "5",
            "CommandLine": "cmd.exe /c whoami",
        },
        {
            **base,
            "EventID": 1,
            "UtcTime": "2020-01-01 10:00:01.000",
            "User": "LAB\\amy",
            "Image": "C:\\Windows\\calc.exe",
            "ProcessId": "11",
            "ParentImage": "C:\\Windows\\explorer.exe",
            "ParentProcessId": "5",
            "CommandLine": "calc.exe",
        },
    ]


@pytest.fixture
def env(tmp_config: Path) -> Path:
    """A tmp config with a manifest and raw data for dataset ``ds1``."""
    cfg = yaml.safe_load(tmp_config.read_text(encoding="utf-8"))
    raw = Path(cfg["paths"]["raw_dir"]) / "ds1"
    raw.mkdir(parents=True)
    (raw / "ds1.json").write_text(
        "\n".join(json.dumps(r) for r in _records()) + "\nnot json\n", encoding="utf-8"
    )
    manifest = {
        "source_base_url": "https://example.test/",
        "datasets": [{"id": "ds1", "tactic": "TA0002", "repo_path": "x/ds1.zip", "sha256": ""}],
    }
    Path(cfg["datasets_manifest"]).write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return tmp_config


def _invoke(env: Path, *args: str):
    return runner.invoke(app, [*args, "--config", str(env)])


@pytest.fixture
def loaded(env: Path) -> Path:
    result = _invoke(env, "load-data")
    assert result.exit_code == 0, result.output
    return env


def _task(**kw: object) -> Task:
    fields: dict[str, object] = {
        "task_id": "t1",
        "dataset": "ds1",
        "attack_tactic": "TA0002",
        "tier": "easy",
        "question": "Who ran cmd.exe?",
        "gold_sql": "SELECT user FROM process_events WHERE process_name LIKE '%cmd.exe'",
    }
    fields.update(kw)
    return Task.model_validate(fields)


def test_no_args_shows_help() -> None:
    result = runner.invoke(app, [])
    assert "Usage" in result.output


def test_python_dash_m_runs_the_cli() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "huntloop", "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        check=False,
    )
    assert done.returncode == 0
    assert "validate-tasks" in done.stdout
    assert "Usage: huntloop" in done.stdout


def test_main_module_invokes_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["huntloop", "--help"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_module("huntloop", run_name="__main__")
    assert stopped.value.code == 0


def test_load_data_prints_report(env: Path) -> None:
    result = _invoke(env, "load-data")
    assert result.exit_code == 0
    assert "ds1: 2 records read" in result.output or "ds1: 3 records read" in result.output
    assert "process_events" in result.output
    assert "malformed_json=1" in result.output
    cfg = yaml.safe_load(env.read_text(encoding="utf-8"))
    assert (Path(cfg["paths"]["db_dir"]) / "ds1.sqlite").is_file()


def test_load_data_reports_utc_fallback(env: Path) -> None:
    cfg = yaml.safe_load(env.read_text(encoding="utf-8"))
    raw_file = Path(cfg["paths"]["raw_dir"]) / "ds1" / "ds1.json"
    dc_logon = {
        "Channel": "Security",
        "EventID": 4624,
        "Hostname": "DC1",
        "EventTime": "2020-01-01 06:00:00",
        "@timestamp": "2020-01-01T10:00:00.300Z",
        "TargetUserName": "svc",
    }
    with raw_file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(dc_logon) + "\n")
    result = _invoke(env, "load-data")
    assert result.exit_code == 0
    assert "process_access_events" in result.output
    assert "collector timestamp: 1 record(s)" in result.output


def test_load_data_without_fallback_prints_no_fallback_line(loaded: Path) -> None:
    assert "collector timestamp" not in _invoke(loaded, "load-data").output


def test_load_data_single_dataset_and_unknown(env: Path) -> None:
    assert _invoke(env, "load-data", "--dataset", "ds1").exit_code == 0
    result = _invoke(env, "load-data", "--dataset", "nope")
    assert result.exit_code == 1
    assert "Unknown dataset" in result.output
    assert "Traceback" not in result.output


def test_load_data_without_raw_files(env: Path) -> None:
    cfg = yaml.safe_load(env.read_text(encoding="utf-8"))
    (Path(cfg["paths"]["raw_dir"]) / "ds1" / "ds1.json").unlink()
    result = _invoke(env, "load-data")
    assert result.exit_code == 1
    assert "run `huntloop download`" in result.output


def test_schema(loaded: Path) -> None:
    result = _invoke(loaded, "schema", "ds1")
    assert result.exit_code == 0
    assert "TABLE process_events" in result.output
    assert "TABLE raw_events" in result.output


def test_schema_missing_database(env: Path) -> None:
    result = _invoke(env, "schema", "ds1")
    assert result.exit_code == 1
    assert "Database not found" in result.output


def test_sql_prints_table(loaded: Path) -> None:
    result = _invoke(
        loaded, "sql", "ds1", "SELECT user, process_id FROM process_events ORDER BY ts"
    )
    assert result.exit_code == 0
    assert "LAB\\bob" in result.output
    assert "(2 rows" in result.output


def test_sql_error_exits_nonzero(loaded: Path) -> None:
    result = _invoke(loaded, "sql", "ds1", "DELETE FROM process_events")
    assert result.exit_code == 1
    assert "error:" in result.output


def test_sql_long_cells_and_nulls(loaded: Path) -> None:
    result = _invoke(loaded, "sql", "ds1", "SELECT raw_json, NULL AS n FROM raw_events LIMIT 1")
    assert result.exit_code == 0
    assert "..." in result.output
    assert "NULL" in result.output


def test_validate_tasks_write_hashes_then_clean(loaded: Path) -> None:
    cfg = yaml.safe_load(loaded.read_text(encoding="utf-8"))
    tasks_file = Path(cfg["paths"]["tasks_file"])
    save_tasks(tasks_file, [_task()])
    Path(cfg["paths"]["splits_file"]).write_text(
        json.dumps({"learning": ["t1"], "regression": [], "test": []}), encoding="utf-8"
    )

    before = _invoke(loaded, "validate-tasks")
    assert before.exit_code == 1
    assert "missing_hash" in before.output

    written = _invoke(loaded, "validate-tasks", "--write-hashes")
    assert written.exit_code == 0, written.output
    assert "wrote 1 hashes: t1" in written.output
    assert load_tasks(tasks_file)[0].gold_result_hash

    again = _invoke(loaded, "validate-tasks")
    assert again.exit_code == 0
    assert "OK: 1 tasks valid" in again.output


def test_validate_tasks_reports_issues(loaded: Path) -> None:
    cfg = yaml.safe_load(loaded.read_text(encoding="utf-8"))
    save_tasks(
        Path(cfg["paths"]["tasks_file"]),
        [_task(), _task(task_id="t2", gold_sql="SELECT nope FROM process_events")],
    )
    Path(cfg["paths"]["splits_file"]).write_text(
        json.dumps({"learning": ["t1", "t1"], "regression": [], "test": []}), encoding="utf-8"
    )
    result = _invoke(loaded, "validate-tasks")
    assert result.exit_code == 1
    assert "t2: sql_error" in result.output
    assert "t1: split_overlap" in result.output
    assert "Traceback" not in result.output


def test_validate_tasks_write_hashes_with_nothing_to_write(loaded: Path) -> None:
    cfg = yaml.safe_load(loaded.read_text(encoding="utf-8"))
    save_tasks(Path(cfg["paths"]["tasks_file"]), [_task(gold_sql="SELECT 1 WHERE 0")])
    Path(cfg["paths"]["splits_file"]).write_text(
        json.dumps({"learning": ["t1"], "regression": [], "test": []}), encoding="utf-8"
    )
    result = _invoke(loaded, "validate-tasks", "--write-hashes")
    assert "wrote 0 hashes: -" in result.output
    assert result.exit_code == 1


def _memory_item(item_id: str) -> MemoryItem:
    return MemoryItem(
        id=item_id,
        kind="lesson",
        title=f"title {item_id}",
        description="d",
        content="c",
        bucket="planning",
        source_traces=["run_1"],
    )


def test_list_memory_and_rollback(env: Path) -> None:
    empty = _invoke(env, "list-memory")
    assert empty.exit_code == 0
    assert "store version 0" in empty.output

    cfg = yaml.safe_load(env.read_text(encoding="utf-8"))
    with MemoryStore(Path(cfg["paths"]["store_path"])) as store:
        store.apply([_memory_item("a"), _memory_item("b")], [], "v1")
        store.apply([], ["a"], "v2")

    current = _invoke(env, "list-memory")
    assert "store version 2: 1 item(s)" in current.output
    assert "title b" in current.output
    old = _invoke(env, "list-memory", "--version", "1")
    assert "store version 1: 2 item(s)" in old.output

    rolled = _invoke(env, "rollback", "1", "--reason", "undo")
    assert rolled.exit_code == 0
    assert "new current version is 3" in rolled.output
    assert "store version 3: 2 item(s)" in _invoke(env, "list-memory").output

    bad = _invoke(env, "list-memory", "--version", "99")
    assert bad.exit_code == 1
    assert "Unknown store version" in bad.output


def test_rollback_requires_reason_and_store(env: Path) -> None:
    assert runner.invoke(app, ["rollback", "1", "--config", str(env)]).exit_code == 2
    result = _invoke(env, "rollback", "1", "--reason", "x")
    assert result.exit_code == 1
    assert "no store file" in result.output


def test_show_trace(env: Path) -> None:
    missing_store = _invoke(env, "show-trace", "run_x")
    assert missing_store.exit_code == 1

    cfg = yaml.safe_load(env.read_text(encoding="utf-8"))
    with TraceStore(Path(cfg["paths"]["store_path"])) as store:
        run_id = store.start_run("t1", "baseline", "actor-m", "refl-m", 0, ["mem_1"])
        unfinished = store.start_run("t2", "learn", "actor-m", "refl-m", 1, [])
        store.add_step(
            run_id,
            StepRecord(
                index=0,
                thought="look at tables",
                tool="list_tables",
                args={},
                observation="process_events",
                latency_ms=5.0,
                prompt_tokens=10,
                completion_tokens=2,
            ),
        )
        store.finish_run(
            run_id, [("x",)], VerificationResult(passed=False, precision=0.5, recall=1, f1=2 / 3)
        )

    result = _invoke(env, "show-trace", run_id)
    assert result.exit_code == 0
    assert "verdict: FAIL" in result.output
    assert "thought: look at tables" in result.output
    assert "retrieved: mem_1" in result.output
    assert "verdict: not finished" in _invoke(env, "show-trace", unfinished).output

    unknown = _invoke(env, "show-trace", "run_nope")
    assert unknown.exit_code == 1
    assert "Unknown run" in unknown.output


def test_missing_config_gives_clear_error(tmp_path: Path) -> None:
    result = runner.invoke(app, ["schema", "ds1", "--config", str(tmp_path / "nope.yaml")])
    assert result.exit_code == 1
    assert "Config file not found" in result.output
    assert "Traceback" not in result.output


def test_download_uses_manifest(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("data.json", "{}")
    payload = buffer.getvalue()
    cfg = yaml.safe_load(env.read_text(encoding="utf-8"))
    (Path(cfg["paths"]["raw_dir"]) / "ds1").rename(Path(cfg["paths"]["raw_dir"]) / "old")

    real_client = httpx.Client
    client_kwargs: list[dict[str, object]] = []

    def fake_client(**kwargs: object) -> httpx.Client:
        client_kwargs.append(kwargs)
        return real_client(
            transport=httpx.MockTransport(lambda _r: httpx.Response(200, content=payload))
        )

    monkeypatch.setattr("huntloop.cli.httpx.Client", fake_client)
    first = _invoke(env, "download")
    assert first.exit_code == 0, first.output
    assert client_kwargs[0]["timeout"] == 60  # download_timeout_s from the config
    assert "downloaded: ds1" in first.output
    second = _invoke(env, "download")
    assert "already downloaded" in second.output
    assert (Path(cfg["paths"]["raw_dir"]) / "ds1" / "data.json").is_file()


def test_download_failure_is_a_clean_error(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real_client = httpx.Client
    monkeypatch.setattr(
        "huntloop.cli.httpx.Client",
        lambda **_kw: real_client(transport=httpx.MockTransport(lambda _r: httpx.Response(404))),
    )
    result = _invoke(env, "download")
    assert result.exit_code == 1
    assert "Download failed" in result.output
