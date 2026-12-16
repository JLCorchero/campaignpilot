"""Comprobación de la congelación del benchmark contra una versión del repositorio (ADR-008 §1)."""

import hashlib
from collections.abc import Callable, Mapping


def verify_freeze(
    freeze_data: Mapping[str, object], read_bytes: Callable[[str], bytes]
) -> list[str]:
    """Devuelve, ordenadas, las rutas cuyo SHA-256 no coincide con `freeze_data["files"]`.

    Solo se comprueban los ficheros: las huellas de los prompts ensamblados dependen del
    código vivo de `main`, que evoluciona para la demo. Un fichero ausente cuenta como
    discrepancia.
    """
    files = freeze_data.get("files", {})
    if not isinstance(files, Mapping):
        raise ValueError("freeze_data['files'] debe ser un diccionario ruta → sha256")
    mismatched: list[str] = []
    for path in sorted(files):
        try:
            digest = hashlib.sha256(read_bytes(path)).hexdigest()
        except FileNotFoundError:
            mismatched.append(path)
            continue
        if digest != files[path]:
            mismatched.append(path)
    return mismatched
