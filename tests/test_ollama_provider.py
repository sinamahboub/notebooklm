"""Provider tests — mocked HTTP transport, never the live Ollama server."""

import httpx
import pytest

import app.providers as providers_module
from app.core.config import Settings
from app.providers.ai_provider import GenerationRequest, ProviderUnavailableError
from app.providers.offline_provider import OFFLINE_MESSAGE, OfflineProvider
from app.providers.ollama_provider import MAX_PROMPT_CHARS, OllamaProvider


def _settings():
    return Settings(
        ollama_base_url="http://test-ollama",
        ollama_model="test-model",
        database_url="sqlite:///:memory:",
    )


def _ok_transport(captured):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "test-model"}]})
        if request.url.path == "/api/generate":
            captured.append(request)
            return httpx.Response(200, json={"response": "  سلام دنیا  "})
        return httpx.Response(404, json={})

    return httpx.MockTransport(handler)


def test_ollama_is_available_when_tags_answers():
    provider = OllamaProvider(_settings(), transport=_ok_transport([]))
    assert provider.is_available() is True


def test_ollama_is_unavailable_on_connection_error():
    def failing(request: httpx.Request):
        raise httpx.ConnectError("refused", request=request)

    provider = OllamaProvider(_settings(), transport=httpx.MockTransport(failing))
    assert provider.is_available() is False


def test_ollama_generate_returns_trimmed_text():
    provider = OllamaProvider(_settings(), transport=_ok_transport([]))
    result = provider.generate(
        GenerationRequest(system_prompt="sys", user_prompt="hi")
    )
    assert result == "سلام دنیا"


def test_ollama_generate_raises_when_server_errors():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    provider = OllamaProvider(_settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderUnavailableError):
        provider.generate(GenerationRequest(system_prompt="sys", user_prompt="hi"))


def test_ollama_generate_truncates_long_prompts_for_small_model():
    captured = []
    provider = OllamaProvider(_settings(), transport=_ok_transport(captured))
    provider.generate(
        GenerationRequest(system_prompt="sys", user_prompt="x" * 9000)
    )
    import json

    sent_prompt = json.loads(captured[0].content)["prompt"]
    assert len(sent_prompt) <= MAX_PROMPT_CHARS


def test_offline_provider_is_always_available_and_honest():
    provider = OfflineProvider()
    assert provider.is_available() is True
    assert provider.generate(GenerationRequest(system_prompt="s", user_prompt="u")) == OFFLINE_MESSAGE


def test_get_provider_falls_back_to_offline_when_ollama_down(monkeypatch):
    class UnavailableOllama:
        def __init__(self, settings):
            pass

        def is_available(self):
            return False

    monkeypatch.setattr(providers_module, "OllamaProvider", UnavailableOllama)
    assert providers_module.get_provider().name == "offline"


def test_get_provider_uses_ollama_when_it_answers(monkeypatch):
    class AvailableOllama:
        name = "ollama"

        def __init__(self, settings):
            pass

        def is_available(self):
            return True

    monkeypatch.setattr(providers_module, "OllamaProvider", AvailableOllama)
    assert providers_module.get_provider().name == "ollama"
