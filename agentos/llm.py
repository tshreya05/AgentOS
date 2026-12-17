"""Chat model interface. Ollama for real runs; a scripted fake for tests."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Protocol


class LLMError(RuntimeError):
    """The model call failed or returned something that is not a JSON object."""


@dataclass
class LLMCall:
    model: str
    ok: bool
    duration_ms: int
    prompt_tokens: int = 0
    output_tokens: int = 0
    error: str = ""


class ChatModel(Protocol):
    name: str
    calls: list[LLMCall]

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], max_tokens: int = 1024
    ) -> dict[str, Any]:
        """Return a JSON object that should match `schema` (callers still validate it).

        `max_tokens` caps the reply so a model that starts repeating itself stops.
        """
        ...


class OllamaModel:
    """A local Ollama model with JSON-schema constrained output and temperature 0."""

    def __init__(self, model: str, host: str, timeout: float, num_ctx: int = 8192) -> None:
        import ollama

        self.name = model
        self._client = ollama.Client(host=host, timeout=timeout)
        self._num_ctx = num_ctx
        self.calls: list[LLMCall] = []

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], max_tokens: int = 1024
    ) -> dict[str, Any]:
        start = time.perf_counter()
        record = LLMCall(self.name, ok=False, duration_ms=0)
        self.calls.append(record)
        try:
            reply = self._client.chat(
                model=self.name,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                format=schema,
                options={"temperature": 0, "num_ctx": self._num_ctx, "num_predict": max_tokens},
            )
            record.prompt_tokens = reply.prompt_eval_count or 0
            record.output_tokens = reply.eval_count or 0
            data = json.loads(reply.message.content)
            if not isinstance(data, dict):
                raise TypeError("model reply is not a JSON object")
            record.ok = True
            return data
        except Exception as exc:  # any client, network or JSON failure becomes an LLMError
            record.error = f"{type(exc).__name__}: {exc}"[:300]
            raise LLMError(record.error) from exc
        finally:
            record.duration_ms = round((time.perf_counter() - start) * 1000)


@dataclass
class FakeModel:
    """Returns scripted replies in order, for tests. A reply may be an exception to raise."""

    replies: list[Any]
    name: str = "fake"
    calls: list[LLMCall] = field(default_factory=list)
    prompts: list[str] = field(default_factory=list)

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], max_tokens: int = 1024
    ) -> dict[str, Any]:
        self.prompts.append(user)
        reply = self.replies.pop(0)
        ok = not isinstance(reply, Exception)
        self.calls.append(LLMCall(self.name, ok=ok, duration_ms=0))
        if not ok:
            raise reply
        return reply
