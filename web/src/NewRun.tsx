import { useEffect, useRef, useState, type DragEvent, type FormEvent, type ReactNode } from "react";
import { api, isoDate, localDate, type SampleJD } from "./api";
import AgentRelay from "./components/reactbits/AgentRelay";
import Aurora from "./components/reactbits/Aurora";
import BlurText from "./components/reactbits/BlurText";
import ShinyText from "./components/reactbits/ShinyText";
import SpotlightCard from "./components/reactbits/SpotlightCard";
import StarBorder from "./components/reactbits/StarBorder";
import { AGENT_DETAIL, AGENTS, useColorScheme, useReducedMotion } from "./theme";

const ACCEPT = [".pdf", ".docx", ".txt"];
const MAX_MB = 5;

function addDays(d: Date, n: number): Date {
  const out = new Date(d);
  out.setDate(out.getDate() + n);
  return out;
}

function Panel({ n, title, aside, children }: { n: number; title: string; aside?: ReactNode; children: ReactNode }) {
  const scheme = useColorScheme();
  return (
    <SpotlightCard
      theme={scheme}
      className="panel"
      spotlightColor={scheme === "dark" ? "rgba(139, 155, 255, 0.16)" : "rgba(53, 80, 200, 0.08)"}
      spotlightSize={420}
      borderGlow={scheme === "dark" ? 0.6 : 0.35}
      grain={0}
    >
      <div className="card-title-row">
        <h2 className="card-title"><span className="step-num">{n}</span>{title}</h2>
        {aside}
      </div>
      {children}
    </SpotlightCard>
  );
}

function HowItWorks() {
  const reduced = useReducedMotion();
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
    <aside className="how">
      <div className="eyebrow-text">How it works</div>
      <h2 className="how-title">A planner hands the work to three specialists</h2>
      <AgentRelay
        agents={AGENTS}
        value={agent}
        onChange={(id) => { setTouched(true); setAgent(id); }}
        label="Planner"
        width={330}
        className="relay"
      />
      <p className="how-detail" aria-live="polite">{AGENT_DETAIL[agent]}</p>
      <ul className="promises">
        <li><span aria-hidden>●</span>Local model only: nothing is uploaded</li>
        <li><span aria-hidden>●</span>Every verdict quotes a real resume line</li>
        <li><span aria-hidden>●</span>Progress is saved after each step</li>
      </ul>
    </aside>
  );
}

export default function NewRun({ onCreated }: { onCreated: (id: string) => void }) {
  const scheme = useColorScheme();
  const today = new Date();
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [jd, setJd] = useState("");
  const [samples, setSamples] = useState<SampleJD[]>([]);
  const [start, setStart] = useState(isoDate(today));
  const [interview, setInterview] = useState(isoDate(addDays(today, 10)));
  const [hours, setHours] = useState(2);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.sampleJds().then(setSamples).catch(() => setSamples([]));
  }, []);

  const pick = (f: File | undefined | null) => {
    setError(null);
    if (!f) return;
    const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPT.includes(ext)) return setError("Choose a PDF, Word (.docx) or text file.");
    if (f.size > MAX_MB * 1024 * 1024) return setError(`The resume is larger than ${MAX_MB} MB.`);
    setFile(f);
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    pick(e.dataTransfer.files[0]);
  };

  const days = Math.round((localDate(interview).getTime() - localDate(start).getTime()) / 86_400_000);
  const dateError = days < 1 ? "The interview must be after the first study day." : days > 180 ? "Pick an interview within 6 months." : null;
  const ready = Boolean(file && jd.trim() && !dateError && hours >= 0.5 && hours <= 12 && !sending);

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
        <p className="hero-lede">
          Compare a resume with a job description, see every gap with the resume line behind it, and get a
          day-by-day study plan that fits before the interview.
        </p>
      </header>

      <div className="home-grid">
        <form className="home-form" onSubmit={submit}>
          <Panel n={1} title="Resume">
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
                  <span className="muted">PDF, Word or text · up to {MAX_MB} MB</span>
                </>
              )}
            </div>
          </Panel>

          <Panel
            n={2}
            title="Job description"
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
              className="jd"
              value={jd}
              onChange={(e) => setJd(e.target.value)}
              placeholder="Paste the job description, including the requirements list."
              rows={9}
              aria-label="Job description"
            />
          </Panel>

          <Panel n={3} title="Time available">
            <div className="fields">
              <label className="field">
                <span>First study day</span>
                <input type="date" value={start} onChange={(e) => setStart(e.target.value)} />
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
        </form>

        <HowItWorks />
      </div>
    </div>
  );
}
