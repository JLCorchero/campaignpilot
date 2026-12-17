"""Contrato HTTP de la API de la demo (T4.3, Entrega 1: pruebas en rojo)."""

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.tools import ComparePeriodsArgs, compare_periods
from campaignpilot.api.app import ApiConfig, create_app
from campaignpilot.contracts import AgentAnswer, AnswerStatus, Claim, EvidenceRef, RootCause
from campaignpilot.llm.providers import (
    ChatResponse,
    FallbackProvider,
    ProviderError,
    ScriptedProvider,
    ToolCall,
)
from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

_ROOT = Path(__file__).resolve().parents[2]
_SCENARIOS = _ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"
_TODAY = date(2026, 12, 12)
_ORIGIN = "http://localhost:5173"
_LIMIT_MESSAGE = (
    "Se ha alcanzado el límite de preguntas en vivo de hoy. Prueba el modo precalculado."
)
_DAILY_QUOTA_MESSAGE = (
    "El modelo gratuito ha agotado su cupo de hoy y el respaldo no está disponible. "
    "Prueba el modo precalculado."
)
_BUSY_MESSAGE = (
    "El modelo está saturado en este momento. Vuelve a intentarlo en un minuto "
    "o prueba el modo precalculado."
)
_FAKE_KEY = "sk-falsa-ca3-0123456789abcdef"
_FORBIDDEN_KEYS = {
    "anomalies",
    "expected_status",
    "root_cause",
    "root_causes",
    "seed",
    "acceptable_levers",
    "affected_entities",
    "expected_facts",
    "fact_queries",
    "adversarial",
    "split",
}


def _keys(payload) -> set[str]:
    """Reúne todas las claves de un JSON, a cualquier profundidad."""
    found: set[str] = set()
    if isinstance(payload, dict):
        found |= set(payload)
        for value in payload.values():
            found |= _keys(value)
    elif isinstance(payload, list):
        for item in payload:
            found |= _keys(item)
    return found


@pytest.fixture(scope="module")
def cpa_evidence():
    """Evidencia real `cpa` de cmp_06 en 2026-W48, calculada con la herramienta sobre sc_001."""
    spec = next(s for s in load_scenarios(_SCENARIOS) if s.scenario_id == "sc_001")
    world, _ = materialize(spec)
    conn = load_world(world)
    try:
        ledger = EvidenceLedger()
        compare_periods(
            conn,
            ledger,
            ComparePeriodsArgs(
                entity="cmp_06", current="2026-W48", reference="2026-W47", metrics=["cpa"]
            ),
        )
        return ledger.get("ev_1")
    finally:
        conn.close()


def _live_script(evidence) -> list[ChatResponse]:
    """Guion: una herramienta real, un turno sin herramientas y una síntesis que cita ev_1."""
    answer = AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[RootCause.cpc_increase],
        claims=[
            Claim(
                text_template=f"El CPA de cmp_06 está respaldado por {{{evidence.evidence_id}}}.",
                refs=[
                    EvidenceRef(
                        evidence_id=evidence.evidence_id,
                        metric=evidence.metric,
                        entity=evidence.entity,
                        period=evidence.period,
                    )
                ],
            )
        ],
        actions=[],
    )
    tool_turn = ChatResponse(
        content=None,
        tool_calls=[
            ToolCall(
                id="cmp",
                name="compare_periods",
                arguments={
                    "entity": "cmp_06",
                    "current": "2026-W48",
                    "reference": "2026-W47",
                    "metrics": ["cpa"],
                },
            )
        ],
        provider="scripted",
        model="scripted-model",
    )
    plain_turn = ChatResponse(content=None, provider="scripted", model="scripted-model")
    synthesis = ChatResponse(
        content=answer.model_dump_json(), provider="scripted", model="scripted-model"
    )
    return [tool_turn, plain_turn, synthesis]


