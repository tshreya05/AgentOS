import { useCallback, useEffect, useMemo, useState } from "react";
import {
  api, cap, fmtDay, fmtHours, type Gap, type RunDetail, type SessionKind, type StudyItem, type Verdict,
} from "./api";
import { go, STATUS_LABEL } from "./App";
import AgentRelay from "./components/reactbits/AgentRelay";
import CountUp from "./components/reactbits/CountUp";
import LatticeLoader from "./components/reactbits/LatticeLoader";
import SpotlightCard from "./components/reactbits/SpotlightCard";
import StatusMark from "./components/reactbits/StatusMark";
import { AGENTS, STEP_AGENT, useColorScheme } from "./theme";

const STEP_TEXT: Record<string, [string, string]> = {
  plan_tasks: ["Plan the tasks", "Sets out the four tasks and how each will be checked."],
  extract_requirements: ["Read the job description", "Splits it into must-have and nice-to-have requirements."],
  analyse_resume: [
    "Check the resume against each requirement",
    "Keyword check first, then the local model on the doubtful ones. The slow step: about 2–4 minutes.",
  ],
  build_plan: ["Build the study plan", "Fits the gaps into your days and hours; the model suggests activities."],
  evaluate: ["Verify the result", "Re-reads the resume to confirm every quote and checks the plan fits."],
};

const VERDICT_TEXT: Record<Verdict, string> = { met: "Met", partial: "Partial", missing: "Missing" };
const DECIDED_TEXT: Record<string, string> = {
  keyword: "keyword match",
  model: "local model",
  guard: "safety rule",
};

type Filter = "all" | "gaps" | "met";

function useElapsed(since: string, active: boolean): number {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [active]);
  return Math.max(0, Math.round((now - new Date(since).getTime()) / 1000));
}

