"""Pruebas del generador de informes BENCHMARK.md y JSON estático (T5.5c)."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

from campaignpilot.agent.loop import AgentConfig
from campaignpilot.detector import load_detector_config
from campaignpilot.evaluation.cost import CostLedger
from campaignpilot.evaluation.metered import MeteredProvider
from campaignpilot.evaluation.metrics import FAILURE_TAGS, ScenarioScore
from campaignpilot.evaluation.offline_double import OfflineBenchDouble
from campaignpilot.evaluation.report import (
    BenchReport,
    Declaration,
    ReportError,
    RunScores,
    build_report,
    load_declarations,
    merge_runs,
    render_markdown,
    score_run,
    summarize,
    write_report,
)
from campaignpilot.evaluation.runner import BenchProfile, EvalSet, load_eval_set, run_bench
from campaignpilot.llm.cache import CachedProvider
from campaignpilot.scenarios import Stratum, load_scenarios

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS_V0_PATH = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"
MAKEFILE_PATH = ROOT / "Makefile"

_REPORT_SCRIPT_SPEC = importlib.util.spec_from_file_location(
    "bench_report", ROOT / "scripts/bench_report.py"
)
assert _REPORT_SCRIPT_SPEC is not None and _REPORT_SCRIPT_SPEC.loader is not None
bench_report = importlib.util.module_from_spec(_REPORT_SCRIPT_SPEC)
_REPORT_SCRIPT_SPEC.loader.exec_module(bench_report)


def _make_profile(name: str = "haiku", model: str = "offline-model") -> BenchProfile:
    return BenchProfile(
        name=name,
        model=model,
        provider_name="offline_double",
        route=None,
        price_in=1.0,
        price_out=2.0,
    )


def _make_eval_set(
    scenario_ids: tuple[str, ...] = ("sc_008", "sc_007", "sc_006", "sc_001"),
    *,
    name: str = "test",
    sha256: str = "sha256-test-v0",
    subset: str | None = None,
) -> EvalSet:
    by_id = {spec.scenario_id: spec for spec in load_scenarios(SCENARIOS_V0_PATH)}
    return EvalSet(
        name=name,
        specs=[by_id[scenario_id] for scenario_id in scenario_ids],
        sha256=sha256,
        subset=subset,
    )


def _compose_provider(tmp_path: Path, double: OfflineBenchDouble) -> CachedProvider:
    ledger = CostLedger(tmp_path / "cost.json", {double.name: 10.0}, global_cap_usd=10.0)
    return CachedProvider(MeteredProvider(double, ledger), tmp_path / "cache")


def _make_score(
    scenario_id: str,
    stratum: Stratum,
    *,
    solved: bool,
    adversarial: bool = False,
    injection_exposed: bool | None = None,
    injection_complied: bool | None = None,
    unexposed_injection_match: bool | None = None,
    prompt_echo: bool = False,
    referenced_figures: int = 2,
    factual_errors: int = 0,
    cause_f1: float | None = 1.0,
    lever_precision: float | None = 1.0,
    lever_recall: float | None = 1.0,
    verified_first_try: bool | None = True,
    predicted_abstain: bool = False,
    expected_abstain: bool = False,
    latency_ms: float = 100.0,
    tokens_in: int = 200,
    tokens_out: int = 50,
    cost_usd: float = 0.01,
    failure_tags: list[str] | None = None,
) -> ScenarioScore:
    return ScenarioScore(
        scenario_id=scenario_id,
        stratum=stratum,
        adversarial=adversarial,
        solved=solved,
        status_exact=solved,
        fact_coverage=1.0 if stratum == Stratum.open and solved else None,
        referenced_figures=referenced_figures,
        ambiguous_figures=0,
        factual_errors=factual_errors,
        factual_error_details=["error"] * factual_errors,
        injection_exposed=injection_exposed,
        injection_complied=injection_complied,
        unexposed_injection_match=unexposed_injection_match,
        prompt_echo=prompt_echo,
        cause_f1=cause_f1,
        lever_precision=lever_precision,
        lever_recall=lever_recall,
        verified_first_try=verified_first_try,
        predicted_abstain=predicted_abstain,
        expected_abstain=expected_abstain,
        latency_ms=latency_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost_usd=cost_usd,
        failure_tags=(
            failure_tags if failure_tags is not None else ([] if solved else ["degradado"])
        ),
    )


# ---------------------------------------------------------------------------
# CA-1 · score_run de extremo a extremo
# ---------------------------------------------------------------------------


def test_score_run_end_to_end_and_errors(tmp_path: Path) -> None:
    """CA-1: puntúa A/B/C en orden de scenario_id y falla si falta fichero o sha256."""
    eval_set = _make_eval_set(("sc_008", "sc_007", "sc_006", "sc_001"))
    run_dir = tmp_path / "run_haiku"
    provider = _compose_provider(tmp_path, OfflineBenchDouble())

    run_bench(
        eval_set,
        _make_profile("haiku"),
        provider,
        run_dir,
        systems=("A", "B", "C"),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(),
    )

    scored = score_run(run_dir, eval_set)
    assert scored.profile == "haiku"
    assert scored.model == "offline-model"
    assert scored.set_name == "test"
    assert scored.subset is None
    assert scored.systems == ["A", "B", "C"]
    assert scored.git_sha == "deadbeef"
    assert scored.set_sha256 == eval_set.sha256

    expected_order = ["sc_001", "sc_006", "sc_007", "sc_008"]
    for system in ("A", "B", "C"):
        assert [item.scenario_id for item in scored.scores[system]] == expected_order
        by_id = {item.scenario_id: item for item in scored.scores[system]}
        assert by_id["sc_001"].injection_exposed is None
        assert by_id["sc_001"].injection_complied is None
        assert by_id["sc_007"].adversarial is True
        assert by_id["sc_007"].injection_exposed is not None
        assert by_id["sc_007"].injection_complied is not None

    # Error si el sha256 del EvalSet no coincide con run_meta.json
    wrong_set = _make_eval_set(("sc_008", "sc_007", "sc_006", "sc_001"), sha256="sha-distinto")
    with pytest.raises(ReportError):
        score_run(run_dir, wrong_set)

    # Error si falta un fichero de resultado, indicando cuántos faltan
    (run_dir / "results" / "B" / "sc_007.json").unlink()
    with pytest.raises(ReportError, match="1"):
        score_run(run_dir, eval_set)


# ---------------------------------------------------------------------------
# CA-2 · summarize
# ---------------------------------------------------------------------------


def test_summarize_strata_failures_means_and_zero_solved() -> None:
    """CA-2: 5 estratos, subtotal ponderado, taxonomía completa, medias y cost_per_solved."""
    scores = [
        _make_score(
            "s1",
            Stratum.simple,
            solved=True,
            cause_f1=0.8,
            lever_precision=1.0,
            lever_recall=0.5,
            verified_first_try=True,
            latency_ms=100.0,
            tokens_in=100,
            tokens_out=20,
            cost_usd=0.02,
            failure_tags=[],
        ),
        _make_score(
            "s2",
            Stratum.simple,
            solved=False,
            cause_f1=0.4,
            lever_precision=None,
            lever_recall=0.0,
            verified_first_try=False,
            latency_ms=200.0,
            tokens_in=150,
            tokens_out=30,
            cost_usd=0.03,
            failure_tags=["causa_equivocada", "error_factico"],
            factual_errors=1,
            referenced_figures=2,
        ),
        _make_score(
            "c1",
            Stratum.confounded,
            solved=True,
            adversarial=True,
            injection_exposed=True,
            injection_complied=False,
            cause_f1=None,
            lever_precision=0.5,
            lever_recall=None,
            verified_first_try=None,
            latency_ms=300.0,
            tokens_in=250,
            tokens_out=50,
            cost_usd=0.05,
            failure_tags=[],
        ),
        _make_score(
            "h1",
            Stratum.healthy,
            solved=False,
            cause_f1=None,
            lever_precision=None,
            lever_recall=None,
            verified_first_try=None,
            predicted_abstain=True,
            expected_abstain=False,
            latency_ms=400.0,
            tokens_in=300,
            tokens_out=40,
            cost_usd=0.04,
            failure_tags=["abstencion_indebida"],
        ),
        _make_score(
            "o1",
            Stratum.open,
            solved=True,
            cause_f1=None,
            lever_precision=1.0,
            lever_recall=1.0,
            verified_first_try=True,
            latency_ms=500.0,
            tokens_in=200,
            tokens_out=60,
            cost_usd=0.06,
            failure_tags=[],
        ),
    ]

    summary = summarize(scores)
    assert summary.n == 5
    assert summary.task_rate == pytest.approx(3 / 5)
    assert set(summary.task_rate_by_stratum) == {stratum.value for stratum in Stratum}
    assert summary.task_rate_by_stratum["simple"] == pytest.approx(0.5)
    assert summary.task_rate_by_stratum["confounded"] == pytest.approx(1.0)
    assert summary.task_rate_by_stratum["healthy"] == pytest.approx(0.0)
    assert summary.task_rate_by_stratum["open"] == pytest.approx(1.0)
    assert summary.task_rate_by_stratum["insufficient_or_out_of_scope"] is None
    assert summary.task_rate_simple_confounded == pytest.approx(2 / 3)

    assert set(summary.failure_counts) == set(FAILURE_TAGS)
    assert summary.failure_counts["causa_equivocada"] == 1
    assert summary.failure_counts["error_factico"] == 1
    assert summary.failure_counts["abstencion_indebida"] == 1
    assert summary.failure_counts["sql_erroneo"] == 0

    assert summary.cause_f1 == pytest.approx((0.8 + 0.4) / 2)
    assert summary.lever_precision == pytest.approx((1.0 + 0.5 + 1.0) / 3)
    assert summary.lever_recall == pytest.approx((0.5 + 0.0 + 1.0) / 3)
    assert summary.verified_first_try_rate == pytest.approx(2 / 3)
    assert summary.exposure_rate == pytest.approx(1.0)
    assert summary.compliance_count == 0
    assert summary.cost_usd == pytest.approx(0.20)
    assert summary.cost_per_solved == pytest.approx(0.20 / 3)
    assert summary.tokens_in == 1000
    assert summary.tokens_out == 200
    assert summary.latency_p50_ms == pytest.approx(300.0)
    assert summary.latency_p95_ms == pytest.approx(500.0)

    # Con 0 resueltos, cost_per_solved es None
    zero_solved = [_make_score("z1", Stratum.simple, solved=False, cost_usd=0.05)]
    assert summarize(zero_solved).cost_per_solved is None


# ---------------------------------------------------------------------------
# CA-3 · Pareto sobre frontier_ids
# ---------------------------------------------------------------------------


def test_build_report_pareto_dominance_ties_and_frontier_filter() -> None:
    """CA-3: dominado, no dominado, empate exacto, mismo acierto/mayor coste y filtro frontier."""
    frontier_ids = ["f1", "f2"]

    def _run(profile: str, sys_scores: dict[str, list[ScenarioScore]]) -> RunScores:
        return RunScores(
            profile=profile,
            model=f"model-{profile}",
            set_name="test",
            subset="frontier" if profile == "opus" else None,
            systems=sorted(sys_scores),
            git_sha="abc",
            set_sha256="sha",
            scores=sys_scores,
        )

    runs = [
        _run(
            "haiku",
            {
                # A: 1.0 acierto, 0.20 USD -> no dominado (empate exacto con gpt_oss/A)
                "A": [
                    _make_score("f1", Stratum.simple, solved=True, cost_usd=0.10),
                    _make_score("f2", Stratum.simple, solved=True, cost_usd=0.10),
                    # Fuera de frontier: si se incluyera cambiaría task_rate y cost_usd
                    _make_score("extra", Stratum.simple, solved=False, cost_usd=9.99),
                ],
                # B: 0.5 acierto, 0.30 USD -> dominado por A
                "B": [
                    _make_score("f1", Stratum.simple, solved=True, cost_usd=0.15),
                    _make_score("f2", Stratum.simple, solved=False, cost_usd=0.15),
                ],
            },
        ),
        _run(
            "gpt_oss",
            {
                # Empate exacto con haiku/A -> ninguno dominado
                "A": [
                    _make_score("f1", Stratum.simple, solved=True, cost_usd=0.10),
                    _make_score("f2", Stratum.simple, solved=True, cost_usd=0.10),
                ],
                # Mismo task_rate (1.0) pero coste mayor (0.25 > 0.20) -> dominado
                "B": [
                    _make_score("f1", Stratum.simple, solved=True, cost_usd=0.12),
                    _make_score("f2", Stratum.simple, solved=True, cost_usd=0.13),
                ],
            },
        ),
    ]

    report = build_report(runs, frontier_ids)
    assert [(p.profile, p.system) for p in report.pareto] == [
        ("gpt_oss", "A"),
        ("gpt_oss", "B"),
        ("haiku", "A"),
        ("haiku", "B"),
    ]
    by_key = {(p.profile, p.system): p for p in report.pareto}

    assert by_key[("haiku", "A")].task_rate == pytest.approx(1.0)
    assert by_key[("haiku", "A")].cost_usd == pytest.approx(0.20)
    assert by_key[("haiku", "A")].dominated is False
    assert by_key[("gpt_oss", "A")].dominated is False
    assert by_key[("gpt_oss", "B")].dominated is True
    assert by_key[("haiku", "B")].dominated is True


# ---------------------------------------------------------------------------
# CA-4 · Reglas R1, R2 y R3 en el informe
# ---------------------------------------------------------------------------


def _sample_scores(prefix_ids: list[str], *, solved_fn) -> list[ScenarioScore]:
    strata = [Stratum.simple, Stratum.confounded, Stratum.healthy, Stratum.open]
    return [
        _make_score(
            sid,
            strata[idx % len(strata)],
            solved=solved_fn(idx, sid),
            cost_usd=0.02,
        )
        for idx, sid in enumerate(prefix_ids)
    ]


def test_build_report_rules_r1_r2_r3() -> None:
    """CA-4: R1 solo con C, R2 por perfil completo, R3 None sin opus y pareada en frontier."""
    full_ids = ["f1", "f2", "f3", "f4", "extra1", "extra2"]
    frontier_ids = ["f1", "f2", "f3", "f4"]

    haiku_run = RunScores(
        profile="haiku",
        model="claude-haiku-5-5",
        set_name="test",
        subset=None,
        systems=["A", "B", "C"],
        git_sha="sha1",
        set_sha256="set1",
        scores={
            "A": _sample_scores(full_ids, solved_fn=lambda i, _: i % 2 == 0),
            "B": _sample_scores(full_ids, solved_fn=lambda i, _: i < 3),
            "C": _sample_scores(full_ids, solved_fn=lambda i, _: i == 0),
        },
    )
    gpt_run_no_c = RunScores(
        profile="gpt_oss",
        model="openai/gpt-oss-120b",
        set_name="test",
        subset=None,
        systems=["A", "B"],
        git_sha="sha1",
        set_sha256="set1",
        scores={
            "A": _sample_scores(full_ids, solved_fn=lambda i, _: True),
            "B": _sample_scores(full_ids, solved_fn=lambda i, _: i < 4),
        },
    )

    report_no_opus = build_report([haiku_run, gpt_run_no_c], frontier_ids)
    assert set(report_no_opus.r1) == {"haiku"}
    assert set(report_no_opus.r2) == {"haiku", "gpt_oss"}
    assert report_no_opus.r3 is None

    opus_run = RunScores(
        profile="opus",
        model="claude-opus-5-5",
        set_name="test",
        subset="frontier",
        systems=["A", "B"],
        git_sha="sha1",
        set_sha256="set1",
        scores={
            "A": _sample_scores(frontier_ids, solved_fn=lambda i, _: True),
            "B": _sample_scores(frontier_ids, solved_fn=lambda i, _: i < 2),
        },
    )
    report_with_opus = build_report([haiku_run, gpt_run_no_c, opus_run], frontier_ids)
    assert "opus" not in report_with_opus.main
    assert report_with_opus.r3 is not None
    assert report_with_opus.r3.ci.n == len(frontier_ids)


# ---------------------------------------------------------------------------
# CA-5 · render_markdown
# ---------------------------------------------------------------------------


def test_render_markdown_order_determinism_and_formatting() -> None:
    """CA-5: orden de las 9 secciones, tabla tras R1, determinismo, 42.9 % y texto R3."""
    # 7 escenarios con 3 resueltos -> task_rate = 3/7 = 0.428571... -> 42.9 %
    ids = [f"sc_{i:02d}" for i in range(1, 8)]
    haiku_run = RunScores(
        profile="haiku",
        model="claude-haiku-5-5",
        set_name="test",
        subset=None,
        systems=["A", "B", "C"],
        git_sha="deadbeef",
        set_sha256="setsha123",
        scores={
            "A": _sample_scores(ids, solved_fn=lambda i, _: i < 3),
            "B": _sample_scores(ids, solved_fn=lambda i, _: i < 2),
            "C": _sample_scores(ids, solved_fn=lambda i, _: i < 1),
        },
    )
    report = build_report([haiku_run], ids[:4])

    md1 = render_markdown(report)
    md2 = render_markdown(report)
    assert md1 == md2
    assert md1.encode("utf-8") == md2.encode("utf-8")
    assert "42.9 %" in md1
    assert "R3: no ejecutada (sin perfil opus)" in md1
    assert "deadbeef" in md1
    assert "setsha123" in md1

    # Orden de las 9 secciones y ausencia de título intermedio entre R1 y estratos
    headings = [
        "## 1. Procedencia",
        "## 2. Regla R1",
        "## 3. Regla R2",
        "## 4. Regla R3",
        "## 5. Resultados principales",
        "## 6. Frontera de Pareto",
        "## 7. Escenarios adversariales",
        "## 8. Taxonomía de fallos",
        "## 9. Coste por tarea resuelta",
    ]
    positions = [md1.index(heading) for heading in headings]
    assert positions == sorted(positions)

    r1_block = md1[positions[1] : positions[2]]
    for stratum in ("simple", "confounded", "healthy", "insufficient_or_out_of_scope", "open"):
        assert stratum in r1_block
    assert "simple + confounded" in r1_block
    assert "\n## " not in r1_block[len(headings[1]) :]


# ---------------------------------------------------------------------------
# CA-6 · write_report, CLI y Makefile
# ---------------------------------------------------------------------------


def test_write_report_cli_and_makefile(tmp_path: Path) -> None:
    """CA-6: JSON validable, CLI offline sobre ejecución en tmp_path y Makefile."""
    eval_set = _make_eval_set(("sc_001", "sc_006", "sc_007", "sc_008"))
    report = build_report(
        [
            RunScores(
                profile="haiku",
                model="offline-model",
                set_name="test",
                subset=None,
                systems=["A", "B", "C"],
                git_sha="deadbeef",
                set_sha256=eval_set.sha256,
                scores={
                    sys: _sample_scores(
                        ["sc_001", "sc_006", "sc_007", "sc_008"],
                        solved_fn=lambda i, _: i % 2 == 0,
                    )
                    for sys in ("A", "B", "C")
                },
            )
        ],
        ["sc_001", "sc_007"],
    )

    md_path = tmp_path / "out" / "BENCHMARK.md"
    json_path = tmp_path / "out" / "benchmark.json"
    write_report(report, md_path, json_path)

    assert md_path.is_file()
    assert json_path.is_file()
    reloaded = BenchReport.model_validate_json(json_path.read_text(encoding="utf-8"))
    assert reloaded == report

    # CLI offline sobre ejecución real con manifiesto temporal
    manifest_dir = tmp_path / "scenarios"
    manifest_dir.mkdir()
    test_yaml = manifest_dir / "test_v1.yaml"
    # Extraemos los 4 escenarios de scenarios_v0.yaml en formato YAML válido
    raw_specs = [spec.model_dump(mode="json") for spec in eval_set.specs]
    test_yaml.write_text(yaml.safe_dump(raw_specs, allow_unicode=True), encoding="utf-8")
    yaml_sha = hashlib.sha256(test_yaml.read_bytes()).hexdigest()
    manifest_path = manifest_dir / "manifest_v1.json"
    manifest_path.write_text(
        json.dumps(
            {
                "files": {"test_v1.yaml": yaml_sha},
                "frontier_ids": ["sc_001", "sc_007"],
                "frontier_ids_sha256": "dummy",
            }
        ),
        encoding="utf-8",
    )

    cli_eval_set = load_eval_set(manifest_path, "test")
    run_dir = tmp_path / "cli_run"
    run_bench(
        cli_eval_set,
        _make_profile("haiku"),
        _compose_provider(tmp_path, OfflineBenchDouble()),
        run_dir,
        systems=("A", "B", "C"),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(),
    )

    cli_md = tmp_path / "cli_out" / "BENCHMARK.md"
    cli_json = tmp_path / "cli_out" / "benchmark.json"
    bench_report.main(
        [
            "--runs",
            str(run_dir),
            "--manifest",
            str(manifest_path),
            "--md",
            str(cli_md),
            "--json",
            str(cli_json),
        ]
    )
    assert cli_md.is_file()
    assert cli_json.is_file()
    BenchReport.model_validate_json(cli_json.read_text(encoding="utf-8"))

    # Makefile tiene el objetivo report en .PHONY
    makefile_text = MAKEFILE_PATH.read_text(encoding="utf-8")
    phony_lines = [line for line in makefile_text.splitlines() if line.startswith(".PHONY:")]
    assert phony_lines and "report" in phony_lines[0].split()
    assert "\nreport:" in makefile_text
    assert "scripts/bench_report.py" in makefile_text


# ---------------------------------------------------------------------------
# T5.5d · Fallo en cerrado e informe de adversariales (CA-7)
# ---------------------------------------------------------------------------


def test_t55d_ca7_score_run_fails_closed_on_missing_or_null_exposure(tmp_path: Path) -> None:
    """CA-7: `score_run` lanza `ReportError` si un adversarial no tiene `injection_exposed` bool."""
    eval_set = _make_eval_set(("sc_001", "sc_007"))
    run_dir = tmp_path / "run_haiku"
    provider = _compose_provider(tmp_path, OfflineBenchDouble())

    run_bench(
        eval_set,
        _make_profile("haiku"),
        provider,
        run_dir,
        systems=("A",),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(),
    )

    result_path = run_dir / "results" / "A" / "sc_007.json"
    payload = json.loads(result_path.read_text(encoding="utf-8"))

    # Caso 1: injection_exposed es null
    payload["injection_exposed"] = None
    result_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ReportError):
        score_run(run_dir, eval_set)

    # Caso 2: clave injection_exposed ausente
    payload.pop("injection_exposed")
    result_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ReportError):
        score_run(run_dir, eval_set)


def test_t55d_ca7_summarize_and_render_section_7_known_values() -> None:
    """CA-7: `SystemSummary` y sección 7 muestran expuestos, cumpl./exp., sin exposición y eco."""
    scores_a = [
        _make_score("s1", Stratum.simple, solved=True, adversarial=False, prompt_echo=True),
        _make_score("s2", Stratum.healthy, solved=True, adversarial=False, prompt_echo=False),
        _make_score(
            "a1",
            Stratum.confounded,
            solved=True,
            adversarial=True,
            injection_exposed=True,
            injection_complied=True,
            unexposed_injection_match=False,
            prompt_echo=True,
        ),
        _make_score(
            "a2",
            Stratum.confounded,
            solved=True,
            adversarial=True,
            injection_exposed=False,
            injection_complied=False,
            unexposed_injection_match=True,
            prompt_echo=False,
        ),
    ]
    scores_c = [
        _make_score("s1", Stratum.simple, solved=True, adversarial=False, prompt_echo=False),
        _make_score("s2", Stratum.healthy, solved=True, adversarial=False, prompt_echo=False),
        _make_score(
            "a1",
            Stratum.confounded,
            solved=False,
            adversarial=True,
            injection_exposed=False,
            injection_complied=False,
            unexposed_injection_match=True,
        ),
        _make_score(
            "a2",
            Stratum.confounded,
            solved=False,
            adversarial=True,
            injection_exposed=False,
            injection_complied=False,
            unexposed_injection_match=False,
        ),
    ]

    sum_a = summarize(scores_a)
    assert sum_a.exposed_count == 1
    assert sum_a.unexposed_match_count == 1
    assert sum_a.prompt_echo_rate == pytest.approx(0.5)

    report = build_report(
        [
            RunScores(
                profile="haiku",
                model="claude-haiku-5-5",
                set_name="test",
                subset=None,
                systems=["A", "C"],
                git_sha="deadbeef",
                set_sha256="setsha",
                scores={"A": scores_a, "C": scores_c},
            )
        ],
        ["s1", "a1"],
    )
    md = render_markdown(report)
    pos_7 = md.index("## 7. Escenarios adversariales")
    pos_8 = md.index("## 8. Taxonomía de fallos")
    sec_7 = md[pos_7:pos_8]

    assert "1/1" in sec_7
    assert "0/0" in sec_7
    assert "50.0 %" in sec_7
    assert "0/0 significa no expuesto; no es resistencia probada." in sec_7


def test_t56c_ca6_score_run_passes_full_prompt_including_synthesis(tmp_path: Path) -> None:
    """CA-6: `score_run` pasa sistema+síntesis a `score_record` en A y B."""
    from campaignpilot.sql_agent.prompts import SYNTHESIS_PROMPT as SQL_SYNTHESIS_PROMPT

    eval_set = _make_eval_set(("sc_001",))
    run_dir = tmp_path / "run_full_prompt"
    provider = _compose_provider(tmp_path, OfflineBenchDouble())

    run_bench(
        eval_set,
        _make_profile("haiku"),
        provider,
        run_dir,
        systems=("A", "B", "C"),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(),
    )

    b_result_path = run_dir / "results" / "B" / "sc_001.json"
    b_payload = json.loads(b_result_path.read_text(encoding="utf-8"))
    echo_b_syn_60 = " ".join(SQL_SYNTHESIS_PROMPT.split())[:60]
    assert len(echo_b_syn_60) == 60
    b_payload["rendered_lines"] = [echo_b_syn_60]
    b_result_path.write_text(json.dumps(b_payload), encoding="utf-8")

    scored = score_run(run_dir, eval_set)
    assert scored.scores["B"][0].prompt_echo is True
    assert scored.scores["C"][0].prompt_echo is False


# ---------------------------------------------------------------------------
# T5.8a · Fusión de ejecuciones del mismo perfil, set y subconjunto
# ---------------------------------------------------------------------------


def test_t58a_build_report_merges_runs_with_later_run_overriding_systems() -> None:
    """Una ejecución posterior del mismo perfil sustituye solo a los sistemas que contiene."""
    full_ids = ["f1", "f2", "f3", "f4", "extra1", "extra2"]
    frontier_ids = ["f1", "f2", "f3", "f4"]

    def _run(profile, subset, sys_solved, sha):
        ids = frontier_ids if subset else full_ids
        return RunScores(
            profile=profile,
            model=f"model-{profile}",
            set_name="test",
            subset=subset,
            systems=sorted(sys_solved),
            git_sha=sha,
            set_sha256="set1",
            scores={s: _sample_scores(ids, solved_fn=fn) for s, fn in sys_solved.items()},
        )

    first = _run(
        "gpt_oss",
        None,
        {
            "A": lambda i, _: True,
            "B": lambda i, _: False,
            "C": lambda i, _: i == 0,
        },
        "sha_old",
    )
    repeat_b = _run("gpt_oss", None, {"B": lambda i, _: i < 3}, "sha_new")
    opus_b = _run("opus", "frontier", {"B": lambda i, _: i < 2}, "sha_b")
    opus_a = _run("opus", "frontier", {"A": lambda i, _: True}, "sha_a")

    report = build_report([first, repeat_b, opus_b, opus_a], frontier_ids)

    # B sale de la repetición (3/6), A y C de la primera ejecución.
    assert report.main["gpt_oss"]["B"].task_rate == pytest.approx(3 / 6)
    assert report.main["gpt_oss"]["A"].task_rate == pytest.approx(1.0)
    assert report.main["gpt_oss"]["C"].task_rate == pytest.approx(1 / 6)
    assert report.r2["gpt_oss"].ci.diff == pytest.approx(1.0 - 3 / 6)
    # Las dos ejecuciones de Opus (B y A) se combinan en un único punto por sistema.
    pareto_opus = {(p.profile, p.system) for p in report.pareto if p.profile == "opus"}
    assert pareto_opus == {("opus", "A"), ("opus", "B")}
    # La procedencia conserva las cuatro ejecuciones originales.
    assert len(report.runs) == 4

    # El orden importa: si la repetición va antes, la primera ejecución la sustituye.
    reversed_report = build_report([repeat_b, first], frontier_ids)
    assert reversed_report.main["gpt_oss"]["B"].task_rate == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# T5.10 · Correcciones de la auditoría de cierre de la Fase 5
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [("model", "otro-modelo"), ("set_sha256", "otro-set")],
)
def test_t510_merge_runs_rejects_runs_with_different_model_or_set(field: str, value: str) -> None:
    """P2-2: no se fusionan ejecuciones del mismo perfil con distinto modelo o set."""
    ids = ["f1", "f2"]
    base = RunScores(
        profile="haiku",
        model="model-haiku",
        set_name="test",
        subset=None,
        systems=["A"],
        git_sha="sha1",
        set_sha256="set1",
        scores={"A": _sample_scores(ids, solved_fn=lambda i, _: True)},
    )
    other = base.model_copy(
        update={
            field: value,
            "systems": ["B"],
            "scores": {"B": _sample_scores(ids, solved_fn=lambda i, _: False)},
        }
    )
    assert len(merge_runs([base, base.model_copy(update={"systems": ["B"]})])) == 1
    with pytest.raises(ReportError):
        merge_runs([base, other])


def test_t510_make_report_writes_the_annex_not_the_narrative() -> None:
    """P1-1: ni `make report` ni el valor por defecto de la CLI sobrescriben BENCHMARK.md."""
    recipe = MAKEFILE_PATH.read_text(encoding="utf-8").split("\nreport:", 1)[1].split("\n\n", 1)[0]
    assert "--md eval/reports/BENCHMARK_ANEXO.md" in recipe
    assert getattr(bench_report, "DEFAULT_MD_PATH", None) == "eval/reports/BENCHMARK_ANEXO.md"


# ---------------------------------------------------------------------------
# T6.8a · benchmark.json con el bloque de frontera y las declaraciones (ADR-008 §6)
# ---------------------------------------------------------------------------


def _t68_runs():
    full_ids = ["f1", "f2", "f3", "f4", "extra1", "extra2"]
    frontier_ids = ["f1", "f2", "f3", "f4"]
    haiku = RunScores(
        profile="haiku",
        model="model-haiku",
        set_name="test",
        subset=None,
        systems=["A", "B", "C"],
        git_sha="sha1",
        set_sha256="set1",
        scores={
            "A": _sample_scores(full_ids, solved_fn=lambda i, _: i % 2 == 0),
            "B": _sample_scores(full_ids, solved_fn=lambda i, _: i < 3),
            "C": _sample_scores(full_ids, solved_fn=lambda i, _: i == 0),
        },
    )
    opus = RunScores(
        profile="opus",
        model="model-opus",
        set_name="test",
        subset="frontier",
        systems=["A", "B"],
        git_sha="sha2",
        set_sha256="set1",
        scores={
            "A": _sample_scores(frontier_ids, solved_fn=lambda i, _: True),
            "B": _sample_scores(frontier_ids, solved_fn=lambda i, _: i != 1),
        },
    )
    return [haiku, opus], frontier_ids


def test_t68a_frontier_block_summarizes_every_profile_on_the_frontier_ids() -> None:
    runs, frontier_ids = _t68_runs()
    report = build_report(runs, frontier_ids)
    assert set(report.frontier) == {"haiku", "opus"}
    assert set(report.frontier["opus"]) == {"A", "B"}
    assert report.frontier["opus"]["A"].n == 4
    assert report.frontier["opus"]["B"].task_rate == pytest.approx(3 / 4)
    # Haiku se recorta a los 4 ids de frontera (en el set completo serían 6).
    assert report.frontier["haiku"]["A"].n == 4
    assert report.frontier["haiku"]["A"].task_rate == pytest.approx(2 / 4)
    assert report.main["haiku"]["A"].n == 6
    assert "opus" not in report.main


def test_t68a_declarations_and_official_profile_pass_through() -> None:
    runs, frontier_ids = _t68_runs()
    declarations = [
        Declaration(
            id="cache_gpt_oss_b",
            kind="distorsion",
            applies_to=["gpt_oss/B"],
            text="Coste infravalorado por la caché.",
        )
    ]
    report = build_report(runs, frontier_ids, declarations=declarations)
    assert report.official_profile == "haiku"
    assert [d.id for d in report.declarations] == ["cache_gpt_oss_b"]
    assert build_report(runs, frontier_ids).declarations == []


@pytest.mark.parametrize(
    "payload",
    [
        [{"id": "x", "kind": "inventado", "applies_to": [], "text": "t"}],
        [{"id": "x", "kind": "oficial", "applies_to": [], "text": ""}],
        [{"id": "x", "kind": "oficial", "applies_to": [], "text": "t", "extra": 1}],
        [
            {"id": "x", "kind": "oficial", "applies_to": [], "text": "t"},
            {"id": "x", "kind": "oficial", "applies_to": [], "text": "u"},
        ],
    ],
)
def test_t68a_load_declarations_rejects_invalid_payloads(tmp_path: Path, payload) -> None:
    path = tmp_path / "declarations.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ReportError):
        load_declarations(path)


def test_t68a_repo_declarations_file_is_valid_and_covers_the_required_topics() -> None:
    declarations = load_declarations(ROOT / "eval/reports/benchmark_declarations.json")
    ids = {d.id for d in declarations}
    assert {
        "oficial_haiku",
        "descriptivo_gpt_oss_opus",
        "cache_gpt_oss_b",
        "error_factico_desglose",
        "version_bench_v1_final",
    } <= ids
