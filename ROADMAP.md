# Boardroom AI — Development Roadmap

Each phase is independently testable and delivers a runnable checkpoint.

---

## Phase 0 — Scaffold (COMPLETE)
- [x] Folder structure and package layout
- [x] `pyproject.toml` with all dependencies
- [x] `.env.example` with all required variables
- [x] Pydantic models: `IdeaSubmission`, `EnrichedIdea`, `ExecutiveReport`, `BoardRecommendation`
- [x] System prompts for all 7 agents (6 executives + CEO)
- [x] Streamlit component stubs
- [x] Test fixtures and smoke tests

**Checkpoint:** `python -c "from boardroom.models import IdeaSubmission"` succeeds.

---

## Phase 1 — Single Executive Agent (Next)
- [ ] Wire `GOOGLE_API_KEY` and confirm Gemini connection
- [ ] Run `CTOAgent().build(settings)` in isolation with a hardcoded idea
- [ ] Confirm raw output parses into `ExecutiveReport` via `CTOAgent().parse_report()`
- [ ] Iterate on `CTO_PROMPT` until output is consistently well-structured

**Checkpoint:** running `CTOAgent()` end-to-end prints a valid CTO report.

---

## Phase 2 — All Six Executives
- [ ] Apply same pattern to CFO, CMO, CPO, Legal, Risk
- [ ] Run all six against the same test idea and compare outputs
- [ ] Tune any prompts that produce malformed JSON

**Checkpoint:** All six agents produce valid `ExecutiveReport` objects for the MedSync AI fixture.

---

## Phase 3 — Parallel Orchestration
- [ ] Wire `ParallelAgent` with all six executives
- [ ] Verify ADK session state correctly stores `report_cto`, `report_cfo`, etc.
- [ ] Measure wall-clock time vs sequential baseline

**Checkpoint:** Six reports in session state after one `runner.run_async()` call.

---

## Phase 4 — CEO Synthesis
- [ ] Implement `before_agent_callback` on CEO agent that reads all six reports from session state
  and injects them into the prompt context
- [ ] Run CEO against real executive reports (from Phase 3)
- [ ] Confirm `board_recommendation` parses into `BoardRecommendation`

**Checkpoint:** Full pipeline produces a `BoardRecommendation` with all fields populated.

---

## Phase 5 — Full Planner Pipeline
- [ ] Wire `SequentialAgent` (validator → panel → CEO)
- [ ] Expose a `run_boardroom(idea: IdeaSubmission) -> BoardRecommendation` async function
- [ ] Write integration test that runs the full pipeline (real LLM calls, marked slow)
- [ ] Add retry logic via `tenacity` for transient API failures

**Checkpoint:** `run_boardroom(sample_idea)` returns a complete `BoardRecommendation`.

---

## Phase 6 — Streamlit Frontend
- [ ] Remove placeholder `st.stop()` in `frontend/app.py`
- [ ] Call `run_boardroom()` via `asyncio.run()` inside Streamlit
- [ ] Render executive cards in a 3-column grid with streaming via `st.status`
- [ ] Render board summary component
- [ ] Add `st.balloons()` on FUND verdict (optional but fun)

**Checkpoint:** `streamlit run frontend/app.py` — full UI works end-to-end.

---

## Phase 7 — Supabase Persistence (Optional)
- [ ] Apply SQL schema from `boardroom/tools/storage.py` docstring in Supabase
- [ ] Implement `save_session()` and `list_sessions()`
- [ ] Add History page in `frontend/pages/02_history.py`
- [ ] Set `BOARDROOM_PERSISTENCE_ENABLED=true` and smoke test

**Checkpoint:** Session appears in Supabase table after a run.

---

## Phase 8 — Polish & Kaggle Submission
- [ ] Write a compelling `README.md` with architecture diagram
- [ ] Add a Jupyter notebook demo (`notebooks/demo.ipynb`) for the Kaggle kernel
- [ ] Record a 2-minute screen capture walkthrough
- [ ] Confirm all tests pass: `pytest tests/ -v`
- [ ] Confirm linting clean: `ruff check .`
- [ ] Confirm types: `mypy boardroom/`

---

## Key Design Invariants (never break these)
1. Executive agents never communicate with each other directly. Initial dispatch is fully isolated (hub-and-spoke). The one deliberate exception is the boardroom discussion loop (`agents/discussion.py`): the CEO may relay a specific, named contradiction from one executive's report to another as a targeted question — but it is always the CEO mediating, never one executive's agent calling another's.
2. All agent output must parse into Pydantic models before the next step.
3. The pipeline is stateless from the caller's perspective — `run_boardroom()` takes an idea, returns a recommendation, no globals.
4. Prompts live in `config/prompts.py` — never inline in agent files.
5. Adding an executive = one new `BaseExecutiveAgent` subclass + one line in `executives/registry.py`. Never edit `base.py` or `planner.py` to add a seat.
6. A revised executive report overwrites `report_<role>` in session state under the exact same key the original dispatch used — there is never a separate "revision" key. Anything reading the latest report (the next discussion round's comparison, final CEO synthesis, `service.py`'s extraction) always gets whichever version is current, with no special-casing required.
