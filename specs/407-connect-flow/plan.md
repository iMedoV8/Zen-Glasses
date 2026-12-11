# Implementation Plan: One-scan connect

**Branch**: `task/407-connect-flow` (from task 403) | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)

## In short

```text
laptop: https://localhost:<port>/  ──(laptop only)──>  start page
          polls /api/connect/status every second  ──>  code, locked, phone_connected
          shows /api/connect/qr.png  ──>  https://<Wi-Fi address>:<port>/pair#code=123456
phone:  scans  ──>  /pair  ──>  reads #code, clears it, POST /api/pair once  ──>  /headset/
laptop: status says phone_connected  ──>  "Phone connected" ✓
```

## Technical Context

Python 3.12, FastAPI, plain HTML, CSS and JavaScript (Decisions 16 and 17). The QR code is drawn with OpenCV's `cv2.QRCodeEncoder`, already a dependency (`opencv-python`, Apache-2.0). Checked locally: OpenCV 5.1.0 encodes a pairing link and `cv2.QRCodeDetector` reads it back. No new package, download, online file, message, database or cloud change.

**Font:** the stills use Barlow Semi Condensed. Adding its font file is a download, so this task does not add it: the page asks for it by name and falls back to the system font. Task 408 asks the team lead about the font file.

## Project Structure

```text
src/zen_glasses/
├── config.py                  # optional connect_address setting
├── api/
│   ├── pairing.py             # read the current code, and a number that changes with it
│   ├── connect.py             # new: laptop check, Wi-Fi address, QR picture, start page and status routes
│   ├── live.py                # a read-only count of connected headsets
│   ├── app.py                 # include the connect routes
│   ├── pages.py               # add the start page's public files to the fixed list
│   └── static/
│       ├── home/              # new: index.html, home.css, home.js (the start page)
│       └── pair/pair.js       # read the code from #, clear it, pair once
configs/app.yaml               # connect_address (empty = find it)
tests/api/test_connect.py      # new
tests/api/test_pages.py        # new files in the fixed list; pair.js and home.js checks
```

## Design

### Who counts as "the laptop itself"

All three laptop routes (`/`, `/api/connect/status`, `/api/connect/qr.png`) need **both**:

1. the browser's address is loopback (`127.0.0.1` or `::1`, including `::ffff:127.0.0.1`), and
2. the `Host` header is exactly `localhost:<port>`, `127.0.0.1:<port>` or `[::1]:<port>`.

Rule 2 stops a web page on another site from reaching the code by pointing its own name at `127.0.0.1` (DNS rebinding). The existing `check_connection` (local network, origin) still runs first.

If the check fails: `/` answers `307` to `/pair`, so a phone that opens the main address lands somewhere useful; the status and the QR picture answer `404` with no code.

### Routes

| Route | Who | Answer |
|---|---|---|
| `GET /` | Laptop only, else `307` to `/pair` | The start page (`static/home/index.html`) |
| `GET /home/home.css`, `/home/home.js` | Anyone (no secrets in them) | Files, from the fixed list in `pages.py` |
| `GET /api/connect/status` | Laptop only, else `404` | `{"code": "123456", "code_number": 3, "locked": false, "phone_connected": true, "address": "192.168.1.20", "port": 8443, "checks": [{"name": "Brain", "ready": true}, …]}`; `address` is `null` if none was found. `checks` lists only what this brain really has: "Brain" (always ready), "OURS model" (the trained slot is loaded), "Detector" (the detector is loaded). Faces and speech join later, with their tasks |
| `GET /api/connect/qr.png` | Laptop only, else `404` | PNG of `https://<address>:<port>/pair#code=<code>`; `404` if no address |

The status and the QR picture send `Cache-Control: no-store`. The start page's script reloads the picture as `qr.png?n=<code_number>`. **Never put the code itself in a request address**: the brain logs addresses.

### Pairing

