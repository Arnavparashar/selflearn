"""Tests for the agent runtime, tools, prompt and trace completeness. No network."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from huntloop.agent.prompt import (
    PROMPT_VERSION,
    build_system_prompt,
    estimate_tokens,
    render_memory,
)
from huntloop.agent.runtime import OUTCOMES, AgentRuntime, duration_s
from huntloop.agent.tools import SUBMIT_TOOL, TOOL_SPECS, Toolbox, format_result
from huntloop.config import Config
from huntloop.llm.client import ChatMessage, Completion, LLMError, ToolCall
from huntloop.memory.models import MemoryItem
from huntloop.tasks.models import Task
from huntloop.tools.sql import ReadOnlyDatabase, SqlResult
from huntloop.traces.store import TraceStore

GOLD = "SELECT name FROM people WHERE score > 2"
RIGHT = "SELECT name FROM people WHERE score >= 4"


def call(name: str, **args: object) -> ToolCall:
    """A well-formed tool call."""
    return ToolCall(id=f"c_{name}", name=name, arguments=json.dumps(args))


def reply(*calls: ToolCall, text: str = "", thought: str = "", tokens: int = 10) -> Completion:
    """A scripted model reply."""
    return Completion(
        text=text,
        thought=thought,
        tool_calls=list(calls),
        prompt_tokens=100,
        completion_tokens=tokens,
        latency_ms=7.0,
    )


class FakeClient:
    """Plays back scripted replies (or raises scripted errors) and records every request."""

    def __init__(self, script: Sequence[Completion | Exception]) -> None:
        self._script = list(script)
        self.requests: list[dict[str, Any]] = []

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
        think: bool = False,
    ) -> Completion:
        self.requests.append(
            {
                "messages": [m.model_copy(deep=True) for m in messages],
                "temperature": temperature,
                "max_tokens": max_tokens,
                "tools": tools,
                "think": think,
            }
        )
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def task() -> Task:
    return Task(
        task_id="t1",
        dataset="sample",
        attack_tactic="TA0002",
        tier="easy",
        question="Which people scored above 2?",
        gold_sql=GOLD,
    )


@pytest.fixture
def store(tmp_path: Path):
    with TraceStore(tmp_path / "traces.sqlite") as s:
        yield s


def make_runtime(
    client: FakeClient, config: Config, store: TraceStore, sample_db: Path, **kw: Any
) -> AgentRuntime:
    return AgentRuntime(client, config, store, db_dir=sample_db.parent, batch="b1", **kw)


def with_agent(config: Config, **changes: Any) -> Config:
    return config.model_copy(update={"agent": config.agent.model_copy(update=changes)})


def with_actor(config: Config, **changes: Any) -> Config:
    actor = config.models.actor.model_copy(update=changes)
    return config.model_copy(update={"models": config.models.model_copy(update={"actor": actor})})


def lesson(item_id: str, content: str = "Filter first.") -> MemoryItem:
    return MemoryItem(
        id=item_id,
        kind="lesson",
        title=f"title {item_id}",
        description="d",
        content=content,
        bucket="reasoning",
        source_traces=["run_1"],
    )


# ---------------------------------------------------------------- outcomes


def test_pass_and_trace_is_complete(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    client = FakeClient(
        [
            reply(call("list_tables"), thought="look around"),
            reply(call("run_sql", query=RIGHT), thought="try it", tokens=20),
            reply(call(SUBMIT_TOOL, sql=RIGHT), thought="done"),
        ]
    )
    result = make_runtime(client, config, store, sample_db).run(task)

    assert result.outcome == "passed"
    assert result.passed
    assert result.steps == 3
    assert result.prompt_tokens == 300
    assert result.completion_tokens == 40
    assert result.llm_latency_ms == 21.0

    run = store.get_run(result.run_id)
    assert (run.task_id, run.batch, run.prompt_version, run.outcome) == (
        "t1",
        "b1",
        PROMPT_VERSION,
        "passed",
    )
    assert run.actor_model == config.models.actor.model
    assert run.mode == "baseline"
    assert run.retrieved_item_ids == []
    assert run.passed is True
    assert run.answer_rows == [["di"], ["ed"]]
    assert run.finished_at is not None
    assert [s.index for s in run.steps] == [1, 2, 3]
    assert [s.tool for s in run.steps] == ["list_tables", "run_sql", SUBMIT_TOOL]
    assert [s.thought for s in run.steps] == ["look around", "try it", "done"]
    assert run.steps[1].args == {"query": RIGHT}
    assert "di" in run.steps[1].observation
    assert run.steps[2].observation.startswith("Submitted. Verdict: passed.")
    for step in run.steps:
        assert step.latency_ms == 7.0
        assert step.prompt_tokens == 100
        assert step.completion_tokens > 0


def test_request_uses_config_temperature_tools_and_no_thinking(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    cfg = with_agent(config, temperature=0.3)
    client = FakeClient([reply(call(SUBMIT_TOOL, sql=RIGHT))])
    make_runtime(client, cfg, store, sample_db).run(task)
    request = client.requests[0]
    assert request["temperature"] == 0.3
    assert request["max_tokens"] == cfg.agent.max_reply_tokens
    assert request["tools"] == TOOL_SPECS
    assert request["think"] is False


def test_system_prompt_has_schema_and_never_gold(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    client = FakeClient([reply(call(SUBMIT_TOOL, sql=RIGHT))])
    make_runtime(client, config, store, sample_db).run(task)
    system, user = client.requests[0]["messages"]
    assert system.role == "system"
    assert "TABLE people" in system.content
    assert "exactly the columns" in system.content
    assert GOLD not in system.content + user.content
    assert user.content == f"Question: {task.question}"


def test_wrong_result(config: Config, store: TraceStore, sample_db: Path, task: Task) -> None:
    client = FakeClient([reply(call(SUBMIT_TOOL, sql="SELECT name FROM people"))])
    result = make_runtime(client, config, store, sample_db).run(task)
    assert result.outcome == "wrong_result"
    assert not result.passed
    run = store.get_run(result.run_id)
    assert run.outcome == "wrong_result"
    assert run.passed is False
    assert run.recall == 1.0
    assert run.precision < 1.0


def test_submit_sql_error(config: Config, store: TraceStore, sample_db: Path, task: Task) -> None:
    client = FakeClient([reply(call(SUBMIT_TOOL, sql="SELECT nope FROM people"))])
    result = make_runtime(client, config, store, sample_db).run(task)
    assert result.outcome == "submit_sql_error"
    run = store.get_run(result.run_id)
    assert run.passed is False
    assert run.answer_rows == []
    assert "failed to run" in run.steps[0].observation


def test_non_select_submission_is_a_sql_error(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    client = FakeClient([reply(call(SUBMIT_TOOL, sql="DELETE FROM people"))])
    result = make_runtime(client, config, store, sample_db).run(task)
    assert result.outcome == "submit_sql_error"


def test_step_limit(config: Config, store: TraceStore, sample_db: Path, task: Task) -> None:
    cfg = with_agent(config, max_steps=2)
    client = FakeClient([reply(call("list_tables")), reply(call("list_tables"))])
    result = make_runtime(client, cfg, store, sample_db).run(task)
    assert result.outcome == "step_limit"
    assert result.steps == 2
    assert len(client.requests) == 2
    run = store.get_run(result.run_id)
    assert run.outcome == "step_limit"
    assert run.passed is False
    assert run.answer_rows == []


def test_sql_error_becomes_observation_and_run_continues(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    client = FakeClient(
        [
            reply(call("run_sql", query="SELECT nope FROM people")),
            reply(call(SUBMIT_TOOL, sql=RIGHT)),
        ]
    )
    result = make_runtime(client, config, store, sample_db).run(task)
    assert result.outcome == "passed"
    steps = store.get_run(result.run_id).steps
    assert steps[0].observation.startswith("SQL error:")
    second_request = client.requests[1]["messages"]
    assert second_request[-1].role == "tool"
    assert second_request[-1].content.startswith("SQL error:")
    assert second_request[-2].tool_calls is not None


@pytest.mark.parametrize(
    ("bad", "expected"),
    [
        (ToolCall(id="x", name="run_sql", arguments="{not json"), "not valid JSON"),
        (ToolCall(id="x", name="run_sql", arguments="[1]"), "must be a JSON object"),
        (ToolCall(id="x", name="drop_tables", arguments="{}"), "unknown tool 'drop_tables'"),
        (ToolCall(id="x", name="run_sql", arguments="{}"), "needs a string argument 'query'"),
        (ToolCall(id="x", name=SUBMIT_TOOL, arguments="{}"), "needs a string argument 'sql'"),
        (ToolCall(id="x", name="describe_table", arguments="{}"), "needs a string argument"),
    ],
)
def test_malformed_tool_call_is_an_error_observation(
    config: Config,
    store: TraceStore,
    sample_db: Path,
    task: Task,
    bad: ToolCall,
    expected: str,
) -> None:
    client = FakeClient([reply(bad), reply(call(SUBMIT_TOOL, sql=RIGHT))])
    result = make_runtime(client, config, store, sample_db).run(task)
    assert result.outcome == "passed"
    first = store.get_run(result.run_id).steps[0]
    assert first.tool == bad.name
    assert expected in first.observation


def test_blank_arguments_mean_no_arguments(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    blank = ToolCall(id="x", name="list_tables", arguments="")
    client = FakeClient([reply(blank), reply(call(SUBMIT_TOOL, sql=RIGHT))])
    make_runtime(client, config, store, sample_db).run(task)
    assert client.requests[1]["messages"][-1].content == "people"


def test_no_tool_call_gets_a_nudge(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    client = FakeClient([reply(text="I think it is di."), reply(call(SUBMIT_TOOL, sql=RIGHT))])
    result = make_runtime(client, config, store, sample_db).run(task)
    assert result.outcome == "passed"
    first = store.get_run(result.run_id).steps[0]
    assert first.tool == "(none)"
    last = client.requests[1]["messages"]
    assert last[-2] == ChatMessage(role="assistant", content="I think it is di.")
    assert last[-1].role == "user"
    assert "did not call a tool" in last[-1].content


def test_only_first_tool_call_runs(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    both = reply(call("list_tables"), call(SUBMIT_TOOL, sql=RIGHT))
    client = FakeClient([both, reply(call(SUBMIT_TOOL, sql=RIGHT))])
    result = make_runtime(client, config, store, sample_db).run(task)
    first = store.get_run(result.run_id).steps[0]
    assert first.tool == "list_tables"
    assert "Only the first tool call was run" in first.observation
    assert result.outcome == "passed"


def test_llm_error_ends_the_run(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    client = FakeClient([reply(call("list_tables")), LLMError("HTTP 500")])
    result = make_runtime(client, config, store, sample_db).run(task)
    assert result.outcome == "llm_error"
    run = store.get_run(result.run_id)
    assert run.outcome == "llm_error"
    assert run.steps[-1].tool == "(llm_error)"
    assert "HTTP 500" in run.steps[-1].observation


def test_context_budget_stop_before_calling_the_model(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    cfg = with_actor(with_agent(config, max_reply_tokens=100), context_tokens=500)
    client = FakeClient([])  # an empty script would raise if the model were called
    result = make_runtime(client, cfg, store, sample_db).run(task)
    assert result.outcome == "context_budget"
    assert client.requests == []
    step = store.get_run(result.run_id).steps[0]
    assert step.tool == "(context_budget)"
    assert "does not fit" in step.observation


def test_context_budget_stop_after_a_large_prompt_report(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    """The model's own token count counts, not only the character estimate."""
    cfg = with_actor(with_agent(config, max_reply_tokens=100), context_tokens=9000)
    big = Completion(
        text="",
        tool_calls=[call("list_tables")],
        prompt_tokens=8950,
        completion_tokens=5,
        latency_ms=1.0,
    )
    client = FakeClient([big])
    result = make_runtime(client, cfg, store, sample_db).run(task)
    assert result.outcome == "context_budget"
    assert len(client.requests) == 1


