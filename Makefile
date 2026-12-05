.PHONY: install lint test check smoke

install:
	uv sync --all-groups

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest

check: lint test

smoke:
	uv run python -c "import campaignpilot"
