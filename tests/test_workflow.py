import re
from datetime import date
from pathlib import Path

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

import agentos.workflow as wf
from agentos import cli
from agentos.agents.planning import REVIEW_ID, PlanResult, build_study_plan, plan_markdown
from agentos.agents.syllabus import COURSES
from agentos.llm import LLMCall, LLMError
from agentos.schemas import GapAnalysis, StudyPlan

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
        if "skills" in schema["properties"]:   # the planning agent's topics request
            if self.crash_on_activities:
                raise SimulatedCrash
            if self.fail_activities:
                raise LLMError("model down")
            ids = schema["properties"]["skills"]["items"]["properties"]["id"]["enum"]
            topic = {"name": "Basics", "learn": "Read the official getting-started guide for 3 hours",
                     "practice": "Build a tiny example and explain it to a friend",
                     "done_when": "You can explain it", "questions": ["What is it and why use it?"]}
            return {"skills": [{"id": i, "topics": [dict(topic, name=n) for n in ("Basics", "Depth")]}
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
    config = wf.run_config("t-s08")
    crashing = RuleModel(crash_on_activities=True)
    with pytest.raises(SimulatedCrash):
        wf.build_graph(crashing, saver).invoke(start("s08"), config)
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
    # s08 has must-haves outside the built-in syllabus (Figma, interaction design)
    r = build_study_plan(_gold("s08"), AS_OF, date(2026, 12, 28), 2,
                         model=RuleModel(fail_activities=True))
    assert "template" in r.activity_source and "model" not in r.activity_source
    assert all(i.activity and i.steps for i in r.plan.items)


# ---- study plan content ----

def _plan(pair: str, days: int = 14, hours: float = 2.0, model=None):
    return build_study_plan(_gold(pair), AS_OF, date.fromordinal(AS_OF.toordinal() + days), hours,
                            model=model)


def _status(pair: str) -> dict[str, tuple[str, str]]:
    g = _gold(pair)
    pri = {r.id: r.priority.value for r in g.requirements}
    return {x.requirement_id: (pri[x.requirement_id], x.status.value) for x in g.gaps}


def test_every_session_has_timed_steps_that_add_up() -> None:
    for pair in ("s01", "s04", "s10", "s14"):
        for it in _plan(pair).plan.items:
            assert it.id and it.topic and it.steps and it.done_when, (pair, it)
            assert sum(st.minutes for st in it.steps) == round(it.hours * 60), (pair, it.topic)


def test_session_kind_follows_the_verdict() -> None:
    status = _status("s01")
    for it in _plan("s01", days=21, hours=3).plan.items:
        if it.kind.value == "learn":
            assert status[it.requirement_id][1] == "missing"
        elif it.kind.value == "strengthen":
            assert status[it.requirement_id][1] == "partial"
        elif it.kind.value == "revise":
            assert status[it.requirement_id] == ("must", "met")


def test_met_must_haves_are_revised_when_time_allows() -> None:
    status = _status("s10")
    r = _plan("s10", days=21, hours=3)
    revised = {i.requirement_id for i in r.plan.items if i.kind.value == "revise"}
    met_skills = {rid for rid, (p, st) in status.items() if p == "must" and st == "met"}
    assert revised and revised <= met_skills


def test_topics_come_from_the_syllabus_in_order() -> None:
    r = _plan("s01", days=21, hours=3)
    sql = [i.topic for i in r.plan.items if i.topic.startswith("SQL ·") and i.kind.value in ("learn", "strengthen")]
    names = [t.name for t in COURSES["SQL"].topics]
    order = [names.index(t.split(" · ", 1)[1]) for t in sql]
    assert order == sorted(order)


def test_experience_requirements_become_stories_from_the_resume() -> None:
    r = _plan("s14")
    stories = [i for i in r.plan.items if i.kind.value == "story"]
    assert {"R1", "R2"} <= {i.requirement_id for i in stories}   # years of management, managing managers
    assert all(i.questions for i in stories)
    gold = _gold("s14")
    cited = {g.requirement_id: g.evidence for g in gold.gaps}
    for i in stories:
        if cited[i.requirement_id]:
            assert f"line {cited[i.requirement_id][0].resume_line}" in i.steps[0].text


def test_quizzes_come_after_the_topics_they_cover() -> None:
    r = _plan("s01", days=21, hours=3)
    first_day = {}
    for i in r.plan.items:
        if i.kind.value in ("learn", "strengthen"):
            first_day.setdefault(i.topic, i.day)
    quizzes = [i for i in r.plan.items if i.kind.value == "quiz"]
    assert quizzes
    for q in quizzes:
        for topic, day in first_day.items():
            if topic in q.topic:
                assert q.day > day


def test_mock_interview_collects_questions() -> None:
    last = _plan("s01").plan.items[-1]
    assert last.kind.value == "review" and len(last.questions) >= 4


def test_model_text_cannot_set_durations() -> None:
    r = _plan("s08", model=RuleModel())
    assert "model" in r.activity_source
    for i in r.plan.items:
        for st in i.steps if i.kind.value in ("learn", "strengthen") else []:
            assert not re.search(r"\d+\s*(hours?|hrs?|minutes?|mins?)\b", st.text), st.text


def test_old_plans_without_steps_still_load_and_render() -> None:
    old = {"goal": "g", "deadline": "2026-12-27", "hours_per_day": 2,
           "items": [{"day": "2026-12-27", "requirement_id": "REVIEW", "activity": "Review", "hours": 1}]}
    plan = StudyPlan.model_validate(old)
    assert plan.items[0].steps == [] and plan.items[0].kind.value == "learn"
    md = plan_markdown(PlanResult(plan), _gold("s01"))
    assert "Review" in md
