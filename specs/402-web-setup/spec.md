# Feature Specification: Web setup and pairing page

**Feature Branch**: `task/402-web-setup` · **Feature folder**: `specs/402-web-setup` · **Created**: 2026-12-01 · **Status**: Draft

**Input**: Phase 4.3, task 402, in the [build plan](../../docs/implementation-plan.md#phase-43-the-pages-the-pairing-page-and-the-headset-page-code-tasks-402-and-403).

**Design**: the team lead approved the pictures on 2026-12-01, with darker cards, eye spacing set while looking through the box, and tap to talk. They are kept outside Git. No teammate has reviewed this spec.

## In short

The brain serves a working `/pair` page on its own address. A browser needs that page before it has a **token** (a temporary pass), so only the few listed page files load without one. Everything else stays protected. Tasks 403–406 reuse the same styles and JavaScript.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Load the page safely (Priority: P1)

A phone or laptop on the local network opens `/pair` before pairing.

**Independent test**: use a client without a token.

1. `/pair` and `/pair/` show the same page, and its CSS and JavaScript load.
2. Apart from health and pairing, every other request still needs a token. This includes `/docs`, live connections, unlisted files and tricks such as `/js/../app.py`.
3. The page files are also refused outside the local network or from another website.

### User Story 2 - Share one small base (Priority: P1)

Later pages use the same styles, requests and message descriptions.

**Independent test**: compare the message descriptions with the brain's models, and check for unsafe code.

1. The shared styles use the approved colours and darker cards.
2. The request code sends the token only to the brain's own address. If the brain no longer accepts it, the page opens `/pair` and returns afterwards.
3. The message descriptions match the brain's models, which follow [system §3.2](../../docs/system.md#32-live-messages-websocket).

### User Story 3 - Pair a device (Priority: P1)

The user types the 6-digit code from the laptop's terminal.

**Independent test**: go through each state by hand on a laptop screen and a phone-sized screen.

1. **Normal:** **Pair** works only after six digits. The right code saves the token. If another page sent the user here, the browser goes back to it. Otherwise it says "Paired."
2. **Wrong code:** it says "Wrong pairing code." The user can try again.
3. **Locked out:** the fifth wrong code in a row shows the brain's 60-second message. The form stays off for that time.
4. **No connection:** it says "Lost the laptop. Check Wi-Fi." The user can try again.

### Edge Cases

- After a reload during a lockout, the next try shows the lockout again.
- If the browser cannot save the token, the page says so. Unlisted return addresses are ignored.

## Requirements *(mandatory)*

| Requirement | Defined in | Checked by |
|---|---|---|
| `security-pairing-code` | [requirements](../../docs/requirements.md) | Tests; hand checks |

- **FR-001** The brain serves only the files in a fixed list. It never turns a web address into a file path.
- **FR-002** Only `GET` requests for those files join the existing two public requests. They keep the local-network and website checks.
- **FR-003** When locked out, `POST /api/pair` still sends the same 401 and message, plus `Retry-After: 60`, so the page need not compare message text.
- **FR-004** Text from the brain or user is shown with `textContent`. Pages have no inline scripts and load nothing from other websites.
- **FR-005** The token is kept only in the browser's storage, and is never in a page address or log. Live connections still use `?token=`, as documented.
- **FR-006** States use icons and words as well as colour. The code box has a label, keyboard focus is visible, and screen readers announce messages.

## Success Criteria *(mandatory)*

- **SC-001** Tests show that every listed file loads without a token, and that all other API routes (except health and pairing) and both live connections need one.
- **SC-002** All four pairing states work by hand. Screenshots at 1440 × 900 and 393 × 852 match the approved look.
- **SC-003** `make check`, `make smoke` and `make security` pass, with no new package or build step.

## Assumptions

- Browsers load a page before JavaScript can send a token. Later tasks add their page files to the list, but their data stays protected.
- Tokens stop working when the brain restarts, as now.

## Out of scope

Other pages and their features, reconnecting and the Home Screen app. Task 403 checks pairing on a real iPhone.
