"""Sistema C del benchmark: diagnóstico determinista con redactor LLM opcional."""

from campaignpilot.system_c.evidence import PlannedCall, collect_evidence
from campaignpilot.system_c.prompts import C_REDACTION_PROMPT
from campaignpilot.system_c.redactor import RedactionDraft
from campaignpilot.system_c.run import run_system_c

__all__ = [
    "C_REDACTION_PROMPT",
    "PlannedCall",
    "RedactionDraft",
    "collect_evidence",
    "run_system_c",
]
