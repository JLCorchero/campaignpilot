"""Punto de entrada para calibrar τ y escribir los informes de detección (T2.3)."""

import argparse
from pathlib import Path


def main() -> None:
    """Acepta rutas explícitas para permitir ejecuciones reproducibles."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--scenarios", type=Path, required=True)
    parser.add_argument("--reports", type=Path, required=True)
    parser.parse_args()


if __name__ == "__main__":
    main()
