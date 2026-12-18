"""Hand-labelling of the real evaluation pairs (eval/pairs/r01, r02, ...), from the web app.

A person reads the resume and judges each requirement met, partial or missing, citing resume
lines. Those labels are the ground truth the analyser is scored against, so this page never
shows what the model said: a label copied from the model would only measure agreement with
itself.

Progress is saved to labels.draft.json after every change (statuses may still be "TODO").
Each time every requirement has a verdict and every met/partial verdict cites a resume line, the
file is checked against the GapAnalysis schema and written to labels.json, which the
evaluation reads. These folders hold personal data and are git-ignored; nothing here is sent
anywhere except this machine's own browser.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError

from agentos.schemas import GapAnalysis

LABEL_ID = re.compile(r"^r\d{2}$")   # real pairs only; synthetic pairs are labelled in git
DRAFT, FINAL = "labels.draft.json", "labels.json"
TODO = "TODO"


class LabelEvidence(BaseModel):
    resume_line: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=500)


class LabelGap(BaseModel):
    requirement_id: str
    status: Literal["met", "partial", "missing", "TODO"]
    evidence: list[LabelEvidence] = Field(default_factory=list, max_length=5)
    note: str = Field(default="", max_length=500)


class LabelSave(BaseModel):
    gaps: list[LabelGap]


def _title(jd: str) -> str:
    for line in jd.splitlines():
        line = line.strip(" #*-\t")
        if line:
            return line[:80]
    return "Job description"


def make_router(pairs_dir: Path) -> APIRouter:
    router = APIRouter(prefix="/api/labels")

    def folder(pair_id: str) -> Path:
        d = pairs_dir / pair_id
        if not LABEL_ID.match(pair_id) or not (d / "resume.txt").is_file():
            raise HTTPException(404, "No real pair with that id.")
        if not (d / DRAFT).is_file() and not (d / FINAL).is_file():
            raise HTTPException(404, "This pair has no requirements listed yet.")
        return d

    def load(d: Path) -> dict:
        """The most recently saved labels: the draft, or a labels.json written later by hand."""
        files = [p for p in (d / DRAFT, d / FINAL) if p.is_file()]
        path = max(files, key=lambda p: p.stat().st_mtime)
        return json.loads(path.read_text(encoding="utf-8"))

    def resume_lines(d: Path) -> list[str]:
        return (d / "resume.txt").read_text(encoding="utf-8").splitlines()

    def progress(data: dict) -> tuple[int, int]:
        gaps = data.get("gaps", [])
        return sum(g.get("status") != TODO for g in gaps), len(gaps)

    @router.get("")
    def list_pairs() -> list[dict]:
        out = []
        if not pairs_dir.is_dir():
            return out
        for d in sorted(pairs_dir.iterdir()):
            if not LABEL_ID.match(d.name) or not (d / "resume.txt").is_file():
                continue
            if not (d / DRAFT).is_file() and not (d / FINAL).is_file():
                continue
            done, total = progress(load(d))
            jd = (d / "jd.txt").read_text(encoding="utf-8") if (d / "jd.txt").is_file() else ""
            out.append({"id": d.name, "title": _title(jd), "done": done, "total": total,
                        "final": (d / FINAL).is_file() and done == total})
        return out

    @router.get("/{pair_id}")
    def get_pair(pair_id: str) -> dict:
        d = folder(pair_id)
        data = load(d)
        jd = (d / "jd.txt").read_text(encoding="utf-8") if (d / "jd.txt").is_file() else ""
        done, total = progress(data)
        return {"id": pair_id, "title": _title(jd), "jd_text": jd, "resume_lines": resume_lines(d),
                "requirements": data["requirements"], "gaps": data["gaps"], "done": done,
                "total": total, "final": (d / FINAL).is_file() and done == total}

    @router.put("/{pair_id}")
    def save_pair(pair_id: str, body: LabelSave) -> dict:
        d = folder(pair_id)
        data = load(d)
        req_ids = [r["id"] for r in data["requirements"]]
        if sorted(g.requirement_id for g in body.gaps) != sorted(req_ids):
            raise HTTPException(422, "Send exactly one verdict per requirement.")
        lines = resume_lines(d)
        for g in body.gaps:
            if g.status in ("missing", TODO) and g.evidence:
                g.evidence = []
            for ev in g.evidence:
                if ev.resume_line > len(lines) or ev.quote.strip() not in lines[ev.resume_line - 1]:
                    raise HTTPException(422, f"{g.requirement_id}: line {ev.resume_line} does not contain that quote.")
        order = {rid: i for i, rid in enumerate(req_ids)}
        gaps = sorted((g.model_dump() for g in body.gaps), key=lambda g: order[g["requirement_id"]])
        draft = {"_how_to": data.get("_how_to", "Labelled in the AgentOS labelling page."),
                 "pair_id": pair_id, "requirements": data["requirements"], "gaps": gaps}
        (d / DRAFT).write_text(json.dumps(draft, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        done, total = progress(draft)
        needs_line = [g["requirement_id"] for g in gaps
                      if g["status"] in ("met", "partial") and not g["evidence"]]
        final = False
        if done == total and not needs_line:
            try:
                analysis = GapAnalysis.model_validate(
                    {"pair_id": pair_id, "requirements": data["requirements"], "gaps": gaps})
            except ValidationError as exc:
                raise HTTPException(422, f"Saved as a draft, but not valid yet: {exc.errors()[0]['msg']}") from exc
            (d / FINAL).write_text(analysis.model_dump_json(indent=2) + "\n", encoding="utf-8")
            final = True
        return {"done": done, "total": total, "final": final, "needs_line": needs_line}

    return router
