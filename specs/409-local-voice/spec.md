# Feature Specification: A fast local voice assistant

**Feature Branches**: `task/409-local-voice` (brain) and `task/404-talk-page` (headset page) · **Feature folder**: `specs/409-local-voice` · **Created**: 2026-12-04 · **Status**: Plan approved by the team lead (2026-12-04)

**Input**: the team lead's second iPhone test (2026-12-04): "I need it to be a full voice assistant… a live audio speech-to-text model so it can respond to me fast… the current model is so slow." The team lead chose local models over a cloud service.

## In short

The wearer talks to Zen as to an assistant: "Hey Zen, cancel this teaching", "Hey Zen, remind me to drink water when I see my bottle". The phone streams its microphone sound to the laptop over the local network. On the laptop, a small wake-word model listens for "Hey Zen". Then a fast speech model writes down the command, and a small language model picks one of Zen's fixed commands. The reply is shown and read aloud by the phone. Everything runs on the laptop, so no cloud key is needed.

**Words used here:**
- **Wake word**: "Hey Zen" or "OK Zen", found by the keyword spotter.
- **Command**: what is said after the wake word, or after a tap.
- **Voice worker**: a separate process on the laptop that runs the voice models.

## Choices

**Decided by the team lead (2026-12-04):**
- **Local models** for the whole voice path. No cloud key is needed.
  - Wake word: sherpa-onnx keyword spotter (English zipformer, 3.3M).
  - End of speech: Silero VAD.
  - Speech to text: NVIDIA Parakeet TDT 0.6B v2 via MLX.
  - Commands: Qwen3-4B-Instruct-2507, 4-bit, via MLX.
- The phone keeps speaking the replies.
- **Decision 14 changes:** a small local language model may understand commands. It can only pick Zen's fixed commands with checked details. Deleting still asks for a "yes".
- The microphone is the phone's, close to the mouth.
- One-time model downloads are approved, after their licences and checksums are checked (see the plan).

**Simple answers chosen by the coordinator (Claude), as best practice:**
- **The voice models run in their own process**, so a stuck voice model can never freeze the camera view. The brain restarts it if it stops.
- **The brain stays in charge.** The language model only *proposes* a command. The brain checks it with the existing strict command checker and runs it. Anything invalid goes to the fixed-phrase rules.
- **Audio before the wake word** lives only in a 1-second memory buffer. It is never written to disk, logged or sent anywhere.
- **The existing clip routes stay as the fallback** if the audio stream is not available. Tap to talk keeps working.

## User Scenarios & Testing

1. **Wake and command (P1).** **When** the wearer says "Hey Zen, cancel this teaching" during teaching, **Then** teaching stops within 1 second of the end of speech, nothing is saved, and Zen says "Teaching cancelled."
2. **Free wording (P1).** **When** the wearer says "Hey Zen, can you tell me where I left my keys", **Then** the brain runs `where_last_seen` for "keys", the same as typing "where are my keys".
3. **Wake, pause, command (P1).** **When** the wearer says "Hey Zen", hears the listening sound or sees the sign, and then speaks, **Then** the command is handled.
4. **Background talk (P1).** **When** nobody says the wake word, **Then** nothing happens and no audio is kept, logged or sent.
5. **Barge-in (P2).** **When** the wearer says "Hey Zen" while Zen is talking, **Then** Zen stops talking and listens.
6. **Tap to talk (P1).** **When** the wearer taps the view, **Then** the next speech is a command, with no wake word needed.
7. **Unknown or unsafe request (P1).** **When** the language model returns nothing usable, or a command outside the list, **Then** the fixed rules handle the text. If they find nothing, Zen says what it can do and does nothing.
8. **Delete (P1).** **When** the wearer says "forget my keys", **Then** Zen asks for a "yes" first, as today.
9. **Voice worker stops (P2).** **Then** the strip says "Voice restarting". The brain restarts the worker, and the camera view keeps running.
10. **Audio stream unavailable (P2).** **Then** the page falls back to today's clip routes.

## Requirements

