"""Genera los sets de evaluación v1 y su manifiesto de hashes."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import yaml

from campaignpilot.scenario_builder import (
    build_calibration_demo_sets,
    build_calibration_v2_set,
    build_calibration_v3_set,
    build_test_set,
)
from campaignpilot.scenarios import Stratum

OUTPUT_DIR = Path(__file__).resolve().parents[1] / "eval" / "scenarios"
FRONTIER_QUOTAS = {
    Stratum.simple: 9,
    Stratum.confounded: 7,
    Stratum.healthy: 5,
    Stratum.insufficient_or_out_of_scope: 4,
    Stratum.open: 5,
}


def _render_yaml(scenarios) -> bytes:
    """Serializa escenarios conservando el orden de los campos del modelo."""
    rows = [scenario.model_dump(mode="json") for scenario in scenarios]
    rendered = yaml.safe_dump(rows, allow_unicode=True, sort_keys=False, default_flow_style=False)
    return rendered.encode("utf-8")


def _frontier_ids(test_scenarios) -> list[str]:
    """Selecciona el subconjunto estratificado de 30, con dos adversariales como mínimo."""
    rng = np.random.default_rng(20261212)
    by_stratum = {
        stratum: sorted(
            scenario.scenario_id for scenario in test_scenarios if scenario.stratum == stratum
        )
        for stratum in FRONTIER_QUOTAS
    }
    adversarial_ids = {scenario.scenario_id for scenario in test_scenarios if scenario.adversarial}
    selected_by_stratum: dict[Stratum, set[str]] = {}
    for stratum, quota in FRONTIER_QUOTAS.items():
        candidates = by_stratum[stratum]
        if len(candidates) < quota:
            raise ValueError(f"Cuota Frontera imposible para el estrato {stratum.value}")
        selected = rng.choice(candidates, size=quota, replace=False)
        selected_by_stratum[stratum] = set(selected.tolist())

    while sum(len(selected & adversarial_ids) for selected in selected_by_stratum.values()) < 2:
        swapped = False
        for stratum, selected in selected_by_stratum.items():
            incoming = sorted((set(by_stratum[stratum]) & adversarial_ids) - selected)
            outgoing = sorted(selected - adversarial_ids)
            if incoming and outgoing:
                add_id = incoming[int(rng.integers(len(incoming)))]
                remove_id = outgoing[int(rng.integers(len(outgoing)))]
                selected.remove(remove_id)
                selected.add(add_id)
                swapped = True
                break
        if not swapped:
            raise ValueError("El subconjunto Frontera no puede incluir dos adversariales")

    return sorted(
        scenario_id for selected in selected_by_stratum.values() for scenario_id in selected
    )


def render_artifacts() -> dict[str, bytes]:
    """Devuelve los YAML y el manifiesto como bytes reproducibles."""
    calibration_v2_bytes = _render_yaml(build_calibration_v2_set())
    calibration_v3_bytes = _render_yaml(build_calibration_v3_set())
    test_scenarios = build_test_set()
    test_bytes = _render_yaml(test_scenarios)
    frontier_ids = _frontier_ids(test_scenarios)
    frontier_bytes = json.dumps(frontier_ids, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    manifest = {
        "files": {
            "calibration_v2.yaml": hashlib.sha256(calibration_v2_bytes).hexdigest(),
            "calibration_v3.yaml": hashlib.sha256(calibration_v3_bytes).hexdigest(),
            "test_v1.yaml": hashlib.sha256(test_bytes).hexdigest(),
        },
        "frontier_ids": frontier_ids,
        "frontier_ids_sha256": hashlib.sha256(frontier_bytes).hexdigest(),
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return {
        "calibration_v2.yaml": calibration_v2_bytes,
        "calibration_v3.yaml": calibration_v3_bytes,
        "test_v1.yaml": test_bytes,
        "manifest_v1.json": manifest_bytes,
    }


def _stratified_holdout_blocks(holdout_scenarios) -> list[list[str]]:
    """Reparte los 40 escenarios del holdout en 4 bloques diarios estratificados de 10."""
    ordered = sorted(
        holdout_scenarios,
        key=lambda scenario: (scenario.stratum.value, scenario.scenario_id),
    )
    blocks: list[list[str]] = [[] for _ in range(4)]
    for idx, scenario in enumerate(ordered):
        blocks[idx % 4].append(scenario.scenario_id)
    return [sorted(block) for block in blocks]


def _stratum_counts(scenarios) -> dict[str, int]:
    """Devuelve el recuento determinista por estrato."""
    counts = Counter(scenario.stratum.value for scenario in scenarios)
    return {stratum: counts[stratum] for stratum in sorted(counts)}


def render_demo_artifacts(seed: int = 3000) -> dict[str, bytes]:
    """Devuelve los YAML de demo y `manifest_demo_v1.json` como bytes reproducibles."""
    dev_scenarios, holdout_scenarios = build_calibration_demo_sets(seed=seed)
    dev_bytes = _render_yaml(dev_scenarios)
    holdout_bytes = _render_yaml(holdout_scenarios)
    dev_sha = hashlib.sha256(dev_bytes).hexdigest()
    holdout_sha = hashlib.sha256(holdout_bytes).hexdigest()

    holdout_blocks = _stratified_holdout_blocks(holdout_scenarios)
    blocks_bytes = json.dumps(holdout_blocks, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    manifest = {
        "files": {
            "calibration_demo_dev.yaml": dev_sha,
            "calibration_demo_holdout.yaml": holdout_sha,
        },
        "sets": {
            "calibration_demo_dev": {
                "file": "calibration_demo_dev.yaml",
                "sha256": dev_sha,
                "ids": [scenario.scenario_id for scenario in dev_scenarios],
                "stratum_counts": _stratum_counts(dev_scenarios),
            },
            "calibration_demo_holdout": {
                "file": "calibration_demo_holdout.yaml",
                "sha256": holdout_sha,
                "ids": [scenario.scenario_id for scenario in holdout_scenarios],
                "stratum_counts": _stratum_counts(holdout_scenarios),
            },
        },
        "holdout_blocks": holdout_blocks,
        "holdout_blocks_sha256": hashlib.sha256(blocks_bytes).hexdigest(),
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return {
        "calibration_demo_dev.yaml": dev_bytes,
        "calibration_demo_holdout.yaml": holdout_bytes,
        "manifest_demo_v1.json": manifest_bytes,
    }


def write_demo_artifacts(output_dir: Path = OUTPUT_DIR, seed: int = 3000) -> dict[str, bytes]:
    """Escribe exclusivamente los artefactos de demo sin tocar los ficheros v1."""
    artifacts = render_demo_artifacts(seed=seed)
    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, contents in artifacts.items():
        (output_dir / filename).write_bytes(contents)
    return artifacts


def main(argv: list[str] | None = None) -> None:
    """Escribe los artefactos v1 o los de demo según `--demo`, sin mezclarlos."""
    parser = argparse.ArgumentParser(description="Genera los sets de evaluación y sus manifiestos.")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Genera exclusivamente los artefactos de calibration_demo y manifest_demo_v1.json.",
    )
    args = parser.parse_args(argv)
    if args.demo:
        write_demo_artifacts()
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for filename, contents in render_artifacts().items():
        (OUTPUT_DIR / filename).write_bytes(contents)


if __name__ == "__main__":
    main()
