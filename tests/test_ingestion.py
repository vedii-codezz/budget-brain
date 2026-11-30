from datetime import date
from io import BytesIO
from pathlib import Path

import pytest

from agents.ingestion import IngestionError, ingest_csv
from models.schemas import IngestionResult, load_config


def test_normalizes_signed_amounts_and_uses_description_as_merchant():
    result = ingest_csv(BytesIO(
        b'Posted Date,Transaction Amount,Details\n'
        b'2026-07-01,"($1,234.50)", Market \n'
        b'07/02/2026,2500.00,Payroll\n'
    ), source="bank.csv")
    first, second = result.transactions
    assert first.model_dump(mode="json", exclude={"id", "category_source", "merchant_from_description"}) == {
        "date": "2026-07-01", "amount": -1234.5, "merchant": "Market",
        "description": " Market ", "category": None, "source": "bank.csv",
    }
    assert (second.date, second.amount) == (date(2026, 2, 7), 2500)


def test_debit_and_credit_set_direction():
    result = ingest_csv(BytesIO(
        b'Transaction Date,Debit,Credit,Merchant\n'
        b'21/07/2026,-14.25,,Cafe\n22/07/2026,,45,Shop\n'
    ), day_first=True)
    assert [item.amount for item in result.transactions] == [-14.25, 45]
    assert result.transactions[0].description == "Cafe"


def test_reports_rejected_rows_and_removes_normalized_duplicates():
    result = ingest_csv(BytesIO(
        b'Date,Amount,Description\n'
        b'2026-07-01,-5,Cafe\n01/07/2026,-5.00,Cafe\n'
        b'bad,7,Private merchant\n2026-07-02,oops,Cafe\n'
        b'2026-07-02,1,Cafe,extra\n2026-07-03,-2,Tea\n'
    ))
    assert len(result.transactions) == 2
    assert result.warnings == ["Removed 1 duplicate row(s).", "Skipped 3 row(s)."]
    assert [(issue.row_number, issue.reason) for issue in result.skipped_rows] == [
        (4, "Invalid date"), (5, "Invalid amount"), (6, "Wrong number of columns"),
    ]
    assert result.skipped_rows[0].raw["Description"] == "Private merchant"


def test_rejects_ambiguous_debit_and_credit():
    result = ingest_csv(BytesIO(
        b'Date,Debit,Credit,Description\n2026-07-01,3,4,Cafe\n'
    ))
    assert not result.transactions
    assert result.skipped_rows[0].reason == "Invalid amount"


def test_keeps_statement_date_for_transactions_with_timezone_offsets():
    result = ingest_csv(BytesIO(
        b'Date,Amount,Description\n'
        b'2026-07-03T01:00:00+05:30,-3,Cafe\n'
        b'2026-07-04T23:00:00-07:00,-5,Tea\n'
        b'2026-07-05,-8,Market\n'
    ), day_first=True)
    assert [item.date for item in result.transactions] == [
        date(2026, 7, 3), date(2026, 7, 4), date(2026, 7, 5),
    ]


def test_row_number_is_physical_line_after_multiline_description():
    result = ingest_csv(BytesIO(
        b'\xef\xbb\xbf\nDate,Amount,Description\n'
        b'2026-07-01,-5,"Cafe\nLunch"\n2026-07-02,bad,Tea\n'
    ))
    assert result.transactions[0].description == "Cafe\nLunch"
    assert result.skipped_rows[0].row_number == 5


@pytest.mark.parametrize("content", [
    b"", b"Date,Description\n2026-07-01,Cafe\n",
    b'Date,Amount,Description\n2026-07-01,4,"unterminated',
    b"Date,Amount,Description\n",
])
def test_bad_csv_has_a_file_level_error(content):
    with pytest.raises(IngestionError):
        ingest_csv(BytesIO(content))


