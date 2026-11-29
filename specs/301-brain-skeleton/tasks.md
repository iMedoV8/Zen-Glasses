# Tasks: The brain skeleton

Tests come before the code they check; each is shown failing first.

- [x] T001 Hygiene test: `certs/brain.pem` and `certs/brain-key.pem` must be ignored; add `certs/`, `*.pem`, `*.key` to `.gitignore`.
- [x] T002 [P] Tests `tests/api/test_config.py`: `configs/app.yaml` loads; `ZEN_PORT` overrides; an unknown or wrong setting stops with its name.
- [x] T003 `src/zen_glasses/config.py` and `configs/app.yaml`.
- [x] T004 [P] Tests `tests/api/test_pairing.py` (`test_security_pairing_code_*`): right code → token; wrong code → `NOT_PAIRED`; 5 wrong → new code; tokens checked; no token → `NOT_PAIRED` on a protected route.
- [x] T005 `src/zen_glasses/api/pairing.py`, `app.py` (health, pair, error shape).
- [x] T006 Tests: another `Origin` refused (REST and WebSocket); WebSocket with no `Origin` refused; a public client address refused; local addresses accepted.
- [x] T007 Origin and local-network checks in `app.py` / `live.py`.
- [x] T008 [P] Tests `tests/api/test_live.py`: hello + frame → `detections` with the same `frame_id`, §3.2 fields; audience gets `detections` and `frame_preview`; unknown type → `VALIDATION_ERROR`; > 2 MB → `FILE_TOO_LARGE`; not JPEG → `UNSUPPORTED_MEDIA`; > 4 frames/s → error, connection still works; second headset refused; fourth audience refused; fake detections never name a person.
- [x] T009 `messages.py`, `live.py`, `fake.py`.
- [x] T010 Test (`test_privacy_stays_on_laptop_logs_*`): after pairing and frames, captured logs contain no token, no code tried, no base64 picture data.
- [x] T011 `__main__.py`: certificate check with a helpful message, code printed, uvicorn with TLS and `access_log=False`; test that missing certificates stop the start. `make brain` in the Makefile.
- [x] T012 README section "Starting the brain" (mkcert steps, `make brain`, pairing); AGENTS.md "Commands": `make brain` is built.
- [x] T013 Gate: `make check`, `make smoke`, `make security`; measure start-up time.
