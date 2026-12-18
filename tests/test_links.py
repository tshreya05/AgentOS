"""Study sessions point to real, hand-checked pages, never to links the model made up."""

from datetime import date
from pathlib import Path

from agentos.agents.links import START_HERE, TOPIC_LINKS, all_links
from agentos.agents.planning import build_study_plan, plan_markdown
from agentos.agents.syllabus import COURSES
from agentos.schemas import GapAnalysis, SessionKind, StudyItem
from tests.test_workflow import RuleModel

PAIRS = Path(__file__).resolve().parents[1] / "eval" / "pairs"
START, END = date(2026, 12, 18), date(2026, 12, 28)


def _plan(pair: str, model=None):
    gold = GapAnalysis.model_validate_json((PAIRS / pair / "labels.json").read_text("utf-8"))
    return gold, build_study_plan(gold, START, END, 2, model=model)


def test_every_syllabus_topic_and_skill_has_links() -> None:
    topics = {(c.skill, t.name) for c in COURSES.values() for t in c.topics}
    assert topics == set(TOPIC_LINKS)
    assert {c.skill for c in COURSES.values()} == set(START_HERE)


def test_links_are_plain_https_pages() -> None:
    for title, url in all_links():
        assert title and url.startswith("https://") and " " not in url


def test_syllabus_sessions_carry_docs_and_a_place_to_start() -> None:
    _, r = _plan("s02")
    first = next(it for it in r.plan.items if it.topic == "Infrastructure as code · Terraform basics")
    assert [lk.kind for lk in first.links] == ["docs", "course"]
    later = next(it for it in r.plan.items if it.topic == "Infrastructure as code · State, modules and environments")
    assert {lk.kind for lk in later.links} == {"docs"}


def test_model_written_topics_get_a_labelled_search_not_an_invented_link() -> None:
    _, r = _plan("s08", model=RuleModel())
    known = {u for _, u in all_links()}
    for it in r.plan.items:
        for lk in it.links:
            assert lk.url in known or (lk.kind == "search" and lk.title.startswith("Search the web"))
    assert any(lk.kind == "search" for it in r.plan.items for lk in it.links)


def test_links_appear_in_the_report_and_old_plans_still_load() -> None:
    gold, r = _plan("s02")
    assert "[Terraform tutorials](https://developer.hashicorp.com/terraform/tutorials)" in plan_markdown(r, gold)
    old = StudyItem(day=START, requirement_id="R1", activity="Read docs", hours=1, kind=SessionKind.LEARN)
    assert old.links == []
