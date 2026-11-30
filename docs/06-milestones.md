# 06 — Milestones

Build ONE at a time. Stop after each, run tests, summarize, wait for approval.

## M1 — Foundation + Ingestion
- Project skeleton, requirements.txt, .env.example, pydantic models, config loader
- `data/sample_transactions.csv`: ~200 realistic fake transactions over 4 months
- IngestionAgent + tests
- **Done when:** `pytest` passes; running ingestion on the sample prints a clean summary

## M2 — Categorizer
- User corrections -> cache -> rules -> LLM batch fallback via `utils/llm.py`; JSON cache files
- Tests with the LLM mocked
- **Done when:** sample data fully categorized; second run makes zero LLM calls

## M3 — Analyst + first UI
- AnalystAgent (pandas) + hand-computed tests
- Streamlit: upload, Overview + Categories + Trends tabs
- **Done when:** numbers in UI match test expectations

## M4 — Forecaster + Advisor + Orchestrator
- ForecasterAgent, AdvisorAgent (LLM mocked in tests), Orchestrator
- Forecast and Advice tabs; UI now runs through the orchestrator
- **Done when:** full pipeline runs end to end from one button

## M5 — Polish (implemented)
- Editable raw-data table; corrections saved to cache and applied on re-run
- Friendly errors for bad CSVs; budget editing in sidebar
- README finalized
- **Done when:** a fresh clone can be set up from the README alone

## Later (not now)
Organization mode, LangGraph orchestration, export to PDF, CSV format presets per bank.

