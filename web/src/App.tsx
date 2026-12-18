import { useCallback, useEffect, useRef, useState } from "react";
import { api, fmtDay, type RunSummary } from "./api";
import GradientText from "./components/reactbits/GradientText";
import StatusMark, { type StatusMarkStatus } from "./components/reactbits/StatusMark";
import { Footer } from "./HomeSections";
import NewRun from "./NewRun";
import RunView from "./RunView";
import { LabelList, Labeller } from "./Labeller";

function useHashRoute(): string {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return hash;
}

export const go = (path: string) => {
  window.location.hash = path;
};

/** Scroll to a section of the home page, going home first if needed. */
export function scrollToSection(id: string) {
  const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const run = () => document.getElementById(id)?.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" });
  if (document.getElementById(id)) return run();
  go("/");
  window.setTimeout(run, 80);
}

const MARK: Record<RunSummary["status"], StatusMarkStatus> = {
  queued: "pending",
  running: "running",
  done: "done",
  failed: "failed",
  interrupted: "cancelled",
};

export const STATUS_LABEL: Record<RunSummary["status"], string> = {
  queued: "Waiting",
  running: "Running",
  done: "Ready",
  failed: "Needs attention",
  interrupted: "Stopped",
};

function RunMark({ status, size = 14 }: { status: RunSummary["status"]; size?: number }) {
  return (
    <StatusMark
      status={MARK[status]}
      size={size}
      strokeWidth={2}
      doneColor="var(--met)"
      errorColor="var(--missing)"
      className="run-mark"
    />
  );
}

function RunsMenu({ runs, activeId }: { runs: RunSummary[]; activeId: string | null }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const busy = runs.filter((r) => r.status === "running" || r.status === "queued").length;

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  useEffect(() => setOpen(false), [activeId]);

  return (
    <div className="runs-menu" ref={box}>
      <button
        className="btn btn-ghost"
        aria-haspopup="true"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        {busy > 0 && <RunMark status="running" size={13} />}
        Runs
        {runs.length > 0 && <span className="count">{runs.length}</span>}
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden className={`chev${open ? " up" : ""}`}>
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
      {open && (
        <div className="runs-pop" role="menu" aria-label="Past runs">
          {runs.length === 0 ? (
            <p className="muted runs-empty">No runs yet. Upload a resume to start one.</p>
          ) : (
            runs.map((r) => (
              <a
                key={r.id}
                role="menuitem"
                href={`#/run/${r.id}`}
                className={`run-link${r.id === activeId ? " active" : ""}`}
              >
                <RunMark status={r.status} />
                <span className="run-link-text">
                  <span className="run-link-title">{r.jd_title}</span>
                  <span className="run-link-meta">
                    Interview {fmtDay(r.interview)} · {STATUS_LABEL[r.status]}
                  </span>
                </span>
              </a>
            ))
          )}
        </div>
      )}
    </div>
  );
}

export default function App() {
  const hash = useHashRoute();
  const runId = hash.match(/^#\/run\/([0-9a-f]{8})$/)?.[1] ?? null;
  const labelId = hash.match(/^#\/label\/(r\d{2})$/)?.[1] ?? null;
  const labelling = labelId !== null || hash === "#/label";
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [offline, setOffline] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setRuns(await api.runs());
      setOffline(false);
    } catch {
      setOffline(true);
    }
  }, []);

  const busy = runs.some((r) => r.status === "running" || r.status === "queued");
  useEffect(() => {
    refresh();
  }, [refresh, hash]);
  useEffect(() => {
    if (!busy && !offline) return;
    const t = setInterval(refresh, 3000);
    return () => clearInterval(t);
  }, [busy, offline, refresh]);

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-inner">
          <a className="brand" href="#/" onClick={() => window.scrollTo({ top: 0 })}>
            <span className="brand-mark" aria-hidden>
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
                <path d="M4 19 12 5l8 14M7.5 13.5h9" />
              </svg>
            </span>
            <GradientText colors={["#8b9bff", "#c084fc", "#5eead4", "#8b9bff"]} animationSpeed={10} className="brand-text">
              AgentOS
            </GradientText>
          </a>
          <nav className="topbar-actions" aria-label="Main">
            <span className="local-pill" title="Runs on this computer only. Resumes are read by the local model and never uploaded.">
              <span className="local-dot" aria-hidden />Local model
            </span>
            <RunsMenu runs={runs} activeId={runId} />
            <button className="btn btn-primary" onClick={() => scrollToSection("start")}>
              <span aria-hidden>+</span> New<span className="hide-sm"> analysis</span>
            </button>
          </nav>
        </div>
      </header>
      <main className={runId || labelling ? "main main-run" : "main"}>
        {offline && (
          <div className="banner banner-warn" role="status">
            Can’t reach the AgentOS server. Start it with <code>python -m agentos.api</code>.
          </div>
        )}
        {labelId ? (
          <Labeller key={labelId} id={labelId} />
        ) : labelling ? (
          <LabelList />
        ) : runId ? (
          <RunView key={runId} id={runId} onChange={refresh} />
        ) : (
          <NewRun runs={runs} onCreated={(id) => { refresh(); go(`/run/${id}`); window.scrollTo({ top: 0 }); }} />
        )}
      </main>
      <Footer />
    </div>
  );
}