export default function RunView({ id, onChange }: { id: string; onChange: () => void }) {
  const [run, setRun] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [acting, setActing] = useState(false);

  const load = useCallback(async () => {
    try {
      setRun(await api.run(id));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  const active = run?.status === "running" || run?.status === "queued";
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!active) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [active, load]);
  useEffect(() => {
    if (run && !active) onChange();
  }, [active]); // eslint-disable-line react-hooks/exhaustive-deps

  const elapsed = useElapsed(run?.created ?? new Date().toISOString(), active);

  if (error && !run) return <div className="page"><div className="banner banner-error">{error}</div></div>;
  if (!run) return <div className="page"><p className="muted">Loading…</p></div>;

  const resume = async () => {
    setActing(true);
    try {
      await api.resume(id);
      await load();
      onChange();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setActing(false);
    }
  };

  const remove = async () => {
    if (!window.confirm("Delete this run? The uploaded resume, the report and the saved progress are removed from this computer.")) return;
    try {
      await api.remove(id);
      onChange();
      go("/");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const finished = run.status === "done" || run.status === "failed";

  return (
    <div className="page">
      <header className="page-head run-head">
        <div>
          <div className="eyebrow">
            <span className={`badge badge-${run.status}`}>{STATUS_LABEL[run.status]}</span>
            {run.goal_met === true && <span className="badge badge-ok">All checks passed</span>}
          </div>
          <h1>{run.jd_title}</h1>
          <p className="muted">
            Interview {fmtDay(run.interview)} · {fmtHours(run.hours_per_day)} a day from {fmtDay(run.start)} ·{" "}
            {run.resume_name}
          </p>
        </div>
        <div className="head-actions">
          {run.status === "interrupted" && (
            <button className="btn btn-primary" onClick={resume} disabled={acting}>
              {acting ? "Resuming…" : "Resume run"}
            </button>
          )}
          {finished && (
            <a className="btn" href={api.reportUrl(id)} download>
              Download report
            </a>
          )}
          {!active && (
            <button className="btn btn-quiet" onClick={remove}>
              Delete
            </button>
          )}
        </div>
      </header>

      {error && <div className="banner banner-error" role="alert">{error}</div>}
      {run.error && (
        <div className="banner banner-error" role="alert">
          The run stopped: {run.error}. Is Ollama running? You can resume it once it is.
        </div>
      )}
      {run.evaluation?.escalation && (
        <div className="banner banner-error" role="alert">{run.evaluation.escalation}</div>
      )}

      {!finished && <Progress run={run} elapsed={elapsed} />}
      {run.gap_analysis && <Summary run={run} />}
      {run.gap_analysis && <GapTable run={run} filter={filter} setFilter={setFilter} />}
      {run.study_plan && run.gap_analysis && <PlanView run={run} />}
      {finished && <Details run={run} />}
    </div>
  );
}

function Progress({ run, elapsed }: { run: RunDetail; elapsed: number }) {
  const current = run.steps.find((s) => s.state === "running");
  const nextUp = current ?? run.steps.find((s) => s.state === "pending");
  const agent = STEP_AGENT[nextUp?.name ?? ""] ?? null;
  const label =
    run.status === "queued" ? "Waiting for the previous run to finish"
      : run.status === "interrupted" ? "Stopped partway"
        : (STEP_TEXT[current?.name ?? ""]?.[0] ?? "Starting") + "…";
  return (
    <section className="card progress-card">
      <div className="progress-top">
        <LatticeLoader
          label={label}
          status={run.status === "interrupted" ? "error" : "working"}
          errorLabel="Stopped partway"
          pattern="ripple"
          grid={4}
          shape="round"
          color="var(--accent)"
          glow
          elapsed={run.status === "running" ? elapsed : undefined}
          showTimer={run.status === "running"}
          className="progress-loader"
        />
      </div>
      {run.status === "interrupted" && (
        <p className="muted">Finished steps are saved. Resume to continue from the next step.</p>
      )}
      <div className="progress-grid">
        <ol className="steps">
          {run.steps.map((s) => (
            <li key={s.name} className={`step step-${s.state}`}>
              <StatusMark
                status={s.state === "done" ? "done" : s.state === "running" ? "running" : "pending"}
                size={22}
                strokeWidth={2}
                color={s.state === "running" ? "var(--accent)" : "var(--muted)"}
                doneColor="var(--met)"
                className="step-mark"
              />
              <div>
                <div className="step-title">{STEP_TEXT[s.name]?.[0] ?? s.name}</div>
                <div className="step-desc">{STEP_TEXT[s.name]?.[1]}</div>
              </div>
            </li>
          ))}
        </ol>
        <div className="progress-relay" aria-hidden inert>
          <div className="eyebrow-text">{agent ? "Working now" : "Planner"}</div>
          <AgentRelay
            agents={AGENTS}
            value={agent ?? AGENTS[0].id}
            onChange={() => undefined}
            label="Planner"
            width={320}
            className={`relay${agent ? "" : " relay-idle"}`}
          />
        </div>
      </div>
    </section>
  );
}

const TONE_GLOW: Record<Verdict | "plan", string> = {
  met: "rgba(52, 199, 123, 0.18)",
  partial: "rgba(232, 184, 92, 0.18)",
  missing: "rgba(242, 135, 123, 0.18)",
  plan: "rgba(139, 155, 255, 0.2)",
};

function Tile({ tone, children }: { tone: Verdict | "plan"; children: React.ReactNode }) {
  const scheme = useColorScheme();
  return (
    <SpotlightCard
      theme={scheme}
      className="stat"
      spotlightColor={TONE_GLOW[tone]}
      spotlightSize={260}
      borderGlow={scheme === "dark" ? 0.7 : 0.4}
      grain={0}
    >
      {children}
    </SpotlightCard>
  );
}

function Summary({ run }: { run: RunDetail }) {
  const gaps = run.gap_analysis!.gaps;
  const count = (v: Verdict) => gaps.filter((g) => g.status === v).length;
  const planned = run.study_plan?.items.reduce((a, i) => a + i.hours, 0) ?? null;
  return (
    <div className="stats">
      <Stat label="Met" value={count("met")} of={gaps.length} tone="met" />
      <Stat label="Partial" value={count("partial")} of={gaps.length} tone="partial" />
      <Stat label="Missing" value={count("missing")} of={gaps.length} tone="missing" />
      <Tile tone="plan">
        <div className="stat-label">Study time planned</div>
        <div className="stat-value">
          {planned === null ? "—" : <CountUp to={planned} decimals={planned % 1 ? 1 : 0} suffix="h" duration={1.1} trigger="load" />}
        </div>
        <div className="stat-sub">until {fmtDay(run.interview)}</div>
      </Tile>
    </div>
  );
}

function Stat({ label, value, of, tone }: { label: string; value: number; of: number; tone: Verdict }) {
  return (
    <Tile tone={tone}>
      <div className="stat-label"><span className={`dot dot-v-${tone}`} aria-hidden />{label}</div>
      <div className="stat-value"><CountUp to={value} duration={0.9} trigger="load" /></div>
      <div className="stat-sub">of {of} requirements</div>
      <div className="bar"><span className={`bar-fill bar-${tone}`} style={{ width: `${of ? (value / of) * 100 : 0}%` }} /></div>
    </Tile>
  );
}

function GapTable({ run, filter, setFilter }: { run: RunDetail; filter: Filter; setFilter: (f: Filter) => void }) {
  const ga = run.gap_analysis!;
  const req = useMemo(() => Object.fromEntries(ga.requirements.map((r) => [r.id, r])), [ga]);
  const decided = run.plan_notes?.decided_by ?? {};
  const shown = ga.gaps.filter((g: Gap) =>
    filter === "all" ? true : filter === "met" ? g.status === "met" : g.status !== "met",
  );
  return (
    <section className="card">
      <div className="card-title-row">
        <h2 className="card-title">Requirements</h2>
        <div className="segmented" role="tablist" aria-label="Filter requirements">
          {(["all", "gaps", "met"] as Filter[]).map((f) => (
            <button key={f} role="tab" aria-selected={filter === f} className={filter === f ? "on" : ""} onClick={() => setFilter(f)}>
              {f === "all" ? "All" : f === "gaps" ? "Gaps" : "Met"}
            </button>
          ))}
        </div>
      </div>
      <div className="table-wrap">
        <table className="gaps">
          <thead>
            <tr>
              <th>Requirement</th>
              <th>Verdict</th>
              <th>Evidence from the resume</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((g) => {
              const r = req[g.requirement_id];
              return (
                <tr key={g.requirement_id}>
                  <td className="req-cell">
                    <div className="req-text">{cap(r?.text)}</div>
                    <div className="req-meta">
                      <span className="mono">{g.requirement_id}</span>
                      <span className={`tag tag-${r?.priority}`}>{r?.priority === "must" ? "Must-have" : "Nice-to-have"}</span>
                    </div>
                  </td>
                  <td>
                    <span className={`verdict verdict-${g.status}`}>{VERDICT_TEXT[g.status]}</span>
                    {decided[g.requirement_id] && (
                      <div className="decided">by {DECIDED_TEXT[decided[g.requirement_id]] ?? decided[g.requirement_id]}</div>
                    )}
                  </td>
                  <td className="evidence-cell">
                    {g.evidence.length === 0 ? (
                      <span className="muted">No supporting line found</span>
                    ) : (
                      g.evidence.map((e) => (
                        <blockquote key={e.resume_line} className="quote">
                          <span className="quote-line">Line {e.resume_line}</span>
                          {e.quote}
                        </blockquote>
                      ))
                    )}
                    {g.note && <div className="note">{g.note}</div>}
                  </td>
                </tr>
              );
            })}
            {shown.length === 0 && (
              <tr><td colSpan={3} className="muted">Nothing in this view.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const KIND_TEXT: Record<SessionKind, string> = {
  learn: "Learn", strengthen: "Strengthen", revise: "Revise", story: "Your story",
  quiz: "Quiz", project: "Project", review: "Mock interview",
};

/** Ticked steps for one run, kept in this browser only. */
function usePlanTicks(runId: string): [Set<string>, (key: string) => void] {
  const storageKey = `agentos:plan:${runId}`;
  const [ticks, setTicks] = useState<Set<string>>(() => {
    try {
      return new Set(JSON.parse(localStorage.getItem(storageKey) ?? "[]") as string[]);
    } catch {
      return new Set();
    }
  });
  const toggle = useCallback((key: string) => {
    setTicks((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      try {
        localStorage.setItem(storageKey, JSON.stringify([...next]));
      } catch {
        /* storage full or blocked: ticks just won't persist */
      }
      return next;
    });
  }, [storageKey]);
  return [ticks, toggle];
}

function PlanView({ run }: { run: RunDetail }) {
  const plan = run.study_plan!;
  const req = Object.fromEntries(run.gap_analysis!.requirements.map((r) => [r.id, r]));
  const days = new Map<string, StudyItem[]>();
  for (const it of plan.items) days.set(it.day, [...(days.get(it.day) ?? []), it]);
  const warnings = run.plan_notes?.warnings ?? [];
  const [ticks, toggle] = usePlanTicks(run.id);
  const keyed = plan.items.map((it, i) => ({ it, key: it.id || `${it.day}-${i}` }));
  const stepKeys = keyed.flatMap(({ it, key }) => (it.steps ?? []).map((_, j) => `${key}:${j}`));
  const done = stepKeys.filter((k) => ticks.has(k)).length;
  return (
    <section className="card">
      <div className="card-title-row">
        <h2 className="card-title">Study plan</h2>
        <span className="muted">
          {days.size} {days.size === 1 ? "day" : "days"} · {fmtHours(plan.items.reduce((a, i) => a + i.hours, 0))}
        </span>
      </div>
      {stepKeys.length > 0 && (
        <div className="plan-progress" aria-live="polite">
          <div className="plan-progress-bar"><span style={{ width: `${(done / stepKeys.length) * 100}%` }} /></div>
          <span className="plan-progress-text">{done} of {stepKeys.length} steps done</span>
        </div>
      )}
      {stepKeys.length > 0 && (
        <p className="muted plan-intro">
          Each session is a block of focused time: learn the topic, practise it, then check yourself
          without notes. Topics come back as short quizzes a few days later, and the last day is a mock
          interview. Tick steps as you go; ticks are saved in this browser.
        </p>
      )}
      {warnings.map((w) => (
        <div key={w} className="banner banner-warn">{w}</div>
      ))}
      {plan.items.length === 1 && (
        <p className="muted">No gaps to study: only a final review is planned.</p>
      )}
      <ol className="days">
        {[...days.entries()].map(([day, items]) => (
          <li key={day} className="day">
            <div className="day-date">
              {fmtDay(day)}
              <span className="day-total">{fmtHours(items.reduce((a, i) => a + i.hours, 0))}</span>
            </div>
            <ul className="day-items">
              {items.map((it) => {
                const key = keyed.find((k) => k.it === it)!.key;
                return it.steps?.length
                  ? <Session key={key} it={it} k={key} reqText={req[it.requirement_id]?.text} ticks={ticks} toggle={toggle} />
                  : <OldItem key={key} it={it} reqText={req[it.requirement_id]?.text} />;
              })}
            </ul>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Session({ it, k, reqText, ticks, toggle }: {
  it: StudyItem; k: string; reqText?: string; ticks: Set<string>; toggle: (key: string) => void;
}) {
  const kind = it.kind ?? "learn";
  const steps = it.steps ?? [];
  const allDone = steps.every((_, j) => ticks.has(`${k}:${j}`));
  return (
    <li className={`session session-${kind}${allDone ? " session-done" : ""}`}>
      <div className="session-head">
        <span className={`kind kind-${kind}`}>{KIND_TEXT[kind]}</span>
        <span className="hours">{fmtHours(it.hours)}</span>
      </div>
      <div className="session-topic">{it.topic || it.activity}</div>
      {reqText && kind !== "review" && (
        <div className="session-req">For {it.requirement_id}: {cap(reqText)}</div>
      )}
      <ol className="psteps">
        {steps.map((st, j) => {
          const id = `${k}:${j}`;
          return (
            <li key={j} className={ticks.has(id) ? "pstep pstep-done" : "pstep"}>
              <label>
                <input type="checkbox" checked={ticks.has(id)} onChange={() => toggle(id)} />
                <span className="step-body">
                  <span className="step-label">{st.label}<span className="step-min">{st.minutes} min</span></span>
                  <span className="step-text">{st.text}</span>
                </span>
              </label>
            </li>
          );
        })}
      </ol>
      {it.done_when && <div className="session-done-when"><strong>Done when:</strong> {it.done_when}</div>}
      {(it.questions?.length ?? 0) > 0 && (
        <details className="session-questions" open={kind === "review"}>
          <summary>{kind === "review" ? "Mock interview questions" : "Likely interview questions"} ({it.questions!.length})</summary>
          <ul>{it.questions!.map((q) => <li key={q}>{q}</li>)}</ul>
        </details>
      )}
      {it.links?.length ? (
        <div className="session-links" aria-label="Study from">
          {it.links.map((lk) => (
            <a key={lk.url} className={`study-link ${lk.kind}`} href={lk.url} target="_blank" rel="noopener noreferrer"
               title={lk.kind === "search" ? "No reviewed page for this skill yet: opens a web search" : lk.url}>
              <span className="study-link-kind">{LINK_KIND[lk.kind]}</span>
              {lk.title.replace(/^Search the web: /, "")}
              <span aria-hidden="true" className="study-link-arrow">↗</span>
            </a>
          ))}
        </div>
      ) : it.resource ? <div className="session-resource">Resource: {it.resource}</div> : null}
    </li>
  );
}

const LINK_KIND = { docs: "Docs", course: "Start here", search: "Search" } as const;

/** A plan item from before sessions had steps. */
function OldItem({ it, reqText }: { it: StudyItem; reqText?: string }) {
  const review = it.requirement_id === "REVIEW";
  return (
    <li className={`item${review ? " item-review" : ""}`}>
      <span className="hours">{fmtHours(it.hours)}</span>
      <div>
        <div className="item-title">{review ? "Review and mock interview" : cap(reqText)}</div>
        <div className="item-activity">{it.activity}</div>
      </div>
    </li>
  );
}

function Details({ run }: { run: RunDetail }) {
  const ev = run.evaluation;
  const checks: [string, string][] = [
    ["T1", "Requirements extracted"],
    ["T2", "Every quote is a real resume line"],
    ["T3", "Every must-have gap fits before the interview"],
  ];
  return (
    <section className="card">
      <details>
        <summary className="card-title">Checks and activity log</summary>
        {ev && !ev.escalation && (
          <ul className="checks">
            {checks.map(([k, label]) => {
              const c = ev[k as "T1" | "T2" | "T3"];
              return c ? (
                <li key={k} className={c.ok ? "ok" : "fail"}>
                  <span aria-hidden>{c.ok ? "✓" : "✕"}</span> {label} <span className="muted">— {c.detail}</span>
                </li>
              ) : null;
            })}
          </ul>
        )}
        <table className="log">
          <thead><tr><th>Step</th><th>Try</th><th>Time</th><th>Result</th></tr></thead>
          <tbody>
            {run.log.map((e, i) => (
              <tr key={i}>
                <td>{STEP_TEXT[e.step]?.[0] ?? e.step}</td>
                <td>{e.attempt}</td>
                <td className="mono">{e.seconds.toFixed(1)}s</td>
                <td>{e.ok ? "OK" : <span className="fail">{e.error}</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {(run.plan_notes?.rejected_claims?.length ?? 0) > 0 && (
          <p className="muted">
            Model claims rejected for lack of a real quote: {run.plan_notes.rejected_claims!.join(", ")}.
          </p>
        )}
      </details>
      <details>
        <summary className="card-title">Job description</summary>
        <pre className="jd-text">{run.jd_text}</pre>
      </details>
    </section>
  );
}
