import os
import httpx
import pytest


@pytest.fixture(autouse=True)
def block_real_network(monkeypatch, request, tmp_path):
    """Keep every unit test offline even if an API fake is accidentally omitted."""
    if request.node.get_closest_marker("live") and os.getenv("RUN_LIVE") == "1":
        return
    monkeypatch.setattr("utils.llm.ENV_PATH", tmp_path / ".env")

    def forbidden_request(*args, **kwargs):
        raise AssertionError("Real network calls are forbidden in unit tests.")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden_request)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbidden_request)
