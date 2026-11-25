# 23 — Quality plan: reviews and when a task counts as done

> **In short.** How we keep quality up: who reviews what, the checklists for code, experiments and privacy reviews, the **definition of ready** (when a task can start) and **definition of done** (when it is finished), and the numbers we track. It follows IEEE 730.
>
> **Who reads it:** Everyone reviewing a pull request.

| Field | Value |
|---|---|
| Basis | IEEE 730 software quality assurance plan elements (management, documentation, standards, reviews, testing, problem reporting, tools, records), tailored |
| Gates | [`../RULES.md`](../../RULES.md) §1, §6, §7; constitution quality gates |

## 1. Purpose and scope

Make sure every change to code, data, experiments and documents meets the project's standards before it reaches `main`, and that the final grade-relevant artefacts (ladder results, report) are correct and repeatable.

## 2. Quality management

| Role | Responsibility |
|---|---|
| Team lead (QA owner) | Approves specs/plans; final reviewer for ML and privacy changes; runs milestone audits |
| Reviewer (another member) | Reviews each pull request on two axes: standards and spec |
| Author | Runs the local gate; fills the PR template; answers review |
| Second coding program (Codex) | Optional second review for privacy-relevant changes (RULES §3) |

## 3. Standards and conventions

| Area | Standard |
|---|---|
| Python | ruff lint + format (repository config), type hints on public functions, docstrings for public modules |
| TypeScript (web) | ESLint + Prettier (set up with the screens) |
| Commits | Imperative summary < 72 characters; one task per PR; squash merge |
| Branches | `task/<task-id>-<short-name>` |
| Documents | Markdown, numbered, linked; requirement tags like `ask-blur-faces`; plain language with an "In short" box |
| Experiments | Config files, run metadata, results files ([`17`](17-experiment-and-evaluation-protocol.md) §10) |
| Privacy | RULES §3; no personal data in git |

## 4. Definition of Ready (a task may start when…)

- [ ] It traces to requirement IDs or a build-order step
- [ ] Spec, clarifications, plan and tasks exist; `/speckit-analyze` has no open finding
- [ ] Privacy rules, experiment rules and performance targets touched are named in the plan
- [ ] Dependencies are done
- [ ] The team lead gave the go-ahead

## 5. Definition of Done (a task is done when…)

- [ ] Tests written first and seen failing; now passing
- [ ] `make check` and `make security` pass locally; CI green
- [ ] Requirements in the spec are met; nothing extra built
- [ ] Docs updated (requirements and traceability matrix if requirements changed; API doc + OpenAPI if endpoints changed; decision record if architecture changed)
- [ ] For ML tasks: run metadata saved; results in `results/`; no test-set use in tuning
- [ ] For screens: stills approved; screenshots in the PR
- [ ] PR body complete (template); reviewer approved on both axes
- [ ] No debug output, no personal data, no secrets

## 6. Reviews

| Review | When | Checklist |
|---|---|---|
| Spec/plan review | Before implementation | Traceability, scope, rules touched, test list |
| Code review | Every PR | §6.1 |
| Experiment review | Every PR that trains/evaluates | §6.2 |
| Privacy review | PRs touching faces, voice, storage, forget, downloads | §6.3 + second reviewer |
| Document review | Every docs PR | Links work, IDs consistent, no contradictions with `design.md` |
| Milestone audit | Weeks 6, 11, 12, 13 | Deliverables vs [`21`](21-project-management-plan.md) §4.1 |

### 6.1 Code review checklist

- [ ] Does what the spec says; nothing missing, nothing extra (spec axis)
- [ ] Follows AGENTS.md / RULES.md (standards axis)
- [ ] Small interface, behaviour tested through it
- [ ] Errors handled; the live loop cannot crash on bad input
- [ ] No hard-coded thresholds/paths (config instead)
- [ ] Inputs validated; no user input used as a path
- [ ] Logs contain no transcripts, embeddings or images

### 6.2 Experiment review checklist

- [ ] Config committed; seeds listed; run metadata present
- [ ] Splits from `splits/` files; overlap test passed
- [ ] Search/early stopping used validation only
- [ ] Compared with the previous rung on the same test sets and metrics
- [ ] CIs reported; paired difference reported
- [ ] Numbers in the PR match `results/` files

### 6.3 Privacy review checklist

- [ ] No new data leaves the laptop beyond Decision 13 (cloud only on request)'s list (command text; one face-blurred frame per ask); every cloud call goes through `assistant.cloud`
- [ ] Consent enforced for any face storage
- [ ] Forget and retention still delete everything new
- [ ] No personal data in fixtures, logs or git
- [ ] DPIA still accurate (update if not)

## 7. Testing

See [`20-test-strategy-and-master-test-plan.md`](20-test-strategy-and-master-test-plan.md).

## 8. Problem reporting and corrective action

GitHub issues (bug template, severity S1–S3). Fix process: failing reproduction → regression test → fix → review. Recurring problems get a rule added to AGENTS.md/RULES.md or a checklist item here.

## 9. Tools

| Tool | Use |
|---|---|
| uv | Environments, lock file |
| ruff, pytest | Lint, format, tests |
| gitleaks | Secret scan |
| GitHub Actions | `checks.yml`, `release.yml` |
| Optuna | Hyperparameter search records |
| spec-kit | Specs, plans, tasks, analysis |
| pandoc + mermaid-cli | Word exports of documents (`make docs`) |

## 10. Quality metrics

| Metric | Target | Source |
|---|---|---|
| CI pass rate on `main` | 100% | Actions |
| PRs merged with complete template | 100% | Review |
| Must requirements verified | 100% by week 13 | Traceability matrix |
| Open S1 defects at a milestone | 0 | Issues |
| Reproduced rung results | Every rung once (±0.5 pp) | Runs |
| Coverage | See [`20`](20-test-strategy-and-master-test-plan.md) §9 | pytest-cov |

## 11. Records

Pull requests, CI logs, `results/`, run metadata (outside git, summarised in `results/`), milestone release bundles, decision records and this documentation set.
