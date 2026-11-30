"""Local merchant mappings with separate, higher-priority user corrections."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from filelock import FileLock, Timeout
from pydantic import ValidationError

from models.schemas import MerchantCategories


DEFAULT_CACHE_PATH = Path(__file__).resolve().parents[1] / "data" / "merchant_cache.json"


class CacheError(ValueError):
    """A mapping file could not be accessed safely."""


def merchant_key(merchant: str) -> str:
    """Normalize case and whitespace consistently for persistent lookups."""
    return " ".join(merchant.casefold().split())


def _read_mapping(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        values = MerchantCategories.model_validate_json(path.read_text(encoding="utf-8")).root
        return {merchant_key(key): value for key, value in values.items()}
    except (OSError, UnicodeError, ValidationError):
        raise CacheError("Merchant mapping could not be read. Check or restore the JSON file.") from None


def _merge_mapping(path: Path, values: dict[str, str], *, replace: bool = False) -> None:
    temporary_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(str(path) + ".lock", timeout=10):
            merged = {} if replace else _read_mapping(path)
            merged.update({merchant_key(key): value for key, value in values.items()})
            MerchantCategories.model_validate(merged)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
            ) as temporary:
                temporary_path = Path(temporary.name)
                json.dump(merged, temporary, ensure_ascii=False, indent=2)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_path, path)
    except (OSError, Timeout, ValidationError):
        raise CacheError("Merchant mapping could not be saved. Check directory permissions.") from None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


class MerchantCache:
    """Read current mappings and atomically merge updates across processes."""

    def __init__(
        self, path: Path | str = DEFAULT_CACHE_PATH,
        corrections_path: Path | str | None = None,
    ) -> None:
        self.path = Path(path)
        self.corrections_path = (
            Path(corrections_path) if corrections_path is not None
            else self.path.with_name(self.path.stem + "_user_corrections.json")
        )
        if self.path.resolve() == self.corrections_path.resolve():
            raise ValueError("User corrections need their own mapping file.")

    def lookup(
        self, merchant: str, categories: list[str],
    ) -> tuple[str, Literal["user", "cache"]] | None:
        """Resolve corrections before cached classifications using allowed categories."""
        key = merchant_key(merchant)
        for path, source in ((self.corrections_path, "user"), (self.path, "cache")):
            category = _read_mapping(path).get(key)
            if category in categories:
                return category, source
        return None

    def remember(self, mapping: dict[str, str]) -> None:
        """Persist automated classifications while retaining unrelated merchants."""
        if mapping:
            _merge_mapping(self.path, mapping)

    def reset_corrections(self) -> None:
        """Clear saved corrections under the same lock used for edits."""
        _merge_mapping(self.corrections_path, {}, replace=True)

    def correct(self, merchant: str, category: str, categories: list[str]) -> None:
        """Save an allowed user correction separately from automated classifications."""
        if not merchant_key(merchant) or category not in categories:
            raise ValueError("Choose a merchant and a category from the configured list.")
        _merge_mapping(self.corrections_path, {merchant: category})
