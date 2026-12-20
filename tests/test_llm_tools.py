"""Tests for tool calling, seed, thinking control and reasoning separation in the LLM client."""

from __future__ import annotations

import json

import httpx
import pytest

from huntloop.config import ModelConfig
from huntloop.llm.client import (
    ChatMessage,
    LLMError,
    OpenAICompatibleClient,
    ToolCall,
    split_thought,
)

TOOLS = [{"type": "function", "function": {"name": "run_sql", "parameters": {"type": "object"}}}]
MESSAGES = [ChatMessage(role="user", content="hi")]


def _config(**kw: object) -> ModelConfig:
    fields: dict[str, object] = {
        "base_url": "http://llm.test/v1",
        "model": "m-1",
        "api_key_env": None,
        "timeout_s": 5,
    }
    fields.update(kw)
    return ModelConfig(**fields)


def _client(message: dict[str, object], config: ModelConfig | None = None, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": message}], "usage": {"prompt_tokens": 5}},
        )

    return OpenAICompatibleClient(config or _config(), transport=httpx.MockTransport(handler))


def _tool_call(name: str = "run_sql", arguments: object = '{"query": "SELECT 1"}') -> dict:
    return {"id": "call_1", "type": "function", "function": {"name": name, "arguments": arguments}}


def test_tools_are_sent_and_tool_calls_parsed() -> None:
    seen: list[dict] = []
    message = {"role": "assistant", "content": "", "tool_calls": [_tool_call()]}
    completion = _client(message, seen=seen).complete(MESSAGES, tools=TOOLS)
    assert seen[0]["tools"] == TOOLS
    assert completion.text == ""
    assert completion.tool_calls == [
        ToolCall(id="call_1", name="run_sql", arguments='{"query": "SELECT 1"}')
    ]


def test_tool_call_with_null_content_and_dict_arguments() -> None:
    message = {"content": None, "tool_calls": [_tool_call(arguments={"query": "SELECT 2"})]}
    completion = _client(message).complete(MESSAGES, tools=TOOLS)
    assert completion.text == ""
    assert json.loads(completion.tool_calls[0].arguments) == {"query": "SELECT 2"}


def test_missing_tool_call_id_is_generated() -> None:
    call = {"type": "function", "function": {"name": "list_tables", "arguments": "{}"}}
    completion = _client({"content": "", "tool_calls": [call]}).complete(MESSAGES, tools=TOOLS)
    assert completion.tool_calls[0].id.startswith("call_")


def test_tool_call_without_name_is_malformed() -> None:
    call = {"id": "x", "function": {"name": "", "arguments": "{}"}}
    with pytest.raises(LLMError, match="Malformed"):
        _client({"content": "", "tool_calls": [call]}).complete(MESSAGES, tools=TOOLS)


def test_no_tools_key_when_tools_not_given() -> None:
    seen: list[dict] = []
    _client({"content": "ok"}, seen=seen).complete(MESSAGES)
    assert "tools" not in seen[0]
    assert "seed" not in seen[0]
    assert "reasoning_effort" not in seen[0]


def test_seed_comes_from_config() -> None:
    seen: list[dict] = []
    _client({"content": "ok"}, _config(seed=7), seen).complete(MESSAGES)
    assert seen[0]["seed"] == 7


def test_wire_format_of_assistant_tool_call_and_tool_result() -> None:
    call = ToolCall(id="c1", name="run_sql", arguments="{}")
    assistant = ChatMessage(role="assistant", content="", tool_calls=[call])
    tool = ChatMessage(role="tool", content="result", tool_call_id="c1")
    assert assistant.to_wire() == {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "run_sql", "arguments": "{}"}}
        ],
    }
    assert tool.to_wire() == {"role": "tool", "content": "result", "tool_call_id": "c1"}


@pytest.mark.parametrize(
    ("think", "control", "expected"),
    [
        (False, "ollama", "none"),
        (True, "ollama", None),
        (False, "none", None),
        (True, "none", None),
    ],
)
def test_thinking_control(think: bool, control: str, expected: str | None) -> None:
    seen: list[dict] = []
    client = _client({"content": "ok"}, _config(thinking_control=control), seen)
    client.complete(MESSAGES, think=think)
    assert seen[0].get("reasoning_effort") == expected


def test_reasoning_field_goes_to_thought_not_text() -> None:
    message = {"content": "391", "reasoning": "17*23 = 391"}
    completion = _client(message).complete(MESSAGES)
    assert completion.text == "391"
    assert completion.thought == "17*23 = 391"


def test_think_tags_are_stripped_from_content() -> None:
    message = {"content": "<think>step one</think>\n\nanswer <think>again</think>"}
    completion = _client(message).complete(MESSAGES)
    assert completion.text == "answer"
    assert completion.thought == "step one\n\nagain"


def test_reasoning_and_tags_are_combined() -> None:
    message = {"content": "<think>inline</think>done", "reasoning_content": "field"}
    completion = _client(message).complete(MESSAGES)
    assert (completion.text, completion.thought) == ("done", "field\n\ninline")


def test_unclosed_think_tag_is_all_thought() -> None:
    assert split_thought("hello <think>cut off mid") == ("hello", "cut off mid")
    assert split_thought("plain") == ("plain", "")


def test_non_text_reasoning_is_malformed() -> None:
    with pytest.raises(LLMError, match="not text"):
        _client({"content": "x", "reasoning": ["a"]}).complete(MESSAGES)
