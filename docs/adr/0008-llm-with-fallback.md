# ADR-0008: Local LLM tool calling with a fixed-command fallback

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead (kept voice assistant in core)

## Context
The team lead wants a real voice assistant. Small local language models misparse sometimes, and the demo must not stall. Text from speech or a model must never trigger actions outside the allowed set (misuse cases MU-03, MU-04).

## Decision
Transcribe with faster-whisper; ask a small Ollama model to choose one tool from the fixed command set with JSON-schema arguments; validate the call. If the model is unavailable, slower than 5 s, or returns an invalid call, a rule-based fixed-command parser handles the message. Deleting commands always need confirmation.

## Consequences
- Natural phrasing works most of the time; demo phrases always work.
- Two paths to test; evaluation compares intent accuracy of both.
- The model choice is open (a small tool-calling model such as a 3B-class instruct model), decided by spike S5 and recorded in the model card.

## Alternatives considered
- **Regex only:** reliable, but not a "voice assistant".
- **Cloud LLM:** better quality, violates ADR-0004.
