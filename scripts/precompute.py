"""Precálculo y canario de la demo con el LLM real (T4.4). Fuera de `make check` y `make smoke`.

Uso:
    uv run python scripts/precompute.py            # escribe eval/precomputed/<id>.json
    uv run python scripts/precompute.py --canary   # solo informa, no escribe
    uv run python scripts/precompute.py --openrouter-smoke  # 1 síntesis strict contra OpenRouter
"""

import argparse
import json
import time
from pathlib import Path

from campaignpilot.agent.loop import AgentConfig, run_agent
from campaignpilot.api.app import response_from_run
from campaignpilot.config import get_settings
from campaignpilot.contracts import AgentAnswer
from campaignpilot.llm.cache import CachedProvider
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    ProviderError,
    make_groq,
    make_openrouter,
)
from campaignpilot.llm.schema import strict_schema
from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"
OUT_DIR = ROOT / "eval" / "precomputed"
CACHE_DIR = ROOT / "data" / "cache" / "llm"


class PacedProvider:
    """Ritmo explícito para la cuota gratuita de Groq (solo en este script, visible en consola).

    Espera `min_interval_s` entre llamadas y, ante un 429, espera `cooldown_s` y reintenta
    hasta `max_waits` veces. No es un reintento oculto del SDK: el producto no lo usa.
    """

    def __init__(
        self, inner, min_interval_s: float = 8.0, cooldown_s: float = 65.0, max_waits: int = 3
    ):
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.min_interval_s = min_interval_s
        self.cooldown_s = cooldown_s
        self.max_waits = max_waits
        self._last = 0.0

    def chat(self, req):
        for attempt in range(self.max_waits + 1):
            wait = self.min_interval_s - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                return self.inner.chat(req)
            except ProviderError as error:
                if error.http_status != 429 or attempt == self.max_waits:
                    raise
                print(f"    429 de {error.provider}: espero {self.cooldown_s:.0f} s")
                time.sleep(self.cooldown_s)
        raise AssertionError("inalcanzable")


def run_scenarios(*, write: bool) -> int:
    """Ejecuta el agente con Groq (y caché) sobre los escenarios v0; devuelve nº de degradados."""
    settings = get_settings()
    groq = make_groq(settings)
    if groq is None:
        raise SystemExit("Falta GROQ_API_KEY en el entorno.")
    provider = CachedProvider(PacedProvider(groq), CACHE_DIR)
    degraded = 0
    for spec in load_scenarios(SCENARIOS):
        world, _ = materialize(spec)
        conn = load_world(world)
        try:
            channels = dict(conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall())
            # Presupuesto amplio: las esperas por 429 no cuentan como tiempo del agente.
            run = run_agent(spec.question, conn, channels, provider, AgentConfig(time_budget_s=900))
        finally:
            conn.close()
        response = response_from_run(spec.scenario_id, "precomputed", run)
        tools = [step.tool for step in run.trace if step.kind == "tool"]
        errors = [step.error_type for step in run.trace if step.error_type]
        print(
            f"{spec.scenario_id} estado={response.status.value} "
            f"degradado={run.degraded_reason} herramientas={tools} errores={errors}"
        )
        for line in (*response.text_lines, *response.actions):
            print(f"    {line}")
        if run.degraded_reason:
            degraded += 1
        if write:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            (OUT_DIR / f"{spec.scenario_id}.json").write_text(
                json.dumps(response.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    return degraded


def openrouter_smoke() -> None:
    """Una síntesis mínima con el esquema strict contra el respaldo de OpenRouter."""
    provider = make_openrouter(get_settings())
    if provider is None:
        raise SystemExit("Falta OPENROUTER_API_KEY en el entorno.")
    request = ChatRequest(
        messages=[
            ChatMessage(role="system", content="Responde solo con JSON válido según el esquema."),
            ChatMessage(
                role="user",
                content=(
                    "No hay datos. Devuelve status insufficient_data "
                    "sin causas, claims ni acciones."
                ),
            ),
        ],
        response_schema=strict_schema(AgentAnswer),
        max_tokens=1024,
    )
    try:
        response = provider.chat(request)
    except ProviderError as error:
        raise SystemExit(
            f"OpenRouter rechaza la petición: {error.error_type} HTTP {error.http_status}"
        ) from None
    answer = AgentAnswer.model_validate_json(response.content or "")
    print(f"OpenRouter {provider.model}: esquema strict aceptado, status={answer.status.value}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--canary", action="store_true", help="no escribe los precalculados")
    parser.add_argument("--openrouter-smoke", action="store_true")
    args = parser.parse_args()
    if args.openrouter_smoke:
        openrouter_smoke()
        return
    degraded = run_scenarios(write=not args.canary)
    print(f"degradados: {degraded}")


if __name__ == "__main__":
    main()
