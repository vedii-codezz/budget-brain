"""Statement-relative monthly spending forecasts."""
import pandas as pd

from models.schemas import AnalysisResult, CategoryForecast, ForecastResult, Transaction


def forecast(analysis: AnalysisResult, transactions: list[Transaction],
             budgets: dict[str, float]) -> ForecastResult:
    """Forecast observed spending categories and categories with a budget."""
    if not transactions:
        return ForecastResult(per_category=[])
    dates = pd.to_datetime(pd.Series([item.date for item in transactions]))
    today = dates.max()
    months = pd.DataFrame([row.by_category for row in analysis.monthly],
                          index=pd.PeriodIndex([row.month for row in analysis.monthly], freq="M"))
    columns = months.columns.union(pd.Index(list(budgets)), sort=False)
    months = months.reindex(columns=columns).astype(float)
    current = months.loc[today.to_period("M")].fillna(0)
    # Coverage is inferred from the first and last transaction. Ignore an opening
    # partial month. Interior calendar months without spending contribute zero.
    start = dates.min().to_period("M") + int(dates.min().day != 1)
    end = today.to_period("M") - int(not today.is_month_end)
    history = months.reindex(pd.period_range(start, end, freq="M")[-3:])
    results = []
    for category in columns:
        series = history[category]
        average = series.fillna(0).mean()
        actual = current[category]
        # Partial month: (daily run-rate * month length + historical mean) / 2.
        # With no category history, use run-rate for both projections.
        pace = actual / today.day * today.days_in_month
        if today.is_month_end:
            projected = actual
            following = average if pd.notna(average) else actual
            method = "Closed month actual; complete-month average" if len(series) else "Closed month actual; no complete history, repeat actual"
        elif series.notna().any():
            projected = (pace + average) / 2
            following = average
            method = "Equal blend of run-rate and complete-month average"
        else:
            projected = following = pace
            method = "Run-rate only; no complete category history"
        results.append(CategoryForecast(category=category, projected_month_end=projected,
            projected_next_month=following, method=method,
            overspend_risk=category in budgets and projected > budgets[category]))
    return ForecastResult(per_category=results)
