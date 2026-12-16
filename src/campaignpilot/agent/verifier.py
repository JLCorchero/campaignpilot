"""Verifica las referencias, cifras literales y acciones de una respuesta del agente."""

import re
from collections.abc import Mapping
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from campaignpilot.agent.catalog import parse_entity, parse_period
from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.contracts import AgentAnswer, AnswerStatus, Channel, Evidence, Lever, RootCause

_MARKER = re.compile(r"\{(ev_[0-9]+)\}")
_ANALYSIS_WEEK_RE = re.compile(r"^\d{4}-W\d{2}$", re.ASCII)
_NUMERIC_TOKEN = re.compile(r"(?<!\w)[\w]+(?:[|=./-][\w]+)*", re.UNICODE)
_NUMBER_WORD = re.compile(
    r"\b(?:cero|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|"
    r"catorce|quince|dieciséis|diecisiete|dieciocho|diecinueve|veinte|veintiuno|"
    r"veintidós|veintitrés|veinticuatro|veinticinco|veintiséis|veintisiete|"
    r"veintiocho|veintinueve|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|"
    r"noventa|cien|ciento|doscientos|trescientos|cuatrocientos|quinientos|"
    r"seiscientos|setecientos|ochocientos|novecientos|mil|millón|millones|"
    r"doble|triple|mitad)\b|\bpor\s+ciento\b",
    re.IGNORECASE,
)


class VerificationErrorCode(StrEnum):
    """Códigos de error previstos para la verificación de respuestas."""

    unknown_evidence = "unknown_evidence"
    ref_mismatch_metric = "ref_mismatch_metric"
    ref_mismatch_entity = "ref_mismatch_entity"
    ref_mismatch_period = "ref_mismatch_period"
    marker_without_ref = "marker_without_ref"
    ref_without_marker = "ref_without_marker"
    claim_without_refs = "claim_without_refs"
    literal_digit = "literal_digit"
    number_word = "number_word"
    action_unknown_evidence = "action_unknown_evidence"
    action_unknown_entity = "action_unknown_entity"
    action_entity_mismatch = "action_entity_mismatch"
    lever_incoherent = "lever_incoherent"


class VerificationIssue(BaseModel):
    """Incidencia de verificación asociada a un claim o una acción."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: VerificationErrorCode
    claim_index: int | None = None
    action_index: int | None = None
    detail_es: str


class VerificationReport(BaseModel):
    """Resultado de verificar una respuesta."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ok: bool
    issues: list[VerificationIssue]


LEVER_TABLE: dict[RootCause, frozenset[Lever]] = {
    RootCause.cpc_increase: frozenset({Lever.adjust_bid, Lever.shift_budget}),
    RootCause.cvr_drop: frozenset({Lever.review_landing}),
    RootCause.tracking_loss: frozenset({Lever.fix_tracking}),
    RootCause.budget_cap: frozenset({Lever.raise_budget, Lever.shift_budget}),
    RootCause.creative_fatigue: frozenset({Lever.refresh_creative}),
}


def verify(
    answer: AgentAnswer,
    ledger: EvidenceLedger,
    campaign_channels: Mapping[str, str],
    *,
    analysis_week: str | None = None,
) -> VerificationReport:
    """Valida todas las afirmaciones y acciones sin interpretar la prosa libre."""
    issues: list[VerificationIssue] = []
    known_bases = {"all", *(channel.value for channel in Channel), *campaign_channels}
    known_bases.update(parse_entity(evidence.entity).base for evidence in ledger.entries())
    known_entities = set(known_bases)
    known_periods = _known_period_tokens(ledger)
    if analysis_week is not None:
        known_periods.add(_validate_analysis_week(analysis_week))

    def add_issue(
        code: VerificationErrorCode,
        detail_es: str,
        *,
        claim_index: int | None = None,
        action_index: int | None = None,
    ) -> None:
        issues.append(
            VerificationIssue(
                code=code,
                claim_index=claim_index,
                action_index=action_index,
                detail_es=detail_es,
            )
        )

    for claim_index, claim in enumerate(answer.claims):
        ref_ids: set[str] = set()
        for ref in claim.refs:
            ref_ids.add(ref.evidence_id)
            try:
                evidence = ledger.get(ref.evidence_id)
            except KeyError:
                add_issue(
                    VerificationErrorCode.unknown_evidence,
                    f"La evidencia {ref.evidence_id} no existe en el libro.",
                    claim_index=claim_index,
                )
                continue
            if ref.metric != evidence.metric:
                add_issue(
                    VerificationErrorCode.ref_mismatch_metric,
                    f"La métrica de {ref.evidence_id} no coincide con el libro.",
                    claim_index=claim_index,
                )
            if ref.entity != evidence.entity:
                add_issue(
                    VerificationErrorCode.ref_mismatch_entity,
                    f"La entidad de {ref.evidence_id} no coincide con el libro.",
                    claim_index=claim_index,
                )
            if ref.period != evidence.period:
                add_issue(
                    VerificationErrorCode.ref_mismatch_period,
                    f"El periodo de {ref.evidence_id} no coincide con el libro.",
                    claim_index=claim_index,
                )

        markers = _MARKER.findall(claim.text_template)
        marker_ids = set(markers)
        for evidence_id in sorted(marker_ids - ref_ids):
            add_issue(
                VerificationErrorCode.marker_without_ref,
                f"El marcador {{{evidence_id}}} no tiene una referencia asociada.",
                claim_index=claim_index,
            )
        for evidence_id in sorted(ref_ids - marker_ids):
            add_issue(
                VerificationErrorCode.ref_without_marker,
                f"La referencia {evidence_id} no aparece como marcador en el texto.",
                claim_index=claim_index,
            )
        if answer.status == AnswerStatus.answered and not claim.refs:
            add_issue(
                VerificationErrorCode.claim_without_refs,
                "Un claim de una respuesta contestada necesita al menos una referencia.",
                claim_index=claim_index,
            )

        text_without_markers = _MARKER.sub(" ", claim.text_template)
        for match in _NUMERIC_TOKEN.finditer(text_without_markers):
            token = match.group()
            if not any(character.isnumeric() for character in token):
                continue
            if _is_known_entity_token(token, known_entities) or token in known_periods:
                continue
            add_issue(
                VerificationErrorCode.literal_digit,
                f"El texto contiene el token numérico no permitido «{token}».",
                claim_index=claim_index,
            )
        if _NUMBER_WORD.search(claim.text_template):
            add_issue(
                VerificationErrorCode.number_word,
                "El texto contiene un numeral escrito con letra no permitido.",
                claim_index=claim_index,
            )

    for action_index, action in enumerate(answer.actions):
        cited_evidence: list[Evidence] = []
        for evidence_id in action.evidence_ids:
            try:
                cited_evidence.append(ledger.get(evidence_id))
            except KeyError:
                add_issue(
                    VerificationErrorCode.action_unknown_evidence,
                    f"La acción cita una evidencia inexistente: {evidence_id}.",
                    action_index=action_index,
                )

        target = _flat_known_entity(action.target_entity, known_entities)
        if not target:
            add_issue(
                VerificationErrorCode.action_unknown_entity,
                f"La entidad de destino «{action.target_entity}» no es una entidad plana conocida.",
                action_index=action_index,
            )
        elif cited_evidence and not _action_matches_evidence(
            action.target_entity, cited_evidence, campaign_channels
        ):
            add_issue(
                VerificationErrorCode.action_entity_mismatch,
                "La entidad de destino no coincide con las evidencias citadas.",
                action_index=action_index,
            )

        if not any(LEVER_TABLE[cause] for cause in answer.root_causes) or not any(
            action.lever in LEVER_TABLE[cause] for cause in answer.root_causes
        ):
            add_issue(
                VerificationErrorCode.lever_incoherent,
                "La palanca no es coherente con ninguna causa raíz declarada.",
                action_index=action_index,
            )

    return VerificationReport(ok=not issues, issues=issues)


