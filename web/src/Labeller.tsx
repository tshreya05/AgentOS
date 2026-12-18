import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, cap, type LabelGap, type LabelPair, type LabelPairSummary, type LabelStatus } from "./api";

const VERDICTS: { value: Exclude<LabelStatus, "TODO">; label: string; key: string; hint: string }[] = [
  { value: "met", label: "Met", key: "1", hint: "The resume clearly shows it: used in a job or project, or a qualification held." },
  { value: "partial", label: "Partial", key: "2", hint: "Related but weaker: a similar tool, coursework only, or fewer years than asked." },
  { value: "missing", label: "Missing", key: "3", hint: "Nothing in the resume supports it." },
];

/** List of real pairs to label, with progress. */
export function LabelList() {
  const [pairs, setPairs] = useState<LabelPairSummary[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.labelPairs().then(setPairs).catch((e) => setError(String(e.message || e)));
  }, []);

  return (
    <section className="label-page">
      <header className="label-head">
        <p className="eyebrow">Ground truth</p>
        <h1>Label your real resumes</h1>
        <p className="muted">
          For each requirement, decide whether the resume shows it. Your answers are the answer key the
          analyser is scored against, so the model’s verdicts are never shown here. Everything stays in
          <code> eval/pairs/</code> on this computer.
        </p>
      </header>
      {error && <div className="banner banner-warn" role="alert">{error}</div>}
      {pairs && pairs.length === 0 && (
        <p className="muted">No real pairs found. Add folders <code>eval/pairs/r01</code>, <code>r02</code>… with a resume and a draft label file.</p>
      )}
      <div className="label-cards">
        {pairs?.map((p) => (
          <a key={p.id} href={`#/label/${p.id}`} className="label-card">
            <span className="label-card-id">{p.id}</span>
            <span className="label-card-title">{p.title}</span>
            <span className="label-bar" aria-hidden><span style={{ width: `${(100 * p.done) / Math.max(1, p.total)}%` }} /></span>
            <span className="label-card-meta">
              {p.final ? "Done · saved to labels.json" : `${p.done} of ${p.total} judged`}
            </span>
          </a>
        ))}
      </div>
    </section>
  );
}

type SaveState = "idle" | "saving" | "saved" | "error";

