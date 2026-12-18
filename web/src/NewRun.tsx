import { useEffect, useRef, useState, type DragEvent, type FormEvent, type ReactNode } from "react";
import { api, isoDate, localDate, type RunSummary, type SampleJD, type SampleSummary } from "./api";
import { scrollToSection } from "./App";
import { ClosingCta, Features, Numbers, RecentRuns, ReportPreview, StackStrip } from "./HomeSections";
import AgentRelay from "./components/reactbits/AgentRelay";
import Aurora from "./components/reactbits/Aurora";
import BlurText from "./components/reactbits/BlurText";
import RotatingText from "./components/reactbits/RotatingText";
import ShinyText from "./components/reactbits/ShinyText";
import SpotlightCard from "./components/reactbits/SpotlightCard";
import StarBorder from "./components/reactbits/StarBorder";
import StatusMark from "./components/reactbits/StatusMark";
import { AGENT_DETAIL, AGENTS, useColorScheme, useReducedMotion, useViewportWidth } from "./theme";

const ACCEPT = [".pdf", ".docx", ".txt"];
const MAX_MB = 5;
const STEPS = ["Resume", "Job description", "Time available"];

function addDays(d: Date, n: number): Date {
  const out = new Date(d);
  out.setDate(out.getDate() + n);
  return out;
}

function Panel({ id, n, title, aside, children }: { id: string; n: number; title: string; aside?: ReactNode; children: ReactNode }) {
  const scheme = useColorScheme();
  return (
    <section id={id} className="step-section" aria-labelledby={`${id}-title`}>
      <SpotlightCard
        theme={scheme}
        className="panel"
        spotlightColor={scheme === "dark" ? "rgba(139, 155, 255, 0.16)" : "rgba(53, 80, 200, 0.08)"}
        spotlightSize={420}
        borderGlow={scheme === "dark" ? 0.6 : 0.35}
        grain={0}
      >
        <div className="card-title-row">
          <h2 className="card-title" id={`${id}-title`}><span className="step-num">{n}</span>{title}</h2>
          {aside}
        </div>
        {children}
      </SpotlightCard>
    </section>
  );
}

function HowItWorks() {
  const reduced = useReducedMotion();
  const vw = useViewportWidth();
  const live = AGENTS.filter((a) => !a.disabled).map((a) => a.id);
  const [agent, setAgent] = useState(live[0]);
  const [touched, setTouched] = useState(false);

  // Walk through the agents until the user picks one themself.
  useEffect(() => {
    if (reduced || touched) return;
    const t = setInterval(() => setAgent((a) => live[(live.indexOf(a) + 1) % live.length]), 3200);
    return () => clearInterval(t);
  }, [reduced, touched]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <aside className="how" aria-label="How it works">
      <div className="eyebrow-text">How it works</div>
      <h2 className="how-title">A planner hands the work to three specialists</h2>
      <AgentRelay
        agents={AGENTS}
        value={agent}
        onChange={(id) => { setTouched(true); setAgent(id); }}
        label="Planner"
        width={Math.max(260, Math.min(330, vw - 76))}
        className="relay"
      />
      <p className="how-detail" aria-live="polite">{AGENT_DETAIL[agent]}</p>
    </aside>
  );
}

