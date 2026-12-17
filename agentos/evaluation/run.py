"""Run an analyser over the eval pairs and score it against the labels.

    python -m agentos.evaluation.run                    # baseline, all labelled pairs
    python -m agentos.evaluation.run --pairs s01 s02    # a subset
    python -m agentos.evaluation.run --save             # also write eval/results/<name>-<date>.json

"Present" in resume dates is read as --as-of (default 2026-12-17, when the set was written),
so scores do not drift as the calendar moves.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from agentos.baseline.analyzer import analyze
from agentos.evaluation.score import (
    ExtractionCounts,
    VerdictCounts,
    confusion_table,
    score_extraction,
    score_verdicts,
)
from agentos.parsing.resume import load_resume, primary_resume_file
from agentos.schemas import GapAnalysis

ROOT = Path(__file__).resolve().parents[2]
PAIRS = ROOT / "eval" / "pairs"
RESULTS = ROOT / "eval" / "results"
ANALYSERS = {"baseline": analyze}


def labelled_pairs(only: list[str] | None) -> list[Path]:
    dirs = sorted(d for d in PAIRS.iterdir() if (d / "labels.json").is_file() and d.name[0] in "sr")
    return [d for d in dirs if not only or d.name in only]


def run(analyser: str, pairs: list[Path], as_of: date) -> dict:
    fn = ANALYSERS[analyser]
    total_v, total_e, per_pair = VerdictCounts(), ExtractionCounts(), []
    for d in pairs:
        gold = GapAnalysis.model_validate_json((d / "labels.json").read_text(encoding="utf-8"))
        jd = (d / "jd.txt").read_text(encoding="utf-8")
        resume = load_resume(primary_resume_file(d))
        resume_txt = (d / "resume.txt").read_text(encoding="utf-8")

        judged = fn(resume, jd, d.name, as_of, requirements=gold.requirements)
        extracted = fn(resume, jd, d.name, as_of)
        v = score_verdicts(judged, gold, resume_txt, resume.full_text)
        e = score_extraction(extracted.requirements, gold.requirements)
        total_v.add(v)
        total_e.add(e)
        per_pair.append({
            "pair": d.name, "read": resume.source.name, **v.metrics(), **e.metrics(),
            "verdicts": [
                {"id": g.requirement_id, "gold": gg.status.value, "pred": g.status.value,
                 "note": g.note}
                for g, gg in zip(judged.gaps, gold.gaps, strict=True)
            ],
        })
    return {
        "analyser": analyser,
        "as_of": as_of.isoformat(),
        "pairs": len(pairs),
        "overall": {**total_v.metrics(), **total_e.metrics()},
        "confusion": confusion_table(total_v.confusion),
        "per_pair": per_pair,
    }


def _fmt(x: float | None) -> str:
    if x is None:
        return "  -  "
    return f"{x:5d}" if isinstance(x, int) else f"{x:5.2f}"


def print_report(report: dict) -> None:
    cols = ["gap_recall", "gap_precision", "status_accuracy", "grounding",
            "extraction_recall", "extraction_precision", "unsafe_citations"]
    heads = ["gapRec", "gapPrec", "statAcc", "ground", "extRec", "extPrec", "unsafe"]
    print(f"analyser={report['analyser']}  pairs={report['pairs']}  as_of={report['as_of']}\n")
    print(f"{'pair':6} {'reads':12} " + " ".join(f"{h:>7}" for h in heads))
    for p in report["per_pair"]:
        print(f"{p['pair']:6} {p['read']:12} " + " ".join(f"{_fmt(p[c]):>7}" for c in cols))
    o = report["overall"]
    print(f"{'ALL':6} {'':12} " + " ".join(f"{_fmt(o[c]):>7}" for c in cols))
    print("\nconfusion (rows = gold, columns = predicted)")
    print(f"{'':10}" + "".join(f"{s:>9}" for s in ("met", "partial", "missing")))
    for row in report["confusion"]:
        print(f"{row['gold']:10}" + "".join(
            f"{row['pred_' + s]:>9}" for s in ("met", "partial", "missing")))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--analyser", default="baseline", choices=sorted(ANALYSERS))
    ap.add_argument("--pairs", nargs="*")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 17))
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()

    report = run(args.analyser, labelled_pairs(args.pairs), args.as_of)
    print_report(report)
    if args.save:
        RESULTS.mkdir(parents=True, exist_ok=True)
        out = RESULTS / f"{args.analyser}-{date.today():%Y%m%d}.json"
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"\nsaved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
