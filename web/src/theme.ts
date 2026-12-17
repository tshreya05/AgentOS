import { useEffect, useState } from "react";

export type Scheme = "dark" | "light";

const query = () => window.matchMedia("(prefers-color-scheme: dark)");

/** Follows the system light/dark setting, for components that take a theme prop. */
export function useColorScheme(): Scheme {
  const [scheme, setScheme] = useState<Scheme>(() => (query().matches ? "dark" : "light"));
  useEffect(() => {
    const mq = query();
    const on = () => setScheme(mq.matches ? "dark" : "light");
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return scheme;
}

/** Window width, for components that take a fixed pixel width. */
export function useViewportWidth(): number {
  const [w, setW] = useState(() => window.innerWidth);
  useEffect(() => {
    const on = () => setW(window.innerWidth);
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  return w;
}

export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(
    () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => setReduced(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return reduced;
}

/** The four specialists, shown in the Agent Relay diagram. */
export const AGENTS = [
  { id: "profile", name: "Profile", task: "Resume check", color: "#7c8cff" },
  { id: "planning", name: "Planning", task: "Study plan", color: "#38c6a8" },
  { id: "evaluation", name: "Evaluation", task: "Verification", color: "#f0a45c" },
  { id: "research", name: "Research", task: "Needs your OK", color: "#c084fc", disabled: true },
];

export const AGENT_DETAIL: Record<string, string> = {
  profile:
    "Reads the resume through a read-only file server, runs a keyword check, then asks the local model only about the doubtful requirements. Every verdict must quote a real resume line.",
  planning:
    "Turns the gaps into a day-by-day plan that always fits before the interview and within your daily hours. Must-haves first; anything that cannot fit is reported.",
  evaluation:
    "Re-reads the resume to confirm every quote really is there, and checks the plan covers every must-have gap in time.",
  research:
    "Would look up the company and role on the web. Not built yet: nothing leaves this computer until you allow it.",
};

/** Which agent is at work in each workflow step. */
export const STEP_AGENT: Record<string, string> = {
  analyse_resume: "profile",
  build_plan: "planning",
  evaluate: "evaluation",
};
