# Feature Specification: Headset page

**Feature Branch**: `task/403-headset-page` · **Feature folder**: `specs/403-headset-page` · **Created**: 2026-12-01 · **Status**: Draft, no open questions

**Input**: Phase 4.3, task 403, in the [build plan](../../docs/implementation-plan.md#phase-43-the-pages-the-pairing-page-and-the-headset-page-code-tasks-402-and-403), and the approved headset pictures (kept outside Git).

## Setting the eye spacing (approved)

The team lead approved this method on 2026-12-01. It is set while looking through the box. Step T011 builds it, after T010.

**Method:** "Tap to start." begins at the saved value, or 60 mm. The first tap only starts. Each later tap adds 1 mm; after 70 mm comes 54 mm. Five seconds without a tap saves it.

- **Box button:** the method needs a button that touches the screen. A whole-screen button receives it, or Enter from a clicker. **Both are untested.**
- **Talking (task 404):** talking listens for taps only after this screen closes.
- **First start:** nothing is saved before the first tap.
- **Reload:** the wearer touches **Start** again in the hand. One tap and five seconds then keep the saved value.
- **Storage blocked:** the page cannot pair, because the token needs storage too. If only saving the spacing fails, the page says so and uses it until reload.
- **`?mono=1`:** skips this screen and never reads or changes the spacing.

## In short

The iPhone shows its rear camera to both eyes, sends the brain one picture at a time, and puts steady cards on items. It shows when the camera is on, and reconnects by itself.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Open the page (P1)

**Independent test**: open it with and without a token.

1. Only listed files are public. Without a valid token, `/pair` opens before **Start**.
2. **Start** asks for motion and the camera, while the phone is still in the hand. If motion is refused, the page says so and cards stay on.
3. The Home Screen app has no browser bars, and `/pair` stays inside it.

### User Story 2 - See steady labels (P1)

**Independent test**: use the fake brain and a browser's fake camera.

1. Both eyes show the same uncropped picture and cards, with a dark border and a centre dot. Until T011, the spacing is 60 mm. `?mono=1` shows one full-screen view.
2. Confirmed items show their names. Only the unsure item nearest the dot shows "Not sure". People get no box or card until task 307.
3. Cards glide. A fast head turn hides them **at once**. They return only with the answer to a picture taken after the turn.

### User Story 3 - Recover and stop (P1)

**Independent test**: restart the brain, then hide, show and close the page.

1. One picture waits for an answer at a time. They start at least 250 ms apart. An error also lets the next one go.
2. A lost connection hides the cards and shows "Reconnecting…". After five seconds, the page explains why and keeps trying. A refused token opens `/pair`.
3. Hiding or closing the page stops the camera, pictures and connection. Showing it again restarts them.

### User Story 4 - Set the eye spacing (P1, T011)

**Independent test**: check each case above by hand.

### Edge Cases

- If camera permission arrives after the page is hidden, the camera stops at once.
- With no camera, no permission, or a front camera in stereo, the page explains and sends nothing.

## Requirements *(mandatory)*

| Requirement | Checked by |
|---|---|
| [`screen-stereo-view`, `screen-cards-steady`, `screen-reconnect`](../../docs/requirements.md) | Tests; laptop and phone checks |
| `easy-readable-cards`, `teach-start` (the dot only) | Phone check |

- **FR-001** Pictures are JPEGs, at most 640 px on the longer side. They go only to the brain, and the page never stores them.
- **FR-002** "camera on" shows whenever the camera is on, including during eye spacing.
- **FR-003** Text from the brain uses `textContent`. Errors and lost connections hide all cards.
- **FR-004** The page shows the connection and pictures per second, keeps the screen awake if it can, and suggests a break after 10 minutes.

## Success Criteria *(mandatory)*

- **SC-001** Automatic tests and the laptop checks pass. Screenshots cover every state.
- **SC-002** The phone note records real results for the camera, heat, speed, delay, comfort, reconnecting and teaching. **None is tested yet.**

## Assumptions

- The brain marks a reminder as delivered once it is sent, but this page cannot show it until task 404. **Do not use reminders with this page before then.**

## Out of scope

Talking, typing and other cards (404); people (307); other pages; lens correction.
