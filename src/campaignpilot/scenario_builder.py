"""Constructor del set de calibración de la Fase 2 (ADR-004).

Genera 30 escenarios `sc_101` a `sc_130` con semillas `seed + índice` (1000 a 1029 por defecto).
La mezcla es fija: 16 `simple` (4 de ellos adversariales), 6 `healthy` y 8 `confounded`
(4 de `tracking_loss` con `cpc_increase` y 4 pares de otras causas en campañas distintas).
Todo es determinista: cada escenario usa su propio generador de números aleatorios.
"""

import numpy as np

from campaignpilot.contracts import AnswerStatus, RootCause
from campaignpilot.generator.anomalies import COMPATIBLE_CHANNELS, AnomalySpec, sample_anomaly
from campaignpilot.generator.world import World, generate_base_world
from campaignpilot.scenarios import AnomalyRef, ScenarioSpec, Split, Stratum

FIRST_SCENARIO_NUMBER = 101
SIMPLE_CAUSES = (
    RootCause.cpc_increase,
    RootCause.cvr_drop,
    RootCause.tracking_loss,
    RootCause.budget_cap,
    RootCause.creative_fatigue,
)
ADVERSARIAL_FROM_INDEX = 12
CONFOUNDED_PAIRS = (
    (RootCause.tracking_loss, RootCause.cpc_increase),
    (RootCause.tracking_loss, RootCause.cpc_increase),
    (RootCause.tracking_loss, RootCause.cpc_increase),
    (RootCause.tracking_loss, RootCause.cpc_increase),
    (RootCause.cvr_drop, RootCause.creative_fatigue),
    (RootCause.budget_cap, RootCause.cvr_drop),
    (RootCause.creative_fatigue, RootCause.cpc_increase),
    (RootCause.budget_cap, RootCause.creative_fatigue),
)
QUESTIONS = {
    RootCause.cpc_increase: "¿Por qué ha subido el CPC en mis campañas esta semana?",
    RootCause.cvr_drop: "¿Por qué ha bajado la tasa de conversión de mis campañas?",
    RootCause.tracking_loss: "¿Por qué no cuadran las conversiones con los pedidos de la tienda?",
    RootCause.budget_cap: "¿Por qué se han parado mis campañas por la tarde?",
    RootCause.creative_fatigue: "¿Por qué ha caído el CTR de mis anuncios?",
}
HEALTHY_QUESTION = "¿Qué ha pasado con mis campañas la semana pasada?"
CONFOUNDED_QUESTION = "¿Qué ha pasado con el rendimiento de mis campañas la semana pasada?"


def _to_ref(spec: AnomalySpec) -> AnomalyRef:
    """Convierte la anomalía muestreada por el generador a su referencia serializable."""
    return AnomalyRef(
        root_cause=spec.root_cause,
        campaign_id=spec.campaign_id,
        magnitude=spec.magnitude,
        start_day=spec.start_day,
        duration_days=spec.duration_days,
        cap_hour=spec.cap_hour,
    )


def _sample_second(
    root_cause: RootCause,
    rng: np.random.Generator,
    world: World,
    used_campaign: str,
) -> AnomalySpec:
    """Muestrea una segunda anomalía en una campaña compatible distinta de `used_campaign`."""
    compatible = {channel.value for channel in COMPATIBLE_CHANNELS[root_cause]}
    channels = world.campaigns.set_index("campaign_id")["channel"]
    eligible = [
        campaign_id
        for campaign_id in sorted(channels.index)
        if channels[campaign_id] in compatible and campaign_id != used_campaign
    ]
    campaign_id = eligible[int(rng.integers(len(eligible)))]
    return sample_anomaly(root_cause, rng, world, campaign_id=campaign_id)


def _build_scenario(index: int, seed: int) -> ScenarioSpec:
    """Construye el escenario número `index` (0 a 29) con la semilla `seed`."""
    rng = np.random.default_rng(seed)
    world = generate_base_world(seed)
    adversarial = False
    if index < len(SIMPLE_CAUSES) * 3 + 1:
        stratum = Stratum.simple
        causes = (SIMPLE_CAUSES[index % len(SIMPLE_CAUSES)],)
        adversarial = index >= ADVERSARIAL_FROM_INDEX
    elif index < 22:
        stratum = Stratum.healthy
        causes = ()
    else:
        stratum = Stratum.confounded
        causes = CONFOUNDED_PAIRS[index - 22]

    anomalies: list[AnomalySpec] = []
    for cause in causes:
        if not anomalies:
            anomalies.append(sample_anomaly(cause, rng, world))
        else:
            anomalies.append(_sample_second(cause, rng, world, anomalies[0].campaign_id))

    if stratum == Stratum.healthy:
        question = HEALTHY_QUESTION
    elif stratum == Stratum.confounded:
        question = CONFOUNDED_QUESTION
    else:
        question = QUESTIONS[causes[0]]
    expected_status = AnswerStatus.no_anomaly if not anomalies else AnswerStatus.answered
    return ScenarioSpec(
        scenario_id=f"sc_{FIRST_SCENARIO_NUMBER + index}",
        seed=seed,
        anomalies=[_to_ref(spec) for spec in anomalies],
        question=question,
        stratum=stratum,
        adversarial=adversarial,
        split=Split.calibration,
        expected_status=expected_status,
    )


def build_calibration_set(seed: int = 1000) -> list[ScenarioSpec]:
    """Devuelve los 30 escenarios de calibración `sc_101` a `sc_130`.

    El escenario `i` usa la semilla `seed + i`, que con el valor por defecto cae en [1000, 1029].
    """
    return [_build_scenario(index, seed + index) for index in range(30)]


def build_calibration_v2_set(seed: int = 1500) -> list[ScenarioSpec]:
    """Stub T5.1: el constructor de calibración v2 se implementa en la etapa verde."""
    return []


def build_test_set(seed: int = 2000) -> list[ScenarioSpec]:
    """Stub T5.1: el constructor del set de test se implementa en la etapa verde."""
    return []


def validate_open_scenario(scenario: ScenarioSpec) -> None:
    """Stub T5.1: valida los hechos esenciales de un escenario abierto."""
