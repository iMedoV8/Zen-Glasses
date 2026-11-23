# Datasheet — Voice command set (planned)

## Motivation
Evaluate speech-to-text (WER) and command parsing (intent accuracy) for the LLM path and the fallback path.

## Composition
- ~50 commands covering the 7 tools with phrasing variants; ≥ 20 misuse phrases.
- Text file (committed): `id, text, expected_tool, expected_args, is_misuse`.
- Audio (not committed): each consenting teammate reads the set once.

## Collection
Quiet room and a noisy room (classroom noise) per speaker. Consent forms signed.

## Uses
Evaluation only.

## Distribution and retention
Text may be published with the report; audio deleted right after the evaluation.
