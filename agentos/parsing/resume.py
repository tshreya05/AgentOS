"""Turn a resume file (txt, PDF or DOCX) into numbered lines tagged with their section.

Line numbers are 1-based so evidence can be cited the same way labellers cite resume.txt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

KNOWN_SECTIONS = {
    "summary", "profile", "experience", "work experience", "employment", "skills",
    "education", "certifications", "languages", "projects", "publications", "portfolio",
}
# Sections that list skills rather than describe work done with them.
LIST_SECTIONS = {"skills", "languages"}

# \x7f is how pypdf extracts the "•" glyph from standard-font PDFs.
_BULLET = re.compile(r"^\s*(?:[-•*▪●\x7f]\s*)")
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_RANGE = re.compile(
    r"\((?:(?P<sm>[A-Za-z]{3})[a-z]*\s+)?(?P<sy>\d{4})\s*[–—-]\s*"
    r"(?:(?:(?P<em>[A-Za-z]{3})[a-z]*\s+)?(?P<ey>\d{4})|(?P<present>present|current|now))\)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ResumeLine:
    number: int          # 1-based
    text: str            # bullet marker removed, whitespace trimmed
    section: str | None  # lower-case section name, None before the first heading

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
            for m in _RANGE.finditer(line.text):
                start = int(m["sy"]) + (_MONTHS.get((m["sm"] or "jan").lower(), 1) - 1) / 12
                if m["present"]:
                    end = as_of.year + (as_of.month - 1) / 12
                else:
                    end = int(m["ey"]) + (_MONTHS.get((m["em"] or "jan").lower(), 1) - 1) / 12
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
        if text.lower() in KNOWN_SECTIONS:
            section = text.lower()
        lines.append(ResumeLine(i, text, section))
    return ParsedResume(path, lines)


def primary_resume_file(pair_dir: Path) -> Path:
    """The file an analyser should read: the PDF/DOCX if one exists, otherwise resume.txt."""
    for name in ("resume.pdf", "resume.docx", "resume.txt"):
        if (pair_dir / name).is_file():
            return pair_dir / name
    raise FileNotFoundError(f"no resume in {pair_dir}")
