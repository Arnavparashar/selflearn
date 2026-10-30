"""Tests for huntloop.llm.client (no network: httpx.MockTransport only)."""

from __future__ import annotations

import json

import httpx
import pytest

from huntloop.config import Config, ModelConfig
from huntloop.llm.client import ChatMessage, LLMError, OpenAICompatibleClient, make_client

MESSAGES = [ChatMessage(role="user", content="hi")]


def _config(api_key_env: str | None = None) -> ModelConfig:
    return ModelConfig(
        base_url="http://llm.test/v1/", model="m-1", api_key_env=api_key_env, timeout_s=5
    )


def _client(handler, api_key_env: str | None = None) -> OpenAICompatibleClient:
    return OpenAICompatibleClient(_config(api_key_env), transport=httpx.MockTransport(handler))


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"role": "assistant", "content": "hello"}}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 3},
        },
    )


def test_success_parse_and_request_shape() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    completion = _client(handler).complete(MESSAGES, temperature=0.2, max_tokens=50)
    assert completion.text == "hello"
    assert (completion.prompt_tokens, completion.completion_tokens) == (7, 3)
    assert completion.latency_ms >= 0
    request = seen[0]
    assert str(request.url) == "http://llm.test/v1/chat/completions"
    body = json.loads(request.content)
    assert body == {
        "model": "m-1",
        "messages": [{"role": "user", "content": "hi"}],
        "temperature": 0.2,
        "max_tokens": 50,
    }


def test_max_tokens_omitted_when_none() -> None:
    bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return _ok(request)

    _client(handler).complete(MESSAGES)
    assert "max_tokens" not in bodies[0]
    assert bodies[0]["temperature"] == 0.0


def test_auth_header_present_when_key_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_LLM_KEY", "secret-123")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    _client(handler, api_key_env="TEST_LLM_KEY").complete(MESSAGES)
    assert seen[0].headers["Authorization"] == "Bearer secret-123"


def test_auth_header_absent_when_no_key_configured() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    _client(handler).complete(MESSAGES)
    assert "Authorization" not in seen[0].headers


def test_unset_key_variable_raises_without_calling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TEST_LLM_KEY", raising=False)
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return _ok(request)

    with pytest.raises(LLMError, match="TEST_LLM_KEY"):
        _client(handler, api_key_env="TEST_LLM_KEY").complete(MESSAGES)
    assert calls == []


def test_http_500_raises() -> None:
    client = _client(lambda _r: httpx.Response(500, text="boom"))
    with pytest.raises(LLMError, match="HTTP 500"):
        client.complete(MESSAGES)


def test_timeout_raises() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMError, match="failed"):
        _client(handler).complete(MESSAGES)


def test_malformed_json_raises() -> None:
    client = _client(lambda _r: httpx.Response(200, text="not json"))
    with pytest.raises(LLMError, match="Malformed"):
        client.complete(MESSAGES)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"choices": []},
        {"choices": [{}]},
        {"choices": [{"message": {"content": None}}]},
        ["not", "an", "object"],
    ],
)
def test_unexpected_body_shapes_raise(body: object) -> None:
    client = _client(lambda _r: httpx.Response(200, json=body))
    with pytest.raises(LLMError, match="Malformed"):
        client.complete(MESSAGES)


@pytest.mark.parametrize("usage", [None, {}, {"prompt_tokens": None}])
def test_missing_usage_defaults_to_zero(usage: object) -> None:
    body: dict[str, object] = {"choices": [{"message": {"content": "ok"}}]}
    if usage is not None:
        body["usage"] = usage
    completion = _client(lambda _r: httpx.Response(200, json=body)).complete(MESSAGES)
    assert (completion.prompt_tokens, completion.completion_tokens) == (0, 0)


def test_make_client_uses_the_role_config(config: Config, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[ModelConfig] = []

    class Recorder:
        def __init__(self, model_config: ModelConfig) -> None:
            captured.append(model_config)

    monkeypatch.setattr("huntloop.llm.client.OpenAICompatibleClient", Recorder)
    make_client("actor", config)
    make_client("reflector", config)
    assert captured == [config.models.actor, config.models.reflector]


def test_make_client_returns_a_real_client(config: Config) -> None:
    assert isinstance(make_client("actor", config), OpenAICompatibleClient)
