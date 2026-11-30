import csv
import re
from io import BytesIO, StringIO
from pathlib import Path
from typing import BinaryIO

import pandas as pd

from models.schemas import IngestionResult, SkippedRow, Transaction


class IngestionError(ValueError):
    """The CSV could not be read as a transaction statement."""


MAX_CSV_BYTES = 5 * 1024 * 1024

COLUMN_ALIASES = {
    "date": ("transactiondate", "date", "posteddate", "postingdate", "valuedate",
             "bookingdate", "transdate"),
    "amount": ("amount", "transactionamount", "netamount", "signedamount"),
    "merchant": ("merchant", "merchantname", "payee", "counterparty"),
    "description": ("description", "transactiondescription", "details", "narration",
                    "memo", "particulars", "transactiondetails", "remarks"),
    "debit": ("debit", "debitamount", "withdrawal", "withdrawals", "withdrawalamount",
              "moneyout"),
    "credit": ("credit", "creditamount", "deposit", "deposits", "depositamount",
               "moneyin"),
}


def _detect_columns(headers: list[str]) -> dict[str, int]:
    normalized = [re.sub(r"[^a-z0-9]", "", header.casefold()) for header in headers]
    columns = {
        field: normalized.index(alias)
        for field, aliases in COLUMN_ALIASES.items()
        if (alias := next((name for name in aliases if name in normalized), None))
    }
    if "date" not in columns or not columns.keys() & {"amount", "debit", "credit"}:
        raise IngestionError("CSV needs a date column and an amount, debit, or credit column.")
    if not columns.keys() & {"merchant", "description"}:
        raise IngestionError("CSV needs a merchant or description column.")
    return columns


def _read_rows(csv_file: BinaryIO) -> tuple[pd.DataFrame, list[SkippedRow], dict[int, dict]]:
    rows = []
    row_numbers = []
    rejected = []
    raw_rows = {}
    try:
        content = csv_file.read(MAX_CSV_BYTES + 1)
        if len(content) > MAX_CSV_BYTES:
            raise IngestionError("CSV exceeds 5 MiB. Export a shorter date range.")
        stream = StringIO(content.decode("utf-8-sig"), newline="")
        reader = csv.reader(stream, strict=True)
        header_row = next((row for row in reader if any(cell.strip() for cell in row)), None)
        if header_row is None:
            raise IngestionError("CSV is empty. Export a header and at least one transaction.")
        columns = _detect_columns(header_row)
        while True:
            row_number = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            if not row:
                continue
            if len(rows) + len(rejected) >= 5000:
                raise IngestionError("CSV exceeds 5,000 rows. Export a shorter date range.")
            if len(row) != len(header_row):
                rejected.append(SkippedRow(
                    row_number=row_number, reason="Wrong number of columns",
                    raw={"headers": header_row, "values": row},
                ))
                continue
            raw_rows[row_number] = dict(zip(header_row, row))
            rows.append({field: row[index] for field, index in columns.items()})
            row_numbers.append(row_number)
    except (UnicodeDecodeError, csv.Error):
        raise IngestionError("CSV could not be read. Use a UTF-8 CSV with valid quoting.") from None

    if not rows and not rejected:
        raise IngestionError("CSV contains no transaction rows. Include at least one transaction below the header.")
    return (pd.DataFrame(rows, index=row_numbers, columns=list(columns), dtype="string"),
            rejected, raw_rows)


def _parse_amount(values: pd.Series) -> pd.Series:
    cleaned = values.str.replace(r"[$€£₹]", "", regex=True).str.strip()
    cleaned = cleaned.str.replace("−", "-", regex=False)
    cleaned = cleaned.str.replace(r"^\(([^+-]+)\)$", r"-\1", regex=True)
    cleaned = cleaned.str.replace(r"^(\d[\d,.]*)-$", r"-\1", regex=True)
    # Check grouping before discarding thousands separators.
    valid = cleaned.str.fullmatch(
        r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d+)?"
    )
    amounts = pd.to_numeric(
        cleaned.where(valid).str.replace(",", "", regex=False), errors="coerce"
    ).astype("float64")
    return amounts.replace([float("inf"), float("-inf")], float("nan"))


