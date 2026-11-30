import pandas as pd
import pytest

from agents.analyst import analyze
from models.schemas import Transaction


def fixture(rows):
    frame = pd.DataFrame(rows, columns=["date", "amount", "category", "merchant"])
    return [Transaction(**row, source="fixture", description=row["merchant"])
            for row in frame.to_dict("records")]


def test_hand_computed_statement():
    rows = fixture([("2026-01-01", 1000, "Income", "Job"),
                    ("2026-01-05", -50, "Food", "Cafe"),
                    ("2026-02-05", -52, "Food", "Cafe"),
                    ("2026-02-10", -98, "Shopping", "Shop"),
                    ("2026-02-11", -10, "Income", "Payroll adjustment")])
    result = analyze(rows, {"Food": 50})
    assert (result.total_income, result.total_spending, result.net, result.savings_rate) == (1000,200,800,80)
    assert result.by_category[0].pct_of_spend == 51
    assert result.monthly[-1].by_category == {"Food":52,"Shopping":98}
    assert result.mom_change[0].change_pct == pytest.approx(4)
    assert result.mom_change[1].change_pct is None
    assert result.top_merchants[0].total == 102
    assert result.recurring[0].est_period_days == 31
    assert result.budget_vs_actual[0].remaining == -2 and result.budget_vs_actual[0].over


@pytest.mark.parametrize("dates", [[], ["2026-01-01"], ["2026-01-01","2026-03-01"]])
def test_no_income_budgets_or_previous_month(dates):
    result = analyze(fixture([(date,-10,"Food","Cafe") for date in dates]), {})
    assert result.savings_rate is None and result.budget_vs_actual == []
    assert result.total_spending == len(dates)*10
    assert all(row.change_pct is None for row in result.mom_change)
