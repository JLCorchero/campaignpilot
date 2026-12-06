"""Escribe `eval/scenarios/calibration_v1.yaml` de forma determinista (ADR-004).

Dos ejecuciones producen un fichero idéntico byte a byte.
"""

from pathlib import Path

import yaml

from campaignpilot.scenario_builder import build_calibration_set

OUTPUT_PATH = Path(__file__).resolve().parents[1] / "eval" / "scenarios" / "calibration_v1.yaml"


def render() -> str:
    """Serializa el set de calibración como lista YAML con el orden de campos del modelo."""
    rows = [spec.model_dump(mode="json") for spec in build_calibration_set()]
    return yaml.safe_dump(rows, allow_unicode=True, sort_keys=False, default_flow_style=False)


def main() -> None:
    """Genera el YAML de calibración en `eval/scenarios/`."""
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render(), encoding="utf-8")


if __name__ == "__main__":
    main()
