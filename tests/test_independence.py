"""Test de independencia: el generador no importa módulos del detector ni del pipeline.

La Fase 2 puede ampliar `FORBIDDEN_MODULES` si aparecen más módulos que el generador no debe usar.
"""

import ast
from pathlib import Path

GENERATOR_DIR = Path(__file__).resolve().parents[1] / "src" / "campaignpilot" / "generator"
GENERATOR_PACKAGE_PARTS = ("campaignpilot", "generator")
FORBIDDEN_MODULES = ("campaignpilot.detector", "campaignpilot.pipeline")


def _imported_modules(path: Path) -> set[str]:
    """Devuelve los módulos absolutos que importa un fichero, resolviendo los imports relativos."""
    relative_parts = path.relative_to(GENERATOR_DIR).with_suffix("").parts
    package_parts = [*GENERATOR_PACKAGE_PARTS, *relative_parts[:-1]]
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                base_parts = [node.module] if node.module else []
            else:
                kept = package_parts[: len(package_parts) - (node.level - 1)]
                base_parts = [*kept, node.module] if node.module else kept
            base = ".".join(base_parts)
            modules.add(base)
            modules.update(f"{base}.{alias.name}" for alias in node.names)
    return modules


def test_generator_does_not_import_detector():
    """Ningún módulo de `src/campaignpilot/generator/` importa el detector ni el pipeline."""
    files = sorted(GENERATOR_DIR.rglob("*.py"))
    assert files, "No se encontraron módulos en el generador"
    offending = sorted(
        f"{path.name}: {module}"
        for path in files
        for module in _imported_modules(path)
        if any(
            module == forbidden or module.startswith(forbidden + ".")
            for forbidden in FORBIDDEN_MODULES
        )
    )
    assert offending == []