def test_no_context_limit_configured_never_stops(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    cfg = with_actor(config, context_tokens=None)
    client = FakeClient([reply(call(SUBMIT_TOOL, sql=RIGHT))])
    assert make_runtime(client, cfg, store, sample_db).run(task).outcome == "passed"


def test_failing_gold_query_raises(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    broken = task.model_copy(update={"gold_sql": "SELECT nope FROM people"})
    with pytest.raises(RuntimeError, match="Gold query of t1 failed"):
        make_runtime(FakeClient([]), config, store, sample_db).run(broken)


def test_every_outcome_is_declared() -> None:
    assert set(OUTCOMES) == {
        "passed",
        "wrong_result",
        "submit_sql_error",
        "step_limit",
        "context_budget",
        "llm_error",
    }


# ---------------------------------------------------------------- thinking


def test_thought_is_logged_but_never_sent_back(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    client = FakeClient(
        [
            reply(call("list_tables"), text="Checking.", thought="SECRET-REASONING"),
            reply(call(SUBMIT_TOOL, sql=RIGHT)),
        ]
    )
    result = make_runtime(client, config, store, sample_db).run(task)
    assert store.get_run(result.run_id).steps[0].thought == "SECRET-REASONING"
    history = client.requests[1]["messages"]
    assert all("SECRET-REASONING" not in m.content for m in history)
    assert history[2].content == "Checking."


# ---------------------------------------------------------------- memory


def test_memory_is_rendered_and_recorded(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    client = FakeClient([reply(call(SUBMIT_TOOL, sql=RIGHT))])
    runtime = make_runtime(client, config, store, sample_db, memory_version=3)
    result = runtime.run(task, memory=[lesson("mem_1", "Use DISTINCT."), lesson("mem_2")])
    system = client.requests[0]["messages"][0].content
    assert "Notes from earlier tasks" in system
    assert "- title mem_1: Use DISTINCT." in system
    run = store.get_run(result.run_id)
    assert run.retrieved_item_ids == ["mem_1", "mem_2"]
    assert run.memory_version == 3


def test_memory_section_is_omitted_when_empty(
    config: Config, store: TraceStore, sample_db: Path, task: Task
) -> None:
    client = FakeClient([reply(call(SUBMIT_TOOL, sql=RIGHT))])
    make_runtime(client, config, store, sample_db).run(task)
    assert "Notes from earlier tasks" not in client.requests[0]["messages"][0].content


def test_render_memory_stays_within_budget() -> None:
    items = [lesson("a", "x" * 400), lesson("b", "y" * 400), lesson("c", "short")]
    section, ids = render_memory(items, token_budget=150)
    assert estimate_tokens(section) <= 150
    assert ids == ["a", "c"]  # b would overflow; the smaller c still fits
    assert "yyyy" not in section


def test_render_memory_empty_cases() -> None:
    assert render_memory([], 1000) == ("", [])
    assert render_memory([lesson("a", "x" * 4000)], 100) == ("", [])


def test_render_memory_renders_a_skill() -> None:
    skill = MemoryItem(
        id="s1",
        kind="skill",
        title="Parent chain",
        description="d",
        content="SELECT {a} FROM {b}",
        bucket="planning",
        source_traces=["run_1"],
        params=["a", "b"],
        sql_template="SELECT {a} FROM {b}",
    )
    section, ids = render_memory([skill], 500)
    assert "Skill 'Parent chain' (parameters: a, b): SELECT {a} FROM {b}" in section
    assert ids == ["s1"]


def test_build_system_prompt_with_and_without_memory() -> None:
    assert "Notes from" not in build_system_prompt("TABLE t")
    assert "NOTE-X" in build_system_prompt("TABLE t", "\nNOTE-X\n")
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcde") == 2


# ---------------------------------------------------------------- tools


@pytest.fixture
def toolbox(sample_db: Path):
    with ReadOnlyDatabase(sample_db, max_rows=3, timeout_s=5) as db:
        yield Toolbox(db, max_chars=300)


def test_list_and_describe(toolbox: Toolbox) -> None:
    assert toolbox.execute("list_tables", {}) == "people"
    assert toolbox.execute("describe_table", {"table": "people"}).splitlines() == [
        "id INTEGER",
        "name TEXT",
        "score REAL",
    ]
    assert toolbox.execute("describe_table", {"table": "nope"}).startswith("Error: Unknown table")


def test_sample_rows(toolbox: Toolbox) -> None:
    assert "ann" in toolbox.execute("sample_rows", {"table": "people"})
    capped = toolbox.execute("sample_rows", {"table": "people", "n": 50})
    assert "(3+ rows, result cap reached)" in capped
    assert toolbox.execute("sample_rows", {"table": "nope"}).startswith("Error:")
    assert toolbox.execute("sample_rows", {"table": "people", "n": "x"}).startswith("Error:")
    assert toolbox.execute("sample_rows", {"table": "people", "n": True}).startswith("Error:")
    assert toolbox.execute("sample_rows", {"n": 2}).startswith("Error:")


def test_run_sql_and_unknown_tool(toolbox: Toolbox) -> None:
    assert toolbox.execute("run_sql", {"query": "SELECT 1 AS one"}) == "one\n1\n(1 rows)"
    assert toolbox.execute("run_sql", {"query": "  "}).startswith("Error:")
    assert toolbox.execute("nope", {}) == "Error: unknown tool 'nope'."


def test_describe_table_output_is_capped(sample_db: Path) -> None:
    with ReadOnlyDatabase(sample_db, max_rows=3, timeout_s=5) as db:
        out = Toolbox(db, max_chars=10).execute("describe_table", {"table": "people"})
    assert out.endswith("...[cut]")


def test_format_result_caps_characters_and_shortens_cells() -> None:
    long_cell = "z" * 500
    result = SqlResult(columns=["c"], rows=[(long_cell,), ("b" * 150,), ("x",)])
    text = format_result(result, max_chars=260)
    assert "z" * 200 + "..." in text
    assert "z" * 201 not in text
    assert "rows shown; output cut at 260 characters" in text
    assert len(text) < 400


def test_format_result_cells_and_empty() -> None:
    result = SqlResult(columns=["a", "b"], rows=[(None, b"\x01"), (1, "x\ny")])
    assert format_result(result, 1000) == "a | b\nNULL | 01\n1 | x y\n(2 rows)"
    assert format_result(SqlResult(columns=["a"]), 1000) == "a\n(0 rows)"
    assert format_result(SqlResult(error="boom"), 1000) == "SQL error: boom"


def test_tool_specs_name_every_tool() -> None:
    names = [spec["function"]["name"] for spec in TOOL_SPECS]
    assert names == ["list_tables", "describe_table", "sample_rows", "run_sql", SUBMIT_TOOL]


# ---------------------------------------------------------------- misc


def test_duration_s() -> None:
    assert duration_s("2026-01-01T00:00:00+00:00", "2026-01-01T00:01:30+00:00") == 90.0
    assert duration_s("2026-01-01T00:00:00+00:00", None) == 0.0
