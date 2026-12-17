"""No-AI baseline gap analyser: keyword and skill matching only.

For each requirement:
1. Find the skills it names. If it names specific tools, only those count, unless it marks
   them as examples ("such as", "or similar", "preferred", ...), in which case the broader
   concept counts too.
2. Search the resume:
   - found in a work, project or summary line   -> met
   - found only in a skills/languages list      -> partial
   - only a related tool found (MySQL for PostgreSQL) -> partial
   - nothing                                    -> missing
3. "N+ years" requirements: a match with fewer dated years than N is downgraded to partial.
   A years requirement that names no known skill is judged on total dated experience.

This is the reference the agent has to beat; it is deliberately simple.
"""

from __future__ import annotations

import re
from datetime import date

from agentos.baseline.skills import BY_NAME, RELATED, Skill, mentions, skills_in
from agentos.parsing.jd import parse_jd
from agentos.parsing.resume import ParsedResume, ResumeLine
from agentos.schemas import Evidence, Gap, GapAnalysis, Requirement, Status

_EXAMPLE_MARKERS = re.compile(
    r"such as|or similar|or another|or other|for example|e\.g\.|preferred|including|\(",
    re.IGNORECASE,
)
_YEARS = re.compile(r"(\d+)\+?\s*years?", re.IGNORECASE)


def _target_skills(text: str) -> list[Skill]:
    found = skills_in(text)
    tools = [s for s in found if s.kind == "tool"]
    concepts = [s for s in found if s.kind == "concept"]
    if tools and not _EXAMPLE_MARKERS.search(text):
        return tools
    return tools + concepts


def _find(skills: list[Skill], lines: list[ResumeLine]) -> tuple[ResumeLine | None, bool]:
    """Best matching line and whether it is in a skills list rather than described work."""
    work = [ln for ln in lines if ln.text and not ln.in_list_section]
    listed = [ln for ln in lines if ln.text and ln.in_list_section]
    for pool, is_list in ((work, False), (listed, True)):
        for ln in pool:
            if any(mentions(s, ln.text) for s in skills):
                return ln, is_list
    return None, False


def _evidence(line: ResumeLine) -> list[Evidence]:
    return [Evidence(resume_line=line.number, quote=line.text)]


def judge(req: Requirement, resume: ParsedResume, as_of: date) -> Gap:
    # Skip the header (name/contact) and section-heading lines when searching.
    lines = [ln for ln in resume.lines if ln.section is not None and ln.text.lower() != ln.section]
    skills = _target_skills(req.text)
    years = _YEARS.search(req.text)
    needed = int(years.group(1)) if years else None
    have = resume.experience_years(as_of)

    if not skills:
        if needed is not None and have >= needed:
            dated = next((ln for ln in lines if re.search(r"\(\D*\d{4}\s*[–—-]", ln.text)), None)
            if dated:
                return Gap(requirement_id=req.id, status=Status.PARTIAL, evidence=_evidence(dated),
                           note=f"{have} dated years overall; the specific area is not identified.")
        return Gap(requirement_id=req.id, status=Status.MISSING, note="No known skill to match.")

    line, is_list = _find(skills, lines)
    if line is not None:
        status = Status.PARTIAL if is_list else Status.MET
        note = "Listed in skills only." if is_list else ""
        if needed is not None and have < needed:
            status, note = Status.PARTIAL, f"{have} dated years against {needed}+."
        return Gap(requirement_id=req.id, status=status, evidence=_evidence(line), note=note)

    related = [BY_NAME[r] for s in skills for r in RELATED.get(s.name, ()) if r in BY_NAME]
    if related:
        line, _ = _find(related, lines)
        if line is not None:
            return Gap(requirement_id=req.id, status=Status.PARTIAL, evidence=_evidence(line),
                       note="Related tool only.")
    return Gap(requirement_id=req.id, status=Status.MISSING)


def analyze(
    resume: ParsedResume,
    jd_text: str,
    pair_id: str,
    as_of: date,
    requirements: list[Requirement] | None = None,
) -> GapAnalysis:
    """Gap analysis. Pass `requirements` to judge a fixed list (e.g. the gold one)."""
    reqs = requirements if requirements is not None else parse_jd(jd_text)
    return GapAnalysis(
        pair_id=pair_id, requirements=reqs, gaps=[judge(r, resume, as_of) for r in reqs]
    )
