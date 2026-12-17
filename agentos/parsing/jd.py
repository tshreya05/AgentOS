"""Split a job description into requirements, following the labelling guide's rules.

- Each bullet is a requirement. Bullets under a heading like "Nice to have", "Bonus" or
  "Even better" are `nice`; all others are `must`.
- A bullet is split on " and " only when both halves name a known skill. It is never split
  on "or", and commas inside brackets are examples, not separate requirements.
"""

from __future__ import annotations

import re

from agentos.baseline.skills import skills_in
from agentos.schemas import Priority, Requirement

_NICE_HEADING = re.compile(r"nice|bonus|even better|plus|preferred|desirable", re.IGNORECASE)
_BULLET = re.compile(r"^\s*[-•*]\s+(.*)$")


def _split_on_and(text: str) -> list[str]:
    """Split on ' and ' or ';' when each half names a different skill ("Java and Spring Boot")."""
    for sep in (r"\s*;\s*", r"\s+and\s+"):
        parts = re.split(sep, text)
        if len(parts) != 2:
            continue
        a, b = ({s.name for s in skills_in(p)} for p in parts)
        if a and b and not (a & b):
            return [p.strip(" ,;") for p in parts]
    return [text]


def _skill_label(text: str) -> str:
    found = skills_in(text)
    tools = [s.name for s in found if s.kind == "tool"]
    concepts = [s.name for s in found if s.kind == "concept"]
    names = tools or concepts
    return " / ".join(names[:3]) if names else text[:40]


def parse_jd(text: str) -> list[Requirement]:
    reqs: list[Requirement] = []
    priority = Priority.MUST
    counters = {Priority.MUST: 0, Priority.NICE: 0}
    for line in text.splitlines():
        m = _BULLET.match(line)
        if not m:
            if line.strip() and len(line.split()) <= 6:  # a heading, not a paragraph
                priority = Priority.NICE if _NICE_HEADING.search(line) else Priority.MUST
            continue
        for part in _split_on_and(m.group(1).strip()):
            counters[priority] += 1
            prefix = "R" if priority is Priority.MUST else "N"
            reqs.append(Requirement(
                id=f"{prefix}{counters[priority]}", text=part,
                skill=_skill_label(part), priority=priority,
            ))
    return reqs
