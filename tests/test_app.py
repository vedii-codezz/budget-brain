from pathlib import Path
import json
from streamlit.testing.v1 import AppTest
from agents import categorizer
from utils.cache import MerchantCache
from utils.llm import MerchantClassifier
from tests.fakes import FakeClient


def test_sample_dashboard_metrics_and_session_reuse(tmp_path, monkeypatch):
    fake = FakeClient("{}")
    monkeypatch.setattr("utils.cache.MerchantCache", lambda: MerchantCache(tmp_path / "cache.json"))
    monkeypatch.setattr(categorizer, "MerchantClassifier", lambda: MerchantClassifier(client=fake))
    advice = FakeClient(json.dumps({"insights": [
        dict(title="Review spending", detail="Check the category summary.", severity=severity)
        for severity in ["good", "info", "warning", "info"]
    ]}))
    monkeypatch.setattr("agents.advisor.MerchantClassifier", lambda: MerchantClassifier(client=advice))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=60).run()
    app.sidebar.button[1].click().run()
    assert not app.exception
    assert [metric.value for metric in app.metric] == [
        "INR 260,000.00", "INR 158,539.28", "INR 101,460.72", "39.0%",
    ]
    assert [tab.label for tab in app.tabs] == ["Overview", "Categories", "Trends", "Forecast", "Advice", "Raw data"]
    monkeypatch.setattr(categorizer, "categorize_transactions", lambda *args: 1/0)
    assert len(app.tabs[3].dataframe) == 1 and len(app.tabs[4].success) == 1
    app.run()
    assert not app.exception and len(fake.requests) == len(advice.requests) == 1

    table = app.tabs[5].dataframe[0]
    merchant = table.value.iloc[0].merchant
    target = "Education" if table.value.iloc[0].category != "Education" else "Housing"
    previous = app.tabs[1].dataframe[0].value.copy()
    # AppTest exposes the editor as a dataframe. Submit the same widget delta as the browser.
    states = app._tree.get_widget_states()
    states.widgets.add(id=table.proto.id, string_value=json.dumps(
        {"edited_rows": {"0": {"category": target}}, "added_rows": [], "deleted_rows": []}))
    app._run(states)
    assert not app.exception
    updated = app.tabs[5].dataframe[0].value
    matching = updated[updated.merchant == merchant]
    assert len(matching) > 1 and set(matching.category) == {target}
    assert set(matching.category_source) == {"user"}
    assert not previous.equals(app.tabs[1].dataframe[0].value)
    assert target in app.tabs[3].dataframe[0].value.index
    assert app.session_state.report.advice_outdated
    assert len(fake.requests) == len(advice.requests) == 1

    with monkeypatch.context() as local:
        def unexpected(*args, **kwargs):
            raise AssertionError("Unexpected categorization")
        local.setattr("agents.orchestrator.categorize_transactions", unexpected)
        app.number_input(key=f"budget_{target}").set_value(1.0).run()
        assert app.tabs[1].dataframe[1].value.loc[target, "limit"] == 1
        assert app.tabs[3].dataframe[0].value.loc[target, "overspend_risk"]
        app.tabs[4].button[0].click().run()
        assert not app.session_state.report.advice_outdated
        assert len(fake.requests) == 1 and len(advice.requests) == 2
        app.number_input(key=f"budget_{target}").set_value(0.0).run()
        assert target not in app.tabs[1].dataframe[1].value.index

    app.sidebar.button[2].click().run()
    assert set(app.tabs[5].dataframe[0].value.loc[matching.index, "category"]) == {target}
    app.sidebar.button[3].click().run()
    assert not app.exception
    assert previous.equals(app.tabs[1].dataframe[0].value)
    assert len(fake.requests) == 1 and len(advice.requests) == 2