def prune_unverified(answer: AgentAnswer, report: VerificationReport) -> AgentAnswer:
    """Elimina unidades con incidencias y convierte una contestación vacía en abstención."""
    invalid_claims = {issue.claim_index for issue in report.issues if issue.claim_index is not None}
    invalid_actions = {
        issue.action_index for issue in report.issues if issue.action_index is not None
    }
    claims = [claim for index, claim in enumerate(answer.claims) if index not in invalid_claims]
    actions = [
        action for index, action in enumerate(answer.actions) if index not in invalid_actions
    ]

    if answer.status == AnswerStatus.answered and not claims:
        return AgentAnswer(
            status=AnswerStatus.insufficient_data,
            root_causes=[],
            claims=[],
            actions=[],
        )
    if answer.status != AnswerStatus.answered:
        actions = []
        return AgentAnswer(
            status=answer.status,
            root_causes=[],
            claims=claims,
            actions=actions,
        )
    return AgentAnswer(
        status=answer.status,
        root_causes=answer.root_causes,
        claims=claims,
        actions=actions,
    )


def _is_known_entity_token(token: str, known_entities: set[str]) -> bool:
    """Acepta entidades canónicas cuyos valores identificativos sean conocidos."""
    try:
        entity = parse_entity(token)
    except ValueError:
        return False
    if entity.base not in known_entities:
        return False
    return entity.dim != "campaign" or entity.value in known_entities


def _validate_analysis_week(analysis_week: str) -> str:
    """Valida que la semana analizada sea una semana ISO YYYY-Www ASCII existente."""
    if "\n" in analysis_week or _ANALYSIS_WEEK_RE.fullmatch(analysis_week) is None:
        raise ValueError(f"Semana analizada inválida: {analysis_week!r}")
    year_text, week_text = analysis_week.split("-W", maxsplit=1)
    date.fromisocalendar(int(year_text), int(week_text), 1)
    return analysis_week


def _known_period_tokens(ledger: EvidenceLedger) -> set[str]:
    """Devuelve periodos citados en evidencias y sus componentes comparados válidos."""
    periods: set[str] = set()
    for evidence in ledger.entries():
        parts = evidence.period.split("/")
        for part in parts:
            try:
                parse_period(part)
            except ValueError:
                continue
            periods.add(part)
            if ".." in part:
                start, end = part.split("..", maxsplit=1)
                periods.add(start)
                periods.add(end)
    return periods


def _flat_known_entity(entity: str, known_entities: set[str]) -> bool:
    """Comprueba que una entidad de acción sea conocida y no contenga un corte."""
    try:
        parsed = parse_entity(entity)
    except ValueError:
        return False
    return parsed.dim is None and parsed.base != "all" and parsed.base in known_entities


def _action_matches_evidence(
    target_entity: str,
    cited_evidence: list[Evidence],
    campaign_channels: Mapping[str, str],
) -> bool:
    """Comprueba coincidencia de entidad base o del canal de una campaña citada."""
    target = parse_entity(target_entity).base
    for evidence in cited_evidence:
        evidence_base = parse_entity(evidence.entity).base
        if target == evidence_base:
            return True
        if target == campaign_channels.get(evidence_base):
            return True
    return False
