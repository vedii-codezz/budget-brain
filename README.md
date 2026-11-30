# BudgetBrain

Upload a fictional bank or card CSV to explore spending, budgets, forecasts and optional AI advice. FastAPI runs the Python agents. The dashboard is plain HTML, CSS and JavaScript with no frontend build step.

## Run locally

From the project root, create a Python 3.12 virtual environment with `python -m venv .venv`. In PowerShell activate it with `.\.venv\Scripts\Activate.ps1`. On macOS/Linux use `source .venv/bin/activate`.

```sh
pip install -r requirements.txt
uvicorn app:app --reload
```

Open [the local dashboard](http://localhost:8000) and choose **Use sample data**. The bundled sample contains 200 fictional INR transactions. For an upload, use a comma-separated UTF-8 CSV with date, signed amount (or debit/credit) and merchant or description. Spending is negative in signed amount columns. Dates default to day-first. Select **Month-first dates** before running analysis for a month-first statement.

### Environment

Set the following variables in the process environment before starting Uvicorn, or in Vercel project settings. The HTTP service reads process settings only.

| Setting | Purpose |
| --- | --- |
| OPENROUTER_API_KEY | Enables ambiguity resolution and advice. Without a key, unmatched merchants use Other and advice reports a warning. |
| OPENROUTER_MODEL | Optional model ID. Defaults to openai/gpt-4o-mini. |
| DEMO_ACCESS_CODE | Optional shared code for both POST routes. When set, enter it in the sidebar. Direct clients send the X-Access-Code header. |

### Tests

```sh
pip install -r requirements-dev.txt
pytest -q
```

Offline tests use fake API responses, including for the sample pipeline, request limits, correction precedence, grounding checks and access controls. The live smoke test is skipped unless RUN_LIVE=1 is explicitly set.

## Reading the report

| Tab | Contents |
| --- | --- |
| Overview | Income, spending, net, savings rate, monthly cash flow and skipped-row count. |
| Categories | Spending and share per category, plus latest-month budget comparisons. |
| Trends | Monthly income and spending and category changes since the previous month. |
| Forecast | Projected month-end and next-month spending, forecast method and budget risks. |
| Advice | Generate insights on demand. Regenerate after editing the report. |
| Raw data | Edit a category for every matching merchant and inspect the classification source. |

Budget limits begin with config/personal.yaml defaults. Zero or blank removes a limit. Edits refresh the report from the statement held in browser memory. User corrections take priority over cached AI categories, keyword rules and new predictions. Resetting corrections requires confirmation and preserves the automatic mappings.

## Privacy and limits

Use fictional sample data on the hosted demo. The browser sends the CSV to this application's server, which parses it in memory. No database, statement log or server-side merchant mapping file is used by the HTTP routes. Closing or refreshing the page discards the active statement and report. This browser retains merchant corrections and successful AI assignments in localStorage until cleared. Use a trusted browser because anyone sharing its profile can inspect those names.

OpenRouter and its routed provider receive unique unmatched merchant names and the allowed categories for classification. Description-derived merchant names stay out of classifier requests. Advice sends category totals and percentages, changes, budget comparisons, forecast figures, methods and risk flags. Individual rows, transaction dates, descriptions and individual transaction amounts are excluded from AI requests.

Uploads are limited to 3 MB and 5,000 data rows before deduplication. At most 100 unique unmatched merchants go into a classification call. Excess merchants use Other with a warning. Failed or invalid assignments are excluded from the browser cache. If the provider is unavailable, check credentials, credits and model access before retrying. For a rejected CSV, check the error message, encoding, headers and date range.

## Deploy to Vercel

1. Once the desired revision is on GitHub, import its repository into Vercel. Choose the repository root and the FastAPI framework preset. Leave build and output overrides unset.
2. Enable Fluid Compute and configure the environment variables above for the desired Preview and Production environments. Set a demo access code for a shared deployment to limit unsolicited API use.
3. Deploy, open /api/health and confirm the status is ok. Open the root URL, choose **Use sample data**, edit a category and generate advice. Redeploy after changing project environment variables.

The root app.py exports app. Vercel serves public/ assets from its CDN, while Uvicorn mounts them locally. vercel.json sets a 120-second function duration and excludes tests, docs, development caches and duplicate data from the function. The app caps request and response bodies at 4.4 MB to leave room below the platform's default 4.5 MB limit. A large browser mapping set or expanded JSON report can reach this cap even when the CSV fits. Split the statement or clear obsolete browser mappings in that case.

Python 3.12 Linux x86-64 runtime wheels total approximately 120 MB uncompressed, before Vercel runtime layers. The standard Python function limit is 500 MB. The deployed size is available in Vercel build logs with VERCEL_ANALYZE_BUILD_OUTPUT=1. The Chart.js CDN is needed for charts, and tables remain available if it is unreachable. A demo access code is shared access control and provides no per-user quota.

[FastAPI deployment guide](https://vercel.com/docs/frameworks/backend/fastapi) · [Function limits](https://vercel.com/docs/functions/limitations)

## Project structure

- app.py and public/ contain the HTTP interface and static dashboard.
- agents/ and models/ contain the pipeline and typed contracts.
- config/personal.yaml defines categories, budgets, rules, currency and tone.
- utils/ contains the OpenRouter client and the legacy local CLI cache.
- data/ contains the fictional sample. public/ contains the browser copy.
- tests/ and docs/ contain verification and design specifications.
