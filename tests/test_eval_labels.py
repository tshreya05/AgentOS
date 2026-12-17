"""Every labels.json in eval/pairs must match the GapAnalysis schema."""

import json
from pathlib import Path

import pytest

from agentos.schemas import GapAnalysis

PAIRS = Path(__file__).resolve().parents[1] / "eval" / "pairs"
LABEL_FILES = sorted(PAIRS.glob("*/labels.json"))


@pytest.mark.parametrize("path", LABEL_FILES, ids=lambda p: p.parent.name)
def test_labels_are_valid(path: Path) -> None:
    GapAnalysis.model_validate(json.loads(path.read_text(encoding="utf-8")))
