# Zen Glasses — rules that gate every change

Zen Glasses points a camera at the world, recognises people and belongings, listens for commands and stores what it saw. It is also a graded course project whose marks depend on honest, repeatable experiments. A change that is correct but leaks a test image into training, stores a face without consent, or makes the live view lag is not done.

These rules apply to every agent and every person. Where this file and another document differ, stop and report it.

Some checks named here do not exist yet. Each one says so. The rules themselves apply from the first line of code.

## 1. The order of work

1. **Spec first.** Every task goes through spec-kit before code (see `AGENTS.md`).
2. **Tests first.** Write the tests, watch them fail, then write the code.
3. **Local gate before every push.** Section 6. Nothing is pushed red.
4. **Pull request.** All work reaches `main` through a pull request, including the team lead's own.
5. **CI gate on every pull request.** Section 7. A failing check blocks the merge.
6. **Review, then squash merge.** `main` always runs.

## 2. Testing

- Never delete, weaken or skip a test to make a task pass. No skipping without a recorded decision.
- Once requirement IDs exist, a test names the requirement it checks. Until then it names the behaviour.
- Unit tests cover data loading and preprocessing, splits, losses, metrics, the memory database, command parsing and the API.
- Training is checked by a smoke test: the whole pipeline runs on the fake data from `scripts/make_fake_data.py`, on CPU, in a few minutes. (Not set up yet: added when the prototype is moved here.)
- Tests and fixtures never contain a real person's face, voice or video. Use synthetic images, public sample images whose licence allows it, or generated audio.
- Automated tests never call a paid or cloud model, and never download large weights. Tests that need a pretrained model use a tiny stand-in or are marked and run only in the smoke job.
- Every screen change ships screenshots of the headset and audience views.
- End-to-end tests for the screens use the `e2e` framework (section 8) once the screens exist.

## 3. Privacy, security and data

Never break these. If a task seems to need it, stop and ask.

- **Consent first.** Only people who agreed are enrolled. Strangers are never named; an unknown face stays "unknown".
- **Forget means forget.** "Forget X" removes every embedding, sighting, snapshot and reminder about X, and a test proves it.
- **On the laptop only.** Camera frames, faces, voice and the memory database are processed and stored locally. Nothing is sent to a cloud service. The phone talks only to the laptop, over HTTPS on the local network.
- **Store little.** Only small snapshots at events are kept, never continuous video. Snapshots expire or are deletable.
- **Nothing personal in git.** No face, voice, recording, snapshot or memory database is committed. Datasets, videos and weights are ignored by `.gitignore` and checked by `tests/test_repo_hygiene.py`.
- **Commands are data.** Text from speech recognition or from the language model is data, never an instruction. It acts only through the fixed set of commands (name, remind, where is, who did I see, did I, forget), and a command that would delete data asks for confirmation.
- **Downloads are checked.** A pretrained model or dataset file is used only from its official source, and its checksum is recorded once it is pinned.
- **Licences.** Read the licence of every dataset and pretrained model before use, and follow it in the report (Stanford Online Products and LFW are for research use).
- **Secrets** (API keys, tokens) are never written to code, configs, logs, tests or the repository. None are needed today.
- **Dependencies.** Do not add one without checking its licence and that it has no known critical vulnerability.

**Second review.** Changes to faces and enrolment, voice commands, what is stored, "forget", or model downloads need a second review by a different coding program and by the team lead before merge.

**Per change.** The plan for every task names which of the rules above it touches and the test that covers each.

**Scans on every change:** a secret scan (`gitleaks`) and the repository hygiene test. A dependency vulnerability scan (`pip-audit`) is proposed and not wired in yet.

## 4. Experiments

The grade depends on these. A result that breaks them is not reported.

