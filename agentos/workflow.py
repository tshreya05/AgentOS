"""AgentOS workflow (LangGraph): goal -> tasks -> requirements -> gap analysis -> study plan -> check.

    plan_tasks -> extract_requirements -> analyse_resume -> build_plan -> evaluate -> END
                        |                      |               |
                        +---- on error: retry the same step (bounded), then escalate -> END

State is plain JSON so every step can be checkpointed to SQLite and a run can resume after a
crash or a kill: completed steps are not repeated. A step limit stops runaway loops.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any, TypedDict

import anyio
from langgraph.graph import END, START, StateGraph

from agentos.agents.hybrid import analyze_pair_hybrid
from agentos.agents.planning import REVIEW_ID, build_study_plan
from agentos.llm import ChatModel
from agentos.mcp.client import FilesystemTools
from agentos.parsing.jd import parse_jd
from agentos.schemas import GapAnalysis, Priority, Requirement, Status, StudyPlan, Task

MAX_ATTEMPTS = 2   # per step
STEP_LIMIT = 25    # LangGraph recursion limit for one run


class RunState(TypedDict, total=False):
    run_id: str
    goal: str
    approved_dir: str
    jd_text: str
    interview_date: str
    hours_per_day: float
    as_of: str
    tasks: list[dict]
    requirements: list[dict]
    gap_analysis: dict | None
    study_plan: dict | None
    plan_notes: dict
    evaluation: dict
    attempts: dict[str, int]
    last_error: str
    failed_step: str
    status: str             # running | done | failed
    log: list[dict]         # audit: one entry per step attempt


TASKS = [
    Task(id="T1", title="Extract requirements from the job description", agent="planner",
         completion_criteria="At least one requirement extracted."),
    Task(id="T2", title="Compare the resume with each requirement", agent="profile",
         depends_on=["T1"],
         completion_criteria="Every requirement has one verdict; every citation is a real "
                             "resume line."),
    Task(id="T3", title="Build a study plan for the gaps", agent="planning", depends_on=["T2"],
         completion_criteria="Every must-have gap is scheduled before the interview within the "
                             "daily hours."),
    Task(id="T4", title="Check the goal was met", agent="evaluation", depends_on=["T3"],
         completion_criteria="T1-T3 criteria verified."),
]
STEP_TASK = {"extract_requirements": "T1", "analyse_resume": "T2", "build_plan": "T3",
             "evaluate": "T4"}


def _set_task(state: RunState, task_id: str, new_state: str) -> list[dict]:
    return [dict(t, state=new_state) if t["id"] == task_id else t for t in state["tasks"]]


def _step(name: str, fn: Callable[[RunState], dict]) -> Callable[[RunState], dict]:
    """Wrap a step: time it, log it, and turn exceptions into a bounded retry."""

    def node(state: RunState) -> dict:
        attempts = dict(state.get("attempts", {}))
        attempts[name] = attempts.get(name, 0) + 1
        start = time.perf_counter()
        entry = {"step": name, "attempt": attempts[name]}
        try:
            update = fn(state)
            entry.update(ok=True)
            update.setdefault("last_error", "")
        except Exception as exc:  # noqa: BLE001 - any step failure is retried, then escalated
            entry.update(ok=False, error=f"{type(exc).__name__}: {exc}"[:300])
            update = {"last_error": entry["error"], "failed_step": name}
        entry["seconds"] = round(time.perf_counter() - start, 2)
        update["attempts"] = attempts
        update["log"] = [*state.get("log", []), entry]
        if name in STEP_TASK:
            task_state = "done" if entry["ok"] else "failed"
            update["tasks"] = _set_task({**state, **update}, STEP_TASK[name], task_state)
        return update

    return node


def build_graph(model: ChatModel, checkpointer: Any = None):
    def plan_tasks(state: RunState) -> dict:
        return {"tasks": [t.model_dump(mode="json") for t in TASKS], "status": "running"}

    def extract_requirements(state: RunState) -> dict:
        reqs = parse_jd(state["jd_text"])
        if not reqs:
            raise ValueError("no requirements found in the job description")
        return {"requirements": [r.model_dump(mode="json") for r in reqs]}

    def analyse_resume(state: RunState) -> dict:
        reqs = [Requirement.model_validate(r) for r in state["requirements"]]
        run = anyio.run(analyze_pair_hybrid, Path(state["approved_dir"]), reqs, model,
                        date.fromisoformat(state["as_of"]), state["run_id"])
        return {"gap_analysis": run.analysis.model_dump(mode="json"),
                "plan_notes": {"resume_file": run.resume_file,
                               "decided_by": run.decided_by,
                               "rejected_claims": run.rejected_claims,
                               "tool_calls": [vars(c) for c in run.tool_calls]}}

    def build_plan(state: RunState) -> dict:
        analysis = GapAnalysis.model_validate(state["gap_analysis"])
        result = build_study_plan(
            analysis, start=date.fromisoformat(state["as_of"]),
            interview=date.fromisoformat(state["interview_date"]),
            hours_per_day=state["hours_per_day"], model=model, goal=state["goal"],
        )
        notes = dict(state.get("plan_notes", {}))
        notes.update(unscheduled=result.unscheduled, dropped_nice=result.dropped_nice,
                     warnings=result.warnings, activity_source=result.activity_source)
        return {"study_plan": result.plan.model_dump(mode="json"), "plan_notes": notes}

    def evaluate(state: RunState) -> dict:
        checks = evaluate_run(state)
        return {"evaluation": checks, "status": "done" if checks["goal_met"] else "failed"}

    def escalate(state: RunState) -> dict:
        return {"status": "failed",
                "evaluation": {"goal_met": False,
                               "escalation": f"Step '{state.get('failed_step')}' failed "
                                             f"{MAX_ATTEMPTS} times: {state.get('last_error')}"}}

    def route(step: str, next_step: str) -> Callable[[RunState], str]:
        def decide(state: RunState) -> str:
            if not state.get("last_error"):
                return next_step
            return step if state["attempts"].get(step, 0) < MAX_ATTEMPTS else "escalate"
        return decide

    g = StateGraph(RunState)
    g.add_node("plan_tasks", _step("plan_tasks", plan_tasks))
    g.add_node("extract_requirements", _step("extract_requirements", extract_requirements))
    g.add_node("analyse_resume", _step("analyse_resume", analyse_resume))
    g.add_node("build_plan", _step("build_plan", build_plan))
    g.add_node("evaluate", _step("evaluate", evaluate))
    g.add_node("escalate", escalate)
    g.add_edge(START, "plan_tasks")
    g.add_edge("plan_tasks", "extract_requirements")
    order = ["extract_requirements", "analyse_resume", "build_plan", "evaluate"]
    for step, nxt in zip(order, [*order[1:], END], strict=True):
        targets = {nxt: nxt, step: step, "escalate": "escalate"}
        g.add_conditional_edges(step, route(step, nxt), targets)
    g.add_edge("escalate", END)
    return g.compile(checkpointer=checkpointer)


def evaluate_run(state: RunState) -> dict:
    """Check each task's completion criteria against the actual outputs, re-reading the resume."""
    checks: dict[str, Any] = {}
    reqs = [Requirement.model_validate(r) for r in state.get("requirements", [])]
    checks["T1"] = {"ok": bool(reqs), "detail": f"{len(reqs)} requirements"}

    analysis = GapAnalysis.model_validate(state["gap_analysis"])
    resume_file = state.get("plan_notes", {}).get("resume_file")

    async def read_lines() -> dict[int, str]:
        async with FilesystemTools(Path(state["approved_dir"])) as fs:
            return {ln.n: ln.text for ln in await fs.read_resume(resume_file)}

    lines = anyio.run(read_lines)
    bad = [f"{g.requirement_id}:{e.resume_line}" for g in analysis.gaps for e in g.evidence
           if lines.get(e.resume_line) != e.quote]
    one_each = sorted(g.requirement_id for g in analysis.gaps) == sorted(r.id for r in reqs)
    checks["T2"] = {"ok": one_each and not bad,
                    "detail": "all citations verified" if not bad else f"bad citations: {bad}"}

    plan = StudyPlan.model_validate(state["study_plan"])  # re-checks deadline and daily hours
    interview = date.fromisoformat(state["interview_date"])
    by_id = {r.id: r for r in reqs}
    must_gaps = {g.requirement_id for g in analysis.gaps
                 if g.status is not Status.MET and by_id[g.requirement_id].priority is Priority.MUST}
    scheduled = {i.requirement_id for i in plan.items if i.requirement_id != REVIEW_ID}
    missing_from_plan = sorted(must_gaps - scheduled)
    checks["T3"] = {"ok": not missing_from_plan and plan.deadline < interview,
                    "detail": "all must-have gaps scheduled" if not missing_from_plan
                    else f"not scheduled (not enough time): {missing_from_plan}"}
    checks["goal_met"] = all(checks[t]["ok"] for t in ("T1", "T2", "T3"))
    checks["summary"] = {
        "met": sum(g.status is Status.MET for g in analysis.gaps),
        "partial": sum(g.status is Status.PARTIAL for g in analysis.gaps),
        "missing": sum(g.status is Status.MISSING for g in analysis.gaps),
        "planned_hours": sum(i.hours for i in plan.items),
    }
    return checks


def new_state(run_id: str, approved_dir: Path, jd_text: str, interview: date,
              hours_per_day: float, as_of: date, goal: str = "Prepare for the interview") -> RunState:
    return RunState(run_id=run_id, goal=goal, approved_dir=str(approved_dir.resolve()),
                    jd_text=jd_text, interview_date=interview.isoformat(),
                    hours_per_day=hours_per_day, as_of=as_of.isoformat(), attempts={}, log=[],
                    status="running")


def run_config(run_id: str) -> dict:
    return {"configurable": {"thread_id": run_id}, "recursion_limit": STEP_LIMIT}


def dumps(state: RunState) -> str:
    return json.dumps(state, indent=2, default=str)
