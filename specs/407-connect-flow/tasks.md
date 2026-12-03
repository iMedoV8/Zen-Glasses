# Tasks: One-scan connect

**Input**: [spec.md](spec.md) and [plan.md](plan.md) · **Needs**: task 403's code (this branch starts from it), PR 50's requirements, and the approved stills

## In short

There are 9 steps. See each automatic test fail before writing its code. Browser and phone checks are by hand. Codex starts after the team lead has seen all three files.

`[P]` steps can run together. `[US1]`–`[US3]` are the spec's stories. Page files are in `src/zen_glasses/api/static/`. For each new one, first update the expected list in `tests/api/test_pages.py`, then `PAGE_FILES` in `src/zen_glasses/api/pages.py`. If harmless code triggers a safe-code check, rename something in that code; never loosen the check. Tests name the requirement they check: `test_screen_connect_page_…` or `test_security_pairing_code_…`.

## Phase 1: Foundations

**Goal and test**: pairing, settings and the headset count can be read; T001 passes.

- [ ] T001 Add failing tests:
  - `tests/api/test_pairing.py`: `Pairing.code` is the current code; `code_number` goes up by one when 5 wrong codes replace it; the guessing rules are unchanged.
  - `tests/api/test_config.py`: `connect_address` is optional, accepts a local-network IP, and refuses a public IP, a name or a port.
  - A headset socket test: the readable headset count is 1 while a headset is connected and 0 after it leaves, including after an error.
- [ ] T002 Make T001 pass in `pairing.py`, `config.py`, `configs/app.yaml` (`connect_address` empty) and `live.py`. Change nothing else in them.

## Phase 2: User Story 1 - The laptop shows how to connect (P1)

**Goal and test**: only the laptop sees the code and QR code; `tests/api/test_connect.py` passes.

- [ ] T003 [US1] Add failing tests in `tests/api/test_connect.py`:
  - From `127.0.0.1` and `::1` with Host `localhost:<port>`, `127.0.0.1:<port>` or `[::1]:<port>`: `/` is the start page; the status has the fields in the plan; the QR picture is a PNG.
  - From a local-network address (for example `192.168.1.30`), or from loopback with any other Host (for example `evil.example:<port>` or `192.168.1.20:<port>`): `/` answers `307` to `/pair`; the status and the QR picture answer `404` and their bodies do not contain the code.
  - Status and QR picture send `Cache-Control: no-store`.
  - The QR picture decodes with `cv2.QRCodeDetector` to exactly `https://<address>:<port>/pair#code=<code>`, and changes after the code is replaced.
  - The address rules: the setting wins; then a specific local-network `host`; then the found address only if it is on the local network; otherwise `address` is `null` and the QR picture answers `404`. Fake the address finder; never touch the real network.
  - `phone_connected` is true while a headset socket is open and false after it closes.
- [ ] T004 [US1] Write `src/zen_glasses/api/connect.py` and include it in `app.py`, following the plan. T003 passes.
- [ ] T005 [P] [US1] Add failing static checks in `tests/api/test_pages.py` for `home/index.html`, `home.css` and `home.js`: they are in the fixed list; `home.js` polls `/api/connect/status`, reloads the picture as `qr.png?n=` with `code_number`, uses `textContent` and never `innerHTML`, and never builds a request address from the code. Then build the start page from the approved stills (no pill shapes, 300 × 300 viewfinder, plain readiness lines and status rows), with every state in the plan.

## Phase 3: User Story 2 - The phone pairs from one scan (P1)

**Goal and test**: a `#code=` link pairs once; the static checks pass.

- [ ] T006 [US2] Add failing static checks in `tests/api/test_pages.py` that `pair.js` reads `location.hash`, calls `history.replaceState` before its pairing request, accepts only `#code=` plus 6 digits, and opens `/headset/` after success. Then change `pair.js` as the plan says. The typing form stays as it is.

## Phase 4: User Story 3 - The laptop sees the phone connect (P1)

**Goal and test**: the laptop page changes within 3 seconds; hand checks pass.

- [ ] T007 [US3] Hand check on the laptop with the fake brain (`detections: fake`) and the test certificate: open `https://localhost:<port>/`, then open the QR link in a second browser profile (a fake camera, never a real person). Check waiting → phone connected → phone disconnected, the locked state (5 wrong codes), and the no-address state. Take screenshots at 1440 × 900 and compare them with the stills.

## Phase 5: Finish

- [ ] T008 Run `make check`, `make smoke` and `make security` (check its own exit code). Update `docs/system.md`: the routes table, the pairing paragraph and §5's start page row, so code and documents agree.
- [ ] T009 Phone check by the team lead, recorded honestly in the PR: scan with the iPhone camera, the certificate warning, the headset view opening, and whether the Home Screen app needs the code typed once. Say what was only tested in a browser.
