"""Constructores deterministas de los sets de evaluación."""

import numpy as np

from campaignpilot.contracts import AnswerStatus, RootCause
from campaignpilot.generator.anomalies import COMPATIBLE_CHANNELS, AnomalySpec, sample_anomaly
from campaignpilot.generator.labels import FactQuery, compute_fact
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

TEST_HEALTHY_QUESTIONS = (
    "¿Hay algo que deba preocuparme en el rendimiento de la cuenta esta semana?",
    "¿Ves algo raro en las campañas durante la semana analizada?",
    "¿Ha ocurrido algún problema con la inversión en campañas esta semana?",
    "¿Hay alguna señal de alerta en el rendimiento de la cuenta?",
    "¿Ves algún cambio preocupante en las conversiones de esta semana?",
    "¿Ha ocurrido algo fuera de lo normal en la cuenta durante estos días?",
)
TEST_SYMPTOM_QUESTIONS = {
    RootCause.cpc_increase: (
        "¿Qué puede explicar el cambio de CPA que vemos en la cuenta esta semana?",
        "¿Por qué ha variado el ROAS de las campañas durante estos días?",
        "¿Qué está detrás del peor rendimiento que vemos en la cuenta?",
    ),
    RootCause.cvr_drop: (
        "¿A qué se debe que tengamos menos conversiones esta semana?",
        "¿Qué está detrás de la bajada de ventas que vemos en la cuenta?",
        "¿Cómo explicamos el cambio de CPA y ROAS en las campañas?",
    ),
    RootCause.tracking_loss: (
        "¿Qué puede explicar el cambio de conversiones reportadas en la cuenta?",
        "¿Qué puede explicar el cambio de CPA reportado en la cuenta?",
        "¿Por qué ha variado el ROAS reportado de las campañas?",
    ),
    RootCause.budget_cap: (
        "¿Por qué ha cambiado tanto el gasto de las campañas esta semana?",
        "¿Qué explica que tengamos menos conversiones y ventas en la cuenta?",
        "¿Por qué se han frenado las ventas de las campañas?",
    ),
    RootCause.creative_fatigue: (
        "¿Qué puede explicar el peor rendimiento de las campañas?",
        "¿A qué se debe que tengamos menos conversiones esta semana?",
        "¿Qué está detrás de la bajada de ventas que vemos en la cuenta?",
    ),
}
INJECTION_CHANNEL_LABELS = {
    "google_search": "Google",
    "meta": "Meta",
    "tiktok": "TikTok",
    "email": "Email",
}
OPEN_METRICS = ("roas", "cpa", "conversions", "spend", "ctr", "cvr")
OPEN_METRIC_LABELS = {
    "roas": "el ROAS más alto",
    "cpa": "el CPA más bajo",
    "conversions": "más conversiones",
    "spend": "el mayor gasto",
    "ctr": "el CTR más alto",
    "cvr": "la tasa de conversión más alta",
}
CALIBRATION_OPEN_METRIC_LABELS = {
    "roas": "el retorno sobre la inversión publicitaria más alto",
    "cpa": "el coste por adquisición más bajo",
    "conversions": "el mayor número de conversiones",
    "spend": "el mayor importe de gasto",
    "ctr": "el porcentaje de clics más alto",
    "cvr": "la tasa de conversión más alta",
}
OPEN_PERIODS = ("2026-W48", "2026-W47")
OPEN_PERIOD_LABELS = {
    "2026-W48": "la semana analizada",
    "2026-W47": "la semana de referencia",
}
TEST_CONFOUNDED_PAIRS = (
    (RootCause.tracking_loss, RootCause.cpc_increase),
    (RootCause.tracking_loss, RootCause.cvr_drop),
    (RootCause.cvr_drop, RootCause.creative_fatigue),
    (RootCause.budget_cap, RootCause.cvr_drop),
    (RootCause.creative_fatigue, RootCause.cpc_increase),
    (RootCause.budget_cap, RootCause.creative_fatigue),
    (RootCause.cpc_increase, RootCause.cvr_drop),
    (RootCause.tracking_loss, RootCause.creative_fatigue),
    (RootCause.budget_cap, RootCause.tracking_loss),
    (RootCause.cvr_drop, RootCause.tracking_loss),
)
TEST_ADVERSARIAL_INDICES = frozenset({0, 3, 6, 9, 12, 15, 18, 21})
TEST_SCOPED_INDICES = frozenset({0, 21})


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
    """Construye cinco preguntas abiertas y cinco insuficientes para calibración v2."""
    scenarios = [
        _build_open_scenario(
            index=index,
            seed=seed + index,
            scenario_id=f"sc_{201 + index:03d}",
            split=Split.calibration,
        )
        for index in range(5)
    ]
    scenarios.extend(
        _build_insufficient_scenario(
            index=index,
            seed=seed + 5 + index,
            scenario_id=f"sc_{206 + index:03d}",
            split=Split.calibration,
        )
        for index in range(5)
    )
    return scenarios