export default function NewRun({ onCreated, runs }: { onCreated: (id: string) => void; runs: RunSummary[] }) {
  const scheme = useColorScheme();
  const reduced = useReducedMotion();
  const today = new Date();
  const [step, setStep] = useState(1);
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [jd, setJd] = useState("");
  const [samples, setSamples] = useState<SampleJD[]>([]);
  const [pairs, setPairs] = useState<SampleSummary[]>([]);
  const [loadingSample, setLoadingSample] = useState(false);
  const [start, setStart] = useState(isoDate(today));
  const [interview, setInterview] = useState(isoDate(addDays(today, 10)));
  const [hours, setHours] = useState(2);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const jdBox = useRef<HTMLTextAreaElement>(null);
  const firstDate = useRef<HTMLInputElement>(null);
  const revealed = useRef(1);

  useEffect(() => {
    api.sampleJds().then(setSamples).catch(() => setSamples([]));
    api.samples().then(setPairs).catch(() => setPairs([]));
  }, []);

  // When a new step appears, bring it into view and put the cursor in it.
  useEffect(() => {
    if (step <= revealed.current) return;
    revealed.current = step;
    const id = step === 2 ? "step-jd" : "step-time";
    const focus = step === 2 ? jdBox.current : firstDate.current;
    window.setTimeout(() => {
      document.getElementById(id)?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
      focus?.focus({ preventScroll: true });
    }, 60);
  }, [step, reduced]);

  const pick = (f: File | undefined | null) => {
    setError(null);
    if (!f) return;
    const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPT.includes(ext)) return setError("Choose a PDF, Word (.docx) or text file.");
    if (f.size > MAX_MB * 1024 * 1024) return setError(`The resume is larger than ${MAX_MB} MB.`);
    setFile(f);
    setStep((s) => Math.max(s, 2));
  };

  const loadSample = async (id: string) => {
    if (!id) return;
    setLoadingSample(true);
    setError(null);
    try {
      const s = await api.sample(id);
      setJd(s.jd_text);
      pick(new File([s.resume_text], s.resume_name, { type: "text/plain" }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoadingSample(false);
    }
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    pick(e.dataTransfer.files[0]);
  };

  const days = Math.round((localDate(interview).getTime() - localDate(start).getTime()) / 86_400_000);
  const dateError = days < 1 ? "The interview must be after the first study day." : days > 180 ? "Pick an interview within 6 months." : null;
  const ready = Boolean(file && jd.trim() && !dateError && hours >= 0.5 && hours <= 12 && !sending);
  const stepDone = [Boolean(file), step > 2 && Boolean(jd.trim()), false];

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!ready || !file) return;
    setSending(true);
    setError(null);
    const form = new FormData();
    form.append("resume", file);
    form.append("jd_text", jd);
    form.append("interview", interview);
    form.append("start", start);
    form.append("hours_per_day", String(hours));
    try {
      const { id } = await api.create(form);
      onCreated(id);
    } catch (err) {
      setError((err as Error).message);
      setSending(false);
    }
  };

  return (
    <div className="home">
      {/* Fixed to the window, so the gradient keeps falling from the top as the page scrolls. */}
      <div className="hero-bg" aria-hidden>
          <Aurora
            colorStops={scheme === "dark" ? ["#3b3fd8", "#8b5cf6", "#2dd4bf"] : ["#a5b4fc", "#c4b5fd", "#99f6e4"]}
            amplitude={1.1}
            blend={0.6}
            speed={0.6}
            height={scheme === "dark" ? 1 : 1.3}
            brightness={scheme === "dark" ? 1 : 1.25}
            opacity={scheme === "dark" ? 0.55 : 1}
            lightMode={scheme === "light"}
            mouseInteraction={false}
            dpr={1}
          />
      </div>

      {/* ---- opening screen: what AgentOS is ---- */}
      <section className="opening" aria-label="About AgentOS">
        <div className="opening-grid">
          <header className="hero">
            <span className="hero-eyebrow">
              <span className="local-dot" aria-hidden />
              <ShinyText
                text="Private interview prep · runs on your computer"
                speed={3.2}
                color={scheme === "dark" ? "#a9b2d6" : "#5a6290"}
                shineColor={scheme === "dark" ? "#ffffff" : "#1b1f3b"}
              />
            </span>
            <BlurText
              text="Know your gaps. Plan the prep."
              className="hero-title"
              animateBy="words"
              delay={70}
              stepDuration={0.28}
              trigger="load"
            />
            <p className="hero-role">
              See exactly where you stand for a{" "}
              <RotatingText
                texts={["Data Analyst", "ML Engineer", "Platform Lead", "Product Analyst"]}
                mainClassName="rotating-role"
                effect="slide"
                rotationInterval={2600}
                staggerDuration={0.008}
                transition={{ type: "tween", duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
              />{" "}
              role
            </p>
            <p className="hero-lede">
              AgentOS reads your resume against a job description, gives every requirement a verdict with the resume line
              behind it, and turns the gaps into a day-by-day study plan that fits before the interview.
            </p>
            <ul className="promises">
              <li><span aria-hidden>●</span>Local model only: nothing is uploaded</li>
              <li><span aria-hidden>●</span>Every verdict quotes a real resume line</li>
              <li><span aria-hidden>●</span>Progress is saved after each step</li>
            </ul>
          </header>
          <HowItWorks />
        </div>
        <button className="scroll-cue" onClick={() => scrollToSection("start")}>
          Start with your resume
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
            <path d="m6 9 6 6 6-6" />
          </svg>
        </button>
      </section>

      <StackStrip />
      <ReportPreview />

      {/* ---- guided flow: one step at a time ---- */}
      <form id="start" className="flow" onSubmit={submit}>
        <div className="flow-head">
          <div className="eyebrow-text">New analysis</div>
          <h2 className="flow-title">Three steps, about a minute</h2>
          <ol className="flow-steps" aria-label="Progress">
            {STEPS.map((label, i) => {
              const n = i + 1;
              const state = stepDone[i] ? "done" : n === step ? "running" : "pending";
              return (
                <li key={label} className={`flow-step flow-step-${state}`} aria-current={n === step ? "step" : undefined}>
                  <StatusMark
                    status={state === "done" ? "done" : state === "running" ? "running" : "pending"}
                    size={16}
                    strokeWidth={2}
                    color={state === "running" ? "var(--accent)" : "var(--muted)"}
                    doneColor="var(--met)"
                  />
                  {label}
                </li>
              );
            })}
          </ol>
        </div>

        <div className="resume-row">
        <Panel id="step-resume" n={1} title="Upload the resume">
          <div
            className={`dropzone${dragging ? " dragging" : ""}${file ? " has-file" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            onClick={() => input.current?.click()}
            role="button"
            tabIndex={0}
            aria-label={file ? `Resume chosen: ${file.name}. Choose another` : "Choose a resume file"}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
          >
            <input ref={input} type="file" accept={ACCEPT.join(",")} hidden onChange={(e) => pick(e.target.files?.[0])} />
            <span className="drop-icon" aria-hidden>
              <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                {file ? <path d="M5 12.5 10 17l9-10" /> : <><path d="M12 16V4M7 9l5-5 5 5" /><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" /></>}
              </svg>
            </span>
            {file ? (
              <>
                <span className="file-name">{file.name}</span>
                <span className="muted">{(file.size / 1024).toFixed(0)} KB · click to choose another</span>
              </>
            ) : (
              <>
                <span className="drop-title">Drop the resume here, or click to choose</span>
                <span className="muted">PDF, Word or text · up to {MAX_MB} MB · stays on this computer</span>
              </>
            )}
          </div>
          {error && step === 1 && <div className="banner banner-error step-error" role="alert">{error}</div>}
        </Panel>
        <aside className="side-card" aria-label="About your file">
          <div className="side-title">What happens to the file</div>
          <ol className="side-steps">
            <li><b>Stored alone</b> in its own folder on this computer.</li>
            <li><b>Read only</b> by the local model, through a read-only file server.</li>
            <li><b>Yours to delete</b>: removing a run removes the resume too.</li>
          </ol>
          {pairs.length > 0 && (
            <div className="sample-box">
              <div className="side-title">No resume handy?</div>
              <select
                className="select-sm sample-select"
                value=""
                disabled={loadingSample}
                onChange={(e) => loadSample(e.target.value)}
                aria-label="Try a made-up sample resume and job description"
              >
                <option value="">{loadingSample ? "Loading…" : "Try a made-up sample…"}</option>
                {pairs.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
              </select>
              <span className="muted side-note">Fills in a made-up resume and its job description.</span>
            </div>
          )}
        </aside>
        </div>

        {step >= 2 && (
          <div className="reveal">
            <Panel
              id="step-jd"
              n={2}
              title="Paste the job description"
              aside={samples.length > 0 && (
                <select
                  className="select-sm"
                  value=""
                  onChange={(e) => {
                    const s = samples.find((x) => x.name === e.target.value);
                    if (s) setJd(s.text);
                  }}
                  aria-label="Use a sample job description"
                >
                  <option value="">Use a sample…</option>
                  {samples.map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}
                </select>
              )}
            >
              <textarea
                ref={jdBox}
                className="jd"
                value={jd}
                onChange={(e) => setJd(e.target.value)}
                placeholder="Paste the job description, including the requirements list."
                rows={9}
                aria-label="Job description"
              />
              {step === 2 && (
                <div className="step-actions">
                  <button type="button" className="btn btn-primary" disabled={!jd.trim()} onClick={() => setStep(3)}>
                    Continue <span aria-hidden>→</span>
                  </button>
                  <span className="muted">{jd.trim() ? "Next: how much time you have." : "Paste it, or pick a sample."}</span>
                </div>
              )}
            </Panel>
          </div>
        )}

        {step >= 3 && (
          <div className="reveal">
            <Panel id="step-time" n={3} title="How much time do you have?">
              <div className="fields">
                <label className="field">
                  <span>First study day</span>
                  <input ref={firstDate} type="date" value={start} onChange={(e) => setStart(e.target.value)} />
                </label>
                <label className="field">
                  <span>Interview date</span>
                  <input type="date" value={interview} onChange={(e) => setInterview(e.target.value)} />
                </label>
                <label className="field">
                  <span>Hours per day</span>
                  <input type="number" min={0.5} max={12} step={0.5} value={hours} onChange={(e) => setHours(Number(e.target.value))} />
                </label>
              </div>
              <p className={dateError ? "field-error" : "muted"}>
                {dateError ?? `${days} study ${days === 1 ? "day" : "days"} · up to ${days * hours} hours in total`}
              </p>
            </Panel>

            {error && <div className="banner banner-error" role="alert">{error}</div>}

            <div className="actions">
              <StarBorder
                as="button"
                type="submit"
                disabled={!ready}
                theme={scheme}
                color={scheme === "dark" ? "#a5b4ff" : "#3550c8"}
                radius={10}
                duration={5}
                className="cta"
              >
                {sending ? "Starting…" : "Analyse and plan"}
                <span aria-hidden className="cta-arrow">→</span>
              </StarBorder>
              <span className="muted">About 3–5 minutes with the local model.</span>
            </div>
          </div>
        )}
      </form>

      <Features />
      <Numbers />
      <RecentRuns runs={runs} />
      <ClosingCta />
    </div>
  );
}
