# Archive: the earlier, detailed documents

> **In short.** Before 2026-11-25 the project had about 28 detailed documents, 13 decision records, an OpenAPI file and five datasheets. They were merged into a few short documents to keep the project simple ([Decision 14](../design.md#decisions)). The old versions are kept here so nothing is lost.
>
> **They are not kept up to date.** When anything here differs from the active documents, the active documents win. Start at [the start page](../README.md).

| Old documents | Now merged into |
|---|---|
| `plan-summary.md`, `00` charter, `01` glossary, `02` stakeholders, `03` feasibility | [Start page](../README.md) |
| `04`, `05` requirements, `06` use cases, `07` abuse cases, `08` traceability matrix | [Requirements](../requirements.md) |
| `09` architecture, `11` design description, `12` database, `13` API and `api/openapi.yaml`, `14` screens, `19` threat model | [System](../system.md) |
| `15` ML design, `16` data plan, `17` evaluation protocol, `18` model cards, `datasheets/` | [Training and data](../training-and-data.md) (the Zen Lookalikes datasheet stays active in [`../datasheets/`](../datasheets/zen-lookalikes.md)) |
| `20` test plan, `21` project plan, `22` risks, `23` quality plan, `24` release plan, `25` setup guide | [Build plan](../implementation-plan.md) |
| `26` demo plan, `27` report outline, `28` diagram list | [Demo and report](../demo-and-report.md) |
| `adr/` decision records 1–13 | The Decisions table in the [design](../design.md#decisions) |

Some things described here were dropped in the simplification: the local Ollama language model (voice now falls back to simple rules), the LFW face check, the e2e browser-test framework as a requirement, the Word exports and the traceability matrix. The old requirement tags (150 of them) were merged into about 50; old tags in these files may no longer exist.
