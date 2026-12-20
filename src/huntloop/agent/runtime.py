"""The agent loop: solve one task with read-only SQL tools (PRD C3, A1 to A4, V1 to V3).

Each model call produces at most one executed tool call. A run ends with exactly one outcome:

``passed``            the submitted SELECT returned the gold result
``wrong_result``      it ran but returned a different result
``submit_sql_error``  the submitted statement failed to run
``step_limit``        the agent used all its steps without submitting
``context_budget``    the next prompt would not fit in the model's context window
``llm_error``         the model call failed or returned something unusable
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel

from huntloop.agent.prompt import (
    PROMPT_VERSION,
    build_system_prompt,
    estimate_tokens,
    render_memory,
)
from huntloop.agent.tools import EXPLORE_TOOLS, SUBMIT_TOOL, TOOL_SPECS, Toolbox, format_result
from huntloop.config import Config
from huntloop.llm.client import ChatMessage, Completion, LLMClient, LLMError, ToolCall
from huntloop.memory.models import MemoryItem
from huntloop.tasks.models import Task
from huntloop.tools.sql import ReadOnlyDatabase, SqlValue
from huntloop.traces.store import Mode, StepRecord, TraceStore
from huntloop.verify import VerificationResult, verify

Outcome = Literal[
    "passed",
    "wrong_result",
    "submit_sql_error",
    "step_limit",
    "context_budget",
    "llm_error",
]
OUTCOMES: tuple[str, ...] = get_args(Outcome)

Answer = tuple[list[tuple[SqlValue, ...]], VerificationResult]  # submitted rows and their verdict

_TOOLS_TOKENS = estimate_tokens(json.dumps(TOOL_SPECS))
_NO_TOOL_NUDGE = (
    "You did not call a tool. Reply with exactly one tool call: explore with run_sql, or "
    "finish with submit_answer."
)
_FAILED = VerificationResult(passed=False, precision=0.0, recall=0.0, f1=0.0)


@dataclass
class _Totals:
    """Running sums for one run."""

    steps: int = 0
    prompt: int = 0
    completion: int = 0
    latency_ms: float = 0.0


class RunResult(BaseModel):
    """Summary of one finished run."""

    run_id: str
    task_id: str
    outcome: Outcome
    passed: bool
    steps: int
    prompt_tokens: int
    completion_tokens: int
    llm_latency_ms: float
    wall_s: float


def _message_tokens(messages: Sequence[ChatMessage]) -> int:
    """Estimate the prompt tokens of a conversation, tool definitions included."""
    chars = 0
    for message in messages:
        chars += len(message.content)
        for call in message.tool_calls or []:
            chars += len(call.name) + len(call.arguments)
    return -(-chars // 4) + _TOOLS_TOKENS


class AgentRuntime:
    """Runs tasks one at a time and records every run in the trace store."""

    def __init__(
        self,
        client: LLMClient,
        config: Config,
        store: TraceStore,
        *,
        db_dir: Path | None = None,
        mode: Mode = "baseline",
        batch: str = "",
        memory_version: int = 0,
    ) -> None:
        """Create a runtime.

        Args:
            client: The actor model client.
            config: Application configuration (limits, model ids, paths).
            store: Where runs and steps are written.
            db_dir: Folder with the ``<dataset>.sqlite`` files; defaults to the configured one.
            mode: Evaluation mode recorded on each run.
            batch: Batch name recorded on each run.
            memory_version: Memory store version recorded on each run.
        """
        self._client = client
        self._config = config
        self._store = store
        self._db_dir = db_dir if db_dir is not None else config.paths.db_dir
        self._mode: Mode = mode
        self._batch = batch
        self._memory_version = memory_version

    def run(self, task: Task, memory: Sequence[MemoryItem] = ()) -> RunResult:
        """Solve one task.

        Args:
            task: The task. Its gold SQL is run once by the harness to verify a submission and
                is never shown to the model.
            memory: Memory items to put in the prompt, best first. They are rendered within
                ``memory_token_budget``; the baseline passes none and the section is omitted.

        Returns:
            The run summary. The full trace is in the store.

        Raises:
            RuntimeError: If the task's gold query does not run.
        """
        cfg = self._config
        started = time.monotonic()
        with ReadOnlyDatabase(
            self._db_dir / f"{task.dataset}.sqlite",
            cfg.agent.max_result_rows,
            cfg.agent.query_timeout_s,
        ) as db:
            gold = db.run_sql(task.gold_sql)
            if gold.error is not None:
                msg = f"Gold query of {task.task_id} failed: {gold.error}"
                raise RuntimeError(msg)
            memory_section, memory_ids = render_memory(memory, cfg.agent.memory_token_budget)
            messages = [
                ChatMessage(
                    role="system",
                    content=build_system_prompt(db.schema_summary(), memory_section),
                ),
                ChatMessage(role="user", content=f"Question: {task.question}"),
            ]
            run_id = self._store.start_run(
                task.task_id,
                self._mode,
                cfg.models.actor.model,
                cfg.models.reflector.model,
                self._memory_version,
                memory_ids,
                batch=self._batch,
                prompt_version=PROMPT_VERSION,
            )
            outcome, answer, totals = self._loop(run_id, task, db, gold.rows, messages)
        verification = answer[1] if answer is not None else _FAILED
        self._store.finish_run(
            run_id, answer[0] if answer is not None else [], verification, outcome=outcome
        )
        return RunResult(
            run_id=run_id,
            task_id=task.task_id,
            outcome=outcome,
            passed=verification.passed,
            steps=totals.steps,
            prompt_tokens=totals.prompt,
            completion_tokens=totals.completion,
            llm_latency_ms=totals.latency_ms,
            wall_s=time.monotonic() - started,
        )

    def _loop(
        self,
        run_id: str,
        task: Task,
        db: ReadOnlyDatabase,
        gold_rows: Sequence[Sequence[object]],
        messages: list[ChatMessage],
    ) -> tuple[Outcome, Answer | None, _Totals]:
        """Run the model/tool loop until the run ends.

        Returns:
            ``(outcome, answer, totals)``; ``answer`` is the submitted rows with their
            verification, or None if no result was submitted.
        """
        cfg = self._config
        actor = cfg.models.actor
        toolbox = Toolbox(db, cfg.agent.max_observation_chars)
        totals = _Totals()
        last_seen = 0  # prompt + reply tokens the model reported on the previous call

        for index in range(1, cfg.agent.max_steps + 1):
            if actor.context_tokens is not None:
                needed = max(_message_tokens(messages), last_seen)
                if needed > actor.context_tokens - cfg.agent.max_reply_tokens:
                    self._note(
                        run_id,
                        index,
                        totals,
                        "(context_budget)",
                        f"Stopped: the next prompt needs about {needed} tokens, which "
                        f"does not fit in the {actor.context_tokens}-token context.",
                    )
                    return "context_budget", None, totals
            try:
                completion = self._client.complete(
                    messages,
                    temperature=cfg.agent.temperature,
                    max_tokens=cfg.agent.max_reply_tokens,
                    tools=TOOL_SPECS,
                    think=False,
                )
            except LLMError as exc:
                self._note(run_id, index, totals, "(llm_error)", f"LLM error: {exc}")
                return "llm_error", None, totals
            last_seen = completion.prompt_tokens + completion.completion_tokens

            call = completion.tool_calls[0] if completion.tool_calls else None
            args, error = self._parse_args(call)
            finish: tuple[Outcome, Answer | None] | None = None
            if call is None:
                tool, observation = "(none)", _NO_TOOL_NUDGE
            elif error is not None:
                tool, observation = call.name, error
            elif call.name == SUBMIT_TOOL:
                tool = SUBMIT_TOOL
                observation, finish = self._submit(args, db, gold_rows, task)
            elif call.name in EXPLORE_TOOLS:
                tool, observation = call.name, toolbox.execute(call.name, args)
            else:
                tool = call.name
                observation = (
                    f"Error: unknown tool '{call.name}'. Available tools: "
                    f"{', '.join([*EXPLORE_TOOLS, SUBMIT_TOOL])}."
                )
            if call is not None and len(completion.tool_calls) > 1:
                observation += "\n(Only the first tool call was run. Call one tool per step.)"

            self._record(run_id, index, completion, tool, args if call else {}, observation, totals)
            if finish is not None:
                return finish[0], finish[1], totals
            self._extend(messages, completion, call, observation)
        return "step_limit", None, totals

    @staticmethod
    def _parse_args(call: ToolCall | None) -> tuple[dict[str, object], str | None]:
        """Parse a tool call's JSON arguments.

        Returns:
            ``(args, error)``; ``error`` is an observation text when the arguments are not a
            JSON object.
        """
        if call is None:
            return {}, None
        try:
            parsed = json.loads(call.arguments) if call.arguments.strip() else {}
        except json.JSONDecodeError as exc:
            return {}, f"Error: the arguments of {call.name} are not valid JSON ({exc.msg})."
        if not isinstance(parsed, dict):
            return {}, f"Error: the arguments of {call.name} must be a JSON object."
        return parsed, None

    def _submit(
        self,
        args: dict[str, object],
        db: ReadOnlyDatabase,
        gold_rows: Sequence[Sequence[object]],
        task: Task,
    ) -> tuple[str, tuple[Outcome, Answer | None] | None]:
        """Run and verify a submitted SELECT.

        Returns:
            ``(observation, finish)``; ``finish`` is None when the arguments were unusable (the
            run goes on) and otherwise the outcome and answer that end the run.
        """
        sql = args.get("sql")
        if not isinstance(sql, str) or not sql.strip():
            return "Error: submit_answer needs a string argument 'sql'.", None
        result = db.run_sql(sql)
        if result.error is not None:
            return f"Submitted SQL failed to run: {result.error}", ("submit_sql_error", None)
        rows = [tuple(row) for row in result.rows]
        verdict = verify(rows, gold_rows, ordered=task.ordered)
        outcome: Outcome = "passed" if verdict.passed else "wrong_result"
        text = format_result(result, self._config.agent.max_observation_chars)
        return f"Submitted. Verdict: {outcome}.\n{text}", (outcome, (rows, verdict))

    def _record(
        self,
        run_id: str,
        index: int,
        completion: Completion,
        tool: str,
        args: dict[str, object],
        observation: str,
        totals: _Totals,
    ) -> None:
        """Write one step to the trace and update the run totals."""
        self._store.add_step(
            run_id,
            StepRecord(
                index=index,
                thought=completion.thought,
                tool=tool,
                args=args,
                observation=observation,
                latency_ms=completion.latency_ms,
                prompt_tokens=completion.prompt_tokens,
                completion_tokens=completion.completion_tokens,
            ),
        )
        totals.steps += 1
        totals.prompt += completion.prompt_tokens
        totals.completion += completion.completion_tokens
        totals.latency_ms += completion.latency_ms

    def _note(self, run_id: str, index: int, totals: _Totals, tool: str, observation: str) -> None:
        """Record a terminal step that is not a tool call (no model reply behind it)."""
        self._store.add_step(
            run_id,
            StepRecord(
                index=index,
                thought="",
                tool=tool,
                args={},
                observation=observation,
                latency_ms=0.0,
                prompt_tokens=0,
                completion_tokens=0,
            ),
        )
        totals.steps += 1

    @staticmethod
    def _extend(
        messages: list[ChatMessage],
        completion: Completion,
        call: ToolCall | None,
        observation: str,
    ) -> None:
        """Append the model's reply and the observation to the conversation.

        Reasoning is never added: only the reply text and the executed tool call are.
        """
        if call is None:
            messages.append(ChatMessage(role="assistant", content=completion.text))
            messages.append(ChatMessage(role="user", content=observation))
            return
        messages.append(ChatMessage(role="assistant", content=completion.text, tool_calls=[call]))
        messages.append(ChatMessage(role="tool", content=observation, tool_call_id=call.id))


def duration_s(started_at: str, finished_at: str | None) -> float:
    """Seconds between two ISO timestamps from the trace store.

    Args:
        started_at: Start time.
        finished_at: Finish time; None for an unfinished run.

    Returns:
        The duration, or 0.0 if the run never finished.
    """
    if finished_at is None:
        return 0.0
    return (
        datetime.fromisoformat(finished_at) - datetime.fromisoformat(started_at)
    ).total_seconds()