/** Label one pair: resume on the left, one requirement at a time on the right. */
export function Labeller({ id }: { id: string }) {
  const [pair, setPair] = useState<LabelPair | null>(null);
  const [gaps, setGaps] = useState<LabelGap[]>([]);
  const [idx, setIdx] = useState(0);
  const [save, setSave] = useState<SaveState>("idle");
  const [saveMsg, setSaveMsg] = useState("");
  const [final, setFinal] = useState(false);
  const [find, setFind] = useState("");
  const [error, setError] = useState("");
  const timer = useRef<number | undefined>(undefined);
  const resumeBox = useRef<HTMLOListElement>(null);

  useEffect(() => {
    api.labelPair(id).then((p) => {
      setPair(p);
      setGaps(p.gaps);
      setFinal(p.final);
      const first = p.gaps.findIndex((g) => g.status === "TODO");
      setIdx(first < 0 ? 0 : first);
    }).catch((e) => setError(String(e.message || e)));
  }, [id]);

  const persist = useCallback((next: LabelGap[]) => {
    window.clearTimeout(timer.current);
    setSave("saving");
    timer.current = window.setTimeout(async () => {
      try {
        const r = await api.saveLabels(id, next);
        setFinal(r.final);
        setSave("saved");
        setSaveMsg(r.final ? "Saved to labels.json" : "Draft saved");
      } catch (e) {
        setSave("error");
        setSaveMsg(String((e as Error).message || e));
      }
    }, 350);
  }, [id]);

  const update = useCallback((patch: Partial<LabelGap>) => {
    setGaps((prev) => {
      const next = prev.map((g, i) => (i === idx ? { ...g, ...patch } : g));
      persist(next);
      return next;
    });
  }, [idx, persist]);

  const gap = gaps[idx];
  const req = pair?.requirements.find((r) => r.id === gap?.requirement_id);
  const done = gaps.filter((g) => g.status !== "TODO").length;
  const cited = useMemo(() => new Set(gap?.evidence.map((e) => e.resume_line)), [gap]);
  const needsLine = gap && (gap.status === "met" || gap.status === "partial") && gap.evidence.length === 0;

  const setStatus = useCallback((status: LabelStatus) => {
    update(status === "missing" ? { status, evidence: [] } : { status });
  }, [update]);

  const toggleLine = (n: number, text: string) => {
    if (!gap || gap.status === "missing") return;
    const quote = text.trim();
    if (!quote) return;
    const has = gap.evidence.some((e) => e.resume_line === n);
    const evidence = has ? gap.evidence.filter((e) => e.resume_line !== n)
      : [...gap.evidence, { resume_line: n, quote }].sort((a, b) => a.resume_line - b.resume_line).slice(0, 5);
    update({ evidence, status: gap.status === "TODO" ? "met" : gap.status });
  };

  const move = useCallback((d: number) => {
    setIdx((i) => Math.min(Math.max(0, i + d), Math.max(0, gaps.length - 1)));
    setFind("");
  }, [gaps.length]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t.closest("input, textarea, select") || e.metaKey || e.ctrlKey || e.altKey) return;
      const v = VERDICTS.find((x) => x.key === e.key);
      if (v) { setStatus(v.value); e.preventDefault(); }
      else if (e.key === "ArrowRight" || e.key === "j") { move(1); e.preventDefault(); }
      else if (e.key === "ArrowLeft" || e.key === "k") { move(-1); e.preventDefault(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [move, setStatus]);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  // Bring the first cited line, or the first search match, into view.
  const q = find.trim().toLowerCase();
  useEffect(() => {
    const box = resumeBox.current;
    if (!box) return;
    const target = box.querySelector(q ? ".rl-match" : ".rl-cited") as HTMLElement | null;
    target?.scrollIntoView({ block: "center", behavior: "auto" });
  }, [idx, q]);

  if (error) return <div className="label-page"><div className="banner banner-warn" role="alert">{error}</div><a href="#/label">Back to all pairs</a></div>;
  if (!pair || !gap || !req) return <div className="label-page muted">Loading…</div>;

  return (
    <section className="label-page label-work">
      <header className="label-top">
        <a href="#/label" className="label-back">← All pairs</a>
        <div className="label-top-main">
          <h1><span className="label-card-id">{pair.id}</span> {pair.title}</h1>
          <div className="label-progress">
            <span className="label-bar" aria-hidden><span style={{ width: `${(100 * done) / gaps.length}%` }} /></span>
            <span>{done} of {gaps.length} judged</span>
            <span className={`save-state ${save}`} role="status">
              {save === "saving" ? "Saving…" : save === "idle" ? "" : saveMsg}
            </span>
          </div>
        </div>
      </header>

      {final && done === gaps.length && (
        <div className="banner banner-ok" role="status">
          All {gaps.length} requirements are labelled and saved to <code>labels.json</code>. Tell Claude “labels done” to score the analyser on this resume.
        </div>
      )}

      <nav className="label-chips" aria-label="Requirements">
        {gaps.map((g, i) => (
          <button key={g.requirement_id} className={`label-chip ${g.status.toLowerCase()}${i === idx ? " current" : ""}`}
                  onClick={() => { setIdx(i); setFind(""); }} aria-current={i === idx ? "step" : undefined}
                  title={`${g.requirement_id}: ${g.status === "TODO" ? "not judged yet" : g.status}`}>
            {g.requirement_id}
          </button>
        ))}
      </nav>

      <div className="label-grid">
        <div className="label-resume">
          <div className="label-resume-head">
            <strong>Resume</strong>
            <input type="search" value={find} onChange={(e) => setFind(e.target.value)}
                   placeholder="Find in resume…" aria-label="Find in resume" />
            <button className="btn btn-ghost btn-sm" onClick={() => setFind(req.skill)}>Find “{req.skill}”</button>
          </div>
          <p className="muted label-tip">
            {gap.status === "missing" ? "Missing needs no evidence." : "Click a line to cite it as evidence; click again to remove it."}
          </p>
          <ol className="resume-lines" ref={resumeBox}>
            {pair.resume_lines.map((text, i) => {
              const n = i + 1;
              const match = q && text.toLowerCase().includes(q);
              const blank = !text.trim();
              return (
                <li key={n} className={`${cited.has(n) ? "rl-cited" : ""}${match ? " rl-match" : ""}${blank ? " rl-blank" : ""}`}>
                  <button type="button" disabled={blank || gap.status === "missing"} onClick={() => toggleLine(n, text)}
                          aria-pressed={cited.has(n)}>
                    <span className="rl-n">{n}</span>
                    <span className="rl-t">{text || " "}</span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>

        <div className="label-panel">
          <div className="label-req">
            <div className="label-req-meta">
              <span className="label-card-id">{req.id}</span>
              <span className={`prio ${req.priority}`}>{req.priority === "must" ? "Must-have" : "Nice-to-have"}</span>
              <span className="muted">Skill: {req.skill}</span>
            </div>
            <p className="label-req-text">{cap(req.text)}</p>
          </div>

          <div className="verdicts" role="radiogroup" aria-label="Verdict">
            {VERDICTS.map((v) => (
              <button key={v.value} role="radio" aria-checked={gap.status === v.value}
                      className={`verdict-btn ${v.value}${gap.status === v.value ? " on" : ""}`}
                      onClick={() => setStatus(v.value)}>
                <span className="verdict-key" aria-hidden>{v.key}</span>
                <span className="verdict-name">{v.label}</span>
                <span className="verdict-hint">{v.hint}</span>
              </button>
            ))}
          </div>

          {gap.status !== "missing" && gap.status !== "TODO" && (
            <div className={`label-evidence${needsLine ? " need" : ""}`}>
              <strong>Evidence</strong>
              {gap.evidence.length === 0 ? (
                <p>{needsLine ? "Click the resume line that shows this. A met or partial verdict needs at least one." : ""}</p>
              ) : (
                <ul>
                  {gap.evidence.map((e) => (
                    <li key={e.resume_line}>
                      <span className="rl-n">Line {e.resume_line}</span> “{e.quote}”
                      <button className="link-btn" onClick={() => update({ evidence: gap.evidence.filter((x) => x.resume_line !== e.resume_line) })}
                              aria-label={`Remove line ${e.resume_line}`}>Remove</button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <label className="label-note">
            <span>Note <span className="muted">(optional, for hard calls)</span></span>
            <textarea rows={2} maxLength={500} value={gap.note} onChange={(e) => update({ note: e.target.value })}
                      placeholder="e.g. Only coursework, no job uses it" />
          </label>

          <div className="label-nav">
            <button className="btn btn-ghost" onClick={() => move(-1)} disabled={idx === 0}>← Previous</button>
            <span className="muted">{idx + 1} / {gaps.length}</span>
            <button className="btn btn-primary" onClick={() => move(1)} disabled={idx === gaps.length - 1}>Next →</button>
          </div>
          <p className="muted label-keys">Keys: <kbd>1</kbd> Met · <kbd>2</kbd> Partial · <kbd>3</kbd> Missing · <kbd>←</kbd> <kbd>→</kbd> move</p>

          <details className="label-rules">
            <summary>Rules for tricky cases</summary>
            <ul>
              <li><strong>Years:</strong> count from the job dates, not the summary. Cite the dated job lines.</li>
              <li><strong>Similar tool</strong> in the same area is <em>partial</em> (MySQL for PostgreSQL, Docker for Kubernetes).</li>
              <li><strong>A different programming language</strong> is <em>missing</em> (JavaScript for Java).</li>
              <li><strong>“X preferred”:</strong> another tool that does the same job counts as <em>met</em>.</li>
              <li><strong>“A or B”:</strong> either one is enough.</li>
              <li>Judge only what the page shows, as a hiring manager would, even if you know more about the person.</li>
            </ul>
          </details>
        </div>
      </div>
    </section>
  );
}