class _Factory:
    """Fábrica de proveedores scripted que recuerda cada instancia creada."""

    def __init__(self, evidence) -> None:
        self.evidence = evidence
        self.created: list[ScriptedProvider] = []

    def __call__(self) -> ScriptedProvider:
        provider = ScriptedProvider(_live_script(self.evidence))
        self.created.append(provider)
        return provider


def _config(tmp_path: Path, **overrides) -> ApiConfig:
    values = {
        "allowed_origin": _ORIGIN,
        "trusted_proxies": frozenset(),
        "scenarios_path": _SCENARIOS,
        "precomputed_dir": tmp_path / "precomputed",
        "counter_path": tmp_path / "contador.json",
        "daily_limit": 20,
        "per_ip_limit": 3,
    }
    values.update(overrides)
    return ApiConfig(**values)


def _client(config: ApiConfig, provider_factory=None) -> TestClient:
    return TestClient(create_app(config, provider_factory, today=lambda: _TODAY))


def _precomputed_payload(scenario_id: str = "sc_001") -> dict:
    return {
        "scenario_id": scenario_id,
        "mode": "precomputed",
        "status": "answered",
        "text_lines": ["El CPA de cmp_06 sube un 12,3 %."],
        "segments": [[{"text": "El CPA de cmp_06 sube un 12,3 %.", "evidence_id": None}]],
        "actions": [],
        "evidences": [],
        "trace": [],
        "degraded_reason": None,
    }


def _write_precomputed(config: ApiConfig, scenario_id: str = "sc_001") -> None:
    config.precomputed_dir.mkdir(parents=True, exist_ok=True)
    (config.precomputed_dir / f"{scenario_id}.json").write_text(
        json.dumps(_precomputed_payload(scenario_id), ensure_ascii=False), encoding="utf-8"
    )


def _ask(
    client: TestClient,
    *,
    scenario_id: str = "sc_001",
    question: str = "¿Por qué ha subido el CPC de Meta?",
    mode: str = "precomputed",
    headers: dict[str, str] | None = None,
):
    return client.post(
        "/api/ask",
        json={"scenario_id": scenario_id, "question": question, "mode": mode},
        headers=headers or {},
    )


# --- Salud y lista de escenarios ---


def test_health_responde_ok(tmp_path):
    response = _client(_config(tmp_path)).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_scenarios_devuelve_solo_id_pregunta_y_estrato(tmp_path):
    scenarios = load_scenarios(_SCENARIOS)
    response = _client(_config(tmp_path)).get("/api/scenarios")
    assert response.status_code == 200
    assert response.json() == [
        {"scenario_id": s.scenario_id, "question": s.question, "stratum": s.stratum.value}
        for s in scenarios
    ]


# --- CA-1: modo precalculado sin proveedor ---


def test_modo_precalculado_responde_sin_proveedor(tmp_path):
    config = _config(tmp_path)
    _write_precomputed(config)
    response = _ask(_client(config, provider_factory=None), mode="precomputed")
    assert response.status_code == 200
    assert response.json() == _precomputed_payload()


def test_modo_precalculado_no_invoca_al_proveedor(tmp_path):
    config = _config(tmp_path)
    _write_precomputed(config)
    calls: list[str] = []

    def factory() -> ScriptedProvider:
        calls.append("llamada")
        return ScriptedProvider([])

    response = _ask(_client(config, provider_factory=factory), mode="precomputed")
    assert response.status_code == 200
    assert calls == []


def test_precalculado_ausente_da_404_con_mensaje(tmp_path):
    response = _ask(_client(_config(tmp_path)), scenario_id="sc_001", mode="precomputed")
    assert response.status_code == 404
    detail = response.json().get("detail")
    assert isinstance(detail, str) and detail


def test_modo_en_vivo_sin_proveedor_responde_503(tmp_path):
    response = _ask(_client(_config(tmp_path), provider_factory=None), mode="live")
    assert response.status_code == 503
    detail = response.json().get("detail")
    assert isinstance(detail, str) and detail


# --- CA-2: límites del modo en vivo a través de la API ---


