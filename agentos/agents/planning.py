"""Planning agent: turn a gap analysis into a study plan someone can actually work through.

Every requirement gets the kind of preparation that fits it:

- a missing skill is learned topic by topic (learn, practise, check), fundamentals first;
- a partial skill skips the basics the resume already shows and goes deeper;
- a must-have skill the resume already shows is revised with the questions an interviewer
  is likely to ask, because the interview will probe it;
- experience, years, domain and behaviour cannot be studied, so they become talking points
  built from the candidate's own resume lines;
- topics come back as short quizzes two days later (spaced recall), spare time goes to a small
  project per skill, and the last day is a mock interview built from every question collected.

Topics come from a reviewed syllabus (`syllabus.py`). Only must-have skills it does not cover are
written by the local model, in one call, and any timings it adds are removed: the schedule alone
decides hours. Nice-to-haves outside the syllabus, or a failed model call, get a plain template.

Scheduling is deterministic and never exceeds the daily hours or the deadline (the StudyPlan
schema rejects anything else). When time is short, sessions are shortened first, then the least
important sessions are dropped (nice-to-haves, then revision, then later topics); every must-have
keeps at least one session, and any that still cannot fit is reported, not silently skipped.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from agentos.agents.links import search_link, start_here, topic_links
from agentos.agents.syllabus import Course, Topic, course_for
from agentos.baseline.skills import skills_in
from agentos.llm import ChatModel, LLMError
from agentos.schemas import (
    Gap,
    GapAnalysis,
    Priority,
    Requirement,
    SessionKind,
    SessionStep,
    Status,
    StudyItem,
    StudyLink,
    StudyPlan,
)

REVIEW_ID = "REVIEW"
SLOT = 0.5            # hours: the smallest unit of scheduled time
SHORT = 0.5           # quizzes, stories and revision
REVIEW_HOURS = 1.0    # the final mock interview
MAX_MODEL_SKILLS = 3  # must-have skills outside the syllabus written by the model in one call
TOKENS_PER_SKILL = 330

SYSTEM_PROMPT = """You write interview study topics for each skill listed.
For each skill give exactly 2 topics: fundamentals first, then a deeper or practical topic.
For each topic: a short name (2-5 words), what to learn, a hands-on exercise, how the candidate
knows they are done, and 2 likely interview questions. Keep every field to one short sentence
(under 20 words). Be specific to the skill. Do not mention hours, minutes or days.
Reply with compact JSON on one line."""

# Requirements about experience or background: never studied, always prepared as a story.
_BACKGROUND = re.compile(
    r"\b\d+\s*\+?\s*(?:years?|yrs)\b|\byears? of\b|\bdegree\b|\bbachelor|\bmaster'?s\b|\bph\.?d\b"
    r"|\bpublications?\b|\bopen[- ]source contributions?\b|\bbackground in\b"
    r"|\bdomain\b|\bsector\b|\bindustry\b|\bportfolio\b|\bat a company\b|\bB2B\b|\bSaaS experience\b",
    re.IGNORECASE,
)
# Behavioural requirements: a story unless they also name a skill the syllabus teaches.
_BEHAVIOUR = re.compile(
    r"\bcommunicat|\bstakeholder|\bcollaborat|\blead(?:ership|ing)?\b|\bmentor|\bownership\b",
    re.IGNORECASE,
)
_STORY_SKILLS = {
    "Fintech", "Healthcare", "Insurance", "Manufacturing", "Published research", "Certifications",
    "People management", "Hiring", "Mentoring", "Managing managers", "Cross-functional leadership",
    "Headcount planning", "Budgets",
}
_DURATION = re.compile(
    r"\s*\b(?:for|in|over|within)?\s*(?:about|around|roughly)?\s*\d+(?:\.\d+)?\s*"
    r"(?:-\s*\d+\s*)?(?:hours?|hrs?|minutes?|mins?|days?)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------- sessions

@dataclass
class Session:
    """A session before it is placed on a day."""

    requirement_id: str
    kind: SessionKind
    hours: float
    topic: str
    steps: list[tuple[str, float, str]]   # (label, share of the session, text)
    done_when: str = ""
    questions: list[str] = field(default_factory=list)
    resource: str = ""
    links: list[tuple[str, str, str]] = field(default_factory=list)  # (title, url, kind)
    group: str = ""          # sessions in the same group keep their order across days
    essential: bool = False  # the one session that covers a must-have requirement
    drop_rank: float = 0.0   # higher is dropped first when time is short
    day: date | None = None

    def item(self) -> StudyItem:
        minutes = round(self.hours * 60)
        split = _split_minutes(minutes, [share for _, share, _ in self.steps])
        return StudyItem(
            day=self.day, requirement_id=self.requirement_id, hours=self.hours, kind=self.kind,
            activity=f"{_VERB[self.kind]}: {self.topic}", topic=self.topic,
            steps=[SessionStep(label=label, minutes=m, text=text)
                   for (label, _, text), m in zip(self.steps, split, strict=True)],
            done_when=self.done_when, questions=self.questions, resource=self.resource,
            links=[StudyLink(title=t, url=u, kind=k) for t, u, k in _dedupe(self.links)],
        )


_VERB = {
    SessionKind.LEARN: "Learn", SessionKind.STRENGTHEN: "Strengthen", SessionKind.REVISE: "Revise",
    SessionKind.STORY: "Prepare your story", SessionKind.QUIZ: "Quiz", SessionKind.PROJECT: "Build",
    SessionKind.REVIEW: "Mock interview",
}


def _dedupe(links: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    seen: set[str] = set()
    return [lk for lk in links if not (lk[1] in seen or seen.add(lk[1]))]


def _skill_links(course: Course | None, skill: str) -> list[tuple[str, str, str]]:
    """Where to start on a skill: a checked course, or for unknown skills a web search."""
    if course:
        first = start_here(course.skill)
        return [(*first, "course")] if first else []
    return [(*search_link(skill), "search")]


def _split_minutes(total: int, shares: list[float]) -> list[int]:
    """Split minutes by share, in steps of 5, so the parts add up exactly to the total."""
    if not shares:
        return []
    weight = sum(shares) or 1
    parts = [max(5, round(total * s / weight / 5) * 5) for s in shares]
    parts[-1] = max(0, total - sum(parts[:-1]))
    return parts


def _topic_session(req: Requirement, kind: SessionKind, skill: str, topic: Topic, hours: float,
                   group: str, essential: bool, drop_rank: float,
                   links: list[tuple[str, str, str]] | None = None) -> Session:
    return Session(
        requirement_id=req.id, kind=kind, hours=hours, topic=f"{skill} · {topic.name}",
        steps=[("Learn", 0.4, topic.learn), ("Practise", 0.4, topic.practice),
               ("Check", 0.2, f"Without notes, answer the questions below and check: {topic.done_when}")],
        done_when=topic.done_when, questions=list(topic.questions), resource=topic.resource,
        links=[(t, u, "docs") for t, u in topic_links(skill, topic.name)] + (links or []),
        group=group, essential=essential, drop_rank=drop_rank,
    )


def _short(text: str, n: int = 48) -> str:
    text = text.strip().rstrip(".")
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _story_questions(req: Requirement) -> list[str]:
    t = req.text.lower()
    if re.search(r"years?|yrs", t):
        return ["Walk me through your career so far and the work that is most relevant to this role.",
                "What is the hardest technical problem you solved, and how did you know it worked?"]
    if re.search(r"degree|bachelor|master|ph\.?d", t):
        return ["How has your education prepared you for this role?",
                "Tell me about a project from your studies you are proud of."]
    if re.search(r"publication|open[- ]source", t):
        return ["Tell me about something you have published or contributed to.",
                "What did you learn from the feedback on it?"]
    if re.search(r"communicat|stakeholder|present", t):
        return ["Tell me about a time you explained a technical result to a non-technical audience.",
                "How do you handle a stakeholder who disagrees with your findings?"]
    if re.search(r"lead|mentor|manag|hiring|team", t):
        return ["Tell me about a time you led or mentored others.",
                "Describe a disagreement in your team and how it was resolved."]
    return [f"What experience do you have with {_short(req.text, 60).lower()}?",
            "Give me a specific example, and what the result was."]


def _story_session(req: Requirement, gap: Gap) -> Session:
    if gap.evidence:
        ev = gap.evidence[0]
        pick = (f"Start from line {ev.resume_line} of your resume: “{ev.quote}”. Note the situation, "
                "what you did and the result, with one number if you can.")
    else:
        pick = ("Your resume has no clear line for this. Note the closest experience you do have, and "
                "how you would honestly describe the gap and your plan to close it.")
    return Session(
        requirement_id=req.id, kind=SessionKind.STORY, hours=SHORT,
        topic=f"Your story · {_short(req.text)}",
        steps=[("Pick your example", 1, pick),
               ("Write it down", 1, "Write a 2-minute answer as situation → action → result."),
               ("Say it aloud", 1, "Rehearse it out loud twice, timing yourself; cut anything past 2 minutes.")],
        done_when="You can give the answer in about 2 minutes without notes.",
        questions=_story_questions(req), group=req.id,
        essential=req.priority is Priority.MUST, drop_rank=0 if req.priority is Priority.MUST else 9,
    )


def _revise_session(req: Requirement, gap: Gap, course: Course | None, skill: str) -> Session:
    topics = course.topics if course else ()
    questions = [t.questions[0] for t in topics][:4] or [
        f"Tell me about your experience with {skill}.",
        f"What is a mistake people often make with {skill}, and how do you avoid it?"]
    recap = (f"Skim your notes on: {', '.join(t.name for t in topics)}." if topics
             else f"Skim your notes and recent work on {skill}.")
    link = (f"Connect one answer to line {gap.evidence[0].resume_line} of your resume: “{gap.evidence[0].quote}”."
            if gap.evidence else "Connect one answer to a specific project on your resume.")
    return Session(
        requirement_id=req.id, kind=SessionKind.REVISE, hours=SHORT, topic=f"{skill} · interview recap",
        steps=[("Recap", 1, recap), ("Answer aloud", 1.5, "Answer the questions below out loud, as in the interview."),
               ("Link to your resume", 0.5, link)],
        done_when="You can answer each question in under two minutes.", questions=questions,
        resource=topics[0].resource if topics else "", links=_skill_links(course, skill),
        group=req.id, drop_rank=6,
    )


# ---------------------------------------------------------------------------- model topics

def _template_topics(label: str) -> list[Topic]:
    return [
        Topic("Core concepts",
              f"The key ideas behind {label}: what problem it solves, the main terms, and where it is used.",
              f"Write a one-page cheat sheet on {label} in your own words, with one worked example.",
              f"You can explain {label} to a non-expert in two minutes.",
              (f"What is {label} and when would you use it?",
               f"What are the common mistakes or trade-offs with {label}?"),
              f"Official {label} documentation: getting started"),
        Topic("Hands-on",
              f"Follow one official {label} tutorial end to end.",
              f"Build a small example that uses {label} and note one thing that surprised you.",
              "You have a working example you can show and explain.",
              (f"Tell me about something you built with {label}.",
               f"How would you start using {label} on a new project?"),
              f"Official {label} documentation: tutorials"),
        Topic("Interview angle",
              f"Re-read the job description line about {label} and list what the team will expect.",
              f"Prepare 3 short answers that connect {label} to your past work.",
              "You can link this requirement to your own experience in one sentence.",
              (f"How would you apply {label} in this role?",
               f"What would you want to learn next about {label}?"),
              "The job description and the company's engineering blog"),
    ]


def _clean(text: Any, limit: int = 240) -> str:
    text = _DURATION.sub("", str(text or "")).strip()
    return re.sub(r"\s{2,}", " ", text)[:limit]


def _model_topics(reqs: list[Requirement], model: ChatModel | None) -> tuple[dict[str, list[Topic]], bool]:
    """Topics for skills outside the syllabus. Returns (topics by requirement id, model used)."""
    if not reqs or model is None:
        return {}, False
    ids = [r.id for r in reqs]
    topic_schema = {"type": "object", "properties": {
        "name": {"type": "string"}, "learn": {"type": "string"}, "practice": {"type": "string"},
        "done_when": {"type": "string"}, "questions": {"type": "array", "items": {"type": "string"}},
    }, "required": ["name", "learn", "practice", "done_when", "questions"]}
    schema: dict[str, Any] = {"type": "object", "properties": {"skills": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string", "enum": ids},
                       "topics": {"type": "array", "items": topic_schema}},
        "required": ["id", "topics"]}}}, "required": ["skills"]}
    listing = "\n".join(f"{r.id}: {r.text}" for r in reqs)
    try:
        reply = model.complete_json(SYSTEM_PROMPT, f"SKILLS:\n{listing}", schema,
                                    max_tokens=TOKENS_PER_SKILL * len(reqs) + 60)
    except LLMError:
        return {}, False
    out: dict[str, list[Topic]] = {}
    for s in reply.get("skills", []) if isinstance(reply, dict) else []:
        if not isinstance(s, dict) or s.get("id") not in ids:
            continue
        topics = []
        for t in s.get("topics", [])[:3]:
            if not isinstance(t, dict):
                continue
            name, learn, practice = _clean(t.get("name"), 60), _clean(t.get("learn")), _clean(t.get("practice"))
            questions = tuple(q for q in (_clean(q, 160) for q in t.get("questions", [])[:3]) if len(q) > 10)
            label = _skill_name(next(r for r in reqs if r.id == s["id"]))
            name = re.sub(rf"^{re.escape(label)}\s*[:\-–]?\s*", "", name, flags=re.IGNORECASE) or name
            done = _clean(t.get("done_when")) or "You can explain it without notes."
            done = re.sub(r"^(?:the )?candidate (?:can|is able to)", "You can", done, flags=re.IGNORECASE)
            if len(name) >= 3 and len(learn) >= 15 and len(practice) >= 15 and questions:
                topics.append(Topic(name[:1].upper() + name[1:], learn, practice, done, questions,
                                    f"Official {label} documentation"))
        if len(topics) >= 2:
            out[s["id"]] = topics
    return out, bool(out)


# ---------------------------------------------------------------------------- building blocks

_STOP = {"with", "and", "the", "for", "experience", "using", "including", "knowledge", "strong",
         "production", "scale", "least", "other", "tools", "skills", "good", "solid", "understanding",
         "data", "work", "working", "building", "basics"}


def _overlap(a: str, b: str) -> bool:
    """Do two texts share a meaningful word (compared on the first five letters)?"""
    def stems(t: str) -> set[str]:
        return {w[:5] for w in re.findall(r"[a-z][a-z+#-]{3,}", t.lower()) if w not in _STOP}
    return bool(stems(a) & stems(b) - {s[:5] for s in _STOP})


def _is_story(req: Requirement) -> bool:
    names = [s.name for s in skills_in(req.text)]
    if set(names) & _STORY_SKILLS or _BACKGROUND.search(req.text):
        return True
    if not names and re.search(r"\bexperience\b", req.text, re.IGNORECASE):
        return True  # "Experience handing off designs to engineers": no skill to study
    return bool(_BEHAVIOUR.search(req.text)) and not course_for(names)


def _skill_name(req: Requirement) -> str:
    names = [s.name for s in skills_in(req.text)]
    return names[0] if names else (req.skill or _short(req.text, 30))


def _sessions(analysis: GapAnalysis, topic_hours: float, model: ChatModel | None
              ) -> tuple[list[Session], str]:
    """All candidate sessions, most important first, and where their topics came from."""
    reqs = {r.id: r for r in analysis.requirements}
    gaps = [g for g in analysis.gaps if g.requirement_id in reqs]
    order = {r.id: i for i, r in enumerate(analysis.requirements)}
    rank = {(Priority.MUST, Status.MISSING): 0, (Priority.MUST, Status.PARTIAL): 1,
            (Priority.MUST, Status.MET): 2, (Priority.NICE, Status.MISSING): 3,
            (Priority.NICE, Status.PARTIAL): 4, (Priority.NICE, Status.MET): 5}
    gaps.sort(key=lambda g: (rank[(reqs[g.requirement_id].priority, g.status)], order[g.requirement_id]))

    # Only must-haves outside the syllabus are worth a model call (about a minute each on a CPU).
    unknown = [reqs[g.requirement_id] for g in gaps
               if g.status is not Status.MET and reqs[g.requirement_id].priority is Priority.MUST
               and not _is_story(reqs[g.requirement_id])
               and not course_for([s.name for s in skills_in(reqs[g.requirement_id].text)])]
    written, used_model = _model_topics(unknown[:MAX_MODEL_SKILLS], model)
    used_syllabus = used_template = False

    sessions: list[Session] = []
    for g in gaps:
        req = reqs[g.requirement_id]
        must = req.priority is Priority.MUST
        if _is_story(req):
            if must or g.status is not Status.MET:
                sessions.append(_story_session(req, g))
            continue
        names = [s.name for s in skills_in(req.text)]
        course = course_for(names)
        skill = course.skill if course else _skill_name(req)
        if g.status is Status.MET:
            if must:
                sessions.append(_revise_session(req, g, course, skill))
            continue
        if course:
            topics, used_syllabus = list(course.topics), True
        elif req.id in written:
            topics = written[req.id]
        else:
            topics, used_template = _template_topics(skill), True
        if g.status is Status.PARTIAL and len(topics) >= 3:
            named = [t for t in topics[1:] if _overlap(req.text, t.name)]
            topics = named or topics[1:]             # what the job names, else skip the basics
        if not must:
            topics = topics[:2] if g.status is Status.MISSING else topics[:1]
        kind = SessionKind.LEARN if g.status is Status.MISSING else SessionKind.STRENGTHEN
        for i, t in enumerate(topics):
            essential = must and i == 0
            drop = 0 if essential else (4 + i * 0.1 if must else 7 + i * 0.1 + (1 if i else 0))
            if not must and g.status is Status.PARTIAL:
                drop += 0.5
            sessions.append(_topic_session(req, kind, skill, t, topic_hours, req.id, essential, drop,
                                           _skill_links(course, skill) if i == 0 else None))
    sources = [name for name, on in (("syllabus", used_syllabus), ("model", used_model),
                                     ("template", used_template)) if on]
    return sessions, "+".join(sources) or "syllabus"


# ---------------------------------------------------------------------------- scheduling

def study_days(start: date, interview: date) -> list[date]:
    """Days from `start` up to the day before the interview."""
    return [start + timedelta(days=i) for i in range((interview - start).days)]


def _floor(h: float) -> float:
    return (h // SLOT) * SLOT


def _place(sessions: Iterable[Session], days: list[date], left: dict[date, float]) -> list[Session]:
    """First fit, keeping each group's sessions in order. Returns the sessions that did not fit."""
    last_day: dict[str, date] = {}
    unplaced = []
    for s in sessions:
        earliest = last_day.get(s.group, days[0])
        day = next((d for d in days if d >= earliest and left[d] + 1e-9 >= s.hours), None)
        if day is None:
            unplaced.append(s)
            continue
        s.day, left[day] = day, left[day] - s.hours
        if s.group:
            last_day[s.group] = day
    return unplaced


