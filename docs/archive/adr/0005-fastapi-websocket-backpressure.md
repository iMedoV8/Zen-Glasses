# Decision 5: FastAPI brain with WebSocket and one frame in flight

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead

## Context
The headset streams frames and needs labels back quickly. If the phone sends frames faster than the brain can process them, latency grows without bound.

## Decision
One FastAPI (Uvicorn) process hosts REST and WebSocket endpoints. Each client keeps **one frame in flight**: it sends the next frame only after receiving the detections for the previous one. Model inference runs in a thread pool so the event loop stays responsive.

## Consequences
- Latency stays bounded; FPS adapts to the laptop's speed automatically.
- Simple deployment: one Python process plus the web server and Ollama.
- One process is a single point of failure; mitigated by fast start-up and health checks.

## Alternatives considered
- **WebRTC video stream:** lower latency, much more complex.
- **HTTP POST per frame:** simpler, but more overhead and no server push for reminders.
- **Separate perception service (microservices):** unnecessary for three people.