def test_project_sample_and_mode_config():
    root = Path(__file__).resolve().parents[1]
    config = load_config(root / "config" / "personal.yaml")
    assert config.mode == "personal"
    assert config.currency == "INR"
    assert config.budgets.keys() <= set(config.categories)
    with (root / "data" / "sample_transactions.csv").open("rb") as csv_file:
        result = ingest_csv(csv_file)
    assert len(result.transactions) == 200
    assert len({(item.date.year, item.date.month) for item in result.transactions}) == 4
    assert not result.skipped_rows
    assert not result.warnings


def test_path_and_bytes_have_stable_ids_and_ignore_merchant_for_duplicates(tmp_path):
    content = (
        b"Date,Amount,Merchant,Description\n"
        b"2026-07-01,-50,  SWIGGY   Bengaluru ,Order 123\n"
        b"2026-07-01,-50,Swiggy,Order 123\n"
    )
    path = tmp_path / "bank.csv"
    path.write_bytes(content)
    result = ingest_csv(path)
    assert len(result.transactions) == 1
    first = result.transactions[0]
    assert first.merchant == "SWIGGY Bengaluru"
    assert first.merchant_key == "swiggy bengaluru"
    assert first.source == "bank.csv"
    assert first.category_source is None
    assert first.id == ingest_csv(content).transactions[0].id
    assert first.id != ingest_csv(content.replace(b"-50", b"-51")).transactions[0].id


def test_indian_grouping_and_invalid_rows_do_not_leak_to_logs(caplog, capsys):
    result = ingest_csv(
        'Date,Amount,Description\n2026-07-01,"₹1,25,000.00",Salary\n'
        'bad,-30,SECRET MERCHANT\n'.encode()
    )
    assert result.transactions[0].amount == 125000
    assert result.skipped_rows[0].raw["Description"] == "SECRET MERCHANT"
    assert "SECRET MERCHANT" not in repr(result)
    assert not caplog.records
    assert capsys.readouterr() == ("", "")


def test_all_malformed_width_rows_are_reported():
    result = ingest_csv(b"Date,Amount,Description\n2026-07-01,2,Cafe,extra\n")
    assert not result.transactions
    assert result.skipped_rows[0].row_number == 2


def test_all_income_and_structured_json_roundtrip():
    result = ingest_csv(
        b"Date,Amount,Description\n2026-07-01,65000,Salary\n2026-07-02,+250,Refund\n"
    )
    assert [transaction.amount for transaction in result.transactions] == [65000, 250]
    assert IngestionResult.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize("amount", ["NaN", "inf", "12,34", "1.234,50", ""])
def test_invalid_amount_is_skipped(amount):
    result = ingest_csv(f'Date,Amount,Description\n2026-07-01,"{amount}",Cafe\n'.encode())
    assert not result.transactions
    assert result.skipped_rows[0].reason == "Invalid amount"


def test_missing_path_raises_friendly_error(tmp_path):
    with pytest.raises(IngestionError, match="could not be opened"):
        ingest_csv(tmp_path / "missing.csv")


@pytest.mark.parametrize("day_first, expected", [
    (True, date(2026, 4, 3)), (False, date(2026, 3, 4)),
])
def test_date_preference_preserves_iso_dates(day_first, expected):
    result = ingest_csv(
        b"Date,Amount,Description\n03/04/2026,-5,Cafe\n2026-04-03,-8,Tea\n",
        day_first=day_first,
    )
    assert [item.date for item in result.transactions] == [expected, date(2026, 4, 3)]


def test_default_is_day_first():
    result = ingest_csv(b"Date,Amount,Description\n03/04/2026,-5,Cafe\n")
    assert result.transactions[0].date == date(2026, 4, 3)


@pytest.mark.parametrize("value", ["2026/04/03", "2026.04.03"])
def test_year_first_dates_keep_their_meaning(value):
    result = ingest_csv(f"Date,Amount,Description\n{value},-5,Cafe\n".encode())
    assert result.transactions[0].date == date(2026, 4, 3)