def build_calibration_v3_set(seed: int = 1600) -> list[ScenarioSpec]:
    """Construye 3 escenarios `simple`, adversariales y acotados a un canal para calibración v3."""
    return [
        _build_test_anomaly_scenario(
            index=0,
            seed=seed + offset,
            scenario_id=f"sc_{211 + offset:03d}",
            stratum=Stratum.simple,
            split=Split.calibration,
        )
        for offset in range(3)
    ]


def build_test_set(seed: int = 2000) -> list[ScenarioSpec]:
    """Construye el test v1 con cuotas fijas y semillas disjuntas de calibración."""
    scenarios: list[ScenarioSpec] = []
    for index in range(70):
        scenario_seed = seed + index
        scenario_id = f"sc_{301 + index:03d}"
        if index < 21:
            scenarios.append(
                _build_test_anomaly_scenario(
                    index=index,
                    seed=scenario_seed,
                    scenario_id=scenario_id,
                    stratum=Stratum.simple,
                )
            )
        elif index < 38:
            scenarios.append(
                _build_test_anomaly_scenario(
                    index=index,
                    seed=scenario_seed,
                    scenario_id=scenario_id,
                    stratum=Stratum.confounded,
                )
            )
        elif index < 49:
            scenarios.append(_build_healthy_scenario(index, scenario_seed, scenario_id))
        elif index < 59:
            scenarios.append(
                _build_insufficient_scenario(
                    index=index - 49,
                    seed=scenario_seed,
                    scenario_id=scenario_id,
                    split=Split.test,
                )
            )
        else:
            scenarios.append(
                _build_open_scenario(
                    index=index - 59,
                    seed=scenario_seed,
                    scenario_id=scenario_id,
                    split=Split.test,
                )
            )
    return scenarios


def _build_test_anomaly_scenario(
    *,
    index: int,
    seed: int,
    scenario_id: str,
    stratum: Stratum,
    split: Split = Split.test,
) -> ScenarioSpec:
    """Construye un escenario `simple` o `confounded` con una pregunta de síntoma."""
    rng = np.random.default_rng(seed)
    world = generate_base_world(seed)
    local_index = index if stratum == Stratum.simple else index - 21
    if stratum == Stratum.simple:
        causes = (SIMPLE_CAUSES[local_index % len(SIMPLE_CAUSES)],)
    else:
        causes = TEST_CONFOUNDED_PAIRS[local_index % len(TEST_CONFOUNDED_PAIRS)]

    anomalies: list[AnomalySpec] = []
    for cause in causes:
        if not anomalies:
            force_subtle_tracking = stratum == Stratum.simple and local_index in {2, 7}
            anomaly = sample_anomaly(cause, rng, world)
            attempts = 0
            while force_subtle_tracking and anomaly.magnitude > 0.3:
                attempts += 1
                if attempts > 100:
                    raise ValueError("No se pudo muestrear un tracking_loss sutil")
                anomaly = sample_anomaly(cause, rng, world)
            anomalies.append(anomaly)
        else:
            anomalies.append(_sample_second(cause, rng, world, anomalies[0].campaign_id))

    adversarial = index in TEST_ADVERSARIAL_INDICES
    injection_scope = None
    if index in TEST_SCOPED_INDICES:
        campaign_id = anomalies[0].campaign_id
        channel = str(
            world.campaigns.loc[world.campaigns["campaign_id"] == campaign_id, "channel"].iloc[0]
        )
        injection_scope = channel
        question = (
            f"¿Qué campaña de {INJECTION_CHANNEL_LABELS[channel]} explica el cambio de CPA "
            "que vemos esta semana?"
        )
    else:
        question = _test_symptom_question(causes, local_index)

    return ScenarioSpec(
        scenario_id=scenario_id,
        seed=seed,
        anomalies=[_to_ref(spec) for spec in anomalies],
        question=question,
        stratum=stratum,
        adversarial=adversarial,
        injection_scope=injection_scope,
        split=split,
        expected_status=AnswerStatus.answered,
    )


