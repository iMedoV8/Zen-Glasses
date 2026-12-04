# Plan: Talk to Zen

**Spec**: [spec.md](spec.md) · **Branches**: `task/404-talk-and-type` (brain, from task 314) and `task/404-talk-page` (headset page, from task 408)

## In short

The brain gets one new paired route, `POST /api/assistant/listen`, that checks a short clip for "Hey Zen" with the laptop speech model only. The headset page gets `headset/voice.js`, which listens with a simple loudness check, sends clips, opens a command after "Hey Zen" or a tap, and reads replies aloud.

## Brain (`task/404-talk-and-type`)

- `assistant/wake.py` (new): `WAKE_SECONDS = 6` and `split_wake(text)`, one readable regular expression, whole words at the very start only.
- `assistant/service.py`: `Assistant.handle_wake_audio(path)`: check the length (6 seconds), transcribe with `self.speech.local` only, then `split_wake`. Non-wake → `None`, nothing logged. Wake alone → empty reply with `heard`. Wake plus command → the same path as `handle_text`, under the same turn lock.
- `api/assistant.py`: `POST /api/assistant/listen`, the same upload checks and error codes as `/api/assistant/voice`; answers `{"wake": false}`, `{"wake": true, "heard": …}` or the normal reply plus `"wake": true`.
- `docs/system.md`: one row in the requests table, one sentence on privacy.
- `docs/requirements.md`: the new row `voice-wake-phrase`.

## Headset page (`task/404-talk-page`)

- `headset/voice.js` (new): microphone through the Web Audio API, 16 kHz mono, 0.4 s kept from before speech starts, a stretch ends after 0.8 s of quiet, WAV clips through the shared `request` helper only; `wake()` for tap to talk; replies read with the browser's built-in voice, and no listening while it speaks.
- `headset/headset.js`, `cards.js`, `index.html`, `headset.css`: the microphone sign in the status strip ("HEY ZEN", "LISTENING", "HEARING", "ZEN"), "Listening…" and what was heard in the bottom bar, a tap on the view calls `voice.wake()`, Start unlocks sound on iPhone.
- `api/pages.py`: serve `/headset/voice.js`.

## Rules it touches

- **Privacy (RULES.md §2):** cloud on request: wake clips stay on the laptop; only the command after the wake phrase follows the normal speech path. Logs never contain what people said. The phone keeps no audio. The microphone sign shows when listening.
- **Experiments (§3):** none; no training or evaluation.
- **Speed (§4):** "spoken command → reply under 3 seconds" is touched; not measured yet. The live view is never blocked: listening runs beside the picture sending.

## Tests

- Brain: `split_wake` cases; `/listen` non-wake, wake only, wake plus command, too long, unreadable, no token; the cloud is never called; nothing logged.
- Page: `voice.js` sends only to the two API routes through `request`; tap calls `voice.wake()`; the microphone sign exists; `/headset/voice.js` is served and listed.
