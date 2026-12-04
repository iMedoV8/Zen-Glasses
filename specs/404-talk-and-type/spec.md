# Feature Specification: Talk to Zen ("Hey Zen" and tap to talk)

**Feature Branches**: `task/404-talk-and-type` (brain) and `task/404-talk-page` (headset page) · **Feature folder**: `specs/404-talk-and-type` · **Created**: 2026-12-04 · **Status**: Start approved by the team lead (2026-12-04)

**Input**: [Phase 4.4](../../docs/implementation-plan.md#phase-44-talking-and-typing-code-task-404), task 404, voice part only.

## In short

The wearer talks to the glasses without touching anything: they say **"Hey Zen, this is my bottle"**, or "Hey Zen", wait for "Listening…", then say the command. A tap anywhere on the view also opens a command, as Decision 15 says. Replies are shown at the bottom of the view and read aloud. Typing on the laptop still works.

**Words used here**: **wake phrase** = "Hey Zen" and the few ways speech-to-text writes it. **Wake clip** = one stretch of speech, at most 6 seconds, that the phone sends to the brain to check for the wake phrase. **Laptop speech model** = faster-whisper small, already installed by task 308.

## Choices

**Decided by the team lead (2026-12-04):** a spoken keyword starts a command ("we can say, hey zen"), and tap to talk stays. This goes beyond `docs/implementation-plan.md:3424` (hold a button to record) and Decision 15 (a tap talks); both still work, and the wake phrase is added. The new requirement `voice-wake-phrase` is added in `docs/requirements.md`.

**Simple answers chosen by the coordinator (Claude):**

- **Wake clips never go to the cloud.** The laptop speech model checks them, even when the cloud is on. Speech that does not start with the wake phrase is dropped: no command, no log line, no file kept. Only the command after the wake phrase follows the normal path (`voice-speech-to-text`, `privacy-stays-on-laptop`).
- **The phone keeps no audio.** It only holds the current stretch in memory and sends it as a WAV clip.
- **The microphone is visibly on.** The status strip shows a microphone sign whenever the page listens.
- **Start is the consent tap.** Listening starts after Start and stops when the page is hidden or stopped.

## User Scenarios & Testing

1. **Wake and command in one go (P1).** **Given** the page is listening, **When** the wearer says "Hey Zen, where is my bottle?", **Then** the reply is the same as typing "where is my bottle?", shown with what was heard and read aloud.
2. **Wake, then command (P1).** **When** the wearer says only "Hey Zen", **Then** the view shows "Listening…" and the next stretch of speech, within 7 seconds, is handled as a command through the existing voice route.
3. **Background talk (P1).** **When** someone nearby says "then I left the keys", **Then** nothing happens, nothing is sent to the cloud, nothing is logged or kept.
4. **Tap to talk (P1).** **When** the wearer taps the view, **Then** "Listening…" shows and the next stretch is a command.
5. **No laptop speech model (P2).** **Then** the wake check answers "I can't understand speech right now. You can type instead." and never falls back to the cloud.

### Edge cases

- A clip longer than 6 seconds: 413. Unreadable audio: 415. No pairing token: 401.
- "citizen", "zenith", or "hey zen" in the middle of a sentence do not wake.
- While Zen is speaking, the page does not listen, so it never hears its own reply.

## Requirements

- `voice-wake-phrase` (new), `voice-push-to-talk`, `voice-speech-to-text`, `privacy-stays-on-laptop`.

## Not in this task

- Typing on the headset page, the memory page's talk button, and a Bluetooth clicker (rest of task 404).
- Measuring "spoken command → reply" against the 3-second speed target on the demo laptop; reported when measured.

## Follow-up: hear "Hey Zen" every time (team lead, 2026-12-04)

**Why.** In the live test "Hey Zen" was often not heard. Research found four causes: the page throws away speech while a clip is uploading or Zen is speaking; quiet speech never becomes a clip (fixed loudness floor 0.02, 0.12 s of loud sound in a row); the laptop's speech model gets no hint to expect "Zen"; after the screen locks the microphone can stay off while the page still says it listens. A miss also looks the same as a failed upload or a missing model.

**Brain (this branch).**
1. Wake clips use their own transcription call with the hint `hotwords="Hey Zen"` and half a second of silence added at each end. Measured on 28 wake and 28 other clips made with 7 macOS voices (2026-12-04): 18/28 wakes before, 27/28 after, no false wakes. `initial_prompt` (15/28) and voice-activity filtering (no change) did worse and are not used. Commands keep the current call.
2. The wake phrase list grows only with mishearings seen in those clips, each with a test of a near miss that must not wake.
3. When the local speech model is not ready, `/api/assistant/listen` says so (`"speech": "unavailable"`) instead of looking like a miss.

**Headset page (`task/404-talk-page`).**
4. Speech is never dropped: up to 3 clips wait in memory and are sent in order. A clip that starts within 7 seconds of a wake-only answer goes to the command route. The queue is emptied on stop or when the page is hidden.
5. The loudness cutoff follows the measured background noise, with a lower floor, and one quiet moment inside a word does not end it.
6. The microphone recovers after a lock or interruption; if Safari needs a tap, the strip says "Tap to turn the mic back on".
7. The Fit panel shows counts for this session only: clips heard, wakes found, upload errors and dropped clips. No audio or words are kept.

Privacy is unchanged: the wake check stays on the laptop; speech without the wake phrase is still dropped, never sent to the cloud, logged or kept.
