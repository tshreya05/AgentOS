"""Settings from the environment, with .env as a fallback. No secrets are needed for Ollama."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass(frozen=True)
class Settings:
    llm_provider: str = "ollama"
    ollama_host: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:7b"
    llm_timeout: float = 300.0
    approved_dir: Path = ROOT / "data"


def load_settings(env_file: Path = ROOT / ".env") -> Settings:
    file_values = _dotenv(env_file)

    def get(key: str, default: str) -> str:
        return os.environ.get(key) or file_values.get(key) or default

    d = Settings()
    provider = get("LLM_PROVIDER", d.llm_provider)
    if provider != "ollama":
        raise ValueError(f"LLM_PROVIDER={provider!r} is not supported; AgentOS uses local Ollama")
    return Settings(
        llm_provider=provider,
        ollama_host=get("OLLAMA_HOST", d.ollama_host),
        llm_model=get("LLM_MODEL", d.llm_model),
        llm_timeout=float(get("LLM_TIMEOUT", str(d.llm_timeout))),
        approved_dir=(ROOT / get("AGENTOS_APPROVED_DIR", "data")).resolve(),
    )
