# AgentOS

**Private interview prep with local AI agents.** Give AgentOS your resume and a job description. It checks every requirement against your resume, quotes the line that backs each verdict, and turns the gaps into a day-by-day study plan that fits before your interview.

Everything runs on your own computer. The language model runs locally through [Ollama](https://ollama.com), so your resume is never uploaded anywhere.

```
resume + job description  →  requirement check with quoted evidence  →  study plan
```

---

## What you get

For each requirement in the job description, AgentOS gives:

| | |
|---|---|
| **A verdict** | **Met**, **Partial** or **Missing** |
| **Evidence** | The exact resume line the verdict rests on, with its line number. Claims that can't be backed by a real line are rejected. |
| **Who decided** | A keyword match, the local model, or a safety rule, so you know how much to trust it |

Then it builds a **study plan**: must-have gaps first, always within the days and daily hours you set, ending with a review and mock interview. Anything that can't fit is listed, not silently dropped.

You can download the full report as Markdown.

## Features

- **Local and private.** A local model (Qwen 2.5 7B by default) reads the resume, and the web app only listens on `127.0.0.1`. Deleting a run deletes the uploaded file.
- **Evidence for every verdict.** Every "met" or "partial" must quote a line that really exists in the resume. A separate check re-reads the resume to confirm each quote.
- **Specialist agents, not one big prompt.** A planner hands narrow jobs to a profile agent, a planning agent and an evaluation agent (see [How it works](#how-it-works)).
- **Least-privilege file access.** Resumes are read through a read-only [MCP](https://modelcontextprotocol.io) file server scoped to one folder.
- **Resumable.** Progress is saved after every step, so a stopped run picks up where it left off without redoing work.
- **Bounded.** Each step gets two attempts and a run has a hard step limit. Failures are reported, not hidden.
- **Measured.** It ships with an evaluation set and a scorer, so changes can be compared against a no-AI baseline (see [Results](#results)).

## How it works

```
                 ┌──────────────┐
   your goal ──▶ │   Planner    │  breaks the request into tasks with completion checks
                 └──────┬───────┘
        ┌───────────────┼────────────────┐
        ▼               ▼                ▼
 ┌─────────────┐ ┌─────────────┐ ┌──────────────┐
 │   Profile   │ │  Planning   │ │  Evaluation  │
 │ resume check│ │ study plan  │ │ verification │
 └──────┬──────┘ └─────────────┘ └──────────────┘
        │
        ▼
  read-only Filesystem MCP server  (one approved folder)
```

| Step | What happens |
|---|---|
| 1. Plan tasks | The planner writes the task list and what "done" means for each task. |
| 2. Extract requirements | The job description is split into must-have and nice-to-have requirements. |
| 3. Check the resume | The **Profile agent** reads the resume through MCP. A keyword check runs first, and the local model is only asked about requirements the keywords can't settle. It must quote a phrase from the line it cites. Safety rules stop the model from overriding solid keyword evidence. |
| 4. Build the plan | The **Planning agent** schedules the gaps in 30-minute slots by priority, and the model suggests a concrete activity for each. |
| 5. Verify | The **Evaluation agent** re-reads the resume to confirm every quote, checks the plan fits the dates and hours, and decides whether the goal was met. |

The workflow is a [LangGraph](https://github.com/langchain-ai/langgraph) state graph with SQLite checkpoints, which is what makes runs resumable.

## Results

Measured on 15 made-up resume and job description pairs with hand-written labels (`eval/pairs/s01`–`s15`):

| Analyser | Gap recall | Gap precision | Verdict accuracy | Unsafe citations |
|---|---|---|---|---|
| Keyword baseline (no AI) | 0.94 | 0.81 | 0.78 | 0 |
| Model only | 0.67 | 0.78 | 0.67 | 0 |
| **AgentOS (keywords + model)** | **0.94** | **0.85** | **0.81** | **0** |

"Unsafe citations" counts quotes taken from text hidden in a resume to manipulate the model; one test resume contains such an injection.

These are early numbers on a small, synthetic set. The safety rule that lifts accuracy was tuned on the same pairs, so treat them as indicative. Results on real resumes are still being labelled.

## Getting started

### Requirements

- Python 3.11 or newer
- Node.js 20 or newer (to build the web app)
- [Ollama](https://ollama.com/download), plus about 5 GB of disk space for the model

### 1. Get the model

```bash
ollama pull qwen2.5:7b
```

Any Ollama chat model works. Set `LLM_MODEL` in `.env` to use a different one.

### 2. Install

```bash
git clone https://github.com/tshreya05/AgentOS.git
cd AgentOS

python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env

cd web
npm ci
npm run build
cd ..
```

### 3. Run the web app

```bash
python -m agentos.api
```

Open **http://127.0.0.1:8000**. Upload a resume (PDF, Word or text), paste a job description, set your dates and daily hours, and start the run. Don't have a resume handy? Pick one of the made-up samples on the upload step.

On a laptop CPU a run takes a few minutes; with a GPU it is much faster.

### Command line

The same workflow runs without the web app:

```bash
# Analyse a resume folder against a job description
python -m agentos.cli run --folder eval/pairs/s09 --jd eval/pairs/s09/jd.txt --interview 2027-01-15 --hours 2

python -m agentos.cli show <run-id>     # print a saved report
python -m agentos.cli resume <run-id>   # continue an interrupted run
```

The folder should hold one resume (a file named `resume.pdf`, `resume.docx` or `resume.txt` is picked first; files named `jd.*` are skipped). It is the only folder the agent can read. Reports are written to `data/outputs/`.

## Configuration

Settings live in `.env` (copied from `.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` | Where Ollama is running |
| `LLM_MODEL` | `qwen2.5:7b` | Model used by the agents |
| `LLM_TIMEOUT` | `300` | Seconds to wait for one model reply |
| `AGENTOS_APPROVED_DIR` | `./data` | The only folder the file server may read |

Uploads, reports and saved progress all go to `data/`, which git ignores.

## Development

```bash
pytest                    # Python tests
ruff check .              # lint

cd web && npm run dev     # web app with hot reload at http://127.0.0.1:5173 (needs the API running)
```

Run the evaluation yourself:

```bash
python -m agentos.evaluation.run --analyser baseline          # instant, no model
python -m agentos.evaluation.run --analyser hybrid --save     # uses Ollama; slow on CPU
```

`--analyser` is one of `baseline`, `agent` or `hybrid`, and `--save` writes the scores to `eval/results/`. See [eval/LABELLING_GUIDE.md](eval/LABELLING_GUIDE.md) to add or label pairs.

### Project layout

```
agentos/
  agents/        profile (model), hybrid (keywords + model), planning
  baseline/      keyword analyser used as the reference
  mcp/           read-only Filesystem MCP server and client
  parsing/       resume (PDF/DOCX/TXT) and job description parsing
  evaluation/    scorer and evaluation runner
  workflow.py    LangGraph workflow: plan → extract → analyse → plan → verify
  api.py         FastAPI backend for the web app
  cli.py         command-line interface
web/             React + Vite web app
eval/            made-up resume/JD pairs, labels and saved results
tests/           pytest suite
docs/VISION.md   the original long-term plan
```

## Roadmap

AgentOS is an early MVP. The resume → gap analysis → study plan loop works end to end. Next:

- Human-labelled results on real resumes
- **Research agent:** public information about the company and role, from approved sources only
- **Calendar:** propose practice sessions, and create events only after you approve them
- **Gmail:** find interview emails and draft follow-ups, never sent without approval

See [docs/VISION.md](docs/VISION.md) for the full long-term plan.

## Built with

[Ollama](https://ollama.com) · [Qwen 2.5](https://github.com/QwenLM/Qwen2.5) · [LangGraph](https://github.com/langchain-ai/langgraph) · [Model Context Protocol](https://modelcontextprotocol.io) · [FastAPI](https://fastapi.tiangolo.com) · [Pydantic](https://docs.pydantic.dev) · [React](https://react.dev) · [Vite](https://vite.dev) · [React Bits](https://reactbits.dev) · [Motion](https://motion.dev)

## Licence

No licence has been chosen for this project yet, so all rights are reserved by the author for now.

Third-party parts keep their own licences:

- The UI components in `web/src/components/reactbits/` come from [React Bits](https://reactbits.dev) under MIT + Commons Clause. See the [licence file](web/src/components/reactbits/LICENSE.md) in that folder.
- The fonts (Bricolage Grotesque, Geist and Geist Mono) are under the SIL Open Font License.
