"""Ollama provider — talks to a local Ollama server over HTTP.

The small local model (0.5B) gets a hard input budget: user prompts are
truncated to ``MAX_PROMPT_CHARS`` so a long source never floods its
32k context with noise. When Ollama is unreachable, ``generate`` raises
``ProviderUnavailableError`` and the caller falls back to the offline
provider instead of inventing an answer.
"""

import logging

import httpx

from app.core.config import Settings
from app.providers.ai_provider import (
    AIProvider,
    GenerationRequest,
    ProviderUnavailableError,
)

logger = logging.getLogger(__name__)

MAX_PROMPT_CHARS = 6000


class OllamaProvider(AIProvider):
    name = "ollama"

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self._settings = settings
        self._transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self._settings.ollama_base_url,
            timeout=self._settings.ollama_timeout_seconds,
            transport=self._transport,
        )

    def is_available(self) -> bool:
        try:
            with self._client() as client:
                response = client.get("/api/tags", timeout=5.0)
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    def generate(self, request: GenerationRequest) -> str:
        prompt = self.build_prompt(request)
        if len(prompt) > MAX_PROMPT_CHARS:
            logger.warning(
                "Prompt truncated from %d to %d chars for the small local model",
                len(prompt),
                MAX_PROMPT_CHARS,
            )
            prompt = prompt[:MAX_PROMPT_CHARS]
        try:
            with self._client() as client:
                response = client.post(
                    "/api/generate",
                    json={
                        "model": self._settings.ollama_model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": request.temperature,
                            "num_predict": request.max_tokens,
                        },
                    },
                )
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(f"Ollama request failed: {exc}") from exc
        text = (response.json().get("response") or "").strip()
        if not text:
            raise ProviderUnavailableError("Ollama returned an empty response")
        return text
