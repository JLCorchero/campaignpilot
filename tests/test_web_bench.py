"""Tests de sincronía del JSON del benchmark para la web (T6.8b)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_BENCHMARK = ROOT / "eval" / "reports" / "benchmark.json"
WEB_BENCHMARK = ROOT / "web" / "public" / "benchmark.json"
MAKEFILE = ROOT / "Makefile"


def test_web_benchmark_json_matches_eval_report_byte_for_byte() -> None:
    """CA-5: web/public/benchmark.json existe y es idéntico byte a byte al informe."""
    assert SOURCE_BENCHMARK.exists(), f"Falta el origen {SOURCE_BENCHMARK}"
    assert WEB_BENCHMARK.exists(), f"Falta {WEB_BENCHMARK}; ejecuta `make web-bench` para copiarlo."
    assert WEB_BENCHMARK.read_bytes() == SOURCE_BENCHMARK.read_bytes(), (
        "web/public/benchmark.json no coincide byte a byte con eval/reports/benchmark.json"
    )


def test_makefile_defines_web_bench_target() -> None:
    """CA-5: Makefile declara el objetivo web-bench."""
    content = MAKEFILE.read_text(encoding="utf-8")
    assert "web-bench:" in content, "Makefile debe definir el objetivo web-bench"
