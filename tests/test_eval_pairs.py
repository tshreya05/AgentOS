"""Every eval pair has its source files, and generated files exist where a layout is declared."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAIRS = ROOT / "eval" / "pairs"
sys.path.insert(0, str(ROOT / "eval" / "tools"))
from render_pairs import LAYOUTS

PAIR_DIRS = sorted(p for p in PAIRS.iterdir() if p.is_dir() and p.name[0] in "sr")


@pytest.mark.parametrize("pair", PAIR_DIRS, ids=lambda p: p.name)
def test_pair_has_resume_and_jd(pair: Path) -> None:
    assert (pair / "resume.txt").is_file(), "resume.txt is the line-numbered source for labels"
    if pair.name.startswith("r") and not (pair / "jd.txt").exists():
        pytest.skip("real pair still waiting for its job description")
    assert (pair / "jd.txt").is_file()


@pytest.mark.parametrize("pair_id", sorted(LAYOUTS))
def test_rendered_resume_exists(pair_id: str) -> None:
    kind, _ = LAYOUTS[pair_id]
    assert (PAIRS / pair_id / f"resume.{kind}").is_file(), "run eval/tools/render_pairs.py"
