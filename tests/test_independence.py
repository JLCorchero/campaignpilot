"""Test de independencia: el generador y el lado detector no se importan entre sí.

La Fase 2 amplía `FORBIDDEN_MODULES` y añade las comprobaciones del lado detector
(detector, pipeline y evaluation), que no pueden ver el generador ni los escenarios.
"""

import ast
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
GENERATOR_DIR = SRC_DIR / "campaignpilot" / "generator"
AGENT_DIR = SRC_DIR / "campaignpilot" / "agent"
DETECTOR_PATH = SRC_DIR / "campaignpilot" / "detector.py"
PIPELINE_PATH = SRC_DIR / "campaignpilot" / "pipeline.py"
EVALUATION_DIR = SRC_DIR / "campaignpilot" / "evaluation"
SQL_AGENT_DIR = SRC_DIR / "campaignpilot" / "sql_agent"
SYSTEM_C_DIR = SRC_DIR / "campaignpilot" / "system_c"
API_DIR = SRC_DIR / "campaignpilot" / "api"
FORBIDDEN_MODULES = (
    "campaignpilot.detector",
    "campaignpilot.pipeline",
    "campaignpilot.evaluation",
)
DETECTOR_FORBIDDEN_GENERATOR = ("campaignpilot.generator",)
CORE_FORBIDDEN_SCENARIOS = ("campaignpilot.scenarios",)
AGENT_FORBIDDEN_MODULES = (
    "campaignpilot.generator",
    "campaignpilot.scenarios",
    "campaignpilot.store",
    "campaignpilot.evaluation",
)
GENERATOR_FORBIDDEN_AGENT = ("campaignpilot.agent",)
ALLOWED_THIRD_PARTY = frozenset({"duckdb", "numpy", "pandas", "yaml"})
ALLOWED_PROJECT_EXACT = frozenset({"campaignpilot"})
ALLOWED_PROJECT = ("campaignpilot.contracts",)


def _imported_modules(path: Path, src_dir: Path = SRC_DIR) -> set[str]:
    """Devuelve los módulos absolutos que importa un fichero, resolviendo los imports relativos."""
    package_parts = list(path.relative_to(src_dir).with_suffix("").parts[:-1])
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


def _matches_any(module: str, names: tuple[str, ...]) -> bool:
    """Indica si un módulo es uno de los nombres dados o un submódulo suyo."""
    return any(module == name or module.startswith(name + ".") for name in names)


def _detector_side_files() -> list[Path]:
    """Ficheros del lado detector que existan: detector, pipeline y evaluation."""
    assert DETECTOR_PATH.exists(), "Falta src/campaignpilot/detector.py"
    files = [DETECTOR_PATH]
    if PIPELINE_PATH.exists():
        files.append(PIPELINE_PATH)
    files.extend(sorted(EVALUATION_DIR.rglob("*.py")))
    return files


def test_generator_does_not_import_detector():
    """Ningún módulo de `src/campaignpilot/generator/` importa el detector ni el pipeline."""
    files = sorted(GENERATOR_DIR.rglob("*.py"))
    assert files, "No se encontraron módulos en el generador"
    offending = sorted(
        f"{path.name}: {module}"
        for path in files
        for module in _imported_modules(path)
        if _matches_any(module, FORBIDDEN_MODULES)
    )
    assert offending == []


def test_detector_side_does_not_import_generator():
    """Detector, pipeline y evaluation no importan el generador."""
    offending = sorted(
        f"{path.name}: {module}"
        for path in _detector_side_files()
        for module in _imported_modules(path)
        if _matches_any(module, DETECTOR_FORBIDDEN_GENERATOR)
    )
    assert offending == []


def test_detector_side_does_not_import_scenarios():
    """Detector y pipeline no importan `scenarios`; evaluation sí puede."""
    core = [DETECTOR_PATH] + ([PIPELINE_PATH] if PIPELINE_PATH.exists() else [])
    offending = sorted(
        f"{path.name}: {module}"
        for path in core
        for module in _imported_modules(path)
        if _matches_any(module, CORE_FORBIDDEN_SCENARIOS)
    )
    assert offending == []


