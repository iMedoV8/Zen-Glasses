# The local gate (RULES.md §6). `make check` is what the pipeline runs.
.PHONY: setup check lint format-check test format security smoke brain bench download-model upload-deck

setup:
	uv sync --locked --extra voice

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

brain:
	uv run --locked python -m zen_glasses.api

bench:
	uv run --locked python -m zen_glasses.bench

download-model:
	uv run --locked python scripts/download_model.py

upload-deck:
	bash scripts/upload_deck.sh

smoke:
	ZEN_DEVICE=cpu uv run --locked python scripts/make_fake_data.py
	ZEN_DEVICE=cpu uv run --locked python -m zen_glasses.data.crop --config configs/fake.yaml --no-detect
	ZEN_DEVICE=cpu uv run --locked python -m zen_glasses.train --config configs/fake.yaml
	ZEN_DEVICE=cpu uv run --locked python -m zen_glasses.evaluate --config configs/fake.yaml
	ZEN_DEVICE=cpu uv run --locked python -m zen_glasses.evaluate --run runs/fake --split val --out runs/fake/eval
