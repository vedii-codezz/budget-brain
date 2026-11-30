# 05 — Config Spec (`config/personal.yaml`)

Everything mode-specific lives here. Agents read it; they never hardcode it.

## Fields
- `mode`: "personal" (future: "organization")
- `currency`: display currency code
- `categories`: the ONLY allowed categories; the LLM must pick from this list
- `rules`: lowercase substring -> category, checked before any LLM call
- `budgets`: optional monthly limit per category
- `advisor.tone`, `advisor.max_insights`

## Behavior
- Unknown merchant with no rule -> LLM batch -> must return an allowed category else "Other"
- Rules matched by "merchant contains keyword", first match wins, longest keyword first
- User corrections override everything. The dashboard saves them in browser localStorage and supplies them on each analysis request.
- Budgets can also be edited in the UI sidebar; UI values override the file for the session

## Validation
Load config through a pydantic model; fail fast with a clear message if a rule
points to a category not in `categories`.

A reference file is provided at `config/personal.yaml`.