def _quizzes(placed: list[Session], days: list[date], left: dict[date, float]) -> list[Session]:
    """Short recall sessions two days after each day's new topics, where time allows."""
    quizzes = []
    by_day: dict[date, list[Session]] = {}
    for s in placed:
        if s.kind in (SessionKind.LEARN, SessionKind.STRENGTHEN):
            by_day.setdefault(s.day, []).append(s)
    for day, topics in sorted(by_day.items()):
        target = next((d for d in days if d >= day + timedelta(days=2) and left[d] + 1e-9 >= SHORT), None) \
            or next((d for d in days if d > day and left[d] + 1e-9 >= SHORT), None)
        if target is None:
            continue
        names = [t.topic for t in topics]
        questions = [q for t in topics for q in t.questions[:2]][:4]
        q = Session(
            requirement_id=topics[0].requirement_id, kind=SessionKind.QUIZ, hours=SHORT,
            topic=" + ".join(names) if len(names) <= 2 else f"{names[0]} and {len(names) - 1} more",
            steps=[("Recall", 1.2, "Close your notes and answer the questions below out loud or on paper."),
                   ("Redo", 1.2, f"Redo the practice exercise for {names[0]} from memory, faster this time."),
                   ("Fix gaps", 0.6, "Check your notes; write down anything you got wrong and re-read just that.")],
            done_when="You answered every question without looking.", questions=questions, day=target,
        )
        left[target] -= SHORT
        quizzes.append(q)
    return quizzes


