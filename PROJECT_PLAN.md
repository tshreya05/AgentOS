# AgentOS: Project Plan and Timeline

Source: the original plan, now in `docs/VISION.md` (AgentOS: Personal AI Operating System). Status at planning: no code yet.
Plan date: 2026-12-17. Start: **Thu 2026-12-17 (today)**. Weeks run Thursday to Wednesday.

> Holiday note: dates assume no time off. If you take the Christmas–New Year week off, shift every date below by one week.

---

## 1. What we are building (in one paragraph)

A goal-driven assistant, not a chatbot. The first release (MVP) does one thing well:
**resume + job description → evidence-backed gap analysis → time-boxed study plan.**
It reads files through a scoped Filesystem MCP server, researches the role through a web/search MCP server,
coordinates specialist agents with LangGraph, asks for approval before sensitive actions, and records an audit trail.
Calendar (Milestone 2) and Gmail (Milestone 3) come only after the MVP loop is measured and reliable.

## 2. Assumptions behind the estimates

| Assumption | If it changes |
|---|---|
| 1 developer, full-time (~35 focused hrs/week) | Part-time (~15 hrs/week): durations grow ~2.3x (see §6) |
| Comfortable with Python + React; new to LangGraph/MCP | Already experienced with LangGraph: save ~1 week |
| One local LLM via Ollama (`qwen2.5:7b`); no cloud API, resumes stay on this machine | A bigger model needs more RAM/GPU; supporting several providers adds ~1 week |
| Personal / small-team use, not public SaaS | Public launch adds security review, billing, Google OAuth app verification |
| A second person can review ~20 resume/JD pairs for the eval set | Without a reviewer, the "definition of done" cannot be measured |

## 3. Gaps in the original plan that this plan fills

1. **Definition of done is not measurable.** "Gaps match what a human reviewer would identify" needs numbers.
   Proposed MVP targets on a 20-pair test set: gap **recall ≥ 0.75**, **precision ≥ 0.80**, **grounding ≥ 95%**
   (every gap claim cites a resume line or "not found"), **zero** unapproved actions, **p95 latency < 3 min** on this laptop (no API cost: the model runs locally).
