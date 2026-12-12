.PHONY: install lint test check check-ui smoke canary precompute calibrate space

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