def _projects(placed: list[Session], courses: dict[str, Course], days: list[date], left: dict[date, float],
              hours: float) -> list[Session]:
    """Spare time: one small build per skill, after its last topic."""
    out = []
    last: dict[str, tuple[date, Session]] = {}
    for s in placed:
        if (s.kind in (SessionKind.LEARN, SessionKind.STRENGTHEN) and s.requirement_id in courses
                and (s.requirement_id not in last or s.day > last[s.requirement_id][0])):
            last[s.requirement_id] = (s.day, s)
    for rid, (day, s) in last.items():
        target = next((d for d in days if d > day and left[d] + 1e-9 >= hours), None)
        if target is None:
            continue
        course = courses[rid]
        out.append(Session(
            requirement_id=rid, kind=SessionKind.PROJECT, hours=hours, topic=f"{course.skill} · mini project",
            steps=[("Plan", 0.2, "List the pieces you need and what 'done' looks like for the build below."),
                   ("Build", 0.6, course.project),
                   ("Explain", 0.2, "Write 3 sentences you could say about this project in the interview.")],
            done_when="You can show the project and explain one decision you made.",
            questions=[f"Walk me through something you built with {course.skill}.",
                       "What would you do differently next time?"],
            links=_skill_links(course, course.skill), day=target))
        left[target] -= hours
    return out


