import { useCallback, useEffect, useState } from "react";
import { api, fmtDay, type RunSummary } from "./api";
import NewRun from "./NewRun";
import RunView from "./RunView";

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

const STATUS_LABEL: Record<RunSummary["status"], string> = {
  queued: "Waiting",
  running: "Running",
  done: "Ready",
  failed: "Needs attention",
  interrupted: "Stopped",
};

export default function App() {
  const hash = useHashRoute();
  const runId = hash.match(/^#\/run\/([0-9a-f]{8})$/)?.[1] ?? null;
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
      <aside className="sidebar">
        <a className="brand" href="#/">
          <span className="brand-mark" aria-hidden>A</span>
          AgentOS
        </a>
        <button className="btn btn-primary btn-block" onClick={() => go("/")}>
          New analysis
        </button>
        <nav className="run-list" aria-label="Past runs">
          {runs.length > 0 && <div className="nav-label">Runs</div>}
          {runs.map((r) => (
            <a key={r.id} href={`#/run/${r.id}`} className={`run-link${r.id === runId ? " active" : ""}`}>
              <span className={`dot dot-${r.status}`} aria-hidden />
              <span className="run-link-text">
                <span className="run-link-title">{r.jd_title}</span>
                <span className="run-link-meta">
                  Interview {fmtDay(r.interview)} · {STATUS_LABEL[r.status]}
                </span>
              </span>
            </a>
          ))}
        </nav>
        <p className="sidebar-foot">
          Runs on this computer only. Resumes are read by the local model and never uploaded.
        </p>
      </aside>
      <main className="main">
        {offline && (
          <div className="banner banner-warn" role="status">
            Can’t reach the AgentOS server. Start it with <code>python -m agentos.api</code>.
          </div>
        )}
        {runId ? (
          <RunView key={runId} id={runId} onChange={refresh} />
        ) : (
          <NewRun onCreated={(id) => { refresh(); go(`/run/${id}`); }} />
        )}
      </main>
    </div>
  );
}

export { STATUS_LABEL };
