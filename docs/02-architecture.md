# 02 — Architecture

## Pipeline (fixed order in v1)
```
CSV -> IngestionAgent -> CategorizerAgent -> AnalystAgent -> ForecasterAgent -> AdvisorAgent -> Report
                  \_________________ Orchestrator (config-driven) _________________/
```

## Principles
1. **Code for math, LLM for judgment.** LLM is used in exactly two places:
   categorizing ambiguous merchants, and writing advice from precomputed numbers.
2. **Structured handoffs.** Each agent takes and returns pydantic models.
3. **Config-driven.** Categories, rules, budgets and advisor tone come from
   `config/<mode>.yaml`. v1 ships only `personal.yaml`.
4. **Fixed pipeline first.** No dynamic routing until the fixed pipeline is solid.
5. **Fail per step.** If one agent fails, the orchestrator reports which step
   failed and keeps earlier results.

## Folder layout
```
budgetbrain/
  app.py                      # Streamlit entry
  config/personal.yaml
  agents/
    ingestion.py
    categorizer.py
    analyst.py
    forecaster.py
    advisor.py
    orchestrator.py
  models/schemas.py           # pydantic models
  utils/
    llm.py                    # single place that calls the OpenRouter API
    cache.py                  # merchant->category cache (JSON file)
  data/sample_transactions.csv
  tests/
  docs/
```

## LLM boundary
- All API calls go through `utils/llm.py` (model name, retries, JSON parsing, timeouts).
- Categorizer sends only a list of unique unmatched merchant strings.
- Advisor sends only the aggregated Analyst + Forecaster output.
- LLM output is always requested as JSON and validated with pydantic.

## Extensibility (v2 org mode, not built now)
Add `config/organization.yaml` + extra agents (Variance/Anomaly, Compliance)
that plug into the same orchestrator. The shared transaction schema must not
need to change.

## Persistence
No database in v1. Merchant->category corrections stored in a local JSON cache.
