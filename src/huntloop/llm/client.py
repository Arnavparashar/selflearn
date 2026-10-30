"""A thin client for OpenAI-compatible chat endpoints.

Ollama and the NVIDIA API both expose ``POST {base_url}/chat/completions``, so one client serves
both the actor and the reflector. Endpoints, model ids and key variable names come from config.
"""

from __future__ import annotations

import os
import time
from collections.abc import Sequence
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel

from huntloop.config import Config, ModelConfig

_ERROR_BODY_CHARS = 200


class LLMError(Exception):
    """Raised when a model call fails or returns an unusable response."""


class ChatMessage(BaseModel):
    """One chat message."""

    role: Literal["system", "user", "assistant"]
    content: str


class Completion(BaseModel):
    """A model reply with usage and timing."""

    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float


class LLMClient(Protocol):
    """Anything that can complete a chat."""

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Completion:
        """Send a chat and return the reply."""
        ...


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
    ) -> Completion:
        """Send a chat and return the reply.

        Args:
            messages: The conversation so far.
            temperature: Sampling temperature.
            max_tokens: Cap on generated tokens; omitted from the request when None.

        Returns:
            The reply text, token counts (0 if the server omits them) and latency.

        Raises:
            LLMError: On a missing key, HTTP error, timeout, or malformed response.
        """
        payload: dict[str, object] = {
            "model": self._config.model,
            "messages": [m.model_dump() for m in messages],
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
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
            text = body["choices"][0]["message"]["content"]
            usage = body.get("usage") or {}
            prompt_tokens = int(usage.get("prompt_tokens") or 0)
            completion_tokens = int(usage.get("completion_tokens") or 0)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            msg = f"Malformed response from {url}"
            raise LLMError(msg) from exc
        if not isinstance(text, str):
            msg = f"Malformed response from {url}: reply content is not text"
            raise LLMError(msg)
        return Completion(
            text=text,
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
