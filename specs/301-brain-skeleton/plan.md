# Implementation Plan: The brain skeleton

**Branch**: `task/301-brain-skeleton` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## In short

```text
src/zen_glasses/
├── config.py            # BrainSettings: configs/app.yaml + ZEN_* environment variables, checked
└── api/
    ├── __init__.py
    ├── __main__.py      # python -m zen_glasses.api: load settings, check certificate, print code, uvicorn with TLS, access log off
    ├── app.py           # create_app(settings, pairing=None): routes, error shape, origin and local-network checks
    ├── pairing.py       # Pairing: code, tokens, 5 wrong tries → new code
    ├── messages.py      # Pydantic models for every §3.2 message (discriminated by "type")
    ├── live.py          # the two WebSockets, connection limits, rate and size checks
    └── fake.py          # fake_detections(frame_id) — clearly fake, no people
configs/app.yaml
```

## Dependencies (licences read)

| Package | Version | Licence | Why |
|---|---|---|---|
| fastapi | 0.165.0 | MIT | The web framework (Decision 5) |
| uvicorn | 0.54.0 | BSD-3-Clause | Runs the app with TLS |
| websockets | 17.4 | BSD-3-Clause | WebSocket support for uvicorn |
| httpx (dev) | 0.29.0 | BSD-3-Clause | FastAPI's test client |

They bring starlette (BSD-3-Clause), pydantic and pydantic-core (MIT), anyio and h11 (MIT), httpcore and idna (BSD-3-Clause).

## Decisions

- **Token lifetime:** in memory, until the brain stops. Simple, and a restart pairs again (the code changes each start).
- **Brute force:** 10⁶ codes. 5 wrong tries in a row replace the code **and** refuse every code for 60 seconds. (The first version only replaced the code. That does not help: each guess still has a 1 in 10⁶ chance, and the review measured 744 guesses a second from one simple client, about 22 minutes on average. With the wait, the average is about 139 days.) The cost: someone on the Wi-Fi can delay a new pairing; pages already paired keep working.
- **Audience pages:** each has its own sender that keeps only the newest picture, so a slow page never delays the headset.
- **Origin:** compare the `Origin` header with `https://` + the request's `Host`. Browsers always send `Origin` on WebSockets, so a missing one is refused there; plain REST calls without `Origin` (tools like curl) still need the token.
- **Local network:** checked on the client address of every request and WebSocket, in the app (so tests can show it).
- **One frame in flight:** each connection handles one message at a time and answers a frame before reading the next; the rate check accepts 4 frames in any 0.95 seconds (1 second minus 0.05 for network jitter), drops the rest with an `error` and never queues them. The first version needed 0.25 seconds between frames, and dropped 5 of 12 pictures sent 4 times a second with ±5 ms of jitter.
- **No HTTP fallback:** missing certificate files stop the start (deny when a check cannot run).

## Constitution Check

- Tests first, using FastAPI's `TestClient` (with `client=("192.168.1.20", 50000)` style addresses for the network check) and no models.
- Privacy: `privacy-stays-on-laptop` (logs), `security-pairing-code`. Nothing leaves the laptop in this task. The second-review rule (faces, forget, cloud) does not apply.
- Experiments: none. Speed: start-up under 60 seconds (`reliable-demo-twice`); the live-view targets are not touched yet (fake detections).