Requirement tags (`docs/requirements.md`): `voice-wake-phrase` (changed: live stream to the laptop), `voice-speech-to-text` (changed: local Parakeet first), `voice-fallback-parser` (changed: local language model first, then rules), `voice-fixed-commands` (unchanged list plus `cancel_teaching`), `voice-push-to-talk`, `privacy-stays-on-laptop`.

- **FR-001 Audio stream**: paired WebSocket `/ws/audio` on the same origin.
  - Binary frames of mono 16 kHz signed 16-bit PCM, 20 ms each (640 bytes).
  - Small JSON control messages: `talk` (tap), `speaking` / `quiet` (phone speech state).
  - One audio stream at a time. Anything else is refused.
- **FR-002 Voice worker**: a spawned process, connected to the brain by bounded queues.
  - Audio goes in. Events come out: `wake`, `listening`, `heard` (text), `command` (proposed tool and arguments, as JSON), `error`.
  - When a queue is full, the oldest audio is dropped and counted.
  - Restarted with backoff if it dies.
- **FR-003 Wake word (changed after measuring, 2026-12-04)**: the sherpa-onnx keyword spotter heard only 68 of 120 practice wakes at its best setting, with 7 false wakes. "Zen" is unusual for that 3.3M model, so it is not used. Instead, a **two-stage check** runs on each stretch of speech that Silero VAD finds:
  1. Parakeet writes it down (about 110 ms). If it starts with the wake phrase (`split_wake`), it is a wake.
  2. If Parakeet's opening only *sounds close* (a fixed "close" pattern), the laptop's Whisper model checks the same stretch with the "Hey Zen" hint and silence padding (about 1 s, only for those stretches).

  Measured on the practice set (120 wakes, 84 near misses): 87/120 wakes, 0 false wakes. Whisper alone heard 115/120 but made 14 false wakes; Parakeet alone heard 68/120 with 0. The rule was chosen on the practice set only.
- **FR-004 End of speech**: Silero VAD. The command ends after 0.6 s of silence, at most 12 s.
- **FR-005 Speech to text**: Parakeet TDT 0.6B v2 on the whole command. faster-whisper is the fallback when Parakeet is not loaded.
- **FR-006 Understanding**: Qwen3-4B-Instruct-2507, 4-bit.
  - It gets a fixed system prompt listing only Zen's tools, and is asked for one JSON object that matches the tool schema.
  - 2-second deadline.
  - The brain checks the result with the existing strict command checker (`voice-fixed-commands`). Invalid output, a timeout or no tool goes to the rules.
  - The model never sees pictures or the database. Memory answers are built by the brain, and the model only rewords them.
- **FR-007 Replies**: the reply goes over the glasses socket as an `assistant` message with `speak: true`.
- **FR-008 Privacy**:
  - Audio before the wake word stays only in a 1-second ring buffer in the voice worker.
  - Command audio is dropped after transcription.
  - Logs hold only timings and counts, never words.
  - Speech recognition, command picking and memory answers stay on the laptop. An explicit Ask about what I see can send its question text and one picture to the vision providers when the cloud switch is on (task 309).
- **FR-009 Timing log**: one line per command: wake → end of speech → text → command → reply, in milliseconds.

## Success Criteria

- **SC-001** Tests cover every scenario with fake models only: no weights, no network, no real voices.
- **SC-002** Final check on the 56 held-out clips (used once, after choosing the rule on the practice set): **25/28 wakes, 0 false wakes**. This misses the 27/28 target set before measuring. Whisper with the hint alone reached 27/28 there, but with 14/84 false wakes on the practice set. Tap to talk remains the backup. The real-voice result on the iPhone is still to be measured.
- **SC-003** End of speech → reply text: median under 1 s on the laptop, with the right command for every test command clip.
- **SC-004** `make check`, `make smoke` and `make security` pass. CI and the training export are unchanged (the new packages are for macOS only).

## Not in this task

- Speaking the replies with a laptop voice model (the phone's voice is used).
- Languages other than English.
- The cloud path (Groq) stays as it is, optional and off.
