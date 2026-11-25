# Decision 8: Local LLM tool calling with a fixed-command fallback

- Status: Replaced by [Decision 13 (cloud only on request)](0013-hybrid-cloud-on-request.md) (2026-11-24): a cloud language model is now tried first; this local model and the fixed-command parser remain the fallbacks
- Date: 2026-11-23
- Deciders: Team lead (kept voice assistant in core)

## Context
The team lead wants a real voice assistant. Small local language models misparse sometimes, and the demo must not stall. Text from speech or a model must never trigger actions outside the allowed set (abuse cases abuse case "Sneaky voice command", abuse case "Text in view acts as a command").

## Decision
Transcribe with faster-whisper; ask a small Ollama model to choose one tool from the fixed command set with JSON-schema arguments; validate the call. If the model is unavailable, slower than 5 s, or returns an invalid call, a rule-based fixed-command parser handles the message. Deleting commands always need confirmation.

## Consequences
- Natural phrasing works most of the time; demo phrases always work.
- Two paths to test; evaluation compares intent accuracy of both.
- The model choice is open (a small tool-calling model such as a 3B-class instruct model), decided by quick test "Voice fallback" and recorded in the model card.

## Alternatives considered
- **Regex only:** reliable, but not a "voice assistant".
- **Cloud LLM:** better quality, violates Decision 4 (everything on the laptop, replaced).
