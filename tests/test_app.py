"""Exercise the HTTP boundary with fictional statements and a fake provider."""
import json

import pytest
from fastapi.testclient import TestClient

from app import ROOT, app, classifier
from tests.fakes import FakeClient
from utils.llm import MerchantClassifier


@pytest.fixture
def web(monkeypatch):
    monkeypatch.delenv("DEMO_ACCESS_CODE", raising=False)
    fake = FakeClient('{"example shop":"Shopping"}')
    app.dependency_overrides[classifier] = lambda: MerchantClassifier(client=fake)
    try:
        with TestClient(app) as client:
            yield client, fake
    finally:
        app.dependency_overrides.pop(classifier)


CSV = b"Date,Amount,Merchant\n2026-01-02,-20,Example Shop\n2026-01-04,-5,Example Shop\n"


def upload(client, content=CSV, name="statement.csv", headers=None, **fields):
    return client.post("/api/analyze", files={"file": (name, content, "text/csv")},
                       data=fields, headers=headers)


def test_sample_and_local_frontend(web, monkeypatch, tmp_path):
    client, _ = web
    monkeypatch.chdir(tmp_path)
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/config").json()["currency"] == "INR"
    assert "BudgetBrain" in client.get("/").text
    sample = client.get("/sample_transactions.csv").content
    assert sample == (ROOT / "data/sample_transactions.csv").read_bytes()
    report = upload(client, sample).json()
    assert len(report["transactions"]) == 200
    assert report["analysis"]["total_income"] == 260000
    assert report["forecast"]["per_category"]
    assert report["skipped_rows"] == {"count": 0, "reasons": {}}


def test_stateless_edits_and_budgets(web):
    client, fake = web
    first = upload(client).json()
    assert first["new_categories"] == {"example shop": "Shopping"}
    second = upload(client, corrections='{" Example SHOP ":"Housing"}',
                    known_categories=json.dumps(first["new_categories"]),
                    budgets='{"Housing":10,"Shopping":0}', allow_llm="false").json()
    assert {(t["category"], t["category_source"]) for t in second["transactions"]} == {("Housing","user")}
    assert second["analysis"]["budget_vs_actual"][0]["over"]
    assert second["forecast"]["per_category"][0]["overspend_risk"]
    assert second["new_categories"] == {} and len(fake.requests) == 1
    assert upload(client).json()["transactions"][0]["category_source"] == "llm"
    assert len(fake.requests) == 2


def test_failed_batch_and_excess_merchants(web):
    client, fake = web
    fake.error = RuntimeError("private upstream text")
    content = b"Date,Amount,Merchant\n" + b"".join(
        f"2026-01-01,-1,Shop {i}\n".encode() for i in range(105))
    report = upload(client, content).json()
    assert len(json.loads(fake.requests[0]["messages"][-1]["content"])["merchants"]) == 100
    assert report["new_categories"] == {}
    assert all(row["category"] == "Other" for row in report["transactions"])
    assert len(report["warnings"]) == 2


@pytest.mark.parametrize("content,name,hint", [
    (b"", "s.csv", "empty"), (CSV, "s.xlsx", ".csv"),
    (b"Date,Merchant\n", "s.csv", "amount"), (b"Amount,Merchant\n", "s.csv", "date"),
    (b"\xff", "s.csv", "UTF-8"), (b"Date,Amount,Merchant\nx,-20,PRIVATE\n", "s.csv", "skipped"),
    (b"x" * 3000001, "s.csv", "3 MB"),
    (b"Date,Amount,Merchant\n" + b"bad,-1,PRIVATE\n"*5001,"s.csv","5,000"),
], ids=["empty","extension","amount","date","encoding","all_skipped","size","rows"])
def test_invalid_statements(web, content, name, hint):
    res = upload(web[0],content,name)
    assert 400 <= res.status_code < 500 and hint in res.json()["detail"]
    assert "PRIVATE" not in res.text


def test_advice_grounding_and_private_payload(web):
    client, fake = web
    report = upload(client).json()
    items = [dict(title="Review", detail="Review this budget.", severity="info") for _ in range(4)]
    items[0]["detail"] = "Spend 987654 less."
    fake.text = json.dumps({"insights":items})
    result = client.post("/api/advice", json={k:report[k] for k in ("analysis","forecast")}).json()
    assert len(result["insights"]) == 3 and result["warnings"]
    assert "example shop" not in json.dumps(fake.requests[-1]).lower()


def test_access_code(web, monkeypatch):
    client, fake = web
    monkeypatch.setenv("DEMO_ACCESS_CODE","demo-test")
    assert client.get("/api/config").json()["access_required"]
    assert upload(client).status_code == 403
    assert client.post("/api/advice", json={}).status_code == 403
    assert not fake.requests
    assert upload(client, headers={"X-Access-Code":"demo-test"}).status_code == 200
