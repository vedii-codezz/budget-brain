import pytest
from agents.analyst import analyze
from agents.forecaster import forecast
from tests.test_analyst import fixture


@pytest.mark.parametrize("rows,expected", [
    ([("2024-04-01",-120),("2024-05-10",-100)], (215,120)),
    ([("2024-04-01",-120),("2024-05-31",-100)], (100,110)),
    ([("2024-05-10",-100)], (310,310)),
    ([("2024-05-01",-10),("2024-05-31",-90)], (100,100)),
])
def test_forecast(rows, expected):
    items = fixture([(day,value,"Food","Cafe") for day,value in rows])
    report = forecast(analyze(items, {}), items, {"Food":100})
    row = report.per_category[0]
    assert (row.projected_month_end,row.projected_next_month) == expected
    assert row.overspend_risk == (expected[0] > 100)


def test_new_category_and_no_limits():
    items = fixture([("2024-04-01",-20,"Food","Cafe"),("2024-05-10",-100,"Travel","Bus")])
    rows = forecast(analyze(items, {}), items, {}).per_category
    travel = next(row for row in rows if row.category=="Travel")
    assert travel.projected_month_end == 310 and not travel.overspend_risk
