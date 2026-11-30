"""Categorize transactions through corrections, cache, rules, then one LLM batch."""

from pathlib import Path

import pandas as pd

from models.schemas import CategorizationResult, ModeConfig, Transaction, load_config
from utils.cache import CacheError, MerchantCache, merchant_key
from utils.llm import InvalidResponse, LLMError, MerchantClassifier


def categorize_transactions(
    transactions: list[Transaction], config: ModeConfig, *,
    corrections: dict[str, str] | None = None, known_categories: dict[str, str] | None = None,
    cache: MerchantCache | None = None, llm: MerchantClassifier | None = None, allow_llm: bool = True,
) -> CategorizationResult:
    """Resolve browser mappings in memory. An explicit CLI cache retains legacy persistence."""
    if not transactions:
        return CategorizationResult(transactions=[])
    if "Other" not in config.categories:
        raise ValueError("Configuration must include the fallback category Other.")
    overrides = {merchant_key(k): v for k, v in (corrections or {}).items()}
    known = {merchant_key(k): v for k, v in (known_categories or {}).items()}
    resolved: dict[str, tuple[str, str]] = {}
    pending: list[str] = []
    api_merchants = {t.merchant_key for t in transactions if not t.merchant_from_description}
    rules = sorted(config.rules.items(), key=lambda item: len(item[0]), reverse=True)
    for key in dict.fromkeys(item.merchant_key for item in transactions):
        match = None
        if overrides.get(key) in config.categories:
            match = (overrides[key], "user")
        elif known.get(key) in config.categories:
            match = (known[key], "cache")
        elif cache is not None:
            match = cache.lookup(key, config.categories)
        if match is None:
            category = next((value for keyword, value in rules if keyword in key), None)
            match = (category, "rule") if category is not None else None
        if match is None:
            if allow_llm and key in api_merchants:
                pending.append(key)
            else:
                resolved[key] = ("Other", "fallback")
        else:
            resolved[key] = match
    warnings = []
    if len(pending) > 100:
        warnings.append("Only the first 100 unmatched merchants were classified. The rest use Other.")
        resolved.update({key: ("Other", "fallback") for key in pending[100:]})
        pending = pending[:100]
    failed = False
    if pending:
        llm = llm if llm is not None else MerchantClassifier()
        try:
            response = llm.classify(pending, config.categories)
            predictions = {merchant_key(key): value for key, value in response.root.items()}
        except InvalidResponse:
            predictions = {}
        except LLMError:
            failed = True
            warnings.append("Merchant classification was unavailable. Unmatched merchants use Other for this run and will be retried.")
            predictions = {}
        for key in pending:
            category = predictions.get(key)
            resolved[key] = (category, "llm") if category in config.categories else ("Other", "fallback")
    answered = set(pending) if not failed else set()
    if cache is not None:
        cache.remember({key: value for key, (value, source) in resolved.items()
                        if source == "rule" or key in answered})
    return CategorizationResult(warnings=warnings, transactions=[
        item.model_copy(update={"category": resolved[item.merchant_key][0],
                                "category_source": resolved[item.merchant_key][1]})
        for item in transactions
    ])


def main() -> None:
    """Run CSV categorization and print aggregated category and provenance counts."""
    import argparse

    from agents.ingestion import IngestionError, ingest_csv

    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Print aggregate categorization counts.")
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--month-first", action="store_true")
    parser.add_argument("--cache", type=Path, default=root / "data" / "merchant_cache.json")
    arguments = parser.parse_args()
    llm = MerchantClassifier()
    try:
        config = load_config(root / "config" / "personal.yaml")
        ingestion = ingest_csv(arguments.csv_path, day_first=not arguments.month_first)
        result = categorize_transactions(
            ingestion.transactions, config, cache=MerchantCache(arguments.cache), llm=llm
        )
    except (IngestionError, CacheError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    transactions = result.transactions
    frame = pd.DataFrame(
        [{"category": item.category, "source": item.category_source} for item in transactions],
        columns=["category", "source"],
    )
    print(f"Categorized transactions: {len(transactions)}")
    print("Category counts")
    print(frame["category"].value_counts().reindex(config.categories, fill_value=0).to_string())
    print("Source counts")
    print(frame["source"].value_counts().reindex(["rule", "cache", "llm", "user", "fallback"], fill_value=0).to_string())
    print(f"LLM batch calls: {llm.batch_calls}")
    for warning in ingestion.warnings + result.warnings:
        print(warning)
    if llm.last_error:
        print(llm.last_error)


if __name__ == "__main__":
    main()
