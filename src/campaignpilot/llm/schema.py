"""Adaptación de esquemas Pydantic al subconjunto JSON Schema estricto."""

from pydantic import BaseModel


def strict_schema(model_cls: type[BaseModel]) -> dict:
    """Genera el esquema estricto para una respuesta del agente."""
    return {}
