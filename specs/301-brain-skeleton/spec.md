# Feature Specification: The brain skeleton

**Feature Branch**: `task/301-brain-skeleton` · **Feature folder**: `specs/301-brain-skeleton` · **Created**: 2026-11-29 · **Status**: Done

**Input**: Phase 3.2, task 301: "The brain skeleton in `src/zen_glasses/api/` and `src/zen_glasses/config.py`: the FastAPI app, settings from `configs/app.yaml` and environment variables, `GET /api/health`, `POST /api/pair` with a 6-digit code printed in the terminal and a token for the pages (`security-pairing-code`), and the WebSockets `/ws/glasses` and `/ws/audience` exactly as in `docs/system.md` §3.2, with one frame in flight. For now the brain answers each frame with **fake** detections, so the pages can be built. HTTPS with the local certificate; starts in under 60 seconds (`reliable-demo-twice`); logs never contain pictures or tokens (`privacy-stays-on-laptop`). Add `make brain` to start it. Tests use FastAPI's test client and no models."

## In short

The laptop program that the pages talk to, with no models yet. It starts over HTTPS, prints a 6-digit pairing code, swaps that code for a token, and answers every picture from the headset with made-up detections in the exact message shapes of [system §3.2](../../docs/system.md#32-live-messages-websocket). The screens worker can build the pages against it now; later tasks swap the fake detections for the real pipeline (task 302).

## User Scenarios & Testing *(mandatory)*

1. **Start.** **Given** `configs/app.yaml` and a certificate made with mkcert, **When** the team lead runs `make brain`, **Then** the brain listens on HTTPS port 8000 within 60 seconds and prints a 6-digit pairing code. Without the certificate files it stops with a message saying how to make them (it never falls back to plain HTTP).
2. **Pair.** **Given** the code, **When** a page sends `POST /api/pair {"code": "123456"}`, **Then** it gets `{"token": "..."}`. A wrong code gets `NOT_PAIRED`; after 5 wrong codes in a row the brain prints a new code, the old one stops working, and every code is refused for 60 seconds.
3. **Stream.** **Given** a token, **When** the headset page opens `/ws/glasses?token=…`, says `hello` and sends a `frame`, **Then** it gets one `detections` message with the same `frame_id`, a `latency_ms` and fake items in the §3.2 shape. The audience page on `/ws/audience` gets the same `detections` plus a `frame_preview`.
4. **Refuse strangers.** Without a valid token, from a page of another origin, or from an address outside the local network, every request and WebSocket is refused. A second headset connection is refused; at most 3 audience pages.
5. **Bad input.** A message that is not one of the listed types, a frame over 2 MB or not a JPEG, or frames faster than 4 a second get an `error` message (`VALIDATION_ERROR`, `FILE_TOO_LARGE`, `UNSUPPORTED_MEDIA`) and the connection stays usable.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `security-pairing-code` | [docs/requirements.md](../../docs/requirements.md) | Tests: HTTPS only, pairing, token, origin check, local network only |
| `reliable-demo-twice` | [docs/requirements.md](../../docs/requirements.md) | `GET /api/health` reports what is ready; start-up time measured |
| `privacy-stays-on-laptop` | [docs/requirements.md](../../docs/requirements.md) | Test: logs never contain a token or picture data |

- **FR-001** `src/zen_glasses/config.py`: brain settings read from `configs/app.yaml` (host, port, certificate and key paths, limits from [system §3.4](../../docs/system.md#34-limits)), each overridable by an environment variable `ZEN_<NAME>`. Unknown or wrong settings stop the start with a message naming the setting.
- **FR-002** `src/zen_glasses/api/`: the FastAPI app (`create_app(settings)`), message shapes as Pydantic models (`messages.py`), pairing (`pairing.py`), routes and WebSockets. Only `api/` imports FastAPI.
- **FR-003** `GET /api/health` (no token needed; reveals nothing personal): `{"status": "ok", "models": {...}, "database": ...}`, with every model "not_loaded" for now.
- **FR-004** `POST /api/pair`: a 6-digit code from `secrets`, compared in constant time; token `secrets.token_urlsafe(32)` kept in memory only (a restart forgets every pairing); 5 wrong codes in a row → a new code printed and a 60-second wait. Requests other than `/api/health` and `/api/pair` need `Authorization: Bearer <token>`; WebSockets need `?token=`.
- **FR-005** Origin check: a request or WebSocket that carries an `Origin` header must come from the brain's own address (`https://<the Host it was sent to>`). WebSockets without an `Origin` are refused.
- **FR-006** Local network only: clients outside loopback and private ranges (10/8, 172.16/12, 192.168/16, 169.254/16, fc00::/7, fe80::/10) are refused.
- **FR-007** `/ws/glasses` and `/ws/audience` follow [system §3.2](../../docs/system.md#32-live-messages-websocket) and [§3.4](../../docs/system.md#34-limits): page → brain `hello`, `frame`, `tap`; brain → page `detections` for each frame, in order, one frame in flight; ≤ 4 frames a second, ≤ 2 MB, JPEG only; 1 headset connection, ≤ 3 audience pages. Errors use the codes in [system §3](../../docs/system.md#3-how-the-pages-talk-to-the-brain).
- **FR-008** Fake detections, clearly marked as fake in code and in the `label` ("Example item"), are deterministic from `frame_id` and never name a person.
- **FR-009** Logs: uvicorn's access log is off (it would print `?token=`); the brain logs its own lines without tokens, codes from failed attempts, or picture data.
- **FR-010** `make brain` starts the brain with TLS (`uv run python -m zen_glasses.api`). Certificates live in `certs/` (git-ignored, with `*.pem` and `*.key`); the README says how to make them with mkcert.

## Success Criteria *(mandatory)*

- **SC-001** Tests with FastAPI's test client cover every scenario above, with no models and no network.
- **SC-002** `create_app` plus start-up takes well under 60 seconds on the laptop (measured and written in the pull request).
- **SC-003** `make check`, `make smoke`, `make security` pass.

## Out of scope

The pages themselves (tasks 402–406), real detections (302), the database (303), the other REST routes in §3.1 (each added by the task that needs it).
