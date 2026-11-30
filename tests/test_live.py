import os

import pytest

from utils.llm import MerchantClassifier


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="Set RUN_LIVE=1 to contact OpenRouter")
def test_fake_merchants_live_json_shape():
    merchants = ["fictional acorn cafe", "imaginary moon market"]
    categories = ["Dining", "Groceries", "Other"]
    mapping = MerchantClassifier().classify(merchants, categories).root
    assert set(mapping) == set(merchants)
    assert set(mapping.values()) <= set(categories)