def test_cuarta_llamada_en_vivo_de_la_misma_ip_da_429(tmp_path, cpa_evidence):
    config = _config(tmp_path, per_ip_limit=3, daily_limit=20)
    factory = _Factory(cpa_evidence)
    client = _client(config, factory)
    for _ in range(3):
        assert _ask(client, mode="live").status_code == 200
    response = _ask(client, mode="live")
    assert response.status_code == 429
    assert response.json() == {"detail": _LIMIT_MESSAGE}
    assert len(factory.created) == 3, "un 429 no debe crear proveedor ni llamar al LLM"


def test_llamada_que_supera_el_cupo_diario_da_429_con_ips_distintas(tmp_path, cpa_evidence):
    config = _config(tmp_path, trusted_proxies=frozenset({"testclient"}), daily_limit=2)
    client = _client(config, _Factory(cpa_evidence))
    headers = {"X-Forwarded-For": "10.0.0.1"}
    assert _ask(client, mode="live", headers=headers).status_code == 200
    assert _ask(client, mode="live", headers={"X-Forwarded-For": "10.0.0.2"}).status_code == 200
    response = _ask(client, mode="live", headers={"X-Forwarded-For": "10.0.0.3"})
    assert response.status_code == 429
    assert response.json() == {"detail": _LIMIT_MESSAGE}


def test_contador_persiste_entre_instancias_de_la_app(tmp_path, cpa_evidence):
    config = _config(tmp_path, trusted_proxies=frozenset({"testclient"}), daily_limit=1)
    first = _client(config, _Factory(cpa_evidence))
    assert _ask(first, mode="live", headers={"X-Forwarded-For": "10.0.0.1"}).status_code == 200
    second = _client(config, _Factory(cpa_evidence))
    response = _ask(second, mode="live", headers={"X-Forwarded-For": "10.0.0.2"})
    assert response.status_code == 429


def test_fichero_de_contador_corrupto_no_bloquea_la_app(tmp_path, cpa_evidence):
    config = _config(tmp_path)
    config.counter_path.write_text("{no es json", encoding="utf-8")
    response = _ask(_client(config, _Factory(cpa_evidence)), mode="live")
    assert response.status_code == 200


# --- CA-3: nada de la verdad ni de secretos en las respuestas ---


def test_respuestas_no_filtran_verdad_ni_claves(tmp_path, monkeypatch, cpa_evidence):
    monkeypatch.setenv("GROQ_API_KEY", _FAKE_KEY)
    monkeypatch.setenv("OPENROUTER_API_KEY", _FAKE_KEY)
    config = _config(tmp_path)
    _write_precomputed(config)
    client = _client(config, _Factory(cpa_evidence))
    responses = [
        client.get("/api/scenarios"),
        _ask(client, mode="precomputed"),
        _ask(client, mode="live"),
    ]
    for response in responses:
        assert response.status_code == 200
        assert not (_keys(response.json()) & _FORBIDDEN_KEYS)
        assert _FAKE_KEY not in response.text


# --- CA-4: modo en vivo con ScriptedProvider ---


def test_modo_en_vivo_devuelve_estado_render_y_evidencias_citadas(tmp_path, cpa_evidence):
    factory = _Factory(cpa_evidence)
    response = _ask(_client(_config(tmp_path), factory), scenario_id="sc_001", mode="live")
    assert response.status_code == 200
    body = response.json()
    assert body["scenario_id"] == "sc_001"
    assert body["mode"] == "live"
    assert body["status"] == "answered"
    assert body["text_lines"]
    assert not any("{ev_" in line for line in body["text_lines"])
    assert [item["evidence_id"] for item in body["evidences"]] == [cpa_evidence.evidence_id]
    cited = body["evidences"][0]
    assert cited["metric"] == "cpa"
    assert cited["entity"] == "cmp_06"
    assert cited["period"] == "2026-W48"
    assert any(step["tool"] == "compare_periods" for step in body["trace"])
    assert len(body["segments"]) == len(body["text_lines"])
    for line, segments in zip(body["text_lines"], body["segments"], strict=True):
        assert "".join(segment["text"] for segment in segments) == line
    marked = [seg["evidence_id"] for line in body["segments"] for seg in line if seg["evidence_id"]]
    assert marked == [cpa_evidence.evidence_id]
    assert len(factory.created) == 1
    assert len(factory.created[0].requests) == 3


