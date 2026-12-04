# Tasks: A fast local voice assistant (409)

Tests come before the code they check. Each test is shown failing first. Tests use fake models only.

## Brain (`task/409-local-voice`)

- [x] T001 Tests, then `voice_link.py`: start, bounded queues (oldest audio dropped and counted), restart with backoff, events turned into commands.
- [x] T002 Tests, then `voice_worker.py` with fake `Endpointer`, `Transcriber`, `WakeConfirm` and `Proposer`: the two-stage wake check opens a command; non-wake audio is dropped and the ring buffer cleared; VAD ends the command; the 12 s cap holds; tap opens a command with no wake word.
- [x] T003 Tests, then `/ws/audio`: pairing, same origin, one stream, frame size checks, `talk` / `speaking` / `quiet` control messages.
- [x] T004 Tests, then `handle_voice_command()`: a valid proposal runs; an invalid one, a timeout or no tool goes to the rules; delete still asks for a "yes"; `cancel_teaching` works.
- [x] T005 Privacy test: no audio before the wake reaches a file, log or network; logs carry timings only.
- [x] T006 Real adapters (Silero via sherpa-onnx, parakeet-mlx, faster-whisper, mlx-lm) behind the interfaces, loaded only when `voice_stack: local` and the model folders check out.
- [x] T007 `docs/system.md` (route, messages, worker, models and licences). The requirement rows and Decision 14 were handled separately.

## Headset page (`task/404-talk-page`)

- [ ] T008 Tests, then the AudioWorklet stream, tap → `talk`, the speaking state, barge-in, and fallback to the clip routes.

## Check

- [ ] T009 `make check` in both worktrees; real-model replay of the test clips through `/ws/audio` (SC-002, SC-003); iPhone in the VR box.
