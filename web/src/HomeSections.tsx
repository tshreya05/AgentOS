import { HugeiconsIcon } from "@hugeicons/react";
import {
  AiBrain01Icon,
  ArrowRight01Icon,
  CodeIcon,
  CpuIcon,
  Database01Icon,
  GitBranchIcon,
  Layers01Icon,
  PythonIcon,
  ReactIcon,
  ServerStack01Icon,
  WorkflowSquare01Icon,
} from "@hugeicons/core-free-icons";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { fmtDay, type RunSummary } from "./api";
import { scrollToSection, STATUS_LABEL } from "./App";
import BorderGlow from "./components/reactbits/BorderGlow";
import Counter from "./components/reactbits/Counter";
import GlareHover from "./components/reactbits/GlareHover";
import LogoLoop, { type LogoItem } from "./components/reactbits/LogoLoop";
import MagicBento, { type MagicBentoItem } from "./components/reactbits/MagicBento";
import StarBorder from "./components/reactbits/StarBorder";
import StatusMark from "./components/reactbits/StatusMark";
import { useColorScheme } from "./theme";

/** Fades a section in the first time it scrolls into view. */
export function Reveal({ children, className = "" }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return setShown(true);
    const io = new IntersectionObserver(([e]) => e.isIntersecting && (setShown(true), io.disconnect()), {
      rootMargin: "0px 0px -10% 0px",
    });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <div ref={ref} className={`scroll-reveal${shown ? " in" : ""} ${className}`}>
      {children}
    </div>
  );
}

function SectionHead({ eyebrow, title, lede }: { eyebrow: string; title: ReactNode; lede?: string }) {
  return (
    <header className="section-head">
      <div className="eyebrow-text">{eyebrow}</div>
      <h2 className="section-title">{title}</h2>
      {lede && <p className="section-lede">{lede}</p>}
    </header>
  );
}

/* ---------------- built-on strip ---------------- */

const STACK: { name: string; icon: typeof CpuIcon }[] = [
  { name: "Ollama", icon: CpuIcon },
  { name: "Qwen 2.5 · 7B", icon: AiBrain01Icon },
  { name: "LangGraph", icon: GitBranchIcon },
  { name: "Model Context Protocol", icon: WorkflowSquare01Icon },
  { name: "FastAPI", icon: ServerStack01Icon },
  { name: "Pydantic", icon: PythonIcon },
  { name: "SQLite checkpoints", icon: Database01Icon },
  { name: "React", icon: ReactIcon },
  { name: "React Bits", icon: Layers01Icon },
];

export function StackStrip() {
  const scheme = useColorScheme();
  const logos: LogoItem[] = STACK.map((s) => ({
    node: (
      <span className="stack-item">
        <HugeiconsIcon icon={s.icon} size={18} strokeWidth={1.7} />
        {s.name}
      </span>
    ),
    title: s.name,
  }));
  return (
    <section className="stack-strip" aria-label="Built on">
      <span className="stack-label">Built on open tools, running on your machine</span>
      <LogoLoop
        logos={logos}
        speed={40}
        gap={44}
        logoHeight={22}
        pauseOnHover
        fadeOut
        fadeOutColor={scheme === "dark" ? "#09090c" : "#f6f6f9"}
        ariaLabel="Technology AgentOS is built on"
      />
    </section>
  );
}

/* ---------------- report preview ---------------- */

const PREVIEW_ROWS = [
  { req: "SQL", status: "met", by: "keyword match", line: 14, quote: "Bike-share case study: used SQL in BigQuery to compare member and casual riders" },
  { req: "Excel", status: "met", by: "keyword match", line: 8, quote: "Built an Excel tracker of assessment results for the department" },
  { req: "1+ year in an analytics role", status: "partial", by: "safety rule", line: 6, quote: "Mathematics Teacher, Ashworth Academy (2019 – Present)" },
  { req: "Communicating findings to non-technical stakeholders", status: "missing", by: "local model", line: null, quote: null },
] as const;

const PREVIEW_PLAN = [
  { day: "2026-12-18", hours: "2h", what: "Communicating findings", act: "Turn one analysis into a one-page infographic" },
  { day: "2026-12-20", hours: "2h", what: "Quantitative degree", act: "Basic statistics course, chapters 1–3" },
  { day: "2026-12-22", hours: "2h", what: "1+ year in analytics", act: "Analyse a dataset and present it to a non-expert" },
  { day: "2026-12-26", hours: "1h", what: "Review", act: "Timed mock interview" },
];

