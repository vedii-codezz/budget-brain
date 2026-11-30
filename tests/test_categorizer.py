import json
from pathlib import Path

import pytest

from agents.categorizer import categorize_transactions as categorize_result


def categorize_transactions(*args, **kwargs):
    return categorize_result(*args, **kwargs).transactions
from agents.ingestion import ingest_csv
from models.schemas import load_config
from tests.fakes import FakeClient
from utils.cache import MerchantCache
from utils.llm import MerchantClassifier


@pytest.fixture
def config():
    return load_config(Path(__file__).resolve().parents[1] / "config/personal.yaml")


def transaction(merchant):
    return ingest_csv(
        f"Date,Amount,Merchant,Description\n2026-04-03,-987.65,{merchant},PRIVATE DESCRIPTION\n".encode()
    ).transactions[0]


def test_resolution_order_and_longest_rule(config, tmp_path):
    cache = MerchantCache(tmp_path / "cache.json")
    cache.remember({"swiggy": "Shopping", "uber": "Shopping"})
    cache.correct("  SWIGGY ", "Groceries", config.categories)
    config.rules["ola foods"] = "Food & Dining"
    fake = FakeClient()
    result = categorize_transactions(
        [transaction("Swiggy"), transaction("Uber"), transaction("OLA Foods")],
        config, cache=cache, llm=MerchantClassifier(client=fake),
    )
    assert [(item.category, item.category_source) for item in result] == [
        ("Groceries", "user"), ("Shopping", "cache"), ("Food & Dining", "rule"),
    ]
    assert not fake.requests


def test_one_unique_batch_has_only_merchants_and_categories(config, tmp_path):
    fake = FakeClient('{"unknown cafe":"Food & Dining","unknown shop":"Shopping"}')
    originals = [transaction("Unknown Cafe"), transaction(" unknown   CAFE "),
                 transaction("Unknown Shop"), transaction("Swiggy")]
    result = categorize_transactions(
        originals, config, cache=MerchantCache(tmp_path / "cache.json"),
        llm=MerchantClassifier(client=fake),
    )
    assert [item.category for item in result] == [
        "Food & Dining", "Food & Dining", "Shopping", "Food & Dining",
    ]
    assert [item.category_source for item in result] == ["llm", "llm", "llm", "rule"]
    assert all(item.category is None for item in originals)
    assert len(fake.requests) == 1
    payload = json.loads(fake.requests[0]["messages"][-1]["content"])
    assert payload == {
        "merchants": ["unknown cafe", "unknown shop"], "categories": config.categories,
    }
    request = json.dumps(fake.requests)
    assert "987.65" not in request and "2026-04-03" not in request
    assert "PRIVATE DESCRIPTION" not in request


@pytest.mark.parametrize("response", [
    '{"mystery":"Invalid Category"}', '{}', 'not json', '["Shopping"]',
    '{"mystery":42}',
])
def test_invalid_llm_response_falls_back_and_is_cached(config, tmp_path, response):
    cache_path = tmp_path / "cache.json"
    fake = FakeClient(response)
    first = categorize_transactions(
        [transaction("Mystery")], config, cache=MerchantCache(cache_path),
        llm=MerchantClassifier(client=fake),
    )
    assert (first[0].category, first[0].category_source) == ("Other", "fallback")
    second = categorize_transactions(
        [transaction("Mystery")], config, cache=MerchantCache(cache_path),
        llm=MerchantClassifier(client=fake),
    )
    assert (second[0].category, second[0].category_source) == ("Other", "cache")
    assert len(fake.requests) == 1


def test_llm_failure_falls_back_without_logging_private_data(config, tmp_path, caplog, capsys):
    fake = FakeClient(error=RuntimeError("PRIVATE DESCRIPTION 987.65"))
    result = categorize_transactions(
        [transaction("Mystery")], config, cache=MerchantCache(tmp_path / "cache.json"),
        llm=MerchantClassifier(client=fake),
    )
    assert (result[0].category, result[0].category_source) == ("Other", "fallback")
    assert not caplog.records
    assert capsys.readouterr() == ("", "")


def test_rule_match_and_empty_input_never_use_llm(config, tmp_path):
    fake = FakeClient(error=AssertionError("Unexpected API call"))
    kwargs = {"cache": MerchantCache(tmp_path / "cache.json"),
              "llm": MerchantClassifier(client=fake)}
    result = categorize_transactions([transaction("SWIGGY Bengaluru")], config, **kwargs)
    assert (result[0].category, result[0].category_source) == ("Food & Dining", "rule")
    assert categorize_transactions([], config, **kwargs) == []
    assert not fake.requests


