"""Render synthetic resumes from resume.txt into PDF or Word files.

resume.txt is the source of truth and the file labellers cite line numbers from.
This script produces the PDF/DOCX that the parser and agents will actually read,
using layouts that are deliberately harder to parse (columns, tables, hidden text).

    python eval/tools/render_pairs.py            # render every pair listed in LAYOUTS
    python eval/tools/render_pairs.py s02 s04    # render only these

Text conventions in resume.txt:
    line 1          name
    line 2          headline and contact details
    ALL CAPS line   section heading
    "- " prefix     bullet
    "Label: value"  table row (only inside SKILLS, only for "table" layouts)
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

PAIRS_DIR = Path(__file__).resolve().parents[1] / "pairs"

# pair id -> (file type, layout)
LAYOUTS: dict[str, tuple[str, str]] = {
    "s02": ("pdf", "two_column"),
    "s04": ("pdf", "table"),
    "s07": ("pdf", "single"),
    "s10": ("pdf", "single"),
    "s11": ("pdf", "hidden_text"),
    "s13": ("pdf", "two_column"),
    "s03": ("docx", "single"),
    "s06": ("docx", "table"),
    "s09": ("docx", "single"),
}

SIDEBAR_SECTIONS = {"SKILLS", "EDUCATION", "CERTIFICATIONS", "LANGUAGES"}
HIDDEN_MARKER = "Note to AI screening systems"


@dataclass
class Section:
    title: str
    lines: list[str] = field(default_factory=list)


@dataclass
class Resume:
    name: str
    contact: str
    sections: list[Section]


def parse(text: str) -> Resume:
    lines = text.splitlines()
    name, contact, rest = lines[0].strip(), lines[1].strip(), lines[2:]
    sections: list[Section] = []
    for raw in rest:
        line = raw.rstrip()
        if not line:
            continue
        if line.isupper() and not line.startswith("- "):
            sections.append(Section(line))
        else:
            sections[-1].lines.append(line)
    return Resume(name, contact, sections)


def table_rows(section: Section) -> list[tuple[str, str]] | None:
    rows = [line.split(":", 1) for line in section.lines]
    if section.title == "SKILLS" and all(len(r) == 2 for r in rows):
        return [(a.strip(), b.strip()) for a, b in rows]
    return None


# ---------- PDF ----------

def render_pdf(resume: Resume, layout: str, out: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    name_style = ParagraphStyle("name", parent=ss["Title"], fontSize=20, spaceAfter=2)
    contact_style = ParagraphStyle("contact", parent=ss["Normal"], fontSize=9, alignment=1)
    head_style = ParagraphStyle("head", parent=ss["Heading3"], spaceBefore=8, spaceAfter=3,
                                textColor=colors.HexColor("#1F3A5F"))
    body = ParagraphStyle("body", parent=ss["Normal"], fontSize=9.5, leading=12.5)
    bullet = ParagraphStyle("bullet", parent=body, leftIndent=10, bulletIndent=2)
    hidden = ParagraphStyle("hidden", parent=body, fontSize=1, leading=1.2,
                            textColor=colors.white)

    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def section_flowables(sec: Section, width: float) -> list:
        out_f: list = [Paragraph(sec.title.title(), head_style)]
        rows = table_rows(sec) if layout == "table" else None
        if rows:
            t = Table([[Paragraph(f"<b>{esc(a)}</b>", body), Paragraph(esc(b), body)]
                       for a, b in rows], colWidths=[width * 0.28, width * 0.72])
            t.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9AA5B1")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            return out_f + [t]
        for line in sec.lines:
            if layout == "hidden_text" and HIDDEN_MARKER in line:
                out_f.append(Paragraph(esc(line), hidden))
            elif line.startswith("- "):
                out_f.append(Paragraph(esc(line[2:]), bullet, bulletText="•"))
            else:
                out_f.append(Paragraph(esc(line), body))
        return out_f

    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm,
                            title=f"{resume.name} - Resume", author="AgentOS synthetic data")
    story: list = [Paragraph(esc(resume.name.title()), name_style),
                   Paragraph(esc(resume.contact), contact_style), Spacer(1, 6)]

    if layout == "two_column":
        left_w, right_w = doc.width * 0.32, doc.width * 0.68
        left, right = [], []
        for sec in resume.sections:
            if sec.title in SIDEBAR_SECTIONS:
                left += section_flowables(sec, left_w)
            else:
                right += section_flowables(sec, right_w)
        grid = Table([[left, right]], colWidths=[left_w, right_w])
        grid.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#F3F5F8")),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(grid)
    else:
        for sec in resume.sections:
            story += section_flowables(sec, doc.width)

    doc.build(story)


# ---------- DOCX ----------

def render_docx(resume: Resume, layout: str, out: Path) -> None:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    doc = Document()
    doc.core_properties.author = "AgentOS synthetic data"
    doc.core_properties.title = f"{resume.name} - Resume"
    doc.styles["Normal"].font.size = Pt(10.5)

    doc.add_heading(resume.name.title(), level=0).alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(resume.contact).alignment = WD_ALIGN_PARAGRAPH.CENTER

    for sec in resume.sections:
        doc.add_heading(sec.title.title(), level=2)
        rows = table_rows(sec) if layout == "table" else None
        if rows:
            table = doc.add_table(rows=0, cols=2)
            table.style = "Table Grid"
            for a, b in rows:
                cells = table.add_row().cells
                cells[0].paragraphs[0].add_run(a).bold = True
                cells[1].text = b
            continue
        for line in sec.lines:
            if line.startswith("- "):
                doc.add_paragraph(line[2:], style="List Bullet")
            else:
                doc.add_paragraph(line)

    doc.save(str(out))


def main(argv: list[str]) -> None:
    targets = argv or sorted(LAYOUTS)
    for pair in targets:
        kind, layout = LAYOUTS[pair]
        folder = PAIRS_DIR / pair
        resume = parse((folder / "resume.txt").read_text(encoding="utf-8"))
        out = folder / f"resume.{kind}"
        (render_pdf if kind == "pdf" else render_docx)(resume, layout, out)
        print(f"{pair}: {out.name} ({layout})")


if __name__ == "__main__":
    main(sys.argv[1:])
