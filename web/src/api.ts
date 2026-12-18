export type RunStatus = "queued" | "running" | "done" | "failed" | "interrupted";
export type Verdict = "met" | "partial" | "missing";

export interface Step { name: string; state: "done" | "running" | "pending" }

export interface RunSummary {
  id: string;
  created: string;
  resume_name: string;
  interview: string;
  hours_per_day: number;
  start: string;
  jd_title: string;
  status: RunStatus;
  steps: Step[];
  error: string | null;
  goal_met: boolean | null;
}

export interface Requirement { id: string; text: string; skill: string; priority: "must" | "nice" }
export interface Evidence { resume_line: number; quote: string }
export interface Gap { requirement_id: string; status: Verdict; evidence: Evidence[]; note: string }
export interface GapAnalysis { pair_id: string; requirements: Requirement[]; gaps: Gap[] }
export type SessionKind = "learn" | "strengthen" | "revise" | "story" | "quiz" | "project" | "review";
export interface StudyLink { title: string; url: string; kind: "docs" | "course" | "search" }
export interface SessionStep { label: string; minutes: number; text: string }
export interface StudyItem {
  day: string;
  requirement_id: string;
  activity: string;
  hours: number;
  // Added with the study-session planner; older runs leave these out.
  id?: string;
  kind?: SessionKind;
  topic?: string;
  steps?: SessionStep[];
  done_when?: string;
  questions?: string[];
  resource?: string;
  links?: StudyLink[];
}
export interface StudyPlan { goal: string; deadline: string; hours_per_day: number; items: StudyItem[] }
export interface Check { ok: boolean; detail: string }
export interface Evaluation {
  goal_met: boolean;
  T1?: Check;
  T2?: Check;
  T3?: Check;
  escalation?: string;
  summary?: { met: number; partial: number; missing: number; planned_hours: number };
}
export interface LogEntry { step: string; attempt: number; ok: boolean; seconds: number; error?: string }
export interface PlanNotes {
  unscheduled?: string[];
  dropped_nice?: string[];
  warnings?: string[];
  activity_source?: string;
  decided_by?: Record<string, string>;
  rejected_claims?: string[];
}

export interface RunDetail extends RunSummary {
  jd_text: string;
  gap_analysis: GapAnalysis | null;
  study_plan: StudyPlan | null;
  plan_notes: PlanNotes;
  evaluation: Evaluation | null;
  log: LogEntry[];
}

export interface SampleJD { name: string; text: string }
export interface SampleSummary { id: string; title: string }
export interface Sample extends SampleSummary { resume_name: string; resume_text: string; jd_text: string }

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* not JSON */
    }
    throw new Error(message);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export type LabelStatus = Verdict | "TODO";
export interface LabelGap { requirement_id: string; status: LabelStatus; evidence: Evidence[]; note: string }
export interface LabelPairSummary { id: string; title: string; done: number; total: number; final: boolean }
export interface LabelPair extends LabelPairSummary {
  jd_text: string;
  resume_lines: string[];
  requirements: Requirement[];
  gaps: LabelGap[];
}
export interface LabelSaveResult { done: number; total: number; final: boolean; needs_line: string[] }

export const api = {
  runs: () => call<RunSummary[]>("/api/runs"),
  run: (id: string) => call<RunDetail>(`/api/runs/${id}`),
  sampleJds: () => call<SampleJD[]>("/api/sample-jds"),
  samples: () => call<SampleSummary[]>("/api/samples"),
  sample: (id: string) => call<Sample>(`/api/samples/${id}`),
  create: (form: FormData) => call<{ id: string }>("/api/runs", { method: "POST", body: form }),
  resume: (id: string) => call<{ id: string }>(`/api/runs/${id}/resume`, { method: "POST" }),
  remove: (id: string) => call<void>(`/api/runs/${id}`, { method: "DELETE" }),
  reportUrl: (id: string) => `/api/runs/${id}/report.md`,
  labelPairs: () => call<LabelPairSummary[]>("/api/labels"),
  labelPair: (id: string) => call<LabelPair>(`/api/labels/${id}`),
  saveLabels: (id: string, gaps: LabelGap[]) =>
    call<LabelSaveResult>(`/api/labels/${id}`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ gaps }),
    }),
};

/** Parse "YYYY-MM-DD" as a local date (not UTC midnight). */
export function localDate(iso: string): Date {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function isoDate(d: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export const fmtDay = (iso: string) =>
  localDate(iso).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });

export const fmtHours = (h: number) => `${Number.isInteger(h) ? h : h.toFixed(1)}h`;

/** Requirements split from "A and b" keep the lowercase start; show them capitalised. */
export const cap = (s: string | undefined) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "");