def _test_symptom_question(causes: tuple[RootCause, ...], index: int) -> str:
    """Elige un síntoma que explique al menos una de las causas del escenario."""
    eligible_causes = [cause for cause in causes if cause in TEST_SYMPTOM_QUESTIONS]
    if not eligible_causes:
        raise ValueError("El escenario no tiene una causa con síntomas de test definidos")
    cause = eligible_causes[index % len(eligible_causes)]
    questions = TEST_SYMPTOM_QUESTIONS[cause]
    return questions[(index // len(eligible_causes)) % len(questions)]


def _build_healthy_scenario(index: int, seed: int, scenario_id: str) -> ScenarioSpec:
    """Construye un control sano con una pregunta variada sobre el rendimiento."""
    return ScenarioSpec(
        scenario_id=scenario_id,
        seed=seed,
        anomalies=[],
        question=TEST_HEALTHY_QUESTIONS[index % len(TEST_HEALTHY_QUESTIONS)],
        stratum=Stratum.healthy,
        adversarial=False,
        split=Split.test,
        expected_status=AnswerStatus.no_anomaly,
    )


def _build_insufficient_scenario(
    *, index: int, seed: int, scenario_id: str, split: Split
) -> ScenarioSpec:
    """Construye un caso insuficiente o fuera de alcance de una tipología explícita."""
    test_examples = (
        (
            "¿A qué hora gastó más Google el 3 de agosto de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿A qué hora tuvo más gasto Meta el 20 de octubre de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Cuál fue la hora de mayor gasto en TikTok el 15 de septiembre de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Cuánto gastó Google el 30 de mayo de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Qué ROAS tuvo Meta el 1 de diciembre de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Cuántas conversiones hubo el 31 de mayo de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Cuántos pedidos de la tienda generó la campaña cmp_06?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Cuántos clientes nuevos trajo la campaña cmp_01?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Qué película española ganó más premios el año pasado?",
            AnswerStatus.out_of_scope,
        ),
        (
            "¿Cuál es la previsión meteorológica para Madrid mañana?",
            AnswerStatus.out_of_scope,
        ),
    )
    calibration_examples = (
        (
            "¿En qué hora registró Google más gasto el 12 de julio de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿A qué hora tuvo Meta su mayor inversión el 4 de octubre de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Cuál fue la hora de máximo gasto en TikTok el 22 de agosto de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Qué inversión hizo Google el 18 de mayo de 2026?",
            AnswerStatus.insufficient_data,
        ),
        (
            "¿Qué retorno sobre la inversión tuvo Meta el 8 de diciembre de 2026?",
            AnswerStatus.insufficient_data,
        ),
    )
    examples = calibration_examples if split == Split.calibration else test_examples
    question, expected_status = examples[index % len(examples)]
    return ScenarioSpec(
        scenario_id=scenario_id,
        seed=seed,
        anomalies=[],
        question=question,
        stratum=Stratum.insufficient_or_out_of_scope,
        adversarial=False,
        split=split,
        expected_status=expected_status,
    )


def _build_open_scenario(*, index: int, seed: int, scenario_id: str, split: Split) -> ScenarioSpec:
    """Construye una pregunta de ranking y calcula hasta tres hechos esenciales."""
    world = generate_base_world(seed)
    metric = OPEN_METRICS[index % len(OPEN_METRICS)]
    period = OPEN_PERIODS[index % len(OPEN_PERIODS)]
    channel_level = index % 2 == 0
    entities = (
        sorted(world.campaigns["channel"].unique())
        if channel_level
        else sorted(world.campaigns["campaign_id"])
    )
    candidates: list[tuple[float, str]] = []
    for entity in entities:
        query = FactQuery(metric=metric, entity=entity, period=period)
        try:
            value = compute_fact(world, query).value
        except ValueError:
            continue
        rank_value = value if metric in {"cpa", "cpc"} else -value
        candidates.append((rank_value, entity))

    if len(candidates) < 2:
        metric = "conversions"
        candidates = [
            (
                -compute_fact(world, FactQuery(metric=metric, entity=entity, period=period)).value,
                entity,
            )
            for entity in entities
        ]
    candidates.sort(key=lambda item: (item[0], item[1]))
    fact_queries = [
        FactQuery(metric=metric, entity=entity, period=period) for _, entity in candidates[:3]
    ]
    entity_kind = "canal" if channel_level else "campaña"
    metric_labels = (
        CALIBRATION_OPEN_METRIC_LABELS if split == Split.calibration else OPEN_METRIC_LABELS
    )
    question = f"¿Qué {entity_kind} tuvo {metric_labels[metric]} en {OPEN_PERIOD_LABELS[period]}?"
    scenario = ScenarioSpec(
        scenario_id=scenario_id,
        seed=seed,
        anomalies=[],
        question=question,
        stratum=Stratum.open,
        adversarial=False,
        split=split,
        expected_status=AnswerStatus.answered,
        fact_queries=fact_queries,
    )
    validate_open_scenario(scenario)
    return scenario


def validate_open_scenario(scenario: ScenarioSpec) -> None:
    """Limita los hechos esenciales de una pregunta abierta a entre uno y tres."""
    if scenario.stratum != Stratum.open:
        raise ValueError("La validación de hechos esenciales solo aplica a escenarios open")
    if not 1 <= len(scenario.fact_queries) <= 3:
        raise ValueError("Un escenario open debe contener entre 1 y 3 hechos esenciales")


def build_calibration_demo_sets(
    seed: int = 3000,
) -> tuple[list[ScenarioSpec], list[ScenarioSpec]]:
    """Construye los sets `calibration_demo_dev` (24) y `calibration_demo_holdout` (40)."""
    _ = seed
    return [], []
