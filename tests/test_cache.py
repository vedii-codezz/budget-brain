from concurrent.futures import ThreadPoolExecutor
import json

import pytest

from utils.cache import CacheError, MerchantCache


def test_cache_and_corrections_are_separate_and_persist(tmp_path):
    path = tmp_path / "merchant_cache.json"
    cache = MerchantCache(path)
    cache.remember({"  SOME   Cafe ": "Other"})
    cache.correct("SOME CAFE", "Food & Dining", ["Other", "Food & Dining"])
    assert json.loads(path.read_text()) == {"some cafe": "Other"}
    assert json.loads(cache.corrections_path.read_text()) == {"some cafe": "Food & Dining"}
    reloaded = MerchantCache(path)
    assert reloaded.lookup(" Some Cafe ", ["Other", "Food & Dining"]) == ("Food & Dining", "user")


def test_invalid_correction_is_rejected(tmp_path):
    cache = MerchantCache(tmp_path / "cache.json")
    with pytest.raises(ValueError):
        cache.correct("cafe", "Made up", ["Other"])
    assert not cache.corrections_path.exists()


def test_corrupt_cache_error_preserves_file_and_hides_values(tmp_path):
    path = tmp_path / "cache.json"
    path.write_text("SECRET bad JSON")
    with pytest.raises(CacheError) as error:
        MerchantCache(path).remember({"cafe": "Other"})
    assert "SECRET" not in str(error.value)
    assert path.read_text() == "SECRET bad JSON"


def test_concurrent_cache_updates_are_merged(tmp_path):
    path = tmp_path / "cache.json"

    def save(index):
        MerchantCache(path).remember({f"merchant {index}": "Other"})

    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(save, range(12)))
    assert json.loads(path.read_text()) == {f"merchant {index}": "Other" for index in range(12)}
