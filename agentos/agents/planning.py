"""Planning agent: turn a gap analysis into a day-by-day study plan that fits the time available.

Scheduling is deterministic, so the plan always respects the deadline and the daily hours
(the StudyPlan schema rejects anything else). The model only writes the activity text, one
short suggestion per gap, in a single call; if that fails, a plain template is used.

Priority: must-have missing > must-have partial > nice-to-have missing > nice-to-have partial.
The last session before the interview is a review and mock interview.
If time is short, hours are scaled down (at least 0.5h per must-have gap); nice-to-haves are
dropped first; any must-have gap that still does not fit is reported, not silently skipped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from agentos.llm import ChatModel, LLMError
from agentos.schemas import GapAnalysis, Priority, Status, StudyItem, StudyPlan

REVIEW_ID = "REVIEW"
SLOT = 0.5  # hours: the smallest unit of scheduled time
BASE_HOURS = {
    (Priority.MUST, Status.MISSING): 4.0,
    (Priority.MUST, Status.PARTIAL): 2.0,
    (Priority.NICE, Status.MISSING): 1.5,
    (Priority.NICE, Status.PARTIAL): 1.0,
}
RANK = {k: i for i, k in enumerate(BASE_HOURS)}

SYSTEM_PROMPT = """You write study activities for interview preparation.
For each gap give ONE concrete activity the candidate can do in a few hours: what to study
and a small thing to build or practise. Under 20 words each. Reply with JSON only."""


@dataclass
class Need:
    requirement_id: str
    text: str
    priority: Priority
    status: Status
    hours: float


@dataclass
class PlanResult:
    plan: StudyPlan
    unscheduled: list[str] = field(default_factory=list)   # must-have ids that did not fit
    dropped_nice: list[str] = field(default_factory=list)  # nice-to-have ids left out
    warnings: list[str] = field(default_factory=list)
    activity_source: str = "template"                      # "model" or "template"


def study_days(start: date, interview: date) -> list[date]:
    """Days from `start` up to the day before the interview."""
    return [start + timedelta(days=i) for i in range((interview - start).days)]


def needs_from(analysis: GapAnalysis) -> list[Need]:
    by_id = {r.id: r for r in analysis.requirements}
    out = []
    for g in analysis.gaps:
        if g.status is Status.MET:
            continue
        r = by_id[g.requirement_id]
        out.append(Need(r.id, r.text, r.priority, g.status, BASE_HOURS[(r.priority, g.status)]))
    return sorted(out, key=lambda n: (RANK[(n.priority, n.status)], n.requirement_id))


def _fit(needs: list[Need], capacity: float) -> tuple[list[Need], list[str], list[str]]:
    """Scale hours to the capacity. Returns kept needs, unscheduled must ids, dropped nice ids."""
    total = sum(n.hours for n in needs)
    if total <= capacity:
        return needs, [], []
    musts = [n for n in needs if n.priority is Priority.MUST]
    nices = [n for n in needs if n.priority is Priority.NICE]
    must_total = sum(n.hours for n in musts)
    dropped = []
    if must_total >= capacity:
        dropped = [n.requirement_id for n in nices]
        kept = musts
    else:
        kept = list(musts)
        left = capacity - must_total
        for n in nices:
            if n.hours <= left:
                kept.append(n)
                left -= n.hours
            else:
                dropped.append(n.requirement_id)
    total = sum(n.hours for n in kept)
    if total > capacity:
        full = {n.requirement_id: n.hours for n in kept}
        scale = capacity / total
        for n in kept:  # round down to whole slots, at least one slot each
            n.hours = max(SLOT, (n.hours * scale // SLOT) * SLOT)
        spare = capacity - sum(n.hours for n in kept)
        while spare >= SLOT - 1e-9:  # hand spare slots back, highest priority first
            grew = False
            for n in kept:
                if spare >= SLOT - 1e-9 and n.hours < full[n.requirement_id]:
                    n.hours += SLOT
                    spare -= SLOT
                    grew = True
            if not grew:
                break
    unscheduled = []
    while sum(n.hours for n in kept) > capacity + 1e-9 and kept:
        last = kept.pop()  # lowest priority goes first
        (unscheduled if last.priority is Priority.MUST else dropped).append(last.requirement_id)
    return kept, unscheduled, dropped


def _activities(needs: list[Need], model: ChatModel | None) -> tuple[dict[str, str], str]:
    template = {
        n.requirement_id: (
            f"Learn the basics of: {n.text}. Build a small practice exercise you can explain."
            if n.status is Status.MISSING else
            f"Deepen: {n.text}. Turn what you know into a small project with a clear story."
        )
        for n in needs
    }
    if model is None or not needs:
        return template, "template"
    ids = [n.requirement_id for n in needs]
    schema: dict[str, Any] = {
        "type": "object",
        "properties": {"activities": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": {"type": "string", "enum": ids},
                           "activity": {"type": "string"}},
            "required": ["id", "activity"],
        }}},
        "required": ["activities"],
    }
    gaps = "\n".join(f"{n.requirement_id}: {n.text} ({n.status.value})" for n in needs)
    try:
        reply = model.complete_json(SYSTEM_PROMPT, f"GAPS:\n{gaps}", schema,
                                    max_tokens=60 * len(needs) + 50)
    except LLMError:
        return template, "template"
    got = {a.get("id"): str(a.get("activity", "")).strip()[:200]
           for a in reply.get("activities", []) if isinstance(a, dict)}
    merged = {i: got[i] if got.get(i) and len(got[i]) >= 10 else template[i] for i in ids}
    source = "model" if all(got.get(i) for i in ids) else "mixed"
    return merged, source


def build_study_plan(
    analysis: GapAnalysis,
    start: date,
    interview: date,
    hours_per_day: float,
    model: ChatModel | None = None,
    goal: str = "Interview preparation",
) -> PlanResult:
    days = study_days(start, interview)
    if not days:
        raise ValueError("the interview is today or in the past: no days left to study")
    deadline = days[-1]
    review = min(1.0, hours_per_day)
    left = {d: hours_per_day for d in days}
    left[deadline] -= review
    # Only whole slots can be scheduled, so count capacity in slots per day.
    capacity = sum((h // SLOT) * SLOT for h in left.values())
    needs, unscheduled, dropped = _fit(needs_from(analysis), capacity)
    text, source = _activities(needs, model)

    items: list[StudyItem] = []
    day_iter = iter(days)
    day = next(day_iter)
    for n in needs:
        remaining = n.hours
        part, parts = 1, max(1, int(-(-n.hours // hours_per_day)))
        while remaining > 1e-9:
            while left[day] < SLOT - 1e-9:
                day = next(day_iter)
            chunk = min(remaining, left[day])
            chunk = max(SLOT, (chunk // SLOT) * SLOT) if chunk >= SLOT else chunk
            label = text[n.requirement_id] + (f" (part {part})" if parts > 1 else "")
            items.append(StudyItem(day=day, requirement_id=n.requirement_id,
                                   activity=label, hours=chunk))
            left[day] -= chunk
            remaining -= chunk
            part += 1
    items.append(StudyItem(day=deadline, requirement_id=REVIEW_ID, hours=review,
                           activity="Review your notes and do a timed mock interview."))
    items.sort(key=lambda i: (i.day, i.requirement_id == REVIEW_ID))

    warnings = []
    if unscheduled:
        warnings.append(f"Not enough time for must-have gaps: {', '.join(unscheduled)}.")
    if dropped:
        warnings.append(f"Left out nice-to-have gaps to save time: {', '.join(dropped)}.")
    plan = StudyPlan(goal=goal, deadline=deadline, hours_per_day=hours_per_day, items=items)
    return PlanResult(plan, unscheduled, dropped, warnings, source)


def plan_markdown(result: PlanResult, analysis: GapAnalysis) -> str:
    by_id = {r.id: r.text for r in analysis.requirements}
    lines = [(f"## Study plan (until {result.plan.deadline.isoformat()}, "
              f"{result.plan.hours_per_day}h/day)"), ""]
    for w in result.warnings:
        lines.append(f"> {w}")
    current = None
    for it in result.plan.items:
        if it.day != current:
            current = it.day
            lines += ["", f"### {it.day:%a %d %b}"]
        what = "Review" if it.requirement_id == REVIEW_ID else by_id.get(it.requirement_id, "")
        lines.append(f"- **{it.hours:g}h** · {what}: {it.activity}")
    return "\n".join(lines) + "\n"