def _mock_interview(sessions: list[Session], deadline: date, hours: float) -> Session:
    stories = [q for s in sessions if s.kind is SessionKind.STORY for q in s.questions[:1]]
    topics = [q for s in sessions if s.kind in (SessionKind.LEARN, SessionKind.STRENGTHEN, SessionKind.REVISE)
              for q in s.questions[:1]]
    questions = list(dict.fromkeys(stories[:3] + topics))[:8] or [
        "Tell me about yourself.", "Why do you want this role?"]
    return Session(
        requirement_id=REVIEW_ID, kind=SessionKind.REVIEW, hours=hours, topic="Timed mock interview",
        steps=[("Warm up", 1, "Read your story notes once and your list of things you got wrong in quizzes."),
               ("Mock interview", 4, ("Answer the questions below with a 2-minute timer each. "
                                      "Ask a friend to ask them, or record yourself.")),
               ("Review", 1, "Watch or re-read your answers; note the two weakest and rehearse them once more.")],
        done_when="You have answered every question once under time pressure.",
        questions=questions, day=deadline)


@dataclass
class PlanResult:
    plan: StudyPlan
    unscheduled: list[str] = field(default_factory=list)   # must-have ids that did not fit
    dropped_nice: list[str] = field(default_factory=list)  # nice-to-have ids left out
    warnings: list[str] = field(default_factory=list)
    activity_source: str = "syllabus"                      # syllabus, model, template, or a mix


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
    review = min(REVIEW_HOURS, hours_per_day)
    left = {d: _floor(hours_per_day) for d in days}
    left[deadline] = _floor(hours_per_day - review)
    capacity = sum(left.values())

    topic_hours = max(SLOT, _floor(min(1.5, hours_per_day)))
    sessions, source = _sessions(analysis, topic_hours, model)
    reqs = {r.id: r for r in analysis.requirements}
    warnings: list[str] = []

    # Too much to fit: shorten topic sessions, then drop the least important sessions.
    def total() -> float:
        return sum(s.hours for s in sessions)
    if total() > capacity and topic_hours > 1.0:
        for s in sessions:
            if s.kind in (SessionKind.LEARN, SessionKind.STRENGTHEN):
                s.hours = 1.0
        warnings.append("Topic sessions were shortened to 1 hour to fit the time available.")
    dropped: list[Session] = []
    for s in sorted([s for s in sessions if not s.essential], key=lambda s: -s.drop_rank):
        if total() <= capacity:
            break
        sessions.remove(s)
        dropped.append(s)
    if total() > capacity:
        # Last resort: the one session each must-have keeps becomes a short focused session.
        for s in sessions:
            if s.kind in (SessionKind.LEARN, SessionKind.STRENGTHEN):
                s.hours = SLOT
        warnings.append("Very little time: each must-have gets one short focused session.")

    unplaced = _place(sessions, days, left)
    placed = [s for s in sessions if s.day is not None]
    covered = {s.requirement_id for s in placed}
    unscheduled = sorted({s.requirement_id for s in unplaced
                          if reqs[s.requirement_id].priority is Priority.MUST} - covered)
    dropped_nice = sorted({s.requirement_id for s in dropped + unplaced
                           if reqs[s.requirement_id].priority is Priority.NICE} - covered)

    courses = {}
    for s in placed:
        c = course_for([x.name for x in skills_in(reqs[s.requirement_id].text)])
        if c and reqs[s.requirement_id].priority is Priority.MUST:
            courses[s.requirement_id] = c
    extras = _quizzes(placed, days, left)
    extras += _projects(placed, courses, days, left, max(SLOT, _floor(min(1.5, hours_per_day))))
    final = placed + extras + [_mock_interview(placed, deadline, review)]

    order = {k: i for i, k in enumerate([SessionKind.QUIZ, SessionKind.LEARN, SessionKind.STRENGTHEN,
                                         SessionKind.REVISE, SessionKind.STORY, SessionKind.PROJECT,
                                         SessionKind.REVIEW])}
    final.sort(key=lambda s: (s.day, s.kind is SessionKind.REVIEW, order[s.kind]))
    items = [s.item() for s in final]
    seen: dict[str, int] = {}
    for it in items:
        key = f"{it.day.isoformat()}-{it.requirement_id}"
        seen[key] = seen.get(key, 0) + 1
        it.id = f"{key}-{seen[key]}"

    if unscheduled:
        warnings.insert(0, f"Not enough time for must-have gaps: {', '.join(unscheduled)}.")
    if dropped_nice:
        warnings.append(f"Left out nice-to-have gaps to save time: {', '.join(dropped_nice)}.")
    plan = StudyPlan(goal=goal, deadline=deadline, hours_per_day=hours_per_day, items=items)
    return PlanResult(plan, unscheduled, dropped_nice, warnings, source)


