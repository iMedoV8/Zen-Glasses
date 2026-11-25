# Decision records

> **In short.** Each important decision gets one short file: what we decided, why, what else we considered, and what follows. They are numbered in the order they were made, and we refer to them as "Decision N (short title)", for example Decision 13 (cloud only on request). A decision is never edited away: a new one replaces it and the old one is marked *Replaced*. (The folder is called `adr` after the common name, Architecture Decision Record.)
>
> **Who reads it:** Anyone asking "why did we choose this?".

Format: Michael Nygard's decision record format (title, status, context, decision, consequences), with the alternatives considered. One decision per file, numbered and never renumbered. A changed decision gets a new decision record that replaces the old one.

| Decision | Title | Status |
|---|---|---|
| [Decision 1](0001-metric-learning.md) | Deep metric learning instead of a closed-set classifier | Accepted |
| [Decision 2](0002-dinov2-backbone.md) | DINOv2-small as the main backbone | Accepted |
| [Decision 3](0003-stanford-online-products.md) | Stanford Online Products as the public training set | Accepted |
| [Decision 4](0004-local-only-processing.md) | All runtime processing on the laptop | Replaced by Decision 13 |
| [Decision 5](0005-fastapi-websocket-backpressure.md) | FastAPI brain with WebSocket and one frame in flight | Accepted |
| [Decision 6](0006-nextjs-screens.md) | Next.js for the headset, audience and memory views | Accepted |
| [Decision 7](0007-sqlite-memory.md) | SQLite for the memory database | Accepted |
| [Decision 8](0008-llm-with-fallback.md) | Local LLM tool calling with a fixed-command fallback | Replaced by Decision 13 |
| [Decision 9](0009-cut-hand-tracking.md) | Cut hand tracking; "up close for 2 s" rule instead | Accepted |
| [Decision 10](0010-python-tooling.md) | uv, ruff, pytest and GitHub Actions | Accepted |
| [Decision 11](0011-training-compute.md) | Where the training ladder runs | Proposed |
| [Decision 12](0012-phone-browser-headset.md) | Phone browser in a VR box instead of a native app | Accepted |
| [Decision 13](0013-hybrid-cloud-on-request.md) | Hybrid: local live loop, cloud models on request | Accepted |

"Accepted" means the team lead approved it in `docs/design.md` or this documentation review. "Proposed" waits for the team lead.

## Template

```markdown
# Decision N: <title>

- Status: Proposed | Accepted | Replaced by Decision N
- Date: YYYY-MM-DD
- Deciders: <names>

## Context
## Decision
## Consequences
## Alternatives considered
```
