# Plan: A fast local voice assistant (409)

## In short

A voice worker process runs the wake word, the end-of-speech check, the speech model and the language model on the laptop. The brain receives the phone's audio, passes it to the worker, checks the proposed command and runs it. The headset page streams its microphone with an AudioWorklet.

## Shape

```text
phone (AudioWorklet, 16 kHz PCM16, 20 ms) --/ws/audio--> brain (api/audio.py)
  brain --audio queue--> voice worker (assistant/voice_worker.py, spawned process)
      keyword spotter (sherpa-onnx) -> wake
      Silero VAD -> end of command
      Parakeet (parakeet-mlx) -> text
      Qwen3-4B (mlx-lm) -> one JSON tool proposal
  voice worker --event queue--> brain
  brain: strict command check (existing) -> run -> reply on /ws/glasses (assistant, speak: true)
```

## Files

- `src/zen_glasses/assistant/voice_worker.py`: the worker process loop, model loading and warm-up. Every model sits behind a small interface (`Spotter`, `Endpointer`, `Transcriber`, `Proposer`), so tests use fakes.
- `src/zen_glasses/assistant/voice_link.py`: the brain side. It starts and restarts the worker, owns the bounded queues and turns events into commands.
- `src/zen_glasses/api/audio.py`: the `/ws/audio` route (paired, same origin, one stream).
- `src/zen_glasses/assistant/service.py`: a `handle_proposal()` path that reuses the existing checker and `_handle_text` fallback.
- `src/zen_glasses/api/static/headset/voice.js` and a new `audio-worklet.js`: streaming, tap, barge-in, speaking state. Fallback to the clip routes.
- `configs/app.yaml`: `voice_stack: local | clips` and the model folders under `artifacts/`.
- `pyproject.toml`: `sherpa-onnx`, `parakeet-mlx` and `mlx-lm` with the marker `sys_platform == 'darwin'`.

## Rules touched

- **Privacy:** `privacy-stays-on-laptop`. Audio before the wake word lives only in memory and is never kept. No cloud.
- **Commands are data:** the language model only proposes a command, and the existing checker decides.
- **Downloads:** official sources, licences and checksums are recorded in `docs/system.md` §5 (models).
- **Speed:** spoken command → reply under 3 s (target under 1 s from end of speech). The live view is unchanged because the voice models run in another process.
- **Experiments:** none.

## Model files (in `artifacts/`, not in git)

| Folder | Source | Licence | Check |
|---|---|---|---|
| `kws-gigaspeech-3.3m` | k2-fsa/sherpa-onnx release `kws-models` | Apache-2.0 | size 17,626,723 bytes; sha256 recorded at download |
| `silero-vad` | k2-fsa/sherpa-onnx release `asr-models`, `silero_vad.onnx` | MIT | sha256 9e2449e1… (published) |
| `parakeet-tdt-0.6b-v2` | mlx-community/parakeet-tdt-0.6b-v2 | CC-BY-4.0 (attribution in docs) | Hugging Face revision and file sha256 recorded |
| `qwen3-4b-instruct-2507-4bit` | mlx-community/Qwen3-4B-Instruct-2507-4bit | Apache-2.0 | Hugging Face revision and file sha256 recorded |
