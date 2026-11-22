# The local gate (RULES.md §6). `make check` is what the pipeline runs.
.PHONY: setup check lint format-check test format security

setup:
	uv sync --locked

check: lint format-check test

lint:
	uv run --locked ruff check .

format-check:
	uv run --locked ruff format --check .

test:
	uv run --locked pytest

format:
	uv run --locked ruff format .
	uv run --locked ruff check --fix .

security:
	gitleaks git --no-banner --redact .
