"""Paquete del Space de Hugging Face y Dockerfile (T4.6a, Entrega 1: pruebas en rojo)."""

import importlib.util
import re
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_ALLOWED_TOP = {"Dockerfile", "README.md", "pyproject.toml", "uv.lock", "src", "eval"}


def _load_builder():
    spec = importlib.util.spec_from_file_location(
        "build_space", _ROOT / "scripts" / "build_space.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    dest = tmp_path_factory.mktemp("space")
    _load_builder().build_bundle(dest)
    return dest


# --- CA-6: el paquete solo contiene lo necesario ---


def test_ca6_paquete_tiene_exactamente_las_entradas_permitidas(bundle):
    assert {p.name for p in bundle.iterdir()} == _ALLOWED_TOP


def test_ca6_paquete_incluye_escenarios_y_precalculados_pero_no_otra_eval(bundle):
    assert {p.name for p in (bundle / "eval").iterdir()} == {"scenarios", "precomputed"}
    assert len(list((bundle / "eval" / "precomputed").glob("sc_*.json"))) == 8
    assert (bundle / "src" / "campaignpilot" / "generator" / "anomaly_ranges.yaml").is_file()


@pytest.mark.parametrize(
    "prohibido", [".env", ".env.local", "data", "tests", "__pycache__", ".worker_reports", "web"]
)
def test_ca6_paquete_sin_secretos_ni_ficheros_de_desarrollo(bundle, prohibido):
    assert not [p for p in bundle.rglob("*") if p.name == prohibido]


def test_ca6_paquete_se_puede_regenerar_sobre_un_destino_existente(tmp_path):
    builder = _load_builder()
    (tmp_path / "sobrante.txt").write_text("x")
    builder.build_bundle(tmp_path)
    builder.build_bundle(tmp_path)
    assert {p.name for p in tmp_path.iterdir()} == _ALLOWED_TOP


def test_ca6_readme_del_space_declara_docker_y_puerto(bundle):
    text = (bundle / "README.md").read_text(encoding="utf-8")
    assert text.startswith("---\n")
    front = text.split("---\n")[1]
    assert re.search(r"^sdk: docker$", front, re.M)
    assert re.search(r"^app_port: 7860$", front, re.M)


# --- CA-7: Dockerfile seguro y salvaguarda de ADR-001 ---


@pytest.fixture(scope="module")
def dockerfile():
    return (_ROOT / "deploy" / "Dockerfile").read_text(encoding="utf-8")


def test_ca7_dockerfile_usuario_no_root_uid_1000(dockerfile):
    assert re.search(r"^USER (1000|\w+)$", dockerfile, re.M)
    assert "1000" in dockerfile


def test_ca7_dockerfile_instala_con_lock_y_sin_dev(dockerfile):
    assert "--locked" in dockerfile
    assert "--no-dev" in dockerfile or "UV_NO_DEV=1" in dockerfile


def test_ca7_dockerfile_arranca_la_fabrica_en_7860_sin_proxy_headers_de_uvicorn(dockerfile):
    assert "campaignpilot.api.main:create_production_app" in dockerfile
    assert "--factory" in dockerfile
    assert "7860" in dockerfile
    assert "--no-proxy-headers" in dockerfile


def test_ca7_dockerfile_no_copia_env_ni_lo_menciona(dockerfile):
    assert ".env" not in dockerfile


def test_ca7_contador_en_directorio_escribible(dockerfile):
    assert re.search(r"COUNTER_PATH=/tmp/", dockerfile)


def test_ca7_clave_de_evaluacion_fuera_del_despliegue(bundle):
    textos = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in (_ROOT / "deploy").rglob("*")
        if p.is_file()
    ]
    textos += [
        p.read_text(encoding="utf-8", errors="ignore") for p in bundle.rglob("*") if p.is_file()
    ]
    for nombre in ("EVAL_LLM_API_KEY", "EVAL_ANTHROPIC_API_KEY", "EVAL_OPENROUTER_API_KEY"):
        assert all(nombre not in t for t in textos), nombre


def test_t50a2_paquete_no_incluye_el_codigo_de_evaluacion_de_pago(bundle):
    """El Space no lleva `campaignpilot.evaluation` (proveedor de pago, coste y clave)."""
    paquete = bundle / "src" / "campaignpilot"
    assert (paquete / "api").is_dir()  # el paquete sí contiene el runtime
    assert not (paquete / "evaluation").exists()


def test_ca6_short_description_del_space_cabe_en_60_caracteres(bundle):
    """HF rechaza la subida si `short_description` supera 60 caracteres."""
    front = (bundle / "README.md").read_text(encoding="utf-8").split("---\n")[1]
    match = re.search(r"^short_description: (.+)$", front, re.M)
    assert match and len(match.group(1)) <= 60


def test_t48_dockerignore_excludes_secrets_data_and_development_files():
    """El contexto Docker raíz excluye secretos, datos y contenido no desplegable."""
    path = _ROOT / ".dockerignore"
    assert path.is_file(), "debe existir .dockerignore en la raíz del repositorio"

    lines = {
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert {
        ".env",
        ".env.*",
        "data/",
        "web/",
        "tests/",
        ".worker_reports/",
        "build/",
        ".git/",
    } <= lines


def test_dockerignore_excluye_el_paquete_de_evaluacion_como_build_space():
    """Seguridad P2-2: el contexto Docker no lleva `evaluation/` (claves y proveedores de pago),
    igual que `scripts/build_space.py`, que lo borra del paquete del Space."""
    lines = {
        line.strip()
        for line in (_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert "src/campaignpilot/evaluation/" in lines
    build_space = (_ROOT / "scripts" / "build_space.py").read_text(encoding="utf-8")
    assert '"campaignpilot" / "evaluation"' in build_space
