import json
from pathlib import Path
import pytest
from agents.advisor import advise
from agents.analyst import analyze
from agents.forecaster import forecast
from models.schemas import load_config
from tests.fakes import FakeClient
from tests.test_analyst import fixture
from utils.llm import MerchantClassifier


@pytest.mark.parametrize("case,count", [("valid",4),("ungrounded",3),("schema",0),("failure",0)])
def test_advice(case,count):
    items = fixture([("2024-05-01",-50.25,"Food","private merchant")])
    analysis = analyze(items,{})
    insights = [dict(title="Food",detail="Review the 100% share.",severity="info") for _ in range(4)]
    if case=="ungrounded":
        insights[0]["detail"]="Spend 999 less."
    fake = FakeClient("{}" if case=="schema" else json.dumps({"insights":insights}),
                      TimeoutError() if case=="failure" else None)
    result = advise(analysis, forecast(analysis,items,{}), load_config(Path("config/personal.yaml")),
                    MerchantClassifier(client=fake))
    assert len(result.insights)==count and bool(result.warnings)==(case!="valid")
    payload = fake.requests[0]["messages"][-1]["content"]
    assert "private merchant" not in payload and "2024" not in payload
