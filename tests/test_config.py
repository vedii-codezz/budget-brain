from pathlib import Path

import pytest

from models.schemas import load_config


@pytest.mark.parametrize("extra", [
    "rules: {cafe: Missing}",
    "budgets: {Missing: 10}",
    "budgets: {Other: -1}",
    "categories: [Other, Other]",
    "advisor: {tone: friendly, max_insights: 9}",
])
def test_invalid_config_has_a_clear_error(tmp_path: Path, extra: str):
    path = tmp_path / "mode.yaml"
    path.write_text(
        "mode: personal\ncurrency: INR\ncategories: [Other]\n"
        "advisor: {tone: friendly, max_insights: 6}\n" + extra
    )
    with pytest.raises(ValueError, match="Invalid configuration"):
        load_config(path)


def test_optional_budgets_and_nonpersonal_mode(tmp_path: Path):
    path = tmp_path / "mode.yaml"
    path.write_text(
        "mode: organization\ncurrency: INR\ncategories: [Other]\n"
        "advisor: {tone: formal, max_insights: 4}\n"
    )
    config = load_config(path)
    assert config.mode == "organization"
    assert config.budgets == {}
    assert config.advisor.max_insights == 4
