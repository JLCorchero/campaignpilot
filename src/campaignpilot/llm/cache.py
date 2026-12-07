"""Caché local de respuestas LLM."""

from pathlib import Path
from typing import Any

from campaignpilot.llm.providers import ChatRequest, ChatResponse


def cache_key(provider: str, model: str, req: ChatRequest) -> str:
    """Calcula la identidad determinista de una llamada."""
    return ""


class CachedProvider:
    """Decorador de proveedor con persistencia local."""

    def __init__(self, inner: Any, cache_dir: Path) -> None:
        self.inner = inner
        self.cache_dir = Path(cache_dir)
        self.name = getattr(inner, "name", "cached")
        self.model = getattr(inner, "model", "")

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Consulta al proveedor interno (stub de Entrega 1)."""
        return self.inner.chat(req)
