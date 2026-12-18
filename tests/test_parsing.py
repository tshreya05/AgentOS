from datetime import date
from pathlib import Path

import pytest

from agentos.parsing.jd import parse_jd
from agentos.parsing.resume import load_resume, primary_resume_file, section_of

PAIRS = Path(__file__).resolve().parents[1] / "eval" / "pairs"


def _write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "resume.txt"
    p.write_text(text, encoding="utf-8")
    return p


def test_txt_sections_and_bullets(tmp_path: Path) -> None:
    r = load_resume(_write(tmp_path, "A B\ncontact\n\nEXPERIENCE\n- Built APIs\n\nSKILLS\nPython\n"))
    by_text = {ln.text: ln for ln in r.lines}
    assert by_text["Built APIs"].section == "experience"
    assert by_text["Built APIs"].number == 5
    assert by_text["Python"].in_list_section
    assert not by_text["Built APIs"].in_list_section


def test_experience_years_merges_overlaps(tmp_path: Path) -> None:
    text = "N\nc\nEXPERIENCE\nA, X (2020 – 2022)\nB, Y (2021 – Present)\nC, Z (Jun 2018 – Jan 2019)\n"
    years = load_resume(_write(tmp_path, text)).experience_years(date(2024, 1, 1))
    assert years == 4.6  # 2020-2024 merged (4.0) + Jun 2018-Jan 2019 (0.58)


@pytest.mark.parametrize("line, section", [
    ("PROFESSIONAL SUMMARY", "summary"),
    ("CORE TECHNICAL SKILLS", "skills"),
    ("Work Experience", "experience"),
    ("ACADEMIC / AI PROJECTS", "projects"),
    ("Educational Details", "education"),
    ("Personal Details", "personal"),
    ("Data Science & Analytics:", None),      # ends with a colon: a skills sub-label
    ("Senior Engineer, Acme 2020", None),     # has digits
    ("Built a skills matrix for the team and ran weekly reviews", None),  # too long
])
def test_section_headings(line: str, section: str | None) -> None:
    assert section_of(line) == section


def test_real_world_date_formats(tmp_path: Path) -> None:
    text = (
        "N\nc\nWORK EXPERIENCE\nEngineer | Acme Jul 2022 - Jan 2024\n"
        "Dev, Beta Nov. 2020 – Jul. 2022\nIntern, Gamma Sept 2024 – Ongoing\n"
        "EDUCATION\nSome University 2014 - 2018\n"
    )
    # Nov 2020 - Jan 2024 (3.2) + Sep 2024 - Jan 2025 (0.3); the education range is ignored
    years = load_resume(_write(tmp_path, text)).experience_years(date(2025, 1, 1))
    assert years == 3.5


def test_pdf_bullets_are_stripped() -> None:
    r = load_resume(PAIRS / "s11" / "resume.pdf")
    assert any(ln.text.startswith("Built REST APIs") for ln in r.lines)


def test_docx_table_rows_become_lines() -> None:
    r = load_resume(PAIRS / "s06" / "resume.docx")
    assert any(ln.text.startswith("Frameworks: React") and ln.in_list_section for ln in r.lines)


def test_primary_file_prefers_pdf_or_docx() -> None:
    assert primary_resume_file(PAIRS / "s02").name == "resume.pdf"
    assert primary_resume_file(PAIRS / "s01").name == "resume.txt"


def test_jd_priorities_and_splitting() -> None:
    jd = (
        "Title\n\nRequirements\n- Java and Spring Boot\n- Playwright or Selenium\n"
        "- Pricing and packaging\n\nNice to have\n- Rust\n"
    )
    reqs = parse_jd(jd)
    assert [r.text for r in reqs] == [
        "Java", "Spring Boot", "Playwright or Selenium", "Pricing and packaging", "Rust",
    ]
    assert [r.id for r in reqs] == ["R1", "R2", "R3", "R4", "N1"]
    assert reqs[-1].priority.value == "nice"


def test_jd_paragraph_with_plus_is_not_a_heading() -> None:
    jd = "Title\nRequirements\nA long paragraph that says experience is a plus for some people here\n- Go\n"
    assert parse_jd(jd)[0].priority.value == "must"


def test_jd_without_bullets_reads_lines_under_qualification_headings() -> None:
    """Text pasted from a job site often loses its bullet characters."""
    jd = (
        "Generative AI Engineer\n\nLocation: Remote\n\nAbout the role\n"
        "Build and ship LLM-powered features that customers use every day.\n\n"
        "What you bring\n\nStrong Python\nKubernetes in production\n"
        "Experience with search or ranking systems\n\n"
        "Nice to have\nFine-tuning with LoRA\n\n"
        "What we offer\nCompetitive pay and a learning budget.\n"
    )
    reqs = parse_jd(jd)
    assert [(r.id, r.text) for r in reqs] == [
        ("R1", "Strong Python"),
        ("R2", "Kubernetes in production"),
        ("R3", "Experience with search or ranking systems"),
        ("N1", "Fine-tuning with LoRA"),
    ]


def test_jd_plain_text_without_qualification_heading_gives_nothing() -> None:
    assert parse_jd("Engineer\n\nAbout the role\nWe build things.\n\nWhat we offer\nPay.\n") == []


@pytest.mark.parametrize("bullet", ["–", "·", "●", "▪", "✓", "1.", "2)", "(a)"])
def test_jd_other_bullet_styles(bullet: str) -> None:
    reqs = parse_jd(f"Title\nRequirements\n{bullet} Go\n\nNice to have\n{bullet} Rust\n")
    assert [(r.id, r.text) for r in reqs] == [("R1", "Go"), ("N1", "Rust")]


NUMBERED_JD = """Job Title: AI Engineer
1. Role Overview
- We are a fast-growing team.
2. Key Responsibilities
- Build AI agents that use tools.
3. Required Technical Skills
Category\tRequired Skills
Backend\tFastAPI, REST APIs
Databases\tSQL, PostgreSQL
4. Good-to-Have Skills
- Redis and Celery.
5. Example Projects You Should Be Able to Build
1. Resume Analyzer: compare resumes with job descriptions.
6. Interview Evaluation Areas
- System design.
7. Expected Candidate Profile
- Strong SQL.
- Bachelor's degree in Computer Science.
"""


def test_numbered_headings_sections_and_tables() -> None:
    reqs = parse_jd(NUMBERED_JD)
    texts = [r.text for r in reqs]
    assert texts == ["Build AI agents that use tools.", "FastAPI", "REST APIs", "SQL", "PostgreSQL",
                     "Redis and Celery.", "Strong SQL.", "Bachelor's degree in Computer Science."]
    assert [r.priority.value for r in reqs].count("nice") == 1
    assert not any("Overview" in t or "Example" in t or "design" in t for t in texts)


def test_numbered_list_items_stay_requirements() -> None:
    reqs = parse_jd("Requirements\n1. Python\n2. Experience with Docker.\n3. Python\n")
    assert [r.text for r in reqs] == ["Python", "Experience with Docker."]
