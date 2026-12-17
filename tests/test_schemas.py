from datetime import date

import pytest
from pydantic import ValidationError

from agentos.schemas import Gap, GapAnalysis, Requirement, StudyItem, StudyPlan


def test_met_without_evidence_is_rejected() -> None:
    with pytest.raises(ValidationError, match="needs resume evidence"):
        Gap(requirement_id="R1", status="met")


def test_missing_needs_no_evidence() -> None:
    assert Gap(requirement_id="R1", status="missing").evidence == []


def test_every_requirement_needs_a_verdict() -> None:
    with pytest.raises(ValidationError, match="exactly one gap verdict"):
        GapAnalysis(
            pair_id="x",
            requirements=[
                Requirement(id="R1", text="Python", skill="Python"),
                Requirement(id="R2", text="Go", skill="Go"),
            ],
            gaps=[Gap(requirement_id="R1", status="missing")],
        )


def test_study_plan_respects_daily_budget() -> None:
    day = date(2026, 12, 20)
    with pytest.raises(ValidationError, match="over the"):
        StudyPlan(
            goal="Interview prep",
            deadline=date(2026, 12, 28),
            hours_per_day=2,
            items=[
                StudyItem(day=day, requirement_id="R1", activity="Read docs", hours=1.5),
                StudyItem(day=day, requirement_id="R2", activity="Practice", hours=1),
            ],
        )


def test_study_plan_rejects_items_after_deadline() -> None:
    with pytest.raises(ValidationError, match="after the deadline"):
        StudyPlan(
            goal="Interview prep",
            deadline=date(2026, 12, 28),
            hours_per_day=2,
            items=[StudyItem(day=date(2026, 12, 29), requirement_id="R1", activity="x", hours=1)],
        )
