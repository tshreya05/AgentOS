"""Chat model interface. Ollama for real runs; a scripted fake for tests."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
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

    def __init__(self, model: str, host: str, timeout: float, num_ctx: int = 8192,
                 keep_alive: str = "30m") -> None:
        import ollama

        self.name = model
        self._client = ollama.Client(host=host, timeout=timeout)
        self._num_ctx = num_ctx
        self._keep_alive = keep_alive  # stay in memory between runs: loading takes ~10 s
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
                keep_alive=self._keep_alive,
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


class CachedModel:
    """Wraps a model with a local answer cache, so repeating a run does not repeat model calls.

    Calls run at temperature 0, so the same prompt gives the same answer: a cached reply is the
    reply the model would have given. Only successful replies are stored, keyed by a hash of the
    model name, prompts, schema and token limit. The cache file stays on this machine (it can
    hold quotes from resumes, like the run folders next to it).
    """

    def __init__(self, inner: ChatModel, path: Path) -> None:
        self.inner = inner
        self.name = inner.name
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS replies (key TEXT PRIMARY KEY, reply TEXT, created REAL)")
        self._lock = threading.Lock()
        self.hits = 0

    @property
    def calls(self) -> list[LLMCall]:
        return self.inner.calls

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], max_tokens: int = 1024
    ) -> dict[str, Any]:
        key = hashlib.sha256(json.dumps([self.name, system, user, schema, max_tokens],
                                        sort_keys=True).encode()).hexdigest()
        with self._lock:
            row = self._db.execute("SELECT reply FROM replies WHERE key = ?", (key,)).fetchone()
        if row:
            self.hits += 1
            self.calls.append(LLMCall(self.name, ok=True, duration_ms=0, error="cached"))
            return json.loads(row[0])
        reply = self.inner.complete_json(system, user, schema, max_tokens)
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO replies VALUES (?, ?, ?)",
                             (key, json.dumps(reply), time.time()))
            self._db.commit()
        return reply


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
