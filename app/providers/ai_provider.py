"""Abstract AI provider interface.

Every caller talks to ``AIProvider`` only — swapping the model backend
means writing one new provider, never touching the call sites. Prompts
are kept short and structured on purpose: the local model is a 0.5B
instruct model, so long unstructured input is never sent to it.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class GenerationRequest:
    system_prompt: str
    user_prompt: str
    max_tokens: int = 512
    temperature: float = 0.2


class ProviderUnavailableError(RuntimeError):
    """Raised when the provider cannot answer right now (e.g. Ollama down)."""


class AIProvider(ABC):
    name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """Cheap liveness check; must never raise."""

    @abstractmethod
    def generate(self, request: GenerationRequest) -> str:
        """Return the model's plain-text answer for the request."""

    def build_prompt(self, request: GenerationRequest) -> str:
        """One short, structured prompt — the only shape sent to the model."""
        return (
            "[SYSTEM]\n"
            f"{request.system_prompt.strip()}\n"
            "[USER]\n"
            f"{request.user_prompt.strip()}\n"
            "[ASSISTANT]"
        )
