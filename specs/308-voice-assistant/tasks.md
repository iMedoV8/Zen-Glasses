# Tasks: Voice assistant

Tests come before the code they check, and each new test is seen failing first. Every test uses the fake cloud and fake speech, never the network or a real model. Requirement tags start the test names.

## Before code

- [X] T001 Spec, plan and tasks written and shown to the team lead (this folder)
- [X] T002 Packages: `python-dotenv` and `faster-whisper` in an optional `voice` group; `make setup` installs it; licences checked; SageMaker training requirements checked unchanged

## Commands and rules

- [X] T003 Tests: every command model accepts good details and rejects unknown tools, extra fields and bad values; `TOOL_SCHEMAS` matches the models (`voice-fixed-commands`)
- [X] T004 Tests: every demo phrase and its variants give the right command through the rules; 20 hostile and 20 no-command sentences give nothing; yes/no reading (`voice-fallback-parser`)
- [X] T005 Code: `assistant/commands.py`, `assistant/rules.py`

## The assistant with typing

- [X] T006 Tests: database version 7 (`app_setting`, `command_log` with no words, at most 1,000 rows, cleared by forget-everything); existing version checks moved to 7
- [X] T007 Tests: `POST /api/assistant/chat` runs each command through the existing services; unknown names; teaching errors; `did_i` and `ask_about_view` reply "not yet"; pairing required; 500-character limit (`voice-push-to-talk`, `voice-fixed-commands`)
- [X] T008 Tests: forget waits for a clear yes from `yes_or_no` (yes, yes please, yes delete it, confirm) within 30 s; anything else cancels it; a cloud `confirmed: true` never deletes; an entity already gone; "forget everything" points to the memory page (`forget-by-name`)
- [X] T009 Code: `assistant/service.py`, `api/assistant.py`, wiring in `api/app.py`, version 7 in `memory/`

## Cloud parts with the fake

- [X] T010 Tests: cloud on and a good answer → path "cloud"; slow (> 5 s), error, unknown tool or bad details → the rules; cloud off or no key → the fake records no call at all (`voice-fallback-parser`, `ask-cloud-switch`)
- [X] T011 Tests: `PUT /api/settings/cloud` saves and survives a restart; `ZEN_CLOUD_ENABLED` bool; the key is read from the environment or the one `.env` line without changing the environment and never appears in logs, replies or errors (`privacy-nothing-in-git`)
- [X] T012 Tests: memory answers send only the matching records' text (no snapshot bytes or URLs) and fall back to the local sentence; `Cloud` and `Assistant` live messages (`ask-memory-context`)
- [X] T013 Code: `assistant/cloud.py`, the settings, the memory answers, the live messages

## Voice

- [X] T014 Tests: upload type, size and first-bytes checks; cloud speech first, then the laptop backup after 5 s or an error; the audio file and folder are gone after success, every error, a timeout and a cancellation; empty text; no request-chosen file names; logs never contain the words (`voice-speech-to-text`)
- [X] T015 Code: `assistant/speech.py`, `POST /api/assistant/voice`; `.gitignore` and the hygiene test cover webm, ogg, opus and aac

## Check and finish

- [X] T016 Review: 17 safety rules broken one at a time (forget yes, cloud switch, records sent, audio deletion, upload limits, key and words never logged, rules); each made a test fail
- [x] T017 Real provider adapter and quick test `docs/quick-tests/cloud-provider.md`, after the team lead chooses and adds a key (3 December 2026: Groq chosen; adapter built and tested with mocked requests; Part 2 done: typed 10 of 10, spoken 10 of 10 with no misheard words)
- [x] T018 faster-whisper backup and the live check `docs/quick-tests/voice-live-check.md` (`speed-command`), after the team lead approves the install and download (3 December 2026: model downloaded with pinned hashes; live check done; the cloud-off path misses the 1.5 s target at 1.81 s)
- [ ] T019 Documents: assistant parts of `docs/system.md`, Phase 3.7 status, audio in `security-upload-checks`; draft pull request
