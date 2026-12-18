"""The labelling page saves a person's verdicts for the real pairs, and never shows the model's.

These tests build a fake real pair from the synthetic s01 files in a temporary folder.
"""

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_workflow import RuleModel

from agentos.api import create_app
from agentos.schemas import GapAnalysis

PAIRS = Path(__file__).resolve().parents[1] / "eval" / "pairs"


@pytest.fixture
def pairs(tmp_path: Path) -> Path:
    root = tmp_path / "pairs"
    d = root / "r01"
    d.mkdir(parents=True)
    for name in ("resume.txt", "jd.txt"):
        shutil.copy(PAIRS / "s01" / name, d / name)
    gold = json.loads((PAIRS / "s01" / "labels.json").read_text("utf-8"))
    draft = {"_how_to": "fill in", "pair_id": "r01", "requirements": gold["requirements"],
             "gaps": [{"requirement_id": r["id"], "status": "TODO", "evidence": [], "note": ""}
                      for r in gold["requirements"]]}
    (d / "labels.draft.json").write_text(json.dumps(draft), "utf-8")
    shutil.copytree(PAIRS / "s01", root / "s01")  # synthetic pairs are not offered here
    return root


@pytest.fixture
def client(tmp_path: Path, pairs: Path):
    with TestClient(create_app(tmp_path / "data", RuleModel(), pairs_dir=pairs)) as c:
        yield c


def _gold() -> dict:
    return json.loads((PAIRS / "s01" / "labels.json").read_text("utf-8"))


def test_lists_only_real_pairs_with_progress(client: TestClient) -> None:
    listed = client.get("/api/labels").json()
    assert [p["id"] for p in listed] == ["r01"]
    assert listed[0]["done"] == 0 and listed[0]["total"] == len(_gold()["requirements"])


def test_pair_shows_resume_and_requirements_but_no_model_verdicts(client: TestClient) -> None:
    p = client.get("/api/labels/r01").json()
    assert p["resume_lines"][0] == (PAIRS / "s01" / "resume.txt").read_text("utf-8").splitlines()[0]
    assert {g["status"] for g in p["gaps"]} == {"TODO"}
    assert "note" not in json.dumps(p["requirements"])  # nothing from an analyser run


def test_bad_ids_are_refused(client: TestClient) -> None:
    for bad in ("s01", "..", "r1", "r99"):
        assert client.get(f"/api/labels/{bad}").status_code == 404


def test_partial_progress_is_saved_as_a_draft(client: TestClient, pairs: Path) -> None:
    gaps = client.get("/api/labels/r01").json()["gaps"]
    gaps[0] = {**gaps[0], "status": "missing"}
    r = client.put("/api/labels/r01", json={"gaps": gaps}).json()
    assert r == {"done": 1, "total": len(gaps), "final": False, "needs_line": []}
    assert not (pairs / "r01" / "labels.json").exists()
    assert client.get("/api/labels/r01").json()["gaps"][0]["status"] == "missing"


def test_quotes_must_come_from_the_cited_line(client: TestClient) -> None:
    gaps = client.get("/api/labels/r01").json()["gaps"]
    gaps[0] = {**gaps[0], "status": "met", "evidence": [{"resume_line": 1, "quote": "not on this line at all"}]}
    assert client.put("/api/labels/r01", json={"gaps": gaps}).status_code == 422
    gaps[0]["evidence"] = [{"resume_line": 9999, "quote": "x"}]
    assert client.put("/api/labels/r01", json={"gaps": gaps}).status_code == 422


def test_met_without_a_line_stays_a_draft(client: TestClient, pairs: Path) -> None:
    gold = _gold()["gaps"]
    gaps = [{**g, "evidence": []} if i == 0 else g for i, g in enumerate(gold)]
    gaps[0]["status"] = "met"
    r = client.put("/api/labels/r01", json={"gaps": gaps}).json()
    assert r["final"] is False and r["needs_line"] == [gaps[0]["requirement_id"]]
    assert not (pairs / "r01" / "labels.json").exists()


def test_finished_labels_are_written_as_valid_labels_json(client: TestClient, pairs: Path) -> None:
    r = client.put("/api/labels/r01", json={"gaps": _gold()["gaps"]}).json()
    assert r["final"] is True
    saved = GapAnalysis.model_validate_json((pairs / "r01" / "labels.json").read_text("utf-8"))
    assert saved.pair_id == "r01" and len(saved.gaps) == len(_gold()["gaps"])
    assert client.get("/api/labels").json()[0]["final"] is True


def test_every_requirement_needs_exactly_one_verdict(client: TestClient) -> None:
    gaps = client.get("/api/labels/r01").json()["gaps"]
    assert client.put("/api/labels/r01", json={"gaps": gaps[1:]}).status_code == 422
    assert client.put("/api/labels/r01", json={"gaps": [{**gaps[0], "status": "maybe"}, *gaps[1:]]}).status_code == 422
