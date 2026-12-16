.PHONY: install lint test check check-ui web-bench smoke canary precompute calibrate space eval bench report demo-calibrate

install:
	uv sync --all-groups

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest

check: lint test

# UI: tipos, lint y tests con node --test (sin dependencias nuevas; offline).
check-ui:
	cd web && npm run typecheck && npm run lint && npm run test

web-bench:
	cp eval/reports/benchmark.json web/public/benchmark.json

smoke:
	uv run python scripts/smoke.py

canary:
	uv run python scripts/precompute.py --canary

precompute:
	uv run python scripts/precompute.py

# Paquete del Space de Hugging Face en build/space (sin secretos; ver deploy/).
space:
	uv run python scripts/build_space.py

calibrate:
	uv run python scripts/calibrate_detector.py --config eval/config/detector.yaml --scenarios eval/scenarios/calibration_v1.yaml --reports eval/reports

# Benchmark de pago (ADR-006): solo con visto bueno del usuario. Las claves se cargan de .env sin leerlas.
# Uso: make eval PROFILE=haiku · make bench PROFILE=haiku · make bench PROFILE=opus SUBSET=frontier SYSTEMS=A,B
PROFILE ?= haiku
SYSTEMS ?= A,B,C
eval:
	uv run --env-file .env python scripts/bench_run.py --profile $(PROFILE) --set calibration --systems $(SYSTEMS)

bench:
	uv run --env-file .env python scripts/bench_run.py --profile $(PROFILE) --set test --systems $(SYSTEMS) $(if $(SUBSET),--subset $(SUBSET),)

report:
	uv run python scripts/bench_report.py --runs $(RUNS) --md eval/reports/BENCHMARK_ANEXO.md

SET ?= dev
demo-calibrate:
	uv run --env-file .env python scripts/demo_calibrate.py --set $(SET) $(if $(BLOCK),--block $(BLOCK),)
