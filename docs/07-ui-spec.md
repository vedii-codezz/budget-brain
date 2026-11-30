# Dashboard UI

The responsive static dashboard uses system light/dark preferences, a sidebar and six report tabs. The demo banner explains that statements are processed in memory and merchant names and aggregate numbers are sent to an AI provider.

The sidebar accepts one UTF-8 CSV, offers the fictional sample, supports month-first dates, and exposes monthly budgets prefilled from config. The user can enter a demo code when required. Run analysis starts a fresh classification. A progress indicator identifies the active operation and controls prevent overlapping requests.

| Tab | Behavior |
| --- | --- |
| Overview | Income, spending, net, savings rate and monthly cash flow with transaction and skip counts. |
| Categories | Category spending chart, share table and budget comparisons. |
| Trends | Monthly income/spending chart and table, plus category change percentages. |
| Forecast | Latest statement month's projections, next-month estimates, methods and overspend flags. |
| Advice | Generate or regenerate insights using only the existing report. Previous insights are marked outdated after changes. |
| Raw data | Only the category dropdown is editable. A correction applies to every normalized merchant match. |

Budget and category edits call /api/analyze with the same in-memory CSV and classification disabled. Zero or empty removes a budget. The browser persists only corrections and successful AI assignments, separately. Reset my corrections requires confirmation. Validation errors and warnings omit raw row values. Money uses the configured currency. Charts use pinned Chart.js with tables available alongside them.
