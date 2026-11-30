# 04 — Data Models (`models/schemas.py`, pydantic)

## Transaction
| field | type | notes |
|---|---|---|
| id | str | stable hash of date+amount+description |
| date | date | ISO |
| amount | float | negative = spending, positive = income |
| merchant | str | cleaned display name |
| description | str | original text |
| category | str \| None | set by Categorizer |
| category_source | "rule" \| "cache" \| "llm" \| "user" \| None | |
| source | str | file name |

## SkippedRow
row_number: int, reason: str, raw: dict (do not log raw values)

## IngestionResult
transactions: list[Transaction], skipped_rows: list[SkippedRow], warnings: list[str]

## AnalysisResult
- total_income: float
- total_spending: float
- net: float
- savings_rate: float | None
- by_category: list[{category, total, pct_of_spend}]
- monthly: list[{month "YYYY-MM", income, spending, by_category: dict}]
- mom_change: list[{category, change_pct}]
- top_merchants: list[{merchant, total, count}]
- recurring: list[{merchant, avg_amount, count, est_period_days}]
- budget_vs_actual: list[{category, limit, actual, remaining, over: bool}]

## ForecastResult
per_category: list[{category, projected_month_end, projected_next_month, overspend_risk, method}]

## Insight / AdviceResult
Insight: { title, detail, category: str | None, severity: "info"|"warning"|"good" }
AdviceResult: { insights: list[Insight], warnings: list[str] }. The model response requires 4–6 insights. The validated result can contain fewer after grounding checks, or zero on failure.

## Report
ingestion, analysis, forecast, advice (all optional), currency, errors: list[{step, message}], warnings: list[{step, message}]

## CategorizationResult
transactions: list[Transaction], warnings: list[str]. API failures are retried next run. Invalid predictions use Other for the report. The HTTP response includes only valid LLM assignments in new_categories for browser caching.
