# Architecture

The browser serves as the session boundary. FastAPI exports app in the root app.py. Vercel serves public/ at the site root. Local Uvicorn serves the same directory through StaticFiles. Configuration is resolved relative to app.py.

| Route | Contract |
| --- | --- |
| GET /api/health | Returns status ok. |
| GET /api/config | Returns configured categories, currency, budgets and whether the demo requires an access code. |
| POST /api/analyze | Multipart file, budgets, corrections, known_categories, month_first and optional allow_llm. The three mappings are JSON objects. Returns categorized transactions, analysis, forecast, warnings, skipped_rows with counts by reason, and new_categories. |
| POST /api/advice | JSON containing the analysis and forecast objects. Returns validated insights and grounding warnings. |

Analysis follows Ingestion → Categorizer → Analyst → Forecaster. Advice is a separate explicit request. Agents exchange Pydantic models and pandas computes all financial figures. Only the Categorizer and Advisor contact OpenRouter. The API constructs a fresh classifier per request using process environment variables.

The server holds the current request in memory. The browser retains the active CSV in memory and stores normalized merchant corrections and validated AI classifications in localStorage. Refresh requests disable LLM classification even when prior calls failed. The file cache remains available to the standalone local categorizer CLI and its tests. HTTP handlers never instantiate it.

The input guard checks the optional access code and total body size before form parsing. CSV size, row count, merchant batch size and response size are bounded. API error messages contain repair instructions or generic diagnostics. Row values and provider exceptions stay out of logs and validation errors.
