# Architecture Decision Records

Format: Michael Nygard's ADR (title, status, context, decision, consequences), with the alternatives considered. One decision per file, numbered and never renumbered. A changed decision gets a new ADR that supersedes the old one.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-metric-learning.md) | Deep metric learning instead of a closed-set classifier | Accepted |
| [0002](0002-dinov2-backbone.md) | DINOv2-small as the main backbone | Accepted |
| [0003](0003-stanford-online-products.md) | Stanford Online Products as the public training set | Accepted |
| [0004](0004-local-only-processing.md) | All runtime processing on the laptop | Accepted |
| [0005](0005-fastapi-websocket-backpressure.md) | FastAPI brain with WebSocket and one frame in flight | Accepted |
| [0006](0006-nextjs-screens.md) | Next.js for the headset, audience and memory views | Accepted |
| [0007](0007-sqlite-memory.md) | SQLite for the memory database | Accepted |
| [0008](0008-llm-with-fallback.md) | Local LLM tool calling with a fixed-command fallback | Accepted |
| [0009](0009-cut-hand-tracking.md) | Cut hand tracking; "up close for 2 s" rule instead | Accepted |
| [0010](0010-python-tooling.md) | uv, ruff, pytest and GitHub Actions | Accepted |
| [0011](0011-training-compute.md) | Where the training ladder runs | Proposed |
| [0012](0012-phone-browser-headset.md) | Phone browser in a VR box instead of a native app | Accepted |

"Accepted" means the team lead approved it in `docs/design.md` or this documentation review. "Proposed" waits for the team lead.

## Template

```markdown
# ADR-NNNN: <title>

- Status: Proposed | Accepted | Superseded by ADR-XXXX
- Date: YYYY-MM-DD
- Deciders: <names>

## Context
## Decision
## Consequences
## Alternatives considered
```
