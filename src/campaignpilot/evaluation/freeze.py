"""Comprobación de la congelación del benchmark contra una versión del repositorio (ADR-008 §1)."""

from collections.abc import Callable, Mapping


def verify_freeze(
    freeze_data: Mapping[str, object], read_bytes: Callable[[str], bytes]
) -> list[str]:
    """Devuelve las rutas cuyo SHA-256 no coincide con `freeze_data["files"]` (stub)."""
    return []
