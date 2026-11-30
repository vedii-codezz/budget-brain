"""Stateless HTTP interface for the BudgetBrain agents."""
import hmac
import os
from collections import Counter
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, TypeAdapter, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from agents.advisor import advise
from agents.analyst import analyze
from agents.categorizer import categorize_transactions
from agents.forecaster import forecast
from agents.ingestion import IngestionError, ingest_csv
from models.schemas import AnalysisResult, BudgetLimit, ForecastResult, load_config
from utils.llm import MerchantClassifier

ROOT = Path(__file__).resolve().parent
CONFIG = load_config(ROOT / "config/personal.yaml")
CSV_LIMIT = 3_000_000
BODY_LIMIT = 4_400_000
app = FastAPI(title="BudgetBrain")


class MemoryForm(MultiPartParser):
    """The request cap is lower than the threshold for spilling files to disk."""
    spool_max_size = BODY_LIMIT + 1
    max_file_size = BODY_LIMIT + 1


def classifier() -> MerchantClassifier:
    return MerchantClassifier(load_env=False)


@app.middleware("http")
async def guard_api(request: Request, call_next):
    if request.method == "POST" and request.url.path.startswith("/api/"):
        code = os.getenv("DEMO_ACCESS_CODE")
        supplied = request.headers.get("X-Access-Code", "")
        if code and not hmac.compare_digest(code.encode(), supplied.encode()):
            return JSONResponse({"detail": "Enter the demo access code and try again."}, 403)
        # Bound streamed and fixed-length bodies before multipart or JSON parsing.
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > BODY_LIMIT:
                return JSONResponse({"detail": "Request too large. Use a smaller statement or mapping set."}, 413)
            content.extend(chunk)
        request._body = bytes(content)
    try:
        response = await call_next(request)
    except Exception:
        return JSONResponse({"detail": "Processing failed. Check your input and retry."}, 500)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    return JSONResponse({"detail": "Invalid report. Run analysis again before requesting advice."}, 422)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/config")
def config():
    return {"categories": CONFIG.categories, "currency": CONFIG.currency, "budgets": CONFIG.budgets,
            "access_required": bool(os.getenv("DEMO_ACCESS_CODE"))}


def analyze_form(form, llm: MerchantClassifier):
    upload = form.get("file") or form.get("csv")
    if not isinstance(upload, UploadFile) or not (upload.filename or "").lower().endswith(".csv"):
        raise HTTPException(400, "Choose a UTF-8 .csv statement.")
    if upload.size is None or upload.size > CSV_LIMIT:
        raise HTTPException(413, "CSV exceeds 3 MB. Export a shorter date range.")
    try:
        budgets = (TypeAdapter(dict[str, BudgetLimit | None]).validate_json(form["budgets"])
                   if "budgets" in form else CONFIG.budgets)
        overrides, known = [TypeAdapter(dict[str, str]).validate_json(form.get(key, "{}"))
                            for key in ("corrections", "known_categories")]
        month_first = TypeAdapter(bool).validate_python(form.get("month_first", False))
        allow_llm = TypeAdapter(bool).validate_python(form.get("allow_llm", True))
    except (ValidationError, TypeError):
        raise HTTPException(422, "Check the budgets, category mappings and date preference.") from None
    if budgets.keys() - set(CONFIG.categories):
        raise HTTPException(422, "Choose budgets from the configured categories.")
    limits = {k: v for k, v in budgets.items() if v}
    try:
        ingested = ingest_csv(upload.file, source="statement.csv", day_first=not month_first)
    except IngestionError as error:
        raise HTTPException(400, str(error)) from None
    if not ingested.transactions:
        raise HTTPException(400, "Every row was skipped. Check dates, amounts and merchant fields.")
    result = categorize_transactions(ingested.transactions, CONFIG, corrections=overrides,
                                     known_categories=known, llm=llm, allow_llm=allow_llm)
    analysis = analyze(result.transactions, limits)
    predicted = forecast(analysis, result.transactions, limits)
    response = JSONResponse({
        "transactions": [dict(date=t.date.isoformat(), merchant=t.merchant, merchant_key=t.merchant_key,
                              amount=t.amount, category=t.category, category_source=t.category_source)
                         for t in result.transactions],
        "analysis": analysis.model_dump(), "forecast": predicted.model_dump(),
        "warnings": ingested.warnings + result.warnings,
        "skipped_rows": {"count": len(ingested.skipped_rows),
                         "reasons": dict(Counter(row.reason for row in ingested.skipped_rows))},
        "new_categories": {t.merchant_key: t.category for t in result.transactions if t.category_source == "llm"},
    })
    if len(response.body) > BODY_LIMIT:
        raise HTTPException(413, "Report exceeds the response limit. Export a shorter date range.")
    return response


@app.post("/api/analyze")
async def analyze_statement(request: Request, llm: MerchantClassifier = Depends(classifier)):
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        raise HTTPException(415, "Upload a CSV using multipart form data.")
    try:
        form = await MemoryForm(request.headers, request.stream(), max_files=1, max_fields=6).parse()
    except (MultiPartException, ValueError):
        raise HTTPException(400, "Invalid upload. Choose one CSV and try again.") from None
    try:
        return await run_in_threadpool(analyze_form, form, llm)
    finally:
        await form.close()


class AdviceInput(BaseModel):
    analysis: AnalysisResult
    forecast: ForecastResult


@app.post("/api/advice")
def advice(report: AdviceInput, llm: MerchantClassifier = Depends(classifier)):
    return advise(report.analysis, report.forecast, CONFIG, llm)


if "VERCEL" not in os.environ:
    app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="dashboard")
