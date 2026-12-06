"""Smoke de extremo a extremo: materializa los escenarios v0, los carga en DuckDB y ejecuta C."""

from pathlib import Path

from campaignpilot.detector import load_detector_config
from campaignpilot.pipeline import run_pipeline
from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

SCENARIOS = Path(__file__).resolve().parents[1] / "eval" / "scenarios" / "scenarios_v0.yaml"


def main() -> None:
    """Por escenario, imprime la verdad y el diagnóstico del pipeline C."""
    config = load_detector_config()
    for spec in load_scenarios(SCENARIOS):
        world, truth = materialize(spec)
        conn = load_world(world)
        try:
            diagnosis = run_pipeline(conn, config)
        finally:
            conn.close()
        causes = [cause.value for cause in truth.root_causes]
        predicted = [cause.value for cause in diagnosis.root_causes]
        print(
            f"{spec.scenario_id} {spec.stratum.value} verdad={causes} "
            f"C={predicted} estado={diagnosis.status.value} hechos={len(truth.expected_facts)}"
        )


if __name__ == "__main__":
    main()
