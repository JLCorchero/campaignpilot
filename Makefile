.PHONY: install lint test check smoke canary precompute calibrate

install:
	uv sync --all-groups

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest

check: lint test

smoke:
	uv run python scripts/smoke.py

canary:
	uv run python scripts/precompute.py --canary

precompute:
	uv run python scripts/precompute.py

calibrate:
	uv run python scripts/calibrate_detector.py --config eval/config/detector.yaml --scenarios eval/scenarios/calibration_v1.yaml --reports eval/reports
