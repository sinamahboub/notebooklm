"""Provider factory: Ollama when it answers, offline fallback otherwise."""

from app.core.config import get_settings
from app.providers.ai_provider import AIProvider
from app.providers.offline_provider import OfflineProvider
from app.providers.ollama_provider import OllamaProvider

__all__ = ["AIProvider", "OfflineProvider", "OllamaProvider", "get_provider"]


def get_provider() -> AIProvider:
    settings = get_settings()
    ollama = OllamaProvider(settings)
    if ollama.is_available():
        return ollama
    return OfflineProvider()
