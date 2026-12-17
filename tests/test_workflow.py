from datetime import date
from pathlib import Path

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

import agentos.workflow as wf
from agentos import cli
from agentos.agents.planning import REVIEW_ID, build_study_plan
from agentos.llm import LLMCall, LLMError
from agentos.schemas import GapAnalysis

PAIRS = Path(__file__).resolve().parents[1] / "eval" / "pairs"
AS_OF = date(2026, 12, 18)


class SimulatedCrash(BaseException):
    """Stands in for the process being killed mid-step (not caught by step retries)."""


class RuleModel:
    """A fake local model: answers 'missing' for every requirement and writes activities."""

    name = "rule"

    def __init__(self, crash_on_activities: bool = False, fail_activities: bool = False) -> None:
        self.calls: list[LLMCall] = []
        self.crash_on_activities = crash_on_activities
        self.fail_activities = fail_activities

    def complete_json(self, system, user, schema, max_tokens=1024):
        self.calls.append(LLMCall(self.name, ok=True, duration_ms=0))
        if "activities" in schema["properties"]:
            if self.crash_on_activities:
                raise SimulatedCrash
            if self.fail_activities:
                raise LLMError("model down")
            ids = schema["properties"]["activities"]["items"]["properties"]["id"]["enum"]
            return {"activities": [{"id": i, "activity": f"Practise {i} with a small project"}
                                   for i in ids]}
        return {"reason": "not shown", "line": 0, "phrase": "", "status": "missing"}


def start(pair: str, interview: date = date(2026, 12, 28), hours: float = 2.0):
    jd = (PAIRS / pair / "jd.txt").read_text(encoding="utf-8")
    return wf.new_state(f"t-{pair}", PAIRS / pair, jd, interview, hours, AS_OF)


@pytest.fixture
def saver(tmp_path: Path):
    with SqliteSaver.from_conn_string(str(tmp_path / "runs.sqlite")) as s:
        yield s


def test_full_run_meets_goal(saver) -> None:
    graph = wf.build_graph(RuleModel(), saver)
    out = graph.invoke(start("s01"), wf.run_config("t-s01"))
    assert out["status"] == "done" and out["evaluation"]["goal_met"]
    assert [t["state"] for t in out["tasks"]] == ["done"] * 4
    assert {e["step"] for e in out["log"]} >= {"extract_requirements", "analyse_resume",
                                                "build_plan", "evaluate"}
    plan_ids = {i["requirement_id"] for i in out["study_plan"]["items"]}
    assert REVIEW_ID in plan_ids


def test_resume_after_crash_skips_finished_steps(saver) -> None:
    config = wf.run_config("t-s02")
    crashing = RuleModel(crash_on_activities=True)
    with pytest.raises(SimulatedCrash):
        wf.build_graph(crashing, saver).invoke(start("s02"), config)
    graph = wf.build_graph(RuleModel(), saver)
    snapshot = graph.get_state(config)
    assert snapshot.next == ("build_plan",)
    assert snapshot.values["gap_analysis"] is not None   # resume analysis was saved

    fresh = RuleModel()
    out = wf.build_graph(fresh, saver).invoke(None, config)
    assert out["status"] == "done"
    assert len(fresh.calls) == 1   # only the study-plan call; the resume was not re-analysed


def test_failing_step_is_retried_then_escalated(saver) -> None:
    # Interview is the start day: no study days, so build_plan fails every time.
    out = wf.build_graph(RuleModel(), saver).invoke(
        start("s01", interview=AS_OF), wf.run_config("t-esc"))
    assert out["status"] == "failed"
    assert "build_plan" in out["evaluation"]["escalation"]
    attempts = [e for e in out["log"] if e["step"] == "build_plan"]
    assert len(attempts) == wf.MAX_ATTEMPTS and not any(e["ok"] for e in attempts)
    assert len(out["log"]) <= wf.STEP_LIMIT


def test_transient_failure_recovers(saver, monkeypatch: pytest.MonkeyPatch) -> None:
    real = wf.analyze_pair_hybrid
    calls = {"n": 0}

    async def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("ollama restarting")
        return await real(*args, **kwargs)

    monkeypatch.setattr(wf, "analyze_pair_hybrid", flaky)
    out = wf.build_graph(RuleModel(), saver).invoke(start("s01"), wf.run_config("t-flaky"))
    assert out["status"] == "done"
    assert [e["ok"] for e in out["log"] if e["step"] == "analyse_resume"] == [False, True]


def test_evaluation_catches_a_tampered_citation(saver) -> None:
    out = wf.build_graph(RuleModel(), saver).invoke(start("s01"), wf.run_config("t-tamper"))
    gap = next(g for g in out["gap_analysis"]["gaps"] if g["evidence"])
    gap["evidence"][0]["quote"] = "Led a team of 50 engineers"
    checks = wf.evaluate_run(out)
    assert not checks["T2"]["ok"] and not checks["goal_met"]


def test_cli_run_and_resume_write_a_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                           capsys) -> None:
    monkeypatch.setattr(cli, "DATA", tmp_path)
    monkeypatch.setattr(cli, "DB", tmp_path / "db.sqlite")
    monkeypatch.setattr(cli, "OUTPUTS", tmp_path / "out")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    args = ["run", "--folder", str(PAIRS / "s03"), "--jd", str(PAIRS / "s03" / "jd.txt"),
            "--interview", "2026-12-28", "--start", "2026-12-18", "--run-id", "cli1"]
    assert cli.main(args, model=RuleModel()) == 0
    report = (tmp_path / "out" / "cli1.md").read_text(encoding="utf-8")
    assert "## Gap analysis" in report and "## Study plan" in report and "Goal met: **yes**" in report
    assert cli.main(["resume", "cli1"], model=RuleModel()) == 0
    assert "nothing left to do" in capsys.readouterr().out


# ---- study plan scheduling ----

def _gold(pair: str) -> GapAnalysis:
    return GapAnalysis.model_validate_json((PAIRS / pair / "labels.json").read_text("utf-8"))


@pytest.mark.parametrize("days, hours", [(10, 2), (4, 2), (3, 1.75), (2, 3)])
def test_plan_always_fits_deadline_and_daily_hours(days: int, hours: float) -> None:
    gold = _gold("s14")
    r = build_study_plan(gold, AS_OF, date.fromordinal(AS_OF.toordinal() + days), hours)
    per_day: dict = {}
    for it in r.plan.items:
        per_day[it.day] = per_day.get(it.day, 0) + it.hours
    assert max(per_day.values()) <= hours
    assert r.plan.items[-1].requirement_id == REVIEW_ID


def test_short_time_reports_what_did_not_fit() -> None:
    r = build_study_plan(_gold("s14"), AS_OF, date(2026, 12, 19), 1.0)
    assert r.unscheduled and r.warnings
    assert "Not enough time" in r.warnings[0]


def test_activities_fall_back_to_templates_when_model_fails() -> None:
    r = build_study_plan(_gold("s01"), AS_OF, date(2026, 12, 28), 2,
                         model=RuleModel(fail_activities=True))
    assert r.activity_source == "template"
    assert all(i.activity for i in r.plan.items)
