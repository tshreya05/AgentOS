import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_workflow import RuleModel

from agentos.api import create_app

PAIRS = Path(__file__).resolve().parents[1] / "eval" / "pairs"


@pytest.fixture
def client(tmp_path: Path):
    with TestClient(create_app(tmp_path, RuleModel())) as c:
        yield c


def form(pair: str = "s01", **over) -> dict:
    data = {"jd_text": (PAIRS / pair / "jd.txt").read_text(encoding="utf-8"),
            "interview": "2026-12-28", "start": "2026-12-18", "hours_per_day": "2"}
    data.update(over)
    return data


def upload(pair: str = "s01", name: str = "resume.txt") -> dict:
    return {"resume": (name, (PAIRS / pair / "resume.txt").read_bytes(), "text/plain")}


def wait_done(client: TestClient, run_id: str, timeout: float = 60) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        view = client.get(f"/api/runs/{run_id}").json()
        if view["status"] not in ("queued", "running"):
            return view
        time.sleep(0.2)
    raise AssertionError("run did not finish")


def test_upload_runs_to_a_finished_report(client: TestClient, tmp_path: Path) -> None:
    res = client.post("/api/runs", data=form(), files=upload())
    assert res.status_code == 201
    run_id = res.json()["id"]
    view = wait_done(client, run_id)
    assert view["status"] == "done" and view["goal_met"] is True
    assert [s["state"] for s in view["steps"]] == ["done"] * 5
    assert view["gap_analysis"]["gaps"] and view["study_plan"]["items"]
    assert "approved_dir" not in view            # no local paths sent to the page
    # The agent's folder holds only the resume.
    assert [p.name for p in (tmp_path / "runs" / run_id / "resume").iterdir()] == ["resume.txt"]
    report = client.get(f"/api/runs/{run_id}/report.md")
    assert report.status_code == 200 and "## Study plan" in report.text
    listed = client.get("/api/runs").json()
    assert [r["id"] for r in listed] == [run_id] and "gap_analysis" not in listed[0]


@pytest.mark.parametrize("files, data, status", [
    ({"resume": ("cv.exe", b"MZ", "application/octet-stream")}, {}, 422),
    ({"resume": ("cv.txt", b"", "text/plain")}, {}, 422),
    ({"resume": ("cv.txt", b"x" * (5 * 1024 * 1024 + 1), "text/plain")}, {}, 413),
    (None, {"jd_text": "   "}, 422),
    (None, {"jd_text": "Engineer\n\nAbout the role\nWe build things.\n"}, 422),  # no requirements
    (None, {"interview": "2026-12-18"}, 422),
    (None, {"hours_per_day": "20"}, 422),
])
def test_bad_input_is_refused(client: TestClient, tmp_path: Path, files, data, status) -> None:
    res = client.post("/api/runs", data=form(**data), files=files or upload())
    assert res.status_code == status
    assert not (tmp_path / "runs").exists() or not any((tmp_path / "runs").iterdir())


def test_filename_from_the_browser_is_not_used_as_a_path(client: TestClient,
                                                         tmp_path: Path) -> None:
    res = client.post("/api/runs", data=form(), files=upload(name="../../evil.txt"))
    run_id = res.json()["id"]
    wait_done(client, run_id)
    assert (tmp_path / "runs" / run_id / "resume" / "resume.txt").is_file()
    assert not (tmp_path.parent / "evil.txt").exists()


@pytest.mark.parametrize("run_id", ["nothere1", "ABCDEF12", "abc", "..%2F..%2Fetc", "%2E%2E"])
def test_unknown_or_odd_run_ids_are_404(client: TestClient, run_id: str) -> None:
    assert client.get(f"/api/runs/{run_id}").status_code == 404
    assert client.get(f"/api/runs/{run_id}/report.md").status_code == 404


@pytest.mark.parametrize("path", ["/api/runs/..", "/api/runs/../../etc", "/api", "/api/nope"])
def test_odd_paths_never_return_run_data(client: TestClient, path: str) -> None:
    res = client.get(path)
    # Either a 404, or (outside /api) the web page itself: never JSON about a run or a file.
    assert res.status_code == 404 or res.headers["content-type"].startswith("text/html")


def test_cut_off_run_can_be_resumed(client: TestClient) -> None:
    run_id = client.post("/api/runs", data=form(), files=upload()).json()["id"]
    wait_done(client, run_id)
    assert client.post(f"/api/runs/{run_id}/resume").status_code == 409  # already finished


def test_delete_removes_resume_and_progress(client: TestClient, tmp_path: Path) -> None:
    run_id = client.post("/api/runs", data=form(), files=upload()).json()["id"]
    wait_done(client, run_id)
    assert client.delete(f"/api/runs/{run_id}").status_code == 204
    assert not (tmp_path / "runs" / run_id).exists()
    assert client.get(f"/api/runs/{run_id}").status_code == 404


def test_sample_jds_are_offered(client: TestClient) -> None:
    names = [j["name"] for j in client.get("/api/sample-jds").json()]
    assert "genai-senior" in names


def test_interrupted_run_resumes_from_the_page(tmp_path: Path) -> None:
    model = RuleModel(crash_on_activities=True)   # dies while writing the study plan
    with TestClient(create_app(tmp_path, model)) as c:
        # s08 has a must-have outside the built-in syllabus (Figma), so planning asks the model
        run_id = c.post("/api/runs", data=form("s08"), files=upload("s08")).json()["id"]
        view = wait_done(c, run_id)
        assert view["status"] == "interrupted"
        assert [s["state"] for s in view["steps"]][:3] == ["done"] * 3
        model.crash_on_activities = False
        calls_before = len(model.calls)
        assert c.post(f"/api/runs/{run_id}/resume").status_code == 200
        view = wait_done(c, run_id)
        assert view["status"] == "done"
        assert len(model.calls) - calls_before == 1   # resume analysis was not redone


def test_samples_are_synthetic_only(client: TestClient) -> None:
    listed = client.get("/api/samples").json()
    ids = [x["id"] for x in listed]
    assert ids and all(i.startswith("s") for i in ids)
    one = client.get(f"/api/samples/{ids[0]}").json()
    assert one["resume_text"] and one["jd_text"] and one["resume_name"].endswith(".txt")


@pytest.mark.parametrize("sample_id", ["r01", "s99", "..", "s01%2F..%2Fr01", "S01"])
def test_real_or_odd_sample_ids_are_refused(client: TestClient, sample_id: str) -> None:
    assert client.get(f"/api/samples/{sample_id}").status_code == 404


def test_jd_pasted_without_bullets_is_accepted(client: TestClient) -> None:
    jd = "Data Analyst\n\nWhat you bring\nSQL\nExcel\n\nNice to have\nPython\n"
    res = client.post("/api/runs", data=form(jd_text=jd), files=upload())
    assert res.status_code == 201
    assert wait_done(client, res.json()["id"])["status"] == "done"