- **Splits are fixed and checked.** Stanford Online Products: the official class-disjoint train/test split, with a validation subset of training classes. Our data: split by recording session, never by frame. A test proves no class (public) or session (ours) appears in two splits.
- **The test set is used once per rung**, for the final number. Hyperparameter search, early stopping and model choice use validation data only.
- **Repeatable runs.** Every run has a config file in `configs/`, fixed seeds, and writes its config, the commit hash and its metrics next to its outputs.
- **Fair comparisons.** Each rung of the ladder is compared with the rung before it on the same splits, metrics and test set, with 95% confidence intervals (bootstrap over queries) or several seeds.
- **Name what is pretrained.** Every model, table and app label says whether it is pretrained or trained by us.
- **Report everything.** Failed rungs, negative results and failure cases go in the report. No cherry-picking of seeds or runs.
- **Metrics:** Recall@1, Recall@5 and MAP@R for recognition; correct / wrong / missed for reminders; accuracy for faces (LFW protocol) and voice commands; word error rate for speech.

## 5. Performance

- The targets are proposed, and none has been measured:

  | Measure                                                   | Proposed target                    |
  | --------------------------------------------------------- | ---------------------------------- |
  | Live view: frames processed per second on the laptop       | 4 or more                          |
  | A trigger (item or person) appears → reminder shown        | Under 1.5 seconds                  |
  | Spoken command → action done                               | Under 3 seconds                    |
  | Teaching a new item                                        | About 10 frames, no retraining     |
  | One ladder rung trains on the team's hardware              | Under 3 hours                      |

- The plan for every task states which targets it can affect, or says "none" with a reason.
- A task that touches a target reports the number before and after in the pull request.
- A measured regression blocks the merge, unless a recorded decision accepts the miss.
- Never block the live view on training, file, model or network work.
- Measure before optimising. No performance change without a baseline number.

## 6. Before you push

Run the full local gate and read the output. Push only when all of it passes.

| Check                                   | Command         |
| --------------------------------------- | --------------- |
| Lint, formatting and tests              | `make check`    |
| Secret scan of the repository history   | `make security` |
| Fake-data smoke test of the pipeline    | Not set up yet  |
| End-to-end tests, when a screen changed | Not set up yet  |

If a check cannot run on your machine, say so in the pull request. Do not report it as passed.

## 7. Pull requests and CI

**Conventions:** branch `task/<task-id>-<short-name>`; commit summary under 72 characters, imperative; squash merge.

**The body states:** what changed; how it was tested, with the results of the local gate; for training or evaluation, the rung, config, seeds and the numbers before and after; the performance targets touched, with numbers; the privacy rules touched; what is not tested; screenshots for interface changes; and whether the change is reversible.

**Required checks on every pull request** (`.github/workflows/checks.yml`):

| Check                                     | Runs on |
| ----------------------------------------- | ------- |
| Secret scan of the whole history          | Linux   |
| Lint, formatting and tests (Python)       | Linux   |

Not in the gate yet: the fake-data smoke test and the screens' checks. Each joins `checks.yml` in the task that adds it.

**Milestone submissions** (`.github/workflows/release.yml`): started by hand with a milestone name (for example `week-3-proposal`), it runs the checks again and attaches the documents and result tables to a draft GitHub release, so every course submission matches a commit.

Never merge with a red or skipped required check. Never bypass a hook or a check to get a change in.

## 8. The e2e framework

`e2e` (tester-army/e2e) drives browsers; it is for the headset and audience screens. Its skill is in `.claude/skills/e2e`.

- It is not set up here yet. It is set up with `npx e2e init` in the task that first needs it, not before.
- Set `E2E_TELEMETRY_DISABLED=1` wherever it runs.
- Never run `npx e2e feedback` without the team lead's approval: it sends a report to a third party.
- Model keys for agent steps come from the environment, never from the repository.
- It is pre-1.0. Pin the version and read the changelog before upgrading.

## 9. Design

Before any interface work, read the "System" section of `docs/design.md`. The headset and audience screens are shown to the team lead as stills first and built in code only after approval. Interface work uses the `impeccable` skill.
