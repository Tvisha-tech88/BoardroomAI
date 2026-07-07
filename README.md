<div align="center">

# BOARDROOM AI

### *"Before you build, face the board."*

An AI executive boardroom that pressure-tests your startup or product idea —
six specialist executives argue it out, the CEO synthesizes a verdict.

[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Google ADK](https://img.shields.io/badge/agents-Google%20ADK-4285F4?logo=google&logoColor=white)](https://google.github.io/adk-docs/)
[![Gemini](https://img.shields.io/badge/model-Gemini-8E75B2?logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

</div>

---

## What it is

You describe a startup or product idea. **BoardroomAI** convenes a panel of
six AI executives — CTO, CFO, CMO, CPO, Legal, and Risk — each independently
evaluates it from their own lane, the CEO catches contradictions between
their reports and mediates a revision round, and then synthesizes everything
into one clear verdict: **FUND**, **PILOT**, or **PASS** — with the reasoning,
risks, and action plan behind it.

Built for the **Kaggle AI Agents capstone**, on **Google ADK + Gemini**, with
a cinematic **Streamlit** front end.

## Table of contents

- [How it works](#how-it-works)
- [Features](#features)
- [Quickstart](#quickstart)
- [Configuration](#configuration)
- [Usage](#usage)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Design invariants](#design-invariants)
- [Roadmap](#roadmap)
- [License](#license)

## How it works

The board runs as a five-phase pipeline, orchestrated by a custom ADK
`BaseAgent` (`PlannerAgent`) rather than a static pipeline, because *which*
executives get called is itself a per-idea decision:

```mermaid
flowchart TD
    A[Idea Submission] --> B[Idea Validator<br/>enrich & surface ambiguities]
    B --> C[Board Router<br/>decide category + required executives]
    C --> D{Executive Panel<br/>dispatched concurrently, isolated}
    D --> E1[CTO]
    D --> E2[CFO]
    D --> E3[CMO]
    D --> E4[CPO]
    D --> E5[Legal]
    D --> E6[Risk]
    E1 & E2 & E3 & E4 & E5 & E6 --> F[CEO Discussion Round<br/>catches contradictions, mediates revisions]
    F --> G[CEO Synthesis<br/>BoardRecommendation]
    G --> H([FUND / PILOT / PASS])
```

1. **Idea Validator** — enriches the raw submission, surfaces missing
   information as open ambiguities.
2. **Board Router** — decides the startup's category and exactly which
   executives are relevant. It never evaluates the idea itself.
3. **Executive Panel** — the required executives run **concurrently and in
   isolation** (hub-and-spoke: no executive ever sees another's report at
   this stage). Each returns a structured `ExecutiveReport`.
4. **CEO Discussion** — the CEO compares every report; if two executives
   contradict each other, it mediates a targeted revision round instead of
   silently synthesizing around the conflict.
5. **CEO Synthesis** — produces the final `BoardRecommendation`: verdict,
   confidence, board vote, key risks, critical assumptions, and an action
   plan.

## Features

- 🧑‍💼 **Six specialist executives** — CTO, CFO, CMO, CPO, Legal, Risk —
  each with its own prompt, own lane, own structured `ExecutiveReport`.
- 🗣️ **CEO-mediated discussion loop** — contradictions between reports get
  surfaced and resolved before final synthesis, not papered over.
- 🎬 **Cinematic Streamlit front end** — an animated boardroom scene, a live
  meeting log, and a canned demo replay mode that needs no API key at all.
- ✅ **Typed end-to-end** — every agent's output is a validated Pydantic
  model; nothing free-form makes it to the next phase.
- 🔁 **Resilient by default** — retried turns, timeouts, and clear
  fail-fast errors when configuration (like `GOOGLE_API_KEY`) is missing.
- 🗄️ **Optional Supabase persistence** — off by default, one flag to turn on.

## Quickstart

```bash
git clone https://github.com/Tvisha-tech88/BoardroomAI.git
cd BoardroomAI

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -e ".[dev]"

cp .env.example .env             # then add your GOOGLE_API_KEY
```

Get a free Gemini API key at [ai.google.dev/gemini-api/docs/api-key](https://ai.google.dev/gemini-api/docs/api-key).

## Configuration

All configuration lives in `.env` (see `.env.example`):

| Variable | Required | Description |
|---|---|---|
| `GOOGLE_API_KEY` | ✅ | Your Gemini API key. |
| `BOARDROOM_MODEL` | | Gemini model used by every agent. Default `gemini-2.0-flash`. |
| `BOARDROOM_PERSISTENCE_ENABLED` | | Set `true` to persist sessions to Supabase. Default `false`. |
| `BOARDROOM_TIMEOUT_SECONDS` | | Max seconds to wait for a full boardroom run. Default `120`. |
| `SUPABASE_URL` / `SUPABASE_ANON_KEY` | | Only needed if persistence is enabled. |
| `STREAMLIT_THEME` | | `dark` or `light`. |

No `GOOGLE_API_KEY`? The app still runs — it falls back to a canned demo
replay so the full UI experience is visible without any live calls.

## Usage

**Streamlit app:**

```bash
boardroom
# or: PYTHONPATH=. streamlit run frontend/app.py
```

Open [localhost:8501](http://localhost:8501), enter an idea (or click
*"Observe a completed session"* for the no-API-key demo path), and watch the
board convene.

**Programmatic use:**

```python
import asyncio
from boardroom.models.idea import IdeaSubmission
from boardroom.service import run_boardroom, BoardResult

async def main():
    idea = IdeaSubmission(
        title="HydrateBot",
        description="An app that reminds people to drink water via smart notifications.",
    )
    async for item in run_boardroom(idea):
        if isinstance(item, BoardResult):
            print(item.recommendation.recommendation.verdict)

asyncio.run(main())
```

## Project structure

```
boardroom/
├── agents/
│   ├── planner.py          # top-level 5-phase orchestrator
│   ├── ceo.py               # final synthesis agent
│   ├── discussion.py        # CEO-mediated contradiction resolution
│   └── executives/           # CTO, CFO, CMO, CPO, Legal, Risk + shared base
├── config/
│   ├── prompts.py            # every agent's system prompt, in one place
│   └── settings.py           # env-driven configuration
├── models/                    # Pydantic schemas — idea, plan, reports, discussion
├── service.py                 # run_boardroom() — the public async entry point
└── reporting.py                # PDF report generation

frontend/
├── app.py                      # Streamlit entry point (scene state machine)
├── components/                  # boardroom scene, report, meeting log, etc.
└── demo_data.py                  # canned board result for the no-API-key path

tests/                             # pytest suite mirroring the package layout
```

## Testing

```bash
pytest tests/ -v          # full suite
ruff check .               # lint
mypy boardroom/             # types
```

## Design invariants

A few rules the codebase never breaks (see `ROADMAP.md` for the full list):

1. Executives never talk to each other directly — only the CEO relays
   specific contradictions, and only during the mediated discussion round.
2. Every agent's output must parse into a Pydantic model before the next
   phase runs.
3. `run_boardroom()` is stateless from the caller's perspective: an idea in,
   a recommendation out, no globals.
4. All prompts live in `config/prompts.py` — never inline in agent files.
5. Adding a new executive seat is one `BaseExecutiveAgent` subclass plus one
   registry line — never a change to `base.py` or `planner.py`.

## Roadmap

See [`ROADMAP.md`](ROADMAP.md) for the full phased build plan, from the
Phase 0 scaffold through Kaggle submission polish.

## License

Released under the [MIT License](LICENSE).
