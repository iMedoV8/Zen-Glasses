# Decision 13: Hybrid: local live loop, cloud models on request

- Status: Accepted
- Date: 2026-11-24
- Deciders: Team lead
- Replaces: [Decision 4 (everything on the laptop, replaced)](0004-local-only-processing.md) and [Decision 8 (local language model with fallback, replaced)](0008-llm-with-fallback.md)

## Context
Decision 4 (everything on the laptop, replaced) kept every model on the laptop. That rule was carried over from the earlier MemoryOS notes; the team lead did not set it for Zen Glasses and has now allowed cloud models. The team lead wants the glasses to feel like a personal assistant ("Iron Man" style): ask anything about what you see, and talk naturally. Small local language models are weak at this, and no local vision-language model is fast enough on a laptop.

Two things still pull the other way:
- **The grade rewards training.** The trained part (our embedding model) must stay the core of the live view, not become a side detail behind a cloud model.
- **Other people appear in the camera view.** Sending their faces to a company needs consent we do not have.

## Decision
**The live loop stays on the laptop. Cloud models are used only when the wearer asks, and only with the data listed here.**

| Stays on the laptop (never sent) | May be sent to the cloud provider |
|---|---|
| The live frame stream (detector, our embedding model, tracking) | **Command text**: the typed message or the transcript, with the fixed tool schemas, to the cloud language model |
| Audio (transcribed locally with faster-whisper, then deleted) | **One frame per explicit "ask" request**, with every detected face blurred, resized to at most 1024 px on the long side, metadata removed, plus the wearer's question, to the cloud vision-language model |
| Face crops, face embeddings, enrolled people's names in images | Nothing else |
| The memory database, snapshots, sightings, reminders | |

Rules that follow from it:
1. **Voice brain:** cloud language model first, then the local Ollama model, then the fixed-command parser. Each step is used when the one before is switched off, unreachable, slower than 5 s, or returns an invalid call. The chosen tool and its arguments are validated locally against the fixed command set.
2. **Ask about what I see:** a new read-only command. The cloud vision model gets **no tools**. Its answer is shown and spoken, and it cannot create, change or delete anything.
3. **Never continuous:** at most one cloud vision request every 3 seconds (configurable). The live view never waits on a cloud call.
4. **Visible:** the headset and audience views show an indicator while a frame is being sent.
5. **Off switch:** one setting (`cloud_enabled`) turns all cloud use off. Every command except "ask" then works through the local paths, and "ask" says the cloud is off.
6. **Fail closed:** if face detection fails on a frame, that frame is not sent.
7. **Secrets:** the API key comes from an environment variable (or a git-ignored `.env` file), never from the repository, configs or logs. Automated tests use a fake provider and never call a paid model (RULES §2).
8. **Labelled:** every cloud answer is labelled "pretrained cloud model" in the views and the report.

## Consequences
- The assistant can answer open questions about the scene (read a sign, translate a menu, identify a tool), and commands understand natural phrasing better.
- The trained model keeps the live recognition and memory features; the demo story is "ask it anything, and unlike other glasses it knows **your** things".
- Needs internet for the cloud features. Without it, everything trained still works and the assistant drops to the local paths.
- Costs money per request; on-request use and a spend cap set at the provider keep it small. No price is assumed here.
- New risks: provider data handling, key leakage, cost abuse, and prompt injection through text in the camera view. Covered in the threat model and DPIA ([doc 19](../19-security-privacy-threat-model-dpia.md)) and abuse case abuse case "Hidden instructions in the view" ([doc 07](../07-misuse-cases.md)).
- The face blur can miss a face (side profile, small face). This residual risk is recorded in the DPIA.
- **Open:** which provider and models. Quick test "Cloud provider" compares candidates on answer quality, latency, cost and data-use terms (whether API data is used for training, how long it is kept), and the result is recorded in the model cards ([doc 18](../18-model-cards.md)).

## Alternatives considered
- **Keep everything local (Decision 4 (everything on the laptop, replaced)):** strongest privacy, but weak assistant quality and no visual question answering.
- **Stream frames to a cloud vision model continuously:** most "Jarvis-like", but costly, laggy, sends bystanders to a third party all the time, and pushes our trained model out of the live view.
- **Cloud for faces too:** better face recognition, but biometric data of other people would leave the laptop without consent.
