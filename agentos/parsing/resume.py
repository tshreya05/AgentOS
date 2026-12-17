"""Turn a resume file (txt, PDF or DOCX) into numbered lines tagged with their section.

Line numbers are 1-based so evidence can be cited the same way labellers cite resume.txt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

# Heading keywords -> canonical section, checked in order ("Academic / AI Projects" is projects).
_SECTION_KEYWORDS: list[tuple[str, str]] = [
    (r"project|highlights|portfolio", "projects"),
    (r"skills?|competenc|tech(nical)? stack|tools", "skills"),
    (r"experience|employment|work history|career", "experience"),
    (r"education|educational|academic|qualification", "education"),
    (r"certific|courses|training", "certifications"),
    (r"summary|profile|objective|about me", "summary"),
    (r"languages", "languages"),
    (r"publications?|research|papers", "publications"),
    (r"personal|declaration|references|hobbies|interests", "personal"),
]
# Sections that list skills rather than describe work done with them.
LIST_SECTIONS = {"skills", "languages"}
# Date ranges in these sections are not jobs.
_NOT_JOB_SECTIONS = {"education", "certifications", "personal", "publications"}

# \x7f is how pypdf extracts the "•" glyph from standard-font PDFs.
_BULLET = re.compile(r"^\s*(?:[-•*▪●\x7f]\s*)")
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
# "(2020 – 2022)", "Jul 2022 - Jan 2026", "Nov. 2022 – Present", "Sept 2026 – Ongoing"
_RANGE = re.compile(
    rf"(?:(?P<sm>{_MONTH})\s+)?(?P<sy>(?:19|20)\d{{2}})\s*[–—-]\s*"
    rf"(?:(?:(?P<em>{_MONTH})\s+)?(?P<ey>(?:19|20)\d{{2}})"
    r"|(?P<present>present|current|now|ongoing|till date|to date))",
    re.IGNORECASE,
)


def section_of(line: str) -> str | None:
    """Canonical section name if the line looks like a heading, else None."""
    text = line.strip()
    if not text or text.endswith(":") or any(ch.isdigit() for ch in text) or "@" in text:
        return None
    words = re.sub(r"[^A-Za-z&/ ]", " ", text).split()
    if not 1 <= len(words) <= 5:
        return None
    low = " ".join(words).lower()
    for pattern, name in _SECTION_KEYWORDS:
        if re.search(rf"\b(?:{pattern})", low):
            return name
    return None


def _month(token: str | None) -> int:
    return _MONTHS.get((token or "jan")[:3].lower(), 1)


@dataclass(frozen=True)
class ResumeLine:
    number: int          # 1-based
    text: str            # bullet marker removed, whitespace trimmed
    section: str | None  # canonical section name, None before the first heading
    is_heading: bool = False

    @property
    def in_list_section(self) -> bool:
        return self.section in LIST_SECTIONS


@dataclass
class ParsedResume:
    source: Path
    lines: list[ResumeLine]

    @property
    def full_text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    def experience_years(self, as_of: date) -> float:
        """Years covered by dated roles, with overlapping roles counted once."""
        spans: list[tuple[float, float]] = []
        for line in self.lines:
            if line.section in _NOT_JOB_SECTIONS:
                continue
            for m in _RANGE.finditer(line.text):
                start = int(m["sy"]) + (_month(m["sm"]) - 1) / 12
                if m["present"]:
                    end = as_of.year + (as_of.month - 1) / 12
                else:
                    end = int(m["ey"]) + (_month(m["em"]) - 1) / 12
                if end > start:
                    spans.append((start, end))
        total, cur_start, cur_end = 0.0, None, None
        for s, e in sorted(spans):
            if cur_end is None or s > cur_end:
                if cur_end is not None:
                    total += cur_end - cur_start
                cur_start, cur_end = s, e
            else:
                cur_end = max(cur_end, e)
        if cur_end is not None:
            total += cur_end - cur_start
        return round(total, 1)


def _read_raw_lines(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return path.read_text(encoding="utf-8").splitlines()
    if suffix == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages).splitlines()
    if suffix == ".docx":
        return _docx_lines(path)
    raise ValueError(f"unsupported resume format: {path.suffix}")


def _docx_lines(path: Path) -> list[str]:
    """Paragraphs and table rows in document order. Table rows become 'cell: cell'."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    out: list[str] = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            out.append(Paragraph(child, doc).text)
        elif tag == "tbl":
            for row in Table(child, doc).rows:
                out.append(": ".join(c.text.strip() for c in row.cells if c.text.strip()))
    return out


def load_resume(path: str | Path) -> ParsedResume:
    path = Path(path)
    lines: list[ResumeLine] = []
    section: str | None = None
    for i, raw in enumerate(_read_raw_lines(path), start=1):
        text = _BULLET.sub("", raw).strip()
        heading = section_of(text)
        if heading:
            section = heading
        lines.append(ResumeLine(i, text, section, is_heading=bool(heading)))
    return ParsedResume(path, lines)


def primary_resume_file(pair_dir: Path) -> Path:
    """The file an analyser should read: the PDF/DOCX if one exists, otherwise resume.txt."""
    for name in ("resume.pdf", "resume.docx", "resume.txt"):
        if (pair_dir / name).is_file():
            return pair_dir / name
    raise FileNotFoundError(f"no resume in {pair_dir}")
