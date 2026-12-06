"""Smoke de extremo a extremo: materializa los escenarios v0 y los carga en DuckDB."""

from pathlib import Path

from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

SCENARIOS = Path(__file__).resolve().parents[1] / "eval" / "scenarios" / "scenarios_v0.yaml"


def main() -> None:
    """Materializa cada escenario, lo carga en DuckDB e imprime sus causas."""
    for spec in load_scenarios(SCENARIOS):
        world, truth = materialize(spec)
        load_world(world).close()
        causes = [cause.value for cause in truth.root_causes]
        facts = len(truth.expected_facts)
        print(f"{spec.scenario_id} {spec.stratum.value} {causes} hechos={facts}")


if __name__ == "__main__":
    main()
