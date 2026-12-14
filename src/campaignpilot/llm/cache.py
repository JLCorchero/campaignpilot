"""Caché local de respuestas LLM."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from campaignpilot.llm.providers import ChatRequest, ChatResponse, FallbackProvider


def cache_key(provider: str, model: str, req: ChatRequest, extra: Any = None) -> str:
    """Calcula la identidad determinista de una llamada."""
    payload = {
        "provider": provider,
        "model": model,
        "request": req.model_dump(mode="json"),
    }
    if extra is not None:
        payload["extra"] = extra
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class CachedProvider:
    """Decorador de proveedor con persistencia local."""

    def __init__(self, inner: Any, cache_dir: Path) -> None:
        if isinstance(inner, FallbackProvider):
            raise ValueError("La caché no puede envolver una cadena de proveedores")
        model = getattr(inner, "model", "")
        if not model or not str(model).strip():
            raise ValueError("El proveedor debe tener un modelo para usar la caché")
        self.inner = inner
        self.cache_dir = Path(cache_dir)
        self.name = getattr(inner, "name", "cached")
        self.model = model
        self.scope: str | None = None

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Lee una respuesta existente o la persiste tras consultar al proveedor."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        inner_extra = getattr(self.inner, "cache_extra", None)
        if self.scope is not None:
            extra: Any = (
                {"inner": inner_extra, "scope": self.scope}
                if inner_extra is not None
                else {"scope": self.scope}
            )
        else:
            extra = inner_extra
        key = cache_key(self.name, self.model, req, extra=extra)
        path = self.cache_dir / f"{key}.json"
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            return ChatResponse.model_validate(data["response"])

        response = self.inner.chat(req)
        payload = {
            "request": req.model_dump(mode="json"),
            "response": response.model_dump(mode="json"),
        }
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.cache_dir,
                prefix=f".{key}.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = temporary.name
                json.dump(
                    payload,
                    temporary,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                )
            os.replace(temporary_path, path)
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                os.unlink(temporary_path)
        return response
