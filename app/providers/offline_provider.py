"""Offline provider — the honest fallback when no model is reachable.

It never invents an answer: it says plainly that AI generation is
unavailable right now, so the pipeline keeps working with rule-based
steps (extraction, search, structured summaries) instead.
"""

from app.providers.ai_provider import AIProvider, GenerationRequest

OFFLINE_MESSAGE = (
    "مدل هوش مصنوعی در دسترس نیست؛ پاسخ بر اساس قواعد و متن منابع داده "
    "می‌شود، نه تولید مدل."
)


class OfflineProvider(AIProvider):
    name = "offline"

    def is_available(self) -> bool:
        return True

    def generate(self, request: GenerationRequest) -> str:
        return OFFLINE_MESSAGE
