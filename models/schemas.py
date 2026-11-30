from datetime import date
import hashlib
import json
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, Field, FiniteFloat, RootModel, StrictStr, ValidationError, model_validator


class Transaction(BaseModel):
    id: str = ""
    date: date
    amount: FiniteFloat
    merchant: str
    merchant_from_description: bool = False
    description: str
    category: str | None = None
    category_source: Literal["rule", "cache", "llm", "user", "fallback"] | None = None
    source: str

    @model_validator(mode="after")
    def identify_transaction(self) -> "Transaction":
        """Derive identity from the documented deduplication fields."""
        payload = [self.date.isoformat(), 0.0 if self.amount == 0 else self.amount,
                   self.description]
        self.id = hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()
        return self

    @property
    def merchant_key(self) -> str:
        """Return a normalized matching key while preserving the display name."""
        return " ".join(self.merchant.casefold().split())


class SkippedRow(BaseModel):
    row_number: int
    reason: str
    raw: dict[str, str | list[str]] = Field(repr=False)


class IngestionResult(BaseModel):
    transactions: list[Transaction]
    skipped_rows: list[SkippedRow] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CategorizationResult(BaseModel):
    transactions: list[Transaction]
    warnings: list[str] = Field(default_factory=list)


class MerchantCategories(RootModel[dict[str, StrictStr]]):
    """Validated JSON mapping returned by the merchant classifier."""


BudgetLimit = Annotated[FiniteFloat, Field(ge=0)]


class AdvisorConfig(BaseModel):
    tone: str = Field(min_length=1)
    max_insights: int = Field(ge=4, le=6)


class ModeConfig(BaseModel):
    mode: str
    currency: str
    categories: list[str]
    budgets: dict[str, BudgetLimit] = Field(default_factory=dict)
    rules: dict[str, str] = Field(default_factory=dict)
    advisor: AdvisorConfig

    @model_validator(mode="after")
    def validate_categories(self) -> "ModeConfig":
        allowed = set(self.categories)
        if not allowed or len(allowed) != len(self.categories) or any(
            not category.strip() for category in allowed
        ):
            raise ValueError("Categories must be nonempty and unique.")
        if (self.budgets.keys() | set(self.rules.values())) - allowed:
            raise ValueError("Budget limits and merchant rules must use configured categories.")
        if any(not keyword.strip() or keyword != keyword.lower() for keyword in self.rules):
            raise ValueError("Rule keywords must be nonempty and lowercase.")
        return self


def load_config(path: Path | str) -> ModeConfig:
    """Load a mode file and report invalid settings without exposing its values."""
    try:
        return ModeConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    except ValidationError as error:
        locations = [ ".".join(str(part) for part in item["loc"]) or "config"
                      for item in error.errors()]
        raise ValueError("Invalid configuration. Check " + ", ".join(locations) +
                         " and category references.") from None
    except (OSError, UnicodeError, yaml.YAMLError):
        raise ValueError("Invalid configuration. Provide a readable UTF-8 YAML file.") from None


class CategorySpend(BaseModel):
    category: str
    total: FiniteFloat
    pct_of_spend: FiniteFloat


class MonthlyTotals(BaseModel):
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    income: FiniteFloat
    spending: FiniteFloat
    by_category: dict[str, FiniteFloat]


class MonthOverMonth(BaseModel):
    category: str
    change_pct: FiniteFloat | None


class MerchantSpend(BaseModel):
    merchant: str
    total: FiniteFloat
    count: int


class RecurringCandidate(BaseModel):
    merchant: str
    avg_amount: FiniteFloat
    count: int
    est_period_days: FiniteFloat


class BudgetActual(BaseModel):
    category: str
    limit: BudgetLimit
    actual: FiniteFloat
    remaining: FiniteFloat
    over: bool


class AnalysisResult(BaseModel):
    total_income: FiniteFloat
    total_spending: FiniteFloat
    net: FiniteFloat
    savings_rate: FiniteFloat | None
    by_category: list[CategorySpend]
    monthly: list[MonthlyTotals]
    mom_change: list[MonthOverMonth]
    top_merchants: list[MerchantSpend]
    recurring: list[RecurringCandidate]
    budget_vs_actual: list[BudgetActual]


class CategoryForecast(BaseModel):
    category: str
    projected_month_end: FiniteFloat
    projected_next_month: FiniteFloat
    overspend_risk: bool
    method: str


class ForecastResult(BaseModel):
    per_category: list[CategoryForecast]


class Insight(BaseModel):
    title: str
    detail: str
    category: str | None = None
    severity: Literal["info", "warning", "good"]


class AdviceDraft(BaseModel):
    insights: list[Insight] = Field(min_length=4, max_length=6)


class AdviceResult(BaseModel):
    insights: list[Insight] = Field(default_factory=list, max_length=6)
    warnings: list[str] = Field(default_factory=list)


class StepError(BaseModel):
    step: str
    message: str


class Report(BaseModel):
    transactions: list[Transaction] = Field(default_factory=list)
    advice_outdated: bool = False
    currency: str = ""
    warnings: list[StepError] = Field(default_factory=list)
    ingestion: IngestionResult | None = None
    analysis: AnalysisResult | None = None
    forecast: ForecastResult | None = None
    advice: AdviceResult | None = None
    errors: list[StepError] = Field(default_factory=list)
