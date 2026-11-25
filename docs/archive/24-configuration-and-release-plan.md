# 24 — Release plan: branches, automatic checks and milestone releases

> **In short.** How code and files are managed: branch names, version numbers, the automatic checks on every pull request (CI), the settings for each environment (development, training, demo), how library and model versions are pinned, and how each milestone is released. It follows IEEE 828.
>
> **Who reads it:** Everyone pushing code; the team lead at milestones.

| Field | Value |
|---|---|
| Basis | IEEE 828 configuration management plan elements (identification, control, status accounting, audits, release), tailored |
| Implements | [`../RULES.md`](../../RULES.md) §6–§7; `.github/workflows/checks.yml`, `release.yml`; [Decision 10 (Python tools: uv, ruff, pytest)](adr/0010-python-tooling.md) |

## 1. Configuration items

| Item | Where | Versioned by | In git? |
|---|---|---|---|
| Source code (`src/`, `web/`, `app/`, `scripts/`) | Repository | Git | Yes |
| Tests | `tests/` | Git | Yes |
| Documents, decision records, OpenAPI, datasheets | `docs/` | Git | Yes |
| Rules and workflow (`AGENTS.md`, `RULES.md`, `CLAUDE.md`, `.specify/`, `.claude/skills/`) | Repository | Git | Yes |
| Dependencies | `pyproject.toml`, `uv.lock` (+ `web/package-lock`) | Git | Yes |
| CI/CD | `.github/workflows/` | Git | Yes |
| Training configs | `configs/` | Git | Yes |
| Split ID files | `splits/<dataset>_v<k>/` | Git, immutable per version | Yes |
| Results tables and figures | `results/` | Git | Yes (small) |
| Datasets | `datasets/` | Source checksum in `splits/*/SOURCE.md` | No |
| Run outputs and weights | `runs/<run>/` | Run name + metadata.json | No |
| Exported model artefacts | `artifacts/<name>/` | manifest.json + sha256 | No |
| Pretrained model files | `artifacts/` / caches | Pinned version + sha256 | No |
| Memory DB, snapshots | `data/` | — | Never |

## 2. Identification and naming

| Thing | Convention |
|---|---|
| Branch | `task/<task-id>-<short-name>` (e.g. `task/004-sop-splits`) |
| Spec folder | `specs/NNN-<name>/` |
| Run name | `<rung>-<variant>-s<seed>-<yyyymmdd-hhmm>` (e.g. `r4-batchhard-s0-20261220-1430`) |
| Config | `configs/rung<N>[-<variant>].yaml` |
| Artefact | `artifacts/<model-name>/` with `manifest.json` |
| Split version | `sop_v1`, `lookalikes_v1`; never edited, only superseded |
| Release tag | `milestone-<name>` for course submissions; `v0.<minor>.<patch>` for software versions |

## 3. Change control

1. Work on a task branch; never commit to `main` directly (the first commit was the bootstrap exception).
2. Local gate (`make check`, `make security`) before pushing.
3. Pull request using the template; CI must pass (`checks.yml`: secret scan; lint, format, tests).
4. Review on standards and spec axes; second review for privacy-relevant changes.
5. Squash merge; delete the branch.
6. Changes to requirements, architecture or milestones follow [`21`](21-project-management-plan.md) §9.

**Recommended repository settings (team lead to apply on GitHub):** protect `main` (require PR, require `checks` status, no force push), squash merge only, auto-delete merged branches.

## 4. CI/CD pipeline

```mermaid
flowchart LR
    dev[Push / PR] --> c1[checks.yml]
    c1 --> s[secret scan<br/>gitleaks, full history]
    c1 --> p[python job<br/>uv sync --locked<br/>ruff check + format<br/>pytest]
    c1 -.later.-> sm[smoke job<br/>fake-data pipeline, CPU]
    c1 -.later.-> w[web job<br/>lint, build, e2e]
    s & p --> gate{all green?}
    gate -->|yes| merge[squash merge to main]
    merge --> rel[release.yml<br/>manual, milestone name]
    rel --> rc[re-run checks]
    rc --> b[bundle docs/ + results/ + COMMIT]
    b --> dr[draft GitHub release<br/>milestone-name]
```

| Workflow | Trigger | Jobs | Permissions |
|---|---|---|---|
| `checks.yml` | PR, push to `main`, called by release | secret scan; python lint/format/tests; (later) smoke, web | read-only token, no secrets, actions pinned by commit |
| `release.yml` | Manual on `main`, input `milestone` | reuse checks → bundle → `gh release create --draft` | `contents: write` only in the release job |

Planned additions (each added by the task that needs it): fake-data smoke job; web lint/build job; e2e job; `pip-audit` dependency scan.

## 5. Environments

| Environment | Config source | Notes |
|---|---|---|
| Development | `.env` (not committed), `config/app.yaml` | Fake data, laptop webcam |
| CI | Workflow env vars | CPU, fake data, fake cloud provider; no cloud API key in CI |
| Training | `configs/*.yaml` + device auto-detect | Run metadata records the device |
| Demo | `config/app.demo.yaml` + `ZEN_CLOUD_API_KEY` in the environment | Models cached, private hotspot with internet for the cloud features; works offline with `cloud_enabled = false` |

## 6. Dependency and model pinning

- Python dependencies locked in `uv.lock`; `uv sync --locked` everywhere.
- Pretrained model files: version recorded in the model card and `manifest.json`; sha256 checked at load (`security-official-downloads`).
- Datasets: archive checksum recorded in `splits/<dataset>_v<k>/SOURCE.md`.
- Cloud models: a dated model version is pinned in `config/app.yaml` when the provider offers one, and recorded in the model card.
- Upgrades are their own pull requests with the reason and test results.

## 7. Status accounting

| Record | Where |
|---|---|
| What changed and why | PR descriptions, squash commit messages |
| Which run produced which number | `results/*.csv` (run column) + `runs/<run>/metadata.json` |
| Which models the demo used | `/api/models`, `manifest.json` |
| Milestone contents | Release bundle (`docs/`, `results/`, `COMMIT`) |

## 8. Audits

At each milestone: the release bundle matches the commit; every number in the submission is in `results/`; split files unchanged since the version used; CI green on the tagged commit.

## 9. Release procedure (course milestone)

1. Merge all milestone work to `main`; CI green.
2. Run `make docs` to refresh Word exports; commit via PR if changed.
3. Actions → **release** → Run workflow on `main` with `milestone = week-6-data` (for example).
4. Check the draft release: bundle contents and commit.
5. Publish the draft (team lead) and submit the bundle or link.

## 10. Backup and archiving

- Git on GitHub (private repository).
- Datasets and runs: one copy on the training machine + one on an external drive or private cloud folder (no personal data; headset clips and voice recordings excluded).
- At course end: archive runs and artefacts; delete personal data per [`16`](16-data-management-plan.md) §9.
