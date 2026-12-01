# Zen Glasses: the rules that gate every change

> **In short.** Zen Glasses points a camera at people and things, listens for commands and stores what it saw, and it is graded on honest experiments. So a change is not done if it leaks test data into training, sends the live stream off the laptop, or makes the live view lag, even if it works. These rules apply to every person and every agent. If this file and another document differ, stop and report it.

## 1. Order of work

1. **Spec first:** every task goes through spec-kit before code ([AGENTS.md](AGENTS.md)).
2. **Tests first:** write the test, watch it fail, then write the code.
3. **Local gate before every push** (section 5). Nothing is pushed red.
4. **Pull request** for all work, including the team lead's own. CI must be green; a teammate reviews; then squash merge.

Every plan says which privacy rules (section 2), experiment rules (section 3) and speed targets (section 4) the task touches, or "none" with a reason.

## 2. Privacy and security (never break these; if a task seems to need it, stop and ask)

- **Strangers stay unknown.** A face is learned only when the wearer names it ("this is Dr. X"); no "yes" is asked ([Decision 18](docs/design.md#decisions)). Anyone never learned shows as "unknown", with no fingerprint, sighting or snapshot of their own. They may only appear in the background of a snapshot saved for an item or an enrolled person ([Decision 19](docs/design.md#decisions)), or of an item's teaching close-up ([Decision 20](docs/design.md#decisions)).
- **Forget.** Forgetting a person deletes their fingerprints, sightings, reminders and up-close events, plus every saved picture where the app recognised them and any other file it saved about them. They may still be visible in pictures where the app did not recognise them. Snapshots are deleted at the first brain start after 7 days. Teaching close-ups are kept until their item is forgotten. The app says this before deleting and in its report. A test proves that nothing else about them remains. Forgetting an item deletes its record, fingerprints, close-ups, sightings and their snapshots, reminders and up-close events. Other pictures may still show it. The name may stay inside other names and reminder text ([Decision 22](docs/design.md#decisions)).
- **Cloud on request** ([Decision 13](docs/design.md#decisions)). The live stream, face fingerprints and the memory database stay on the laptop. Only these go to the cloud, each only when the wearer speaks or asks: the command audio (to cloud speech-to-text), the command text (to the cloud language model), one picture per explicit "ask" (not blurred; at most 1024 px, metadata removed), and the sightings and snapshots that match a memory question (to the cloud language model). Free tiers are allowed. One setting turns all cloud use off, and everything we trained still works. The phone talks only to the laptop, over HTTPS on the local network.
- **Store little.** Small snapshots at events only, never video; kept 7 days. An item's teaching close-ups are kept until it is forgotten ([Decision 20](docs/design.md#decisions)).
- **Commands are data.** Text from speech or a model can only pick one of the fixed commands, with checked details. Deleting asks for a "yes". The cloud vision model gets no tools.
- **Nothing personal or secret in git.** No face, voice, recording, snapshot, database, dataset, weights or key. `.gitignore` and `tests/test_repo_hygiene.py` check it; the API key lives in `.env` or the environment.
- **Downloads and licences.** Models and datasets only from official sources, with checksums. Read each licence, and the cloud provider's data terms, before first use. Check a new dependency's licence before adding it.
- **Second review:** changes to faces and enrolment, forget, or what is sent to the cloud are reviewed by both other teammates before merging. (The team lead writes most of these, so the two teammates check them.)

## 3. Experiments (a result that breaks these is not reported)

- **Fixed, checked splits:** SOP by product (official split + validation products), our data by session. A test proves nothing is in two splits.
- **The test set is used once** per rung, for the final number. Searching, early stopping and choosing models use validation data only.
- **Repeatable runs:** a config in `configs/`, fixed seeds, and the config, commit and scores saved next to the outputs.
- **Fair comparisons:** each rung is compared with the one before on the same splits and scores, with 95% confidence intervals.
- **Say what is pretrained** in every model, table and screen.
- **Report everything,** including failed rungs and mistakes. No cherry-picked seeds or runs.

## 4. Speed targets (proposed; none measured yet)

| Measure | Target |
|---|---|
| Live view, pictures processed per second on the laptop | 4 or more |
| A trigger appears → reminder shown | Under 1.5 seconds |
| Spoken command → reply | Under 3 seconds |
| "Ask about what I see" → answer (with internet) | Under 5 seconds |
| Teaching a new item | About 10 pictures, no retraining |
| One ladder rung trains | Under 3 hours |

A task that touches a target reports the number before and after. Never block the live view on training, files, models or the network. Measure before optimising.

## 5. Tests and the local gate

- Never delete, weaken or skip a test to make a task pass.
- A test is named after the requirement tag it checks (for example `test_ask_one_picture` checks `ask-one-picture` in [docs/requirements.md](docs/requirements.md)).
- Tests never contain a real person's face, voice or video; they never call a paid or cloud model (use the fake provider) and never download large weights (use a tiny stand-in).
- Every screen change includes screenshots of the screens it changes. Browser end-to-end tests (the `e2e` skill) are optional; if used, set `E2E_TELEMETRY_DISABLED=1` and never run `npx e2e feedback` without the team lead's approval.

Before every push, run and read:

| Check | Command |
|---|---|
| Lint, formatting and tests | `make check` |
| Secret scan | `make security` |
| Fake-data pipeline test | `make smoke` (added by the first task) |

If a check cannot run on your machine, say so in the pull request. Do not report it as passed.

## 6. Pull requests

- Branch `task/<task-id>-<short-name>`; commit summary under 72 characters, starting with a verb; squash merge.
- The body says: what changed; how it was tested (the local gate results); for training, the rung, config, seeds and numbers; speed targets and privacy rules touched; what is not tested; screenshots for screen changes; whether it can be undone.
- Required checks (`.github/workflows/checks.yml`): the secret scan and lint, formatting and tests. Never merge with a red or skipped check, and never bypass a check.
- Milestone hand-ins: `.github/workflows/release.yml`, started by hand with a milestone name, attaches the documents and result tables to a draft release.
- Before any screen work: read the "System" section of `docs/design.md`, use the `impeccable` skill, and get the team lead's approval of the stills first.