export function ReportPreview() {
  const scheme = useColorScheme();
  return (
    <section className="section section-tight" id="preview" aria-label="Example report">
      <Reveal>
        <SectionHead
          eyebrow="Example report"
          title="This is what you get back"
          lede="A real AgentOS run on a made-up resume for a Junior Data Analyst job. On the left, every requirement from the job description is checked against the resume. On the right, the gaps become a study plan."
        />
      </Reveal>
      <Reveal>
        <GlareHover
          background="transparent"
          borderRadius="16px"
          glareColor={scheme === "dark" ? "#ffffff" : "#6366f1"}
          glareOpacity={scheme === "dark" ? 0.12 : 0.08}
          variant="sheen"
          className="preview-glare"
        >
          <div className="preview-window" role="img" aria-label="Example report: 4 requirements met, 1 partial, 3 missing, with quoted resume lines and a day-by-day plan">
            <div className="window-bar">
              <span className="dots" aria-hidden><i /><i /><i /></span>
              <span className="window-title">Report · Junior Data Analyst — Rowan Energy</span>
              <span className="window-tag">example · made-up resume</span>
            </div>
            <div className="preview-body">
              <div className="preview-main">
                <div className="preview-plan-title">Requirement check</div>
                <div className="preview-stats">
                  <span className="pstat"><b className="tone-met">4</b> met</span>
                  <span className="pstat"><b className="tone-partial">1</b> partial</span>
                  <span className="pstat"><b className="tone-missing">3</b> missing</span>
                  <span className="pstat"><b>12.5h</b> planned</span>
                </div>
                <ul className="preview-rows">
                  {PREVIEW_ROWS.map((r) => (
                    <li key={r.req}>
                      <div className="prow-head">
                        <span className="prow-req">{r.req}</span>
                        <span className={`verdict verdict-${r.status}`}>{r.status[0].toUpperCase() + r.status.slice(1)}</span>
                      </div>
                      {r.quote ? (
                        <blockquote className="quote"><span className="quote-line">Line {r.line}</span>{r.quote}</blockquote>
                      ) : (
                        <div className="muted prow-none">No supporting line found</div>
                      )}
                      <div className="decided">by {r.by}</div>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="preview-plan">
                <div className="preview-plan-title">Study plan</div>
                <ol>
                  {PREVIEW_PLAN.map((p) => (
                    <li key={p.day}>
                      <span className="pday">{fmtDay(p.day)}</span>
                      <span className="hours">{p.hours}</span>
                      <span className="pwhat"><b>{p.what}</b><span>{p.act}</span></span>
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          </div>
        </GlareHover>
        <dl className="preview-legend">
          <div><dt><span className="verdict verdict-met">Met</span><span className="verdict verdict-partial">Partial</span><span className="verdict verdict-missing">Missing</span></dt><dd>How well the resume covers the requirement.</dd></div>
          <div><dt className="legend-quote">Line 14</dt><dd>The exact resume line the verdict rests on. Claims without one are rejected.</dd></div>
          <div><dt className="legend-by">by …</dt><dd>What decided it: a keyword match, the local model, or a safety rule.</dd></div>
          <div><dt><span className="hours">2h</span></dt><dd>Study time for that day, inside your daily limit, ending with a review.</dd></div>
        </dl>
      </Reveal>
    </section>
  );
}

/* ---------------- features ---------------- */

function EvidenceVisual() {
  return (
    <div className="fv-evidence">
      <div className="fv-line"><span>L14</span>used SQL in BigQuery to compare riders<em className="tone-met">met</em></div>
      <div className="fv-line"><span>L6</span>Mathematics Teacher (2019 – Present)<em className="tone-partial">partial</em></div>
      <div className="fv-line fv-rejected"><span>L—</span>“led a team of 50 analysts”<em>rejected</em></div>
    </div>
  );
}

function CalendarVisual() {
  const days: [string, number, string][] = [
    ["Fri", 2, "must"], ["Sat", 2, "must"], ["Sun", 2, "must"], ["Mon", 2, "must"],
    ["Tue", 2, "must"], ["Wed", 1.5, "nice"], ["Thu", 1, "nice"], ["Sat", 1, "review"],
  ];
  return (
    <div className="fv-cal-wrap" aria-hidden>
      <div className="fv-cal">
        {days.map(([d, h, kind], i) => (
          <span key={i} className="fv-col-bar">
            <span className={`bar-${kind}`} style={{ height: `${(h / 2) * 100}%` }} />
            <em>{d}</em>
          </span>
        ))}
      </div>
      <div className="fv-legend"><span className="bar-must" />must-have <span className="bar-nice" />nice-to-have <span className="bar-review" />review · 2h/day cap</div>
    </div>
  );
}

function PrivacyVisual() {
  return (
    <div className="fv-stack">
      <div className="fv-chip"><span className="fv-dot ok" />resume.pdf → local model</div>
      <div className="fv-chip"><span className="fv-dot ok" />127.0.0.1 only</div>
      <div className="fv-chip muted-chip"><span className="fv-dot" />0 uploads · 0 cloud calls</div>
    </div>
  );
}

function AgentsVisual() {
  return (
    <div className="fv-agents">
      <span className="fv-node hub">Planner</span>
      <span className="fv-arrow" aria-hidden>→</span>
      <span className="fv-col">
        <span className="fv-node">Profile</span>
        <span className="fv-node">Planning</span>
        <span className="fv-node">Evaluation</span>
      </span>
    </div>
  );
}

function ToolsVisual() {
  return (
    <div className="fv-stack fv-mono">
      <div className="fv-chip"><span className="fv-dot ok" />list_files</div>
      <div className="fv-chip"><span className="fv-dot ok" />read_resume</div>
      <div className="fv-chip blocked"><span className="fv-dot no" />write · network</div>
    </div>
  );
}

function ResumeVisual() {
  return (
    <div className="fv-steps">
      {["Read JD", "Check resume", "Plan", "Verify"].map((t, i) => (
        <span key={t} className={`fv-step${i < 2 ? " done" : i === 2 ? " now" : ""}`}>
          <i aria-hidden>{i < 2 ? "✓" : i === 2 ? "↻" : ""}</i>{t}
        </span>
      ))}
    </div>
  );
}

export function Features() {
  const scheme = useColorScheme();
  const items: MagicBentoItem[] = [
    {
      label: "Evidence",
      title: "A quote behind every verdict",
      description: "Each verdict cites the resume line it rests on. Claims the model can’t back with a real line are thrown out.",
      visual: <EvidenceVisual />,
      colSpan: 2,
      rowSpan: 2,
    },
    {
      label: "Privacy",
      title: "Private by design",
      description: "The local model reads the resume. Nothing is uploaded, and deleting a run deletes the file.",
      visual: <PrivacyVisual />,
    },
    {
      label: "Agents",
      title: "Specialists, not one big prompt",
      description: "A planner hands narrow jobs to profile, planning and evaluation agents.",
      visual: <AgentsVisual />,
    },
    {
      label: "Planning",
      title: "A plan that fits your calendar",
      description: "Must-haves first, always within your days and daily hours. Anything that can’t fit is flagged, not hidden.",
      visual: <CalendarVisual />,
      colSpan: 2,
      rowSpan: 2,
    },
    {
      label: "Least privilege",
      title: "Read-only file access",
      description: "Resumes are read through a read-only MCP server scoped to one folder.",
      visual: <ToolsVisual />,
    },
    {
      label: "Reliability",
      title: "Picks up where it stopped",
      description: "Progress is saved after every step. A stopped run resumes without redoing work.",
      visual: <ResumeVisual />,
    },
  ];
  return (
    <section className="section" id="features">
      <Reveal>
        <SectionHead
          eyebrow="Why it’s different"
          title="Built to be checked, not just trusted"
          lede="Small local models make mistakes, so every step is constrained, verified and logged."
        />
      </Reveal>
      <Reveal>
        <MagicBento
          items={items}
          columns={4}
          rowHeight={244}
          gap={14}
          radius={16}
          theme={scheme}
          glowColor={scheme === "dark" ? "139, 155, 255" : "79, 70, 229"}
          enableTilt={false}
          enableMagnetism={false}
          clickEffect={false}
          textAutoHide={false}
          className="bento"
        />
      </Reveal>
    </section>
  );
}

/* ---------------- measured numbers ---------------- */

const NUMBERS = [
  { value: 81, suffix: "%", label: "Verdict accuracy", note: "vs 78% for keyword matching alone" },
  { value: 85, suffix: "%", label: "Gap precision", note: "flagged gaps that are real gaps" },
  { value: 0, suffix: "", label: "Unsafe citations", note: "hidden-instruction test resume" },
  { value: 100, suffix: "%", label: "On this computer", note: "no cloud model, no uploads" },
];

export function Numbers() {
  const scheme = useColorScheme();
  return (
    <section className="section" id="numbers">
      <Reveal>
        <SectionHead eyebrow="Measured, not claimed" title="Tested before it was shown to you" />
      </Reveal>
      <Reveal>
        <div className="numbers">
          {NUMBERS.map((n) => (
            <BorderGlow
              key={n.label}
              className="number-card"
              backgroundColor={scheme === "dark" ? "#111116" : "#ffffff"}
              borderRadius={14}
              glowColor={scheme === "dark" ? "232 90 78" : "243 75 59"}
              colors={["#818cf8", "#c084fc", "#5eead4"]}
              fillOpacity={scheme === "dark" ? 0.35 : 0.18}
            >
              <div className="number-inner">
                <span className="sr-only">{n.value}{n.suffix}</span>
                <div className="number-value" aria-hidden="true">
                  <Counter value={n.value} suffix={n.suffix} fontSize={44} fontWeight={720} textColor="var(--text)" padding={0} gap={0} />
                </div>
                <div className="number-label">{n.label}</div>
                <div className="number-note">{n.note}</div>
              </div>
            </BorderGlow>
          ))}
        </div>
        <p className="numbers-foot muted">
          Measured on 15 made-up resume and job pairs (17 Dec 2026). Results on real resumes are pending human labels.
        </p>
      </Reveal>
    </section>
  );
}

/* ---------------- recent runs ---------------- */

const MARK = { queued: "pending", running: "running", done: "done", failed: "failed", interrupted: "cancelled" } as const;

export function RecentRuns({ runs }: { runs: RunSummary[] }) {
  if (runs.length === 0) return null;
  return (
    <section className="section" id="recent">
      <Reveal>
        <SectionHead eyebrow="Pick up again" title="Your recent runs" />
      </Reveal>
      <Reveal>
        <div className="recent-grid">
          {runs.slice(0, 3).map((r) => (
            <a key={r.id} href={`#/run/${r.id}`} className="recent-card" onClick={() => window.scrollTo({ top: 0 })}>
              <div className="recent-top">
                <StatusMark status={MARK[r.status]} size={16} strokeWidth={2} doneColor="var(--met)" errorColor="var(--missing)" />
                <span className="recent-status">{STATUS_LABEL[r.status]}</span>
              </div>
              <div className="recent-title">{r.jd_title}</div>
              <div className="recent-meta">Interview {fmtDay(r.interview)} · {r.hours_per_day}h a day</div>
              <span className="recent-open">Open report <HugeiconsIcon icon={ArrowRight01Icon} size={15} /></span>
            </a>
          ))}
        </div>
      </Reveal>
    </section>
  );
}

/* ---------------- closing call to action ---------------- */

export function ClosingCta() {
  const scheme = useColorScheme();
  return (
    <section className="section">
      <Reveal>
        <div className="cta-band">
          <div>
            <h2 className="cta-title">Your interview is coming. Know what to study tonight.</h2>
            <p className="muted">Three steps, about a minute to set up, a few minutes for the local model.</p>
          </div>
          <StarBorder
            as="button"
            type="button"
            onClick={() => scrollToSection("start")}
            theme={scheme}
            color={scheme === "dark" ? "#a5b4ff" : "#3550c8"}
            radius={10}
            duration={5}
            className="cta"
          >
            Start with your resume <span aria-hidden className="cta-arrow">→</span>
          </StarBorder>
        </div>
      </Reveal>
    </section>
  );
}

/* ---------------- footer ---------------- */

export function Footer() {
  return (
    <footer className="footer">
      <div className="footer-inner">
        <div className="footer-brand">
          <strong>AgentOS</strong>
          <span className="muted">Private interview prep with local AI agents.</span>
        </div>
        <nav className="footer-links" aria-label="Footer">
          <button type="button" onClick={() => scrollToSection("start")}>Start an analysis</button>
          <button type="button" onClick={() => scrollToSection("preview")}>Example report</button>
          <button type="button" onClick={() => scrollToSection("features")}>How it’s built</button>
          <a href="#/label" onClick={() => window.scrollTo({ top: 0 })}>Label resumes</a>
        </nav>
        <div className="footer-meta muted">
          <span><HugeiconsIcon icon={CodeIcon} size={14} /> Runs at 127.0.0.1 · model via Ollama</span>
          <span>Resumes never leave this computer.</span>
        </div>
      </div>
    </footer>
  );
}
