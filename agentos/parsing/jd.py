"""Split a job description into requirements, following the labelling guide's rules.

- Each bullet is a requirement. Bullets under a heading like "Nice to have", "Bonus" or
  "Even better" are `nice`; all others are `must`.
- A bullet is split on " and " only when both halves name a known skill. It is never split
  on "or", and commas inside brackets are examples, not separate requirements.
- Text copied from job sites often loses its bullets. When a JD has no bullets at all, each
  line under a qualifications heading ("Requirements", "What you bring", "Nice to have"...)
  is one requirement; other sections ("About the role", "What we offer") are skipped.
"""

from __future__ import annotations

import re

from agentos.baseline.skills import skills_in
from agentos.schemas import Priority, Requirement

_NICE_HEADING = re.compile(r"nice|bonus|even better|plus|preferred|desirable", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[-–—•·●○◦▪■*✓✔>]|\(?\d{1,2}[.)]|\(?[a-z][.)])\s+(.*)$")

# Headings that introduce qualifications, matched against the whole (short) line.
_QUALIFICATION_HEADING = re.compile(
    r"(?:(?:minimum|basic|required|key|preferred|desired|additional|technical)\s+)?"
    r"(?:requirements|qualifications|skills(?:\s+(?:and|&)\s+experience)?|experience|must[- ]haves?"
    r"|what\s+you(?:'ll|\s+will)?\s+(?:bring|need|have)|what\s+we(?:'re|\s+are)\s+looking\s+for"
    r"|who\s+you\s+are|about\s+you|you\s+(?:have|bring|will\s+need)|you\s+might\s+also\s+have"
    r"|nice[- ]to[- ]haves?|bonus(?:\s+points)?|even\s+better|good\s+to\s+have|desirable|pluses|preferred)",
    re.IGNORECASE,
)
_MAX_HEADING_WORDS = 6
_MAX_REQUIREMENT_WORDS = 45  # longer lines are prose, not a requirement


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


def _bulleted_items(text: str) -> list[tuple[str, Priority]]:
    items: list[tuple[str, Priority]] = []
    priority = Priority.MUST
    for line in text.splitlines():
        m = _BULLET.match(line)
        if not m:
            if line.strip() and len(line.split()) <= _MAX_HEADING_WORDS:  # a heading, not a paragraph
                priority = Priority.NICE if _NICE_HEADING.search(line) else Priority.MUST
            continue
        items.append((m.group(1).strip(), priority))
    return items


def _heading(line: str) -> str | None:
    """'must' or 'nice' for a qualifications heading, 'other' for any other heading, else None."""
    words = line.split()
    if not words or len(words) > _MAX_HEADING_WORDS:
        return None
    bare = line.strip().rstrip(":").strip()
    if _QUALIFICATION_HEADING.fullmatch(bare):
        return "nice" if _NICE_HEADING.search(bare) else "must"
    if line.rstrip().endswith(":") or re.fullmatch(
        r"(?:about|what\s+we\s+offer|benefits|perks|responsibilities|what\s+you(?:'ll|\s+will)\s+do"
        r"|the\s+role|about\s+the\s+(?:role|team|company)|how\s+to\s+apply|compensation|salary)\b.*",
        bare, re.IGNORECASE,
    ):
        return "other"
    return None


def _plain_items(text: str) -> list[tuple[str, Priority]]:
    """Lines under qualifications headings, for JDs pasted without bullet characters."""
    items: list[tuple[str, Priority]] = []
    section: str | None = None
    for line in text.splitlines():
        if not line.strip():
            continue
        kind = _heading(line)
        if kind:
            section = kind
            continue
        if section in ("must", "nice") and len(line.split()) <= _MAX_REQUIREMENT_WORDS:
            items.append((line.strip(), Priority.NICE if section == "nice" else Priority.MUST))
    return items


def parse_jd(text: str) -> list[Requirement]:
    items = _bulleted_items(text) or _plain_items(text)
    reqs: list[Requirement] = []
    counters = {Priority.MUST: 0, Priority.NICE: 0}
    for item, priority in items:
        for part in _split_on_and(item):
            counters[priority] += 1
            prefix = "R" if priority is Priority.MUST else "N"
            reqs.append(Requirement(
                id=f"{prefix}{counters[priority]}", text=part,
                skill=_skill_label(part), priority=priority,
            ))
    return reqs
