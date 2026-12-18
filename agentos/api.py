"""AgentOS local web API (FastAPI). Serves the React app from web/dist when it has been built.

    python -m agentos.api            # http://127.0.0.1:8000

Runs only on this machine (127.0.0.1). Each uploaded resume is saved alone in
data/runs/<run_id>/resume/, and that folder is the only place the agent can read (read-only,
through the Filesystem MCP server). Runs execute one at a time in a background thread, because
the local model uses the whole CPU; progress is checkpointed after every step, so a run that was
cut off (server stopped, laptop restarted) can be resumed from the page.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite import SqliteSaver

from agentos.cli import make_model, report_markdown
from agentos.config import ROOT
from agentos.labelling import make_router as labelling_router
from agentos.llm import ChatModel
from agentos.parsing.jd import parse_jd
from agentos.workflow import build_graph, new_state, run_config

RESUME_TYPES = {".pdf", ".docx", ".txt"}
MAX_UPLOAD = 5 * 1024 * 1024
MAX_JD_CHARS = 20_000
RUN_ID = re.compile(r"^[0-9a-f]{8}$")
STEPS = ["plan_tasks", "extract_requirements", "analyse_resume", "build_plan", "evaluate"]
WEB_DIST = ROOT / "web" / "dist"
SAMPLE_DIR = ROOT / "eval" / "pairs"
SAMPLE_ID = re.compile(r"^s\d{2}$")  # synthetic pairs only; real ones are r01, r02...


class Runner:
    """Owns the graph, the checkpoint store and the single background worker."""

    def __init__(self, data_dir: Path, model: ChatModel | None = None) -> None:
        self.data_dir = data_dir
        self.runs_dir = data_dir / "runs"
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._model = model
        self._stack = ExitStack()
        self.saver = self._stack.enter_context(
            SqliteSaver.from_conn_string(str(data_dir / "agentos.sqlite")))
        self.graph: Any = None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agentos-run")
        self.lock = threading.Lock()
        self.queued: list[str] = []
        self.running: str | None = None
        self.errors: dict[str, str] = {}

    def model(self) -> ChatModel:
        if self._model is None:
            self._model = make_model()
        return self._model

    def ensure_graph(self) -> Any:
        if self.graph is None:
            self.graph = build_graph(self.model(), self.saver)
        return self.graph

    def close(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)
        self._stack.close()

    # ---- run folders ----
    def folder(self, run_id: str) -> Path:
        if not RUN_ID.match(run_id):
            raise HTTPException(404, "run not found")
        path = self.runs_dir / run_id
        if not (path / "meta.json").is_file():
            raise HTTPException(404, "run not found")
        return path

    def meta(self, run_id: str) -> dict:
        return json.loads((self.folder(run_id) / "meta.json").read_text(encoding="utf-8"))

    # ---- execution ----
    def submit(self, run_id: str) -> None:
        with self.lock:
            if run_id in self.queued or run_id == self.running:
                return
            self.queued.append(run_id)
            self.errors.pop(run_id, None)
        self.pool.submit(self._work, run_id)

    def _work(self, run_id: str) -> None:
        with self.lock:
            self.queued.remove(run_id)
            self.running = run_id
        try:
            graph = self.ensure_graph()
            config = run_config(run_id)
            snapshot = graph.get_state(config)
            if snapshot.values:
                graph.invoke(None, config)          # continue where it stopped
            else:
                m = self.meta(run_id)
                state = new_state(run_id, self.runs_dir / run_id / "resume", m["jd_text"],
                                  date.fromisoformat(m["interview"]), m["hours_per_day"],
                                  date.fromisoformat(m["start"]))
                graph.invoke(state, config)
            final = graph.get_state(config).values
            (self.runs_dir / run_id / "report.md").write_text(report_markdown(final),
                                                              encoding="utf-8")
        except Exception as exc:  # noqa: BLE001 - shown on the page; the run can be resumed
            self.errors[run_id] = f"{type(exc).__name__}: {exc}"[:500]
        finally:
            with self.lock:
                self.running = None

    # ---- views ----
    def status(self, run_id: str, values: dict, pending: tuple) -> str:
        if run_id == self.running:
            return "running"
        if run_id in self.queued:
            return "queued"
        if values.get("status") in ("done", "failed") and not pending:
            return values["status"]
        return "interrupted"

    def view(self, run_id: str, full: bool = True) -> dict:
        m = self.meta(run_id)
        snapshot = self.ensure_graph().get_state(run_config(run_id))
        values: dict = snapshot.values or {}
        pending: tuple = snapshot.next
        status = self.status(run_id, values, pending)
        done_steps = {e["step"] for e in values.get("log", []) if e.get("ok")}
        current = pending[0] if pending and status == "running" else None
        if status == "running" and not values:
            current = STEPS[0]
        out = {
            "id": run_id, "created": m["created"], "resume_name": m["resume_name"],
            "interview": m["interview"], "hours_per_day": m["hours_per_day"],
            "start": m["start"], "jd_title": m["jd_title"], "status": status,
            "steps": [{"name": s, "state": "done" if s in done_steps else
                       "running" if s == current else "pending"} for s in STEPS],
            "error": self.errors.get(run_id),
            "goal_met": (values.get("evaluation") or {}).get("goal_met"),
        }
        if full:
            out.update(
                jd_text=m["jd_text"], tasks=values.get("tasks", []),
                gap_analysis=values.get("gap_analysis"), study_plan=values.get("study_plan"),
                plan_notes={k: v for k, v in (values.get("plan_notes") or {}).items()
                            if k in ("unscheduled", "dropped_nice", "warnings",
                                     "activity_source", "decided_by", "rejected_claims")},
                evaluation=values.get("evaluation"), log=values.get("log", []),
            )
        return out


def _jd_title(text: str) -> str:
    for line in text.splitlines():
        line = line.strip(" #*-\t")
        if line:
            return line[:80]
    return "Job description"


def create_app(data_dir: Path | None = None, model: ChatModel | None = None,
               pairs_dir: Path | None = None) -> FastAPI:
    runner_box: dict[str, Runner] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        runner_box["r"] = Runner(data_dir or ROOT / "data", model)
        yield
        runner_box["r"].close()

    app = FastAPI(title="AgentOS", lifespan=lifespan)

    def runner() -> Runner:
        return runner_box["r"]

    app.include_router(labelling_router(pairs_dir or SAMPLE_DIR))

    @app.get("/api/health")
    def health() -> dict:
        r = runner()
        return {"ok": True, "model": getattr(r._model, "name", None) or "ollama (not loaded)",
                "running": r.running, "queued": list(r.queued)}

    @app.get("/api/sample-jds")
    def sample_jds() -> list[dict]:
        out = []
        for p in sorted((ROOT / "eval" / "jds").glob("*.txt")):
            out.append({"name": p.stem, "text": p.read_text(encoding="utf-8")})
        return out

    @app.get("/api/samples")
    def samples() -> list[dict]:
        """Made-up resume + JD pairs to try the app without real data (never the real r* pairs)."""
        out = []
        for d in sorted(SAMPLE_DIR.iterdir()):
            if SAMPLE_ID.match(d.name) and (d / "resume.txt").is_file() and (d / "jd.txt").is_file():
                out.append({"id": d.name, "title": _jd_title((d / "jd.txt").read_text(encoding="utf-8"))})
        return out

    @app.get("/api/samples/{sample_id}")
    def sample(sample_id: str) -> dict:
        d = SAMPLE_DIR / sample_id
        if not SAMPLE_ID.match(sample_id) or not (d / "resume.txt").is_file():
            raise HTTPException(404, "sample not found")
        jd = (d / "jd.txt").read_text(encoding="utf-8")
        return {"id": sample_id, "title": _jd_title(jd), "resume_name": f"sample-{sample_id}.txt",
                "resume_text": (d / "resume.txt").read_text(encoding="utf-8"), "jd_text": jd}

    @app.get("/api/runs")
    def list_runs() -> list[dict]:
        r = runner()
        ids = [p.name for p in r.runs_dir.iterdir()
               if RUN_ID.match(p.name) and (p / "meta.json").is_file()]
        views = [r.view(i, full=False) for i in ids]
        return sorted(views, key=lambda v: v["created"], reverse=True)

    @app.post("/api/runs", status_code=201)
    async def create_run(
        resume: Annotated[UploadFile, File()],
        jd_text: Annotated[str, Form()],
        interview: Annotated[date, Form()],
        hours_per_day: Annotated[float, Form()] = 2.0,
        start: Annotated[date | None, Form()] = None,
    ) -> dict:
        r = runner()
        suffix = Path(resume.filename or "").suffix.lower()
        if suffix not in RESUME_TYPES:
            raise HTTPException(422, "The resume must be a PDF, Word (.docx) or text file.")
        data = await resume.read(MAX_UPLOAD + 1)
        if not data:
            raise HTTPException(422, "The resume file is empty.")
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "The resume is larger than 5 MB.")
        jd_text = jd_text.strip()
        if not jd_text:
            raise HTTPException(422, "Paste the job description.")
        if len(jd_text) > MAX_JD_CHARS:
            raise HTTPException(422, "The job description is too long (20,000 characters max).")
        if not parse_jd(jd_text):
            raise HTTPException(422, (
                "No requirements found in the job description. Put them under a heading such as "
                "\"Requirements\" or \"What you bring\", one per line or as bullet points."
            ))
        start = start or date.today()
        if interview <= start:
            raise HTTPException(422, "The interview must be after the first study day.")
        if (interview - start).days > 180:
            raise HTTPException(422, "Pick an interview date within 6 months.")
        if not 0.5 <= hours_per_day <= 12:
            raise HTTPException(422, "Hours per day must be between 0.5 and 12.")

        run_id = uuid.uuid4().hex[:8]
        folder = r.runs_dir / run_id
        (folder / "resume").mkdir(parents=True)
        (folder / "resume" / f"resume{suffix}").write_bytes(data)
        meta = {"created": datetime.now(UTC).isoformat(timespec="seconds"),
                "resume_name": f"resume{suffix}", "jd_text": jd_text,
                "jd_title": _jd_title(jd_text), "interview": interview.isoformat(),
                "hours_per_day": hours_per_day, "start": start.isoformat()}
        (folder / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        r.submit(run_id)
        return {"id": run_id}

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str) -> dict:
        return runner().view(run_id)

    @app.post("/api/runs/{run_id}/resume")
    def resume_run(run_id: str) -> dict:
        r = runner()
        if r.view(run_id, full=False)["status"] != "interrupted":
            raise HTTPException(409, "Only a run that was cut off can be resumed.")
        r.submit(run_id)
        return {"id": run_id}

    @app.get("/api/runs/{run_id}/report.md", response_class=PlainTextResponse)
    def report(run_id: str) -> PlainTextResponse:
        path = runner().folder(run_id) / "report.md"
        if not path.is_file():
            raise HTTPException(404, "The report is written when the run finishes.")
        return PlainTextResponse(path.read_text(encoding="utf-8"), headers={
            "Content-Disposition": f'attachment; filename="agentos-{run_id}.md"'})

    @app.delete("/api/runs/{run_id}", status_code=204)
    def delete_run(run_id: str) -> None:
        """Delete the uploaded resume, the report and the saved progress for this run."""
        r = runner()
        folder = r.folder(run_id)
        if run_id == r.running or run_id in r.queued:
            raise HTTPException(409, "Wait for the run to finish before deleting it.")
        r.saver.delete_thread(run_id)
        shutil.rmtree(folder)

    if WEB_DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404)
            return FileResponse(WEB_DIST / "index.html")

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("agentos.api:app", host="127.0.0.1", port=8000)
