"""Construye el paquete del Space de Hugging Face (T4.6).

Copia solo lo que necesita la imagen: `deploy/Dockerfile`, el README del Space, `pyproject.toml`,
`uv.lock`, `src/` y, de `eval/`, los escenarios y los precalculados. Nunca copia `.env`, `data/`,
tests ni cachés. Uso: `uv run python scripts/build_space.py [destino]` (por defecto `build/space`).
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DEST = ROOT / "build" / "space"
_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".env", ".env.*", ".DS_Store")


def _clear(dest: Path) -> None:
    """Vacía el destino, negándose si es el propio repo o uno de sus ancestros."""
    resolved = dest.resolve()
    if resolved == ROOT or resolved in ROOT.parents:
        raise ValueError(f"Destino no permitido para el paquete del Space: {resolved}")
    dest.mkdir(parents=True, exist_ok=True)
    for entry in dest.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()


def build_bundle(dest: Path) -> None:
    """Genera en `dest` el paquete del Space, sustituyendo lo que hubiera."""
    _clear(dest)
    shutil.copy2(ROOT / "deploy" / "Dockerfile", dest / "Dockerfile")
    shutil.copy2(ROOT / "deploy" / "space_README.md", dest / "README.md")
    shutil.copy2(ROOT / "pyproject.toml", dest / "pyproject.toml")
    shutil.copy2(ROOT / "uv.lock", dest / "uv.lock")
    shutil.copytree(ROOT / "src", dest / "src", ignore=_IGNORE)
    # La evaluación de pago (proveedor, coste y clave) nunca viaja al Space: el runtime no la usa.
    shutil.rmtree(dest / "src" / "campaignpilot" / "evaluation", ignore_errors=True)
    for part in ("scenarios", "precomputed"):
        shutil.copytree(ROOT / "eval" / part, dest / "eval" / part, ignore=_IGNORE)


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DEST
    build_bundle(target)
    print(f"Paquete del Space en {target}")
