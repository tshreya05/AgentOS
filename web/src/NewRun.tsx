import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { api, isoDate, localDate, type SampleJD } from "./api";

const ACCEPT = [".pdf", ".docx", ".txt"];
const MAX_MB = 5;

function addDays(d: Date, n: number): Date {
  const out = new Date(d);
  out.setDate(out.getDate() + n);
  return out;
}

export default function NewRun({ onCreated }: { onCreated: (id: string) => void }) {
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
  const ready = file && jd.trim() && !dateError && hours >= 0.5 && hours <= 12 && !sending;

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
    <form className="page narrow" onSubmit={submit}>
      <header className="page-head">
        <h1>New analysis</h1>
        <p className="lede">
          Compare a resume with a job description, see each gap with the resume line behind it, and get a study plan
          that fits before the interview.
        </p>
      </header>

      <section className="card">
        <h2 className="card-title"><span className="step-num">1</span>Resume</h2>
        <div
          className={`dropzone${dragging ? " dragging" : ""}${file ? " has-file" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          onClick={() => input.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        >
          <input
            ref={input}
            type="file"
            accept={ACCEPT.join(",")}
            hidden
            onChange={(e) => pick(e.target.files?.[0])}
          />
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
      </section>

      <section className="card">
        <div className="card-title-row">
          <h2 className="card-title"><span className="step-num">2</span>Job description</h2>
          {samples.length > 0 && (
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
              {samples.map((s) => (
                <option key={s.name} value={s.name}>{s.name}</option>
              ))}
            </select>
          )}
        </div>
        <textarea
          className="jd"
          value={jd}
          onChange={(e) => setJd(e.target.value)}
          placeholder="Paste the job description, including the requirements list."
          rows={10}
        />
      </section>

      <section className="card">
        <h2 className="card-title"><span className="step-num">3</span>Time available</h2>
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
            <input
              type="number"
              min={0.5}
              max={12}
              step={0.5}
              value={hours}
              onChange={(e) => setHours(Number(e.target.value))}
            />
          </label>
        </div>
        <p className={dateError ? "field-error" : "muted"}>
          {dateError ?? `${days} study ${days === 1 ? "day" : "days"} · up to ${days * hours} hours in total`}
        </p>
      </section>

      {error && <div className="banner banner-error" role="alert">{error}</div>}

      <div className="actions">
        <button className="btn btn-primary btn-lg" type="submit" disabled={!ready}>
          {sending ? "Starting…" : "Analyse and plan"}
        </button>
        <span className="muted">Takes about 3–5 minutes with the local model.</span>
      </div>
    </form>
  );
}
