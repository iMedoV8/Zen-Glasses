# ADR-0004: All runtime processing on the laptop

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead

## Context
The glasses see faces and hear voices. Sending frames, faces or audio to a cloud API would create serious privacy risk (biometric data) and depend on the network during the demo.

## Decision
All runtime models (detector, our embedding model, faces, speech-to-text, language model) run on the laptop. The phone only captures and displays. No runtime request to any external host carries camera frames, audio, embeddings or memory data.

## Consequences
- Privacy by design; works offline after models are cached.
- Laptop performance limits the live loop (NFR-PERF-001); smaller models are preferred.
- Language model quality is limited to small local models; the fallback parser covers the gap (ADR-0008).

## Alternatives considered
- **Cloud vision/LLM APIs:** better quality, but privacy risk, cost and network dependence.
