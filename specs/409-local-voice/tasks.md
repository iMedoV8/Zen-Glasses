# Tasks: A fast local voice assistant (409)

Tests come before the code they check. Each test is shown failing first. Tests use fake models only.

## Brain (`task/409-local-voice`)

- [ ] T001 Tests, then `voice_link.py`: start, bounded queues (oldest audio dropped and counted), restart with backoff, events turned into commands.
- [ ] T002 Tests, then `voice_worker.py` with fake `Spotter`, `Endpointer`, `Transcriber` and `Proposer`: wake opens a command; non-wake audio is dropped and the ring buffer cleared; VAD ends the command; the 12 s cap holds; tap opens a command with no wake word.
- [ ] T003 Tests, then `/ws/audio`: pairing, same origin, one stream, frame size checks, `talk` / `speaking` / `quiet` control messages.
- [ ] T004 Tests, then `handle_proposal()`: a valid proposal runs; an invalid one, a timeout or no tool goes to the rules; delete still asks for a "yes"; `cancel_teaching` works.
- [ ] T005 Privacy test: no audio before the wake reaches a file, log or network; logs carry timings only.
- [ ] T006 Real adapters (sherpa-onnx, Silero, parakeet-mlx, mlx-lm) behind the interfaces, loaded only when `voice_stack: local` and the model folders check out.
- [ ] T007 Documents: `docs/requirements.md` rows, Decision 14 change in `docs/design.md`, `docs/system.md` (route, messages, models and licences).

## Headset page (`task/404-talk-page`)

- [ ] T008 Tests, then the AudioWorklet stream, tap → `talk`, the speaking state, barge-in, and fallback to the clip routes.

## Check

- [ ] T009 `make check` in both worktrees; real-model replay of the test clips through `/ws/audio` (SC-002, SC-003); iPhone in the VR box.
