# Decision 6: Next.js for the headset, audience and memory views

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead (approved design)

## Context
The screens need camera access, WebSockets, a polished Vision-style look and three pages sharing components.

## Decision
Use Next.js (React, TypeScript) for `/headset`, `/audience` and `/memory`, served over HTTPS on the local network. All AI and memory logic stays in the Python brain; the screens only render and send input.

## Consequences
- Modern component model; good for the glass-card UI.
- A second toolchain (Node) for the team; kept to the `web/` folder.
- The Streamlit lab app stays for experiments, not for the demo screens.

## Alternatives considered
- **Plain HTML/JS served by FastAPI:** fewer tools, harder to build a polished UI.
- **Streamlit for everything:** fast to build, poor fit for a stereo camera view and live overlays.
