import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { scrollToSection } from "./App";
import { useReducedMotion } from "./theme";

const AgentAvatar3D = lazy(() => import("./AgentAvatar3D"));

const GREETING = "Hi! I'm your AI agent";
const QUESTION = "Where do you want to start?";

const ACTIONS: { label: string; target: string; icon: ReactNode }[] = [
  {
    label: "Check my resume", target: "start",
    icon: <path d="M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5" />,
  },
  {
    label: "See an example report", target: "preview",
    icon: <><circle cx="11" cy="11" r="6" /><path d="m20 20-4.2-4.2" /></>,
  },
  {
    label: "See how it works", target: "features",
    icon: <path d="M5 5h14v10H9l-4 4zM9 10h.01M12 10h.01M15 10h.01" />,
  },
  {
    label: "Track my progress", target: "recent",
    icon: <path d="M5 19V13M10 19V9M15 19v-4M20 19V5" />,
  },
];

/** Types a line out letter by letter once `start` is true. */
function useTyped(text: string, start: boolean, speed = 38): string {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!start) return;
    if (n >= text.length) return;
    const t = window.setTimeout(() => setN((x) => x + 1), speed);
    return () => window.clearTimeout(t);
  }, [n, start, text, speed]);
  return text.slice(0, n);
}

/**
 * The AgentOS agent: a 3D blocky avatar (loaded lazily) beside a typed speech bubble and a few
 * places to start. Hovering over her starts a bigger wave.
 */
export default function AgentBuddy() {
  const reduced = useReducedMotion();
  const [wave, setWave] = useState(0);
  const line1 = useTyped(GREETING, !reduced);
  const line2 = useTyped(QUESTION, !reduced && line1.length === GREETING.length);
  const typedDone = reduced || line2.length === QUESTION.length;
  const go = (target: string) => scrollToSection(document.getElementById(target) ? target : "start");

  return (
    <div className={`agent${reduced ? " agent-still" : ""}`}>
      <div className="agent-bubble" aria-live="polite">
        <p className="agent-hello">
          {reduced ? GREETING : line1}
          {(reduced || line1.length === GREETING.length) && <span className="agent-wave-emoji" aria-hidden> 👋</span>}
        </p>
        <p className="agent-ask">
          {reduced ? QUESTION : line2}
          {!typedDone && <span className="agent-caret" aria-hidden />}
        </p>
      </div>

      <div className="agent-figure" role="img" aria-label="The AgentOS agent, a blocky 3D character, waving hello"
           onPointerEnter={() => setWave((w) => w + 1)}>
        <Suspense fallback={null}>
          <AgentAvatar3D wave={wave} still={reduced} />
        </Suspense>
      </div>

      <div className="agent-actions">
        {ACTIONS.map((a, i) => (
          <button key={a.label} type="button" className="agent-action" style={{ animationDelay: `${1.6 + i * 0.12}s` }}
                  onClick={() => go(a.target)}>
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.9"
                 strokeLinecap="round" strokeLinejoin="round" aria-hidden>{a.icon}</svg>
            {a.label}
          </button>
        ))}
      </div>
    </div>
  );
}
