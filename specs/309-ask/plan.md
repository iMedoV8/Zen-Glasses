> **In short.** Keep one current picture in memory. Send a fresh copy through the vision providers only on an explicit ask.

# Task 309 plan

- Clip speech uses Groq Whisper, then the laptop. Cloud command picking and memory answers try Groq, then Gemini. The word rules and local memory answers are the final fallbacks.
- The streamed voice path from task 409 keeps speech recognition, command picking and memory answers on the laptop. An explicit Ask about what I see can send its question text and picture when the cloud switch is on.
- The existing view-question phrases authorize an ask locally. Model proposals alone cannot authorize sending a picture.
- The brain takes the latest valid headset picture, shrinks its longest side to at most 1024 pixels and removes metadata by encoding a fresh JPEG. One ask can run every three seconds. Vision tries Gemini first and Groq second with the same picture, within one eight-second window. The vision providers get no tools.
- Send the status to both pages and the exact JPEG only to the audience. The brain writes no ask picture, answer or command row to disk.
- **Privacy rules.** Cloud only on request. The live stream, memory database and face fingerprints stay on the laptop. Gemini gets the same memory fields as Groq, matching names and dates or times. Decision 19's question about sending memory snapshots stays open. The team lead accepted Gemini's demo free-tier terms on 11 December 2026. Google may use requests and answers to improve its products. [Cloud provider terms review](../../docs/quick-tests/cloud-provider.md#part-1-terms-and-limits-no-requests-sent)
- **Experiment rules.** None. This task changes no training or evaluation.
- **Speed target.** [speed-ask](../../docs/requirements.md#14-speed-targets) calls for a median under five seconds on the internet while the live view stays at four frames per second. The offline gate checks the timeout and leaves the live measurement for the demo.
