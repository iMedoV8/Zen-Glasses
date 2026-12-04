# Tasks: Talk to Zen

Tests come before the code they check. Each test is shown failing first.

## Brain (`task/404-talk-and-type`)

- [ ] T001 Tests for `split_wake` (matches and non-matches from the spec) in `tests/unit` or `tests/api`.
- [ ] T002 Tests for `POST /api/assistant/listen`: non-wake (no cloud call, no command logged, file deleted), wake only, wake plus command, 413, 415, 401, transcript never in logs.
- [ ] T003 `src/zen_glasses/assistant/wake.py`.
- [ ] T004 `Assistant.handle_wake_audio` in `src/zen_glasses/assistant/service.py`.
- [ ] T005 The route in `src/zen_glasses/api/assistant.py`.
- [ ] T006 `docs/system.md` row and sentence; `docs/requirements.md` row `voice-wake-phrase`.

## Headset page (`task/404-talk-page`)

- [ ] T007 Tests in `tests/api/test_pages.py`: voice routes only through `request`, tap to talk, microphone sign, `/headset/voice.js` listed.
- [ ] T008 `headset/voice.js`, wiring in `headset.js`, sign in `index.html`, `cards.js`, `headset.css`; serve it in `api/pages.py`.

## Check

- [ ] T009 `make check` in both worktrees; merge both into the local test copy; try "Hey Zen" and a tap on the iPhone.

## Follow-up: hear "Hey Zen" every time (2026-12-04)

- [ ] T010 Tests, then the wake-only transcription with a hint and voice-activity filtering; measure on the test clips and keep the better hint.
- [ ] T011 Tests, then mishearings seen in the clips, each with a near-miss test; `"speech": "unavailable"` answer.
- [ ] T012 (page) Tests, then the clip queue and routing after a wake-only answer.
- [ ] T013 (page) Tests, then the adaptive loudness cutoff and microphone recovery.
- [ ] T014 (page) Session counts in the Fit panel.
