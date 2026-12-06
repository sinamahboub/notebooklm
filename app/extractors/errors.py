"""Extractor error types (kept apart from the registry to avoid cycles)."""


class UnsupportedFormatError(ValueError):
    """Raised when the file extension has no extractor."""


class ExtractionError(RuntimeError):
    """Raised when a supported file cannot be read (corrupt, encrypted)."""
