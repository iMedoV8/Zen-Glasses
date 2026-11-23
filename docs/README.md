# Zen Glasses — Documentation Map

The complete pre-code documentation set for Zen Glasses (CS366 course project). Written before any code, following industry standards tailored for a three-person course project. Start with the design summary, then read in the order below.

**Status legend:** Draft = written, awaiting the team lead's review · Living = updated as work proceeds.

## Start here

| Document | What it is |
|---|---|
| [design.md](design.md) | The approved design summary (source of truth above every document here) |
| [proposal.md](proposal.md) | The week-3 course proposal |

## The set

| # | Document | Standard / basis | Status |
|---|---|---|---|
| 00 | [Project charter](00-project-charter.md) | PMBOK charter | Draft |
| 01 | [Glossary](01-glossary.md) | — | Living |
| 02 | [Stakeholders, personas, journeys](02-stakeholders-personas-journeys.md) | — | Draft |
| 03 | [Feasibility study](03-feasibility-study.md) | Classic feasibility areas | Draft |
| 04 | [Software requirements specification](04-software-requirements-specification.md) | ISO/IEC/IEEE 29148 | Draft · 91 FRs |
| 05 | [Non-functional requirements](05-non-functional-requirements.md) | ISO/IEC 25010 | Draft · 46 NFRs |
| 06 | [Use cases and user stories](06-use-cases-and-user-stories.md) | UML, Cockburn, Gherkin | Draft |
| 07 | [Misuse and abuse cases](07-misuse-cases.md) | Sindre & Opdahl | Draft |
| 08 | [Requirements traceability matrix](08-requirements-traceability-matrix.md) | ISO/IEC/IEEE 29148 | Living |
| 09 | [Architecture](09-architecture.md) | arc42 + C4 | Draft |
| — | [Architecture decision records](adr/README.md) | Nygard ADRs (12) | 11 accepted, 1 proposed |
| 11 | [Software design description](11-software-design-description.md) | IEEE 1016 viewpoints | Draft |
| 12 | [Data design: ERD and data dictionary](12-data-design-erd.md) | ERD, data dictionary | Draft |
| 13 | [API specification](13-api-specification.md) + [OpenAPI](api/openapi.yaml) | OpenAPI 3.1 | Draft |
| 14 | [UI/UX specification](14-ui-ux-specification.md) | Wireframes, flows | Draft (stills later) |
| 15 | [ML system design](15-ml-system-design.md) | ML design doc practice, ML Test Score | Draft |
| 16 | [Data management plan](16-data-management-plan.md) + [datasheets](datasheets/README.md) | Datasheets for Datasets | Draft |
| 17 | [Experiment and evaluation protocol](17-experiment-and-evaluation-protocol.md) | Musgrave et al. 2020 | Draft |
| 18 | [Model cards](18-model-cards.md) | Mitchell et al. 2019 | Draft (numbers later) |
| 19 | [Threat model and DPIA](19-security-privacy-threat-model-dpia.md) | STRIDE, LINDDUN, EDPB DPIA | Draft |
| 20 | [Test strategy and master test plan](20-test-strategy-and-master-test-plan.md) | ISO/IEC/IEEE 29119-3 | Draft |
| 21 | [Project management plan](21-project-management-plan.md) | ISO/IEC/IEEE 16326 | Draft |
| 22 | [Risk register](22-risk-register.md) | — | Living |
| 23 | [Quality assurance plan](23-quality-assurance-plan.md) | IEEE 730 | Draft |
| 24 | [Configuration management and release plan](24-configuration-and-release-plan.md) | IEEE 828 | Draft |
| 25 | [Development environment and headset build](25-development-environment.md) | — | Draft |
| 26 | [Demo and acceptance plan](26-demo-and-acceptance-plan.md) | — | Draft |
| 27 | [Final report outline](27-final-report-outline.md) | Course rubric | Draft |
| 28 | [Diagram index](28-diagrams.md) | — | Generated |

Number 10 is the ADR folder (`adr/`), kept as a folder because each decision is its own file.

## Reading paths

| If you are… | Read |
|---|---|
| New to the project | design → 00 → 01 → 04 (skim) → 09 → 21 |
| Working on the ML ladder (Member 1) | 15 → 17 → 16 → 18 → 20 §4 |
| Working on the brain (Member 2) | 04 → 09 → 11 → 12 → 13 → 19 |
| Working on screens and headset (Member 3) | 14 → 13 §5 → 25 → 26 |
| The instructor or a TA | 00 → 15 → 17 → 19 |
| Writing a spec-kit spec | 04 (IDs) → 08 → the relevant design doc |

## Word exports

`export/` holds `.docx` copies of the key documents for submission, rebuilt with `make docs` so they never drift from the Markdown. The Markdown is the source; do not edit the Word files.

## Rules for these documents

- Requirement IDs (`FR-AREA-NNN`, `NFR-AREA-NNN`) are never renumbered; withdrawn IDs stay marked *Withdrawn*.
- A change to a requirement updates 04/05 and 08 in the same pull request.
- Numbers not yet measured say so ("target, not measured" / "not measured").
- If two documents disagree, stop and ask the team lead (AGENTS.md).
