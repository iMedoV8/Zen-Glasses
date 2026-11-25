# Decision 10: uv, ruff, pytest and GitHub Actions

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead (workflow setup)

## Context
The team needs one reproducible environment, fast checks and the same gate locally and in CI, following the Slash workflow.

## Decision
`uv` for environments and lock files (`uv.lock`), `ruff` for lint and formatting, `pytest` for tests, `make check` / `make security` as the local gate, GitHub Actions `checks.yml` on every pull request and `release.yml` for milestone submissions.

## Consequences
- Same commands everywhere; locked dependencies.
- Heavy ML dependencies (torch) make CI slower; CI uses CPU wheels and fake data.

## Alternatives considered
- **pip + requirements.txt:** no lock by default.
- **Poetry / conda:** heavier; the prototype already uses uv.
