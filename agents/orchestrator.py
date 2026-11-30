"""Run the fixed pipeline and retain every completed result."""
from contextlib import nullcontext
from pathlib import Path
from typing import BinaryIO, Callable, ContextManager

from agents.advisor import advise
from agents.analyst import analyze
from agents.categorizer import categorize_transactions
from agents.forecaster import forecast
from agents.ingestion import IngestionError, ingest_csv
from models.schemas import ModeConfig, Report, StepError, load_config
from utils.cache import MerchantCache
from utils.llm import MerchantClassifier


def run_report(source: BinaryIO | Path | bytes | str, *, config_path: Path = Path(__file__).resolve().parents[1] / "config/personal.yaml",
               config: ModeConfig | None = None, cache: MerchantCache | None = None, llm: MerchantClassifier | None = None,
               progress: Callable[[str], ContextManager] = lambda _: nullcontext()) -> Report:
    """Report failures at their originating step and keep successful outputs."""
    report = Report()
    step = "Configuration"
    try:
        config = config or load_config(config_path)
        report.currency = config.currency
        for step in ("Ingestion", "Categorizer", "Analyst", "Forecaster", "Advisor"):
            warnings = []
            with progress(step):
                if step == "Ingestion":
                    report.ingestion = ingest_csv(source)
                    if not report.ingestion.transactions:
                        raise IngestionError("Every row was skipped. Check dates, numeric amounts, merchant names and column counts.")
                    warnings = report.ingestion.warnings
                elif step == "Categorizer":
                    categorized = categorize_transactions(report.ingestion.transactions, config, cache=cache, llm=llm)
                    report.transactions = categorized.transactions
                    warnings = categorized.warnings
                elif step == "Analyst":
                    report.analysis = analyze(categorized.transactions, config.budgets)
                elif step == "Forecaster":
                    report.forecast = forecast(report.analysis, categorized.transactions, config.budgets)
                else:
                    report.advice = advise(report.analysis, report.forecast, config, llm)
                    warnings = report.advice.warnings
            report.warnings.extend(StepError(step=step, message=w) for w in warnings)
    except Exception as error:
        message = str(error) if isinstance(error, IngestionError) else f"The {step.lower()} step could not finish."
        report.errors.append(StepError(step=step, message=message))
    return report

def refresh_numbers(report: Report, config: ModeConfig, *, cache: MerchantCache | None = None) -> None:
    """Recompute local report fields, resolving merchants only after correction changes."""
    report.advice_outdated = True
    if cache is not None:
        categorized = categorize_transactions(report.ingestion.transactions, config, cache=cache, allow_llm=False)
        report.transactions = categorized.transactions
    report.analysis = analyze(report.transactions, config.budgets)
    report.forecast = forecast(report.analysis, report.transactions, config.budgets)
    report.errors = [e for e in report.errors if e.step not in {"Analyst", "Forecaster"}]


def refresh_advice(report: Report, config: ModeConfig) -> None:
    """Replace only the Advisor result and its diagnostics."""
    result = advise(report.analysis, report.forecast, config)
    report.errors = [e for e in report.errors if e.step != "Advisor"]
    report.warnings = [w for w in report.warnings if w.step != "Advisor"]
    report.warnings.extend(StepError(step="Advisor", message=w) for w in result.warnings)
    if result.insights or report.advice is None:
        report.advice = result
    report.advice_outdated = report.advice_outdated and not result.insights