def test_detector_side_does_not_read_anomaly_ranges():
    """Ningún fichero del lado detector menciona el YAML de rangos del generador."""
    offending = [
        path.name
        for path in _detector_side_files()
        if "anomaly_ranges" in path.read_text(encoding="utf-8")
    ]
    assert offending == []


def test_detector_imports_only_allowed_packages():
    """detector.py solo importa la librería estándar, duckdb, numpy, pandas, pyyaml y contracts."""
    offending = []
    for module in sorted(_imported_modules(DETECTOR_PATH)):
        top = module.split(".")[0]
        if top in sys.stdlib_module_names or top in ALLOWED_THIRD_PARTY:
            continue
        if module in ALLOWED_PROJECT_EXACT or _matches_any(module, ALLOWED_PROJECT):
            continue
        offending.append(module)
    assert offending == []


def test_agent_no_importa_generador_escenarios_ni_store():
    """La capa de agente solo consume tablas públicas mediante la conexión recibida."""
    files = sorted(AGENT_DIR.rglob("*.py"))
    assert files, "No se encontraron módulos en agent/"
    offending = sorted(
        f"{path.name}: {module}"
        for path in files
        for module in _imported_modules(path)
        if _matches_any(module, AGENT_FORBIDDEN_MODULES)
    )
    assert offending == []


def test_t36_agent_no_menciona_datos_privados_del_generador():
    """CA-6: el código del agente no conoce etiquetas internas ni rangos sintéticos."""
    forbidden_source = ("true_", "shop_multiplier", "anomaly_ranges")
    offending = sorted(
        f"{path.name}: {term}"
        for path in AGENT_DIR.rglob("*.py")
        for term in forbidden_source
        if term in path.read_text(encoding="utf-8")
    )

    assert offending == []


def test_generador_no_importa_agent():
    """El generador independiente no puede depender de la capa de agente."""
    files = sorted(GENERATOR_DIR.rglob("*.py"))
    assert files, "No se encontraron módulos en el generador"
    offending = sorted(
        f"{path.name}: {module}"
        for path in files
        for module in _imported_modules(path)
        if _matches_any(module, GENERATOR_FORBIDDEN_AGENT)
    )
    assert offending == []


def _evaluation_imports_in_runtime(src_dir: Path) -> list[str]:
    """Lista imports de evaluation en las capas de runtime que deben aislarse."""
    package = src_dir / "campaignpilot"
    candidates = [
        *sorted((package / "api").rglob("*.py")),
        *sorted((package / "agent").rglob("*.py")),
        *sorted((package / "llm").rglob("*.py")),
        package / "config.py",
    ]
    forbidden = ("campaignpilot.evaluation",)
    return sorted(
        f"{path.name}: {module}"
        for path in candidates
        if path.is_file()
        for module in _imported_modules(path, src_dir)
        if _matches_any(module, forbidden)
    )


def test_runtime_layers_do_not_import_evaluation():
    """API, agente, LLM y configuración no dependen del paquete de evaluación."""
    assert _evaluation_imports_in_runtime(SRC_DIR) == []


def test_runtime_evaluation_import_guard_detects_synthetic_import(tmp_path):
    """El guardia AST detecta un import añadido a un módulo runtime sintético."""
    src_dir = tmp_path / "src"
    runtime = src_dir / "campaignpilot" / "api" / "synthetic.py"
    runtime.parent.mkdir(parents=True)
    runtime.write_text("from campaignpilot.evaluation import CostLedger\n", encoding="utf-8")

    assert _evaluation_imports_in_runtime(src_dir) == [
        "synthetic.py: campaignpilot.evaluation",
        "synthetic.py: campaignpilot.evaluation.CostLedger",
    ]