- `Pairing` gains a read-only `code` and a `code_number` that goes up each time the code is replaced. The rules (5 wrong codes, 60 seconds, new code) do not change, and the code is still printed in the terminal.
- The QR picture: `cv2.QRCodeEncoder.create().encode(link)`, enlarged 8 times with nearest-neighbour, a white border of 4 modules, PNG. Drawn when asked (milliseconds); no cache.

### The Wi-Fi address

1. If `connect_address` is set in `configs/app.yaml`, use it. It must be an IP address on the local network, checked when settings load.
2. Else, if the brain's `host` is a specific local-network address, use that.
3. Else find it: open a UDP socket and "connect" it to `10.255.255.255` (this sends nothing), then read its own address. Use it only if it is on the local network (`LOCAL_NETWORKS`); otherwise `null`.

### Phone connected

`live.py` already counts headsets inside the headset socket. Keep that count where the status route can read it (for example `app.state`): up when a headset is accepted, down in the same `finally` that frees its place. `phone_connected` is `count > 0`.

### Start page (`static/home/`)

**Who writes what:** Claude writes the look (`index.html`, `home.css`), because it needs design judgement; Codex writes `home.js` and all other code and tests, against the element ids in `index.html`.

- Follows the approved stills (Decision 22): ink background, one glass panel with the 300 × 300 viewfinder around the QR code, the code in large numbers, three plain readiness lines (no pill shapes), plain status rows, a green check when connected.
- Polls the status every second with `fetch` (same address, so no token) and never caches. Errors show "Lost the brain. Is it still running?" and keep trying.
- States: waiting · locked ("Too many wrong codes. Wait a minute.") · no Wi-Fi address (shows the code for typing and explains) · phone connected · phone disconnected (back to waiting, with a line saying so).
- All text from the brain goes in with `textContent`.

### Pair page (`static/pair/pair.js`)

On load, if `location.hash` is exactly `#code=` followed by 6 digits: first `history.replaceState(null, "", location.pathname + location.search)`, then send the code once to `POST /api/pair`. On success save the token as today and open `/headset/`. On failure show the existing form with "That code did not work. Type the code shown on the laptop." Any other `#` value is cleared and ignored. Without a `#` code, nothing changes.

## What can be checked where

| Where | What |
|---|---|
| Automatic tests | Laptop and Host rules for all three routes, the `307` for other devices, `no-store`, status fields, `code_number` after a replaced code, `phone_connected` while a headset socket is open, the QR picture decodes to the right link (`cv2.QRCodeDetector`), the address rules, and static checks of `pair.js` and `home.js` (clears the `#` before pairing, never puts the code in a request address, uses `textContent`) |
| Laptop browser | The start page states and layout against the stills; the pair link opened in a second browser profile; screenshots |
| Real iPhone | Scanning with the camera, the certificate warning, Safari versus the Home Screen app's storage, the headset view opening |

## Constitution Check

- **Tests:** first, and seen failing. Existing tests only gain new files in the fixed list.
- **Privacy and security (`security-pairing-code`):** the code reaches only the laptop itself; it travels after `#` and never in a request address; nothing showing it is cached; the guessing limits are unchanged. Nothing goes to the cloud; no face, voice or picture is stored. **Think like an attacker:** another device on the Wi-Fi gets `307` or `404`; a hostile web page in the laptop's browser cannot read the status (no CORS headers, and the Host check stops DNS rebinding).
- **Experiments:** none.
- **Speed:** none. One small loopback request a second.
- **Review:** Codex writes the code; Claude reviews it. No teammate has reviewed it yet. Pairing is not on the second-review list (faces, forget, cloud), but the PR asks a teammate to check the security rules. **No merging during the rung 5 freeze.**
- **Lighter spec-kit (Decision 14):** the decisions, routes and checks are in this plan, so there is no separate research, data-model, contract or quickstart file.

## Complexity Tracking

None.
