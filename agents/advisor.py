"""Advice from explicitly selected statement aggregates."""
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from models.schemas import AdviceResult, AnalysisResult, ForecastResult, ModeConfig
from utils.llm import LLMError, MerchantClassifier

NUMBER = re.compile(r"[+-]?(?:\d[\d,]*(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?\s*%?")


def _grounded(text: str, numbers: list[float], percentages: list[float]) -> bool:
    for match in NUMBER.finditer(text):
        token = match.group().strip()
        try:
            value = Decimal(token.rstrip("%").strip().replace(",", ""))
            candidates = percentages if token.endswith("%") else numbers
            precision = Decimal(1).scaleb(min(value.as_tuple().exponent, 0))
            matches = any(Decimal(str(number)).quantize(precision, rounding=ROUND_HALF_UP)
                          == value for number in candidates)
        except InvalidOperation:
            matches = False
        if not matches:
            return False
    return True


def advise(analysis: AnalysisResult, forecast: ForecastResult, config: ModeConfig,
           llm: MerchantClassifier | None = None) -> AdviceResult:
    """Return grounded insights and safe warnings when advice is unavailable."""
    payload = {key: [row.model_dump() for row in getattr(analysis, key)]
               for key in ("by_category", "mom_change", "budget_vs_actual")}
    payload["forecast"] = [row.model_dump() for row in forecast.per_category]
    numbers, percentages = [], []
    for key in ("by_category", "mom_change", "budget_vs_actual", "forecast"):
        for row in payload[key]:
            for field, value in row.items():
                if type(value) in (float, int):
                    numbers.append(value)
                    if field in ("pct_of_spend", "change_pct"):
                        percentages.append(value)
    try:
        draft = (llm or MerchantClassifier()).advice(payload, config.advisor.tone, config.advisor.max_insights)
    except LLMError:
        return AdviceResult(warnings=["Advice was unavailable or could not be validated."])
    result = AdviceResult()
    for insight in draft.insights[:config.advisor.max_insights]:
        if _grounded(f"{insight.title} {insight.detail}", numbers, percentages):
            result.insights.append(insight)
        else:
            result.warnings.append("An insight was omitted because its figures could not be verified.")
    return result
