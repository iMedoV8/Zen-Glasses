# Quick test "Voice live check"

> **In short.** The first live check of the voice assistant (task 308), on 3 December 2026. The team lead spoke the 10 demo commands into the laptop microphone twice. **With the cloud (Groq):** all 10 phrases were heard word for word and all 10 commands were right. From the end of speaking to the reply took **0.94 s** in the middle and **1.66 s** at worst, well under the 3-second `speed-command` target. **With the cloud off** (faster-whisper on the laptop and the word rules): all 10 commands were the right kind, but one name was misheard ("charger" as "choice"), so **9 of 10 were fully right**. That took **1.81 s** in the middle, which **misses** the 1.5-second target for the rules. This round also found and fixed a real bug (below). Only one speaker was tested, in one quiet room, so this is not an accuracy result.
>
> **Who reads it:** the team lead, before the demo and before changing the laptop speech setup.

## How it was measured

A throwaway script (not committed) ran the brain's own code in one process: the real `POST /api/assistant/voice` route, the real speech, command and reply code, a new empty memory folder that was deleted afterwards, and the `GroqCloud` adapter or the laptop model. For each phrase, the team lead pressed Enter, spoke and pressed Enter again. The script recorded from the built-in microphone with PyAV, sent the recording through the route and timed **from the second Enter (end of speaking) to the reply**. That time covers saving the file, the upload checks, speech to text, choosing the command and running it. **Each recording was deleted right after its request. No audio was kept**, and only the recognised text, the command and the time were written down.

Setup: the demo laptop (M5 MacBook Air), its built-in microphone, one speaker (the team lead), a quiet room. Cloud round: Groq `whisper-large-v3-turbo` for speech and `openai/gpt-oss-120b` for the command. Cloud-off round: the cloud switch set off, faster-whisper "small" (pinned revision `536b066`, file hashes checked at start-up) on the CPU with int8, then the word rules. The phone, Safari and the headset page were **not** part of this test.

## Results

| Round | Commands of the right kind | Fully right (command and name) | Words misheard | Middle | Slowest |
|---|---|---|---|---|---|
| Cloud on (Groq) | 10 of 10 | **10 of 10** | 0 of 52 | **0.94 s** | 1.66 s |
| Cloud off (laptop Whisper + word rules) | 10 of 10 | **9 of 10** | 1 of 52 | **1.81 s** | 1.92 s |

- **The phrases:** "this is Dr. X", "This is my charger", "Remind me to ask Dr. X about the deadline", "Remind me to refill it when I see my bottle", "Where are my keys?", "Who did I see today?", "Did I take my medicine today?", "What are my reminders?", "Forget Dr. X", "What is this?". Words are counted without punctuation or capitals.
- **The one mistake:** with the cloud off, Whisper heard "This is my choice." The rules then picked "teach an item" correctly, but with the name "choice". On the headset, the wearer would see the wrong name in the reply.
- **The replies** matched an empty memory, for example "I haven't seen your keys yet." and "I don't know anything called 'Dr. X' yet." "Did I…" and "What is this?" answered "not yet", as planned (tasks 310 and 309). Nothing was deleted: "Forget Dr. X" found nobody to forget.

## The bug this check found

The first cloud-off round failed on **every** phrase within 0.03 s and replied "I can't understand speech right now. You can type instead."

- **Cause:** faster-whisper 1.2.1, the newest release, opens audio with a setting (`metadata_errors`) that our PyAV 19 no longer accepts, so every laptop transcription stopped with an error. The fake tests never ran the real decoder, so they missed it.
- **Reproduced** with a generated one-second tone, no voice needed.
- **Fixed** without changing any package: our code now decodes the recording itself with PyAV and hands Whisper the ready-made sound samples. A new test checks that Whisper always gets those samples, never a file name. The tone check then passed, and the second cloud-off round above worked.

## What this means

- **With the cloud, `speed-command` is met with room to spare** (0.94 s against 3 s).
- **With the cloud off, it is not met** (1.81 s against 1.5 s), and Whisper "small" misheard one word. Most of the time is Whisper running on the CPU. Ideas to try, none measured yet: a faster search setting in faster-whisper (fewer guesses per word), its experimental Apple-chip (MPS) mode, or the smaller "base" model (faster, but likely more mistakes). On 3 December 2026 the team lead chose English only and one guess per word; the cloud-off time has not been measured again since.

## Not tested

- More than one speaker, a noisy room, or accents other than the team lead's.
- The phone microphone, Safari's recordings (`m4a`) and the headset page (task 404).
- Groq speech with the word rules (cloud speech working but the command model failing).
- Turning the internet off entirely: the cloud switch was used instead, which sends nothing.
- Task 206's recorded command set.