# ---------------------------------------------------------------------------- report

def plan_markdown(result: PlanResult, analysis: GapAnalysis) -> str:
    by_id = {r.id: r.text for r in analysis.requirements}
    lines = [(f"## Study plan (until {result.plan.deadline.isoformat()}, "
              f"{result.plan.hours_per_day:g}h/day)"), ""]
    for w in result.warnings:
        lines.append(f"> {w}")
    current = None
    for it in result.plan.items:
        if it.day != current:
            current = it.day
            lines += ["", f"### {it.day:%a %d %b}"]
        if not it.steps:  # a plan from an older version
            what = "Review" if it.requirement_id == REVIEW_ID else by_id.get(it.requirement_id, "")
            lines.append(f"- **{it.hours:g}h** · {what}: {it.activity}")
            continue
        req = "" if it.requirement_id == REVIEW_ID else f" ({it.requirement_id}: {by_id.get(it.requirement_id, '')})"
        lines += ["", f"**{it.hours:g}h · {_VERB[it.kind]} · {it.topic}**{req}", ""]
        lines += [f"- [ ] {st.label} ({st.minutes} min): {st.text}" for st in it.steps]
        if it.done_when:
            lines.append(f"- Done when: {it.done_when}")
        if it.questions:
            lines.append("- Interview questions: " + " · ".join(it.questions))
        if it.links:
            lines.append("- Study from: " + " · ".join(
                f"[{lk.title}]({lk.url})" for lk in it.links))
        elif it.resource:
            lines.append(f"- Resource: {it.resource}")
    return "\n".join(lines) + "\n"
