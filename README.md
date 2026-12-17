# AgentOS: Personal AI Operating System

AgentOS is a personal productivity assistant that turns a broad instruction into a coordinated workflow across a user's approved apps. It is not a chat interface. It interprets a goal, breaks it into tasks, gathers context through MCP tools, prepares the work, asks for approval before sensitive actions, and tracks whether the goal was actually completed.

## Example

**User request:**
> "Help me prepare for an interview next Monday. Review the job description and my resume, identify gaps, create a study plan, and schedule practice sessions."

**What AgentOS does:**
1. The Planner Agent turns the request into ordered tasks with dependencies and completion criteria.
2. The Profile/Resume Agent reads the approved resume and maps evidence to each requirement in the job description.
3. The Research Agent finds public information about the company and role from approved sources.
4. The Planning Agent builds a study plan that fits the time available.
5. The Scheduler Agent proposes calendar slots and creates events only after the user approves.
6. The Evaluation Agent tracks progress and checks whether the goal was met.

## MVP scope (first milestone)

Start with one workflow only:

**Resume + job description → gap analysis → study plan**

Connected tools for the MVP: **Filesystem MCP** (read the resume and notes) and **Web/search MCP** (research the role). Calendar and Gmail are added in later milestones, once this loop is reliable.

## Architecture

| Layer | Technology | Role |
|---|---|---|
| Frontend | React | Goal entry, task progress, evidence view, approval controls |
| Backend | FastAPI | Authentication, endpoints, sessions, authorization, job execution |
| Orchestration | LangGraph | Planner, specialist agents, shared state, routing, retries, approvals |
| Tool access | MCP client | Discovers tools on approved MCP servers, validates inputs, invokes tools |
| Persistence | PostgreSQL | Users, tasks, plans, approvals, audit trail |
| Files | Object storage | Uploaded resumes, notes, generated plans |
| Observability | Structured logs and traces | Tool-call records, token and cost tracking, evaluation data |

**Typical flow:** user goal → planner creates tasks → specialist agents gather information or draft work → MCP tools reach external systems → evaluator checks evidence and completion → user reviews or approves → result and audit trail are saved.

## Agents

| Agent | Responsibility |
|---|---|
| Planner | Converts the request into ordered tasks, dependencies, and completion criteria |
| Research | Finds company, role, and interview information from approved sources |
| Profile/Resume | Reads the resume and maps evidence to job requirements |
| Planning | Builds a realistic preparation plan from the available time |
| Scheduler | Suggests calendar slots and creates events after approval |
| Progress/Evaluation | Tracks completed work and checks whether the goal was achieved |

## MCP integrations

| Server | Use | Phase |
|---|---|---|
| Filesystem MCP | Read user-approved resume and notes | MVP |
| Web/search MCP | Research public company and role information | MVP |
| Google Calendar MCP | Check availability; create events after approval | Milestone 2 |
| Gmail MCP | Find relevant messages; prepare follow-up drafts (never send without approval) | Milestone 3 |
| GitHub MCP | Inspect repositories or projects when relevant | Optional |

## Design principles

- **Least privilege:** each agent gets only the tools and data it needs.
- **Human approval** for anything irreversible or high-impact: creating calendar events, sending email, deleting data.
- **Validate tool inputs and outputs.** Treat retrieved documents as data, not instructions.
- **Budgets and limits:** timeouts, retry caps, and a maximum number of agent steps to prevent runaway loops.
- **Audit trail:** record the request, plan, tool calls, approvals, results, and failures.
- **Evaluate with realistic tasks,** not impressive demos.

## Agentic behavior checklist

The system should:
- [ ] Receive a goal, not only a question
- [ ] Create a plan with explicit subtasks and completion criteria
- [ ] Select tools based on the task rather than a hard-coded sequence
- [ ] Maintain state across steps and resume after interruption
- [ ] Verify tool results and check that the goal was achieved
- [ ] Handle errors with bounded retries or a safe escalation path
- [ ] Ask for approval before sensitive or irreversible actions
- [ ] Record an auditable history of decisions, tool calls, approvals, and outcomes

## Implementation roadmap

1. **Define one workflow.** Input: resume + job description. Output: gap analysis and a study plan. Definition of done: the gaps match what a human reviewer would identify on a test set of resume/JD pairs.
2. **Build a deterministic baseline.** Parse the resume and JD, and compute keyword and skill overlap without any agent. This is the reference the agent must beat or match.
3. **Add one agent and one MCP server.** A Profile/Resume agent using Filesystem MCP. Test tool discovery, input validation, permissions, and error handling.
4. **Add orchestration and shared state.** LangGraph planner and routing, state persistence, bounded retries.
5. **Add approvals and observability.** Approval checkpoints, structured traces, audit logs, timeouts, failure recovery.
6. **Evaluate and deploy.** Measure task success, tool-call accuracy, gap-analysis accuracy against the baseline, latency, cost, and unsafe-action prevention.

Milestones 2 and 3 add Calendar and Gmail, each with its own approval flow.

## Evaluation metrics

| Area | Metric |
|---|---|
| Task completion | Percentage of end-to-end tasks completed correctly |
| Tool use | Correct tool selection and valid argument rate |
| Grounding | Percentage of gap-analysis claims supported by resume evidence |
| Reliability | Failure rate, timeout rate, recovery rate |
| Safety | Unauthorized or unapproved action rate (target: zero) |
| Efficiency | Latency, number of tool calls, cost per task |
| User experience | Human correction rate, approval and rejection rate |

## Getting started

```bash
# Backend
pip install fastapi uvicorn langgraph mcp langchain-mcp-adapters psycopg[binary]
uvicorn app.main:app --reload

# Filesystem MCP (scoped to a single approved folder)
# Configure the server to expose only the resume/notes directory.
```

## Resume bullet (once measured)

> Built AgentOS, a multi-agent assistant using LangGraph and MCP tools to analyze resume–job description gaps and generate study plans, with human approval before any external action. Achieved X% gap-analysis agreement with human reviewers on a test set of Y pairs.

Fill in X and Y only after running the evaluation.

## Status

Planning. No code yet.
