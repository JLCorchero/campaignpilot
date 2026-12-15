"""CLI de calibración de la demo a coste 0 € con Groq (`demo_groq`)."""

import argparse
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv: Sequence[str] | None = None) -> None:
    """Punto de entrada del script de calibración de la demo (stub inicial)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", dest="set_name", required=True, choices=("dev", "holdout"))
    parser.add_argument("--block", type=int, default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--cache", default="data/cache/demo_calibration")
    parser.add_argument("--min-interval", type=float, default=8.0)
    parser.parse_args(list(argv) if argv is not None else None)
    raise NotImplementedError("Pendiente de implementar demo_calibrate.py")


if __name__ == "__main__":
    main()
