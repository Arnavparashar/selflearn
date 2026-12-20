"""A thin client for OpenAI-compatible chat endpoints.

Ollama and the NVIDIA API both expose ``POST {base_url}/chat/completions``, so one client serves
both the actor and the reflector. Endpoints, model ids and key variable names come from config.

The client supports tool calling (a ``tools`` list in, parsed ``tool_calls`` out) and separates a
thinking model's reasoning from its reply: reasoning goes to ``Completion.thought`` and is never
part of ``Completion.text``, so callers can log it without sending it back as history.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from collections.abc import Sequence
from typing import Any, Literal, Protocol

import httpx
from pydantic import BaseModel

from huntloop.config import Config, ModelConfig

_ERROR_BODY_CHARS = 200
_THINK_BLOCK = re.compile(r"<think>(.*?)</think>", re.DOTALL)
_THINK_OPEN = re.compile(r"<think>(.*)\Z", re.DOTALL)


class LLMError(Exception):
    """Raised when a model call fails or returns an unusable response."""


class ToolCall(BaseModel):
    """A tool call requested by the model: a name and its raw JSON argument text."""

    id: str
    name: str
    arguments: str


class ChatMessage(BaseModel):
    """One chat message.

    An assistant message may carry ``tool_calls``; a ``tool`` message answers one of them and
    carries its ``tool_call_id``.
    """

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None

    def to_wire(self) -> dict[str, object]:
        """Build the OpenAI-format dict for this message (unset fields are left out).

        Returns:
            A dict ready to put in the request's ``messages`` list.
        """
        wire: dict[str, object] = {"role": self.role, "content": self.content}
        if self.tool_calls:
            wire["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": call.arguments},
                }
                for call in self.tool_calls
            ]
        if self.tool_call_id is not None:
            wire["tool_call_id"] = self.tool_call_id
        return wire


class Completion(BaseModel):
    """A model reply with usage and timing.

    ``text`` is the reply without any reasoning. Reasoning (a ``reasoning`` field from the server
    or ``<think>`` blocks in the content) is kept apart in ``thought``.
    """

    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    thought: str = ""
    tool_calls: list[ToolCall] = []


class LLMClient(Protocol):
    """Anything that can complete a chat."""

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
        think: bool = False,
    ) -> Completion:
        """Send a chat and return the reply."""
        ...


def split_thought(content: str) -> tuple[str, str]:
    """Separate ``<think>`` text from a reply.

    Args:
        content: Reply text that may contain ``<think>...</think>`` blocks, or an unclosed
            ``<think>`` when generation was cut off.

    Returns:
        ``(text, thought)``: the reply without reasoning, and the reasoning text.
    """
    thoughts = [m.strip() for m in _THINK_BLOCK.findall(content)]
    rest = _THINK_BLOCK.sub("", content)
    unclosed = _THINK_OPEN.search(rest)
    if unclosed is not None:
        thoughts.append(unclosed.group(1).strip())
        rest = rest[: unclosed.start()]
    return rest.strip(), "\n\n".join(t for t in thoughts if t)


def _parse_tool_calls(raw: object) -> list[ToolCall]:
    """Read ``message.tool_calls`` from a response.

    Args:
        raw: The ``tool_calls`` value (a list, or missing).

    Returns:
        The calls in order; arguments are kept as JSON text.

    Raises:
        ValueError: If an entry has no function name.
    """
    calls: list[ToolCall] = []
    for entry in raw if isinstance(raw, list) else []:
        function = entry["function"]
        name = function["name"]
        arguments = function.get("arguments", "")
        if not isinstance(name, str) or not name:
            msg = "tool call without a name"
            raise ValueError(msg)
        if not isinstance(arguments, str):
            arguments = json.dumps(arguments)
        call_id = str(entry.get("id") or f"call_{uuid.uuid4().hex[:8]}")
        calls.append(ToolCall(id=call_id, name=name, arguments=arguments))
    return calls


class OpenAICompatibleClient:
    """Client for ``/chat/completions`` on an OpenAI-compatible server."""

    def __init__(
        self, model_config: ModelConfig, *, transport: httpx.BaseTransport | None = None
    ) -> None:
        """Create a client.

        Args:
            model_config: Endpoint, model id, key variable name and timeout.
            transport: HTTP transport override, used by tests.
        """
        self._config = model_config
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        """Build request headers, adding the bearer token when a key variable is configured.

        Raises:
            LLMError: If a key variable is configured but not set.
        """
        headers = {"Content-Type": "application/json"}
        env_name = self._config.api_key_env
        if env_name is not None:
            key = os.environ.get(env_name)
            if not key:
                msg = f"Environment variable {env_name} is not set"
                raise LLMError(msg)
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
        think: bool = False,
    ) -> Completion:
        """Send a chat and return the reply.

        Args:
            messages: The conversation so far.
            temperature: Sampling temperature.
            max_tokens: Cap on generated tokens; omitted from the request when None.
            tools: OpenAI-format tool definitions; omitted from the request when empty.
            think: Whether a thinking model may think. When false and the model config sets
                ``thinking_control: ollama``, the request carries ``reasoning_effort: "none"``,
                which Ollama's OpenAI-compatible endpoint honours (its ``think`` field is
                ignored there). With ``thinking_control: none`` nothing is sent.

        Returns:
            The reply text, any reasoning (``thought``), parsed tool calls, token counts
            (0 if the server omits them) and latency.

        Raises:
            LLMError: On a missing key, HTTP error, timeout, or malformed response.
        """
        payload: dict[str, object] = {
            "model": self._config.model,
            "messages": [m.to_wire() for m in messages],
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if self._config.seed is not None:
            payload["seed"] = self._config.seed
        if tools:
            payload["tools"] = list(tools)
        if not think and self._config.thinking_control == "ollama":
            payload["reasoning_effort"] = "none"
        url = self._config.base_url.rstrip("/") + "/chat/completions"
        headers = self._headers()

        start = time.monotonic()
        try:
            with httpx.Client(timeout=self._config.timeout_s, transport=self._transport) as http:
                response = http.post(url, json=payload, headers=headers)
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            body = exc.response.text[:_ERROR_BODY_CHARS]
            msg = f"HTTP {exc.response.status_code} from {url}: {body}"
            raise LLMError(msg) from exc
        except httpx.HTTPError as exc:
            msg = f"Request to {url} failed: {exc!r}"
            raise LLMError(msg) from exc
        latency_ms = (time.monotonic() - start) * 1000

        try:
            body = response.json()
            message = body["choices"][0]["message"]
            text = message.get("content")
            reasoning = message.get("reasoning") or message.get("reasoning_content") or ""
            tool_calls = _parse_tool_calls(message.get("tool_calls"))
            usage = body.get("usage") or {}
            prompt_tokens = int(usage.get("prompt_tokens") or 0)
            completion_tokens = int(usage.get("completion_tokens") or 0)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            msg = f"Malformed response from {url}"
            raise LLMError(msg) from exc
        if text is None and tool_calls:
            text = ""
        if not isinstance(text, str) or not isinstance(reasoning, str):
            msg = f"Malformed response from {url}: reply content is not text"
            raise LLMError(msg)
        text, inline_thought = split_thought(text)
        thought = "\n\n".join(t for t in (reasoning.strip(), inline_thought) if t)
        return Completion(
            text=text,
            thought=thought,
            tool_calls=tool_calls,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
        )


def make_client(role: Literal["actor", "reflector"], config: Config) -> LLMClient:
    """Build the client for a model role.

    Args:
        role: Which model to use.
        config: Application configuration.

    Returns:
        A client for that role's endpoint.
    """
    model_config = config.models.actor if role == "actor" else config.models.reflector
    return OpenAICompatibleClient(model_config)
