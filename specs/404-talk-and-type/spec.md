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
