# 07 — UI Spec (Streamlit)

## Sidebar
- CSV uploader
- Budget limits per category (number inputs, prefilled from config)
- "Run analysis" button
- "Use sample data" button

## Main tabs
1. **Overview** — KPI cards: income, spending, net, savings rate; warnings from ingestion (skipped rows)
2. **Categories** — bar chart of spend per category, table with % of spend, budget vs actual with over-budget highlighted
3. **Trends** — monthly income vs spending line chart; per-category month-over-month table
4. **Forecast** — projected month-end per category; flag overspend risks
5. **Advice** — 4-6 insight cards colored by severity
6. **Raw data** — editable table; changing a category re-saves the merchant mapping

## UX rules
- Show a spinner during LLM steps and say which step is running
- Never crash on a bad file; show a plain explanation and what to fix
- Cache pipeline results in `st.session_state` so tab switches don't re-run agents
- Currency formatting from config

## Milestone 5 interactions

Raw data permits edits only in the category dropdown. An edit saves a normalized merchant correction for current and future statements. Categories, Trends and Forecast refresh from local classifications. Reset my corrections requires confirmation and affects all statements. Monthly budgets are session overrides. Clearing a field or entering zero removes the limit and refreshes analysis and forecast only. Both types of changes mark Advice outdated. Regenerate advice invokes only the Advisor.

The uploader accepts UTF-8 CSV statements up to 5 MiB. An invalid or entirely skipped statement displays a repair suggestion without row values.