def _normalize_amount(frame: pd.DataFrame) -> pd.Series:
    if "amount" in frame:
        return _parse_amount(frame["amount"])

    blank = pd.Series("", index=frame.index, dtype="string")
    debit = _parse_amount(frame.get("debit", blank).str.strip().replace("", "0")).abs()
    credit = _parse_amount(frame.get("credit", blank).str.strip().replace("", "0")).abs()
    usable = (debit.ne(0) | credit.ne(0)) & ~(debit.ne(0) & credit.ne(0))
    return (credit - debit).where(usable)


def _normalize_dates(values: pd.Series, day_first: bool) -> pd.Series:
    dates = {}
    # Parse each distinct value separately to preserve its local calendar date.
    for value in values.unique():
        year_first = bool(re.match(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:$|[ T])", value))
        parsed = pd.to_datetime(
            value, format="mixed", dayfirst=day_first and not year_first, errors="coerce"
        )
        dates[value] = parsed.date() if pd.notna(parsed) else None
    return values.map(dates)


def ingest_csv(
    csv_file: BinaryIO | bytes | Path | str, *, source: str | None = None,
    day_first: bool = True,
) -> IngestionResult:
    """Normalize a UTF-8 CSV. Amount columns use the BudgetBrain sign convention."""
    if isinstance(csv_file, (str, Path)):
        path = Path(csv_file)
        try:
            with path.open("rb") as stream:
                return ingest_csv(stream, source=source or path.name, day_first=day_first)
        except OSError:
            raise IngestionError("CSV file could not be opened. Check its path and permissions.") from None
    filename = source or getattr(csv_file, "name", None)
    if filename and Path(filename).suffix.lower() != ".csv":
        raise IngestionError("Unsupported file type. Export the statement as a .csv file.")
    if isinstance(csv_file, bytes):
        csv_file = BytesIO(csv_file)
    frame, rejected, raw_rows = _read_rows(csv_file)
    source = source or Path(str(getattr(csv_file, "name", "csv"))).name
    blank = pd.Series("", index=frame.index, dtype="string")
    merchant = frame.get("merchant", blank).str.replace(r"\s+", " ", regex=True).str.strip()
    merchant = merchant.replace("", pd.NA)
    description = frame.get("description", blank)
    description = description.mask(description.str.strip().eq(""), pd.NA)
    frame["merchant"] = merchant.fillna(description).str.replace(
        r"\s+", " ", regex=True
    ).str.strip()
    frame["merchant_from_description"] = merchant.isna()
    frame["description"] = description.fillna(merchant)
    frame["date"] = _normalize_dates(frame["date"].str.strip(), day_first)
    frame["amount"] = _normalize_amount(frame)

    reasons = pd.Series(pd.NA, index=frame.index, dtype="string")
    reasons = reasons.mask(frame["merchant"].isna(), "Missing merchant and description")
    reasons = reasons.mask(frame["amount"].isna(), "Invalid amount")
    reasons = reasons.mask(frame["date"].isna(), "Invalid date")
    rejected.extend(
        SkippedRow(row_number=row, reason=reason, raw=raw_rows[row])
        for row, reason in reasons.dropna().items()
    )

    fields = ["date", "amount", "merchant", "description", "merchant_from_description"]
    valid = frame.loc[reasons.isna(), fields]
    unique = valid.drop_duplicates(subset=["date", "amount", "description"])
    transactions = [
        Transaction(**record, source=source) for record in unique.to_dict(orient="records")
    ]
    warnings = []
    duplicates = len(valid) - len(unique)
    if duplicates:
        warnings.append(f"Removed {duplicates} duplicate row(s).")
    if rejected:
        warnings.append(f"Skipped {len(rejected)} row(s).")
    return IngestionResult(
        transactions=transactions,
        skipped_rows=sorted(rejected, key=lambda issue: issue.row_number),
        warnings=warnings,
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Print a private, count-only ingestion summary.")
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--month-first", action="store_true")
    arguments = parser.parse_args()
    try:
        result = ingest_csv(arguments.csv_path, day_first=not arguments.month_first)
    except IngestionError as error:
        parser.exit(1, f"{error}\n")
    print(f"Clean transactions: {len(result.transactions)}")
    print(f"Skipped rows: {len(result.skipped_rows)}")
    for warning in result.warnings:
        print(warning)