# --- CA-5: lista cerrada de ids y límites de la pregunta ---


def test_id_fuera_de_lista_cerrada_da_404_propio_sin_leer_disco(tmp_path):
    config = _config(tmp_path)
    (tmp_path / "x.json").write_text(json.dumps(_precomputed_payload("../x")), encoding="utf-8")
    client = _client(config)
    closed = [_ask(client, scenario_id=s, mode="precomputed") for s in ("../x", "sc_999")]
    missing = _ask(client, scenario_id="sc_001", mode="precomputed")
    for response in closed:
        assert response.status_code == 404
    assert closed[0].json()["detail"] == closed[1].json()["detail"]
    assert missing.status_code == 404
    assert missing.json()["detail"] != closed[0].json()["detail"]


@pytest.mark.parametrize("scenario_id", ["../x", "sc_999"])
def test_id_fuera_de_lista_cerrada_en_vivo_no_invoca_al_proveedor(tmp_path, scenario_id):
    calls: list[str] = []

    def factory() -> ScriptedProvider:
        calls.append("llamada")
        return ScriptedProvider([])

    response = _ask(_client(_config(tmp_path), factory), scenario_id=scenario_id, mode="live")
    assert response.status_code == 404
    assert calls == []


@pytest.mark.parametrize(
    ("question", "status"),
    [("x" * 501, 422), ("x" * 500, 200), ("", 422)],
)
def test_longitud_de_pregunta_en_sus_limites(tmp_path, question, status):
    config = _config(tmp_path)
    _write_precomputed(config)
    response = _ask(_client(config), question=question, mode="precomputed")
    assert response.status_code == status


def test_modo_fuera_del_literal_da_422(tmp_path):
    config = _config(tmp_path)
    _write_precomputed(config)
    response = _ask(_client(config), mode="batch")
    assert response.status_code == 422


# --- CA-6: IP por proxy de confianza a través de la API ---


def test_t49a_falsificar_el_primer_valor_de_xff_no_salta_el_limite_por_ip(tmp_path, cpa_evidence):
    """Enmienda 3 de ADR-005: la IP es la más a la derecha no fiable."""
    config = _config(tmp_path, trusted_proxies=frozenset({"testclient"}), per_ip_limit=1)
    client = _client(config, _Factory(cpa_evidence))
    assert (
        _ask(client, mode="live", headers={"X-Forwarded-For": "1.2.3.4, 5.6.7.8"}).status_code
        == 200
    )
    assert (
        _ask(client, mode="live", headers={"X-Forwarded-For": "9.9.9.9, 5.6.7.8"}).status_code
        == 429
    )
    assert (
        _ask(client, mode="live", headers={"X-Forwarded-For": "5.6.7.8, 1.2.3.4"}).status_code
        == 200
    )


@pytest.mark.parametrize("pregunta", ["   ", "\t\n ", ""])
def test_t49a_pregunta_vacia_o_de_espacios_da_422_y_no_gasta_cupo(tmp_path, cpa_evidence, pregunta):
    config = _config(tmp_path, per_ip_limit=1)
    client = _client(config, _Factory(cpa_evidence))
    body = {"scenario_id": "sc_001", "question": pregunta, "mode": "live"}
    assert client.post("/api/ask", json=body).status_code == 422
    assert _ask(client, mode="live").status_code == 200


def test_t49a_pregunta_se_recorta_y_el_limite_de_500_cuenta_tras_recortar(tmp_path):
    config = _config(tmp_path)
    _write_precomputed(config)
    client = _client(config)
    larga = "  " + "x" * 500 + "  "
    body = {"scenario_id": "sc_001", "question": larga, "mode": "precomputed"}
    assert client.post("/api/ask", json=body).status_code == 200
    body["question"] = "x" * 501
    assert client.post("/api/ask", json=body).status_code == 422