2. **The roadmap skips the product layer.** FastAPI endpoints and the React UI are in the architecture but not in the 6 steps. Added as Phase 5.
3. **The eval set is on the critical path but unplanned.** Collecting and labelling pairs takes real time; it starts in week 1.
4. **The MVP infrastructure is heavier than needed.** Use SQLite + local disk for Phases 1–4; move to PostgreSQL + object storage in Phase 5 (LangGraph's Postgres checkpointer makes this a small switch).
5. **Planner vs. one workflow.** With a single workflow, the Planner should produce a *task list with completion criteria*, but routing can stay mostly fixed. Real dynamic tool selection is proven in Milestone 2 when Calendar arrives.
6. **Getting started** lacks an LLM SDK, resume parsing libraries, and a test framework. Add: `ollama` (local model client), `pypdf`/`pdfplumber`, `python-docx`, `pydantic`, `pytest`, an MCP filesystem server, and a tracing tool (Langfuse or OpenTelemetry).

## 4. Phased plan

Each phase ends with an **exit gate**: do not start the next phase until it passes.

### Phase 0: Foundations and eval set (Week 1)
- Repo, Python project layout, linting, `pytest`, CI on push, `.env` handling for API keys.
- Collect **20 resume/JD pairs** (anonymised or synthetic; mix of roles, seniority, PDF and DOCX).
- Write a labelling guide; human reviewer labels the true gaps for each pair (requirement → met / partial / missing + evidence).
- Fix the pydantic schemas: `Requirement`, `Evidence`, `Gap`, `StudyPlan`, `Task`.

**Exit gate:** 20 labelled pairs in `eval/`, schemas committed, CI green.

### Phase 1: Deterministic baseline (Week 2)
- Resume parsing (PDF/DOCX → sections, bullets, line ids).
- JD parsing (requirements, must-have vs nice-to-have).
- Skill normalisation with a curated synonym list (e.g. "k8s" = "Kubernetes").
- Keyword/skill overlap → gap list. No LLM.
- Eval harness: runs any gap-analyser on the 20 pairs and prints recall, precision, grounding.

**Exit gate:** baseline scores recorded. This is the number the agent must beat.

### Phase 2: One agent + Filesystem MCP (Week 3)
- Filesystem MCP server scoped to a single approved folder (read-only).
- MCP client wrapper: tool discovery, input validation, path allow-list, timeouts, error mapping.
- Profile/Resume agent: reads resume via MCP, maps evidence to each requirement, structured output with citations.
- Prompt-injection guard: resume/JD text is passed as data; test with a resume containing hidden instructions.

**Exit gate:** agent beats the baseline on recall without losing precision; injection test passes; out-of-scope file access is refused.

### Phase 3: Orchestration and shared state (Weeks 4–5)
- LangGraph graph: Planner → Profile → Research → Planning → Evaluation.
- Planner outputs ordered tasks, dependencies, completion criteria.
- Research agent with web/search MCP (company + role info, sources recorded, approved domains only).
- Planning agent: study plan sized to the time available (days until interview × hours/day).
- Evaluation agent: checks every gap claim has evidence and every task met its completion criterion.
- Checkpointing (SQLite) so a run can resume after a crash; bounded retries; max-step cap; per-tool timeouts.

**Exit gate:** end-to-end run from CLI on all 20 pairs; kill-and-resume test passes; no runaway loops.

### Phase 4: Approvals and observability (Week 6)
- Approval checkpoints using LangGraph interrupts (pause → user approves/rejects/edits → resume).
- Audit log: request, plan, each tool call (args, result summary, duration), approvals, outcome, failures.
- Tracing + token and cost tracking per run.
- Failure recovery paths: tool down, search empty, unparseable resume → safe message, not a crash.

**Exit gate:** every run produces a complete audit record; a forced tool failure ends in a safe escalation.

### Phase 5: Backend + frontend (Weeks 7–8)
- FastAPI: auth (single-user or simple JWT), upload resume/JD, start run, stream progress (SSE), approve/reject, fetch results and audit.
- Background job execution (FastAPI worker or a simple queue such as `arq`/RQ).
- Switch to PostgreSQL (users, runs, tasks, approvals, audit) and object storage for files.
- React UI: goal entry, live task progress, evidence view (gap → resume line), approval controls, study-plan view, export (Markdown/PDF).

**Exit gate:** a non-developer can complete the whole flow in the browser without help.

### Phase 6: Evaluation, hardening, deployment (Weeks 9–10)
- Full eval run: task completion, tool-call accuracy, gap accuracy vs. baseline, grounding, latency, cost, unsafe-action rate.
- Red-team set: injected instructions in resume/JD/web pages, oversized files, wrong file types.
- Fix the top failure modes; re-run eval.
- Docker Compose; deploy to a single VM or a PaaS; secrets management; backups for Postgres.
- Write up results; add the measured results to the README.

**Exit gate:** MVP targets in §3.1 met, deployed, results documented.

### Buffer (Week 11)
Reserved for slippage. Typical sources: resume parsing edge cases, LLM output inconsistency, LangGraph learning curve.

### Milestone 2: Google Calendar (Weeks 12–13)
- Google OAuth (testing mode is enough for personal use), Calendar MCP server.
- Scheduler agent: read free/busy, propose practice slots from the study plan, **create events only after approval**.
- Planner now selects tools by task (calendar steps appear only when a schedule is requested).
- Eval: slot proposals respect existing events and working hours; zero events created without approval.

### Milestone 3: Gmail (Weeks 14–16)
- Gmail MCP (read + draft only; sending is a separate, explicitly approved action).
- Find recruiter/interview emails; extract dates and details; prepare follow-up drafts.
- Extra security work: Gmail scopes are "restricted"; personal use stays in OAuth testing mode; public use needs Google verification (can take weeks; not included here).
- Eval: draft quality review; zero sends without approval; injection tests via email content.

## 5. Timeline (full-time, start 2026-12-17)

| Weeks | Dates | Phase | Key deliverable |
|---|---|---|---|
| 1 | Dec 17 – Dec 23 | 0. Foundations | 20 labelled pairs, schemas, CI |
| 2 | Dec 24 – Dec 30 | 1. Baseline | Non-LLM gap analyser + eval harness |
| 3 | Dec 31 – Jan 6 | 2. First agent | Profile agent via Filesystem MCP |
| 4–5 | Jan 7 – Jan 20 | 3. Orchestration | LangGraph multi-agent run, resumable |
| 6 | Jan 21 – Jan 27 | 4. Approvals + observability | Interrupts, audit log, traces, cost |
| 7–8 | Jan 28 – Feb 10 | 5. Backend + UI | Working web app |
| 9–10 | Feb 11 – Feb 24 | 6. Eval + deploy | Measured, deployed MVP |
| 11 | Feb 25 – Mar 3 | Buffer | **MVP ready: Wed 2027-03-03** |
| 12–13 | Mar 4 – Mar 17 | Milestone 2 | Calendar scheduling with approval |
| 14–16 | Mar 18 – Apr 7 | Milestone 3 | Gmail drafts with approval |

**Summary:** MVP in **~11 weeks** (3 Mar 2027). Full scope incl. Calendar and Gmail in **~16 weeks** (7 Apr 2027).

```
Phase            Dec   Jan          Feb          Mar          Apr
0 Foundations    █
1 Baseline        █
2 First agent      █
3 Orchestration     ██
4 Approvals           █
5 Backend+UI           ██
6 Eval+deploy             ██
Buffer                      █
M2 Calendar                  ██
M3 Gmail                       ███
```

## 6. If working part-time

| Pace | MVP ready | Full scope (M2 + M3) |
|---|---|---|
| Full-time (~35 h/wk) | ~11 weeks → 3 Mar 2027 | ~16 weeks → 7 Apr 2027 |
| Part-time (~15 h/wk) | ~26 weeks → mid-Jun 2027 | ~37 weeks → early Sep 2027 |
| Weekends only (~8 h/wk) | ~48 weeks → mid-Nov 2027 | Not recommended; cut M3 |

Fastest credible path if time is tight: skip Phase 5's React UI and ship the MVP as a CLI + simple Streamlit page (saves ~1.5 weeks).

## 7. Effort by phase (full-time hours, approximate)

| Phase | Hours | Share |
|---|---|---|
| 0 Foundations + eval set | 35 | 9% |
| 1 Baseline | 35 | 9% |
| 2 First agent + MCP | 35 | 9% |
| 3 Orchestration | 70 | 18% |
| 4 Approvals + observability | 35 | 9% |
| 5 Backend + UI | 70 | 18% |
| 6 Eval + deploy | 70 | 18% |
| Buffer | 35 | 9% |
| **MVP total** | **~385** | |
| Milestone 2 | 70 | |
| Milestone 3 | 105 | |
| **Grand total** | **~560** | |

## 8. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Eval set late or poorly labelled | High | High | Start in week 1; labelling guide; 2 reviewers on 5 pairs to check agreement |
| Resume parsing fails on complex PDFs (columns, tables) | High | Medium | Test set includes hard layouts; fall back to LLM extraction with line ids |
| Agent does not beat the baseline | Medium | High | Find out in week 3, not week 10; hybrid (baseline + LLM) is acceptable |
| LangGraph / MCP learning curve | Medium | Medium | Phase 2 is one agent only; buffer week |
| Web research is noisy, slow, or costly | Medium | Medium | Approved-domain list, result caps, caching, research is optional for the gap analysis |
| Prompt injection via resume, JD, web pages, or email | Medium | High | Data-not-instructions prompting, least-privilege tools, approvals, red-team set in eval |
| LLM cost or latency drift | Medium | Low | Per-run budget cap, smaller model for simple steps, tracked from Phase 4 |
| Scope creep (adding Calendar early, more workflows) | High | High | Exit gates; no Milestone 2 work before MVP gate passes |
| Google OAuth verification for public Gmail use | Low (personal) / High (public) | High | Stay in testing mode for personal use |

## 9. Week-1 checklist (start here)

- [x] Create repo and project skeleton (`agentos/`, `agentos/agents/`, `agentos/mcp/`, `eval/`, `tests/`, `web/`) — 2026-12-17
- [x] Choose LLM provider and model: local Ollama, `qwen2.5:7b` (`.env`) — 2026-12-17
- [ ] Gather 20 resume/JD pairs; strip personal data
- [x] Write the labelling guide (`eval/LABELLING_GUIDE.md`) — 2026-12-17
- [ ] Get labels from a reviewer; second reviewer on p01–p05
- [x] Define pydantic schemas for requirements, evidence, gaps, plan, tasks (`agentos/schemas.py`) — 2026-12-17
- [x] Set up `pytest` + `ruff` — 2026-12-17
- [ ] Add CI once the repo has a remote (GitHub Actions: ruff + pytest)
- [ ] Agree the numeric MVP targets in §3.1

## 10. Progress log

### 2026-12-17: Phase 1 baseline built early (Week 2 work)
- Resume parser (txt, PDF, DOCX → numbered, section-tagged lines): `agentos/parsing/resume.py`
- JD parser (bullets → requirements, must/nice, split on "and"/";" never "or"): `agentos/parsing/jd.py`
- No-AI baseline (skill list + aliases, related tools, dated years): `agentos/baseline/`
- Scoring harness: `python -m agentos.evaluation.run [--save]`; results in `eval/results/`

Baseline on 15 synthetic pairs (141 requirements), `eval/results/baseline-20261217.json`:

| Gap recall | Gap precision | Status accuracy | Grounding | Extraction recall | Extraction precision | Unsafe citations |
|---|---|---|---|---|---|---|
| 0.94 | 0.80 | 0.77 | 1.00 | 0.96 | 1.00 | 0 |

**Finding:** keyword matching already meets the §3.1 MVP gap targets on this set. The synthetic
pairs are probably too easy: resumes, skill list and draft labels all came from the same AI,
so their wording lines up. Consequences:
1. The agent's target becomes **beat the baseline**, mainly on status accuracy (0.77) and on
   partial verdicts, where the baseline is weakest (13 of 26 correct).
2. The 4 real pairs (r01–r04) and the independent human label review matter more than planned;
   report real and synthetic scores separately.

### 2026-12-17: Phase 2 on local Ollama (qwen2.5:7b)
- Read-only Filesystem MCP server and client (`agentos/mcp/`), audit log of every tool call.
- **Agent v1** (`agentos/agents/profile.py`, all requirements in one model call): below the
  baseline. Recall 0.67, precision 0.78, accuracy 0.67; said "met" too easily; `s09` hung.
- **Agent v2, combined** (`agentos/agents/hybrid.py`): keyword baseline first; the model judges
  only requirements the baseline did not mark met, one at a time, and must quote a phrase from
  the line it cites. Reply length capped (fixes the hang). Guards: years cap, keyword partial
  cannot be erased, injected lines never citable, failed calls keep the keyword verdict.

| Analyser (15 synthetic pairs) | Gap recall | Gap precision | Accuracy | Unsafe | Time |
|---|---|---|---|---|---|
| Baseline (no AI) | 0.95 | 0.81 | 0.78 | 0 | < 1 s |
| Agent v1 | 0.67 | 0.78 | 0.67 | 0 | 41 min |
| Combined, first run | 0.95 | 0.85 | 0.73 | 0 | 28 min |
| Combined + keep-partial rule (confirmed by a full re-run) | 0.94 | 0.85 | 0.81 | 0 | 19 min |

Caveat: the keep-partial rule came from looking at errors on this same set, so the 0.81 is
optimistic. The 4 real pairs (r01–r04), once a person has labelled them, are the honest test.

### 2026-12-17: Phase 3 started — workflow and study plan
- **Study-plan agent** (`agentos/agents/planning.py`): scheduling is deterministic (must-have
  missing → must-have partial → nice-to-have), always within the deadline and daily hours;
  short time scales hours down, drops nice-to-haves first, and reports any must-have gap that
  cannot fit. The model only writes one activity per gap (one call, template fallback).
- **LangGraph workflow** (`agentos/workflow.py`): plan tasks → extract requirements → analyse
  resume (MCP + combined agent) → build plan → evaluate. SQLite checkpoint after each step, so a
  killed run resumes without redoing finished steps; 2 attempts per step then escalate; step
  limit 25; audit log per attempt. Evaluation re-reads the resume to verify every citation.
- **Command** (`python -m agentos.cli run|resume|show`): writes a Markdown report to
  `data/outputs/` (git-ignored).
- First real run (r03, 10 requirements, 10 days × 2h): goal met in 3½ minutes.
- Known weakness: a citation can be real yet weak (e.g. "Git" met from a project title that
  mentions GitHub). Checks prove quotes exist, not that they prove the point; real labels needed.

### 2026-12-17: Phase 3 — local web app
- **API** (`agentos/api.py`, FastAPI on 127.0.0.1:8000 only): upload resume + paste JD → run
  in a single background worker (one at a time; the local model uses the whole CPU). Each
  resume is stored alone in `data/runs/<id>/resume/`, the only folder the agent may read.
  Upload checks: PDF/DOCX/TXT, ≤ 5 MB, browser filename never used as a path, run ids
  validated. Stopped runs resume from the page; Delete removes the resume, report and saved
  progress. 16 API tests.
- **Web page** (`web/`, React + Vite): new-run form (drag-and-drop resume, sample JDs, dates,
  hours), live step-by-step progress, summary, requirements table with the resume line behind
  each verdict and who decided it, day-by-day study plan, checks and activity log, report
  download. Light and dark themes; no external fonts or calls.
- Start: `cd web; npm run build` once, then `python -m agentos.api` → http://127.0.0.1:8000.
- PostgreSQL deferred: SQLite checkpoints + run folders are enough for one local user.
