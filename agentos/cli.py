"""Run AgentOS on a resume folder and a job description.

    python -m agentos.cli run --folder <resume folder> --jd <jd.txt> --interview 2026-12-28 --hours 2
    python -m agentos.cli resume <run_id>      # continue a run that was stopped or crashed
    python -m agentos.cli show <run_id>        # print the saved report

The folder is the only place the agent can read (read-only, through the Filesystem MCP server).
Progress is checkpointed to data/agentos.sqlite after every step; reports go to data/outputs/.
Everything stays on this machine; the model is the local Ollama model from .env.
"""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import date
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from agentos.agents.planning import PlanResult, plan_markdown
from agentos.config import ROOT, load_settings
from agentos.llm import CachedModel, ChatModel, OllamaModel
from agentos.schemas import GapAnalysis, StudyPlan
from agentos.workflow import RunState, build_graph, new_state, run_config

DATA = ROOT / "data"
DB = DATA / "agentos.sqlite"
OUTPUTS = DATA / "outputs"


def report_markdown(state: RunState) -> str:
    lines = [f"# AgentOS run {state['run_id']}", "",
             (f"**Goal:** {state['goal']} · interview {state['interview_date']} · "
              f"{state['hours_per_day']}h/day · status **{state.get('status')}**"), ""]
    lines += ["## Tasks", ""]
    for t in state.get("tasks", []):
        lines.append(f"- [{'x' if t['state'] == 'done' else ' '}] {t['id']} {t['title']} "
                     f"({t['state']}) — done when: {t['completion_criteria']}")
    ev = state.get("evaluation", {})
    if "escalation" in ev:
        lines += ["", f"> **Stopped:** {ev['escalation']}"]
    if state.get("gap_analysis"):
        ga = GapAnalysis.model_validate(state["gap_analysis"])
        by_id = {r.id: r for r in ga.requirements}
        lines += ["", "## Gap analysis", "", "| Req | Requirement | Status | Evidence |",
                  "|---|---|---|---|"]
        for g in ga.gaps:
            ev_txt = "; ".join(f"line {e.resume_line}: “{e.quote[:80]}”" for e in g.evidence)
            r = by_id[g.requirement_id]
            lines.append(f"| {r.id} ({r.priority.value}) | {r.text} | **{g.status.value}** | "
                         f"{ev_txt or '—'} |")
    if state.get("study_plan") and state.get("gap_analysis"):
        notes = state.get("plan_notes", {})
        result = PlanResult(StudyPlan.model_validate(state["study_plan"]),
                            notes.get("unscheduled", []), notes.get("dropped_nice", []),
                            notes.get("warnings", []), notes.get("activity_source", ""))
        lines += ["", plan_markdown(result, GapAnalysis.model_validate(state["gap_analysis"]))]
    if ev and "T1" in ev:
        lines += ["## Checks", ""]
        for t in ("T1", "T2", "T3"):
            lines.append(f"- {t}: {'pass' if ev[t]['ok'] else 'FAIL'} — {ev[t]['detail']}")
        lines.append(f"- Goal met: **{'yes' if ev['goal_met'] else 'no'}**")
    lines += ["", "## Audit", ""]
    for e in state.get("log", []):
        status = "ok" if e.get("ok") else f"error: {e.get('error')}"
        lines.append(f"- {e['step']} (attempt {e['attempt']}, {e['seconds']}s): {status}")
    return "\n".join(lines) + "\n"


def _finish(graph, run_id: str) -> int:
    state = graph.get_state(run_config(run_id)).values
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    out = OUTPUTS / f"{run_id}.md"
    out.write_text(report_markdown(state), encoding="utf-8")
    ev = state.get("evaluation", {})
    print(f"run {run_id}: status={state.get('status')} goal_met={ev.get('goal_met')}")
    print(f"report: {out.relative_to(ROOT)}")
    return 0 if state.get("status") == "done" else 1


def make_model(name: str | None = None) -> ChatModel:
    """The local model, with an answer cache so repeated runs skip calls already made."""
    cfg = load_settings()
    return CachedModel(OllamaModel(name or cfg.llm_model, cfg.ollama_host, cfg.llm_timeout),
                       DATA / "cache" / "model-replies.sqlite")


def main(argv: list[str] | None = None, model: ChatModel | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--folder", type=Path, required=True)
    run.add_argument("--jd", type=Path, required=True)
    run.add_argument("--interview", type=date.fromisoformat, required=True)
    run.add_argument("--hours", type=float, default=2.0)
    run.add_argument("--start", type=date.fromisoformat, default=date.today(),
                     help="first study day (default today)")
    run.add_argument("--run-id")
    run.add_argument("--model")
    for name in ("resume", "show"):
        p = sub.add_parser(name)
        p.add_argument("run_id")
    args = ap.parse_args(argv)

    DATA.mkdir(parents=True, exist_ok=True)
    with SqliteSaver.from_conn_string(str(DB)) as saver:
        if args.cmd == "show":
            graph = build_graph(model or _NoModel(), saver)
            return _finish(graph, args.run_id)
        model = model or make_model(getattr(args, "model", None))
        graph = build_graph(model, saver)
        if args.cmd == "run":
            if not args.folder.is_dir():
                print(f"folder not found: {args.folder}", file=sys.stderr)
                return 2
            run_id = args.run_id or uuid.uuid4().hex[:8]
            state = new_state(run_id, args.folder, args.jd.read_text(encoding="utf-8"),
                              args.interview, args.hours, args.start)
            print(f"run {run_id} started; if it stops, continue with: "
                  f"python -m agentos.cli resume {run_id}")
            graph.invoke(state, run_config(run_id))
            return _finish(graph, run_id)
        config = run_config(args.run_id)
        pending = graph.get_state(config).next
        if not pending:
            print(f"run {args.run_id} has nothing left to do")
            return _finish(graph, args.run_id)
        print(f"resuming {args.run_id} at: {', '.join(pending)}")
        graph.invoke(None, config)
        return _finish(graph, args.run_id)


class _NoModel:
    """Placeholder for commands that never call the model."""

    name = "none"

    def __init__(self) -> None:
        self.calls: list = []

    def complete_json(self, *a, **k):  # pragma: no cover
        raise RuntimeError("no model needed for this command")


if __name__ == "__main__":
    raise SystemExit(main())
