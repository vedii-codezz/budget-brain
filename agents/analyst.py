"""Personal spending analysis using pandas."""
import pandas as pd

from models.schemas import AnalysisResult, Transaction


def analyze(transactions: list[Transaction], budgets: dict[str, float]) -> AnalysisResult:
    """Summarize the statement and compare the latest month with monthly limits."""
    frame = pd.DataFrame([dict(date=t.date, amount=t.amount, category=t.category,
                               merchant=t.merchant_key) for t in transactions],
                         columns=["date", "amount", "category", "merchant"])
    frame["amount"] = frame.amount.astype(float)
    frame["month"] = pd.to_datetime(frame.date).dt.to_period("M")
    frame["income"] = frame.amount.clip(lower=0)
    frame["spending"] = -frame.amount.clip(upper=0).where(frame.category.ne("Income"), 0)
    expenses = frame.loc[frame.spending.gt(0)]
    income, spending = frame[["income", "spending"]].sum().astype(float)
    net = income - spending
    totals = expenses.groupby("category").spending.sum().sort_values(ascending=False)
    monthly = []
    for month, group in frame.groupby("month"):
        breakdown = group.loc[group.spending.gt(0)].groupby("category").spending.sum()
        monthly.append(dict(month=str(month), income=group.income.sum(), spending=group.spending.sum(),
                            by_category=breakdown.to_dict()))
    latest = monthly[-1]["by_category"] if monthly else {}
    prior = {}
    if len(monthly) >= 2 and pd.Period(monthly[-1]["month"], "M") - 1 == pd.Period(monthly[-2]["month"], "M"):
        prior = monthly[-2]["by_category"]
    current = pd.Series(latest, dtype=float).reindex(totals.index, fill_value=0)
    previous = pd.Series(prior, dtype=float).reindex(totals.index)
    changes = current.sub(previous).div(previous.where(previous.ne(0))).mul(100)
    merchants = expenses.groupby("merchant").spending.agg(total="sum", count="size").nlargest(10, "total")
    limits = pd.Series(budgets, dtype=float)
    actual = current.reindex(limits.index, fill_value=0)
    comparisons = pd.DataFrame(dict(limit=limits, actual=actual, remaining=limits-actual, over=actual.gt(limits)))
    recurring = []
    for name, group in expenses.sort_values("date").groupby("merchant"):
        gaps = pd.to_datetime(group.date).diff().dt.days.dropna()
        amounts = group.spending
        if len(gaps) and gaps.between(25, 35).all() and amounts.max() <= amounts.min() * 1.10:
            recurring.append(dict(merchant=name, avg_amount=amounts.mean(), count=len(group),
                                  est_period_days=gaps.mean()))
    return AnalysisResult(total_income=income, total_spending=spending, net=net,
        savings_rate=net/income*100 if income else None,
        by_category=totals.to_frame("total").assign(pct_of_spend=totals.div(spending)*100).reset_index().to_dict("records"),
        monthly=monthly, mom_change=[dict(category=k, change_pct=v if pd.notna(v) else None)
                                    for k,v in changes.items()],
        top_merchants=merchants.reset_index().to_dict("records"), recurring=recurring,
        budget_vs_actual=comparisons.rename_axis("category").reset_index().to_dict("records") if monthly else [])
