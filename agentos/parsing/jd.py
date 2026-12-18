"""Split a job description into requirements, following the labelling guide's rules.

- Each bullet is a requirement. Bullets under a heading like "Nice to have", "Bonus" or
  "Even better" are `nice`; all others are `must`.
- A bullet is split on " and " only when both halves name a known skill. It is never split
  on "or", and commas inside brackets are examples, not separate requirements.
- Numbered headings ("2. Key Responsibilities") are headings, not requirements. Sections
  that are not about the candidate ("Example projects", "Interview process", "Benefits")
  are skipped. Rows of a pasted table ("Backend<TAB>FastAPI, REST APIs") under a skills
  heading give one requirement per listed skill. Repeated requirements are kept once.
- Text copied from job sites often loses its bullets. When a JD has no bullets at all, each
  line under a qualifications heading ("Requirements", "What you bring", "Nice to have"...)
  is one requirement; other sections ("About the role", "What we offer") are skipped.
"""

from __future__ import annotations

import re

from agentos.baseline.skills import skills_in
from agentos.schemas import Priority, Requirement

_NICE_HEADING = re.compile(r"nice|bonus|even better|plus|preferred|desirable|good[- ]to[- ]have", re.IGNORECASE)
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
# Sections whose bullets are not requirements of the candidate.
_SKIP_HEADING = re.compile(
    r"example\s+projects?|projects?\s+you|interview|hiring\s+process|selection\s+process"
    r"|how\s+to\s+apply|what\s+we\s+offer|benefits|perks|compensation|salary|about\s+(?:us|the\s+company)"
    r"|why\s+join|role\s+overview|overview|summary|job\s+summary",
    re.IGNORECASE,
)
# Words that mark a short numbered line as a section heading ("3. Required Technical Skills").
_SECTION_WORD = re.compile(
    r"overview|responsibilit|requirement|qualification|skills|profile|nice|good[- ]to[- ]have|bonus"
    r"|preferred|desirable|projects?|interview|evaluation|benefits|perks|offer|about|apply|experience",
    re.IGNORECASE,
)
_NUMBERED = re.compile(r"^\s*\(?\d{1,2}[.)]\s+(.*)$")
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


def _section_heading(line: str) -> str | None:
    """The heading text if this line is a section heading, numbered or not."""
    m = _NUMBERED.match(line)
    if not m and _BULLET.match(line):
        return None
    bare = (m.group(1) if m else line).strip().rstrip(":").strip()
    limit = _MAX_HEADING_WORDS + (3 if m else 0)  # "5. Example Projects You Should Be Able to Build"
    if not bare or len(bare.split()) > limit or "\t" in line:
        return None
    if m:  # "1. Python" is a list item; "1. Role Overview" is a heading
        return bare if _SECTION_WORD.search(bare) and not re.search(r"[.:]", bare) else None
    return bare


def _table_items(line: str) -> list[str]:
    """Skills from a pasted table row: 'Backend<TAB>FastAPI, REST APIs' -> ['FastAPI', 'REST APIs']."""
    cells = [c.strip() for c in line.split("\t") if c.strip()]
    if len(cells) != 2 or re.fullmatch(r"(?:skill\s+)?(?:category|area)", cells[0], re.IGNORECASE):
        return []
    return [x.strip(" .") for x in re.split(r",(?![^()]*\))", cells[1]) if x.strip(" .")]


def _bulleted_items(text: str) -> list[tuple[str, Priority]]:
    items: list[tuple[str, Priority]] = []
    priority = Priority.MUST
    skip = False
    for line in text.splitlines():
        heading = _section_heading(line)
        if heading is not None:
            priority = Priority.NICE if _NICE_HEADING.search(heading) else Priority.MUST
            skip = bool(_SKIP_HEADING.search(heading)) and not _QUALIFICATION_HEADING.search(heading)
            continue
        if skip:
            continue
        if "\t" in line:
            items.extend((x, priority) for x in _table_items(line))
            continue
        m = _BULLET.match(line)
        if m:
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
    seen: set[str] = set()
    for item, priority in items:
        for part in _split_on_and(item):
            key = re.sub(r"[^a-z0-9+#]+", " ", part.lower()).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            counters[priority] += 1
            prefix = "R" if priority is Priority.MUST else "N"
            reqs.append(Requirement(
                id=f"{prefix}{counters[priority]}", text=part,
                skill=_skill_label(part), priority=priority,
            ))
    return reqs
