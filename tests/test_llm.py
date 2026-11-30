import json

import pytest

from tests.fakes import FakeClient
from utils.llm import LLMError, MerchantClassifier


def test_model_environment_and_json_validation(monkeypatch):
    monkeypatch.setenv("OPENROUTER_MODEL", "test-model")
    fake = FakeClient('{"cafe":"Other"}')
    result = MerchantClassifier(client=fake).classify(["cafe"], ["Other"])
    assert result.root == {"cafe": "Other"}
    assert fake.requests[0]["model"] == "test-model"


def test_default_model_and_fenced_json(monkeypatch):
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)
    monkeypatch.setattr("utils.llm.load_dotenv", lambda **kwargs: None)
    fake = FakeClient('```json\n{"cafe":"Other"}\n```')
    assert MerchantClassifier(client=fake).classify(["cafe"], ["Other"]).root == {"cafe": "Other"}
    assert fake.requests[0]["model"] == "openai/gpt-4o-mini"


@pytest.mark.parametrize("text", ["broken", "[]", '{"cafe": null}', '{"cafe": 3}'])
def test_malformed_json_is_reported_without_response_values(text):
    with pytest.raises(LLMError, match="classification failed"):
        MerchantClassifier(client=FakeClient(text)).classify(["cafe"], ["Other"])


def test_sdk_receives_timeout_and_retries_and_env_key(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("OPENROUTER_API_KEY=fake-test-key\nOPENROUTER_MODEL=test-env-model\n")
    # Register both keys before dotenv mutates the environment, ensuring restoration.
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("OPENROUTER_MODEL", "")
    monkeypatch.delenv("OPENROUTER_API_KEY")
    monkeypatch.delenv("OPENROUTER_MODEL")
    monkeypatch.setattr("utils.llm.ENV_PATH", env_file)
    fake = FakeClient('{"cafe":"Other"}')
    options = {}

    def constructor(**kwargs):
        options.update(kwargs)
        return fake

    monkeypatch.setattr("utils.llm.OpenAI", constructor)
    result = MerchantClassifier().classify(["cafe"], ["Other"])
    assert result.root == {"cafe": "Other"}
    assert options == {"base_url": "https://openrouter.ai/api/v1", "api_key": "fake-test-key", "timeout": 30.0, "max_retries": 2}
    assert fake.requests[0]["model"] == "test-env-model"


def test_truncated_response_is_rejected():
    fake = FakeClient()
    original = fake.create

    def truncated(**kwargs):
        message = original(**kwargs)
        message.choices[0].finish_reason = "length"
        return message

    fake.chat.completions.create = truncated
    with pytest.raises(LLMError):
        MerchantClassifier(client=fake).classify(["cafe"], ["Other"])
