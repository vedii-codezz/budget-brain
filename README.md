# BudgetBrain

Run a personal spending dashboard on your computer. Try **Use sample data** for 200 fictional INR transactions, or upload a statement and select **Run analysis**.

*Screenshot placeholder — dashboard with the fictional sample statement.*

## Setup

Install Python 3.11 or newer with pip and venv. Open a terminal in the cloned project directory (the folder containing app.py). Use these commands in PowerShell on Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m streamlit run app.py
```

On macOS or Linux use the following commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
[ -e .env ] || cp .env.example .env
.venv/bin/python -m pytest -q
.venv/bin/python -m streamlit run app.py
```

For API features, edit the new .env file and set OPENROUTER_API_KEY to your OpenRouter key. Set OPENROUTER_MODEL to override the default openai/gpt-4o-mini. Restart Streamlit after changing credentials. The local dashboard and default tests work without a key. Open the local URL printed by Streamlit.

## Reading the dashboard

| Tab | What you can do |
| --- | --- |
| Overview | Check income, spending, net and savings rate for the statement. |
| Categories | See each category's total and share of spending. Compare latest-month actuals with your limits. |
| Trends | Follow monthly income and spending and see category changes against the preceding calendar month. |
| Forecast | Review projected month-end and next-month spending and see which limits are at risk. The latest transaction date anchors the forecast. |
| Advice | Read insights based on the report. After an edit, use **Regenerate advice** to refresh just this tab. |
| Raw data | Change a category with the dropdown. The change applies to every row with the same merchant, ignoring case and extra whitespace. |

Corrections persist locally across statements and take priority over cached classifications, keyword rules and API suggestions. Category edits immediately refresh charts and forecasts locally. **Reset my corrections** in the sidebar asks for confirmation, clears all saved corrections and reapplies automated mappings. Unresolved merchants use Other until a full run.

Expand **Monthly budgets** to change a category's limit for the current session. Zero or an empty input removes that limit. The budget and forecast tables refresh locally and advice becomes outdated. The defaults in config/personal.yaml stay available for new sessions.

## Privacy

The classifier sends unique unmatched names from merchant fields and the configured category choices to OpenRouter and its routed model provider. When a description supplies a missing merchant, BudgetBrain uses it for local matching only. The Advisor sends category labels, aggregate spending and percentages, month-over-month changes, budget comparisons, forecast figures, methods and risk flags, along with the configured writing instructions. Neither request includes the CSV, individual rows, descriptions, transaction dates, individual transaction amount fields or filenames.

Statements are processed in memory. Automated merchant mappings and corrections are stored as local JSON files under data/. These may contain private merchant or description-derived lookup keys. Git ignores them, credentials and CSVs other than the fictional sample.

## Troubleshooting

- **Missing key or unavailable API** — check .env, model access, connectivity and account credit. On a service failure, unmatched names use Other. Run analysis again to retry classification, or choose **Regenerate advice** to retry only advice.
- **Bad CSV** — export a comma-separated UTF-8 .csv up to 5 MiB with a header and at least one transaction. Include date, amount (or debit/credit) and merchant (or description). Use ISO dates for clarity. Ambiguous dates are day-first. Spending is negative in signed amount columns. Check column counts and quote fields containing commas.
- **Skipped rows** — check for invalid dates, amounts or missing merchant text. Valid rows can still be analyzed. Exact duplicates are removed.

## Tests

The setup commands run the offline suite. To explicitly enable the real, potentially billable smoke test after configuring credentials, run the following in PowerShell.

```powershell
$env:RUN_LIVE = "1"
.\.venv\Scripts\python -m pytest -q -m live
Remove-Item Env:RUN_LIVE
```

On macOS/Linux run `RUN_LIVE=1 .venv/bin/python -m pytest -q -m live`. Only fictional merchant names are used by the smoke test.

## Project structure

| Path | Contents |
| --- | --- |
| app.py | Streamlit upload, session controls and dashboard |
| agents/ | Ingestion, Categorizer, Analyst, Forecaster, Advisor and their orchestrator |
| models/schemas.py | Typed data contracts and configuration loader |
| config/personal.yaml | Categories, matching rules, default budgets, currency and advice settings |
| utils/ | OpenRouter client and local merchant mapping storage |
| data/ | Fictional sample statement and runtime mappings |
| tests/ | Agent, integration, UI and opt-in live tests |
| docs/ | Product, pipeline, UI, privacy and milestone specifications |
