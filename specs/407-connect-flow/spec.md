# Feature Specification: One-scan connect

**Feature Branch**: `task/407-connect-flow` · **Feature folder**: `specs/407-connect-flow` · **Created**: 2026-12-03 · **Status**: Draft, no open questions

**Input**: Phase 4.3b, task 407, in the build plan (added by task 127, PR 50), and the approved stills "Laptop · Connect · waiting" and "Laptop · Connect · phone connected" (style "A · Monitor", kept outside Git). [Decision 22 (helmet look and one-scan connect)](../../docs/design.md#decisions).

## In short

The team lead opens the brain's main address on the laptop. It shows a QR code and the 6-digit code. The phone scans the QR code, pairs by itself and opens the headset view. The laptop then shows "phone connected". Nobody types a code or opens a second link.

**Depends on:** tasks 402 and 403 (this branch starts from 403), and PR 50, which adds the requirement `screen-connect-page` and changes `security-pairing-code`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The laptop shows how to connect (P1)

**Independent test**: start the brain and open its main address on the laptop, then from another device.

1. **Given** the brain is running, **When** the team lead opens the main address in a browser on the laptop itself, **Then** the page shows the QR code, the 6-digit code in large numbers, and three steps: put the phone on the same Wi-Fi, scan, wait for "connected".
2. **Given** another device on the Wi-Fi, **When** it opens the main address, **Then** it never sees the code or the QR code; it is sent to the pairing page instead.
3. **Given** the brain replaced the code after 5 wrong tries, **When** the laptop page is open, **Then** it shows the new code and a new QR code within 3 seconds, and says to wait while codes are refused.

### User Story 2 - The phone pairs from one scan (P1)

**Independent test**: open the QR code's link in a phone browser (or a test browser).

1. **Given** the phone scans the QR code, **When** the link opens, **Then** the pairing page removes the code from the address bar before doing anything else, pairs once, and opens the headset view.
2. **Given** the code in the link is wrong or old, **When** the link opens, **Then** the page says so and shows the usual box for typing the code.
3. **Given** a link with no code, **When** the pairing page opens, **Then** it works as before (type the code).

### User Story 3 - The laptop sees the phone connect (P1)

**Independent test**: open the laptop page, then connect and disconnect a headset.

1. **Given** the laptop page is waiting, **When** the headset view connects, **Then** within 3 seconds the page shows "phone connected".
2. **Given** the phone was connected, **When** it disconnects, **Then** within 3 seconds the page goes back to waiting and says the phone disconnected.

### Edge Cases

- The laptop opens its own network address instead of `localhost`: the brain cannot tell it is the laptop, so it treats it as another device and shows the pairing page, unchanged. The setup notes in `docs/system.md` say to open `https://localhost:<port>` on the laptop.
- The brain cannot find its Wi-Fi address: the laptop page says so and still shows the code for typing.
- The phone does not trust the certificate yet: the phone shows its own warning before our page. The laptop page has one short line pointing to the certificate step.
- On iPhone, the camera opens the link in Safari, and a Home Screen web app may keep its own separate storage. So the scan pairs Safari and the headset view opens there. If the Home Screen app later asks to pair, the wearer types the code the laptop shows, once. **Untested on the team lead's iPhone.**
- A second headset tries to connect: unchanged, the brain refuses it (one headset at a time).
- The brain restarts: the old link and token stop working; the laptop page shows the new code.

## Requirements *(mandatory)*

| Requirement | Checked by |
|---|---|
| [`screen-connect-page`, `security-pairing-code`](../../docs/requirements.md) | Tests; laptop and phone checks |

- **FR-001** The start page, its QR picture and its status answer only a browser on the laptop itself, reached by the laptop's own name for itself. Anything else gets no code (the page sends it to `/pair`; the picture and status refuse).
- **FR-002** The QR code holds `https://<laptop Wi-Fi address>:<port>/pair#code=<code>`. The code is only after `#`, so it never appears in a web address the brain receives or logs. The QR picture is made on the brain, with nothing downloaded and no outside service.
- **FR-003** Nothing that shows the code is stored by the browser (no caching).
- **FR-004** The pairing page clears the `#` part before it sends the code, sends it once, and keeps the existing rules: 5 wrong codes in a row replace the code and refuse all codes for 60 seconds.
- **FR-005** The brain still prints the code in its terminal, as a backup.
- **FR-006** The laptop page follows the approved stills (Decision 22): plain readiness lines and status rows, no pill shapes, a 300 × 300 viewfinder around the QR code, and a green check when connected.
- **FR-007** Text the page shows from the brain uses `textContent`.

## Success Criteria *(mandatory)*

- **SC-001** From opening the laptop page to the headset view on the phone takes one scan and no typing.
- **SC-002** Automatic tests show another device never gets the code, the QR picture or the status, and that the code never appears in a request address.
- **SC-003** The laptop shows "phone connected" within 3 seconds of the headset connecting. Screenshots cover waiting, connected and disconnected.
- **SC-004** The phone check is recorded honestly: what was tried on the real iPhone, and what only in a browser.

## Assumptions

- The team lead opens `https://localhost:<port>` on the laptop. A browser on the laptop is the only one with the code; anyone with access to the laptop already has the terminal code too.
- The Wi-Fi address in the QR code is the laptop's first private network address; a setting can override it.
- The audience page ("mission control") is task 405. Its button is added there, not here.

## Out of scope

The audience page (405), the helmet look (408), everyday objects (314), talking (404), certificate installation.