def test_sample_second_run_makes_zero_llm_calls(config, tmp_path):
    transactions = ingest_csv("data/sample_transactions.csv").transactions
    cache_path = tmp_path / "merchant_cache.json"
    # A deterministic fake response exercises the real batch and persistence path.
    fake = FakeClient(json.dumps({
        "greenview apartments": "Housing",
        "airtel broadband": "Utilities",
        "cedar systems payroll": "Income",
        "fresh mart": "Groceries",
        "bigbasket": "Groceries",
        "third wave coffee": "Food & Dining",
        "namma metro": "Transport",
        "apollo pharmacy": "Health",
        "pvr cinemas": "Entertainment",
        "crossword": "Shopping",
        "harbor workshop": "Other",
    }))
    first = categorize_transactions(
        transactions, config, cache=MerchantCache(cache_path),
        llm=MerchantClassifier(client=fake),
    )
    assert len(first) == 200
    assert all(item.category in config.categories and item.category_source for item in first)
    assert len(fake.requests) == 1
    assert next(item.category for item in first if item.merchant == "Cedar Systems Payroll") == "Income"
    second_client = FakeClient(error=AssertionError("Unexpected second-run API call"))
    second = categorize_transactions(
        transactions, config, cache=MerchantCache(cache_path),
        llm=MerchantClassifier(client=second_client),
    )
    assert [item.category for item in second] == [item.category for item in first]
    assert all(item.category_source == "cache" for item in second)
    assert not second_client.requests


def test_removed_category_in_cache_does_not_override_rules(config, tmp_path):
    cache = MerchantCache(tmp_path / "cache.json")
    cache.remember({"swiggy": "Obsolete"})
    result = categorize_transactions([transaction("Swiggy")], config, cache=cache)
    assert (result[0].category, result[0].category_source) == ("Food & Dining", "rule")


def test_cli_prints_counts_and_second_run_uses_no_llm(monkeypatch, tmp_path, capsys):
    from agents.categorizer import main

    fake = FakeClient('{"mystery":"Shopping"}')
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    monkeypatch.setattr("utils.llm.OpenAI", lambda **kwargs: fake)
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Amount,Merchant,Description\n03/04/2026,-30,Swiggy,secret\n"
        "04/04/2026,-50,Mystery,secret\n"
    )
    monkeypatch.setattr("sys.argv", [
        "categorizer", str(path), "--cache", str(tmp_path / "cache.json"), "--month-first",
    ])
    main()
    first_output = capsys.readouterr().out
    assert "Categorized transactions: 2" in first_output
    assert "LLM batch calls: 1" in first_output
    assert "Shopping" in first_output and "Food & Dining" in first_output
    assert "secret" not in first_output and "Swiggy" not in first_output
    main()
    assert "LLM batch calls: 0" in capsys.readouterr().out
    assert len(fake.requests) == 1


def test_missing_credentials_uses_fallback(config, tmp_path, monkeypatch):
    monkeypatch.setattr("utils.llm.load_dotenv", lambda **kwargs: None)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    def missing_key(**kwargs):
        raise RuntimeError("Missing API key")

    monkeypatch.setattr("utils.llm.OpenAI", missing_key)
    llm = MerchantClassifier()
    result = categorize_transactions(
        [transaction("Mystery")], config, cache=MerchantCache(tmp_path / "cache.json"), llm=llm
    )
    assert (result[0].category, result[0].category_source) == ("Other", "fallback")
    assert llm.batch_calls == 0
    assert llm.last_error

def test_failed_batch_retries_only_unresolved(config, tmp_path):
    cache = MerchantCache(tmp_path / "cache.json")
    rows = [transaction("Mystery"), transaction("Swiggy")]
    first = categorize_result(rows, config, cache=cache, llm=MerchantClassifier(client=FakeClient(error=TimeoutError())))
    assert first.warnings and first.transactions[0].category_source == "fallback"
    fake = FakeClient('{"mystery":"Shopping"}')
    second = categorize_result(rows, config, cache=cache, llm=MerchantClassifier(client=fake))
    assert len(fake.requests) == 1
    assert [(t.category,t.category_source) for t in second.transactions] == [("Shopping","llm"),("Food & Dining","cache")]

def test_description_fallback_stays_local(tmp_path, config):
    rows = ingest_csv(b"Date,Amount,Description\n2026-04-03,-40,private memo\n").transactions
    fake = FakeClient()
    result = categorize_transactions(rows, config, cache=MerchantCache(tmp_path / "cache.json"),
                                     llm=MerchantClassifier(client=fake))
    assert not fake.requests and result[0].category == "Other"