def test_sin_proxy_de_confianza_la_cabecera_xff_falsificada_se_ignora(tmp_path, cpa_evidence):
    config = _config(tmp_path, per_ip_limit=1)
    client = _client(config, _Factory(cpa_evidence))
    assert _ask(client, mode="live", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
    assert _ask(client, mode="live", headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 429


# --- CA-7: CORS ---


def test_preflight_desde_el_origen_configurado_recibe_la_cabecera(tmp_path):
    response = _client(_config(tmp_path)).options(
        "/api/ask",
        headers={
            "Origin": _ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.headers.get("access-control-allow-origin") == _ORIGIN


def test_preflight_desde_otro_origen_no_recibe_la_cabecera(tmp_path):
    response = _client(_config(tmp_path)).options(
        "/api/ask",
        headers={
            "Origin": "https://otro.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert "access-control-allow-origin" not in response.headers


# --- T6.7: cupo del proveedor y límite diario de la demo ---


class _FailingProvider:
    """Proveedor que falla en la primera llamada con un `ProviderError` dado."""

    name = "groq"
    model = "openai/gpt-oss-120b"

    def __init__(self, error_type: str, http_status: int | None) -> None:
        self.error_type = error_type
        self.http_status = http_status

    def chat(self, req):
        raise ProviderError(self.name, self.error_type, self.http_status)


def test_limite_diario_por_defecto_es_15(tmp_path):
    config = ApiConfig(
        scenarios_path=_SCENARIOS,
        precomputed_dir=tmp_path / "precomputed",
        counter_path=tmp_path / "contador.json",
    )
    assert config.daily_limit == 15


@pytest.mark.parametrize(
    ("error_type", "message"),
    [("cuota_diaria", _DAILY_QUOTA_MESSAGE), ("RateLimitError", _BUSY_MESSAGE)],
)
def test_429_del_proveedor_en_vivo_da_429_con_sugerencia(tmp_path, error_type, message):
    client = _client(_config(tmp_path), lambda: _FailingProvider(error_type, 429))
    response = _ask(client, mode="live")
    assert response.status_code == 429
    assert response.json() == {"detail": message}
    assert response.json()["detail"] != _LIMIT_MESSAGE


class _NamedFailingProvider(_FailingProvider):
    """`_FailingProvider` con nombre de proveedor configurable."""

    def __init__(self, name: str, error_type: str, http_status: int | None) -> None:
        super().__init__(error_type, http_status)
        self.name = name


@pytest.mark.parametrize(
    ("groq_error", "openrouter_error", "message"),
    [
        (("RateLimitError", 429), ("APIStatusError", 402), _BUSY_MESSAGE),
        (("RateLimitError", 429), ("NotFoundError", 404), _BUSY_MESSAGE),
        (("RateLimitError", 429), ("RateLimitError", 429), _BUSY_MESSAGE),
        (("cuota_diaria", 429), ("APIStatusError", 402), _DAILY_QUOTA_MESSAGE),
        (("cuota_diaria", 429), ("RateLimitError", 429), _DAILY_QUOTA_MESSAGE),
    ],
)
def test_fallo_del_respaldo_tras_429_de_groq_distingue_cupo_diario_de_saturacion(
    tmp_path, groq_error, openrouter_error, message
):
    def factory():
        return FallbackProvider(
            chain=[
                _NamedFailingProvider("groq", *groq_error),
                _NamedFailingProvider("openrouter", *openrouter_error),
            ],
            trace=[],
        )

    response = _ask(_client(_config(tmp_path), factory), mode="live")
    assert response.status_code == 429
    assert response.json() == {"detail": message}


@pytest.mark.parametrize("http_status", [500, 503, None])
def test_otro_error_del_proveedor_sigue_degradando_con_200(tmp_path, http_status):
    client = _client(_config(tmp_path), lambda: _FailingProvider("APIError", http_status))
    response = _ask(client, mode="live")
    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_data"
