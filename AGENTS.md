# AGENTS.md — BudgetBrain

Instructions for Codex (and any coding agent) working in this repo.

## What this project is
BudgetBrain is a personal budget analysis app built as a multi-agent pipeline.
A user uploads a bank/card transaction CSV and gets cleaned data, categories,
spending analysis, a forecast and plain-language advice. Static dashboard, FastAPI backend.

## Read these first (in order)
1. docs/01-prd.md
2. docs/02-architecture.md
3. docs/03-agent-specs.md
4. docs/04-data-models.md
5. docs/05-config-spec.md
6. docs/06-milestones.md  <- tells you what to build NOW
7. docs/07-ui-spec.md
8. docs/08-privacy-and-testing.md

## Non-negotiable rules
1. Code does the math, the LLM does judgment. Never let an LLM compute totals,
   percentages, averages or forecasts. Use pandas.
2. Agents exchange pydantic models, never free text.
3. One agent = one module = one clear function + its own tests.
4. All mode-specific values (categories, budgets, tone) live in config/personal.yaml.
5. Never hardcode secrets. Read OPENROUTER_API_KEY from the process environment in the HTTP service.
6. Never log raw transactions. Send the LLM only merchant names and aggregates.
7. Keep code simple, typed, and commented. Small functions over clever ones.

## How to work
- Build ONE milestone at a time from docs/06-milestones.md, then stop.
- After each milestone: run `pytest`, summarize what changed and how to run it,
  and wait for the user's go-ahead.
- If a doc is ambiguous, pick the simplest option, note the assumption in your
  summary, and continue. Do not expand scope.

## Commands
- Install: `pip install -r requirements.txt`
- Test: `pytest -q`
- Run app: `uvicorn app:app --reload`

## Definition of done (every milestone)
- Tests pass
- App still runs
- README updated if setup changed
- No secrets or real financial data committed
