"""CLI mínimo para el canario; su ejecución real queda para la Entrega 2."""

import argparse


def main() -> None:
    """Expone las opciones previstas sin leer claves ni ejecutar el canario."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", default="haiku,gpt_oss,opus")
    parser.add_argument("--out", default="data/bench/canary.json")
    parser.add_argument("--cost", default="data/bench/cost.json")
    parser.add_argument("--cache", default="data/cache/bench")
    parser.parse_args()


if __name__ == "__main__":
    main()
