# 03 — Agent Specs

## 1. IngestionAgent (`agents/ingestion.py`)
- **Input:** raw CSV file (path or bytes)
- **Output:** `IngestionResult` { transactions: list[Transaction], skipped_rows: list[SkippedRow], warnings: list[str] }
- **Behavior:**
  - Auto-detect columns: date, amount, description/merchant, or separate debit/credit
  - Normalize dates to ISO; amounts to float (spending negative, income positive)
  - Strip/normalize merchant text (lowercase for matching, keep original for display)
  - Drop exact duplicates (same date + amount + description)
  - Report rows that could not be parsed instead of crashing
- **Tests:** different column names, debit/credit split, bad dates, duplicates, empty file

## 2. CategorizerAgent (`agents/categorizer.py`)
- **Input:** list[Transaction], config
- **Output:** list[Transaction] with `category` and `category_source` (rule | cache | llm | user)
- **Order of resolution:** user corrections -> cache -> config keyword rules -> LLM batch
- **LLM call:** one batched call with unique unmatched merchants and the allowed category list; JSON response `{merchant: category}`; reject categories not in the allowed list (fallback "Other")
- **Tests:** rule match, cache hit, LLM mocked, invalid category from LLM, no LLM call when all matched

## 3. AnalystAgent (`agents/analyst.py`) — pandas only, NO LLM
- **Input:** categorized transactions, config budgets
- **Output:** `AnalysisResult` containing:
  - total income, total spending, net, savings rate
  - spend per category (total and % of spend)
  - monthly totals and month-over-month change per category
  - top 10 merchants
  - recurring/subscription candidates (same merchant, similar amount, roughly monthly)
  - budget vs actual per category (if limits set)
- **Tests:** known small DataFrame with hand-computed expected values

## 4. ForecasterAgent (`agents/forecaster.py`) — NO LLM
- **Input:** AnalysisResult + transactions
- **Output:** `ForecastResult` { per category: projected month-end spend, projected next-month spend, overspend_risk: bool, method }
- Use the latest transaction date as the as-of date. A partial month's run-rate equals spend to date divided by calendar days elapsed times days in the month. With category history, month-end equals (run-rate + historical mean) / 2 and next month equals the historical mean. Without category history use run-rate for both. At month end use actual spending and forecast next month from the complete-month mean, or repeat actual when coverage is incomplete.
- Infer coverage between the earliest and latest transaction dates. Exclude a partial opening month. Use the latest three covered complete calendar months at most, counting absent spending as zero. Flag month-end projections strictly above a configured limit.
- **Tests:** mid-month fixture, insufficient history (fall back gracefully)

## 5. AdvisorAgent (`agents/advisor.py`)
- **Input:** AnalysisResult + ForecastResult + config tone
- **Output:** `AdviceResult` { insights: list[Insight] } with 4-6 items, each { title, detail, category?, severity: info|warning|good }
- **Rules:** may only cite numbers present in its input; no investment/tax advice; concise; JSON output validated by pydantic
- **Tests:** LLM mocked; schema validation; rejects output with numbers not in input (simple check)

## 6. Orchestrator (`agents/orchestrator.py`)
- Loads config, runs agents in fixed order, passes typed outputs along
- Returns `Report` { ingestion, analysis, forecast, advice, errors }
- Catches per-step exceptions, records them in `errors`, continues if possible
- **Tests:** full run with mocked LLM on sample data; failure in one step is reported
