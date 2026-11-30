import json
import pytest
from agents import orchestrator
from tests.fakes import FakeClient
from utils.cache import MerchantCache
from utils.llm import MerchantClassifier


@pytest.mark.parametrize("failure", [None,"forecast","advise"])
def test_sample_report(tmp_path, monkeypatch, failure):
    fake = FakeClient()
    create = fake.create
    def respond(**kwargs):
        fake.text = json.dumps({"insights":[dict(title="Budget",detail="Review spending.",severity="info")]*4}) if "insights" in kwargs["messages"][0]["content"] else "{}"
        return create(**kwargs)
    fake.create = respond
    if failure:
        def fail(*args):
            raise RuntimeError("private")
        monkeypatch.setattr(orchestrator,failure,fail)
    report = orchestrator.run_report("data/sample_transactions.csv", cache=MerchantCache(tmp_path/"cache.json"),
                                     llm=MerchantClassifier(client=fake))
    assert len(report.ingestion.transactions)==200 and report.analysis.total_income==260000
    assert bool(report.errors)==bool(failure)
    if failure!="forecast":
        assert report.forecast.per_category
    if not failure:
        assert len(report.advice.insights)==4

@pytest.mark.parametrize("content, hint", [
    (b"", "Export a header"),
    (b"Date,Merchant\nbad,PRIVATE", "amount"),
    (b"Amount,Merchant\n9,PRIVATE", "date"),
    (b"\xffPRIVATE", "UTF-8"),
    (b"x" * (5 * 1024 * 1024 + 1), "shorter date range"),
    (b"Date,Amount,Merchant\nbad,-10,PRIVATE", "Every row was skipped"),
], ids=["empty", "no_amount", "no_date", "encoding", "oversize", "all_skipped"])
def test_unusable_uploads(content, hint):
    report = orchestrator.run_report(content)
    assert report.errors[0].step == "Ingestion"
    assert hint in report.errors[0].message
    assert "PRIVATE" not in report.errors[0].message
    assert report.analysis is None


def test_non_csv_upload():
    from io import BytesIO
    stream = BytesIO(b"PRIVATE")
    stream.name = "PRIVATE.xlsx"
    message = orchestrator.run_report(stream).errors[0].message
    assert ".csv" in message and "PRIVATE" not in message