def test_runtime_scripts_do_not_import_generator_or_scenario_builder():
    """T5.1 CA-11: los scripts de runtime no dependen de la generación de escenarios."""
    scripts_dir = Path(__file__).resolve().parents[1] / "scripts"
    runtime_scripts = ("smoke.py", "precompute.py", "build_space.py")
    forbidden = ("campaignpilot.generator", "campaignpilot.scenario_builder")
    offending = sorted(
        f"{filename}: {module}"
        for filename in runtime_scripts
        for path in [scripts_dir / filename]
        if path.is_file()
        for module in _imported_modules(path, scripts_dir.parent)
        if _matches_any(module, forbidden)
    )

    assert offending == []


def test_t52_sql_agent_does_not_import_data_generation_or_evaluation_layers():
    """El competidor B usa el esquema público, sin importar generador ni escenarios."""
    forbidden = (
        "campaignpilot.generator",
        "campaignpilot.scenarios",
        "campaignpilot.scenario_builder",
        "campaignpilot.evaluation",
    )
    files = sorted(SQL_AGENT_DIR.rglob("*.py"))
    assert files, "No se encontraron módulos en sql_agent/"
    offending = sorted(
        f"{path.name}: {module}"
        for path in files
        for module in _imported_modules(path)
        if _matches_any(module, forbidden)
    )
    assert offending == []


def test_t52_api_does_not_import_sql_agent():
    """La API pública no expone ni activa el competidor B en la demo."""
    files = sorted(API_DIR.rglob("*.py"))
    offending = sorted(
        f"{path.name}: {module}"
        for path in files
        for module in _imported_modules(path)
        if _matches_any(module, ("campaignpilot.sql_agent",))
    )
    assert offending == []


def test_t53_system_c_does_not_import_forbidden_layers():
    """T5.3 CA-8: `system_c/` no importa generador, escenarios, evaluation ni `sql_agent`."""
    forbidden = (
        "campaignpilot.generator",
        "campaignpilot.scenarios",
        "campaignpilot.scenario_builder",
        "campaignpilot.evaluation",
        "campaignpilot.sql_agent",
    )
    files = sorted(SYSTEM_C_DIR.rglob("*.py"))
    assert files, "No se encontraron módulos en system_c/"
    offending = sorted(
        f"{path.name}: {module}"
        for path in files
        for module in _imported_modules(path)
        if _matches_any(module, forbidden)
    )
    assert offending == []


def test_t55a1_oracle_does_not_import_forbidden_layers():
    """T5.5a1 CA-5: `oracle.py` no importa tools, generador, `sql_agent` ni `system_c`."""
    oracle_path = EVALUATION_DIR / "oracle.py"
    assert oracle_path.exists(), "Falta src/campaignpilot/evaluation/oracle.py"
    forbidden = (
        "campaignpilot.agent.tools",
        "campaignpilot.generator",
        "campaignpilot.sql_agent",
        "campaignpilot.system_c",
    )
    offending = sorted(
        module for module in _imported_modules(oracle_path) if _matches_any(module, forbidden)
    )
    assert offending == []


def test_t62_eval_scripts_do_not_import_generator():
    """CA-8: `bench_*.py`, `demo_calibrate.py` y `calibrate_detector.py` no importan `generator`."""
    scripts_dir = Path(__file__).resolve().parents[1] / "scripts"
    eval_scripts = sorted(scripts_dir.glob("bench_*.py"))
    for name in ("demo_calibrate.py", "calibrate_detector.py"):
        candidate = scripts_dir / name
        assert candidate.is_file(), f"Falta scripts/{name}"
        eval_scripts.append(candidate)

    offending = sorted(
        f"{path.name}: {module}"
        for path in eval_scripts
        for module in _imported_modules(path, scripts_dir.parent)
        if _matches_any(module, DETECTOR_FORBIDDEN_GENERATOR)
    )
    assert offending == []
