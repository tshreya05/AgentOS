"""Shared data contracts for every phase.

The baseline (Phase 1), the agents (Phases 2-3), the API (Phase 5) and the eval harness
all read and write these types, so results from each can be compared directly.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Priority(str, Enum):
    MUST = "must"
    NICE = "nice"


class Status(str, Enum):
    MET = "met"
    PARTIAL = "partial"
    MISSING = "missing"


class Requirement(BaseModel):
    """One requirement taken from the job description."""

    id: str = Field(description="Stable id, e.g. 'R1'.")
    text: str = Field(description="Requirement as written in the JD.")
    skill: str = Field(description="Normalised skill name, e.g. 'Kubernetes'.")
    priority: Priority = Priority.MUST


class Evidence(BaseModel):
    """A pointer to the resume line that supports a claim. Grounding is measured on these."""

    resume_line: int = Field(ge=1, description="1-based line number in the parsed resume.")
    quote: str = Field(min_length=1, description="Exact text from that line.")


class Gap(BaseModel):
    """The verdict for one requirement."""

    requirement_id: str
    status: Status
    evidence: list[Evidence] = Field(default_factory=list)
    note: str = ""

    @model_validator(mode="after")
    def _evidence_matches_status(self) -> Gap:
        # A met or partial verdict must be grounded in the resume; "missing" has nothing to cite.
        if self.status in (Status.MET, Status.PARTIAL) and not self.evidence:
            raise ValueError(f"{self.requirement_id}: '{self.status.value}' needs resume evidence")
        return self


class GapAnalysis(BaseModel):
    pair_id: str
    requirements: list[Requirement]
    gaps: list[Gap]

    @model_validator(mode="after")
    def _one_gap_per_requirement(self) -> GapAnalysis:
        req_ids = [r.id for r in self.requirements]
        gap_ids = [g.requirement_id for g in self.gaps]
        if len(set(req_ids)) != len(req_ids):
            raise ValueError("duplicate requirement ids")
        if sorted(gap_ids) != sorted(req_ids):
            raise ValueError("each requirement needs exactly one gap verdict")
        return self


class SessionKind(str, Enum):
    LEARN = "learn"            # a missing skill: learn a topic from scratch
    STRENGTHEN = "strengthen"  # a partial skill: the topics the resume does not show yet
    REVISE = "revise"          # a skill the resume already shows: recap and likely questions
    STORY = "story"            # experience, years, domain or behaviour: prepare what to say
    QUIZ = "quiz"              # spaced recall of topics from earlier days
    PROJECT = "project"        # spare time: a small build that ties a skill's topics together
    REVIEW = "review"          # the final mock interview


class SessionStep(BaseModel):
    label: str                 # "Learn", "Practise", "Check", ...
    minutes: int = Field(ge=0, le=720)
    text: str


class StudyLink(BaseModel):
    """A page to study from. Only hand-checked links, or a plainly labelled web search."""

    title: str
    url: str = Field(pattern=r"^https://")
    kind: Literal["docs", "course", "search"] = "docs"


class StudyItem(BaseModel):
    day: date
    requirement_id: str
    activity: str              # one-line headline (kept for plain-text reports and older runs)
    hours: float = Field(gt=0, le=12)
    id: str = ""
    kind: SessionKind = SessionKind.LEARN
    topic: str = ""            # e.g. "SQL · Window functions"
    steps: list[SessionStep] = Field(default_factory=list)
    done_when: str = ""
    questions: list[str] = Field(default_factory=list)
    resource: str = ""
    links: list[StudyLink] = Field(default_factory=list)


class StudyPlan(BaseModel):
    goal: str
    deadline: date
    hours_per_day: float = Field(gt=0, le=12)
    items: list[StudyItem]

    @model_validator(mode="after")
    def _fits_time_available(self) -> StudyPlan:
        per_day: dict[date, float] = {}
        for item in self.items:
            if item.day > self.deadline:
                raise ValueError(f"item on {item.day} is after the deadline {self.deadline}")
            per_day[item.day] = per_day.get(item.day, 0) + item.hours
        over = {d: h for d, h in per_day.items() if h > self.hours_per_day}
        if over:
            raise ValueError(f"days over the {self.hours_per_day}h budget: {over}")
        return self


class TaskState(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    AWAITING_APPROVAL = "awaiting_approval"


class Task(BaseModel):
    """A step produced by the Planner agent."""

    id: str
    title: str
    agent: str = Field(description="Which specialist runs it, e.g. 'profile', 'research'.")
    depends_on: list[str] = Field(default_factory=list)
    completion_criteria: str
    needs_approval: bool = False
    state: TaskState = TaskState.PENDING
