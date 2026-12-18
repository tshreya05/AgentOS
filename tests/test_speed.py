"""The speed-ups must not change results: cached answers, fewer and shorter model calls."""

from datetime import date
from pathlib import Path

import pytest

from agentos.agents.hybrid import _schema
from agentos.agents.planning import build_study_plan
from agentos.llm import CachedModel, FakeModel, LLMError
from agentos.schemas import GapAnalysis

PAIRS = Path(__file__).resolve().parents[1] / "eval" / "pairs"


def test_cache_returns_the_same_answer_without_calling_the_model(tmp_path: Path) -> None:
    inner = FakeModel(replies=[{"status": "met", "line": 3, "phrase": "SQL"}])
    model = CachedModel(inner, tmp_path / "cache.sqlite")
    first = model.complete_json("sys", "user", {"type": "object"}, 50)
    again = CachedModel(FakeModel(replies=[]), tmp_path / "cache.sqlite")  # a new process
    assert again.complete_json("sys", "user", {"type": "object"}, 50) == first
    assert again.hits == 1 and len(inner.prompts) == 1


def test_cache_key_covers_the_whole_prompt(tmp_path: Path) -> None:
    inner = FakeModel(replies=[{"a": 1}, {"a": 2}])
    model = CachedModel(inner, tmp_path / "cache.sqlite")
    assert model.complete_json("sys", "one", {}, 50) == {"a": 1}
    assert model.complete_json("sys", "two", {}, 50) == {"a": 2}
    assert model.hits == 0


def test_failed_calls_are_not_cached(tmp_path: Path) -> None:
    model = CachedModel(FakeModel(replies=[LLMError("down"), {"ok": True}]), tmp_path / "c.sqlite")
    with pytest.raises(LLMError):
        model.complete_json("s", "u", {}, 10)
    assert model.complete_json("s", "u", {}, 10) == {"ok": True}


def test_resume_check_asks_for_a_short_answer() -> None:
    assert list(_schema()["properties"]) == ["status", "line", "phrase"]


def test_nice_to_haves_never_trigger_a_model_call() -> None:
    gold = GapAnalysis.model_validate_json((PAIRS / "s02" / "labels.json").read_text("utf-8"))
    model = FakeModel(replies=[])  # any call would fail the test with IndexError
    r = build_study_plan(gold, date(2026, 12, 18), date(2026, 12, 28), 2, model=model)
    assert model.prompts == [] and r.plan.items
